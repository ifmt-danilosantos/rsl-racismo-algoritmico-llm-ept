#!/usr/bin/env python3
"""Extrai resumos e palavras-chave faltantes para consolidar a Família 01 da RSL.

Este módulo executa a recuperação incremental e multi-fonte de resumos
(*abstracts*) e palavras-chave (*keywords*) para os registros bibliográficos
da Revisão Sistemática da Literatura (protocolo PRISMA), produzindo a tabela
consolidada ``01_identificacao_completa.csv`` a partir da base enriquecida.

Implementa o contrato padrão ``EtapaPipeline`` (``executar(config, dry_run) ->
ResultadoEtapa``) e o sistema unificado de logging (``obter_logger``),
emitindo métricas estruturadas, alertas não-bloqueantes (código 2), erros
bloqueantes (código 1) e suporte completo a execução simulada (``--dry-run``)
e saída JSON (``--json``).

As etapas executadas pelo fluxo incluem:
    1. Leitura dos caminhos e esquemas de colunas a partir de
       ``datapackage.json`` (com fallback para os caminhos padrão em ``dados/``)
       e carregamento do cache positivo pré-existente em
       ``01_identificacao_completa.csv``.
    2. Filtragem de identificadores bloqueados em
       ``protocolo/blacklist_enriquecimento.json`` e consulta ao cache negativo
       persistente (``CacheNegativo``) para evitar requisições redundantes.
    3. Consulta em cascata apenas para os campos ainda ausentes via
       ``ClienteHTTPResiliente`` (com rate limiting adaptativo e backoff):
       - Busca direta por DOI nas APIs REST da OpenAlex e CrossRef.
       - Busca de contingência pelo título na OpenAlex com validação cruzada
         de marcadores seriados (Parte/Vol./Ed.), ano de publicação e autoria.
       - Raspagem HTML leve e limitada por tamanho (*scraping* via
         BeautifulSoup) em portais OJS, SciELO e repositórios DSpace.
    4. Higienização textual via ``base``, gravação atômica de
       ``01_identificacao_completa.csv`` e emissão de relatório técnico em
       ``logs/relatorio_resumos.md``.

Entradas:
    - ``dados/01_identificacao_bruta_enriquecido.csv`` (ou fallback para
      ``01_identificacao_unica.csv`` / ``01_identificacao_bruta.csv``).
    - ``dados/02_triagem_decisao.csv`` (opcional): Status de triagem para
      contextualização no relatório.
    - ``protocolo/blacklist_enriquecimento.json`` (opcional): Lista de IDs
      excluídos da recuperação automática.
    - ``datapackage.json`` (opcional): Definição de caminhos e ordem de colunas.

Saídas:
    - ``dados/01_identificacao_completa.csv``: Base mestre consolidada com
      resumos e palavras-chave higienizados (omitido em ``--dry-run``).
    - ``logs/relatorio_resumos.md``: Relatório quantitativo de cobertura e
      listagem de registros sem resumo recuperado (omitido em ``--dry-run``).
    - ``logs/pipeline.log``: Registro contínuo da execução via logger padrão.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from datetime import datetime, timezone
import json
import logging
import os
from pathlib import Path
import re
import sys
from typing import Any
import urllib.parse

from bs4 import BeautifulSoup
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from base import (
    ARQUIVO_BLACKLIST_ENRIQUECIMENTO,
    ARQUIVO_IDENTIFICACAO_BRUTA_PADRAO,
    ARQUIVO_IDENTIFICACAO_COMPLETA_PADRAO,
    ARQUIVO_IDENTIFICACAO_ENRIQUECIDA_PADRAO,
    ARQUIVO_IDENTIFICACAO_UNICA_PADRAO,
    ARQUIVO_TRIAGEM_DECISAO_PADRAO,
    BATCH_SALVAMENTO_ENRIQUECIMENTO,
    COLUNAS_IDENTIFICACAO_COMPLETA,
    CONFIG,
    DIRETORIO_RAIZ,
    PASTA_LOGS,
    TIMEOUT_REQUISICAO_HTTP_SEGUNDOS,
    CacheNegativo,
    ClienteHTTPResiliente,
    CodigoRetorno,
    ConfigGlobal,
    ResultadoEtapa,
    calcular_similaridade_titulos,
    executar_cli_etapa,
    extrair_doi_puro,
    extrair_sobrenomes,
    gerar_assinatura_registro,
    limpar_texto_bibliografico,
    normalizar_doi_ou_url,
    normalizar_titulo_para_match,
    obter_esquema_datapackage,
    obter_logger,
    registrar_separador_etapa,
    resolver_recurso_datapackage,
    salvar_csv_atomico,
    salvar_texto_atomico,
)

ARQUIVO_LOG: Path = PASTA_LOGS / "relatorio_resumos.md"

HEADERS_WEB: dict[str, str] = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "pt-BR,pt;q=0.9,en-US;q=0.8,en;q=0.7",
}

TIMEOUT_API: int = min(8, TIMEOUT_REQUISICAO_HTTP_SEGUNDOS)
TIMEOUT_WEB: int = min(10, TIMEOUT_REQUISICAO_HTTP_SEGUNDOS)
MAX_TAMANHO_HTML_BYTES: int = 1_500_000
CHUNK_LEITURA_HTML_BYTES: int = 65_536


@dataclass(frozen=True)
class ParametrosExtracaoResumos:
    """Parâmetros governáveis da extração de resumos e palavras-chave."""

    limiar_similaridade: float = 0.80
    limiar_sem_autor: float = 0.92
    tolerancia_anos: int = 1
    timeout_api: int = TIMEOUT_API
    timeout_web: int = TIMEOUT_WEB
    max_html_bytes: int = MAX_TAMANHO_HTML_BYTES
    min_chars_resumo: int = 120
    email_contato: str = ""

    @classmethod
    def a_partir_config(cls, config: ConfigGlobal) -> ParametrosExtracaoResumos:
        """Carrega parâmetros de ``ConfigGlobal`` e variáveis de ambiente."""
        email_env = os.getenv("EMAIL_CONTATO", "").strip()
        return cls(
            limiar_similaridade=config.get_float(
                "RESUMOS_LIMIAR_SIMILARIDADE", 0.80
            ),
            limiar_sem_autor=config.get_float(
                "RESUMOS_LIMIAR_SEM_AUTOR", 0.92
            ),
            tolerancia_anos=config.get_int("RESUMOS_TOLERANCIA_ANOS", 1),
            timeout_api=config.get_int("RESUMOS_TIMEOUT_API", TIMEOUT_API),
            timeout_web=config.get_int("RESUMOS_TIMEOUT_WEB", TIMEOUT_WEB),
            max_html_bytes=config.get_int(
                "RESUMOS_MAX_HTML_BYTES", MAX_TAMANHO_HTML_BYTES
            ),
            min_chars_resumo=config.get_int("RESUMOS_MIN_CHARS_RESUMO", 120),
            email_contato=config.get("EMAIL_CONTATO", email_env).strip(),
        )


def _resolver_caminho_opcional(valor: str | Path) -> Path:
    """Converte string ou Path em caminho absoluto ancorado em ``DIRETORIO_RAIZ``."""
    p = Path(valor)
    return p if p.is_absolute() else DIRETORIO_RAIZ / p


def carregar_config_execucao(
    caminho_entrada_cli: str | Path | None = None,
    caminho_saida_cli: str | Path | None = None,
    caminho_triagem_cli: str | Path | None = None,
) -> tuple[Path, Path, Path, list[str]]:
    """Resolve caminhos e esquema de colunas da Família 01 via ``datapackage.json``."""
    candidatos_entrada = (
        resolver_recurso_datapackage(
            "01_identificacao_bruta_enriquecido",
            ARQUIVO_IDENTIFICACAO_ENRIQUECIDA_PADRAO,
        ),
        resolver_recurso_datapackage(
            "01_identificacao_unica", ARQUIVO_IDENTIFICACAO_UNICA_PADRAO
        ),
        resolver_recurso_datapackage(
            "01_identificacao_bruta", ARQUIVO_IDENTIFICACAO_BRUTA_PADRAO
        ),
    )
    arq_entrada = next(
        (c for c in candidatos_entrada if c.exists()),
        candidatos_entrada[0],
    )
    arq_saida = resolver_recurso_datapackage(
        "01_identificacao_completa", ARQUIVO_IDENTIFICACAO_COMPLETA_PADRAO
    )
    arq_triagem = resolver_recurso_datapackage(
        "02_triagem_decisao", ARQUIVO_TRIAGEM_DECISAO_PADRAO
    )
    colunas_saida = (
        obter_esquema_datapackage("01_identificacao_completa")
        or list(COLUNAS_IDENTIFICACAO_COMPLETA)
    )

    if caminho_entrada_cli:
        arq_entrada = _resolver_caminho_opcional(caminho_entrada_cli)
    if caminho_saida_cli:
        arq_saida = _resolver_caminho_opcional(caminho_saida_cli)
    if caminho_triagem_cli:
        arq_triagem = _resolver_caminho_opcional(caminho_triagem_cli)

    return arq_entrada, arq_saida, arq_triagem, colunas_saida


def extrair_marcadores_seriados(titulo: str) -> set[str]:
    """Detecta indicadores de partes, volumes, edições ou anos no título."""
    t = normalizar_titulo_para_match(titulo)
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


def validar_match_bibliografico(
    titulo_local: str,
    titulo_api: str,
    sim_titulo: float,
    ano_local: str = "",
    ano_api: int | str | None = None,
    autores_local: str = "",
    autores_api: list[str] | str = "",
    limiar_base: float = 0.80,
    limiar_sem_autor: float = 0.92,
    tolerancia_anos: int = 1,
) -> bool:
    """Valida correspondência bibliográfica bloqueando falsos positivos de busca."""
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


def carregar_blacklist(
    caminho_blacklist: Path = ARQUIVO_BLACKLIST_ENRIQUECIMENTO,
) -> dict[str, str]:
    """Carrega o dicionário de IDs bloqueados para enriquecimento."""
    if not caminho_blacklist.exists():
        return {}
    try:
        dados = json.loads(caminho_blacklist.read_text(encoding="utf-8"))
        bloqueados = dados.get("ids_bloqueados", {})
        if isinstance(bloqueados, list):
            return {str(i): "Bloqueado manualmente" for i in bloqueados}
        return bloqueados
    except Exception:
        return {}


def carregar_mapa_triagem(arq_triagem: Path) -> dict[str, str]:
    """Carrega o mapeamento de ``id_ref`` para ``status_triagem`` da Família 02."""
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


def reconstruir_abstract_openalex(
    inverted_index: dict[str, list[int]] | None,
) -> str:
    """Reconstrói o texto contínuo do resumo a partir do índice invertido OpenAlex."""
    if not inverted_index or not isinstance(inverted_index, dict):
        return ""
    palavras_pos: list[tuple[int, str]] = []
    for palavra, posicoes in inverted_index.items():
        for pos in posicoes:
            palavras_pos.append((pos, palavra))
    palavras_pos.sort(key=lambda x: x[0])
    return limpar_texto_bibliografico(" ".join(p[1] for p in palavras_pos))


def extrair_keywords_openalex(obra: dict[str, Any]) -> str:
    """Extrai palavras-chave da obra OpenAlex com fallback para conceitos principais."""
    keywords = [
        limpar_texto_bibliografico(kw.get("display_name", ""))
        for kw in obra.get("keywords", [])
        if kw.get("display_name")
    ]
    if not keywords:
        keywords = [
            limpar_texto_bibliografico(c.get("display_name", ""))
            for c in obra.get("concepts", [])[:5]
            if c.get("display_name")
        ]
    return "; ".join(dict.fromkeys(k for k in keywords if k))


def consultar_openalex_por_doi(
    http: ClienteHTTPResiliente,
    doi: str,
    precisa_resumo: bool,
    precisa_kw: bool,
    params_cfg: ParametrosExtracaoResumos = ParametrosExtracaoResumos(),
    logger: logging.Logger | None = None,
) -> tuple[str, str]:
    """Consulta resumo e/ou palavras-chave faltantes na API OpenAlex via DOI."""
    log = logger or obter_logger("extrair_resumos_palavras_chave", familia="01")
    url = f"https://api.openalex.org/works/https://doi.org/{urllib.parse.quote(doi, safe='/')}"
    params = (
        {"mailto": params_cfg.email_contato} if params_cfg.email_contato else {}
    )
    try:
        data = http.get_json(
            url, params=params, timeout=params_cfg.timeout_api
        )
        if data:
            resumo = (
                reconstruir_abstract_openalex(
                    data.get("abstract_inverted_index")
                )
                if precisa_resumo
                else ""
            )
            kw = extrair_keywords_openalex(data) if precisa_kw else ""
            return resumo, kw
    except Exception as exc:
        log.debug("Falha na consulta OpenAlex por DOI '%s': %s", doi, exc)
    return "", ""


def consultar_crossref_por_doi(
    http: ClienteHTTPResiliente,
    doi: str,
    precisa_resumo: bool,
    precisa_kw: bool,
    params_cfg: ParametrosExtracaoResumos = ParametrosExtracaoResumos(),
    logger: logging.Logger | None = None,
) -> tuple[str, str]:
    """Consulta resumo e/ou assuntos faltantes na API CrossRef via DOI."""
    log = logger or obter_logger("extrair_resumos_palavras_chave", familia="01")
    url = f"https://api.crossref.org/works/{urllib.parse.quote(doi, safe='')}"
    params = (
        {"mailto": params_cfg.email_contato} if params_cfg.email_contato else {}
    )
    try:
        data = http.get_json(
            url, params=params, timeout=params_cfg.timeout_api
        )
        if data:
            msg = data.get("message", {})
            resumo = (
                limpar_texto_bibliografico(msg.get("abstract", ""))
                if precisa_resumo
                else ""
            )
            kw = ""
            if precisa_kw:
                assuntos = [
                    limpar_texto_bibliografico(s)
                    for s in msg.get("subject", [])
                    if limpar_texto_bibliografico(s)
                ]
                kw = "; ".join(dict.fromkeys(assuntos))
            return resumo, kw
    except Exception as exc:
        log.debug("Falha na consulta CrossRef por DOI '%s': %s", doi, exc)
    return "", ""


def consultar_openalex_por_titulo(
    http: ClienteHTTPResiliente,
    titulo: str,
    precisa_resumo: bool,
    precisa_kw: bool,
    ano_local: str = "",
    autores_local: str = "",
    params_cfg: ParametrosExtracaoResumos = ParametrosExtracaoResumos(),
    logger: logging.Logger | None = None,
) -> tuple[str, str]:
    """Busca metadados na OpenAlex pelo título com validação cruzada rigorosa."""
    if not isinstance(titulo, str) or len(titulo.strip()) < 10:
        return "", ""
    log = logger or obter_logger("extrair_resumos_palavras_chave", familia="01")
    titulo_limpo = re.sub(r"[^\w\s]", " ", titulo).strip()
    url = "https://api.openalex.org/works"
    params: dict[str, Any] = {"search": titulo_limpo, "per-page": 5}
    if params_cfg.email_contato:
        params["mailto"] = params_cfg.email_contato
    try:
        data = http.get_json(
            url, params=params, timeout=params_cfg.timeout_api
        )
        if data:
            for obra in data.get("results", []):
                titulo_api = obra.get("title") or ""
                sim = calcular_similaridade_titulos(titulo, titulo_api)
                ano_api = obra.get("publication_year")
                autores_api = [
                    a.get("author", {}).get("display_name", "")
                    for a in obra.get("authorships", [])
                    if a.get("author", {}).get("display_name")
                ]

                if validar_match_bibliografico(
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
                ):
                    resumo = (
                        reconstruir_abstract_openalex(
                            obra.get("abstract_inverted_index")
                        )
                        if precisa_resumo
                        else ""
                    )
                    kw = extrair_keywords_openalex(obra) if precisa_kw else ""
                    return resumo, kw
    except Exception as exc:
        log.debug("Falha na consulta OpenAlex por título: %s", exc)
    return "", ""


def _ler_html_limitado(resp: Any, max_bytes: int) -> str:
    """Lê resposta HTTP em chunks até ``max_bytes`` preservando descompressão."""
    chunks: list[bytes] = []
    lidos = 0
    for pedaco in resp.iter_content(chunk_size=CHUNK_LEITURA_HTML_BYTES):
        if not pedaco:
            continue
        restante = max_bytes - lidos
        if restante <= 0:
            break
        chunks.append(pedaco[:restante])
        lidos += len(chunks[-1])
        if lidos >= max_bytes:
            break

    raw_bytes = b"".join(chunks)
    encoding = (
        resp.encoding
        if (resp.encoding and resp.encoding.lower() != "iso-8859-1")
        else "utf-8"
    )
    return raw_bytes.decode(encoding, errors="replace")


def fazer_scraping_metadados(
    http: ClienteHTTPResiliente,
    url: str,
    precisa_resumo: bool,
    precisa_kw: bool,
    params_cfg: ParametrosExtracaoResumos = ParametrosExtracaoResumos(),
    logger: logging.Logger | None = None,
) -> tuple[str, str]:
    """Extrai resumo e palavras-chave de páginas HTML acadêmicas (OJS/SciELO/DSpace)."""
    if not isinstance(url, str) or not url.startswith("http"):
        return "", ""

    if url.lower().endswith(".pdf") or "/download/" in url.lower():
        return "", ""

    log = logger or obter_logger("extrair_resumos_palavras_chave", familia="01")
    try:
        with http.requisitar(
            "GET",
            url,
            headers=HEADERS_WEB,
            timeout=params_cfg.timeout_web,
            allow_redirects=True,
            stream=True,
        ) as resp:
            content_type = resp.headers.get("Content-Type", "").lower()
            try:
                content_length = int(resp.headers.get("Content-Length") or 0)
            except ValueError:
                content_length = 0

            if (
                resp.status_code != 200
                or "text/html" not in content_type
                or content_length > params_cfg.max_html_bytes
            ):
                log.debug(
                    "Scraping ignorado para '%s' (HTTP=%s, type='%s', size=%d)",
                    url,
                    resp.status_code,
                    content_type,
                    content_length,
                )
                return "", ""

            html_texto = _ler_html_limitado(resp, params_cfg.max_html_bytes)

        soup = BeautifulSoup(html_texto, "html.parser")
        resumo = ""
        keywords: list[str] = []

        if precisa_resumo:
            meta_tags_resumo = (
                {"name": "citation_abstract"},
                {"name": "DC.Description"},
                {"name": "dc.description"},
                {"name": "DCTERMS.abstract"},
                {"property": "og:description"},
                {"name": "description"},
            )
            for attrs in meta_tags_resumo:
                tag = soup.find("meta", attrs=attrs)
                if tag and tag.get("content"):
                    candidato = limpar_texto_bibliografico(
                        str(tag["content"])
                    )
                    if len(candidato) > params_cfg.min_chars_resumo:
                        resumo = candidato
                        break

            if not resumo:
                seletores_html = (
                    "section.item.abstract",
                    "div#articleAbstract div",
                    "div.simple-item-view-description",
                )
                for seletor in seletores_html:
                    bloco = soup.select_one(seletor)
                    if bloco:
                        texto_bloco = limpar_texto_bibliografico(
                            bloco.get_text(" ")
                        )
                        texto_bloco = re.sub(
                            r"^(Resumo|Abstract|Resumen)\s*:?\s*",
                            "",
                            texto_bloco,
                            flags=re.IGNORECASE,
                        )
                        if len(texto_bloco) > params_cfg.min_chars_resumo:
                            resumo = texto_bloco
                            break

        if precisa_kw:
            tags_kw = soup.find_all(
                "meta",
                attrs={
                    "name": re.compile(
                        r"^(citation_keywords|DC\.Subject|keywords)$",
                        re.IGNORECASE,
                    )
                },
            )
            for tag in tags_kw:
                conteudo = str(tag.get("content", ""))
                if conteudo:
                    partes = [
                        limpar_texto_bibliografico(p)
                        for p in re.split(r"[;,]", conteudo)
                        if limpar_texto_bibliografico(p)
                    ]
                    keywords.extend(partes)

            if not keywords:
                bloco_kw = soup.select_one("section.item.keywords span.value")
                if bloco_kw:
                    partes = [
                        limpar_texto_bibliografico(p)
                        for p in re.split(r"[;,]", bloco_kw.get_text(" "))
                        if limpar_texto_bibliografico(p)
                    ]
                    keywords.extend(partes)

        keywords_unicas = list(dict.fromkeys(keywords))
        return resumo, "; ".join(keywords_unicas)

    except Exception as exc:
        log.debug("Falha no scraping HTML de '%s': %s", url, exc)
        return "", ""


def recuperar_metadados_cascata(
    http: ClienteHTTPResiliente,
    doi: str,
    titulo: str,
    url_original: str,
    ano_local: str,
    autores_local: str,
    resumo_inicial: str,
    kw_inicial: str,
    fonte_inicial: str,
    params_cfg: ParametrosExtracaoResumos = ParametrosExtracaoResumos(),
    logger: logging.Logger | None = None,
) -> tuple[str, str, str]:
    """Executa consulta em cascata (DOI -> Título -> Scraping) para campos vazios."""
    resumo = resumo_inicial
    kw = kw_inicial
    fonte = fonte_inicial

    # 1. Consulta direta via DOI (OpenAlex e CrossRef)
    if doi and (not resumo or not kw):
        resumo_oa, kw_oa = consultar_openalex_por_doi(
            http,
            doi,
            precisa_resumo=(not resumo),
            precisa_kw=(not kw),
            params_cfg=params_cfg,
            logger=logger,
        )
        if not resumo and resumo_oa:
            resumo = resumo_oa
            fonte = "OpenAlex (DOI)"
        if not kw and kw_oa:
            kw = kw_oa

        if not resumo or not kw:
            resumo_cr, kw_cr = consultar_crossref_por_doi(
                http,
                doi,
                precisa_resumo=(not resumo),
                precisa_kw=(not kw),
                params_cfg=params_cfg,
                logger=logger,
            )
            if not resumo and resumo_cr:
                resumo = resumo_cr
                fonte = "CrossRef (DOI)"
            if not kw and kw_cr:
                kw = kw_cr

    # 2. Fallback por título na OpenAlex com validação cruzada
    if (not resumo or not kw) and "corrompida" not in titulo.lower():
        resumo_t, kw_t = consultar_openalex_por_titulo(
            http,
            titulo,
            precisa_resumo=(not resumo),
            precisa_kw=(not kw),
            ano_local=ano_local,
            autores_local=autores_local,
            params_cfg=params_cfg,
            logger=logger,
        )
        if not resumo and resumo_t:
            resumo = resumo_t
            fonte = "OpenAlex (Título)"
        if not kw and kw_t:
            kw = kw_t

    # 3. Fallback via raspagem HTML leve
    if (not resumo or not kw) and url_original.startswith("http"):
        resumo_web, kw_web = fazer_scraping_metadados(
            http,
            url_original,
            precisa_resumo=(not resumo),
            precisa_kw=(not kw),
            params_cfg=params_cfg,
            logger=logger,
        )
        if not resumo and resumo_web:
            resumo = resumo_web
            fonte = "Scraping HTML (OJS/SciELO/DSpace)"
        if not kw and kw_web:
            kw = kw_web

    return (
        limpar_texto_bibliografico(resumo),
        limpar_texto_bibliografico(kw),
        fonte,
    )


def carregar_cache_existente(arq_saida: Path) -> dict[str, tuple[str, str]]:
    """Carrega resumos e palavras-chave já consolidados em ``arq_saida``."""
    cache: dict[str, tuple[str, str]] = {}
    if not arq_saida.exists():
        return cache

    df_existente = pd.read_csv(
        arq_saida,
        sep=",",
        encoding="utf-8",
        dtype=str,
        keep_default_na=False,
    ).fillna("")
    for _, row in df_existente.iterrows():
        r_exist = limpar_texto_bibliografico(row.get("resumo", ""))
        k_exist = limpar_texto_bibliografico(row.get("palavras_chave", ""))
        if r_exist or k_exist:
            cache[row.get("id_ref", "").strip()] = (r_exist, k_exist)
    return cache


def _formatar_caminho_relatorio(caminho: Path) -> str:
    """Formata um caminho relativo à raiz do projeto quando possível."""
    try:
        return caminho.relative_to(DIRETORIO_RAIZ).as_posix()
    except ValueError:
        return caminho.as_posix()


def gerar_relatorio_resumos(
    total: int,
    contagem_fontes: dict[str, int],
    sem_resumo: list[dict[str, str]],
    nome_entrada: str,
    caminho_log: Path = ARQUIVO_LOG,
    nome_saida: str = "dados/01_identificacao_completa.csv",
) -> None:
    """Grava o relatório estruturado de extração em ``logs/relatorio_resumos.md``."""
    agora = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    com_resumo = total - len(sem_resumo)

    linhas = [
        "# Relatório de Extração de Resumos e Palavras-Chave",
        "",
        f"- **Data/Hora da Execução:** `{agora}`",
        f"- **Base de Entrada:** `{nome_entrada}`",
        f"- **Arquivo Gerado:** `{nome_saida}`",
        f"- **Cobertura de Resumos:** `{com_resumo}/{total}` ({(com_resumo / total * 100) if total else 0:.1f}%)",
        "",
        "## 1. Distribuição por Origem da Recuperação",
        "",
        "| Origem / Método | Registros |",
        "| :--- | :---: |",
    ]

    for origem, qtd in contagem_fontes.items():
        linhas.append(f"| {origem} | {qtd} |")

    linhas.extend(
        [
            "",
            "## 2. Registros Sem Resumo Recuperado",
            "",
        ]
    )

    if sem_resumo:
        linhas.extend(
            [
                "| ID | Triagem | Título | Link / DOI |",
                "| :--- | :---: | :--- | :--- |",
            ]
        )
        for item in sem_resumo:
            titulo_limpo = item["titulo"].replace("|", "\\|")
            link_limpo = item["link"] if item["link"] else "—"
            linhas.append(
                f"| `{item['id_ref']}` | {item['status']} | {titulo_limpo[:75]} | {link_limpo} |"
            )
    else:
        linhas.append("Todos os registros possuem resumo preenchido.")

    salvar_texto_atomico("\n".join(linhas) + "\n", caminho_log)


def executar(
    config: ConfigGlobal = CONFIG,
    dry_run: bool = False,
    *,
    entrada: str | Path | None = None,
    saida: str | Path | None = None,
    arquivo_triagem: str | Path | None = None,
    caminho_relatorio: Path = ARQUIVO_LOG,
    caminho_blacklist: Path = ARQUIVO_BLACKLIST_ENRIQUECIMENTO,
    forcar_reconsulta: bool = False,
    criar_backup: bool = True,
    http_client: ClienteHTTPResiliente | None = None,
    cache_negativo: CacheNegativo | None = None,
) -> ResultadoEtapa:
    """Executa a extração incremental de resumos e palavras-chave seguindo ``EtapaPipeline``."""
    logger = obter_logger("extrair_resumos_palavras_chave", familia="01")
    resultado = ResultadoEtapa(
        etapa="extrair_resumos_palavras_chave",
        familia="01",
        dry_run=dry_run,
    )

    params_cfg = ParametrosExtracaoResumos.a_partir_config(config)
    arq_entrada, arq_saida, arq_triagem, colunas_saida = (
        carregar_config_execucao(entrada, saida, arquivo_triagem)
    )

    registrar_separador_etapa(
        logger,
        "Extração Incremental de Resumos e Palavras-Chave",
        dry_run=dry_run,
    )
    logger.debug(
        "Parâmetros ativos: entrada='%s', saida='%s', limiar_sim=%.2f, "
        "timeout_api=%ds, timeout_web=%ds, max_html=%dB, min_chars=%d, forcar_reconsulta=%s",
        arq_entrada.name,
        arq_saida.name,
        params_cfg.limiar_similaridade,
        params_cfg.timeout_api,
        params_cfg.timeout_web,
        params_cfg.max_html_bytes,
        params_cfg.min_chars_resumo,
        forcar_reconsulta,
    )

    if not arq_entrada.exists():
        msg_erro = (
            f"Base de entrada para extração de resumos não encontrada: `{arq_entrada}`."
        )
        resultado.registrar_erro(msg_erro)
        resultado.mensagem = (
            "Extração de resumos abortada: arquivo de origem ausente."
        )
        logger.error("%s", msg_erro)
        return resultado

    try:
        df = pd.read_csv(
            arq_entrada,
            sep=",",
            encoding="utf-8",
            dtype=str,
            keep_default_na=False,
        ).fillna("")
    except Exception as exc:
        msg_erro = f"Falha ao ler `{arq_entrada.name}`: {exc}"
        resultado.registrar_erro(msg_erro)
        resultado.mensagem = (
            "Extração de resumos abortada por erro de leitura na base."
        )
        logger.error("%s", msg_erro)
        return resultado

    if "id_ref" in df.columns:
        df["id_ref"] = df["id_ref"].str.strip()

    cache_neg = cache_negativo or CacheNegativo(
        etapa="extrair_resumos", ativo=not forcar_reconsulta
    )
    http = http_client or ClienteHTTPResiliente.obter_instancia()
    mapa_triagem = carregar_mapa_triagem(arq_triagem)
    cache = carregar_cache_existente(arq_saida)
    blacklist = carregar_blacklist(caminho_blacklist)

    logger.debug(
        "Base carregada (%d registros); cache_positivo=%d; blacklist=%d; triagem=%d.",
        len(df),
        len(cache),
        len(blacklist),
        len(mapa_triagem),
    )

    resumos: list[str] = []
    palavras_chave_lista: list[str] = []
    total = len(df)
    contagem_fontes: dict[str, int] = {
        "Preservado de `01_identificacao_bruta_enriquecido.csv`": 0,
        "Cache existente (`01_identificacao_completa.csv`)": 0,
        "OpenAlex (DOI)": 0,
        "CrossRef (DOI)": 0,
        "OpenAlex (Título)": 0,
        "Scraping HTML (OJS/SciELO/DSpace)": 0,
        "Ignorado (Blacklist)": 0,
        "Ignorado (Cache Negativo)": 0,
        "Não encontrado": 0,
    }
    sem_resumo: list[dict[str, str]] = []
    consultas_realizadas = 0
    ignorados_cache_neg = 0

    try:
        for _, row in df.iterrows():
            id_ref = row["id_ref"]
            titulo = row.get("titulo", "")
            autores_local = row.get("autores", "").strip()
            ano_local = row.get("ano", "").strip()
            url_original = normalizar_doi_ou_url(
                row.get("doi_ou_url", "").strip()
            )
            doi = extrair_doi_puro(url_original)

            if id_ref in blacklist:
                resumos.append("")
                palavras_chave_lista.append("")
                contagem_fontes["Ignorado (Blacklist)"] += 1
                logger.debug(
                    "[%s] Ignorado (Blacklist): %s", id_ref, blacklist[id_ref]
                )
                continue

            resumo_entrada = limpar_texto_bibliografico(row.get("resumo", ""))
            kw_entrada = limpar_texto_bibliografico(
                row.get("palavras_chave", "")
            )
            resumo_cache, kw_cache = cache.get(id_ref, ("", ""))

            resumo = resumo_entrada or resumo_cache
            kw = kw_entrada or kw_cache

            if resumo and kw:
                resumos.append(resumo)
                palavras_chave_lista.append(kw)
                fonte_completa = (
                    "Preservado de `01_identificacao_bruta_enriquecido.csv`"
                    if resumo_entrada
                    else "Cache existente (`01_identificacao_completa.csv`)"
                )
                contagem_fontes[fonte_completa] += 1
                continue

            fonte = (
                "Preservado de `01_identificacao_bruta_enriquecido.csv`"
                if resumo_entrada
                else (
                    "Cache existente (`01_identificacao_completa.csv`)"
                    if resumo_cache
                    else "Não encontrado"
                )
            )

            resumo_antes = resumo
            kw_antes = kw

            assinatura = gerar_assinatura_registro(
                {
                    "titulo": titulo,
                    "ano": ano_local,
                    "doi_ou_url": url_original,
                    "resumo_atual": resumo_antes,
                    "kw_atual": kw_antes,
                }
            )

            if cache_neg.deve_pular(id_ref, assinatura):
                resumos.append(resumo)
                palavras_chave_lista.append(kw)
                ignorados_cache_neg += 1
                contagem_fontes["Ignorado (Cache Negativo)"] += 1
                logger.debug("[%s] Pulado via cache negativo.", id_ref)
                if not resumo:
                    sem_resumo.append(
                        {
                            "id_ref": id_ref,
                            "status": mapa_triagem.get(id_ref, "N/A"),
                            "titulo": titulo,
                            "link": url_original,
                        }
                    )
                continue

            consultas_realizadas += 1
            logger.info(
                "[%s] Buscando %s: %s",
                id_ref,
                ",".join(
                    c
                    for c, flag in (
                        ("resumo", not resumo_antes),
                        ("palavras-chave", not kw_antes),
                    )
                    if flag
                ),
                titulo[:70],
            )
            resumo_limpo, kw_limpo, fonte = recuperar_metadados_cascata(
                http=http,
                doi=doi,
                titulo=titulo,
                url_original=url_original,
                ano_local=ano_local,
                autores_local=autores_local,
                resumo_inicial=resumo,
                kw_inicial=kw,
                fonte_inicial=fonte,
                params_cfg=params_cfg,
                logger=logger,
            )

            resumos.append(resumo_limpo)
            palavras_chave_lista.append(kw_limpo)

            novos_campos: list[str] = []
            if resumo_limpo and not resumo_antes:
                novos_campos.append(f"resumo ({len(resumo_limpo)} chars)")
            if kw_limpo and not kw_antes:
                novos_campos.append("palavras-chave")

            if novos_campos:
                logger.info(
                    "[%s] Recuperado via %s: %s",
                    id_ref,
                    fonte,
                    ", ".join(novos_campos),
                )
            else:
                logger.debug(
                    "[%s] Nenhum novo resumo ou palavra-chave recuperado.",
                    id_ref,
                )

            if not dry_run:
                if novos_campos:
                    cache_neg.limpar_registro(id_ref)
                else:
                    cache_neg.registrar_falha(
                        id_ref, assinatura, motivo="sem_resumo_ou_kw_nas_fontes"
                    )

            if resumo_limpo:
                contagem_fontes[fonte] = contagem_fontes.get(fonte, 0) + 1
            else:
                contagem_fontes["Não encontrado"] += 1
                sem_resumo.append(
                    {
                        "id_ref": id_ref,
                        "status": mapa_triagem.get(id_ref, "N/A"),
                        "titulo": titulo,
                        "link": url_original,
                    }
                )

            if (
                not dry_run
                and consultas_realizadas % BATCH_SALVAMENTO_ENRIQUECIMENTO == 0
            ):
                cache_neg.salvar()
                logger.debug(
                    "Checkpoint do cache negativo salvo após %d consulta(s).",
                    consultas_realizadas,
                )
    finally:
        if not dry_run:
            cache_neg.salvar()

    df["resumo"] = resumos
    df["palavras_chave"] = palavras_chave_lista

    for col in colunas_saida:
        if col not in df.columns:
            df[col] = ""

    if not dry_run:
        salvar_csv_atomico(
            df[colunas_saida], arq_saida, criar_backup=criar_backup
        )
        gerar_relatorio_resumos(
            total=total,
            contagem_fontes=contagem_fontes,
            sem_resumo=sem_resumo,
            nome_entrada=_formatar_caminho_relatorio(arq_entrada),
            caminho_log=caminho_relatorio,
            nome_saida=_formatar_caminho_relatorio(arq_saida),
        )
        resultado.registrar_artefato(arq_saida)
        resultado.registrar_artefato(caminho_relatorio)
        logger.info(
            "Artefatos salvos: '%s' e '%s'.", arq_saida, caminho_relatorio
        )

    encontrados_resumo = sum(1 for r in resumos if r.strip())
    encontrados_kw = sum(1 for k in palavras_chave_lista if k.strip())
    aprovados_sem_resumo = sum(
        1 for item in sem_resumo if item.get("status") == "Aprovado"
    )

    resultado.registrar_metrica("registros_totais", total)
    resultado.registrar_metrica("registros_com_resumo", encontrados_resumo)
    resultado.registrar_metrica("registros_com_palavras_chave", encontrados_kw)
    resultado.registrar_metrica("registros_sem_resumo", len(sem_resumo))
    resultado.registrar_metrica(
        "aprovados_sem_resumo", aprovados_sem_resumo
    )
    resultado.registrar_metrica("consultas_rede", consultas_realizadas)
    resultado.registrar_metrica("ignorados_cache_negativo", ignorados_cache_neg)

    if sem_resumo:
        msg_alerta = (
            f"{len(sem_resumo)} registro(s) permanecem sem resumo recuperado "
            f"({aprovados_sem_resumo} aprovado(s) na triagem; veja `{_formatar_caminho_relatorio(caminho_relatorio)}`)."
        )
        resultado.registrar_alerta(msg_alerta)
        resultado.codigo_retorno = CodigoRetorno.ALERTA_NAO_BLOQUEANTE
        logger.warning("%s", msg_alerta)

    modo = "Simulação (dry-run)" if dry_run else "Extração de resumos"
    resultado.mensagem = (
        f"{modo} concluída: {encontrados_resumo}/{total} com resumo e "
        f"{encontrados_kw}/{total} com palavras-chave ({consultas_realizadas} consulta(s) à rede)."
    )
    logger.info("%s", resultado.mensagem)
    return resultado


def main() -> None:
    """Ponto de entrada CLI seguindo o contrato padrão do pipeline."""
    parser = argparse.ArgumentParser(
        description="Extrai resumos e palavras-chave faltantes."
    )
    parser.add_argument(
        "--entrada",
        type=str,
        default=None,
        help="Caminho alternativo para o CSV de entrada (padrão: 01_identificacao_bruta_enriquecido.csv).",
    )
    parser.add_argument(
        "--forcar-reconsulta",
        action="store_true",
        help="Ignora o cache negativo e reconsulta todos os registros sem resumo/palavras-chave.",
    )
    parser.add_argument(
        "--sem-backup",
        action="store_true",
        help="Não gera snapshots pré-escrita em dados/.historico/ antes de sobrescrever o CSV.",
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
        etapa="extrair_resumos_palavras_chave",
        familia="01",
        dry_run=args.dry_run,
        emitir_json=args.json,
    )


if __name__ == "__main__":
    main()