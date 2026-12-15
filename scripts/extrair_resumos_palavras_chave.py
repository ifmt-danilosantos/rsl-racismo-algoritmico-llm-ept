#!/usr/bin/env python3
"""Extrai resumos e palavras-chave faltantes para consolidar a Família 01 da RSL.

Coordena a recuperação incremental de resumos e palavras-chave a partir de
bases enriquecidas da Família 01 utilizando consulta em cascata (OpenAlex por
DOI, CrossRef por DOI, OpenAlex por título com validação bibliográfica e
extração HTML em páginas acadêmicas), com suporte a cache existente,
cache negativo, *blacklist*, modo ``dry-run``, gravação atômica e geração de
relatório em Markdown.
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
import requests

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
    PADROES_MARCADORES_SERIADOS,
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
    extrair_marcadores_seriados as _extrair_marcadores_base,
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
    validar_match_bibliografico,
    reconstruir_abstract_openalex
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

_META_TAGS_RESUMO: tuple[dict[str, str], ...] = (
    {"name": "citation_abstract"},
    {"name": "DC.Description"},
    {"name": "dc.description"},
    {"name": "DCTERMS.abstract"},
    {"property": "og:description"},
    {"name": "description"},
)

_SELETORES_HTML_RESUMO: tuple[str, ...] = (
    "section.item.abstract",
    "div#articleAbstract div",
    "div.simple-item-view-description",
)

_FONTES_INICIAIS: tuple[str, ...] = (
    "Preservado de `01_identificacao_bruta_enriquecido.csv`",
    "Cache existente (`01_identificacao_completa.csv`)",
    "OpenAlex (DOI)",
    "CrossRef (DOI)",
    "OpenAlex (Título)",
    "Scraping HTML (OJS/SciELO/DSpace)",
    "Ignorado (Blacklist)",
    "Ignorado (Cache Negativo)",
    "Não encontrado",
)


@dataclass(frozen=True)
class ParametrosExtracaoResumos:
    """Parâmetros governáveis da extração de resumos e palavras-chave.

    Attributes:
        limiar_similaridade: Similaridade mínima exigida entre títulos na busca.
        limiar_sem_autor: Similaridade mínima quando não há autores para validar.
        tolerancia_anos: Diferença máxima tolerada entre anos de publicação.
        timeout_api: Tempo limite em segundos para requisições às APIs.
        timeout_web: Tempo limite em segundos para requisições HTML via web.
        max_html_bytes: Limite máximo de bytes lidos por resposta HTML.
        min_chars_resumo: Quantidade mínima de caracteres para aceitar um resumo.
        email_contato: E-mail de contato opcional para identificação em APIs.
    """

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
        """Carrega parâmetros de ``ConfigGlobal`` e variáveis de ambiente.

        Args:
            config: Instância de configuração global do pipeline.

        Returns:
            Instância imutável de ``ParametrosExtracaoResumos`` preenchida.
        """
        email_env = os.getenv("EMAIL_CONTATO", "").strip()
        return cls(
            limiar_similaridade=config.get_float("RESUMOS_LIMIAR_SIMILARIDADE", 0.80),
            limiar_sem_autor=config.get_float("RESUMOS_LIMIAR_SEM_AUTOR", 0.92),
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
    """Converte string ou Path em caminho absoluto ancorado em ``DIRETORIO_RAIZ``.

    Args:
        valor: Caminho relativo ou absoluto informado como entrada.

    Returns:
        Objeto ``Path`` resolvido.
    """
    caminho = Path(valor)
    return caminho if caminho.is_absolute() else DIRETORIO_RAIZ / caminho


def carregar_config_execucao(
    caminho_entrada_cli: str | Path | None = None,
    caminho_saida_cli: str | Path | None = None,
    caminho_triagem_cli: str | Path | None = None,
) -> tuple[Path, Path, Path, list[str]]:
    """Resolve caminhos e esquema de colunas da Família 01 via ``datapackage.json``.

    Args:
        caminho_entrada_cli: Caminho opcional de entrada sobrescrito via CLI/API.
        caminho_saida_cli: Caminho opcional de saída sobrescrito via CLI/API.
        caminho_triagem_cli: Caminho opcional da planilha de triagem.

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
        (cand for cand in candidatos_entrada if cand.exists()),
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
    """Extrai marcadores seriados e anos delegando à camada ``base``.

    Args:
        titulo: Título bibliográfico bruto da publicação.

    Returns:
        Conjunto de marcadores seriados e anos identificados no título.
    """
    marcadores = set(_extrair_marcadores_base(titulo))
    titulo_norm = normalizar_titulo_para_match(titulo)
    for padrao in PADROES_MARCADORES_SERIADOS:
        if "20\\d" in padrao:
            for match in re.finditer(padrao, titulo_norm):
                marcadores.add(match.group(0).strip())
    return marcadores



def carregar_blacklist(caminho_blacklist: Path | None = None) -> dict[str, str]:
    """Carrega o dicionário de IDs bloqueados para enriquecimento.

    Args:
        caminho_blacklist: Caminho opcional do arquivo JSON de *blacklist*.

    Returns:
        Mapeamento de ``id_ref`` bloqueado para o motivo do bloqueio.
    """
    caminho = caminho_blacklist or ARQUIVO_BLACKLIST_ENRIQUECIMENTO
    if not caminho.exists():
        return {}
    try:
        dados = json.loads(caminho.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}

    bloqueados = dados.get("ids_bloqueados", {}) if isinstance(dados, dict) else {}
    if isinstance(bloqueados, list):
        return {str(item): "Bloqueado manualmente" for item in bloqueados}
    if isinstance(bloqueados, dict):
        return {str(k): str(v) for k, v in bloqueados.items()}
    return {}


def carregar_mapa_triagem(arq_triagem: Path) -> dict[str, str]:
    """Carrega o mapeamento de ``id_ref`` para ``status_triagem`` da Família 02.

    Args:
        arq_triagem: Caminho do arquivo CSV com decisões de triagem.

    Returns:
        Dicionário associando ``id_ref`` ao ``status_triagem`` correspondente.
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
    except (OSError, pd.errors.EmptyDataError, pd.errors.ParserError):
        return {}

    if not {"id_ref", "status_triagem"}.issubset(df_tri.columns):
        return {}
    return dict(
        zip(
            df_tri["id_ref"].str.strip(),
            df_tri["status_triagem"].str.strip(),
        )
    )


def extrair_keywords_openalex(obra: dict[str, Any]) -> str:
    """Extrai palavras-chave da obra OpenAlex com fallback para conceitos principais.

    Args:
        obra: Dicionário retornado pela API do OpenAlex para uma obra.

    Returns:
        Palavras-chave ou conceitos concatenados e separados por ``; ``.
    """
    keywords = [
        limpar_texto_bibliografico(kw.get("display_name", ""))
        for kw in obra.get("keywords", [])
        if isinstance(kw, dict) and kw.get("display_name")
    ]
    if not keywords:
        keywords = [
            limpar_texto_bibliografico(conceito.get("display_name", ""))
            for conceito in obra.get("concepts", [])[:5]
            if isinstance(conceito, dict) and conceito.get("display_name")
        ]
    return "; ".join(dict.fromkeys(termo for termo in keywords if termo))


def consultar_openalex_por_doi(
    http: ClienteHTTPResiliente,
    doi: str,
    precisa_resumo: bool,
    precisa_kw: bool,
    params_cfg: ParametrosExtracaoResumos = ParametrosExtracaoResumos(),
    logger: logging.Logger | None = None,
) -> tuple[str, str]:
    """Consulta resumo e/ou palavras-chave faltantes na API OpenAlex via DOI.

    Args:
        http: Cliente HTTP resiliente usado para realizar a requisição.
        doi: Identificador DOI puro da publicação.
        precisa_resumo: Indica se o resumo deve ser extraído quando disponível.
        precisa_kw: Indica se palavras-chave devem ser extraídas quando disponíveis.
        params_cfg: Parâmetros de timeout e contato da etapa.
        logger: Logger opcional para registrar falhas de consulta.

    Returns:
        Tupla ``(resumo, palavras_chave)`` higienizada.
    """
    log = logger or obter_logger("extrair_resumos_palavras_chave", familia="01")
    doi_codificado = urllib.parse.quote(doi, safe="/")
    url = f"https://api.openalex.org/works/https://doi.org/{doi_codificado}"
    params = {"mailto": params_cfg.email_contato} if params_cfg.email_contato else {}
    try:
        data = http.get_json(url, params=params, timeout=params_cfg.timeout_api)
    except (requests.RequestException, ValueError, TypeError) as exc:
        log.debug("Falha na consulta OpenAlex por DOI '%s': %s", doi, exc)
        return "", ""

    if not isinstance(data, dict):
        return "", ""
    resumo = (
        reconstruir_abstract_openalex(data.get("abstract_inverted_index"))
        if precisa_resumo
        else ""
    )
    kw = extrair_keywords_openalex(data) if precisa_kw else ""
    return resumo, kw


def consultar_crossref_por_doi(
    http: ClienteHTTPResiliente,
    doi: str,
    precisa_resumo: bool,
    precisa_kw: bool,
    params_cfg: ParametrosExtracaoResumos = ParametrosExtracaoResumos(),
    logger: logging.Logger | None = None,
) -> tuple[str, str]:
    """Consulta resumo e/ou assuntos faltantes na API CrossRef via DOI.

    Args:
        http: Cliente HTTP resiliente usado para realizar a requisição.
        doi: Identificador DOI puro da publicação.
        precisa_resumo: Indica se o resumo deve ser extraído quando disponível.
        precisa_kw: Indica se os assuntos/palavras-chave devem ser extraídos.
        params_cfg: Parâmetros de timeout e contato da etapa.
        logger: Logger opcional para registrar falhas de consulta.

    Returns:
        Tupla ``(resumo, palavras_chave)`` higienizada.
    """
    log = logger or obter_logger("extrair_resumos_palavras_chave", familia="01")
    doi_codificado = urllib.parse.quote(doi, safe="")
    url = f"https://api.crossref.org/works/{doi_codificado}"
    params = {"mailto": params_cfg.email_contato} if params_cfg.email_contato else {}
    try:
        data = http.get_json(url, params=params, timeout=params_cfg.timeout_api)
    except (requests.RequestException, ValueError, TypeError) as exc:
        log.debug("Falha na consulta CrossRef por DOI '%s': %s", doi, exc)
        return "", ""

    if not isinstance(data, dict) or not isinstance(data.get("message"), dict):
        return "", ""
    msg = data["message"]

    resumo = limpar_texto_bibliografico(msg.get("abstract", "")) if precisa_resumo else ""
    kw = ""
    if precisa_kw:
        assuntos = [
            limpar_texto_bibliografico(s)
            for s in msg.get("subject", [])
            if limpar_texto_bibliografico(s)
        ]
        kw = "; ".join(dict.fromkeys(assuntos))
    return resumo, kw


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
    """Busca metadados na OpenAlex pelo título com validação cruzada.

    Args:
        http: Cliente HTTP resiliente usado para realizar a busca.
        titulo: Título da obra a ser pesquisada.
        precisa_resumo: Indica se o resumo deve ser recuperado no *match* válido.
        precisa_kw: Indica se palavras-chave devem ser recuperadas no *match* válido.
        ano_local: Ano de publicação conhecido localmente para validação.
        autores_local: Autores conhecidos localmente para validação.
        params_cfg: Limiares de similaridade, tolerância e timeouts da etapa.
        logger: Logger opcional para registrar falhas de busca.

    Returns:
        Tupla ``(resumo, palavras_chave)`` da primeira obra válida ou ``("", "")``.
    """
    if not isinstance(titulo, str) or len(titulo.strip()) < 10:
        return "", ""
    log = logger or obter_logger("extrair_resumos_palavras_chave", familia="01")
    titulo_limpo = re.sub(r"[^\w\s]", " ", titulo).strip()
    params: dict[str, Any] = {"search": titulo_limpo, "per-page": 5}
    if params_cfg.email_contato:
        params["mailto"] = params_cfg.email_contato

    try:
        data = http.get_json(
            "https://api.openalex.org/works",
            params=params,
            timeout=params_cfg.timeout_api,
        )
    except (requests.RequestException, ValueError, TypeError) as exc:
        log.debug("Falha na consulta OpenAlex por título: %s", exc)
        return "", ""

    if not isinstance(data, dict):
        return "", ""

    for obra in data.get("results", []):
        if not isinstance(obra, dict):
            continue
        titulo_api = obra.get("title") or ""
        sim = calcular_similaridade_titulos(titulo, titulo_api)
        autores_api = [
            autor.get("author", {}).get("display_name", "")
            for autor in obra.get("authorships", [])
            if isinstance(autor, dict)
            and isinstance(autor.get("author"), dict)
            and autor["author"].get("display_name")
        ]
        if not validar_match_bibliografico(
            titulo_local=titulo,
            titulo_api=titulo_api,
            sim_titulo=sim,
            ano_local=ano_local,
            ano_api=obra.get("publication_year"),
            autores_local=autores_local,
            autores_api=autores_api,
            limiar_base=params_cfg.limiar_similaridade,
            limiar_sem_autor=params_cfg.limiar_sem_autor,
            tolerancia_anos=params_cfg.tolerancia_anos,
        ):
            continue

        resumo = (
            reconstruir_abstract_openalex(obra.get("abstract_inverted_index"))
            if precisa_resumo
            else ""
        )
        kw = extrair_keywords_openalex(obra) if precisa_kw else ""
        return resumo, kw
    return "", ""


def _ler_html_limitado(resp: Any, max_bytes: int) -> str:
    """Lê resposta HTTP em chunks até ``max_bytes`` preservando descompressão.

    Args:
        resp: Objeto de resposta HTTP com suporte a ``iter_content`` e ``encoding``.
        max_bytes: Limite máximo de bytes acumulados.

    Returns:
        Conteúdo HTML decodificado como string.
    """
    chunks: list[bytes] = []
    lidos = 0
    for pedaco in resp.iter_content(chunk_size=CHUNK_LEITURA_HTML_BYTES):
        if not pedaco:
            continue
        restante = max_bytes - lidos
        if restante <= 0:
            break
        fatia = pedaco[:restante]
        chunks.append(fatia)
        lidos += len(fatia)
        if lidos >= max_bytes:
            break

    raw_bytes = b"".join(chunks)
    encoding = (
        resp.encoding
        if (resp.encoding and resp.encoding.lower() != "iso-8859-1")
        else "utf-8"
    )
    return raw_bytes.decode(encoding, errors="replace")


def _extrair_resumo_html(soup: BeautifulSoup, min_chars: int) -> str:
    """Extrai o resumo de tags meta ou blocos estruturados de páginas HTML.

    Args:
        soup: Árvore ``BeautifulSoup`` da página analisada.
        min_chars: Tamanho mínimo em caracteres para considerar um resumo válido.

    Returns:
        Resumo higienizado ou string vazia se não encontrado.
    """
    for attrs in _META_TAGS_RESUMO:
        tag = soup.find("meta", attrs=attrs)
        if tag and tag.get("content"):
            candidato = limpar_texto_bibliografico(str(tag["content"]))
            if len(candidato) > min_chars:
                return candidato

    for seletor in _SELETORES_HTML_RESUMO:
        bloco = soup.select_one(seletor)
        if not bloco:
            continue
        texto_bloco = limpar_texto_bibliografico(bloco.get_text(" "))
        texto_bloco = re.sub(
            r"^(Resumo|Abstract|Resumen)\s*:?\s*",
            "",
            texto_bloco,
            flags=re.IGNORECASE,
        )
        if len(texto_bloco) > min_chars:
            return texto_bloco
    return ""


def _extrair_palavras_chave_html(soup: BeautifulSoup) -> str:
    """Extrai palavras-chave únicas de tags meta ou blocos de periódicos.

    Args:
        soup: Árvore ``BeautifulSoup`` da página analisada.

    Returns:
        Palavras-chave únicas separadas por ``; ``.
    """
    keywords: list[str] = []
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
        keywords.extend(
            limpar_texto_bibliografico(p)
            for p in re.split(r"[;,]", conteudo)
            if limpar_texto_bibliografico(p)
        )

    if not keywords:
        bloco_kw = soup.select_one("section.item.keywords span.value")
        if bloco_kw:
            keywords.extend(
                limpar_texto_bibliografico(p)
                for p in re.split(r"[;,]", bloco_kw.get_text(" "))
                if limpar_texto_bibliografico(p)
            )

    return "; ".join(dict.fromkeys(keywords))


def _fechar_resposta_segura(resp: Any) -> None:
    """Fecha resposta HTTP simulada ou real com segurança.

    Args:
        resp: Objeto de resposta HTTP potencialmente com método ``close``.
    """
    close_fn = getattr(resp, "close", None)
    if callable(close_fn):
        close_fn()


def fazer_scraping_metadados(
    http: ClienteHTTPResiliente,
    url: str,
    precisa_resumo: bool,
    precisa_kw: bool,
    params_cfg: ParametrosExtracaoResumos = ParametrosExtracaoResumos(),
    logger: logging.Logger | None = None,
) -> tuple[str, str]:
    """Extrai resumo e palavras-chave de páginas HTML acadêmicas.

    Args:
        http: Cliente HTTP resiliente usado para baixar a página.
        url: Endereço HTTP/HTTPS da publicação ou repositório.
        precisa_resumo: Indica se o resumo deve ser extraído da página.
        precisa_kw: Indica se palavras-chave devem ser extraídas da página.
        params_cfg: Parâmetros de timeout, tamanho máximo e tamanho mínimo.
        logger: Logger opcional para registrar avisos de *scraping*.

    Returns:
        Tupla ``(resumo, palavras_chave)`` extraída da página HTML.
    """
    if not isinstance(url, str) or not url.startswith("http"):
        return "", ""
    if url.lower().endswith(".pdf") or "/download/" in url.lower():
        return "", ""

    log = logger or obter_logger("extrair_resumos_palavras_chave", familia="01")
    resp: Any = None
    try:
        resp = http.requisitar(
            "GET",
            url,
            headers=HEADERS_WEB,
            timeout=params_cfg.timeout_web,
            allow_redirects=True,
        )
        headers = getattr(resp, "headers", {}) or {}
        content_type = str(headers.get("Content-Type", "")).lower()
        try:
            content_length = int(headers.get("Content-Length") or 0)
        except ValueError:
            content_length = 0

        status_code = getattr(resp, "status_code", 200)
        if (
            status_code != 200
            or "text/html" not in content_type
            or content_length > params_cfg.max_html_bytes
        ):
            log.debug(
                "Scraping ignorado para '%s' (HTTP=%s, type='%s', size=%d)",
                url,
                status_code,
                content_type,
                content_length,
            )
            return "", ""

        html_texto = _ler_html_limitado(resp, params_cfg.max_html_bytes)
        soup = BeautifulSoup(html_texto, "html.parser")
        resumo = (
            _extrair_resumo_html(soup, params_cfg.min_chars_resumo)
            if precisa_resumo
            else ""
        )
        kw = _extrair_palavras_chave_html(soup) if precisa_kw else ""
        return resumo, kw
    except (requests.RequestException, UnicodeDecodeError, ValueError) as exc:
        log.debug("Falha no scraping HTML de '%s': %s", url, exc)
        return "", ""
    finally:
        if resp is not None:
            _fechar_resposta_segura(resp)


def _aplicar_candidato(
    resumo: str,
    kw: str,
    fonte: str,
    novo_resumo: str,
    novo_kw: str,
    rotulo_fonte: str,
) -> tuple[str, str, str]:
    """Atualiza resumo, palavras-chave e origem apenas para campos vazios.

    Args:
        resumo: Resumo atual acumulado.
        kw: Palavras-chave atuais acumuladas.
        fonte: Rótulo atual da fonte de recuperação.
        novo_resumo: Resumo candidato obtido na etapa atual.
        novo_kw: Palavras-chave candidatas obtidas na etapa atual.
        rotulo_fonte: Nome da fonte correspondente aos candidatos atuais.

    Returns:
        Tupla ``(resumo, kw, fonte)`` atualizada.
    """
    if not resumo and novo_resumo:
        resumo = novo_resumo
        fonte = rotulo_fonte
    if not kw and novo_kw:
        kw = novo_kw
    return resumo, kw, fonte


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
    """Executa consulta em cascata (DOI -> Título -> Scraping) para campos vazios.

    Args:
        http: Cliente HTTP resiliente utilizado nas consultas externas.
        doi: DOI puro do registro, quando disponível.
        titulo: Título do registro bibliográfico.
        url_original: URL ou DOI normalizado original do registro.
        ano_local: Ano de publicação conhecido localmente.
        autores_local: Autores conhecidos localmente.
        resumo_inicial: Resumo já existente antes da consulta em cascata.
        kw_inicial: Palavras-chave já existentes antes da consulta em cascata.
        fonte_inicial: Rótulo inicial da origem dos dados.
        params_cfg: Parâmetros de configuração da extração.
        logger: Logger opcional para rastrear falhas e etapas.

    Returns:
        Tupla ``(resumo, palavras_chave, fonte)`` higienizada após a cascata.
    """
    resumo, kw, fonte = resumo_inicial, kw_inicial, fonte_inicial

    if doi and (not resumo or not kw):
        r_oa, k_oa = consultar_openalex_por_doi(
            http, doi, not resumo, not kw, params_cfg=params_cfg, logger=logger
        )
        resumo, kw, fonte = _aplicar_candidato(
            resumo, kw, fonte, r_oa, k_oa, "OpenAlex (DOI)"
        )

    if doi and (not resumo or not kw):
        r_cr, k_cr = consultar_crossref_por_doi(
            http, doi, not resumo, not kw, params_cfg=params_cfg, logger=logger
        )
        resumo, kw, fonte = _aplicar_candidato(
            resumo, kw, fonte, r_cr, k_cr, "CrossRef (DOI)"
        )

    if (not resumo or not kw) and "corrompida" not in titulo.lower():
        r_t, k_t = consultar_openalex_por_titulo(
            http,
            titulo,
            not resumo,
            not kw,
            ano_local=ano_local,
            autores_local=autores_local,
            params_cfg=params_cfg,
            logger=logger,
        )
        resumo, kw, fonte = _aplicar_candidato(
            resumo, kw, fonte, r_t, k_t, "OpenAlex (Título)"
        )

    if (not resumo or not kw) and url_original.startswith("http"):
        r_web, k_web = fazer_scraping_metadados(
            http,
            url_original,
            not resumo,
            not kw,
            params_cfg=params_cfg,
            logger=logger,
        )
        resumo, kw, fonte = _aplicar_candidato(
            resumo, kw, fonte, r_web, k_web, "Scraping HTML (OJS/SciELO/DSpace)"
        )

    return (
        limpar_texto_bibliografico(resumo),
        limpar_texto_bibliografico(kw),
        fonte,
    )


def carregar_cache_existente(arq_saida: Path) -> dict[str, tuple[str, str]]:
    """Carrega resumos e palavras-chave já consolidados em ``arq_saida``.

    Args:
        arq_saida: Caminho do CSV consolidado de saída da etapa.

    Returns:
        Dicionário mapeando ``id_ref`` para ``(resumo, palavras_chave)``.
    """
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


def _formatar_caminho_relativo(caminho: Path) -> str:
    """Formata um caminho relativo à raiz do projeto quando possível.

    Args:
        caminho: Caminho de arquivo a ser formatado.

    Returns:
        Caminho relativo em formato POSIX ou caminho absoluto caso fora da raiz.
    """
    try:
        return caminho.relative_to(DIRETORIO_RAIZ).as_posix()
    except ValueError:
        return caminho.as_posix()


def gerar_relatorio_resumos(
    total: int,
    contagem_fontes: dict[str, int],
    sem_resumo: list[dict[str, str]],
    nome_entrada: str,
    caminho_log: Path | None = None,
    nome_saida: str = "dados/01_identificacao_completa.csv",
) -> None:
    """Grava o relatório estruturado de extração em ``logs/relatorio_resumos.md``.

    Args:
        total: Quantidade total de registros avaliados.
        contagem_fontes: Contagem de registros por origem ou status de extração.
        sem_resumo: Lista de dicionários com registros sem resumo recuperado.
        nome_entrada: Rótulo ou caminho da base de entrada processada.
        caminho_log: Caminho opcional de destino do relatório Markdown.
        nome_saida: Rótulo ou caminho do arquivo CSV gerado.
    """
    destino_log = caminho_log or (PASTA_LOGS / "relatorio_resumos.md")
    agora = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    com_resumo = total - len(sem_resumo)
    percentual = (com_resumo / total * 100) if total else 0.0

    linhas = [
        "# Relatório de Extração de Resumos e Palavras-Chave",
        "",
        f"- **Data/Hora da Execução:** `{agora}`",
        f"- **Base de Entrada:** `{nome_entrada}`",
        f"- **Arquivo Gerado:** `{nome_saida}`",
        f"- **Cobertura de Resumos:** `{com_resumo}/{total}` ({percentual:.1f}%)",
        "",
        "## 1. Distribuição por Origem da Recuperação",
        "",
        "| Origem / Método | Registros |",
        "| :--- | :---: |",
    ]
    for origem, qtd in contagem_fontes.items():
        linhas.append(f"| {origem} | {qtd} |")

    linhas.extend(["", "## 2. Registros Sem Resumo Recuperado", ""])
    if sem_resumo:
        linhas.extend(
            [
                "| ID | Triagem | Título | Link / DOI |",
                "| :--- | :---: | :--- | :--- |",
            ]
        )
        for item in sem_resumo:
            titulo_limpo = item["titulo"].replace("|", "\\|")[:75]
            link_limpo = item["link"] if item["link"] else "—"
            linhas.append(
                f"| `{item['id_ref']}` | {item['status']} | {titulo_limpo} | {link_limpo} |"
            )
    else:
        linhas.append("Todos os registros possuem resumo preenchido.")

    salvar_texto_atomico("\n".join(linhas) + "\n", destino_log)


def _registrar_sem_resumo(
    sem_resumo: list[dict[str, str]],
    id_ref: str,
    status_triagem: str,
    titulo: str,
    link: str,
) -> None:
    """Adiciona registro sem resumo à lista consolidada do relatório.

    Args:
        sem_resumo: Lista acumuladora de registros sem resumo.
        id_ref: Identificador da referência bibliográfica.
        status_triagem: Status do registro na triagem da Família 02.
        titulo: Título da publicação.
        link: DOI ou URL associado ao registro.
    """
    sem_resumo.append(
        {
            "id_ref": id_ref,
            "status": status_triagem,
            "titulo": titulo,
            "link": link,
        }
    )


def _processar_registro(
    row: pd.Series,
    *,
    blacklist: dict[str, str],
    cache: dict[str, tuple[str, str]],
    cache_neg: CacheNegativo,
    mapa_triagem: dict[str, str],
    http: ClienteHTTPResiliente,
    params_cfg: ParametrosExtracaoResumos,
    contagem_fontes: dict[str, int],
    sem_resumo: list[dict[str, str]],
    dry_run: bool,
    logger: logging.Logger,
) -> tuple[str, str, bool, bool]:
    """Processa um registro bibliográfico e retorna ``(resumo, kw, consultou, pulou_neg)``.

    Args:
        row: Linha do ``DataFrame`` representando uma referência bibliográfica.
        blacklist: Mapa de identificadores bloqueados e seus motivos.
        cache: Cache de resumos e palavras-chave já existentes na saída.
        cache_neg: Instância de cache negativo para evitar reconsultas infrutíferas.
        mapa_triagem: Mapeamento de ``id_ref`` para status de triagem.
        http: Cliente HTTP resiliente utilizado na recuperação em cascata.
        params_cfg: Parâmetros de execução da extração.
        contagem_fontes: Dicionário atualizado com a origem de cada registro.
        sem_resumo: Lista atualizada com registros sem resumo recuperado.
        dry_run: Indica se a execução ocorre sem persistir alterações de cache.
        logger: Logger da etapa para registro de eventos e diagnósticos.

    Returns:
        Tupla ``(resumo, palavras_chave, consultou_rede, pulou_cache_negativo)``.
    """
    id_ref = str(row.get("id_ref", "")).strip()
    titulo = str(row.get("titulo", ""))
    autores_local = str(row.get("autores", "")).strip()
    ano_local = str(row.get("ano", "")).strip()
    url_original = normalizar_doi_ou_url(str(row.get("doi_ou_url", "")).strip())
    doi = extrair_doi_puro(url_original)
    status_triagem = mapa_triagem.get(id_ref, "N/A")

    if id_ref in blacklist:
        contagem_fontes["Ignorado (Blacklist)"] += 1
        logger.debug("[%s] Ignorado (Blacklist): %s", id_ref, blacklist[id_ref])
        return "", "", False, False

    resumo_entrada = limpar_texto_bibliografico(row.get("resumo", ""))
    kw_entrada = limpar_texto_bibliografico(row.get("palavras_chave", ""))
    resumo_cache, kw_cache = cache.get(id_ref, ("", ""))

    resumo = resumo_entrada or resumo_cache
    kw = kw_entrada or kw_cache

    if resumo and kw:
        fonte_completa = (
            "Preservado de `01_identificacao_bruta_enriquecido.csv`"
            if resumo_entrada
            else "Cache existente (`01_identificacao_completa.csv`)"
        )
        contagem_fontes[fonte_completa] += 1
        return resumo, kw, False, False

    fonte = (
        "Preservado de `01_identificacao_bruta_enriquecido.csv`"
        if resumo_entrada
        else (
            "Cache existente (`01_identificacao_completa.csv`)"
            if resumo_cache
            else "Não encontrado"
        )
    )
    resumo_antes, kw_antes = resumo, kw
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
        contagem_fontes["Ignorado (Cache Negativo)"] += 1
        logger.debug("[%s] Pulado via cache negativo.", id_ref)
        if not resumo:
            _registrar_sem_resumo(
                sem_resumo, id_ref, status_triagem, titulo, url_original
            )
        return resumo, kw, False, True

    campos_faltantes = ",".join(
        campo
        for campo, ausente in (
            ("resumo", not resumo_antes),
            ("palavras-chave", not kw_antes),
        )
        if ausente
    )
    logger.info("[%s] Buscando %s: %s", id_ref, campos_faltantes, titulo[:70])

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

    novos_campos: list[str] = []
    if resumo_limpo and not resumo_antes:
        novos_campos.append(f"resumo ({len(resumo_limpo)} chars)")
    if kw_limpo and not kw_antes:
        novos_campos.append("palavras-chave")

    if novos_campos:
        logger.info(
            "[%s] Recuperado via %s: %s", id_ref, fonte, ", ".join(novos_campos)
        )
    else:
        logger.debug("[%s] Nenhum novo resumo ou palavra-chave recuperado.", id_ref)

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
        _registrar_sem_resumo(
            sem_resumo, id_ref, status_triagem, titulo, url_original
        )

    return resumo_limpo, kw_limpo, True, False


def executar(
    config: ConfigGlobal | None = None,
    dry_run: bool = False,
    *,
    entrada: str | Path | None = None,
    saida: str | Path | None = None,
    arquivo_triagem: str | Path | None = None,
    caminho_relatorio: Path | None = None,
    caminho_blacklist: Path | None = None,
    forcar_reconsulta: bool = False,
    criar_backup: bool = True,
    http_client: ClienteHTTPResiliente | None = None,
    cache_negativo: CacheNegativo | None = None,
) -> ResultadoEtapa:
    """Executa a extração incremental de resumos e palavras-chave.

    Args:
        config: Configuração global do pipeline; usa ``CONFIG`` quando omitido.
        dry_run: Executa em simulação sem gravar CSV, cache ou relatório.
        entrada: Caminho opcional de entrada para sobrescrever o padrão.
        saida: Caminho opcional de saída para sobrescrever o padrão.
        arquivo_triagem: Caminho opcional da planilha de triagem.
        caminho_relatorio: Caminho opcional do relatório Markdown gerado.
        caminho_blacklist: Caminho opcional do JSON de *blacklist*.
        forcar_reconsulta: Se ``True``, ignora o cache negativo existente.
        criar_backup: Se ``True``, gera snapshot antes da escrita atômica do CSV.
        http_client: Cliente HTTP injetável para testes ou execução customizada.
        cache_negativo: Instância de ``CacheNegativo`` injetável para testes.

    Returns:
        Objeto ``ResultadoEtapa`` com métricas, alertas, erros e artefatos.
    """
    cfg_efetiva = config or CONFIG
    destino_relatorio = caminho_relatorio or (PASTA_LOGS / "relatorio_resumos.md")
    destino_blacklist = caminho_blacklist or ARQUIVO_BLACKLIST_ENRIQUECIMENTO

    logger = obter_logger("extrair_resumos_palavras_chave", familia="01")
    resultado = ResultadoEtapa(
        etapa="extrair_resumos_palavras_chave",
        familia="01",
        dry_run=dry_run,
    )

    params_cfg = ParametrosExtracaoResumos.a_partir_config(cfg_efetiva)
    arq_entrada, arq_saida, arq_triagem, colunas_saida = carregar_config_execucao(
        entrada, saida, arquivo_triagem
    )

    registrar_separador_etapa(
        logger,
        "Extração Incremental de Resumos e Palavras-Chave",
        dry_run=dry_run,
    )

    if not arq_entrada.exists():
        msg_erro = (
            f"Base de entrada para extração de resumos não encontrada: `{arq_entrada}`."
        )
        resultado.registrar_erro(msg_erro)
        resultado.mensagem = "Extração de resumos abortada: arquivo de origem ausente."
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
    except (OSError, pd.errors.EmptyDataError, pd.errors.ParserError) as exc:
        msg_erro = f"Falha ao ler `{arq_entrada.name}`: {exc}"
        resultado.registrar_erro(msg_erro)
        resultado.mensagem = "Extração de resumos abortada por erro de leitura na base."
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
    blacklist = carregar_blacklist(destino_blacklist)

    resumos: list[str] = []
    palavras_chave_lista: list[str] = []
    total = len(df)
    contagem_fontes: dict[str, int] = {chave: 0 for chave in _FONTES_INICIAIS}
    sem_resumo: list[dict[str, str]] = []
    consultas_realizadas = 0
    ignorados_cache_neg = 0

    try:
        for _, row in df.iterrows():
            resumo_item, kw_item, consultou, pulou_neg = _processar_registro(
                row,
                blacklist=blacklist,
                cache=cache,
                cache_neg=cache_neg,
                mapa_triagem=mapa_triagem,
                http=http,
                params_cfg=params_cfg,
                contagem_fontes=contagem_fontes,
                sem_resumo=sem_resumo,
                dry_run=dry_run,
                logger=logger,
            )
            resumos.append(resumo_item)
            palavras_chave_lista.append(kw_item)
            if consultou:
                consultas_realizadas += 1
            if pulou_neg:
                ignorados_cache_neg += 1

            if (
                not dry_run
                and consultou
                and consultas_realizadas % BATCH_SALVAMENTO_ENRIQUECIMENTO == 0
            ):
                cache_neg.salvar()
    finally:
        if not dry_run:
            cache_neg.salvar()

    df["resumo"] = resumos
    df["palavras_chave"] = palavras_chave_lista
    for col in colunas_saida:
        if col not in df.columns:
            df[col] = ""

    if not dry_run:
        salvar_csv_atomico(df[colunas_saida], arq_saida, criar_backup=criar_backup)
        gerar_relatorio_resumos(
            total=total,
            contagem_fontes=contagem_fontes,
            sem_resumo=sem_resumo,
            nome_entrada=_formatar_caminho_relativo(arq_entrada),
            caminho_log=destino_relatorio,
            nome_saida=_formatar_caminho_relativo(arq_saida),
        )
        resultado.registrar_artefato(arq_saida)
        resultado.registrar_artefato(destino_relatorio)

    encontrados_resumo = sum(1 for r in resumos if r.strip())
    encontrados_kw = sum(1 for k in palavras_chave_lista if k.strip())
    aprovados_sem_resumo = sum(
        1 for item in sem_resumo if item.get("status") == "Aprovado"
    )

    resultado.registrar_metrica("registros_totais", total)
    resultado.registrar_metrica("registros_com_resumo", encontrados_resumo)
    resultado.registrar_metrica("registros_com_palavras_chave", encontrados_kw)
    resultado.registrar_metrica("registros_sem_resumo", len(sem_resumo))
    resultado.registrar_metrica("aprovados_sem_resumo", aprovados_sem_resumo)
    resultado.registrar_metrica("consultas_rede", consultas_realizadas)
    resultado.registrar_metrica("ignorados_cache_negativo", ignorados_cache_neg)

    if sem_resumo:
        rel_fmt = _formatar_caminho_relativo(destino_relatorio)
        msg_alerta = (
            f"{len(sem_resumo)} registro(s) permanecem sem resumo recuperado "
            f"({aprovados_sem_resumo} aprovado(s) na triagem; veja `{rel_fmt}`)."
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
        help="Caminho alternativo para o CSV de entrada.",
    )
    parser.add_argument(
        "--forcar-reconsulta",
        action="store_true",
        help="Ignora o cache negativo e reconsulta todos os registros sem resumo/palavras-chave.",
    )
    parser.add_argument(
        "--sem-backup",
        action="store_true",
        help="Não gera snapshots pré-escrita em dados/.historico/.",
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
