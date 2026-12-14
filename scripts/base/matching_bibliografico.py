"""Funções compartilhadas de comparação e matching bibliográfico.

Centraliza rotinas de normalização lexical sem diacríticos, extração de
marcadores de obras seriadas, extração de sobrenomes de autoria, cálculo de
similaridade de títulos e detecção heurística de idioma para deduplicação,
enriquecimento e auditoria de falsos positivos.
"""

from __future__ import annotations

from difflib import SequenceMatcher
import re
from typing import Any
import unicodedata

from .constantes import (
    PADROES_MARCADORES_SERIADOS,
    STOPWORDS_EN,
    STOPWORDS_PT_ES,
    STOPWORDS_TRILINGUES,
)
from .normalizacao_campos import limpar_texto_bibliografico

_SUFIXOS_GENEALOGICOS: frozenset[str] = frozenset(
    {"junior", "jr", "filho", "neto", "sobrinho", "ii", "iii", "iv"}
)


def _e_nulo(valor: Any) -> bool:
    """Verifica valores nulos (``None`` ou ``NaN``) sem overhead de ``pandas``."""
    return valor is None or (isinstance(valor, float) and valor != valor)


def remover_acentos(texto: Any) -> str:
    """Remove marcas diacríticas (acentos) de uma string Unicode via NFKD."""
    if _e_nulo(texto):
        return ""
    s = str(texto)
    nfkd = unicodedata.normalize("NFKD", s)
    return "".join(ch for ch in nfkd if not unicodedata.combining(ch))


def normalizar_texto_comparacao(texto: Any) -> str:
    """Normaliza texto removendo HTML/mojibake, acentos, pontuação e caixa alta."""
    if _e_nulo(texto):
        return ""
    limpo = limpar_texto_bibliografico(str(texto))
    sem_acento = remover_acentos(limpo).lower()
    sem_pont = re.sub(r"[^a-z0-9\s]", " ", sem_acento)
    return re.sub(r"\s+", " ", sem_pont).strip()


def chave_prefixo_titulo(titulo: str, tamanho: int = 18) -> str:
    """Gera chave de blocagem removendo artigos iniciais comuns."""
    norm = normalizar_texto_comparacao(titulo)
    norm_sem_artigo = re.sub(
        r"^(?:a|o|as|os|um|uma|uns|umas|the|an|el|la|los|las|un|una)\s+",
        "",
        norm,
    )
    return norm_sem_artigo[:tamanho]


def extrair_marcadores_seriados(titulo: str) -> set[str]:
    """Detecta indicadores de partes, volumes, edições ou anos no título."""
    norm = normalizar_texto_comparacao(titulo)
    if not norm:
        return set()
    marcadores: set[str] = set()
    for padrao in PADROES_MARCADORES_SERIADOS:
        for match in re.finditer(padrao, norm):
            trecho = " ".join(match.group(0).split())
            if trecho:
                marcadores.add(trecho)
    return marcadores


def extrair_sobrenomes(autores_str: Any) -> set[str]:
    """Extrai o conjunto de sobrenomes normalizados de uma string de autores."""
    if _e_nulo(autores_str):
        return set()
    bruto = str(autores_str).strip()
    if not bruto:
        return set()

    partes = re.split(
        r"\s*(?:;|\||\s+and\s+|\s+e\s+)\s*", bruto, flags=re.IGNORECASE
    )
    sobrenomes: set[str] = set()
    for parte in partes:
        trecho = parte.strip()
        if not trecho:
            continue
        if "," in trecho:
            cand = trecho.split(",", 1)[0].strip()
        else:
            tokens = [t for t in re.split(r"\s+", trecho) if t]
            if not tokens:
                continue
            cand = tokens[-1]
            if (
                normalizar_texto_comparacao(cand) in _SUFIXOS_GENEALOGICOS
                and len(tokens) >= 2
            ):
                cand = tokens[-2]
        norm_sob = normalizar_texto_comparacao(cand)
        tokens_sob = [
            t
            for t in norm_sob.split()
            if len(t) >= 2 and t not in _SUFIXOS_GENEALOGICOS
        ]
        if tokens_sob:
            sobrenomes.add(tokens_sob[-1])
    return sobrenomes


def calcular_similaridade_titulos(
    t1: str, t2: str, tamanho_minimo: int = 1
) -> float:
    """Calcula a similaridade lexical normalizada entre dois títulos."""
    n1 = normalizar_texto_comparacao(t1)
    n2 = normalizar_texto_comparacao(t2)
    if len(n1) < tamanho_minimo or len(n2) < tamanho_minimo:
        return 0.0
    if n1 == n2:
        return 1.0
    return round(SequenceMatcher(None, n1, n2).ratio(), 4)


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
    """Valida correspondência bibliográfica bloqueando falsos positivos."""
    if not titulo_api:
        return False
    if extrair_marcadores_seriados(titulo_local) != extrair_marcadores_seriados(
        titulo_api
    ):
        return False

    ano_loc_digits = re.sub(r"\D", "", str(ano_local or ""))
    ano_api_digits = re.sub(r"\D", "", str(ano_api or ""))
    if len(ano_loc_digits) == 4 and len(ano_api_digits) == 4:
        if abs(int(ano_loc_digits) - int(ano_api_digits)) > tolerancia_anos:
            return False

    sobrenomes_loc = extrair_sobrenomes(autores_local)
    autores_api_fmt = (
        "; ".join(str(autor) for autor in autores_api if autor)
        if isinstance(autores_api, list)
        else str(autores_api or "")
    )
    sobrenomes_api = extrair_sobrenomes(autores_api_fmt)

    if sobrenomes_loc and sobrenomes_api:
        if not sobrenomes_loc.intersection(sobrenomes_api):
            return False
        limiar_efetivo = limiar_base
    else:
        limiar_efetivo = max(limiar_base, limiar_sem_autor)

    return sim_titulo >= limiar_efetivo


def normalizar_url_canonica(valor: Any) -> str:
    """Converte uma URL HTTP(S) em forma canônica comparável."""
    if _e_nulo(valor):
        return ""
    s = str(valor).strip()
    if not s:
        return ""
    s_lower = s.lower()
    if s_lower.startswith("http://"):
        s = "https://" + s[7:]
    elif not s_lower.startswith("https://"):
        return s.rstrip("/")
    return s.rstrip("/")


def detectar_idioma_predominante(texto: str) -> str:
    """Identifica o idioma predominante do texto por contagem de stopwords."""
    tokens = re.findall(r"[a-z]{2,}", normalizar_texto_comparacao(texto))
    if not tokens:
        return "desconhecido"
    pt_hits = sum(1 for t in tokens if t in STOPWORDS_PT_ES)
    en_hits = sum(1 for t in tokens if t in STOPWORDS_EN)
    if en_hits > pt_hits:
        return "en"
    if pt_hits > 0:
        return "pt"
    return "outro"


def extrair_radicais_lexicais(texto: str) -> set[str]:
    """Extrai radicais lexicais significativos truncados aos 5 primeiros caracteres."""
    tokens = re.findall(r"[a-z0-9]{3,}", normalizar_texto_comparacao(texto))
    return {
        t[:5]
        for t in tokens
        if t not in STOPWORDS_TRILINGUES and not t.isdigit()
    }


def normalizar_titulo_para_match(texto: Any) -> str:
    """Normaliza um título bibliográfico para comparação e blocagem."""
    return normalizar_texto_comparacao(texto)


def similaridade_titulos(t1: str, t2: str, tamanho_minimo: int = 1) -> float:
    """Calcula a similaridade lexical normalizada entre dois títulos."""
    return calcular_similaridade_titulos(t1, t2, tamanho_minimo=tamanho_minimo)