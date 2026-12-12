"""Funções compartilhadas de normalização lexical e matching bibliográfico.

Fornece primitivas determinísticas para remoção de diacríticos, extração de
sobrenomes normalizados de cadeias de autoria e cálculo de similaridade entre
títulos de obras científicas, usadas nas etapas de deduplicação,
enriquecimento de metadados e auditoria de falsos positivos.
"""

from __future__ import annotations

from difflib import SequenceMatcher
import re
import unicodedata


def remover_acentos(texto: str) -> str:
    """Remove marcas diacríticas (acentos) de uma string Unicode via NFKD.

    Args:
        texto: String de entrada possivelmente contendo caracteres acentuados.

    Returns:
        Cadeia equivalente apenas com caracteres base sem marcas combinantes.
    """
    if not texto:
        return ""
    nfkd = unicodedata.normalize("NFKD", str(texto))
    return "".join(c for c in nfkd if not unicodedata.combining(c))


def _normalizar_para_comparacao(texto: str) -> str:
    """Normaliza string para ASCII em minúsculas sem pontuação.

    Args:
        texto: Texto bruto de entrada.

    Returns:
        Texto em caixa baixa, sem diacríticos e com caracteres não
        alfanuméricos substituídos por espaços simples.
    """
    if not texto:
        return ""
    sem_acento = remover_acentos(str(texto).lower())
    return re.sub(r"[^a-z0-9\s]", " ", sem_acento).strip()


def extrair_sobrenomes(autores_str: str | None) -> set[str]:
    """Extrai o conjunto de sobrenomes normalizados de uma lista de autores.

    Suporta registros separados por ponto e vírgula (``;``) ou conjunção
    ``and`` (case-insensitive), tanto no formato invertido
    (``Sobrenome, Nome``) quanto no formato direto (``Nome Sobrenome``).

    Args:
        autores_str: Cadeia textual contendo os autores da publicação.

    Returns:
        Conjunto de sobrenomes normalizados em minúsculas sem acentos com
        comprimento mínimo de 3 caracteres.
    """
    if not autores_str:
        return set()
    sobrenomes: set[str] = set()
    for autor in re.split(r";| and ", str(autores_str), flags=re.IGNORECASE):
        autor_limpo = autor.strip()
        if not autor_limpo:
            continue
        if "," in autor_limpo:
            sobrenome = autor_limpo.split(",", maxsplit=1)[0].strip()
        else:
            partes = autor_limpo.split()
            sobrenome = partes[-1] if partes else ""
        norm = _normalizar_para_comparacao(sobrenome)
        if len(norm) >= 3:
            sobrenomes.add(norm)
    return sobrenomes


def calcular_similaridade_titulos(titulo_a: str, titulo_b: str) -> float:
    """Calcula a razão de similaridade lexical entre dois títulos normalizados.

    Args:
        titulo_a: Primeiro título para comparação.
        titulo_b: Segundo título para comparação.

    Returns:
        Pontuação de similaridade no intervalo ``[0.0, 1.0]`` obtida via
        ``difflib.SequenceMatcher`` após normalização lexical e colapso de
        espaços.
    """
    s1 = re.sub(r"\s+", " ", _normalizar_para_comparacao(titulo_a))
    s2 = re.sub(r"\s+", " ", _normalizar_para_comparacao(titulo_b))
    if not s1 or not s2:
        return 0.0
    if s1 == s2:
        return 1.0
    return SequenceMatcher(None, s1, s2).ratio()
