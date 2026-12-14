#!/usr/bin/env python3
"""Enriquece metadados bibliográficos faltantes do corpus da RSL via APIs.

Este módulo integra a etapa de identificação da Revisão Sistemática da
Literatura (protocolo PRISMA), preenchendo lacunas em ``veiculo_publicacao``,
``doi_ou_url`` e ``ano`` por meio de consultas em cascata a bases acadêmicas
abertas, aplicando validação cruzada rigorosa para evitar colisões.

Implementa o contrato padrão ``EtapaPipeline`` (``executar(config, dry_run) ->
ResultadoEtapa``) e o sistema unificado de logging (``obter_logger``),
emitindo métricas estruturadas, alertas não-bloqueantes (código 2), erros
bloqueantes (código 1) e suporte completo a execução simulada (``--dry-run``)
e saída JSON (``--json``).

A ordem de resolução de metadados aplicada a cada registro incompleto é:
    1. Consulta direta por DOI na API Crossref (quando já existe DOI válido).
    2. Busca por título, sobrenome e ano na API OpenAlex.
    3. Busca por título e autor na API Crossref.
    4. Busca por título na API pública Semantic Scholar (anais e PDFs abertos).
    5. Busca na API v3 do CORE (quando ``CORE_API_KEY`` está configurada).

Recursos operacionais incluídos:
    - Reaproveitamento incremental de metadados já enriquecidos em execuções
      anteriores (``01_identificacao_bruta_enriquecido.csv``).
    - Cache negativo persistente (``CacheNegativo``) por assinatura de registro
      para evitar reconsultas redundantes à rede.
    - Cliente HTTP resiliente (``ClienteHTTPResiliente``) com rate limiting
      adaptativo por domínio e backoff exponencial.
    - Respeito à lista de exclusão (``protocolo/blacklist_enriquecimento.json``).
    - Salvamento atômico periódico a cada 20 registros consultados.

Entradas:
    - ``dados/01_identificacao_unica.csv`` (ou ``01_identificacao_bruta.csv`` /
      caminho via ``--entrada``)
    - ``dados/02_triagem_decisao.csv``
    - ``protocolo/blacklist_enriquecimento.json``

Saídas:
    - ``dados/01_identificacao_bruta_enriquecido.csv`` (omitido em ``--dry-run``)
    - ``logs/relatorio_enriquecimento.md`` (omitido em ``--dry-run``)
    - ``logs/pipeline.log``: Registro contínuo da execução via logger padrão.

Variáveis de Ambiente / ``00_config_global.csv``:
    EMAIL_CONTATO (str, opcional): E-mail enviado no ``User-Agent`` e no
        parâmetro ``mailto`` para acesso ao *polite pool* da OpenAlex/Crossref.
    CORE_API_KEY (str, opcional): Token Bearer para consultas na API v3 do
        repositório CORE.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from datetime import datetime, timezone
from difflib import SequenceMatcher
import json
import logging
import os
from pathlib import Path
import re
import sys
from urllib.parse import quote_plus

import pandas as pd
import requests

sys.path.insert(0, str(Path(__file__).resolve().parent))
from base import (
    ARQUIVO_BLACKLIST_ENRIQUECIMENTO,
    ARQUIVO_IDENTIFICACAO_BRUTA_PADRAO,
    ARQUIVO_IDENTIFICACAO_ENRIQUECIDA_PADRAO,
    ARQUIVO_IDENTIFICACAO_UNICA_PADRAO,
    ARQUIVO_TRIAGEM_DECISAO_PADRAO,
    BATCH_SALVAMENTO_ENRIQUECIMENTO,
    COLUNAS_IDENTIFICACAO_ENRIQUECIDA,
    CONFIG,
    DIRETORIO_RAIZ,
    PASTA_LOGS,
    SENTINELAS_NULAS,
    VEICULOS_GENERICOS,
    CacheNegativo,
    ClienteHTTPResiliente,
    CodigoRetorno,
    ConfigGlobal,
    ResultadoEtapa,
    executar_cli_etapa,
    extrair_doi_puro,
    extrair_sobrenomes,
    gerar_assinatura_registro,
    limpar_texto_bibliografico,
    normalizar_ano,
    normalizar_doi_ou_url,
    obter_esquema_datapackage,
    obter_logger,
    registrar_separador_etapa,
    remover_acentos,
    resolver_recurso_datapackage,
    salvar_csv_atomico,
    salvar_texto_atomico,
)

ARQUIVO_LOG: Path = PASTA_LOGS / "relatorio_enriquecimento.md"

LIMIAR_SIMILARIDADE: float = 0.80

VEICULOS_INSUFICIENTES: frozenset[str] = (
    frozenset(item.strip().lower() for item in VEICULOS_GENERICOS) 
    | frozenset(item.strip().lower() for item in SENTINELAS_NULAS)
    | frozenset({"não informado", "nao informado"})
)


@dataclass(frozen=True)
class ParametrosEnriquecimento:
    """Parâmetros governáveis das consultas em cascata e validação bibliográfica."""

    limiar_similaridade: float = LIMIAR_SIMILARIDADE
    limiar_sem_autor: float = 0.92
    tolerancia_anos: int = 1
    timeout_http: int = 8
    max_resultados_api: int = 5
    email_contato: str = ""
    core_api_key: str = ""

    @classmethod
    def a_partir_config(cls, config: ConfigGlobal) -> ParametrosEnriquecimento:
        """Carrega parâmetros de ``ConfigGlobal`` e variáveis de ambiente."""
        email_env = os.getenv("EMAIL_CONTATO", "").strip()
        core_env = os.getenv("CORE_API_KEY", "").strip()
        return cls(
            limiar_similaridade=config.get_float(
                "ENRIQUECER_LIMIAR_SIMILARIDADE", LIMIAR_SIMILARIDADE
            ),
            limiar_sem_autor=config.get_float(
                "ENRIQUECER_LIMIAR_SEM_AUTOR", 0.92
            ),
            tolerancia_anos=config.get_int("ENRIQUECER_TOLERANCIA_ANOS", 1),
            timeout_http=config.get_int("ENRIQUECER_TIMEOUT_HTTP", 8),
            max_resultados_api=config.get_int("ENRIQUECER_MAX_RESULTADOS", 5),
            email_contato=config.get_str("EMAIL_CONTATO", email_env).strip(),
            core_api_key=config.get_str("CORE_API_KEY", core_env).strip(),
        )


def _eh_valor_valido(val: str | None) -> bool:
    """Verifica se uma célula contém dado bibliográfico útil."""
    v = str(val or "").strip().lower()
    return v not in SENTINELAS_NULAS


def _eh_veiculo_valido(val: str | None) -> bool:
    """Verifica se o veículo de publicação é específico e não apenas o nome da base."""
    v = str(val or "").strip().lower()
    return v not in VEICULOS_INSUFICIENTES


def carregar_config_execucao(
    caminho_entrada_cli: str | None = None,
) -> tuple[Path, Path, Path, list[str]]:
    """Resolve caminhos de entrada/saída e schema de enriquecimento."""
    arq_unica = resolver_recurso_datapackage(
        "01_identificacao_unica", ARQUIVO_IDENTIFICACAO_UNICA_PADRAO
    )
    arq_bruta = resolver_recurso_datapackage(
        "01_identificacao_bruta", ARQUIVO_IDENTIFICACAO_BRUTA_PADRAO
    )
    arq_entrada = arq_unica if arq_unica.exists() else arq_bruta

    arq_saida = resolver_recurso_datapackage(
        "01_identificacao_bruta_enriquecido",
        ARQUIVO_IDENTIFICACAO_ENRIQUECIDA_PADRAO,
    )
    arq_triagem = resolver_recurso_datapackage(
        "02_triagem_decisao", ARQUIVO_TRIAGEM_DECISAO_PADRAO
    )
    esquema_dp = obter_esquema_datapackage("01_identificacao_bruta_enriquecido")
    colunas_saida = (
        list(esquema_dp)
        if esquema_dp
        else list(COLUNAS_IDENTIFICACAO_ENRIQUECIDA)
    )

    if caminho_entrada_cli:
        p = Path(caminho_entrada_cli)
        arq_entrada = p if p.is_absolute() else DIRETORIO_RAIZ / p

    return arq_entrada, arq_saida, arq_triagem, colunas_saida


def normalizar(texto: str | None) -> str:
    """Normaliza texto removendo acentos, pontuação e caracteres especiais."""
    if not texto or pd.isna(texto):
        return ""
    sem_acento = remover_acentos(str(texto).lower())
    return re.sub(r"[^a-z0-9\s]", "", sem_acento).strip()


def _norm_basico(texto: str | None) -> str:
    """Normaliza texto substituindo pontuação por espaços para tokenização."""
    if not texto or pd.isna(texto):
        return ""
    sem_acento = remover_acentos(str(texto).lower())
    return re.sub(r"[^a-z0-9\s]", " ", sem_acento).strip()


def extrair_marcadores_seriados(titulo: str) -> set[str]:
    """Detecta indicadores de partes, volumes, edições ou anos no título."""
    t = _norm_basico(titulo)
    padroes = (
        r"\b(?:parte|part|pt|vol|volume|v|etapa|fase|capitulo|cap|ed|edicao|tomo|t)\s*([ivxlcdm]+|\d+)\b",
        r"\b([ivxlcdm]{1,5}|\d{1,2})\s*(?:parte|etapa|fase|edicao)\b",
        r"\b(20\d{2})\b",
    )
    marcadores: set[str] = set()
    for padrao in padroes:
        for m in re.finditer(padrao, t):
            marcadores.add(m.group(0).strip())
    return marcadores


def extrair_primeiro_sobrenome(autores: str | None) -> str:
    """Extrai o sobrenome normalizado do primeiro autor listado."""
    if not autores or pd.isna(autores):
        return ""
    primeiro_autor = str(autores).split(";")[0].strip()
    if "," in primeiro_autor:
        sobrenome = primeiro_autor.split(",")[0].strip()
    else:
        partes = primeiro_autor.split()
        sobrenome = partes[-1] if partes else ""
    return normalizar(sobrenome)


def extrair_titulo_principal(titulo: str) -> str:
    """Remove subtítulos após ``:`` ou travessão para ampliar a revocação."""
    partes = re.split(r":|\s-\s|\s–\s", titulo, maxsplit=1)
    principal = partes[0].strip()
    return principal if len(principal) >= 20 else titulo


def limpar_celula_md(texto: str | None) -> str:
    """Formata valor textual para exibição segura em tabelas Markdown."""
    if (
        not texto
        or pd.isna(texto)
        or str(texto).strip().lower() in {"", "nan", "none"}
    ):
        return "Vazio"
    return re.sub(r"\s+", " ", str(texto).replace("|", "\\|")).strip()


def carregar_blacklist(
    arquivo_blacklist: Path = ARQUIVO_BLACKLIST_ENRIQUECIMENTO,
) -> dict[str, str]:
    """Carrega os identificadores bloqueados na blacklist de enriquecimento."""
    if not arquivo_blacklist.exists():
        return {}
    try:
        dados = json.loads(arquivo_blacklist.read_text(encoding="utf-8"))
        bloqueados = dados.get("ids_bloqueados", {})
        if isinstance(bloqueados, list):
            return {str(i): "Bloqueado manualmente" for i in bloqueados}
        return bloqueados
    except Exception:
        return {}


def carregar_mapa_triagem(arq_triagem: Path) -> dict[str, str]:
    """Mapeia ``id_ref`` para ``status_triagem`` a partir do CSV de triagem."""
    if not arq_triagem.exists():
        return {}
    try:
        df_tri = pd.read_csv(
            arq_triagem,
            sep=",",
            encoding="utf-8",
            dtype=str,
            keep_default_na=False,
        ).fillna("")
        if {"id_ref", "status_triagem"}.issubset(df_tri.columns):
            return dict(
                zip(
                    df_tri["id_ref"].str.strip(),
                    df_tri["status_triagem"].str.strip(),
                )
            )
    except Exception:
        pass
    return {}


def calcular_similaridade(t1: str, t2: str) -> float:
    """Calcula similaridade lexical entre dois títulos combinando difflib e contenção."""
    s1, s2 = normalizar(t1), normalizar(t2)
    if not s1 or not s2:
        return 0.0

    ratio = SequenceMatcher(None, s1, s2).ratio()

    if extrair_marcadores_seriados(t1) == extrair_marcadores_seriados(t2):
        palavras_1 = {p for p in s1.split() if len(p) > 2}
        palavras_2 = {p for p in s2.split() if len(p) > 2}
        if len(palavras_1) >= 4 and len(palavras_2) >= 4:
            intersecao = len(palavras_1.intersection(palavras_2))
            containment = intersecao / min(len(palavras_1), len(palavras_2))
            if containment >= 0.85:
                ratio = max(ratio, containment * 0.90)

    return ratio


def validar_match_bibliografico(
    titulo_local: str,
    titulo_api: str,
    sim_titulo: float,
    ano_local: str = "",
    ano_api: int | str | None = None,
    autores_local: str = "",
    autores_api: list[str] | str = "",
    limiar_base: float = LIMIAR_SIMILARIDADE,
    limiar_sem_autor: float = 0.92,
    tolerancia_anos: int = 1,
) -> bool:
    """Valida se a obra retornada pela API corresponde ao registro local."""
    if not titulo_api:
        return False

    if extrair_marcadores_seriados(
        titulo_local
    ) != extrair_marcadores_seriados(titulo_api):
        return False

    ano_loc_str = re.sub(r"\D", "", str(ano_local or ""))
    ano_api_str = re.sub(r"\D", "", str(ano_api or ""))
    if len(ano_loc_str) == 4 and len(ano_api_str) == 4:
        if abs(int(ano_loc_str) - int(ano_api_str)) > tolerancia_anos:
            return False

    sobrenomes_loc = extrair_sobrenomes(autores_local)
    if isinstance(autores_api, list):
        autores_api_fmt = "; ".join(str(a) for a in autores_api if a)
    else:
        autores_api_fmt = str(autores_api or "")
    sobrenomes_api = extrair_sobrenomes(autores_api_fmt)

    if sobrenomes_loc and sobrenomes_api:
        if not sobrenomes_loc.intersection(sobrenomes_api):
            return False
        limiar_efetivo = limiar_base
    else:
        limiar_efetivo = max(limiar_base, limiar_sem_autor)

    return sim_titulo >= limiar_efetivo


def consultar_por_doi(
    http: ClienteHTTPResiliente,
    doi: str,
    params_cfg: ParametrosEnriquecimento = ParametrosEnriquecimento(),
    logger: logging.Logger | None = None,
) -> dict[str, object] | None:
    """Recupera metadados oficiais diretamente pelo DOI na API Crossref."""
    log = logger or obter_logger("enriquecer_metadados", familia="01")
    url = f"https://api.crossref.org/works/{doi}"
    try:
        dados = http.get_json(url, timeout=params_cfg.timeout_http)
        if not dados:
            return None
        item = dados.get("message", {})
        containers = item.get("container-title") or []
        veiculo = containers[0] if containers else ""

        ano = None
        issued = item.get("issued", {}).get("date-parts", [])
        if issued and issued[0]:
            ano = issued[0][0]

        return {
            "fonte_api": "Crossref (DOI Direto)",
            "similaridade": 1.0,
            "veiculo": veiculo,
            "doi_ou_url": f"https://doi.org/{doi}",
            "ano": ano,
        }
    except requests.RequestException as exc:
        log.debug("Falha HTTP ao consultar DOI '%s' no Crossref: %s", doi, exc)
        return None


def consultar_openalex(
    http: ClienteHTTPResiliente,
    titulo: str,
    sobrenome_autor: str = "",
    ano_local: str = "",
    autores_local: str = "",
    params_cfg: ParametrosEnriquecimento = ParametrosEnriquecimento(),
    logger: logging.Logger | None = None,
) -> dict[str, object] | None:
    """Consulta metadados bibliográficos na API OpenAlex em múltiplas etapas."""
    log = logger or obter_logger("enriquecer_metadados", familia="01")
    url = "https://api.openalex.org/works"
    queries: list[tuple[str, str]] = []
    if sobrenome_autor:
        queries.append((f"{titulo} {sobrenome_autor}".strip(), "OpenAlex"))
    queries.append((titulo, "OpenAlex (sem autor)"))

    titulo_curto = extrair_titulo_principal(titulo)
    if titulo_curto != titulo:
        queries.append((titulo_curto, "OpenAlex (título curto)"))

    for query, label_fonte in queries:
        params: dict[str, str | int] = {
            "search": query,
            "per-page": params_cfg.max_resultados_api,
        }
        if params_cfg.email_contato:
            params["mailto"] = params_cfg.email_contato

        try:
            dados = http.get_json(
                url, params=params, timeout=params_cfg.timeout_http
            )
            if not dados:
                continue
            resultados = dados.get("results", [])
            melhor_match: dict[str, object] | None = None
            maior_sim = 0.0

            for item in resultados:
                titulo_api = item.get("title") or ""
                sim = calcular_similaridade(titulo, titulo_api)
                ano_api = item.get("publication_year")
                autores_api = [
                    a.get("author", {}).get("display_name", "")
                    for a in item.get("authorships", [])
                    if a.get("author", {}).get("display_name")
                ]

                if (
                    validar_match_bibliografico(
                        titulo_local=titulo,
                        titulo_api=titulo_api,
                        sim_titulo=sim,
                        ano_local=ano_local,
                        ano_api=ano_api,
                        autores_local=autores_local,
                        autores_api=autores_api,
                        limiar_base=params_cfg.limiar_similaridade,
                        limiar_sem_autor=params_cfg.limiar_sem_autor,
                        tolerancia_anos=params_cfg.tolerancia_anos,
                    )
                    and sim > maior_sim
                ):
                    local = item.get("primary_location") or {}
                    fonte = local.get("source") or {}
                    veiculo = fonte.get("display_name") or ""
                    doi = (
                        item.get("doi") or local.get("landing_page_url") or ""
                    )

                    maior_sim = sim
                    melhor_match = {
                        "fonte_api": label_fonte,
                        "similaridade": sim,
                        "veiculo": veiculo,
                        "doi_ou_url": doi,
                        "ano": ano_api,
                    }
            if melhor_match:
                return melhor_match
        except requests.RequestException as exc:
            log.debug("Falha HTTP na consulta '%s': %s", label_fonte, exc)
            continue

    return None


def consultar_crossref(
    http: ClienteHTTPResiliente,
    titulo: str,
    sobrenome_autor: str = "",
    ano_local: str = "",
    autores_local: str = "",
    params_cfg: ParametrosEnriquecimento = ParametrosEnriquecimento(),
    logger: logging.Logger | None = None,
) -> dict[str, object] | None:
    """Consulta metadados bibliográficos na API Crossref por título e autor."""
    log = logger or obter_logger("enriquecer_metadados", familia="01")
    url = "https://api.crossref.org/works"
    tentativas: list[tuple[str, str, str]] = []
    if sobrenome_autor:
        tentativas.append((titulo, sobrenome_autor, "Crossref"))
    tentativas.append((titulo, "", "Crossref (sem autor)"))

    titulo_curto = extrair_titulo_principal(titulo)
    if titulo_curto != titulo:
        tentativas.append((titulo_curto, "", "Crossref (título curto)"))

    for q_titulo, q_autor, label_fonte in tentativas:
        params: dict[str, str | int] = {
            "query.title": q_titulo,
            "rows": params_cfg.max_resultados_api,
        }
        if params_cfg.email_contato:
            params["mailto"] = params_cfg.email_contato
        if q_autor:
            params["query.author"] = q_autor

        try:
            dados = http.get_json(
                url, params=params, timeout=params_cfg.timeout_http
            )
            if not dados:
                continue
            itens = dados.get("message", {}).get("items", [])
            melhor_match: dict[str, object] | None = None
            maior_sim = 0.0

            for item in itens:
                titulos_api = item.get("title") or []
                if not titulos_api:
                    continue
                titulo_api = titulos_api[0]
                sim = calcular_similaridade(titulo, titulo_api)

                ano_api = None
                issued = item.get("issued", {}).get("date-parts", [])
                if issued and issued[0]:
                    ano_api = issued[0][0]

                autores_api = [
                    f"{a.get('family', '')}, {a.get('given', '')}".strip(", ")
                    for a in item.get("author", [])
                    if a.get("family")
                ]

                if (
                    validar_match_bibliografico(
                        titulo_local=titulo,
                        titulo_api=titulo_api,
                        sim_titulo=sim,
                        ano_local=ano_local,
                        ano_api=ano_api,
                        autores_local=autores_local,
                        autores_api=autores_api,
                        limiar_base=params_cfg.limiar_similaridade,
                        limiar_sem_autor=params_cfg.limiar_sem_autor,
                        tolerancia_anos=params_cfg.tolerancia_anos,
                    )
                    and sim > maior_sim
                ):
                    containers = item.get("container-title") or []
                    veiculo = containers[0] if containers else ""
                    doi_raw = item.get("DOI") or ""
                    doi = f"https://doi.org/{doi_raw}" if doi_raw else ""

                    maior_sim = sim
                    melhor_match = {
                        "fonte_api": label_fonte,
                        "similaridade": sim,
                        "veiculo": veiculo,
                        "doi_ou_url": doi,
                        "ano": ano_api,
                    }
            if melhor_match:
                return melhor_match
        except requests.RequestException as exc:
            log.debug("Falha HTTP na consulta '%s': %s", label_fonte, exc)
            continue

    return None


def consultar_semantic_scholar(
    http: ClienteHTTPResiliente,
    titulo: str,
    ano_local: str = "",
    autores_local: str = "",
    params_cfg: ParametrosEnriquecimento = ParametrosEnriquecimento(),
    logger: logging.Logger | None = None,
) -> dict[str, object] | None:
    """Consulta a API pública do Semantic Scholar para anais e PDFs abertos."""
    log = logger or obter_logger("enriquecer_metadados", familia="01")
    url = "https://api.semanticscholar.org/graph/v1/paper/search"
    params: dict[str, str | int] = {
        "query": titulo,
        "limit": params_cfg.max_resultados_api,
        "fields": "title,year,venue,authors,externalIds,url,openAccessPdf",
    }
    try:
        dados = http.get_json(
            url, params=params, timeout=params_cfg.timeout_http
        )
        if not dados:
            return None

        resultados = dados.get("data", [])
        melhor_match: dict[str, object] | None = None
        maior_sim = 0.0

        for item in resultados:
            titulo_api = item.get("title") or ""
            sim = calcular_similaridade(titulo, titulo_api)
            ano_api = item.get("year")
            autores_api = [
                a.get("name", "")
                for a in item.get("authors", [])
                if a.get("name")
            ]

            if (
                validar_match_bibliografico(
                    titulo_local=titulo,
                    titulo_api=titulo_api,
                    sim_titulo=sim,
                    ano_local=ano_local,
                    ano_api=ano_api,
                    autores_local=autores_local,
                    autores_api=autores_api,
                    limiar_base=params_cfg.limiar_similaridade,
                    limiar_sem_autor=params_cfg.limiar_sem_autor,
                    tolerancia_anos=params_cfg.tolerancia_anos,
                )
                and sim > maior_sim
            ):
                veiculo = item.get("venue") or ""
                ext_ids = item.get("externalIds") or {}
                doi_raw = ext_ids.get("DOI")
                pdf_info = item.get("openAccessPdf") or {}

                if doi_raw:
                    link = f"https://doi.org/{doi_raw}"
                elif pdf_info.get("url"):
                    link = pdf_info["url"]
                else:
                    link = item.get("url") or ""

                maior_sim = sim
                melhor_match = {
                    "fonte_api": "Semantic Scholar",
                    "similaridade": sim,
                    "veiculo": veiculo,
                    "doi_ou_url": link,
                    "ano": ano_api,
                }
        return melhor_match
    except requests.RequestException as exc:
        log.debug("Falha HTTP na consulta 'Semantic Scholar': %s", exc)
        return None


def consultar_core(
    http: ClienteHTTPResiliente,
    titulo: str,
    sobrenome_autor: str = "",
    ano_local: str = "",
    autores_local: str = "",
    params_cfg: ParametrosEnriquecimento = ParametrosEnriquecimento(),
    logger: logging.Logger | None = None,
) -> dict[str, object] | None:
    """Consulta a API v3 do CORE para repositórios institucionais e teses."""
    if not params_cfg.core_api_key:
        return None

    log = logger or obter_logger("enriquecer_metadados", familia="01")
    url = "https://api.core.ac.uk/v3/search/works"
    headers_core = {"Authorization": f"Bearer {params_cfg.core_api_key}"}

    queries: list[tuple[str, str]] = []
    if sobrenome_autor:
        queries.append(
            (f'title:"{titulo}" AND authors:"{sobrenome_autor}"', "CORE")
        )
    queries.append((f'title:"{titulo}"', "CORE (sem autor)"))

    for q_str, label_fonte in queries:
        params: dict[str, str | int] = {
            "q": q_str,
            "limit": params_cfg.max_resultados_api,
        }
        try:
            dados = http.get_json(
                url,
                params=params,
                headers=headers_core,
                timeout=params_cfg.timeout_http,
            )
            if not dados:
                continue

            resultados = dados.get("results", [])
            melhor_match: dict[str, object] | None = None
            maior_sim = 0.0

            for item in resultados:
                titulo_api = item.get("title") or ""
                sim = calcular_similaridade(titulo, titulo_api)
                ano_api = item.get("yearPublished")
                autores_api = [
                    a.get("name", "") if isinstance(a, dict) else str(a)
                    for a in item.get("authors", [])
                ]

                if (
                    validar_match_bibliografico(
                        titulo_local=titulo,
                        titulo_api=titulo_api,
                        sim_titulo=sim,
                        ano_local=ano_local,
                        ano_api=ano_api,
                        autores_local=autores_local,
                        autores_api=autores_api,
                        limiar_base=params_cfg.limiar_similaridade,
                        limiar_sem_autor=params_cfg.limiar_sem_autor,
                        tolerancia_anos=params_cfg.tolerancia_anos,
                    )
                    and sim > maior_sim
                ):
                    journals = item.get("journals") or []
                    repos = item.get("dataProviders") or []
                    if journals and journals[0].get("title"):
                        veiculo = journals[0]["title"]
                    elif repos and repos[0].get("name"):
                        veiculo = repos[0]["name"]
                    else:
                        veiculo = item.get("publisher") or ""

                    doi_raw = item.get("doi") or ""
                    links_arr = item.get("links") or []
                    url_repo = next(
                        (
                            l.get("url")
                            for l in links_arr
                            if l.get("type") == "display"
                        ),
                        "",
                    )

                    if doi_raw:
                        link = (
                            doi_raw
                            if doi_raw.startswith("http")
                            else f"https://doi.org/{doi_raw}"
                        )
                    elif item.get("downloadUrl"):
                        link = item["downloadUrl"]
                    else:
                        link = url_repo

                    maior_sim = sim
                    melhor_match = {
                        "fonte_api": label_fonte,
                        "similaridade": sim,
                        "veiculo": veiculo,
                        "doi_ou_url": link,
                        "ano": ano_api,
                    }
            if melhor_match:
                return melhor_match
        except requests.RequestException as exc:
            log.debug("Falha HTTP na consulta '%s': %s", label_fonte, exc)
            continue

    return None


def mesclar_match(
    atual: dict[str, object] | None, novo: dict[str, object] | None
) -> dict[str, object] | None:
    """Combina metadados complementares obtidos de diferentes provedores."""
    if not novo:
        return atual
    if not atual:
        return novo

    adicionou_algo = False
    if not atual.get("veiculo") and novo.get("veiculo"):
        atual["veiculo"] = novo["veiculo"]
        adicionou_algo = True
    if not atual.get("doi_ou_url") and novo.get("doi_ou_url"):
        atual["doi_ou_url"] = novo["doi_ou_url"]
        adicionou_algo = True
    if not atual.get("ano") and novo.get("ano"):
        atual["ano"] = novo["ano"]
        adicionou_algo = True

    fonte_nova = str(novo.get("fonte_api", ""))
    fonte_atual = str(atual.get("fonte_api", ""))
    if adicionou_algo and fonte_nova not in fonte_atual:
        atual["fonte_api"] = f"{fonte_atual} + {fonte_nova}"
    return atual


def consultar_apis_cascata(
    http: ClienteHTTPResiliente,
    titulo: str,
    autores: str,
    sobrenome: str,
    ano_atual: str,
    link_atual: str,
    precisa_veiculo: bool,
    precisa_link: bool,
    precisa_ano: bool,
    params_cfg: ParametrosEnriquecimento = ParametrosEnriquecimento(),
    logger: logging.Logger | None = None,
) -> tuple[dict[str, object] | None, list[str]]:
    """Executa consultas em cascata nas APIs acadêmicas até preencher lacunas."""
    match: dict[str, object] | None = None
    apis_consultadas: list[str] = []

    def falta_algo(m: dict[str, object] | None) -> bool:
        if not m:
            return True
        return (
            (precisa_veiculo and not m.get("veiculo"))
            or (precisa_link and not m.get("doi_ou_url"))
            or (precisa_ano and not m.get("ano"))
        )

    doi_existente = extrair_doi_puro(link_atual)
    if doi_existente:
        apis_consultadas.append("Crossref (DOI)")
        match = mesclar_match(
            match,
            consultar_por_doi(
                http, doi_existente, params_cfg, logger=logger
            ),
        )

    if falta_algo(match):
        apis_consultadas.append("OpenAlex")
        match = mesclar_match(
            match,
            consultar_openalex(
                http,
                titulo,
                sobrenome,
                ano_local=ano_atual,
                autores_local=autores,
                params_cfg=params_cfg,
                logger=logger,
            ),
        )

    if falta_algo(match):
        apis_consultadas.append("Crossref")
        match = mesclar_match(
            match,
            consultar_crossref(
                http,
                titulo,
                sobrenome,
                ano_local=ano_atual,
                autores_local=autores,
                params_cfg=params_cfg,
                logger=logger,
            ),
        )

    if falta_algo(match):
        apis_consultadas.append("Semantic Scholar")
        match = mesclar_match(
            match,
            consultar_semantic_scholar(
                http,
                titulo,
                ano_local=ano_atual,
                autores_local=autores,
                params_cfg=params_cfg,
                logger=logger,
            ),
        )

    if params_cfg.core_api_key and falta_algo(match):
        apis_consultadas.append("CORE")
        match = mesclar_match(
            match,
            consultar_core(
                http,
                titulo,
                sobrenome,
                ano_local=ano_atual,
                autores_local=autores,
                params_cfg=params_cfg,
                logger=logger,
            ),
        )

    return match, apis_consultadas


def carregar_base_enriquecimento(
    arq_entrada: Path, arq_saida: Path, colunas_saida: list[str]
) -> pd.DataFrame:
    """Carrega a base de entrada e preserva enriquecimentos anteriores."""
    df_bruto = pd.read_csv(
        arq_entrada,
        sep=",",
        encoding="utf-8",
        dtype=str,
        keep_default_na=False,
    ).fillna("")
    df_bruto["id_ref"] = df_bruto["id_ref"].str.strip()

    for col in colunas_saida:
        if col not in df_bruto.columns:
            df_bruto[col] = ""

    df_base = df_bruto[colunas_saida].copy()

    if not arq_saida.exists():
        return df_base

    df_enr = pd.read_csv(
        arq_saida,
        sep=",",
        encoding="utf-8",
        dtype=str,
        keep_default_na=False,
    ).fillna("")
    if "id_ref" not in df_enr.columns:
        return df_base

    df_enr["id_ref"] = df_enr["id_ref"].str.strip()
    df_base_idx = df_base.set_index("id_ref")
    df_enr_idx = df_enr[~df_enr["id_ref"].duplicated()].set_index("id_ref")

    for col in df_base_idx.columns:
        if col != "id_ref":
            df_base_idx[col] = df_base_idx[col].apply(
                lambda x: (
                    ""
                    if str(x).strip().lower()
                    in {"n/a", "nan", "none", "null"}
                    else str(x).strip()
                )
            )

    campos_enriqueciveis = (
        "veiculo_publicacao",
        "doi_ou_url",
        "ano",
        "resumo",
    )
    ids_comuns = df_base_idx.index.intersection(df_enr_idx.index)

    for col in campos_enriqueciveis:
        if col in df_base_idx.columns and col in df_enr_idx.columns:
            valores_enr = df_enr_idx.loc[ids_comuns, col]
            mask_valido = valores_enr.apply(_eh_valor_valido)
            ids_para_herdar = valores_enr[mask_valido].index
            for id_h in ids_para_herdar:
                if col == "veiculo_publicacao":
                    if not _eh_veiculo_valido(df_base_idx.at[id_h, col]):
                        df_base_idx.at[id_h, col] = valores_enr.at[id_h].strip()
                elif not _eh_valor_valido(df_base_idx.at[id_h, col]):
                    df_base_idx.at[id_h, col] = valores_enr.at[id_h].strip()

    return df_base_idx.reset_index()[colunas_saida]


def gerar_relatorio_enriquecimento(
    nome_entrada: str,
    total_consultados: int,
    ignorados_cache: int,
    alteracoes: list[dict[str, str]],
    nao_encontrados: list[dict[str, str]],
    limiar_similaridade: float = LIMIAR_SIMILARIDADE,
    caminho_log: Path = ARQUIVO_LOG,
) -> None:
    """Grava o relatório estruturado de enriquecimento em Markdown."""
    agora = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")

    linhas_log = [
        "# Relatório de Enriquecimento Automático de Metadados",
        "",
        f"- **Data/Hora da Execução:** `{agora}`",
        f"- **Base de entrada:** `dados/{nome_entrada}`",
        f"- **Limiar de similaridade:** `{limiar_similaridade * 100:.0f}%`",
        f"- **Registros incompletos consultados:** `{total_consultados}`",
        f"- **Registros pulados (Cache Negativo):** `{ignorados_cache}`",
        f"- **Registros enriquecidos nesta execução:** `{len(alteracoes)}`",
        f"- **Registros pendentes (consulta manual):** `{len(nao_encontrados)}`",
        "",
        "## 1. Registros Enriquecidos Automaticamente",
        "",
    ]

    if alteracoes:
        linhas_log.extend(
            [
                "| ID | Status Triagem | Fonte API | Similaridade | Campos Atualizados |",
                "| :--- | :---: | :--- | :---: | :--- |",
            ]
        )
        for item in alteracoes:
            linhas_log.append(
                f"| `{item['id_ref']}` | {item['status']} | {item['fonte']} | "
                f"{item['sim']} | {item['detalhes']} |"
            )
    else:
        linhas_log.append("Nenhum novo campo enriquecido nesta rodada.")

    linhas_log.extend(
        [
            "",
            "## 2. Registros Não Determinados (Base para Consulta Manual)",
            "",
        ]
    )

    if nao_encontrados:
        linhas_log.extend(
            [
                "| ID | Título | Autores | Veículo Atual | APIs Consultadas | Busca Rápida |",
                "| :--- | :--- | :--- | :--- | :--- | :---: |",
            ]
        )
        for item in nao_encontrados:
            linhas_log.append(
                f"| `{item['id_ref']}` | {item['titulo']} | {item['autores']} | "
                f"{item['veiculo_publicacao']} | {item['apis_consultadas']} | {item['link_busca']} |"
            )
    else:
        linhas_log.append(
            "Todos os registros consultados foram resolvidos automaticamente."
        )

    salvar_texto_atomico("\n".join(linhas_log) + "\n", caminho_log)


def executar(
    config: ConfigGlobal = CONFIG,
    dry_run: bool = False,
    *,
    entrada: str | None = None,
    forcar_reconsulta: bool = False,
    criar_backup: bool = True,
    http_client: ClienteHTTPResiliente | None = None,
    cache_negativo: CacheNegativo | None = None,
    arquivo_saida_override: Path | None = None,
    arquivo_log_override: Path | None = None,
    arquivo_blacklist_override: Path | None = None,
) -> ResultadoEtapa:
    """Executa o enriquecimento de metadados via APIs seguindo ``EtapaPipeline``."""
    logger = obter_logger("enriquecer_metadados", familia="01")
    resultado = ResultadoEtapa(
        etapa="enriquecer_metadados",
        familia="01",
        dry_run=dry_run,
    )

    params_cfg = ParametrosEnriquecimento.a_partir_config(config)
    arq_entrada, arq_saida_padrao, arq_triagem, colunas_saida = (
        carregar_config_execucao(entrada)
    )
    arq_saida = arquivo_saida_override or arq_saida_padrao
    arq_log = arquivo_log_override or ARQUIVO_LOG
    arq_blacklist = arquivo_blacklist_override or ARQUIVO_BLACKLIST_ENRIQUECIMENTO

    registrar_separador_etapa(
        logger,
        "Enriquecimento Automático de Metadados via APIs",
        dry_run=dry_run,
    )
    logger.debug(
        "Parâmetros ativos: entrada='%s', saida='%s', limiar_sim=%.2f, "
        "limiar_sem_autor=%.2f, timeout=%ds, core_api=%s, forcar_reconsulta=%s",
        arq_entrada.name,
        arq_saida.name,
        params_cfg.limiar_similaridade,
        params_cfg.limiar_sem_autor,
        params_cfg.timeout_http,
        "ativa" if params_cfg.core_api_key else "inativa",
        forcar_reconsulta,
    )

    if not arq_entrada.exists():
        msg_erro = (
            f"Base de entrada para enriquecimento não encontrada: `{arq_entrada}`."
        )
        resultado.registrar_erro(msg_erro)
        resultado.mensagem = (
            "Enriquecimento abortado: arquivo de identificação ausente."
        )
        logger.error("%s", msg_erro)
        return resultado

    try:
        df_out = carregar_base_enriquecimento(
            arq_entrada, arq_saida, colunas_saida
        )
    except Exception as exc:
        msg_erro = f"Falha ao carregar `{arq_entrada.name}`: {exc}"
        resultado.registrar_erro(msg_erro)
        resultado.mensagem = (
            "Enriquecimento abortado por erro de leitura na base de entrada."
        )
        logger.error("%s", msg_erro)
        return resultado

    cache_neg = cache_negativo or CacheNegativo(
        etapa="enriquecer_metadados", ativo=not forcar_reconsulta
    )
    mapa_triagem = carregar_mapa_triagem(arq_triagem)
    http = http_client or ClienteHTTPResiliente.obter_instancia()
    blacklist = carregar_blacklist(arq_blacklist)

    logger.debug(
        "Base carregada (%d registros); blacklist=%d item(ns); triagem_mapeada=%d.",
        len(df_out),
        len(blacklist),
        len(mapa_triagem),
    )

    alteracoes: list[dict[str, str]] = []
    nao_encontrados: list[dict[str, str]] = []
    total_consultados = 0
    ignorados_cache = 0
    ignorados_blacklist = 0

    try:
        for idx, row in df_out.iterrows():
            if (
                not dry_run
                and total_consultados > 0
                and total_consultados % BATCH_SALVAMENTO_ENRIQUECIMENTO == 0
            ):
                salvar_csv_atomico(
                    df_out[colunas_saida], arq_saida, criar_backup=False
                )
                cache_neg.salvar()
                logger.debug(
                    "Checkpoint periódico salvo após %d registro(s) consultado(s).",
                    total_consultados,
                )

            id_ref = row["id_ref"]

            if id_ref in blacklist:
                ignorados_blacklist += 1
                logger.debug(
                    "[%s] Ignorado (Blacklist): %s", id_ref, blacklist[id_ref]
                )
                continue

            titulo = str(row["titulo"]).strip()
            autores = str(row.get("autores", "")).strip()
            sobrenome = extrair_primeiro_sobrenome(autores)
            veiculo_atual = str(row.get("veiculo_publicacao", "")).strip()
            link_atual = str(row.get("doi_ou_url", "")).strip()
            ano_atual = str(row.get("ano", "")).strip()

            precisa_veiculo = not _eh_veiculo_valido(veiculo_atual)
            precisa_link = not _eh_valor_valido(link_atual)
            precisa_ano = not _eh_valor_valido(ano_atual)

            if not (precisa_veiculo or precisa_link or precisa_ano):
                continue
            if "codificação corrompida" in titulo.lower() or len(titulo) < 10:
                logger.debug(
                    "[%s] Ignorado por título curto ou corrompido: '%s'",
                    id_ref,
                    titulo,
                )
                continue

            assinatura = gerar_assinatura_registro(
                {
                    "titulo": titulo,
                    "autores": autores,
                    "ano": ano_atual,
                    "veiculo_publicacao": veiculo_atual,
                    "doi_ou_url": link_atual,
                }
            )

            if cache_neg.deve_pular(id_ref, assinatura):
                ignorados_cache += 1
                logger.debug("[%s] Pulado via cache negativo.", id_ref)
                continue

            total_consultados += 1
            logger.info(
                "[%s] Consultando metadados (%s): %s",
                id_ref,
                ",".join(
                    c
                    for c, flag in (
                        ("veículo", precisa_veiculo),
                        ("DOI/link", precisa_link),
                        ("ano", precisa_ano),
                    )
                    if flag
                ),
                titulo[:70],
            )

            match, apis_consultadas = consultar_apis_cascata(
                http=http,
                titulo=titulo,
                autores=autores,
                sobrenome=sobrenome,
                ano_atual=ano_atual,
                link_atual=link_atual,
                precisa_veiculo=precisa_veiculo,
                precisa_link=precisa_link,
                precisa_ano=precisa_ano,
                params_cfg=params_cfg,
                logger=logger,
            )

            enriquecido = False
            if match:
                campos_atualizados: list[str] = []
                if precisa_veiculo and match.get("veiculo"):
                    veiculo_limpo = limpar_texto_bibliografico(
                        str(match["veiculo"])
                    )
                    if (
                        veiculo_limpo
                        and _eh_veiculo_valido(veiculo_limpo)
                        and veiculo_limpo.lower() != veiculo_atual.lower()
                    ):
                        df_out.at[idx, "veiculo_publicacao"] = veiculo_limpo
                        campos_atualizados.append(
                            f"Veículo: {veiculo_atual or 'Vazio'} → {veiculo_limpo}"
                        )
                if precisa_link and match.get("doi_ou_url"):
                    link_limpo = normalizar_doi_ou_url(
                        str(match["doi_ou_url"])
                    )
                    if link_limpo and link_limpo != link_atual:
                        df_out.at[idx, "doi_ou_url"] = link_limpo
                        campos_atualizados.append(f"Link: {link_limpo}")
                if precisa_ano and match.get("ano"):
                    ano_limpo = normalizar_ano(str(match["ano"]))
                    if (
                        ano_limpo
                        and ano_limpo != "XXXX"
                        and ano_limpo != ano_atual
                    ):
                        df_out.at[idx, "ano"] = ano_limpo
                        campos_atualizados.append(f"Ano: {ano_limpo}")

                if campos_atualizados:
                    enriquecido = True
                    sim_val = float(match.get("similaridade", 0.0))
                    detalhes_str = " ; ".join(campos_atualizados)
                    logger.info(
                        "[%s] Enriquecido via %s (sim=%.1f%%): %s",
                        id_ref,
                        match["fonte_api"],
                        sim_val * 100.0,
                        detalhes_str,
                    )
                    alteracoes.append(
                        {
                            "id_ref": id_ref,
                            "status": mapa_triagem.get(id_ref, "N/A"),
                            "fonte": str(match["fonte_api"]),
                            "sim": f"{sim_val * 100:.1f}%",
                            "detalhes": detalhes_str,
                        }
                    )

            if enriquecido:
                if not dry_run:
                    cache_neg.limpar_registro(id_ref)
            else:
                logger.debug(
                    "[%s] Nenhum novo metadado encontrado (APIs: %s).",
                    id_ref,
                    ", ".join(apis_consultadas),
                )
                if not dry_run:
                    cache_neg.registrar_falha(
                        id_ref, assinatura, motivo="sem_novos_metadados"
                    )
                query_scholar = quote_plus(f'"{titulo}" {sobrenome}'.strip())
                url_scholar = (
                    f"https://scholar.google.com/scholar?q={query_scholar}"
                )
                nao_encontrados.append(
                    {
                        "id_ref": id_ref,
                        "titulo": limpar_celula_md(titulo),
                        "autores": limpar_celula_md(autores),
                        "veiculo_publicacao": limpar_celula_md(veiculo_atual),
                        "apis_consultadas": ", ".join(apis_consultadas),
                        "link_busca": f"[Buscar no Scholar]({url_scholar})",
                    }
                )
    finally:
        if not dry_run:
            cache_neg.salvar()

    if not dry_run:
        salvar_csv_atomico(
            df_out[colunas_saida], arq_saida, criar_backup=criar_backup
        )
        gerar_relatorio_enriquecimento(
            nome_entrada=arq_entrada.name,
            total_consultados=total_consultados,
            ignorados_cache=ignorados_cache,
            alteracoes=alteracoes,
            nao_encontrados=nao_encontrados,
            limiar_similaridade=params_cfg.limiar_similaridade,
            caminho_log=arq_log,
        )
        resultado.registrar_artefato(arq_saida)
        resultado.registrar_artefato(arq_log)
        logger.info(
            "Artefatos salvos: '%s' e '%s'.", arq_saida, arq_log
        )

    resultado.registrar_metrica("registros_totais", len(df_out))
    resultado.registrar_metrica("registros_consultados", total_consultados)
    resultado.registrar_metrica("registros_enriquecidos", len(alteracoes))
    resultado.registrar_metrica("registros_pendentes_manual", len(nao_encontrados))
    resultado.registrar_metrica("ignorados_cache_negativo", ignorados_cache)
    resultado.registrar_metrica("ignorados_blacklist", ignorados_blacklist)

    if nao_encontrados:
        msg_alerta = (
            f"{len(nao_encontrados)} registro(s) permanecem com metadados incompletos "
            "para revisão manual (veja `logs/relatorio_enriquecimento.md`)."
        )
        resultado.registrar_alerta(msg_alerta)
        resultado.codigo_retorno = CodigoRetorno.ALERTA_NAO_BLOQUEANTE
        logger.warning("%s", msg_alerta)

    modo = "Simulação (dry-run)" if dry_run else "Enriquecimento"
    resultado.mensagem = (
        f"{modo} concluído: {len(alteracoes)}/{total_consultados} registros enriquecidos "
        f"({ignorados_cache} pulados via cache negativo; {len(nao_encontrados)} pendentes)."
    )
    logger.info("%s", resultado.mensagem)
    return resultado


def main() -> None:
    """Ponto de entrada CLI seguindo o contrato padrão do pipeline."""
    parser = argparse.ArgumentParser(
        description="Enriquece metadados bibliográficos via APIs."
    )
    parser.add_argument(
        "--entrada",
        type=str,
        default=None,
        help=(
            "Caminho alternativo para o CSV de entrada "
            "(padrão: 01_identificacao_unica.csv se existir)."
        ),
    )
    parser.add_argument(
        "--forcar-reconsulta",
        action="store_true",
        help="Ignora o cache negativo e reconsulta todos os registros incompletos.",
    )
    parser.add_argument(
        "--sem-backup",
        action="store_true",
        help="Não gera cópias de segurança (.bak) antes de sobrescrever o CSV.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Executa as consultas em memória sem gravar CSV, cache ou relatório.",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Emite o resultado estruturado da etapa em formato JSON.",
    )
    args = parser.parse_args()

    executar_cli_etapa(
        lambda config, dry_run: executar(
            config=config,
            dry_run=dry_run,
            entrada=args.entrada,
            forcar_reconsulta=args.forcar_reconsulta,
            criar_backup=not args.sem_backup,
        ),
        etapa="enriquecer_metadados",
        familia="01",
        dry_run=args.dry_run,
        emitir_json=args.json,
    )


if __name__ == "__main__":
    main()
