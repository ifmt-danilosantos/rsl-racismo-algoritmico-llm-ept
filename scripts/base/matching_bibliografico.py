"""Funções compartilhadas de comparação e matching bibliográfico.

Centraliza rotinas de normalização lexical sem diacríticos, extração de
marcadores de obras seriadas, extração de sobrenomes de autoria, cálculo de
similaridade de títulos e detecção heurística de idioma para deduplicação,
enriquecimento e auditoria de falsos positivos.
"""

from __future__ import annotations

from difflib import SequenceMatcher
import re
import unicodedata

import pandas as pd

from .constantes import (
    PADROES_MARCADORES_SERIADOS,
    STOPWORDS_EN,
    STOPWORDS_PT_ES,
    STOPWORDS_TRILINGUES,
)
from .normalizacao_campos import limpar_texto_bibliografico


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


def normalizar_texto_comparacao(texto: str | None) -> str:
    """Normaliza texto removendo acentos, pontuação e caixa alta.

    Args:
        texto: Texto bruto a ser higienizado.

    Returns:
        String em minúsculas contendo apenas letras ASCII, dígitos e espaços.
    """
    if not texto or pd.isna(texto):
        return ""
    sem_acento = remover_acentos(str(texto).lower())
    return re.sub(r"[^a-z0-9\s]", " ", sem_acento).strip()


def chave_prefixo_titulo(titulo: str, tamanho: int = 18) -> str:
    """Gera chave de blocagem removendo artigos iniciais comuns.

    Evita falhas de agrupamento quando uma base indexa o título com artigo
    definido/indefinido inicial (ex.: ``"The ..."`` ou ``"A ..."``) e outra
    base o omite.

    Args:
        titulo: Título da referência bibliográfica.
        tamanho: Número máximo de caracteres do prefixo gerado.

    Returns:
        Prefixo normalizado sem artigos iniciais.
    """
    norm = re.sub(r"\s+", " ", normalizar_texto_comparacao(titulo))
    norm_sem_artigo = re.sub(
        r"^(?:o|a|os|as|um|uma|the|an|el|la|los|las)\s+", "", norm
    )
    return norm_sem_artigo[:tamanho]


def extrair_marcadores_seriados(titulo: str) -> set[str]:
    """Detecta indicadores de partes, volumes, edições ou anos no título.

    Utilizado como barreira de segurança para impedir que partes distintas
    de uma mesma série (ex.: 'Parte 1' vs. 'Parte 2') sejam fundidas ou
    enriquecidas cruzadamente.

    Args:
        titulo: Título da referência bibliográfica.

    Returns:
        Conjunto de marcadores seriais normalizados identificados.
    """
    t = f" {normalizar_texto_comparacao(titulo)} "
    marcadores: set[str] = set()
    for padrao in PADROES_MARCADORES_SERIADOS:
        for m in re.finditer(padrao, t):
            marcadores.add(m.group(0).strip())
    return marcadores


def extrair_sobrenomes(autores_str: str | None) -> set[str]:
    """Extrai o conjunto de sobrenomes normalizados de uma string de autores.

    Suporta formatos invertidos (``Sobrenome, Nome``) e diretos
    (``Nome Sobrenome``), separados por ``;`` ou ``and``.

    Args:
        autores_str: String contendo os autores da obra.

    Returns:
        Conjunto de sobrenomes normalizados com pelo menos 3 caracteres.
    """
    s = limpar_texto_bibliografico(autores_str or "")
    if not s:
        return set()
    sobrenomes: set[str] = set()
    for autor in re.split(r";| and ", s, flags=re.IGNORECASE):
        autor = autor.strip()
        if not autor:
            continue
        if "," in autor:
            sob = autor.split(",")[0].strip()
        else:
            partes = autor.split()
            sob = partes[-1] if partes else ""
        norm = normalizar_texto_comparacao(sob)
        if len(norm) >= 3:
            sobrenomes.add(norm)
    return sobrenomes


def calcular_similaridade_titulos(
    t1: str,
    t2: str,
    tamanho_minimo: int = 1,
) -> float:
    """Calcula a similaridade lexical normalizada entre dois títulos.

    Args:
        t1: Primeiro título para comparação.
        t2: Segundo título para comparação.
        tamanho_minimo: Comprimento mínimo exigido para ambos os títulos
            normalizados antes de calcular a razão.

    Returns:
        Razão de similaridade entre ``0.0`` e ``1.0`` via ``SequenceMatcher``.
    """
    s1 = re.sub(r"\s+", " ", normalizar_texto_comparacao(t1))
    s2 = re.sub(r"\s+", " ", normalizar_texto_comparacao(t2))
    if len(s1) < tamanho_minimo or len(s2) < tamanho_minimo:
        return 0.0
    if s1 == s2:
        return 1.0
    return SequenceMatcher(None, s1, s2).ratio()


def normalizar_url_canonica(valor: str | None) -> str:
    """Converte uma URL HTTP(S) em forma canônica comparável.

    Remove esquema (``http://`` ou ``https://``), prefixo ``www.`` e barra
    final, descartando domínios raiz sem caminho específico para evitar falsos
    agrupamentos de portais institucionais.

    Args:
        valor: Endereço URL ou identificador bruto.

    Returns:
        URL canônica normalizada ou string vazia se inválida/genérica.
    """
    if not valor or pd.isna(valor):
        return ""
    u = str(valor).strip().lower()
    if not u.startswith("http"):
        return ""
    u = re.sub(r"^https?://(www\.)?", "", u).rstrip("/")
    if "/" not in u:
        return ""
    return u


def detectar_idioma_predominante(texto: str) -> str:
    """Identifica o idioma predominante do texto por contagem de stopwords.

    Args:
        texto: Trecho textual (título ou resumo) a ser classificado.

    Returns:
        Um dos rótulos: ``"en"``, ``"pt_es"``, ``"indefinido"`` ou
        ``"desconhecido"``.
    """
    tokens = normalizar_texto_comparacao(texto).split()
    if not tokens:
        return "desconhecido"
    hits_pt_es = sum(1 for t in tokens if t in STOPWORDS_PT_ES)
    hits_en = sum(1 for t in tokens if t in STOPWORDS_EN)
    if hits_en > hits_pt_es and hits_en >= 2:
        return "en"
    if hits_pt_es > hits_en and hits_pt_es >= 2:
        return "pt_es"
    return "indefinido"


def extrair_radicais_lexicais(texto: str) -> set[str]:
    """Extrai radicais lexicais significativos truncados aos 5 primeiros caracteres.

    Descarta stopwords trilíngues e tokens curtos (< 3 caracteres), preservando
    números inteiros (como anos e leis) sem truncamento.

    Args:
        texto: Texto de origem para extração de vocabulário.

    Returns:
        Conjunto de radicais normalizados representativos do texto.
    """
    limpo = normalizar_texto_comparacao(texto)
    radicais: set[str] = set()
    for token in limpo.split():
        if len(token) < 3 or token in STOPWORDS_TRILINGUES:
            continue
        if token.isdigit():
            radicais.add(token)
        else:
            radicais.add(token[:5])
    return radicais