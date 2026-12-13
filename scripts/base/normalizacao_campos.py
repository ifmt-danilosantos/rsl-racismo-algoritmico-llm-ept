"""Funções utilitárias de higienização e canonicalização de campos da RSL.

Este módulo reúne rotinas puras para limpeza textual, reparo de falhas de
codificação (*mojibake*) e normalização de metadados bibliográficos
(títulos, resumos, identificadores DOI, URLs e anos de publicação) utilizados
nas etapas de ingestão, enriquecimento e validação do pipeline da Revisão
Sistemática da Literatura (protocolo PRISMA).
"""

import html
import re

PADRAO_MOJIBAKE: re.Pattern[str] = re.compile(r"(?:Ã[§£¡©ª­³´º¼]|â€[œ”™–—])")
PADRAO_DOI_CRU: re.Pattern[str] = re.compile(
    r"(10\.\d{4,9}/[-._;()/:A-Za-z0-9]+)",
    flags=re.IGNORECASE,
)
SENTINELAS_NULAS: frozenset[str] = frozenset(
    {"N/A", "NAN", "NONE", "NULL", "UNDEFINED"}
)


def reparar_mojibake(texto: str) -> str:
    """Reverte dupla codificação UTF-8 interpretada como Latin-1/CP1252."""
    if not texto or not any(ch in texto for ch in ("Ã", "Â", "â")):
        return texto
    for codificacao in ("cp1252", "latin-1"):
        try:
            reparado = texto.encode(codificacao).decode("utf-8")
            if reparado != texto:
                return reparado
        except (UnicodeEncodeError, UnicodeDecodeError):
            continue
    return texto


def limpar_texto_bibliografico(texto: str) -> str:
    """Sanitiza metadados textuais removendo HTML/JATS, *mojibake* e ruídos."""
    if not texto or not isinstance(texto, str):
        return ""
    limpo = reparar_mojibake(texto)
    limpo = html.unescape(limpo)
    limpo = re.sub(r"<[^>]+>", " ", limpo)
    limpo = re.sub(r"[\r\n\t]+", " ", limpo)
    limpo = re.sub(r"\s+", " ", limpo).strip()
    if limpo.upper() in SENTINELAS_NULAS:
        return ""
    return limpo


def extrair_doi_puro(valor: str) -> str:
    """Extrai o identificador DOI canônico em letras minúsculas."""
    limpo = limpar_texto_bibliografico(valor)
    if not limpo:
        return ""
    match = PADRAO_DOI_CRU.search(limpo)
    if not match:
        return ""
    doi_puro = match.group(1).rstrip(".,;").lower()
    while doi_puro.endswith(")") and doi_puro.count(")") > doi_puro.count("("):
        doi_puro = doi_puro[:-1]
    return doi_puro


def normalizar_doi_ou_url(valor: str) -> str:
    """Canonicaliza DOIs para ``https://doi.org/...`` preservando URLs comuns."""
    limpo = limpar_texto_bibliografico(valor)
    if not limpo:
        return ""
    doi_puro = extrair_doi_puro(limpo)
    if doi_puro:
        return f"https://doi.org/{doi_puro}"
    return limpo


def normalizar_ano(valor: str) -> str:
    """Padroniza o ano de publicação no formato ``YYYY`` ou ``XXXX``."""
    limpo = limpar_texto_bibliografico(valor)
    if not limpo:
        return ""
    if limpo.upper() == "XXXX":
        return "XXXX"
    match = re.search(r"\b(19\d{2}|20\d{2})\b", limpo)
    return match.group(1) if match else ""
