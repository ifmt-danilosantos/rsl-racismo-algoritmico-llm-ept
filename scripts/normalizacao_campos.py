import html
import re


def limpar_texto_bibliografico(texto: str) -> str:
    """Remove tags HTML/JATS (<jats:p>, etc.), decodifica entidades e colapsa quebras de linha."""
    if not texto or not isinstance(texto, str):
        return ""
    limpo = html.unescape(texto)
    limpo = re.sub(r"<[^>]+>", " ", limpo)
    limpo = re.sub(r"[\r\n\t]+", " ", limpo)
    limpo = re.sub(r"\s+", " ", limpo).strip()
    if limpo.upper() in {"N/A", "NAN", "NONE", "NULL"}:
        return ""
    return limpo


def normalizar_doi_ou_url(valor: str) -> str:
    """Canonicaliza DOIs (10.xxxx/..., doi:10.xxxx/..., http://dx.doi.org/...) para https://doi.org/10.xxxx/..."""
    limpo = limpar_texto_bibliografico(valor)
    if not limpo:
        return ""
    match = re.search(r"(10\.\d{4,9}/[-._;()/:A-Za-z0-9]+)", limpo)
    if match:
        doi_puro = match.group(1).rstrip(".,;")
        return f"https://doi.org/{doi_puro}"
    return limpo
