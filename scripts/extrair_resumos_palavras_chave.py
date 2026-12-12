#!/usr/bin/env python3
"""Extrai resumos e palavras-chave faltantes para consolidar a Família 01 da RSL.

Este módulo executa a recuperação incremental e multi-fonte de resumos
(*abstracts*) e palavras-chave (*keywords*) para os registros bibliográficos
da Revisão Sistemática da Literatura (protocolo PRISMA), produzindo a tabela
consolidada ``01_identificacao_completa.csv`` a partir da base enriquecida.

As etapas executadas pelo fluxo incluem:
    1. Leitura dos caminhos e esquemas de colunas a partir de
       ``datapackage.json`` (com fallback para os caminhos padrão em ``dados/``)
       e carregamento do cache positivo pré-existente em
       ``01_identificacao_completa.csv``.
    2. Filtragem de identificadores bloqueados em
       ``protocolo/blacklist_enriquecimento.json`` e consulta ao cache negativo
       persistente (``CacheNegativo``) para evitar requisições redundantes.
    3. Consulta em cascata apenas para os campos ainda ausentes:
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
      resumos e palavras-chave higienizados.
    - ``logs/relatorio_resumos.md``: Relatório quantitativo de cobertura e
      listagem de registros sem resumo recuperado.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import sys
import time
from typing import Any
import urllib.parse

from bs4 import BeautifulSoup
import pandas as pd
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

sys.path.insert(0, str(Path(__file__).resolve().parent))
from base import (
    ARQUIVO_BLACKLIST_ENRIQUECIMENTO,
    ARQUIVO_IDENTIFICACAO_BRUTA_PADRAO,
    ARQUIVO_IDENTIFICACAO_COMPLETA_PADRAO,
    ARQUIVO_IDENTIFICACAO_ENRIQUECIDA_PADRAO,
    ARQUIVO_IDENTIFICACAO_UNICA_PADRAO,
    ARQUIVO_TRIAGEM_DECISAO_PADRAO,
    COLUNAS_IDENTIFICACAO_COMPLETA,
    DIRETORIO_RAIZ,
    PASTA_LOGS,
    CacheNegativo,
    calcular_similaridade_titulos,
    extrair_doi_puro,
    extrair_sobrenomes,
    gerar_assinatura_registro,
    limpar_texto_bibliografico,
    normalizar_doi_ou_url,
    obter_esquema_datapackage,
    remover_acentos,
    resolver_recurso_datapackage,
    salvar_csv_atomico,
    salvar_texto_atomico,
)

ARQUIVO_LOG: Path = PASTA_LOGS / "relatorio_resumos.md"

EMAIL_CONTATO: str = os.getenv("EMAIL_CONTATO", "").strip()
CONTATO_UA: str = f"mailto:{EMAIL_CONTATO}; " if EMAIL_CONTATO else ""

HEADERS: dict[str, str] = {
    "User-Agent": (
        f"RSL-PRISMA-Abstracts/2.1 ({CONTATO_UA}"
        "https://github.com/ifmt-danilosantos/rsl-racismo-algoritmico-llm-ept)"
    )
}

HEADERS_WEB: dict[str, str] = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "pt-BR,pt;q=0.9,en-US;q=0.8,en;q=0.7",
}

TIMEOUT_API: tuple[int, int] = (4, 8)
TIMEOUT_WEB: tuple[int, int] = (4, 8)
MAX_TAMANHO_HTML_BYTES: int = 1_500_000


def carregar_config_execucao(
    caminho_entrada_cli: str | None = None,
) -> tuple[Path, Path, Path, list[str]]:
    """Resolve caminhos e esquema de colunas da Família 01 via ``datapackage.json``.

    Args:
        caminho_entrada_cli: Caminho alternativo passado via CLI para o CSV de
            entrada (absoluto ou relativo à raiz do repositório).

    Returns:
        Tupla ``(arq_entrada, arq_saida, arq_triagem, colunas_saida)``.
    """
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
        p = Path(caminho_entrada_cli)
        arq_entrada = p if p.is_absolute() else DIRETORIO_RAIZ / p

    return arq_entrada, arq_saida, arq_triagem, colunas_saida


def criar_sessao_http() -> requests.Session:
    """Cria sessão HTTP resiliente e protegida contra bloqueios de ``Retry-After``.

    Returns:
        Instância configurada de ``requests.Session`` com *retry* rápido em
        erros transitórios de *gateway* (HTTP 502, 503 e 504).
    """
    sessao = requests.Session()
    sessao.max_redirects = 5
    retry = Retry(
        total=1,
        backoff_factor=0.3,
        status_forcelist=[502, 503, 504],
        allowed_methods=["GET"],
        respect_retry_after_header=False,
    )
    adapter = HTTPAdapter(max_retries=retry)
    sessao.mount("http://", adapter)
    sessao.mount("https://", adapter)
    return sessao


def _norm_basico(texto: str) -> str:
    """Normaliza string para caixa baixa ASCII sem pontuação para comparação."""
    if not texto:
        return ""
    sem_acento = remover_acentos(str(texto).lower())
    return re.sub(r"[^a-z0-9\s]", " ", sem_acento).strip()


def extrair_marcadores_seriados(titulo: str) -> set[str]:
    """Detecta indicadores de partes, volumes, edições ou anos no título.

    Args:
        titulo: Título da publicação bibliográfica.

    Returns:
        Conjunto de tokens estruturais identificados (ex.: ``"parte 1"``,
        ``"vol ii"``, ``"2024"``).
    """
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


def validar_match_bibliografico(
    titulo_local: str,
    titulo_api: str,
    sim_titulo: float,
    ano_local: str = "",
    ano_api: int | str | None = None,
    autores_local: str = "",
    autores_api: list[str] | str = "",
    limiar_base: float = 0.80,
) -> bool:
    """Valida correspondência bibliográfica bloqueando falsos positivos de busca.

    Impede colisões entre obras seriadas distintas (ex.: *Parte I* vs.
    *Parte II*), publicações com diferença superior a 1 ano e homônimos sem
    interseção de sobrenomes de autoria.

    Args:
        titulo_local: Título registrado na base local da RSL.
        titulo_api: Título retornado pela API externa.
        sim_titulo: Similaridade textual previamente calculada entre títulos.
        ano_local: Ano de publicação registrado localmente.
        ano_api: Ano de publicação retornado pela API.
        autores_local: String de autores registrada localmente.
        autores_api: Lista ou string de autores retornada pela API.
        limiar_base: Limiar mínimo de similaridade quando há confirmação de
            autoria (elevado automaticamente para ``0.92`` na ausência de
            autores).

    Returns:
        ``True`` caso o candidato da API corresponda ao registro local;
        ``False`` caso contrário.
    """
    if not titulo_api:
        return False

    if extrair_marcadores_seriados(
        titulo_local
    ) != extrair_marcadores_seriados(titulo_api):
        return False

    ano_loc_str = re.sub(r"\D", "", str(ano_local or ""))
    ano_api_str = re.sub(r"\D", "", str(ano_api or ""))
    if len(ano_loc_str) == 4 and len(ano_api_str) == 4:
        if abs(int(ano_loc_str) - int(ano_api_str)) > 1:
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
        limiar_efetivo = max(limiar_base, 0.92)

    return sim_titulo >= limiar_efetivo


def carregar_blacklist() -> dict[str, str]:
    """Carrega o dicionário de IDs bloqueados para enriquecimento.

    Returns:
        Mapeamento ``{id_ref: motivo}`` lido de
        ``protocolo/blacklist_enriquecimento.json`` ou dicionário vazio se o
        arquivo não existir.
    """
    if not ARQUIVO_BLACKLIST_ENRIQUECIMENTO.exists():
        return {}
    try:
        dados = json.loads(
            ARQUIVO_BLACKLIST_ENRIQUECIMENTO.read_text(encoding="utf-8")
        )
        bloqueados = dados.get("ids_bloqueados", {})
        if isinstance(bloqueados, list):
            return {str(i): "Bloqueado manualmente" for i in bloqueados}
        return bloqueados
    except Exception:
        return {}


def carregar_mapa_triagem(arq_triagem: Path) -> dict[str, str]:
    """Carrega o mapeamento de ``id_ref`` para ``status_triagem`` da Família 02.

    Args:
        arq_triagem: Caminho para o arquivo ``02_triagem_decisao.csv``.

    Returns:
        Dicionário ``{id_ref: status_triagem}`` ou vazio se o arquivo não
        existir.
    """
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
    """Reconstrói o texto contínuo do resumo a partir do índice invertido OpenAlex.

    Args:
        inverted_index: Dicionário ``{palavra: [posicoes]}`` retornado no
            campo ``abstract_inverted_index`` da API OpenAlex.

    Returns:
        Resumo reconstruído e higienizado ou string vazia se ausente.
    """
    if not inverted_index or not isinstance(inverted_index, dict):
        return ""
    palavras_pos: list[tuple[int, str]] = []
    for palavra, posicoes in inverted_index.items():
        for pos in posicoes:
            palavras_pos.append((pos, palavra))
    palavras_pos.sort(key=lambda x: x[0])
    return limpar_texto_bibliografico(" ".join(p[1] for p in palavras_pos))


def extrair_keywords_openalex(obra: dict[str, Any]) -> str:
    """Extrai palavras-chave da obra OpenAlex com fallback para conceitos principais.

    Args:
        obra: Objeto JSON de um trabalho retornado pela API OpenAlex.

    Returns:
        Lista única de palavras-chave ou conceitos separada por ``"; "``.
    """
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
    sessao: requests.Session, doi: str, precisa_resumo: bool, precisa_kw: bool
) -> tuple[str, str]:
    """Consulta resumo e/ou palavras-chave faltantes na API OpenAlex via DOI."""
    url = f"https://api.openalex.org/works/https://doi.org/{urllib.parse.quote(doi, safe='/')}"
    params = {"mailto": EMAIL_CONTATO} if EMAIL_CONTATO else {}
    try:
        resp = sessao.get(
            url, params=params, headers=HEADERS, timeout=TIMEOUT_API
        )
        if resp.status_code == 200:
            data = resp.json()
            resumo = (
                reconstruir_abstract_openalex(
                    data.get("abstract_inverted_index")
                )
                if precisa_resumo
                else ""
            )
            kw = extrair_keywords_openalex(data) if precisa_kw else ""
            return resumo, kw
    except Exception:
        pass
    return "", ""


def consultar_crossref_por_doi(
    sessao: requests.Session, doi: str, precisa_resumo: bool, precisa_kw: bool
) -> tuple[str, str]:
    """Consulta resumo e/ou assuntos faltantes na API CrossRef via DOI."""
    url = f"https://api.crossref.org/works/{urllib.parse.quote(doi, safe='')}"
    params = {"mailto": EMAIL_CONTATO} if EMAIL_CONTATO else {}
    try:
        resp = sessao.get(
            url, params=params, headers=HEADERS, timeout=TIMEOUT_API
        )
        if resp.status_code == 200:
            msg = resp.json().get("message", {})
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
    except Exception:
        pass
    return "", ""


def consultar_openalex_por_titulo(
    sessao: requests.Session,
    titulo: str,
    precisa_resumo: bool,
    precisa_kw: bool,
    ano_local: str = "",
    autores_local: str = "",
) -> tuple[str, str]:
    """Busca metadados na OpenAlex pelo título com validação cruzada rigorosa."""
    if not isinstance(titulo, str) or len(titulo.strip()) < 10:
        return "", ""
    titulo_limpo = re.sub(r"[^\w\s]", " ", titulo).strip()
    url = "https://api.openalex.org/works"
    params: dict[str, Any] = {"search": titulo_limpo, "per-page": 5}
    if EMAIL_CONTATO:
        params["mailto"] = EMAIL_CONTATO
    try:
        resp = sessao.get(
            url, params=params, headers=HEADERS, timeout=TIMEOUT_API
        )
        if resp.status_code == 200:
            for obra in resp.json().get("results", []):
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
    except Exception:
        pass
    return "", ""


def fazer_scraping_metadados(
    sessao: requests.Session, url: str, precisa_resumo: bool, precisa_kw: bool
) -> tuple[str, str]:
    """Extrai resumo e palavras-chave de páginas HTML acadêmicas (OJS/SciELO/DSpace)."""
    if not isinstance(url, str) or not url.startswith("http"):
        return "", ""

    if url.lower().endswith(".pdf") or "/download/" in url.lower():
        return "", ""

    try:
        with sessao.get(
            url,
            headers=HEADERS_WEB,
            timeout=TIMEOUT_WEB,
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
                or content_length > MAX_TAMANHO_HTML_BYTES
            ):
                return "", ""

            raw_bytes = resp.raw.read(
                MAX_TAMANHO_HTML_BYTES, decode_content=True
            )
            encoding = (
                resp.encoding
                if (resp.encoding and resp.encoding.lower() != "iso-8859-1")
                else "utf-8"
            )
            html_texto = raw_bytes.decode(encoding, errors="replace")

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
                    if len(candidato) > 120:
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
                        if len(texto_bloco) > 120:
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

    except Exception:
        return "", ""


def recuperar_metadados_cascata(
    sessao: requests.Session,
    doi: str,
    titulo: str,
    url_original: str,
    ano_local: str,
    autores_local: str,
    resumo_inicial: str,
    kw_inicial: str,
    fonte_inicial: str,
) -> tuple[str, str, str]:
    """Executa consulta em cascata (DOI -> Título -> Scraping) para campos vazios."""
    resumo = resumo_inicial
    kw = kw_inicial
    fonte = fonte_inicial

    # 1. Consulta direta via DOI (OpenAlex e CrossRef)
    if doi and (not resumo or not kw):
        resumo_oa, kw_oa = consultar_openalex_por_doi(
            sessao, doi, precisa_resumo=(not resumo), precisa_kw=(not kw)
        )
        if not resumo and resumo_oa:
            resumo = resumo_oa
            fonte = "OpenAlex (DOI)"
        if not kw and kw_oa:
            kw = kw_oa

        if not resumo or not kw:
            resumo_cr, kw_cr = consultar_crossref_por_doi(
                sessao, doi, precisa_resumo=(not resumo), precisa_kw=(not kw)
            )
            if not resumo and resumo_cr:
                resumo = resumo_cr
                fonte = "CrossRef (DOI)"
            if not kw and kw_cr:
                kw = kw_cr

    # 2. Fallback por título na OpenAlex com validação cruzada
    if (not resumo or not kw) and "corrompida" not in titulo.lower():
        resumo_t, kw_t = consultar_openalex_por_titulo(
            sessao,
            titulo,
            precisa_resumo=(not resumo),
            precisa_kw=(not kw),
            ano_local=ano_local,
            autores_local=autores_local,
        )
        if not resumo and resumo_t:
            resumo = resumo_t
            fonte = "OpenAlex (Título)"
        if not kw and kw_t:
            kw = kw_t

    # 3. Fallback via raspagem HTML leve
    if (not resumo or not kw) and url_original.startswith("http"):
        resumo_web, kw_web = fazer_scraping_metadados(
            sessao,
            url_original,
            precisa_resumo=(not resumo),
            precisa_kw=(not kw),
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


def gerar_relatorio_resumos(
    total: int,
    contagem_fontes: dict[str, int],
    sem_resumo: list[dict[str, str]],
    nome_entrada: str,
) -> None:
    """Grava o relatório estruturado de extração em ``logs/relatorio_resumos.md``."""
    agora = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    com_resumo = total - len(sem_resumo)

    linhas = [
        "# Relatório de Extração de Resumos e Palavras-Chave",
        "",
        f"- **Data/Hora da Execução:** `{agora}`",
        f"- **Base de Entrada:** `dados/{nome_entrada}`",
        "- **Arquivo Gerado:** `dados/01_identificacao_completa.csv`",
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

    salvar_texto_atomico("\n".join(linhas) + "\n", ARQUIVO_LOG)
    print(f"[LOG] Relatório salvo em: {ARQUIVO_LOG}")


def main() -> None:
    """Orquestra a extração incremental de resumos e palavras-chave da RSL."""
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
    args = parser.parse_args()

    cache_neg = CacheNegativo(
        etapa="extrair_resumos", ativo=not args.forcar_reconsulta
    )
    arq_entrada, arq_saida, arq_triagem, colunas_saida = (
        carregar_config_execucao(args.entrada)
    )

    if not arq_entrada.exists():
        raise FileNotFoundError(f"Arquivo não encontrado: {arq_entrada}")

    df = pd.read_csv(
        arq_entrada, sep=",", encoding="utf-8", dtype=str, keep_default_na=False
    ).fillna("")
    df["id_ref"] = df["id_ref"].str.strip()

    sessao = criar_sessao_http()
    mapa_triagem = carregar_mapa_triagem(arq_triagem)
    cache = carregar_cache_existente(arq_saida)
    blacklist = carregar_blacklist()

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
        "Não encontrado": 0,
    }
    sem_resumo: list[dict[str, str]] = []
    consultas_realizadas = 0

    print(
        f"Iniciando extração incremental de resumos e palavras-chave ({arq_entrada.name} -> {total} registros)..."
    )

    try:
        for idx, row in df.iterrows():
            id_ref = row["id_ref"]
            titulo = row["titulo"]
            autores_local = row.get("autores", "").strip()
            ano_local = row.get("ano", "").strip()
            url_original = normalizar_doi_ou_url(row.get("doi_ou_url", "").strip())
            doi = extrair_doi_puro(url_original)

            if id_ref in blacklist:
                resumos.append("")
                palavras_chave_lista.append("")
                contagem_fontes["Ignorado (Blacklist)"] += 1
                print(
                    f"[{int(idx) + 1}/{total}] {id_ref} -> Ignorado (Blacklist)"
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
                contagem_fontes["Ignorado (Cache Negativo)"] = (
                    contagem_fontes.get("Ignorado (Cache Negativo)", 0) + 1
                )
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
            resumo_limpo, kw_limpo, fonte = recuperar_metadados_cascata(
                sessao=sessao,
                doi=doi,
                titulo=titulo,
                url_original=url_original,
                ano_local=ano_local,
                autores_local=autores_local,
                resumo_inicial=resumo,
                kw_inicial=kw,
                fonte_inicial=fonte,
            )

            resumos.append(resumo_limpo)
            palavras_chave_lista.append(kw_limpo)

            if (resumo_limpo and not resumo_antes) or (
                kw_limpo and not kw_antes
            ):
                cache_neg.limpar_registro(id_ref)
            else:
                cache_neg.registrar_falha(
                    id_ref, assinatura, motivo="sem_resumo_ou_kw_nas_fontes"
                )

            if resumo_limpo:
                contagem_fontes[fonte] = contagem_fontes.get(fonte, 0) + 1
                print(f"[{int(idx) + 1}/{total}] {id_ref} -> OK [{fonte}]")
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
                print(f"[{int(idx) + 1}/{total}] {id_ref} -> Não encontrado")

            if consultas_realizadas % 25 == 0:
                cache_neg.salvar()

            time.sleep(0.25)
    finally:
        cache_neg.salvar()

    df["resumo"] = resumos
    df["palavras_chave"] = palavras_chave_lista

    for col in colunas_saida:
        if col not in df.columns:
            df[col] = ""

    salvar_csv_atomico(df[colunas_saida], arq_saida)
    gerar_relatorio_resumos(
        total, contagem_fontes, sem_resumo, arq_entrada.name
    )

    encontrados = sum(1 for r in resumos if r.strip() != "")
    print(
        f"Concluído! {encontrados}/{total} resumos recuperados em '{arq_saida}'."
    )


if __name__ == "__main__":
    main()
