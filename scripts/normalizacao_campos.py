import html
import re

PADRAO_MOJIBAKE = re.compile(r"(?:Ã[§£¡©ª­³´º¼]|â€[œ”™–—])")
SENTINELAS_NULAS = {"N/A", "NAN", "NONE", "NULL", "UNDEFINED"}


def reparar_mojibake(texto: str) -> str:
    """Tenta reverter mojibake comum (UTF-8 decodificado como Latin-1/CP1252) de forma segura."""
    if not texto or not PADRAO_MOJIBAKE.search(texto):
        return texto
    try:
        reparado = texto.encode("latin-1").decode("utf-8")
        if "\ufffd" not in reparado:
            return reparado
    except (UnicodeEncodeError, UnicodeDecodeError):
        pass
    return texto


def limpar_texto_bibliografico(texto: str) -> str:
    """Remove tags HTML/JATS, repara mojibake, decodifica entidades e colapsa espaços."""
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
    """Extrai o identificador DOI canônico em minúsculas (ex.: 10.1590/0102-311x00123423)."""
    limpo = limpar_texto_bibliografico(valor)
    if not limpo:
        return ""
    match = re.search(r"(10\.\d{4,9}/[-._;()/:A-Za-z0-9]+)", limpo, flags=re.IGNORECASE)
    if not match:
        return ""
    doi_puro = match.group(1).rstrip(".,;").lower()
    # Remove parêntese final sobrando caso o DOI estivesse envolto em parênteses no texto
    while doi_puro.endswith(")") and doi_puro.count(")") > doi_puro.count("("):
        doi_puro = doi_puro[:-1]
    return doi_puro


def normalizar_doi_ou_url(valor: str) -> str:
    """Canonicaliza DOIs para https://doi.org/10.xxxx/... mantendo URLs comuns intactas."""
    limpo = limpar_texto_bibliografico(valor)
    if not limpo:
        return ""
    doi_puro = extrair_doi_puro(limpo)
    if doi_puro:
        return f"https://doi.org/{doi_puro}"
    return limpo


def normalizar_ano(valor: str) -> str:
    """Garante formato YYYY ou XXXX exigido pelo esquema de validação."""
    limpo = limpar_texto_bibliografico(valor)
    if not limpo:
        return ""
    if limpo.upper() == "XXXX":
        return "XXXX"
    match = re.search(r"\b(19\d{2}|20\d{2})\b", limpo)
    return match.group(1) if match else ""
