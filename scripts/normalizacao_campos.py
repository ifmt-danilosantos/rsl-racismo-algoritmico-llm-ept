"""Funções utilitárias de higienização e canonicalização de campos da RSL.

Este módulo reúne rotinas puras para limpeza textual, reparo de falhas de
codificação (*mojibake*) e normalização de metadados bibliográficos
(títulos, resumos, identificadores DOI, URLs e anos de publicação) utilizados
nas etapas de ingestão, enriquecimento e validação do pipeline da Revisão
Sistemática da Literatura (protocolo PRISMA).

Principais responsabilidades:
    - Reparar sequências comuns de *mojibake* (UTF-8 interpretado como
      Latin-1/CP1252) sem introduzir caracteres de substituição inválidos.
    - Remover marcações HTML/JATS, decodificar entidades HTML, colapsar
      espaços em branco e filtrar sentinelas nulas (``N/A``, ``NAN``, etc.).
    - Extrair identificadores DOI puros em caixa baixa e canonicalizá-los no
      formato ``https://doi.org/<doi>``.
    - Padronizar anos de publicação no formato ``YYYY`` (1900–2099) ou na
      sentinela explícita ``XXXX``.
"""

import html
import re

PADRAO_MOJIBAKE: re.Pattern[str] = re.compile(r"(?:Ã[§£¡©ª­³´º¼]|â€[œ”™–—])")
SENTINELAS_NULAS: frozenset[str] = frozenset(
    {"N/A", "NAN", "NONE", "NULL", "UNDEFINED"}
)


def reparar_mojibake(texto: str) -> str:
    """Reverte *mojibake* comum (UTF-8 lido como Latin-1/CP1252) com segurança.

    Verifica previamente se o texto contém padrões típicos de dupla
    codificação antes de tentar a reconversão, descartando o resultado caso
    surja o caractere de substituição Unicode (``\ufffd``).

    Args:
        texto: Cadeia de caracteres potencialmente afetada por *mojibake*.

    Returns:
        Texto com codificação reparada ou a string original caso não haja
        *mojibake* detectado ou a reconversão falhe.
    """
    if not texto or not PADRAO_MOJIBAKE.search(texto):
        return texto
    try:
        reparado = texto.encode("latin-1").decode("utf-8")
        if "�" not in reparado:
            return reparado
    except (UnicodeEncodeError, UnicodeDecodeError):
        pass
    return texto


def limpar_texto_bibliografico(texto: str) -> str:
    """Sanitiza metadados textuais removendo HTML/JATS, *mojibake* e ruídos.

    Aplica sequencialmente o reparo de *mojibake*, a decodificação de
    entidades HTML, a remoção de tags XML/HTML/JATS, o colapso de quebras de
    linha e múltiplos espaços e a filtragem de valores sentinela nulos.

    Args:
        texto: Texto bruto extraído de bases bibliográficas ou APIs.

    Returns:
        String higienizada e aparada, ou string vazia (``""``) caso o valor
        seja inválido ou corresponda a uma sentinela nula.
    """
    if not texto or not isinstance(texto, str):
        return ""
    limpo = reparar_mojibake(texto)
    limpo = html.unescape(limpo)
    limpo = re.sub(r"<[^>]+>", " ", limpo)
    limpo = re.sub(r"[]+", " ", limpo)
    limpo = re.sub(r"\s+", " ", limpo).strip()
    if limpo.upper() in SENTINELAS_NULAS:
        return ""
    return limpo


def extrair_doi_puro(valor: str) -> str:
    """Extrai o identificador DOI canônico em letras minúsculas.

    Localiza o padrão ``10.<prefixo>/<sufixo>`` após higienizar o texto de
    entrada, remove pontuações finais espúrias e balanceia parênteses de
    fechamento excedentes.

    Args:
        valor: String contendo um DOI isolado, URL do resolver ou citação.

    Returns:
        DOI puro normalizado em minúsculas (ex.:
        ``"10.1590/0102-311x00123423"``) ou string vazia (``""``) se nenhum
        DOI válido for encontrado.
    """
    limpo = limpar_texto_bibliografico(valor)
    if not limpo:
        return ""
    match = re.search(
        r"(10\.\d{4,9}/[-._;()/:A-Za-z0-9]+)",
        limpo,
        flags=re.IGNORECASE,
    )
    if not match:
        return ""
    doi_puro = match.group(1).rstrip(".,;").lower()
    # Remove parêntese final sobrando caso o DOI estivesse envolto em parênteses no texto
    while doi_puro.endswith(")") and doi_puro.count(")") > doi_puro.count("("):
        doi_puro = doi_puro[:-1]
    return doi_puro


def normalizar_doi_ou_url(valor: str) -> str:
    """Canonicaliza DOIs para ``https://doi.org/...`` preservando URLs comuns.

    Args:
        valor: Identificador DOI ou endereço HTTP/HTTPS bruto.

    Returns:
        URL canônica do resolver DOI caso um DOI seja extraído, o texto
        higienizado original caso seja outra URL/referência, ou ``""`` se
        vazio.
    """
    limpo = limpar_texto_bibliografico(valor)
    if not limpo:
        return ""
    doi_puro = extrair_doi_puro(limpo)
    if doi_puro:
        return f"https://doi.org/{doi_puro}"
    return limpo


def normalizar_ano(valor: str) -> str:
    """Padroniza o ano de publicação no formato ``YYYY`` ou ``XXXX``.

    Atende à restrição estrutural do esquema de validação Frictionless Data,
    aceitando anos entre 1900 e 2099 ou a marcação explícita de ano
    desconhecido (``"XXXX"``).

    Args:
        valor: Representação textual do ano de publicação.

    Returns:
        String de quatro dígitos (``"YYYY"``), ``"XXXX"`` ou string vazia
        (``""``) quando não for possível extrair um ano válido.
    """
    limpo = limpar_texto_bibliografico(valor)
    if not limpo:
        return ""
    if limpo.upper() == "XXXX":
        return "XXXX"
    match = re.search(r" (19\d{2}|20\d{2}) ", limpo)
    return match.group(1) if match else ""
