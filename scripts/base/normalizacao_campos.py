"""Funções utilitárias de higienização e canonicalização de campos da RSL.

Este módulo reúne rotinas puras para limpeza textual, reparo de falhas de
codificação (*mojibake*) e normalização de metadados bibliográficos
(títulos, resumos, identificadores DOI, URLs e anos de publicação) utilizados
nas etapas de ingestão, enriquecimento e validação do pipeline da Revisão
Sistemática da Literatura (protocolo PRISMA).
"""

from __future__ import annotations

import html
import re
from typing import Any

PADRAO_MOJIBAKE: re.Pattern[str] = re.compile(r"(?:Ã[§£¡©ª­³´º¼]|â€[œ”™–—])")
PADRAO_DOI_CRU: re.Pattern[str] = re.compile(
    r"(10\.\d{4,9}/[-._;()/:A-Za-z0-9]+)",
    flags=re.IGNORECASE,
)
PADRAO_CONTROLE_ASCII: re.Pattern[str] = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
SENTINELAS_NULAS: frozenset[str] = frozenset(
    {"N/A", "NAN", "NONE", "NULL", "UNDEFINED", "<NA>", "NAT"}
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


def limpar_texto_bibliografico(texto: Any) -> str:
    """Sanitiza metadados textuais removendo HTML/JATS, *mojibake* e ruídos."""
    if texto is None:
        return ""
    # Proteção contra float('nan') / pd.NA sem depender de pandas
    if isinstance(texto, float) and texto != texto:
        return ""
    bruto = str(texto)
    if not bruto:
        return ""

    limpo = reparar_mojibake(bruto)
    limpo = html.unescape(limpo)
    limpo = re.sub(r"<[^>]+>", " ", limpo)
    limpo = PADRAO_CONTROLE_ASCII.sub("", limpo)
    limpo = re.sub(r"[\r\n\t]+", " ", limpo)
    limpo = re.sub(r"\s+", " ", limpo).strip()
    if limpo.upper() in SENTINELAS_NULAS:
        return ""
    return limpo


def extrair_doi_puro(valor: Any) -> str:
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


def normalizar_doi_ou_url(valor: Any) -> str:
    """Canonicaliza DOIs para ``https://doi.org/...`` preservando URLs comuns."""
    limpo = limpar_texto_bibliografico(valor)
    if not limpo:
        return ""
    doi_puro = extrair_doi_puro(limpo)
    if doi_puro:
        return f"https://doi.org/{doi_puro}"
    if limpo.lower().startswith(("http://", "https://")):
        return limpo.rstrip(".,;")
    return limpo


def normalizar_ano(valor: Any) -> str:
    """Padroniza o ano de publicação no formato ``YYYY`` ou ``XXXX``."""
    limpo = limpar_texto_bibliografico(valor)
    if not limpo:
        return ""
    if limpo.upper() == "XXXX":
        return "XXXX"
    match = re.search(r"\b(19\d{2}|20\d{2})\b", limpo)
    return match.group(1) if match else ""