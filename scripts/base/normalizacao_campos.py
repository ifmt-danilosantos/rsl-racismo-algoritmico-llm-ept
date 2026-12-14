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

PADRAO_MOJIBAKE: re.Pattern[str] = re.compile(r"(?:Ã[§£¡©ª\xad³´º¼]|â€[œ”™–—])")
PADRAO_DOI_CRU: re.Pattern[str] = re.compile(
    r"(10\.\d{4,9}/[-._;()/:A-Za-z0-9]+)", flags=re.IGNORECASE
)
PADRAO_CONTROLE_ASCII: re.Pattern[str] = re.compile(
    r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]"
)
SENTINELAS_NULAS: frozenset[str] = frozenset(
    {"N/A", "NAN", "NONE", "NULL", "UNDEFINED", "<NA>", "NAT"}
)


def reparar_mojibake(texto: str) -> str:
    """Reverte dupla codificação UTF-8 interpretada como Latin-1/CP1252."""
    if not texto or not PADRAO_MOJIBAKE.search(texto):
        return texto
    try:
        reparado = texto.encode("latin-1").decode("utf-8")
        return reparado if reparado else texto
    except (UnicodeEncodeError, UnicodeDecodeError):
        try:
            reparado = texto.encode("cp1252").decode("utf-8")
            return reparado if reparado else texto
        except (UnicodeEncodeError, UnicodeDecodeError):
            return texto


def limpar_texto_bibliografico(texto: Any) -> str:
    """Sanitiza metadados textuais removendo HTML/JATS, mojibake e ruídos."""
    if texto is None:
        return ""
    s = str(texto).strip()
    if not s or s.upper() in SENTINELAS_NULAS:
        return ""

    s = reparar_mojibake(s)
    s = html.unescape(s)
    s = re.sub(r"<[^>]+>", " ", s)
    s = PADRAO_CONTROLE_ASCII.sub(" ", s)
    s = re.sub(r"[\r\n\t]+", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


def reconstruir_abstract_openalex(
    inverted_index: dict[str, list[int]] | None,
) -> str:
    """Reconstrói o texto contínuo do resumo a partir do índice invertido OpenAlex."""
    if not inverted_index or not isinstance(inverted_index, dict):
        return ""
    palavras_pos: list[tuple[int, str]] = [
        (pos, palavra)
        for palavra, posicoes in inverted_index.items()
        if isinstance(posicoes, list)
        for pos in posicoes
    ]
    palavras_pos.sort(key=lambda item: item[0])
    return limpar_texto_bibliografico(" ".join(p[1] for p in palavras_pos))


def extrair_doi_puro(valor: Any) -> str:
    """Extrai o identificador DOI canônico em letras minúsculas."""
    if valor is None:
        return ""
    s = str(valor).strip()
    if not s or s.upper() in SENTINELAS_NULAS:
        return ""
    m = PADRAO_DOI_CRU.search(s)
    if not m:
        return ""
    doi = m.group(1).rstrip(".,;)]}")
    return doi.lower()


def normalizar_doi_ou_url(valor: Any) -> str:
    """Canonicaliza DOIs para ``https://doi.org/...`` preservando URLs comuns."""
    if valor is None:
        return ""
    s = str(valor).strip()
    if not s or s.upper() in SENTINELAS_NULAS:
        return ""
    doi = extrair_doi_puro(s)
    if doi and (
        "doi.org" in s.lower()
        or s.lower().startswith("10.")
        or "doi:" in s.lower()
    ):
        return f"https://doi.org/{doi}"
    return s


def normalizar_ano(valor: Any) -> str:
    """Padroniza o ano de publicação no formato ``YYYY`` ou ``XXXX``."""
    if valor is None:
        return "XXXX"
    s = str(valor).strip()
    if not s or s.upper() in SENTINELAS_NULAS:
        return "XXXX"
    m = re.search(r"\b(19\d{2}|20\d{2})\b", s)
    if m:
        return m.group(1)
    return "XXXX"