#!/usr/bin/env python3
"""Análise PRISMA, auditoria de qualidade e perfil bibliométrico da Família 01.

Este módulo consolida os resultados da etapa de Identificação da Revisão
Sistemática da Literatura (protocolo PRISMA), executando métricas de
recuperação, deduplicação, completude pós-enriquecimento, integridade
semântica dos metadados e análises bibliométricas descritivas.

As análises realizadas contemplam:
    - Métricas PRISMA por base de busca e por string (registros brutos,
      duplicatas removidas, atribuição primária e alcance total por
      coocorrência).
    - Auditoria de completude pré vs. pós-enriquecimento, disponibilidade de
      acesso aberto (*Open Access* vs. *paywall*), resolução de DOI/URL e
      diagnóstico granular de qualidade dos metadados.
    - Perfil bibliométrico descritivo: evolução temporal (distribuição anual e
      crescimento YoY), idiomas oficiais e inferidos por heurística léxica,
      tipologia documental por veículo, concentração/dispersão de veículos de
      publicação, produtividade/coautoria (índice de transitoriedade) e
      frequência lexical em palavras-chave, títulos e resumos.
    - Geração de 20 tabelas analíticas em ``dados/resumo_01_*.csv``,
      22 gráficos em alta resolução (300 DPI) em ``figuras/01_*.png`` e
      relatório consolidado em ``report/analise_familia_01.md``.

Entradas:
    - ``datapackage.json`` (opcional): Mapeamento dinâmico de recursos.
    - ``dados/00_base_busca.csv``: Catálogo das bases de dados pesquisadas.
    - ``dados/00_string_busca.csv``: Catálogo das strings e eixos de busca.
    - ``dados/01_identificacao_bruta.csv``: Registros brutos antes da
      deduplicação.
    - ``dados/01_identificacao_completa.csv``: Base mestre deduplicada e
      enriquecida.
    - ``logs/01_deduplicacao_log.csv`` (opcional): Log de critérios de remoção
      de duplicatas.

Saídas:
    - ``report/analise_familia_01.md``: Relatório técnico completo em Markdown.
    - ``dados/resumo_01_*.csv``: 20 tabelas estatísticas derivadas.
    - ``figuras/01_*.png``: 22 visualizações bibliométricas e de auditoria.
"""

from __future__ import annotations

from collections import Counter
import json
from pathlib import Path
import re

from matplotlib.patches import Patch
import matplotlib.pyplot as plt
import pandas as pd

ROOT: Path = Path(__file__).resolve().parent.parent
DATA_DIR: Path = ROOT / "dados"
LOGS_DIR: Path = ROOT / "logs"
REPORT_DIR: Path = ROOT / "report"
FIG_DIR: Path = ROOT / "figuras"

REPORT_DIR.mkdir(parents=True, exist_ok=True)
FIG_DIR.mkdir(parents=True, exist_ok=True)

plt.rcParams.update(
    {
        "font.sans-serif": "DejaVu Sans",
        "axes.edgecolor": "#CCCCCC",
        "axes.linewidth": 0.8,
        "figure.dpi": 300,
    }
)

STOPWORDS_TITULOS: frozenset[str] = frozenset(
    {
        # Inglês
        "the",
        "and",
        "for",
        "with",
        "from",
        "that",
        "this",
        "are",
        "was",
        "were",
        "been",
        "have",
        "has",
        "had",
        "not",
        "but",
        "what",
        "all",
        "when",
        "who",
        "which",
        "their",
        "them",
        "these",
        "those",
        "into",
        "over",
        "under",
        "between",
        "through",
        "during",
        "before",
        "after",
        "above",
        "below",
        "using",
        "used",
        "based",
        "approach",
        "approaches",
        "study",
        "studies",
        "analysis",
        "review",
        "systematic",
        "literature",
        "survey",
        "towards",
        "toward",
        "new",
        "novel",
        "can",
        "how",
        "why",
        "its",
        "via",
        "per",
        "among",
        "within",
        "without",
        # Português
        "para",
        "com",
        "sem",
        "por",
        "dos",
        "das",
        "nos",
        "nas",
        "uma",
        "uns",
        "umas",
        "que",
        "como",
        "sobre",
        "entre",
        "após",
        "antes",
        "durante",
        "através",
        "pelo",
        "pela",
        "pelos",
        "pelas",
        "estudo",
        "estudos",
        "análise",
        "revisão",
        "sistemática",
        "abordagem",
        "uso",
        "utilizando",
        "baseado",
        "baseada",
        "novos",
        "novas",
        "novo",
        "nova",
        "são",
        "foi",
        "ser",
        "ter",
        "seu",
        "sua",
        "seus",
        "suas",
        "mais",
        "menos",
        # Espanhol
        "los",
        "las",
        "del",
        "con",
        "por",
        "para",
        "una",
        "unos",
        "unas",
        "sobre",
        "entre",
        "desde",
        "hasta",
        "mediante",
        "estudio",
        "análisis",
        "revisión",
    }
)

STOPWORDS_RESUMOS: frozenset[str] = STOPWORDS_TITULOS | frozenset(
    {
        # Inglês (termos estruturais de abstracts)
        "paper",
        "article",
        "work",
        "research",
        "results",
        "result",
        "findings",
        "method",
        "methods",
        "methodology",
        "proposed",
        "propose",
        "proposes",
        "present",
        "presents",
        "presented",
        "show",
        "shows",
        "showed",
        "shown",
        "demonstrate",
        "demonstrates",
        "demonstrated",
        "evaluate",
        "evaluated",
        "evaluation",
        "also",
        "such",
        "well",
        "however",
        "therefore",
        "thus",
        "furthermore",
        "moreover",
        "although",
        "while",
        "whereas",
        "both",
        "each",
        "other",
        "than",
        "more",
        "most",
        "some",
        "many",
        "several",
        "different",
        "various",
        "existing",
        "current",
        "recent",
        "future",
        "main",
        "key",
        "important",
        "significant",
        "significantly",
        "high",
        "low",
        "better",
        "best",
        "first",
        "second",
        "third",
        "one",
        "two",
        "three",
        "provide",
        "provides",
        "provided",
        "allow",
        "allows",
        "enable",
        "enables",
        "improve",
        "improves",
        "improved",
        "performance",
        "effect",
        "effects",
        "impact",
        "case",
        "cases",
        "problem",
        "problems",
        "challenge",
        "challenges",
        "solution",
        "solutions",
        "application",
        "applications",
        "field",
        "area",
        "domain",
        "context",
        "level",
        "number",
        "set",
        "type",
        "types",
        "form",
        "part",
        "way",
        "order",
        "time",
        "year",
        "years",
        "due",
        "made",
        "make",
        "can",
        "could",
        "would",
        "should",
        "may",
        "might",
        "must",
        "will",
        # Português (termos estruturais de resumos)
        "artigo",
        "trabalho",
        "pesquisa",
        "resultados",
        "resultado",
        "método",
        "métodos",
        "metodologia",
        "proposto",
        "proposta",
        "apresenta",
        "apresentam",
        "apresentado",
        "mostra",
        "mostram",
        "demonstra",
        "demonstram",
        "avalia",
        "avaliação",
        "avaliados",
        "também",
        "assim",
        "portanto",
        "contudo",
        "entretanto",
        "além",
        "disso",
        "embora",
        "enquanto",
        "ambos",
        "cada",
        "outro",
        "outros",
        "outra",
        "outras",
        "diferentes",
        "diversos",
        "diversas",
        "principais",
        "principal",
        "importante",
        "importantes",
        "desempenho",
        "impacto",
        "caso",
        "casos",
        "problema",
        "problemas",
        "desafio",
        "desafios",
        "solução",
        "soluções",
        "aplicação",
        "aplicações",
        "área",
        "contexto",
        "nível",
        "número",
        "forma",
        "parte",
        "modo",
        "tempo",
        "ano",
        "anos",
        "pode",
        "podem",
        "poderia",
        "deve",
        "devem",
        "objetivo",
        "conclusão",
        # Espanhol (termos estruturais de resúmenes)
        "artículo",
        "trabajo",
        "investigación",
        "resultados",
        "método",
        "métodos",
        "metodología",
        "propuesto",
        "propuesta",
        "presenta",
        "muestra",
        "evaluación",
        "también",
        "además",
        "embargo",
        "diferentes",
        "diversos",
        "objetivo",
    }
)


def resolver_caminhos() -> dict[str, Path]:
    """Resolve os caminhos dos artefatos de entrada via ``datapackage.json``.

    Realiza fallback automático para os caminhos padrão em ``dados/`` e
    ``logs/`` caso o manifesto Frictionless não exista ou omita recursos.

    Returns:
        Dicionário mapeando as chaves ``bases``, ``strings``, ``bruta``,
        ``completa`` e ``dedup`` para seus respectivos objetos ``Path``.
    """
    mapa: dict[str, Path] = {
        "bases": DATA_DIR / "00_base_busca.csv",
        "strings": DATA_DIR / "00_string_busca.csv",
        "bruta": DATA_DIR / "01_identificacao_bruta.csv",
        "completa": DATA_DIR / "01_identificacao_completa.csv",
        "dedup": LOGS_DIR / "01_deduplicacao_log.csv",
    }
    dp_path = ROOT / "datapackage.json"
    if dp_path.exists():
        try:
            dp = json.loads(dp_path.read_text(encoding="utf-8"))
            for res in dp.get("resources", []):
                nome = res.get("name", "")
                caminho = res.get("path", "")
                if not caminho:
                    continue
                full_path = ROOT / caminho
                if "base_busca" in nome:
                    mapa["bases"] = full_path
                elif "string_busca" in nome:
                    mapa["strings"] = full_path
                elif (
                    "identificacao_bruta" in nome
                    and "enriquecido" not in nome
                ):
                    mapa["bruta"] = full_path
                elif "identificacao_completa" in nome:
                    mapa["completa"] = full_path
        except Exception:
            pass
    return mapa


def carregar_dados() -> dict[str, pd.DataFrame]:
    """Carrega em memória os DataFrames obrigatórios e opcionais da Família 01.

    Returns:
        Dicionário contendo os DataFrames ``bases``, ``strings``, ``bruta``,
        ``completa`` e ``dedup`` (vazio se o log opcional não existir).

    Raises:
        FileNotFoundError: Se algum dos quatro arquivos CSV obrigatórios não
            for encontrado no sistema de arquivos.
    """
    caminhos = resolver_caminhos()
    dados: dict[str, pd.DataFrame] = {}

    for chave in ("bases", "strings", "bruta", "completa"):
        caminho = caminhos[chave]
        if not caminho.exists():
            raise FileNotFoundError(f"Arquivo obrigatório ausente: {caminho}")
        dados[chave] = pd.read_csv(caminho, dtype=str).fillna("")

    dados["dedup"] = (
        pd.read_csv(caminhos["dedup"], dtype=str).fillna("")
        if caminhos["dedup"].exists()
        else pd.DataFrame()
    )
    return dados


def detectar_coluna(
    df: pd.DataFrame, candidatas: list[str] | tuple[str, ...], obrigatoria: bool = True
) -> str | None:
    """Identifica o primeiro nome de coluna existente entre candidatos possíveis.

    Args:
        df: DataFrame alvo da inspeção.
        candidatas: Sequência ordenada de nomes de colunas aceitos.
        obrigatoria: Se ``True``, dispara ``KeyError`` quando nenhuma coluna
            candidata é localizada; caso contrário, retorna ``None``.

    Returns:
        Nome da primeira coluna encontrada ou ``None`` quando opcional e
        ausente.

    Raises:
        KeyError: Quando ``obrigatoria=True`` e nenhuma coluna candidata
            existe no DataFrame.
    """
    for col in candidatas:
        if col in df.columns:
            return col
    if obrigatoria:
        raise KeyError(
            f"Nenhuma das colunas {candidatas} foi encontrada em {list(df.columns)}"
        )
    return None


def calcular_metricas_bases(
    dados: dict[str, pd.DataFrame],
) -> tuple[pd.DataFrame, dict[str, float | int]]:
    """Calcula métricas PRISMA de recuperação, deduplicação e alcance por base.

    Distingue a atribuição primária (primeira base listada na célula da obra
    única) do alcance total (coocorrência em todas as bases onde a obra foi
    recuperada).

    Args:
        dados: Dicionário de DataFrames carregado por ``carregar_dados``.

    Returns:
        Tupla ``(tabela_metricas, stats_sobreposicao)`` contendo o DataFrame
        ordenado por registros brutos e o resumo de sobreposição multi-base.
    """
    df_bruta = dados["bruta"]
    df_comp = dados["completa"]
    df_bases = dados["bases"]

    col_b = detectar_coluna(df_bruta, ("id_base", "base_busca", "base", "fonte"))
    col_c = detectar_coluna(df_comp, ("id_base", "base_busca", "base", "fonte"))

    # 1. Contagem bruta por base
    bruta_cnt = df_bruta.groupby(col_b).size().rename("registros_brutos")

    # 2. Atribuição primária na base completa (primeiro ID ou valor exato da célula)
    primaria_serie = df_comp[col_c].apply(
        lambda v: re.split(r"[;|,]", str(v))[0].strip() if str(v).strip() else ""
    )
    comp_primaria_cnt = (
        primaria_serie[primaria_serie.ne("")]
        .value_counts()
        .rename("registros_unicos_primarios")
    )

    # 3. Alcance total (coocorrência: conta a base sempre que ela aparece na lista da obra única)
    contador_alcance: Counter[str] = Counter()
    obras_multi_base = 0
    for val in df_comp[col_c]:
        tokens = [t.strip() for t in re.split(r"[;|,]", str(val)) if t.strip()]
        unicos_linha = list(dict.fromkeys(tokens))
        if len(unicos_linha) > 1:
            obras_multi_base += 1
        for base_id in unicos_linha:
            contador_alcance[base_id] += 1

    comp_alcance_cnt = pd.Series(
        contador_alcance, name="alcance_total_unicos", dtype="int64"
    )

    tabela = (
        pd.concat([bruta_cnt, comp_primaria_cnt, comp_alcance_cnt], axis=1)
        .fillna(0)
        .astype(int)
        .reset_index()
    )
    tabela = tabela.rename(columns={tabela.columns[0]: "id_base"})

    col_id_ref = detectar_coluna(
        df_bases, ("id_base", "codigo", "id"), obrigatoria=False
    )
    col_nome_ref = detectar_coluna(
        df_bases, ("nome_base", "base", "nome", "descricao"), obrigatoria=False
    )

    if col_id_ref and col_nome_ref:
        ref = (
            df_bases[[col_id_ref, col_nome_ref]]
            .drop_duplicates()
            .rename(columns={col_id_ref: "id_base", col_nome_ref: "nome_base"})
        )
        tabela = tabela.merge(ref, on="id_base", how="left")
        tabela["nome_base"] = tabela["nome_base"].fillna(tabela["id_base"])
    else:
        tabela["nome_base"] = tabela["id_base"]

    total_comp = max(len(df_comp), 1)
    tabela["duplicatas_removidas"] = (
        tabela["registros_brutos"] - tabela["registros_unicos_primarios"]
    ).clip(lower=0)
    tabela["taxa_duplicacao_pct"] = (
        (
            tabela["duplicatas_removidas"]
            / tabela["registros_brutos"].replace(0, pd.NA)
        )
        * 100
    ).fillna(0).round(2)
    tabela["participacao_primaria_pct"] = (
        (tabela["registros_unicos_primarios"] / total_comp) * 100
    ).round(2)
    tabela["alcance_corpus_pct"] = (
        (tabela["alcance_total_unicos"] / total_comp) * 100
    ).round(2)

    colunas_ordem = [
        "id_base",
        "nome_base",
        "registros_brutos",
        "duplicatas_removidas",
        "registros_unicos_primarios",
        "participacao_primaria_pct",
        "alcance_total_unicos",
        "alcance_corpus_pct",
        "taxa_duplicacao_pct",
    ]
    stats_bases: dict[str, float | int] = {
        "obras_multi_base": obras_multi_base,
        "taxa_sobreposicao_pct": round((obras_multi_base / total_comp) * 100, 2),
    }
    return (
        tabela[colunas_ordem].sort_values(
            by="registros_brutos", ascending=False
        ),
        stats_bases,
    )


def calcular_rendimento_strings(
    dados: dict[str, pd.DataFrame],
) -> tuple[pd.DataFrame, dict[str, float | int]]:
    """Calcula rendimento, precisão primária e alcance total por string de busca.

    Args:
        dados: Dicionário de DataFrames carregado por ``carregar_dados``.

    Returns:
        Tupla ``(tabela_strings, stats_sobreposicao)`` ou ``(DataFrame(), {})``
        caso as colunas de string não existam nos arquivos de entrada.
    """
    df_bruta = dados["bruta"]
    df_comp = dados["completa"]
    df_strings = dados["strings"]

    col_sb = detectar_coluna(
        df_bruta,
        ("id_string", "string_busca", "codigo_string"),
        obrigatoria=False,
    )
    col_sc = detectar_coluna(
        df_comp,
        ("id_string", "string_busca", "codigo_string"),
        obrigatoria=False,
    )

    if not col_sb or not col_sc:
        return pd.DataFrame(), {}

    # 1. Contagem bruta por string
    bruta_cnt = df_bruta.groupby(col_sb).size().rename("registros_brutos")

    # 2. Atribuição primária na base completa (primeiro ID da célula)
    primaria_serie = df_comp[col_sc].apply(
        lambda v: re.split(r"[;|,]", str(v))[0].strip() if str(v).strip() else ""
    )
    comp_primaria_cnt = (
        primaria_serie[primaria_serie.ne("")]
        .value_counts()
        .rename("registros_unicos_primarios")
    )

    # 3. Alcance total (coocorrência entre strings)
    contador_alcance: Counter[str] = Counter()
    obras_multi_string = 0
    for val in df_comp[col_sc]:
        tokens = [t.strip() for t in re.split(r"[;|,]", str(val)) if t.strip()]
        unicos_linha = list(dict.fromkeys(tokens))
        if len(unicos_linha) > 1:
            obras_multi_string += 1
        for str_id in unicos_linha:
            contador_alcance[str_id] += 1

    comp_alcance_cnt = pd.Series(
        contador_alcance, name="alcance_total_unicos", dtype="int64"
    )

    tabela = (
        pd.concat([bruta_cnt, comp_primaria_cnt, comp_alcance_cnt], axis=1)
        .fillna(0)
        .astype(int)
        .reset_index()
    )
    tabela = tabela.rename(columns={tabela.columns[0]: "id_string"})

    col_id_s = detectar_coluna(
        df_strings, ("id_string", "codigo", "id"), obrigatoria=False
    )
    col_desc_s = detectar_coluna(
        df_strings,
        ("eixo", "descricao", "objetivo", "nome"),
        obrigatoria=False,
    )

    if col_id_s and col_desc_s:
        ref = (
            df_strings[[col_id_s, col_desc_s]]
            .drop_duplicates()
            .rename(
                columns={
                    col_id_s: "id_string",
                    col_desc_s: "descricao_string",
                }
            )
        )
        tabela = tabela.merge(ref, on="id_string", how="left")
        tabela["descricao_string"] = tabela["descricao_string"].fillna(
            tabela["id_string"]
        )
    else:
        tabela["descricao_string"] = tabela["id_string"]

    total_comp = max(len(df_comp), 1)
    tabela["duplicatas_removidas"] = (
        tabela["registros_brutos"] - tabela["registros_unicos_primarios"]
    ).clip(lower=0)
    tabela["precisao_primaria_pct"] = (
        (
            tabela["registros_unicos_primarios"]
            / tabela["registros_brutos"].replace(0, pd.NA)
        )
        * 100
    ).fillna(0).round(2)
    tabela["participacao_primaria_pct"] = (
        (tabela["registros_unicos_primarios"] / total_comp) * 100
    ).round(2)
    tabela["alcance_corpus_pct"] = (
        (tabela["alcance_total_unicos"] / total_comp) * 100
    ).round(2)

    colunas_ordem = [
        "id_string",
        "descricao_string",
        "registros_brutos",
        "duplicatas_removidas",
        "registros_unicos_primarios",
        "precisao_primaria_pct",
        "participacao_primaria_pct",
        "alcance_total_unicos",
        "alcance_corpus_pct",
    ]
    stats_strings: dict[str, float | int] = {
        "obras_multi_string": obras_multi_string,
        "taxa_sobreposicao_pct": round(
            (obras_multi_string / total_comp) * 100, 2
        ),
    }
    return (
        tabela[colunas_ordem].sort_values(
            by="registros_unicos_primarios", ascending=False
        ),
        stats_strings,
    )


def analisar_perfil_coautoria(
    df_comp: pd.DataFrame,
) -> tuple[pd.DataFrame, dict[str, float | int]]:
    """Calcula o perfil de coautoria e o tamanho das equipes na base completa.

    Computa média, mediana e máximo de autores por obra (entre obras com
    autoria válida) e distribui os estudos em três faixas: autoria única (1),
    coautoria pequena (2 a 3) e coautoria ampliada (4 ou mais).

    Args:
        df_comp: DataFrame da base completa (``01_identificacao_completa.csv``).

    Returns:
        Tupla ``(tabela_categorias, estatisticas_equipe)``.
    """
    col_autores = detectar_coluna(
        df_comp,
        ("autores", "authors", "autor", "author", "criadores"),
        obrigatoria=False,
    )
    if not col_autores:
        return pd.DataFrame(), {}

    tamanhos_equipe: list[int] = []
    sem_autor = 0

    for bruto in df_comp[col_autores]:
        texto = str(bruto).strip()
        if not texto:
            sem_autor += 1
            continue

        if ";" in texto:
            lista_bruta = [a.strip() for a in texto.split(";") if a.strip()]
        else:
            lista_bruta = [
                a.strip()
                for a in re.split(
                    r"\s+and\s+|,\s*(?=[A-ZÀ-Ú][a-zà-ú]+\s+[A-ZÀ-Ú])", texto
                )
                if a.strip()
            ]

        autores_unicos_obra: set[str] = set()
        for nome_raw in lista_bruta:
            nome_limpo = re.sub(r"\s+", " ", nome_raw).strip(" ,.;")
            if len(nome_limpo) < 3 or nome_limpo.lower() in {
                "et al",
                "et al.",
                "anon",
                "anonymous",
            }:
                continue
            autores_unicos_obra.add(nome_limpo.lower())

        if not autores_unicos_obra:
            sem_autor += 1
            continue

        tamanhos_equipe.append(len(autores_unicos_obra))

    if not tamanhos_equipe:
        return pd.DataFrame(), {}

    serie_tam = pd.Series(tamanhos_equipe, dtype="int64")
    total_validas = len(serie_tam)
    total_corpus = max(len(df_comp), 1)

    qtd_unica = int((serie_tam == 1).sum())
    qtd_pequena = int(((serie_tam >= 2) & (serie_tam <= 3)).sum())
    qtd_ampliada = int((serie_tam >= 4).sum())

    categorias = (
        ("Autoria única (1 autor)", qtd_unica),
        ("Coautoria pequena (2 a 3 autores)", qtd_pequena),
        ("Coautoria ampliada (4 ou mais autores)", qtd_ampliada),
    )

    linhas = []
    for rotulo, qtd in categorias:
        linhas.append(
            {
                "configuracao_autoria": rotulo,
                "obras": qtd,
                "participacao_obras_validas_pct": round(
                    (qtd / max(total_validas, 1)) * 100, 2
                ),
                "participacao_corpus_pct": round(
                    (qtd / total_corpus) * 100, 2
                ),
            }
        )

    stats_coautoria: dict[str, float | int] = {
        "obras_com_autor": total_validas,
        "sem_autor": sem_autor,
        "media_autores_obra": round(float(serie_tam.mean()), 2),
        "mediana_autores_obra": round(float(serie_tam.median()), 1),
        "max_autores_obra": int(serie_tam.max()),
    }
    return pd.DataFrame(linhas), stats_coautoria


def analisar_doi_url_por_base(dados: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """Cruza disponibilidade de DOI e URL por base de busca na base completa.

    Args:
        dados: Dicionário de DataFrames carregado por ``carregar_dados``.

    Returns:
        DataFrame com cobertura percentual de DOI, URL e DOI/URL dentro do
        alcance de cada base de busca.
    """
    df_comp = dados["completa"]
    df_bases = dados["bases"]

    col_bc = detectar_coluna(
        df_comp, ("id_base", "base_busca", "base", "fonte"), obrigatoria=False
    )
    if not col_bc or (
        "doi" not in df_comp.columns and "url" not in df_comp.columns
    ):
        return pd.DataFrame()

    total_por_base: Counter[str] = Counter()
    com_doi_por_base: Counter[str] = Counter()
    com_url_por_base: Counter[str] = Counter()
    com_doi_ou_url_por_base: Counter[str] = Counter()

    for _, row in df_comp.iterrows():
        bases_tokens = list(
            dict.fromkeys(
                t.strip()
                for t in re.split(r"[;|,]", str(row[col_bc]))
                if t.strip()
            )
        )
        if not bases_tokens:
            continue

        tem_doi = (
            bool(str(row["doi"]).strip()) if "doi" in df_comp.columns else False
        )
        tem_url = (
            bool(str(row["url"]).strip()) if "url" in df_comp.columns else False
        )

        for b_id in bases_tokens:
            total_por_base[b_id] += 1
            if tem_doi:
                com_doi_por_base[b_id] += 1
            if tem_url:
                com_url_por_base[b_id] += 1
            if tem_doi or tem_url:
                com_doi_ou_url_por_base[b_id] += 1

    if not total_por_base:
        return pd.DataFrame()

    linhas = []
    for b_id, total_b in sorted(total_por_base.items()):
        qtd_doi = int(com_doi_por_base[b_id])
        qtd_url = int(com_url_por_base[b_id])
        qtd_ambos_ou = int(com_doi_ou_url_por_base[b_id])
        linhas.append(
            {
                "id_base": b_id,
                "alcance_total_unicos": int(total_b),
                "com_doi": qtd_doi,
                "cobertura_doi_pct": round(
                    (qtd_doi / max(total_b, 1)) * 100, 2
                ),
                "com_url": qtd_url,
                "cobertura_url_pct": round(
                    (qtd_url / max(total_b, 1)) * 100, 2
                ),
                "com_doi_ou_url": qtd_ambos_ou,
                "cobertura_doi_ou_url_pct": round(
                    (qtd_ambos_ou / max(total_b, 1)) * 100, 2
                ),
            }
        )

    tabela = pd.DataFrame(linhas)

    col_id_b = detectar_coluna(
        df_bases, ("id_base", "codigo", "id"), obrigatoria=False
    )
    col_nome_b = detectar_coluna(
        df_bases, ("nome_base", "base", "nome", "descricao"), obrigatoria=False
    )
    if col_id_b and col_nome_b:
        ref_b = (
            df_bases[[col_id_b, col_nome_b]]
            .drop_duplicates()
            .rename(columns={col_id_b: "id_base", col_nome_b: "nome_base"})
        )
        tabela = tabela.merge(ref_b, on="id_base", how="left")
        tabela["nome_base"] = tabela["nome_base"].fillna(tabela["id_base"])
    else:
        tabela["nome_base"] = tabela["id_base"]

    colunas_ordem = [
        "id_base",
        "nome_base",
        "alcance_total_unicos",
        "com_doi",
        "cobertura_doi_pct",
        "com_url",
        "cobertura_url_pct",
        "com_doi_ou_url",
        "cobertura_doi_ou_url_pct",
    ]
    return tabela[colunas_ordem].sort_values(
        by="alcance_total_unicos", ascending=False
    )


def analisar_doi_url_por_string(dados: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """Cruza disponibilidade de DOI e URL por string de busca na base completa.

    Args:
        dados: Dicionário de DataFrames carregado por ``carregar_dados``.

    Returns:
        DataFrame com cobertura percentual de DOI, URL e DOI/URL dentro do
        alcance de cada string de busca.
    """
    df_comp = dados["completa"]
    df_strings = dados["strings"]

    col_sc = detectar_coluna(
        df_comp,
        ("id_string", "string_busca", "codigo_string"),
        obrigatoria=False,
    )
    if not col_sc or (
        "doi" not in df_comp.columns and "url" not in df_comp.columns
    ):
        return pd.DataFrame()

    total_por_string: Counter[str] = Counter()
    com_doi_por_string: Counter[str] = Counter()
    com_url_por_string: Counter[str] = Counter()
    com_doi_ou_url_por_string: Counter[str] = Counter()

    for _, row in df_comp.iterrows():
        strings_tokens = list(
            dict.fromkeys(
                t.strip()
                for t in re.split(r"[;|,]", str(row[col_sc]))
                if t.strip()
            )
        )
        if not strings_tokens:
            continue

        tem_doi = (
            bool(str(row["doi"]).strip()) if "doi" in df_comp.columns else False
        )
        tem_url = (
            bool(str(row["url"]).strip()) if "url" in df_comp.columns else False
        )

        for s_id in strings_tokens:
            total_por_string[s_id] += 1
            if tem_doi:
                com_doi_por_string[s_id] += 1
            if tem_url:
                com_url_por_string[s_id] += 1
            if tem_doi or tem_url:
                com_doi_ou_url_por_string[s_id] += 1

    if not total_por_string:
        return pd.DataFrame()

    linhas = []
    for s_id, total_s in sorted(total_por_string.items()):
        qtd_doi = int(com_doi_por_string[s_id])
        qtd_url = int(com_url_por_string[s_id])
        qtd_ambos_ou = int(com_doi_ou_url_por_string[s_id])
        linhas.append(
            {
                "id_string": s_id,
                "alcance_total_unicos": int(total_s),
                "com_doi": qtd_doi,
                "cobertura_doi_pct": round(
                    (qtd_doi / max(total_s, 1)) * 100, 2
                ),
                "com_url": qtd_url,
                "cobertura_url_pct": round(
                    (qtd_url / max(total_s, 1)) * 100, 2
                ),
                "com_doi_ou_url": qtd_ambos_ou,
                "cobertura_doi_ou_url_pct": round(
                    (qtd_ambos_ou / max(total_s, 1)) * 100, 2
                ),
            }
        )

    tabela = pd.DataFrame(linhas)

    col_id_s = detectar_coluna(
        df_strings, ("id_string", "codigo", "id"), obrigatoria=False
    )
    col_desc_s = detectar_coluna(
        df_strings,
        ("eixo", "descricao", "objetivo", "nome"),
        obrigatoria=False,
    )
    if col_id_s and col_desc_s:
        ref_s = (
            df_strings[[col_id_s, col_desc_s]]
            .drop_duplicates()
            .rename(
                columns={
                    col_id_s: "id_string",
                    col_desc_s: "descricao_string",
                }
            )
        )
        tabela = tabela.merge(ref_s, on="id_string", how="left")
        tabela["descricao_string"] = tabela["descricao_string"].fillna(
            tabela["id_string"]
        )
    else:
        tabela["descricao_string"] = tabela["id_string"]

    colunas_ordem = [
        "id_string",
        "descricao_string",
        "alcance_total_unicos",
        "com_doi",
        "cobertura_doi_pct",
        "com_url",
        "cobertura_url_pct",
        "com_doi_ou_url",
        "cobertura_doi_ou_url_pct",
    ]
    return tabela[colunas_ordem].sort_values(
        by="alcance_total_unicos", ascending=False
    )


def analisar_veiculos_por_base(
    dados: dict[str, pd.DataFrame], top_n_veiculos: int = 15
) -> pd.DataFrame:
    """Cruza os principais veículos de publicação por base de busca.

    Args:
        dados: Dicionário de DataFrames carregado por ``carregar_dados``.
        top_n_veiculos: Quantidade máxima de veículos mais frequentes a
            manter na matriz resultante.

    Returns:
        DataFrame contendo atribuição primária e alcance total por par
        ``(veiculo_publicacao, id_base)``.
    """
    df_comp = dados["completa"]
    df_bases = dados["bases"]

    col_veiculo = detectar_coluna(
        df_comp,
        (
            "periodico",
            "veiculo",
            "journal",
            "fonte_publicacao",
            "evento",
            "publisher",
            "revista",
        ),
        obrigatoria=False,
    )
    col_bc = detectar_coluna(
        df_comp, ("id_base", "base_busca", "base", "fonte"), obrigatoria=False
    )

    if not (col_veiculo and col_bc):
        return pd.DataFrame()

    cont_primario: Counter[tuple[str, str]] = Counter()
    cont_alcance: Counter[tuple[str, str]] = Counter()
    mapa_nomes: dict[str, Counter[str]] = {}
    total_por_veiculo: Counter[str] = Counter()

    for _, row in df_comp.iterrows():
        v_raw = str(row[col_veiculo]).strip()
        if not v_raw:
            continue
        v_norm = re.sub(r"\s+", " ", v_raw.lower())

        bases_tokens = list(
            dict.fromkeys(
                t.strip()
                for t in re.split(r"[;|,]", str(row[col_bc]))
                if t.strip()
            )
        )
        if not bases_tokens:
            continue

        mapa_nomes.setdefault(v_norm, Counter())[v_raw] += 1
        total_por_veiculo[v_norm] += 1

        cont_primario[(v_norm, bases_tokens[0])] += 1
        for b_id in bases_tokens:
            cont_alcance[(v_norm, b_id)] += 1

    if not total_por_veiculo:
        return pd.DataFrame()

    top_veiculos = {
        v_norm for v_norm, _ in total_por_veiculo.most_common(top_n_veiculos)
    }
    nomes_oficiais = {
        v_norm: cnt.most_common(1)[0][0] for v_norm, cnt in mapa_nomes.items()
    }

    total_comp = max(len(df_comp), 1)
    linhas = []
    for (v_norm, b_id), alc in cont_alcance.items():
        if v_norm not in top_veiculos:
            continue
        prim = int(cont_primario.get((v_norm, b_id), 0))
        linhas.append(
            {
                "veiculo_publicacao": nomes_oficiais[v_norm],
                "id_base": b_id,
                "registros_unicos_primarios": prim,
                "participacao_primaria_pct": round(
                    (prim / total_comp) * 100, 2
                ),
                "alcance_total_unicos": int(alc),
                "alcance_corpus_pct": round((alc / total_comp) * 100, 2),
                "_total_veiculo": total_por_veiculo[v_norm],
            }
        )

    if not linhas:
        return pd.DataFrame()

    tabela = pd.DataFrame(linhas)

    col_id_b = detectar_coluna(
        df_bases, ("id_base", "codigo", "id"), obrigatoria=False
    )
    col_nome_b = detectar_coluna(
        df_bases, ("nome_base", "base", "nome", "descricao"), obrigatoria=False
    )
    if col_id_b and col_nome_b:
        ref_b = (
            df_bases[[col_id_b, col_nome_b]]
            .drop_duplicates()
            .rename(columns={col_id_b: "id_base", col_nome_b: "nome_base"})
        )
        tabela = tabela.merge(ref_b, on="id_base", how="left")
        tabela["nome_base"] = tabela["nome_base"].fillna(tabela["id_base"])
    else:
        tabela["nome_base"] = tabela["id_base"]

    tabela = tabela.sort_values(
        by=[
            "_total_veiculo",
            "veiculo_publicacao",
            "alcance_total_unicos",
            "id_base",
        ],
        ascending=[False, True, False, True],
    )

    colunas_ordem = [
        "veiculo_publicacao",
        "id_base",
        "nome_base",
        "registros_unicos_primarios",
        "participacao_primaria_pct",
        "alcance_total_unicos",
        "alcance_corpus_pct",
    ]
    return tabela[colunas_ordem]


def analisar_veiculos_por_string(
    dados: dict[str, pd.DataFrame], top_n_veiculos: int = 15
) -> pd.DataFrame:
    """Cruza os principais veículos de publicação por string de busca.

    Args:
        dados: Dicionário de DataFrames carregado por ``carregar_dados``.
        top_n_veiculos: Quantidade máxima de veículos mais frequentes a
            manter na matriz resultante.

    Returns:
        DataFrame contendo atribuição primária e alcance total por par
        ``(veiculo_publicacao, id_string)``.
    """
    df_comp = dados["completa"]
    df_strings = dados["strings"]

    col_veiculo = detectar_coluna(
        df_comp,
        (
            "periodico",
            "veiculo",
            "journal",
            "fonte_publicacao",
            "evento",
            "publisher",
            "revista",
        ),
        obrigatoria=False,
    )
    col_sc = detectar_coluna(
        df_comp,
        ("id_string", "string_busca", "codigo_string"),
        obrigatoria=False,
    )

    if not (col_veiculo and col_sc):
        return pd.DataFrame()

    cont_primario: Counter[tuple[str, str]] = Counter()
    cont_alcance: Counter[tuple[str, str]] = Counter()
    mapa_nomes: dict[str, Counter[str]] = {}
    total_por_veiculo: Counter[str] = Counter()

    for _, row in df_comp.iterrows():
        v_raw = str(row[col_veiculo]).strip()
        if not v_raw:
            continue
        v_norm = re.sub(r"\s+", " ", v_raw.lower())

        strings_tokens = list(
            dict.fromkeys(
                t.strip()
                for t in re.split(r"[;|,]", str(row[col_sc]))
                if t.strip()
            )
        )
        if not strings_tokens:
            continue

        mapa_nomes.setdefault(v_norm, Counter())[v_raw] += 1
        total_por_veiculo[v_norm] += 1

        cont_primario[(v_norm, strings_tokens[0])] += 1
        for s_id in strings_tokens:
            cont_alcance[(v_norm, s_id)] += 1

    if not total_por_veiculo:
        return pd.DataFrame()

    top_veiculos = {
        v_norm for v_norm, _ in total_por_veiculo.most_common(top_n_veiculos)
    }
    nomes_oficiais = {
        v_norm: cnt.most_common(1)[0][0] for v_norm, cnt in mapa_nomes.items()
    }

    total_comp = max(len(df_comp), 1)
    linhas = []
    for (v_norm, s_id), alc in cont_alcance.items():
        if v_norm not in top_veiculos:
            continue
        prim = int(cont_primario.get((v_norm, s_id), 0))
        linhas.append(
            {
                "veiculo_publicacao": nomes_oficiais[v_norm],
                "id_string": s_id,
                "registros_unicos_primarios": prim,
                "participacao_primaria_pct": round(
                    (prim / total_comp) * 100, 2
                ),
                "alcance_total_unicos": int(alc),
                "alcance_corpus_pct": round((alc / total_comp) * 100, 2),
                "_total_veiculo": total_por_veiculo[v_norm],
            }
        )

    if not linhas:
        return pd.DataFrame()

    tabela = pd.DataFrame(linhas)

    col_id_s = detectar_coluna(
        df_strings, ("id_string", "codigo", "id"), obrigatoria=False
    )
    col_desc_s = detectar_coluna(
        df_strings,
        ("eixo", "descricao", "objetivo", "nome"),
        obrigatoria=False,
    )
    if col_id_s and col_desc_s:
        ref_s = (
            df_strings[[col_id_s, col_desc_s]]
            .drop_duplicates()
            .rename(
                columns={
                    col_id_s: "id_string",
                    col_desc_s: "descricao_string",
                }
            )
        )
        tabela = tabela.merge(ref_s, on="id_string", how="left")
        tabela["descricao_string"] = tabela["descricao_string"].fillna(
            tabela["id_string"]
        )
    else:
        tabela["descricao_string"] = tabela["id_string"]

    tabela = tabela.sort_values(
        by=[
            "_total_veiculo",
            "veiculo_publicacao",
            "alcance_total_unicos",
            "id_string",
        ],
        ascending=[False, True, False, True],
    )

    colunas_ordem = [
        "veiculo_publicacao",
        "id_string",
        "descricao_string",
        "registros_unicos_primarios",
        "participacao_primaria_pct",
        "alcance_total_unicos",
        "alcance_corpus_pct",
    ]
    return tabela[colunas_ordem]


def analisar_anos_por_base(dados: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """Cruza ano de publicação (2000–2026) por base de busca.

    Args:
        dados: Dicionário de DataFrames carregado por ``carregar_dados``.

    Returns:
        DataFrame contendo registros brutos, atribuição primária e alcance
        total para cada par ``(ano, id_base)``.
    """
    df_bruta = dados["bruta"]
    df_comp = dados["completa"]
    df_bases = dados["bases"]

    col_ab = detectar_coluna(
        df_bruta, ("ano", "year", "ano_publicacao"), obrigatoria=False
    )
    col_bb = detectar_coluna(
        df_bruta, ("id_base", "base_busca", "base", "fonte"), obrigatoria=False
    )
    col_ac = detectar_coluna(
        df_comp, ("ano", "year", "ano_publicacao"), obrigatoria=False
    )
    col_bc = detectar_coluna(
        df_comp, ("id_base", "base_busca", "base", "fonte"), obrigatoria=False
    )

    if not (col_ac and col_bc):
        return pd.DataFrame()

    bruta_pares: dict[tuple[int, str], int] = {}
    if col_ab and col_bb:
        for _, row in df_bruta.iterrows():
            ano_val = pd.to_numeric(row[col_ab], errors="coerce")
            b_id = str(row[col_bb]).strip()
            if pd.notna(ano_val) and 2000 <= int(ano_val) <= 2026 and b_id:
                chave = (int(ano_val), b_id)
                bruta_pares[chave] = bruta_pares.get(chave, 0) + 1

    cont_primario: Counter[tuple[int, str]] = Counter()
    cont_alcance: Counter[tuple[int, str]] = Counter()

    for _, row in df_comp.iterrows():
        ano_val = pd.to_numeric(row[col_ac], errors="coerce")
        if pd.isna(ano_val) or not (2000 <= int(ano_val) <= 2026):
            continue
        ano_int = int(ano_val)

        bases_tokens = list(
            dict.fromkeys(
                t.strip()
                for t in re.split(r"[;|,]", str(row[col_bc]))
                if t.strip()
            )
        )
        if not bases_tokens:
            continue

        cont_primario[(ano_int, bases_tokens[0])] += 1
        for b_id in bases_tokens:
            cont_alcance[(ano_int, b_id)] += 1

    idx_todos = sorted(
        set(bruta_pares.keys())
        | set(cont_primario.keys())
        | set(cont_alcance.keys())
    )
    if not idx_todos:
        return pd.DataFrame()

    total_comp = max(len(df_comp), 1)
    linhas = []
    for ano_int, b_id in idx_todos:
        brutos = int(bruta_pares.get((ano_int, b_id), 0))
        prim = int(cont_primario.get((ano_int, b_id), 0))
        alc = int(cont_alcance.get((ano_int, b_id), 0))
        linhas.append(
            {
                "ano": ano_int,
                "id_base": b_id,
                "registros_brutos": brutos,
                "registros_unicos_primarios": prim,
                "participacao_primaria_pct": round(
                    (prim / total_comp) * 100, 2
                ),
                "alcance_total_unicos": alc,
                "alcance_corpus_pct": round((alc / total_comp) * 100, 2),
            }
        )

    tabela = pd.DataFrame(linhas)

    col_id_b = detectar_coluna(
        df_bases, ("id_base", "codigo", "id"), obrigatoria=False
    )
    col_nome_b = detectar_coluna(
        df_bases, ("nome_base", "base", "nome", "descricao"), obrigatoria=False
    )
    if col_id_b and col_nome_b:
        ref_b = (
            df_bases[[col_id_b, col_nome_b]]
            .drop_duplicates()
            .rename(columns={col_id_b: "id_base", col_nome_b: "nome_base"})
        )
        tabela = tabela.merge(ref_b, on="id_base", how="left")
        tabela["nome_base"] = tabela["nome_base"].fillna(tabela["id_base"])
    else:
        tabela["nome_base"] = tabela["id_base"]

    colunas_ordem = [
        "ano",
        "id_base",
        "nome_base",
        "registros_brutos",
        "registros_unicos_primarios",
        "participacao_primaria_pct",
        "alcance_total_unicos",
        "alcance_corpus_pct",
    ]
    return tabela[colunas_ordem].sort_values(
        by=["ano", "id_base"], ascending=[True, True]
    )


def analisar_anos_por_string(dados: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """Cruza ano de publicação (2000–2026) por string de busca.

    Args:
        dados: Dicionário de DataFrames carregado por ``carregar_dados``.

    Returns:
        DataFrame contendo registros brutos, atribuição primária e alcance
        total para cada par ``(ano, id_string)``.
    """
    df_bruta = dados["bruta"]
    df_comp = dados["completa"]
    df_strings = dados["strings"]

    col_ab = detectar_coluna(
        df_bruta, ("ano", "year", "ano_publicacao"), obrigatoria=False
    )
    col_sb = detectar_coluna(
        df_bruta,
        ("id_string", "string_busca", "codigo_string"),
        obrigatoria=False,
    )
    col_ac = detectar_coluna(
        df_comp, ("ano", "year", "ano_publicacao"), obrigatoria=False
    )
    col_sc = detectar_coluna(
        df_comp,
        ("id_string", "string_busca", "codigo_string"),
        obrigatoria=False,
    )

    if not (col_ac and col_sc):
        return pd.DataFrame()

    bruta_pares: dict[tuple[int, str], int] = {}
    if col_ab and col_sb:
        for _, row in df_bruta.iterrows():
            ano_val = pd.to_numeric(row[col_ab], errors="coerce")
            s_id = str(row[col_sb]).strip()
            if pd.notna(ano_val) and 2000 <= int(ano_val) <= 2026 and s_id:
                chave = (int(ano_val), s_id)
                bruta_pares[chave] = bruta_pares.get(chave, 0) + 1

    cont_primario: Counter[tuple[int, str]] = Counter()
    cont_alcance: Counter[tuple[int, str]] = Counter()

    for _, row in df_comp.iterrows():
        ano_val = pd.to_numeric(row[col_ac], errors="coerce")
        if pd.isna(ano_val) or not (2000 <= int(ano_val) <= 2026):
            continue
        ano_int = int(ano_val)

        strings_tokens = list(
            dict.fromkeys(
                t.strip()
                for t in re.split(r"[;|,]", str(row[col_sc]))
                if t.strip()
            )
        )
        if not strings_tokens:
            continue

        cont_primario[(ano_int, strings_tokens[0])] += 1
        for s_id in strings_tokens:
            cont_alcance[(ano_int, s_id)] += 1

    idx_todos = sorted(
        set(bruta_pares.keys())
        | set(cont_primario.keys())
        | set(cont_alcance.keys())
    )
    if not idx_todos:
        return pd.DataFrame()

    total_comp = max(len(df_comp), 1)
    linhas = []
    for ano_int, s_id in idx_todos:
        brutos = int(bruta_pares.get((ano_int, s_id), 0))
        prim = int(cont_primario.get((ano_int, s_id), 0))
        alc = int(cont_alcance.get((ano_int, s_id), 0))
        linhas.append(
            {
                "ano": ano_int,
                "id_string": s_id,
                "registros_brutos": brutos,
                "registros_unicos_primarios": prim,
                "participacao_primaria_pct": round(
                    (prim / total_comp) * 100, 2
                ),
                "alcance_total_unicos": alc,
                "alcance_corpus_pct": round((alc / total_comp) * 100, 2),
            }
        )

    tabela = pd.DataFrame(linhas)

    col_id_s = detectar_coluna(
        df_strings, ("id_string", "codigo", "id"), obrigatoria=False
    )
    col_desc_s = detectar_coluna(
        df_strings,
        ("eixo", "descricao", "objetivo", "nome"),
        obrigatoria=False,
    )
    if col_id_s and col_desc_s:
        ref_s = (
            df_strings[[col_id_s, col_desc_s]]
            .drop_duplicates()
            .rename(
                columns={
                    col_id_s: "id_string",
                    col_desc_s: "descricao_string",
                }
            )
        )
        tabela = tabela.merge(ref_s, on="id_string", how="left")
        tabela["descricao_string"] = tabela["descricao_string"].fillna(
            tabela["id_string"]
        )
    else:
        tabela["descricao_string"] = tabela["id_string"]

    colunas_ordem = [
        "ano",
        "id_string",
        "descricao_string",
        "registros_brutos",
        "registros_unicos_primarios",
        "participacao_primaria_pct",
        "alcance_total_unicos",
        "alcance_corpus_pct",
    ]
    return tabela[colunas_ordem].sort_values(
        by=["ano", "id_string"], ascending=[True, True]
    )


def analisar_frequencia_palavras_resumos(
    df_comp: pd.DataFrame, top_n: int = 20
) -> pd.DataFrame:
    """Extrai os termos mais frequentes nos resumos após remoção de stopwords.

    Args:
        df_comp: DataFrame da base completa (``01_identificacao_completa.csv``).
        top_n: Número máximo de termos no ranking resultante.

    Returns:
        DataFrame com ocorrências totais, frequência documental por obra e
        percentuais de cobertura.
    """
    col_resumo = detectar_coluna(
        df_comp, ("resumo", "abstract", "summary"), obrigatoria=False
    )
    if not col_resumo:
        return pd.DataFrame()

    freq_total: Counter[str] = Counter()
    freq_obras: Counter[str] = Counter()
    obras_validas = 0

    for bruto in df_comp[col_resumo]:
        texto = str(bruto).strip().lower()
        if not texto:
            continue
        obras_validas += 1
        tokens = re.findall(r"[a-zà-ú0-9]+(?:-[a-zà-ú0-9]+)*", texto)
        validos = [
            t
            for t in tokens
            if len(t) >= 3 and not t.isdigit() and t not in STOPWORDS_RESUMOS
        ]
        for tok in validos:
            freq_total[tok] += 1
        for tok_unico in set(validos):
            freq_obras[tok_unico] += 1

    if not freq_total:
        return pd.DataFrame()

    total_corpus = max(len(df_comp), 1)
    linhas = []
    for termo, ocorrencias in freq_total.most_common(top_n):
        qtd_obras = freq_obras[termo]
        linhas.append(
            {
                "palavra_resumo": termo,
                "ocorrencias_totais": ocorrencias,
                "obras_presentes": qtd_obras,
                "cobertura_obras_validas_pct": round(
                    (qtd_obras / max(obras_validas, 1)) * 100, 2
                ),
                "cobertura_corpus_pct": round(
                    (qtd_obras / total_corpus) * 100, 2
                ),
            }
        )

    return pd.DataFrame(linhas)


def analisar_frequencia_palavras_titulos(
    df_comp: pd.DataFrame, top_n: int = 20
) -> pd.DataFrame:
    """Extrai os termos mais frequentes nos títulos após remoção de stopwords.

    Args:
        df_comp: DataFrame da base completa (``01_identificacao_completa.csv``).
        top_n: Número máximo de termos no ranking resultante.

    Returns:
        DataFrame com ocorrências totais, frequência documental por obra e
        percentuais de cobertura.
    """
    col_titulo = detectar_coluna(
        df_comp, ("titulo", "title", "nome_obra"), obrigatoria=False
    )
    if not col_titulo:
        return pd.DataFrame()

    freq_total: Counter[str] = Counter()
    freq_obras: Counter[str] = Counter()
    obras_validas = 0

    for bruto in df_comp[col_titulo]:
        texto = str(bruto).strip().lower()
        if not texto:
            continue
        obras_validas += 1
        tokens = re.findall(r"[a-zà-ú0-9]+(?:-[a-zà-ú0-9]+)*", texto)
        validos = [
            t
            for t in tokens
            if len(t) >= 3 and not t.isdigit() and t not in STOPWORDS_TITULOS
        ]
        for tok in validos:
            freq_total[tok] += 1
        for tok_unico in set(validos):
            freq_obras[tok_unico] += 1

    if not freq_total:
        return pd.DataFrame()

    total_corpus = max(len(df_comp), 1)
    linhas = []
    for termo, ocorrencias in freq_total.most_common(top_n):
        qtd_obras = freq_obras[termo]
        linhas.append(
            {
                "palavra_titulo": termo,
                "ocorrencias_totais": ocorrencias,
                "obras_presentes": qtd_obras,
                "cobertura_obras_validas_pct": round(
                    (qtd_obras / max(obras_validas, 1)) * 100, 2
                ),
                "cobertura_corpus_pct": round(
                    (qtd_obras / total_corpus) * 100, 2
                ),
            }
        )

    return pd.DataFrame(linhas)


def analisar_strings_por_base(dados: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """Cruza string de busca por base de busca na base completa.

    Args:
        dados: Dicionário de DataFrames carregado por ``carregar_dados``.

    Returns:
        DataFrame com registros brutos, atribuição primária e alcance total
        para cada par ``(id_base, id_string)``.
    """
    df_bruta = dados["bruta"]
    df_comp = dados["completa"]
    df_bases = dados["bases"]
    df_strings = dados["strings"]

    col_bb = detectar_coluna(
        df_bruta, ("id_base", "base_busca", "base", "fonte"), obrigatoria=False
    )
    col_sb = detectar_coluna(
        df_bruta,
        ("id_string", "string_busca", "codigo_string"),
        obrigatoria=False,
    )
    col_bc = detectar_coluna(
        df_comp, ("id_base", "base_busca", "base", "fonte"), obrigatoria=False
    )
    col_sc = detectar_coluna(
        df_comp,
        ("id_string", "string_busca", "codigo_string"),
        obrigatoria=False,
    )

    if not (col_bb and col_sb and col_bc and col_sc):
        return pd.DataFrame()

    bruta_pares = (
        df_bruta.groupby([col_bb, col_sb]).size().rename("registros_brutos")
    )

    cont_primario: Counter[tuple[str, str]] = Counter()
    cont_alcance: Counter[tuple[str, str]] = Counter()

    for _, row in df_comp.iterrows():
        bases_tokens = list(
            dict.fromkeys(
                t.strip()
                for t in re.split(r"[;|,]", str(row[col_bc]))
                if t.strip()
            )
        )
        strings_tokens = list(
            dict.fromkeys(
                t.strip()
                for t in re.split(r"[;|,]", str(row[col_sc]))
                if t.strip()
            )
        )
        if not bases_tokens or not strings_tokens:
            continue

        cont_primario[(bases_tokens[0], strings_tokens[0])] += 1
        for b_id in bases_tokens:
            for s_id in strings_tokens:
                cont_alcance[(b_id, s_id)] += 1

    idx_todos = sorted(
        set(bruta_pares.index)
        | set(cont_primario.keys())
        | set(cont_alcance.keys())
    )
    if not idx_todos:
        return pd.DataFrame()

    linhas = []
    total_comp = max(len(df_comp), 1)
    for b_id, s_id in idx_todos:
        brutos = int(bruta_pares.get((b_id, s_id), 0))
        prim = int(cont_primario.get((b_id, s_id), 0))
        alc = int(cont_alcance.get((b_id, s_id), 0))
        linhas.append(
            {
                "id_base": b_id,
                "id_string": s_id,
                "registros_brutos": brutos,
                "registros_unicos_primarios": prim,
                "participacao_primaria_pct": round(
                    (prim / total_comp) * 100, 2
                ),
                "alcance_total_unicos": alc,
                "alcance_corpus_pct": round((alc / total_comp) * 100, 2),
            }
        )

    tabela = pd.DataFrame(linhas)

    col_id_b = detectar_coluna(
        df_bases, ("id_base", "codigo", "id"), obrigatoria=False
    )
    col_nome_b = detectar_coluna(
        df_bases, ("nome_base", "base", "nome", "descricao"), obrigatoria=False
    )
    if col_id_b and col_nome_b:
        ref_b = (
            df_bases[[col_id_b, col_nome_b]]
            .drop_duplicates()
            .rename(columns={col_id_b: "id_base", col_nome_b: "nome_base"})
        )
        tabela = tabela.merge(ref_b, on="id_base", how="left")
        tabela["nome_base"] = tabela["nome_base"].fillna(tabela["id_base"])
    else:
        tabela["nome_base"] = tabela["id_base"]

    col_id_s = detectar_coluna(
        df_strings, ("id_string", "codigo", "id"), obrigatoria=False
    )
    col_desc_s = detectar_coluna(
        df_strings,
        ("eixo", "descricao", "objetivo", "nome"),
        obrigatoria=False,
    )
    if col_id_s and col_desc_s:
        ref_s = (
            df_strings[[col_id_s, col_desc_s]]
            .drop_duplicates()
            .rename(
                columns={
                    col_id_s: "id_string",
                    col_desc_s: "descricao_string",
                }
            )
        )
        tabela = tabela.merge(ref_s, on="id_string", how="left")
        tabela["descricao_string"] = tabela["descricao_string"].fillna(
            tabela["id_string"]
        )
    else:
        tabela["descricao_string"] = tabela["id_string"]

    colunas_ordem = [
        "id_base",
        "nome_base",
        "id_string",
        "descricao_string",
        "registros_brutos",
        "registros_unicos_primarios",
        "participacao_primaria_pct",
        "alcance_total_unicos",
        "alcance_corpus_pct",
    ]
    return tabela[colunas_ordem].sort_values(
        by=["id_base", "alcance_total_unicos", "registros_brutos"],
        ascending=[True, False, False],
    )


def calcular_completude(
    df_bruta: pd.DataFrame, df_comp: pd.DataFrame
) -> pd.DataFrame:
    """Compara a taxa de preenchimento dos campos entre a base bruta e a completa.

    Args:
        df_bruta: DataFrame da coleta bruta (``01_identificacao_bruta.csv``).
        df_comp: DataFrame consolidado (``01_identificacao_completa.csv``).

    Returns:
        DataFrame com percentuais de completude pré/pós-enriquecimento e ganho
        em pontos percentuais (``ganho_pp``).
    """
    campos_candidatos = (
        "doi",
        "titulo",
        "autores",
        "ano",
        "periodico",
        "tipo_documento",
        "idioma",
        "resumo",
        "palavras_chave",
        "url",
    )
    linhas = []
    for campo in campos_candidatos:
        if campo not in df_comp.columns:
            continue
        pct_comp = (df_comp[campo].str.strip().ne("").mean()) * 100
        pct_bruta = (
            (df_bruta[campo].str.strip().ne("").mean()) * 100
            if campo in df_bruta.columns
            else 0.0
        )
        linhas.append(
            {
                "campo": campo,
                "completude_bruta_pct": round(pct_bruta, 2),
                "completude_completa_pct": round(pct_comp, 2),
                "ganho_pp": round(pct_comp - pct_bruta, 2),
            }
        )
    return pd.DataFrame(linhas)


def analisar_diagnostico_qualidade_metadados(
    dados: dict[str, pd.DataFrame],
) -> tuple[pd.DataFrame, dict[str, float | int]]:
    """Audita a qualidade semântica e a integridade dos metadados na base completa.

    Verifica lacunas de completude, duplicidades residuais de títulos, veículos
    genéricos (iguais ao nome da base), anos fora de faixa, autoria genérica e
    ausência simultânea de DOI e URL.

    Args:
        dados: Dicionário de DataFrames carregado por ``carregar_dados``.

    Returns:
        Tupla ``(tabela_indicadores, resumo_integridade)`` ordenada pela
        quantidade de registros afetados.
    """
    df_comp = dados["completa"]
    df_bases = dados["bases"]
    total = max(len(df_comp), 1)

    nomes_bases_norm: set[str] = {
        "ieee",
        "ieee xplore",
        "acm",
        "acm digital library",
        "scopus",
        "web of science",
        "wos",
        "sciencedirect",
        "springer",
        "springerlink",
        "wiley",
        "pubmed",
        "eric",
        "google scholar",
        "scholar",
        "arxiv",
        "semantic scholar",
        "openalex",
        "crossref",
        "periodicos capes",
        "capes",
        "scielo",
        "não informado",
        "nao informado",
        "n/a",
        "na",
        "unknown",
        "desconhecido",
        "sem veículo",
        "sem veiculo",
        "-",
    }
    for col_b in ("id_base", "nome_base", "base", "nome"):
        if col_b in df_bases.columns:
            for val in df_bases[col_b].dropna():
                v_norm = re.sub(r"\s+", " ", str(val).strip().lower())
                if len(v_norm) >= 2:
                    nomes_bases_norm.add(v_norm)

    col_titulo = detectar_coluna(
        df_comp, ("titulo", "title", "nome_obra"), obrigatoria=False
    )
    col_veiculo = detectar_coluna(
        df_comp,
        (
            "periodico",
            "veiculo",
            "journal",
            "fonte_publicacao",
            "evento",
            "publisher",
            "revista",
        ),
        obrigatoria=False,
    )
    col_ano = detectar_coluna(
        df_comp, ("ano", "year", "ano_publicacao"), obrigatoria=False
    )
    col_autores = detectar_coluna(
        df_comp,
        ("autores", "authors", "autor", "author", "criadores"),
        obrigatoria=False,
    )
    col_resumo = detectar_coluna(
        df_comp, ("resumo", "abstract", "summary"), obrigatoria=False
    )
    col_kw = detectar_coluna(
        df_comp,
        ("palavras_chave", "keywords", "descritores"),
        obrigatoria=False,
    )

    indicadores: list[dict[str, object]] = []

    def registrar(nome: str, categoria: str, qtd: int, severidade: str) -> None:
        indicadores.append(
            {
                "indicador_qualidade": nome,
                "dimensao": categoria,
                "severidade": severidade,
                "registros_afetados": int(qtd),
                "participacao_corpus_pct": round((qtd / total) * 100, 2),
            }
        )

    if col_titulo:
        titulos_raw = df_comp[col_titulo].astype(str).str.strip()
        sem_titulo = int(titulos_raw.eq("").sum())
        registrar("Título ausente ou vazio", "Completude", sem_titulo, "Alta")

        titulos_norm = (
            titulos_raw[titulos_raw.ne("")]
            .str.lower()
            .str.replace(r"[^\w\s]", "", regex=True)
            .str.replace(r"\s+", " ", regex=True)
            .str.strip()
        )
        dup_mask = titulos_norm.duplicated(keep=False)
        qtd_titulos_dup = int(dup_mask.sum())
        registrar(
            "Registros com títulos idênticos/duplicados residuais",
            "Unicidade",
            qtd_titulos_dup,
            "Alta",
        )

        titulos_curtos = int(
            (titulos_raw[titulos_raw.ne("")].str.len() < 15).sum()
        )
        registrar(
            "Título excessivamente curto (< 15 caracteres)",
            "Consistência",
            titulos_curtos,
            "Média",
        )

    if col_veiculo:
        veic_raw = df_comp[col_veiculo].astype(str).str.strip()
        veic_norm = veic_raw.str.lower().str.replace(r"\s+", " ", regex=True)
        veic_invalido = veic_norm.eq("") | veic_norm.isin(nomes_bases_norm)
        registrar(
            "Veículo genérico (nome da base) ou não informado",
            "Consistência",
            int(veic_invalido.sum()),
            "Média",
        )

    if col_ano:
        anos_num = pd.to_numeric(df_comp[col_ano], errors="coerce")
        ano_invalido = anos_num.isna() | (anos_num < 2000) | (anos_num > 2026)
        registrar(
            "Ano de publicação ausente ou inválido",
            "Completude",
            int(ano_invalido.sum()),
            "Alta",
        )

    if col_autores:
        aut_norm = df_comp[col_autores].astype(str).str.strip().str.lower()
        aut_invalido = aut_norm.isin(
            {
                "",
                "et al",
                "et al.",
                "anon",
                "anonymous",
                "não informado",
                "nao informado",
                "n/a",
            }
        )
        registrar(
            "Autoria ausente ou genérica (ex.: anonymous / et al.)",
            "Completude",
            int(aut_invalido.sum()),
            "Média",
        )

    tem_doi = (
        df_comp["doi"].astype(str).str.strip().ne("")
        if "doi" in df_comp.columns
        else pd.Series(False, index=df_comp.index)
    )
    tem_url = (
        df_comp["url"].astype(str).str.strip().ne("")
        if "url" in df_comp.columns
        else pd.Series(False, index=df_comp.index)
    )
    if "doi" in df_comp.columns or "url" in df_comp.columns:
        sem_identificador = (~tem_doi) & (~tem_url)
        registrar(
            "Sem identificador digital (DOI e URL ausentes)",
            "Rastreabilidade",
            int(sem_identificador.sum()),
            "Alta",
        )
        if "doi" in df_comp.columns:
            registrar(
                "DOI ausente",
                "Rastreabilidade",
                int((~tem_doi).sum()),
                "Baixa",
            )

    if col_resumo:
        sem_resumo = df_comp[col_resumo].astype(str).str.strip().eq("")
        registrar(
            "Resumo (abstract) ausente",
            "Completude",
            int(sem_resumo.sum()),
            "Média",
        )

    if col_kw:
        sem_kw = df_comp[col_kw].astype(str).str.strip().eq("")
        registrar(
            "Palavras-chave ausentes",
            "Completude",
            int(sem_kw.sum()),
            "Baixa",
        )

    df_diag = pd.DataFrame(indicadores).sort_values(
        by=["registros_afetados", "indicador_qualidade"],
        ascending=[False, True],
    )

    mascara_integra = pd.Series(True, index=df_comp.index)
    if col_titulo:
        mascara_integra &= df_comp[col_titulo].astype(str).str.strip().ne("")
    if col_ano:
        anos_v = pd.to_numeric(df_comp[col_ano], errors="coerce")
        mascara_integra &= anos_v.notna() & (anos_v >= 2000) & (anos_v <= 2026)
    if col_autores:
        mascara_integra &= (
            ~df_comp[col_autores]
            .astype(str)
            .str.strip()
            .str.lower()
            .isin({"", "anon", "anonymous"})
        )
    if col_veiculo:
        v_n = (
            df_comp[col_veiculo]
            .astype(str)
            .str.strip()
            .str.lower()
            .str.replace(r"\s+", " ", regex=True)
        )
        mascara_integra &= (~v_n.eq("")) & (~v_n.isin(nomes_bases_norm))
    if col_resumo:
        mascara_integra &= df_comp[col_resumo].astype(str).str.strip().ne("")
    if "doi" in df_comp.columns or "url" in df_comp.columns:
        mascara_integra &= tem_doi | tem_url

    obras_integras = int(mascara_integra.sum())
    stats_diag: dict[str, float | int] = {
        "total_registros": len(df_comp),
        "obras_metadados_integros": obras_integras,
        "taxa_integridade_plena_pct": round((obras_integras / total) * 100, 2),
        "obras_com_alguma_pendencia": len(df_comp) - obras_integras,
    }
    return df_diag, stats_diag


def analisar_distribuicao_anual(
    df_comp: pd.DataFrame,
) -> tuple[pd.DataFrame, dict[str, int]]:
    """Calcula a série histórica anual (2000–2026) com participação e variação YoY.

    Args:
        df_comp: DataFrame da base completa (``01_identificacao_completa.csv``).

    Returns:
        Tupla ``(tabela_anual, estatisticas_temporais)`` com ano pico e
        contagem de obras sem ano válido.
    """
    col_ano = detectar_coluna(df_comp, ("ano", "year", "ano_publicacao"))
    anos_num = pd.to_numeric(df_comp[col_ano], errors="coerce")

    total_corpus = len(df_comp)
    sem_ano = int(anos_num.isna().sum())
    anos_validos = anos_num.dropna().astype(int)
    anos_validos = anos_validos[(anos_validos >= 2000) & (anos_validos <= 2026)]

    if anos_validos.empty:
        return pd.DataFrame(), {
            "total_validos": 0,
            "sem_ano": sem_ano,
            "ano_pico": 0,
            "qtd_pico": 0,
        }

    serie = anos_validos.value_counts().sort_index()
    df_tempo = serie.reset_index()
    df_tempo.columns = ["ano", "publicacoes"]

    total_validos = int(df_tempo["publicacoes"].sum())
    df_tempo["participacao_validos_pct"] = (
        (df_tempo["publicacoes"] / max(total_validos, 1)) * 100
    ).round(2)
    df_tempo["acumulado_pct"] = (
        df_tempo["participacao_validos_pct"].cumsum().round(2)
    )
    df_tempo["variacao_anual_pct"] = (
        df_tempo["publicacoes"]
        .pct_change()
        .mul(100)
        .round(1)
        .apply(lambda x: f"{x:+.1f}%" if pd.notna(x) else "-")
    )

    idx_pico = df_tempo["publicacoes"].idxmax()
    stats_tempo: dict[str, int] = {
        "total_corpus": total_corpus,
        "total_validos": total_validos,
        "sem_ano": total_corpus - total_validos,
        "ano_pico": int(df_tempo.loc[idx_pico, "ano"]),
        "qtd_pico": int(df_tempo.loc[idx_pico, "publicacoes"]),
    }
    return df_tempo, stats_tempo


def analisar_acesso_aberto(df_comp: pd.DataFrame) -> pd.DataFrame:
    """Classifica os registros por modalidade de acesso aberto ou restrito.

    Args:
        df_comp: DataFrame da base completa (``01_identificacao_completa.csv``).

    Returns:
        DataFrame sumarizando quantidade e percentual por ``status_acesso``.
    """
    col_oa = detectar_coluna(
        df_comp,
        (
            "acesso_aberto",
            "open_access",
            "is_oa",
            "oa_status",
            "tipo_acesso",
            "acesso",
        ),
        obrigatoria=False,
    )
    if not col_oa:
        return pd.DataFrame()

    def padronizar_oa(valor: str) -> str:
        v = valor.strip().lower()
        if v in {
            "true",
            "sim",
            "yes",
            "1",
            "open",
            "aberto",
            "gold",
            "green",
            "hybrid",
            "bronze",
            "diamond",
        }:
            return (
                f"Acesso Aberto ({v})"
                if v in {"gold", "green", "hybrid", "bronze", "diamond"}
                else "Acesso Aberto"
            )
        if v in {
            "false",
            "nao",
            "não",
            "no",
            "0",
            "closed",
            "paywall",
            "restrito",
            "fechado",
        }:
            return "Restrito / Paywall"
        return "Não identificado"

    serie = df_comp[col_oa].apply(padronizar_oa)
    resumo = serie.value_counts().reset_index()
    resumo.columns = ["status_acesso", "registros"]
    resumo["participacao_pct"] = (
        (resumo["registros"] / max(len(df_comp), 1)) * 100
    ).round(2)
    return resumo


def analisar_autores_recorrentes(
    df_comp: pd.DataFrame, top_n: int = 15
) -> tuple[pd.DataFrame, pd.DataFrame, dict[str, float | int]]:
    """Contabiliza produtividade autoral, obras múltiplas e transitoriedade.

    Args:
        df_comp: DataFrame da base completa (``01_identificacao_completa.csv``).
        top_n: Número máximo de autores no ranking principal.

    Returns:
        Tupla ``(ranking_top_n, autores_multiplas_obras, stats_autoria)``.
    """
    col_autores = detectar_coluna(
        df_comp,
        ("autores", "authors", "autor", "author", "criadores"),
        obrigatoria=False,
    )
    if not col_autores:
        return pd.DataFrame(), pd.DataFrame(), {}

    col_ano = detectar_coluna(
        df_comp, ("ano", "year", "ano_publicacao"), obrigatoria=False
    )
    col_titulo = detectar_coluna(
        df_comp, ("titulo", "title", "nome_obra"), obrigatoria=False
    )
    col_id = detectar_coluna(
        df_comp, ("id_obra", "id_registro", "id", "doi"), obrigatoria=False
    )

    contador: Counter[str] = Counter()
    mapa_nomes: dict[str, Counter[str]] = {}
    anos_por_autor: dict[str, list[int]] = {}
    obras_por_autor: dict[str, list[str]] = {}
    obras_com_autor = 0
    total_ocorrencias_autoria = 0

    for _, row in df_comp.iterrows():
        bruto = str(row[col_autores]).strip()
        if not bruto:
            continue

        if ";" in bruto:
            lista_bruta = [a.strip() for a in bruto.split(";") if a.strip()]
        else:
            lista_bruta = [
                a.strip()
                for a in re.split(
                    r"\s+and\s+|,\s*(?=[A-ZÀ-Ú][a-zà-ú]+\s+[A-ZÀ-Ú])", bruto
                )
                if a.strip()
            ]

        if not lista_bruta:
            continue

        obras_com_autor += 1
        autores_na_obra: set[str] = set()
        ano_val = (
            pd.to_numeric(row[col_ano], errors="coerce") if col_ano else pd.NA
        )

        titulo_str = str(row[col_titulo]).strip() if col_titulo else ""
        id_str = str(row[col_id]).strip() if col_id else ""
        ano_str = f" ({int(ano_val)})" if pd.notna(ano_val) else ""
        if titulo_str:
            titulo_curto = (
                (titulo_str[:65] + "...") if len(titulo_str) > 68 else titulo_str
            )
            ref_obra = f"{titulo_curto}{ano_str}"
        elif id_str:
            ref_obra = f"{id_str}{ano_str}"
        else:
            ref_obra = f"Registro{ano_str}"

        for nome_raw in lista_bruta:
            nome_limpo = re.sub(r"\s+", " ", nome_raw).strip(" ,.;")
            if len(nome_limpo) < 3 or nome_limpo.lower() in {
                "et al",
                "et al.",
                "anon",
                "anonymous",
            }:
                continue
            chave = nome_limpo.lower()
            if chave in autores_na_obra:
                continue
            autores_na_obra.add(chave)

            contador[chave] += 1
            total_ocorrencias_autoria += 1
            mapa_nomes.setdefault(chave, Counter())[nome_limpo] += 1
            obras_por_autor.setdefault(chave, []).append(ref_obra)
            if pd.notna(ano_val):
                anos_por_autor.setdefault(chave, []).append(int(ano_val))

    total_corpus = max(len(df_comp), 1)
    sem_autor = len(df_comp) - obras_com_autor
    autores_distintos = len(contador)

    if autores_distintos == 0:
        return (
            pd.DataFrame(),
            pd.DataFrame(),
            {
                "obras_com_autor": 0,
                "sem_autor": sem_autor,
                "autores_distintos": 0,
                "media_autores_obra": 0.0,
                "autores_1_obra": 0,
                "autores_multiplas_obras": 0,
                "taxa_transitoriedade_pct": 0.0,
            },
        )

    autores_1_obra = sum(1 for qtd in contador.values() if qtd == 1)
    autores_multiplas = autores_distintos - autores_1_obra

    linhas_top = []
    for chave, freq in contador.most_common(top_n):
        nome_oficial = mapa_nomes[chave].most_common(1)[0][0]
        anos = anos_por_autor.get(chave, [])
        periodo = (
            (
                f"{min(anos)}"
                if len(anos) == 1 or min(anos) == max(anos)
                else f"{min(anos)}–{max(anos)}"
            )
            if anos
            else "-"
        )
        linhas_top.append(
            {
                "autor": nome_oficial,
                "obras": freq,
                "participacao_corpus_pct": round(
                    (freq / total_corpus) * 100, 2
                ),
                "participacao_obras_validas_pct": round(
                    (freq / max(obras_com_autor, 1)) * 100, 2
                ),
                "periodo_atuacao": periodo,
            }
        )

    linhas_multiplas = []
    for chave, freq in contador.most_common():
        if freq < 2:
            break
        nome_oficial = mapa_nomes[chave].most_common(1)[0][0]
        anos = anos_por_autor.get(chave, [])
        periodo = (
            (
                f"{min(anos)}"
                if len(anos) == 1 or min(anos) == max(anos)
                else f"{min(anos)}–{max(anos)}"
            )
            if anos
            else "-"
        )
        linhas_multiplas.append(
            {
                "autor": nome_oficial,
                "obras": freq,
                "participacao_corpus_pct": round(
                    (freq / total_corpus) * 100, 2
                ),
                "periodo_atuacao": periodo,
                "obras_identificadas": " | ".join(
                    obras_por_autor.get(chave, [])
                ),
            }
        )

    stats_autores: dict[str, float | int] = {
        "obras_com_autor": obras_com_autor,
        "sem_autor": sem_autor,
        "autores_distintos": autores_distintos,
        "media_autores_obra": round(
            total_ocorrencias_autoria / max(obras_com_autor, 1), 2
        ),
        "autores_1_obra": autores_1_obra,
        "autores_multiplas_obras": autores_multiplas,
        "taxa_transitoriedade_pct": round(
            (autores_1_obra / max(autores_distintos, 1)) * 100, 2
        ),
    }
    return (
        pd.DataFrame(linhas_top),
        pd.DataFrame(linhas_multiplas),
        stats_autores,
    )


def analisar_resolucao_links_doi(df_comp: pd.DataFrame) -> pd.DataFrame:
    """Audita o preenchimento de DOI e o status de resolução HTTP dos links.

    Args:
        df_comp: DataFrame da base completa (``01_identificacao_completa.csv``).

    Returns:
        DataFrame sumarizando indicadores de rastreabilidade digital.
    """
    total = max(len(df_comp), 1)
    linhas = []

    if "doi" in df_comp.columns:
        com_doi = df_comp["doi"].str.strip().ne("").sum()
        linhas.append(
            {
                "indicador": "Registros com DOI válido/preenchido",
                "registros": int(com_doi),
                "participacao_pct": round((com_doi / total) * 100, 2),
            }
        )

    col_status_link = detectar_coluna(
        df_comp,
        (
            "status_link",
            "http_status",
            "link_valido",
            "acessivel",
            "url_status",
            "status_url",
        ),
        obrigatoria=False,
    )
    if col_status_link:
        serie_link = (
            df_comp[col_status_link].str.strip().replace("", "Não verificado")
        )
        for categoria, qtd in serie_link.value_counts().items():
            linhas.append(
                {
                    "indicador": f"Status Link: {categoria}",
                    "registros": int(qtd),
                    "participacao_pct": round((qtd / total) * 100, 2),
                }
            )
    elif "url" in df_comp.columns:
        com_url = df_comp["url"].str.strip().ne("").sum()
        linhas.append(
            {
                "indicador": "Registros com URL preenchida",
                "registros": int(com_url),
                "participacao_pct": round((com_url / total) * 100, 2),
            }
        )

    return pd.DataFrame(linhas)


def analisar_veiculos_publicacao(
    df_comp: pd.DataFrame, top_n: int = 15
) -> tuple[pd.DataFrame, dict[str, float | int]]:
    """Analisa concentração e dispersão dos veículos de publicação.

    Args:
        df_comp: DataFrame da base completa (``01_identificacao_completa.csv``).
        top_n: Número máximo de veículos no ranking resultante.

    Returns:
        Tupla ``(ranking_veiculos, estatisticas_dispersao)``.
    """
    col_veiculo = detectar_coluna(
        df_comp,
        (
            "periodico",
            "veiculo",
            "journal",
            "fonte_publicacao",
            "evento",
            "publisher",
            "revista",
        ),
        obrigatoria=False,
    )
    if not col_veiculo:
        return pd.DataFrame(), {}

    col_ano = detectar_coluna(
        df_comp, ("ano", "year", "ano_publicacao"), obrigatoria=False
    )

    df_aux = df_comp.copy()
    df_aux["_veiculo_raw"] = df_aux[col_veiculo].str.strip()
    df_validos = df_aux[df_aux["_veiculo_raw"].ne("")].copy()

    total_corpus = max(len(df_comp), 1)
    total_validos = len(df_validos)
    sem_veiculo = len(df_comp) - total_validos

    if total_validos == 0:
        return (
            pd.DataFrame(),
            {
                "total_validos": 0,
                "sem_veiculo": sem_veiculo,
                "veiculos_distintos": 0,
                "veiculos_unicos_1_artigo": 0,
                "taxa_dispersao_pct": 0.0,
            },
        )

    df_validos["_chave_norm"] = (
        df_validos["_veiculo_raw"]
        .str.lower()
        .str.replace(r"\s+", " ", regex=True)
    )

    mapa_nomes = (
        df_validos.groupby("_chave_norm")["_veiculo_raw"]
        .agg(lambda s: s.value_counts().index[0])
        .to_dict()
    )

    contagem = df_validos["_chave_norm"].value_counts()
    veiculos_distintos = len(contagem)
    veiculos_unicos_1_artigo = int((contagem == 1).sum())

    top = contagem.head(top_n).reset_index()
    top.columns = ["_chave_norm", "registros"]
    top["veiculo_publicacao"] = top["_chave_norm"].map(mapa_nomes)
    top["participacao_validos_pct"] = (
        (top["registros"] / total_validos) * 100
    ).round(2)
    top["participacao_corpus_pct"] = (
        (top["registros"] / total_corpus) * 100
    ).round(2)
    top["acumulado_validos_pct"] = (
        top["participacao_validos_pct"].cumsum().round(2)
    )

    if col_ano:
        anos_num = pd.to_numeric(df_validos[col_ano], errors="coerce")
        df_validos["_ano_num"] = anos_num
        faixas = (
            df_validos.dropna(subset=["_ano_num"])
            .groupby("_chave_norm")["_ano_num"]
            .agg(
                lambda s: (
                    f"{int(s.min())}"
                    if s.min() == s.max()
                    else f"{int(s.min())}–{int(s.max())}"
                )
            )
            .to_dict()
        )
        top["periodo_publicacao"] = top["_chave_norm"].map(faixas).fillna("-")
        colunas_finais = [
            "veiculo_publicacao",
            "registros",
            "participacao_validos_pct",
            "acumulado_validos_pct",
            "participacao_corpus_pct",
            "periodo_publicacao",
        ]
    else:
        colunas_finais = [
            "veiculo_publicacao",
            "registros",
            "participacao_validos_pct",
            "acumulado_validos_pct",
            "participacao_corpus_pct",
        ]

    resumo_dispersao: dict[str, float | int] = {
        "total_validos": total_validos,
        "sem_veiculo": sem_veiculo,
        "veiculos_distintos": veiculos_distintos,
        "veiculos_unicos_1_artigo": veiculos_unicos_1_artigo,
        "taxa_dispersao_pct": round(
            (veiculos_unicos_1_artigo / max(veiculos_distintos, 1)) * 100, 2
        ),
    }

    return top[colunas_finais], resumo_dispersao


def analisar_tipologia_por_veiculo(
    df_comp: pd.DataFrame,
) -> tuple[pd.DataFrame, dict[str, float | int]]:
    """Classifica a tipologia documental combinando metadado oficial e heurística.

    Args:
        df_comp: DataFrame da base completa (``01_identificacao_completa.csv``).

    Returns:
        Tupla ``(tabela_tipologia, stats_heuristica)`` com contagem de obras e
        veículos distintos por categoria.
    """
    col_veiculo = detectar_coluna(
        df_comp,
        (
            "periodico",
            "veiculo",
            "journal",
            "fonte_publicacao",
            "evento",
            "publisher",
            "revista",
        ),
        obrigatoria=False,
    )
    if not col_veiculo:
        return pd.DataFrame(), {}

    col_tipo = detectar_coluna(
        df_comp, ("tipo_documento", "tipo", "type"), obrigatoria=False
    )

    def classificar_tipologia(veiculo: str, tipo_oficial: str) -> str:
        t_of = tipo_oficial.strip().lower()
        v = veiculo.strip().lower()

        if t_of and t_of not in {
            "não informado",
            "nao informado",
            "n/a",
            "unknown",
            "-",
        }:
            if any(
                k in t_of
                for k in (
                    "journal",
                    "article",
                    "periódico",
                    "periodico",
                    "artigo",
                )
            ):
                return "Periódico Científico"
            if any(
                k in t_of
                for k in (
                    "conf",
                    "proceeding",
                    "anais",
                    "evento",
                    "workshop",
                    "symposium",
                )
            ):
                return "Conferência / Anais de Evento"
            if any(
                k in t_of
                for k in ("preprint", "arxiv", "repository", "repositório")
            ):
                return "Repositório / Preprint"
            if any(
                k in t_of
                for k in ("book", "chapter", "livro", "capítulo", "capitulo")
            ):
                return "Livro / Capítulo"
            if any(
                k in t_of
                for k in ("thesis", "dissertation", "tese", "dissertação")
            ):
                return "Tese / Dissertação"

        if not v or v in {
            "não informado",
            "nao informado",
            "n/a",
            "unknown",
            "-",
        }:
            return "Não identificado"
        if any(
            k in v
            for k in (
                "arxiv",
                "biorxiv",
                "medrxiv",
                "ssrn",
                "preprint",
                "zenodo",
                "osf",
            )
        ):
            return "Repositório / Preprint"
        if any(
            k in v
            for k in (
                "proceedings",
                "conference",
                "workshop",
                "symposium",
                "congress",
                "anais",
                "congresso",
                "simpósio",
                "simposio",
                "encontro",
                "colóquio",
                "icml",
                "neurips",
                "iclr",
                "acl",
                "emnlp",
                "cvpr",
                "aaai",
                "ijcai",
                "sigir",
                "chi",
            )
        ):
            return "Conferência / Anais de Evento"
        if any(
            k in v
            for k in (
                "lecture notes",
                "book",
                "springer series",
                "advances in",
                "handbook",
            )
        ):
            return "Livro / Série Editorial"
        if any(
            k in v
            for k in (
                "journal",
                "transactions",
                "magazine",
                "letters",
                "review",
                "revista",
                "cadernos",
                "boletim",
                "acta",
                "annals",
                "communications",
                "access",
                "sensors",
                "plos",
                "nature",
                "science",
                "frontiers",
                "applied sciences",
            )
        ):
            return "Periódico Científico"

        return "Outros / Não classificado"

    registros_tipologia: list[str] = []
    veiculos_por_tipo: dict[str, set[str]] = {}
    via_heuristica = 0

    for _, row in df_comp.iterrows():
        v_raw = str(row[col_veiculo]).strip()
        t_raw = str(row[col_tipo]).strip() if col_tipo else ""
        if not t_raw or t_raw.lower() in {
            "não informado",
            "nao informado",
            "n/a",
            "unknown",
            "-",
        }:
            via_heuristica += 1

        cat = classificar_tipologia(v_raw, t_raw)
        registros_tipologia.append(cat)
        if v_raw:
            v_norm = re.sub(r"\s+", " ", v_raw.lower())
            veiculos_por_tipo.setdefault(cat, set()).add(v_norm)

    serie = pd.Series(registros_tipologia)
    contagem = serie.value_counts()
    total_corpus = max(len(df_comp), 1)

    linhas = []
    for cat, qtd in contagem.items():
        linhas.append(
            {
                "tipologia_documental": cat,
                "obras": int(qtd),
                "participacao_corpus_pct": round((qtd / total_corpus) * 100, 2),
                "veiculos_distintos": len(veiculos_por_tipo.get(cat, set())),
            }
        )

    stats_tipologia: dict[str, float | int] = {
        "total_obras": len(df_comp),
        "classificadas_via_heuristica": via_heuristica,
        "taxa_inferencia_heuristica_pct": round(
            (via_heuristica / total_corpus) * 100, 2
        ),
    }
    return pd.DataFrame(linhas), stats_tipologia


def resumir_distribuicao_categorica(
    df_comp: pd.DataFrame, candidatas: list[str] | tuple[str, ...], top_n: int = 10
) -> pd.DataFrame:
    """Sumariza a distribuição de frequências de uma coluna categórica.

    Args:
        df_comp: DataFrame da base completa (``01_identificacao_completa.csv``).
        candidatas: Nomes candidatos para localizar a coluna categórica.
        top_n: Número máximo de categorias exibidas.

    Returns:
        DataFrame com contagem e participação percentual por categoria.
    """
    col = detectar_coluna(df_comp, candidatas, obrigatoria=False)
    if not col:
        return pd.DataFrame()
    serie = df_comp[col].str.strip().replace("", "Não informado")
    contagem = serie.value_counts().head(top_n).reset_index()
    contagem.columns = [col, "registros"]
    contagem["participacao_pct"] = (
        (contagem["registros"] / max(len(df_comp), 1)) * 100
    ).round(2)
    return contagem


def analisar_idioma_estimado_titulos(
    df_comp: pd.DataFrame,
) -> tuple[pd.DataFrame, dict[str, float | int]]:
    """Estima o idioma dos registros combinando metadado oficial e heurística lexical.

    Prioriza o metadado oficial normalizado (quando presente) e aplica
    pontuação por stopwords e diacríticos exclusivos (EN, PT, ES) sobre o
    título quando o metadado está ausente.

    Args:
        df_comp: DataFrame da base completa (``01_identificacao_completa.csv``).

    Returns:
        Tupla ``(tabela_idiomas, stats_recuperacao_lacunas)``.
    """
    col_titulo = detectar_coluna(
        df_comp, ("titulo", "title", "nome_obra"), obrigatoria=False
    )
    col_idioma = detectar_coluna(
        df_comp, ("idioma", "language"), obrigatoria=False
    )

    if not col_titulo and not col_idioma:
        return pd.DataFrame(), {}

    mapa_iso = {
        "en": "Inglês",
        "eng": "Inglês",
        "english": "Inglês",
        "inglês": "Inglês",
        "ingles": "Inglês",
        "pt": "Português",
        "por": "Português",
        "portuguese": "Português",
        "português": "Português",
        "portugues": "Português",
        "es": "Espanhol",
        "spa": "Espanhol",
        "spanish": "Espanhol",
        "espanhol": "Espanhol",
        "español": "Espanhol",
        "fr": "Francês",
        "fra": "Francês",
        "fre": "Francês",
        "french": "Francês",
        "francês": "Francês",
        "de": "Alemão",
        "deu": "Alemão",
        "ger": "Alemão",
        "german": "Alemão",
        "alemão": "Alemão",
    }

    stop_en = frozenset(
        {
            "the",
            "of",
            "and",
            "in",
            "to",
            "for",
            "with",
            "on",
            "by",
            "from",
            "an",
            "as",
            "at",
            "is",
            "are",
            "using",
            "based",
            "towards",
            "toward",
            "through",
            "between",
            "into",
            "during",
            "approach",
            "study",
            "analysis",
        }
    )
    stop_pt = frozenset(
        {
            "de",
            "da",
            "do",
            "das",
            "dos",
            "em",
            "no",
            "na",
            "nos",
            "nas",
            "um",
            "uma",
            "uns",
            "umas",
            "para",
            "com",
            "por",
            "como",
            "sobre",
            "entre",
            "pelo",
            "pela",
            "pelos",
            "pelas",
            "aos",
            "às",
            "estudo",
            "análise",
            "abordagem",
            "utilizando",
            "baseado",
            "baseada",
        }
    )
    stop_es = frozenset(
        {
            "el",
            "la",
            "los",
            "las",
            "del",
            "al",
            "en",
            "con",
            "por",
            "para",
            "un",
            "una",
            "unos",
            "unas",
            "sobre",
            "entre",
            "desde",
            "hasta",
            "mediante",
            "hacia",
            "según",
            "estudio",
            "análisis",
            "enfoque",
        }
    )

    def inferir_pelo_titulo(titulo: str) -> str:
        t = titulo.strip().lower()
        if not t:
            return "Não identificado"

        tokens = re.findall(r"[a-zà-úñç]+", t)
        if not tokens:
            return "Não identificado"

        score_en = sum(2 for tok in tokens if tok in stop_en)
        score_pt = sum(2 for tok in tokens if tok in stop_pt)
        score_es = sum(2 for tok in tokens if tok in stop_es)

        if re.search(r"[ãõç]", t):
            score_pt += 4
        if re.search(r"[ñ¿¡]", t):
            score_es += 4
        if re.search(r"[áéíóúâêôà]", t):
            score_pt += 1
            score_es += 1

        if not re.search(r"[à-úñç]", t) and score_en >= 2:
            score_en += 1

        scores = {
            "Inglês": score_en,
            "Português": score_pt,
            "Espanhol": score_es,
        }
        melhor_idioma, melhor_pontuacao = max(
            scores.items(), key=lambda x: x[1]
        )

        if melhor_pontuacao < 2:
            return "Não identificado"

        empates = [k for k, v in scores.items() if v == melhor_pontuacao]
        if len(empates) > 1:
            return "Não identificado"

        return melhor_idioma

    cont_total: Counter[str] = Counter()
    cont_metadado: Counter[str] = Counter()
    cont_inferido_titulo: Counter[str] = Counter()

    recuperados_via_titulo = 0
    sem_metadado_oficial = 0

    for _, row in df_comp.iterrows():
        raw_meta = str(row[col_idioma]).strip().lower() if col_idioma else ""
        titulo_txt = str(row[col_titulo]).strip() if col_titulo else ""

        if raw_meta and raw_meta not in {
            "nan",
            "none",
            "null",
            "não informado",
            "nao informado",
            "-",
        }:
            idioma_final = mapa_iso.get(raw_meta, raw_meta.capitalize())
            cont_total[idioma_final] += 1
            cont_metadado[idioma_final] += 1
        else:
            sem_metadado_oficial += 1
            idioma_inf = inferir_pelo_titulo(titulo_txt)
            cont_total[idioma_inf] += 1
            cont_inferido_titulo[idioma_inf] += 1
            if idioma_inf != "Não identificado":
                recuperados_via_titulo += 1

    total_corpus = max(len(df_comp), 1)
    linhas = []
    for idioma, qtd in cont_total.most_common():
        qtd_meta = int(cont_metadado[idioma])
        qtd_inf = int(cont_inferido_titulo[idioma])
        linhas.append(
            {
                "idioma_estimado": idioma,
                "registros_totais": int(qtd),
                "participacao_corpus_pct": round((qtd / total_corpus) * 100, 2),
                "via_metadado_oficial": qtd_meta,
                "inferido_pelo_titulo": qtd_inf,
            }
        )

    stats_idioma_titulo: dict[str, float | int] = {
        "sem_metadado_oficial": sem_metadado_oficial,
        "recuperados_via_titulo": recuperados_via_titulo,
        "taxa_recuperacao_lacunas_pct": round(
            (recuperados_via_titulo / max(sem_metadado_oficial, 1)) * 100, 2
        ),
    }
    return pd.DataFrame(linhas), stats_idioma_titulo


def extrair_top_palavras_chave(
    df_comp: pd.DataFrame, top_n: int = 20
) -> pd.DataFrame:
    """Contabiliza os descritores/palavras-chave mais frequentes na base completa.

    Args:
        df_comp: DataFrame da base completa (``01_identificacao_completa.csv``).
        top_n: Número máximo de termos no ranking resultante.

    Returns:
        DataFrame com colunas ``termo`` e ``frequencia``.
    """
    col_kw = detectar_coluna(
        df_comp,
        ("palavras_chave", "keywords", "descritores"),
        obrigatoria=False,
    )
    if not col_kw:
        return pd.DataFrame(columns=["termo", "frequencia"])

    contador: Counter[str] = Counter()
    for bruto in df_comp[col_kw]:
        if not bruto.strip():
            continue
        for item in re.split(r"[;|,]", bruto):
            termo = re.sub(r"\s+", " ", item.strip().lower())
            if len(termo) > 2:
                contador[termo] += 1

    return pd.DataFrame(
        contador.most_common(top_n), columns=["termo", "frequencia"]
    )


def auditar_deduplicacao_log(df_dedup: pd.DataFrame) -> pd.DataFrame:
    """Sumariza os critérios/regras de remoção registrados no log de deduplicação.

    Args:
        df_dedup: DataFrame lido de ``logs/01_deduplicacao_log.csv``.

    Returns:
        DataFrame com ocorrências e participação percentual por critério.
    """
    if df_dedup.empty:
        return pd.DataFrame()
    col_motivo = detectar_coluna(
        df_dedup,
        ("criterio", "motivo", "metodo", "regra", "tipo_duplicata"),
        obrigatoria=False,
    )
    if not col_motivo:
        return pd.DataFrame()
    resumo = (
        df_dedup[col_motivo]
        .str.strip()
        .replace("", "Não especificado")
        .value_counts()
        .reset_index()
    )
    resumo.columns = ["criterio_deduplicacao", "ocorrencias"]
    resumo["participacao_pct"] = (
        (resumo["ocorrencias"] / max(len(df_dedup), 1)) * 100
    ).round(2)
    return resumo


def plotar_tipologia_por_veiculo(df_tipologia: pd.DataFrame) -> None:
    """Gera gráfico de barras horizontais da tipologia documental por veículo.

    Args:
        df_tipologia: DataFrame produzido por ``analisar_tipologia_por_veiculo``.
    """
    if df_tipologia.empty:
        return

    df_plot = df_tipologia.sort_values("obras", ascending=True)
    fig, ax = plt.subplots(figsize=(8.8, max(3.8, len(df_plot) * 0.6)))

    bars = ax.barh(
        df_plot["tipologia_documental"],
        df_plot["obras"],
        color="#2E75B6",
        height=0.55,
    )
    ax.set_xlabel("Quantidade de Obras na Base Completa")
    ax.set_title("Tipologia Documental Estimada por Veículo de Publicação")
    ax.grid(axis="x", linestyle="--", alpha=0.4)

    for bar, (_, row) in zip(bars, df_plot.iterrows()):
        w = bar.get_width()
        ax.text(
            w + 0.5,
            bar.get_y() + bar.get_height() / 2,
            f"{int(w)} ({row['participacao_corpus_pct']}% | {int(row['veiculos_distintos'])} veículos)",
            va="center",
            fontsize=8.2,
        )

    ax.set_xlim(0, max(df_plot["obras"].max(), 1) * 1.32)
    plt.tight_layout()
    plt.savefig(FIG_DIR / "01_tipologia_por_veiculo.png")
    plt.close(fig)


def plotar_diagnostico_qualidade_metadados(df_diag: pd.DataFrame) -> None:
    """Gera gráfico horizontal do diagnóstico de qualidade por severidade.

    Args:
        df_diag: DataFrame produzido por
            ``analisar_diagnostico_qualidade_metadados``.
    """
    if df_diag.empty:
        return

    df_plot = df_diag.sort_values("registros_afetados", ascending=True)
    fig, ax = plt.subplots(figsize=(9.5, max(4.4, len(df_plot) * 0.48)))

    mapa_cores = {"Alta": "#C0392B", "Média": "#E67E22", "Baixa": "#2874A6"}
    cores = [mapa_cores.get(sev, "#7F8C8D") for sev in df_plot["severidade"]]

    bars = ax.barh(
        df_plot["indicador_qualidade"],
        df_plot["registros_afetados"],
        color=cores,
        height=0.58,
    )
    ax.set_xlabel("Quantidade de Registros Afetados na Base Completa")
    ax.set_title("Diagnóstico de Qualidade dos Metadados (Base Completa)")
    ax.grid(axis="x", linestyle="--", alpha=0.4)

    for bar, (_, row) in zip(bars, df_plot.iterrows()):
        w = bar.get_width()
        ax.text(
            w + 0.5,
            bar.get_y() + bar.get_height() / 2,
            f"{int(w)} ({row['participacao_corpus_pct']}%)",
            va="center",
            fontsize=8.2,
        )

    handles = [
        Patch(facecolor="#C0392B", label="Severidade Alta"),
        Patch(facecolor="#E67E22", label="Severidade Média"),
        Patch(facecolor="#2874A6", label="Severidade Baixa"),
    ]
    ax.legend(handles=handles, frameon=False, loc="lower right")

    ax.set_xlim(0, max(df_plot["registros_afetados"].max(), 1) * 1.24)
    plt.tight_layout()
    plt.savefig(FIG_DIR / "01_diagnostico_qualidade_metadados.png")
    plt.close(fig)


def plotar_perfil_coautoria(df_coautoria: pd.DataFrame) -> None:
    """Gera gráfico horizontal das configurações de tamanho de equipe autoral.

    Args:
        df_coautoria: DataFrame produzido por ``analisar_perfil_coautoria``.
    """
    if df_coautoria.empty:
        return

    df_plot = df_coautoria.iloc[::-1]
    fig, ax = plt.subplots(figsize=(8.6, 3.8))

    cores = ["#2F5597", "#2E75B6", "#1F4E78"]
    bars = ax.barh(
        df_plot["configuracao_autoria"],
        df_plot["obras"],
        color=cores[: len(df_plot)],
        height=0.52,
    )
    ax.set_xlabel("Número de Obras na Base Completa")
    ax.set_title("Perfil de Coautoria e Tamanho das Equipes (Família 01)")
    ax.grid(axis="x", linestyle="--", alpha=0.4)

    for bar, (_, row) in zip(bars, df_plot.iterrows()):
        w = bar.get_width()
        ax.text(
            w + 0.5,
            bar.get_y() + bar.get_height() / 2,
            f"{int(w)} ({row['participacao_obras_validas_pct']}%)",
            va="center",
            fontsize=8.5,
        )

    ax.set_xlim(0, max(df_plot["obras"].max(), 1) * 1.24)
    plt.tight_layout()
    plt.savefig(FIG_DIR / "01_perfil_coautoria.png")
    plt.close(fig)


def plotar_idioma_estimado_titulos(df_idioma_est: pd.DataFrame) -> None:
    """Gera gráfico empilhado de idiomas (metadado oficial vs. inferido).

    Args:
        df_idioma_est: DataFrame produzido por
            ``analisar_idioma_estimado_titulos``.
    """
    if df_idioma_est.empty:
        return

    df_plot = df_idioma_est.sort_values("registros_totais", ascending=True)
    fig, ax = plt.subplots(figsize=(8.8, max(3.8, len(df_plot) * 0.65)))

    y = list(range(len(df_plot)))
    ax.barh(
        y,
        df_plot["via_metadado_oficial"],
        color="#1F4E78",
        height=0.55,
        label="Via Metadado Oficial",
    )
    ax.barh(
        y,
        df_plot["inferido_pelo_titulo"],
        left=df_plot["via_metadado_oficial"],
        color="#2E8B57",
        height=0.55,
        label="Inferido pelo Título (Heurística)",
    )

    ax.set_yticks(y)
    ax.set_yticklabels(df_plot["idioma_estimado"])
    ax.set_xlabel("Número de Obras na Base Completa")
    ax.set_title(
        "Distribuição Estimada por Idioma do Título (Metadado + Heurística)"
    )
    ax.legend(frameon=False, loc="lower right")
    ax.grid(axis="x", linestyle="--", alpha=0.4)

    for idx, (_, row) in enumerate(df_plot.iterrows()):
        total_r = int(row["registros_totais"])
        ax.text(
            total_r + 1.0,
            idx,
            f"{total_r} ({row['participacao_corpus_pct']}%)",
            va="center",
            fontsize=8.5,
        )

    ax.set_xlim(0, max(df_plot["registros_totais"].max(), 1) * 1.22)
    plt.tight_layout()
    plt.savefig(FIG_DIR / "01_idioma_estimado_titulos.png")
    plt.close(fig)


def plotar_doi_url_por_base(df_doi_base: pd.DataFrame) -> None:
    """Gera gráfico comparativo de cobertura percentual de DOI e URL por base.

    Args:
        df_doi_base: DataFrame produzido por ``analisar_doi_url_por_base``.
    """
    if df_doi_base.empty:
        return

    df_plot = df_doi_base.sort_values("alcance_total_unicos", ascending=True)
    fig, ax = plt.subplots(figsize=(9.2, max(4.2, len(df_plot) * 0.75)))

    y = list(range(len(df_plot)))
    altura = 0.36

    ax.barh(
        [i + altura / 2 for i in y],
        df_plot["cobertura_doi_pct"],
        height=altura,
        color="#1F4E78",
        label="Cobertura DOI (%)",
    )
    ax.barh(
        [i - altura / 2 for i in y],
        df_plot["cobertura_url_pct"],
        height=altura,
        color="#2E8B57",
        label="Cobertura URL (%)",
    )

    ax.set_yticks(y)
    ax.set_yticklabels(df_plot["nome_base"])
    ax.set_xlabel("Percentual de Obras da Base (%)")
    ax.set_xlim(0, 118)
    ax.set_title(
        "Disponibilidade de DOI e URL por Base de Busca (Base Completa)"
    )
    ax.legend(frameon=False, loc="lower right")
    ax.grid(axis="x", linestyle="--", alpha=0.4)

    for idx, (_, row) in enumerate(df_plot.iterrows()):
        ax.text(
            row["cobertura_doi_pct"] + 1.0,
            idx + altura / 2,
            f"{row['cobertura_doi_pct']}% ({int(row['com_doi'])}/{int(row['alcance_total_unicos'])})",
            va="center",
            fontsize=8.0,
        )
        ax.text(
            row["cobertura_url_pct"] + 1.0,
            idx - altura / 2,
            f"{row['cobertura_url_pct']}% ({int(row['com_url'])}/{int(row['alcance_total_unicos'])})",
            va="center",
            fontsize=8.0,
        )

    plt.tight_layout()
    plt.savefig(FIG_DIR / "01_doi_url_por_base.png")
    plt.close(fig)


def plotar_doi_url_por_string(df_doi_str: pd.DataFrame) -> None:
    """Gera gráfico comparativo de cobertura percentual de DOI e URL por string.

    Args:
        df_doi_str: DataFrame produzido por ``analisar_doi_url_por_string``.
    """
    if df_doi_str.empty:
        return

    df_plot = df_doi_str.sort_values("alcance_total_unicos", ascending=True)
    fig, ax = plt.subplots(figsize=(9.2, max(4.2, len(df_plot) * 0.65)))

    y = list(range(len(df_plot)))
    altura = 0.36

    ax.barh(
        [i + altura / 2 for i in y],
        df_plot["cobertura_doi_pct"],
        height=altura,
        color="#1F4E78",
        label="Cobertura DOI (%)",
    )
    ax.barh(
        [i - altura / 2 for i in y],
        df_plot["cobertura_url_pct"],
        height=altura,
        color="#2E8B57",
        label="Cobertura URL (%)",
    )

    ax.set_yticks(y)
    ax.set_yticklabels(df_plot["id_string"])
    ax.set_xlabel("Percentual de Obras da String (%)")
    ax.set_xlim(0, 118)
    ax.set_title(
        "Disponibilidade de DOI e URL por String de Busca (Base Completa)"
    )
    ax.legend(frameon=False, loc="lower right")
    ax.grid(axis="x", linestyle="--", alpha=0.4)

    for idx, (_, row) in enumerate(df_plot.iterrows()):
        ax.text(
            row["cobertura_doi_pct"] + 1.0,
            idx + altura / 2,
            f"{row['cobertura_doi_pct']}% ({int(row['com_doi'])}/{int(row['alcance_total_unicos'])})",
            va="center",
            fontsize=8.0,
        )
        ax.text(
            row["cobertura_url_pct"] + 1.0,
            idx - altura / 2,
            f"{row['cobertura_url_pct']}% ({int(row['com_url'])}/{int(row['alcance_total_unicos'])})",
            va="center",
            fontsize=8.0,
        )

    plt.tight_layout()
    plt.savefig(FIG_DIR / "01_doi_url_por_string.png")
    plt.close(fig)


def plotar_veiculos_por_base(df_veic_base: pd.DataFrame) -> None:
    """Gera mapa de calor (heatmap) dos Top 15 veículos por base de busca.

    Args:
        df_veic_base: DataFrame produzido por ``analisar_veiculos_por_base``.
    """
    if df_veic_base.empty:
        return

    matriz = (
        df_veic_base.pivot(
            index="veiculo_publicacao",
            columns="nome_base",
            values="alcance_total_unicos",
        )
        .fillna(0)
        .astype(int)
    )

    matriz = matriz.loc[matriz.sum(axis=1).sort_values(ascending=False).index]
    labels_y = [(v[:42] + "...") if len(v) > 45 else v for v in matriz.index]

    fig, ax = plt.subplots(
        figsize=(
            max(8.0, len(matriz.columns) * 1.25),
            max(4.8, len(matriz.index) * 0.45),
        )
    )
    im = ax.imshow(matriz.values, cmap="Blues", aspect="auto")

    ax.set_xticks(range(len(matriz.columns)))
    ax.set_xticklabels(matriz.columns, rotation=30, ha="right")
    ax.set_yticks(range(len(matriz.index)))
    ax.set_yticklabels(labels_y)
    ax.set_xlabel("Base de Busca")
    ax.set_ylabel("Veículo de Publicação (Top 15)")
    ax.set_title("Top 15 Veículos de Publicação × Base de Busca (Alcance)")

    limite_cor = matriz.values.max() * 0.55 if matriz.values.max() > 0 else 0
    for i in range(len(matriz.index)):
        for j in range(len(matriz.columns)):
            val = matriz.values[i, j]
            ax.text(
                j,
                i,
                str(val),
                ha="center",
                va="center",
                color="white" if val > limite_cor else "#111111",
                fontsize=8.2,
                fontweight="bold",
            )

    fig.colorbar(im, ax=ax, label="Obras Únicas (Alcance)")
    plt.tight_layout()
    plt.savefig(FIG_DIR / "01_veiculos_por_base.png")
    plt.close(fig)


def plotar_veiculos_por_string(df_veic_str: pd.DataFrame) -> None:
    """Gera mapa de calor (heatmap) dos Top 15 veículos por string de busca.

    Args:
        df_veic_str: DataFrame produzido por ``analisar_veiculos_por_string``.
    """
    if df_veic_str.empty:
        return

    matriz = (
        df_veic_str.pivot(
            index="veiculo_publicacao",
            columns="id_string",
            values="alcance_total_unicos",
        )
        .fillna(0)
        .astype(int)
    )

    matriz = matriz.loc[matriz.sum(axis=1).sort_values(ascending=False).index]
    labels_y = [(v[:42] + "...") if len(v) > 45 else v for v in matriz.index]

    fig, ax = plt.subplots(
        figsize=(
            max(8.0, len(matriz.columns) * 1.15),
            max(4.8, len(matriz.index) * 0.45),
        )
    )
    im = ax.imshow(matriz.values, cmap="Blues", aspect="auto")

    ax.set_xticks(range(len(matriz.columns)))
    ax.set_xticklabels(matriz.columns, rotation=30, ha="right")
    ax.set_yticks(range(len(matriz.index)))
    ax.set_yticklabels(labels_y)
    ax.set_xlabel("String de Busca")
    ax.set_ylabel("Veículo de Publicação (Top 15)")
    ax.set_title("Top 15 Veículos de Publicação × String de Busca (Alcance)")

    limite_cor = matriz.values.max() * 0.55 if matriz.values.max() > 0 else 0
    for i in range(len(matriz.index)):
        for j in range(len(matriz.columns)):
            val = matriz.values[i, j]
            ax.text(
                j,
                i,
                str(val),
                ha="center",
                va="center",
                color="white" if val > limite_cor else "#111111",
                fontsize=8.2,
                fontweight="bold",
            )

    fig.colorbar(im, ax=ax, label="Obras Únicas (Alcance)")
    plt.tight_layout()
    plt.savefig(FIG_DIR / "01_veiculos_por_string.png")
    plt.close(fig)


def plotar_anos_por_base(df_ano_base: pd.DataFrame) -> None:
    """Gera mapa de calor da distribuição anual por base de busca.

    Args:
        df_ano_base: DataFrame produzido por ``analisar_anos_por_base``.
    """
    if df_ano_base.empty:
        return

    matriz = (
        df_ano_base.pivot(
            index="ano", columns="nome_base", values="alcance_total_unicos"
        )
        .fillna(0)
        .astype(int)
    )

    fig, ax = plt.subplots(
        figsize=(
            max(7.5, len(matriz.columns) * 1.25),
            max(4.4, len(matriz.index) * 0.55),
        )
    )
    im = ax.imshow(matriz.values, cmap="Blues", aspect="auto")

    ax.set_xticks(range(len(matriz.columns)))
    ax.set_xticklabels(matriz.columns, rotation=30, ha="right")
    ax.set_yticks(range(len(matriz.index)))
    ax.set_yticklabels(matriz.index.astype(str))
    ax.set_xlabel("Base de Busca")
    ax.set_ylabel("Ano de Publicação")
    ax.set_title("Obras Únicas por Ano de Publicação × Base de Busca (Alcance)")

    limite_cor = matriz.values.max() * 0.55 if matriz.values.max() > 0 else 0
    for i in range(len(matriz.index)):
        for j in range(len(matriz.columns)):
            val = matriz.values[i, j]
            ax.text(
                j,
                i,
                str(val),
                ha="center",
                va="center",
                color="white" if val > limite_cor else "#111111",
                fontsize=8.5,
                fontweight="bold",
            )

    fig.colorbar(im, ax=ax, label="Obras Únicas (Alcance)")
    plt.tight_layout()
    plt.savefig(FIG_DIR / "01_anos_por_base.png")
    plt.close(fig)


def plotar_anos_por_string(df_ano_str: pd.DataFrame) -> None:
    """Gera mapa de calor da distribuição anual por string de busca.

    Args:
        df_ano_str: DataFrame produzido por ``analisar_anos_por_string``.
    """
    if df_ano_str.empty:
        return

    matriz = (
        df_ano_str.pivot(
            index="ano", columns="id_string", values="alcance_total_unicos"
        )
        .fillna(0)
        .astype(int)
    )

    fig, ax = plt.subplots(
        figsize=(
            max(7.5, len(matriz.columns) * 1.15),
            max(4.4, len(matriz.index) * 0.55),
        )
    )
    im = ax.imshow(matriz.values, cmap="Blues", aspect="auto")

    ax.set_xticks(range(len(matriz.columns)))
    ax.set_xticklabels(matriz.columns, rotation=30, ha="right")
    ax.set_yticks(range(len(matriz.index)))
    ax.set_yticklabels(matriz.index.astype(str))
    ax.set_xlabel("String de Busca")
    ax.set_ylabel("Ano de Publicação")
    ax.set_title(
        "Obras Únicas por Ano de Publicação × String de Busca (Alcance)"
    )

    limite_cor = matriz.values.max() * 0.55 if matriz.values.max() > 0 else 0
    for i in range(len(matriz.index)):
        for j in range(len(matriz.columns)):
            val = matriz.values[i, j]
            ax.text(
                j,
                i,
                str(val),
                ha="center",
                va="center",
                color="white" if val > limite_cor else "#111111",
                fontsize=8.5,
                fontweight="bold",
            )

    fig.colorbar(im, ax=ax, label="Obras Únicas (Alcance)")
    plt.tight_layout()
    plt.savefig(FIG_DIR / "01_anos_por_string.png")
    plt.close(fig)


def plotar_palavras_resumos(df_resumos_kw: pd.DataFrame) -> None:
    """Gera gráfico horizontal das 15 palavras mais frequentes nos resumos.

    Args:
        df_resumos_kw: DataFrame produzido por
            ``analisar_frequencia_palavras_resumos``.
    """
    if df_resumos_kw.empty:
        return
    df_top = df_resumos_kw.head(15).iloc[::-1]
    fig, ax = plt.subplots(figsize=(8.8, 5.2))

    bars = ax.barh(
        df_top["palavra_resumo"],
        df_top["obras_presentes"],
        color="#2E8B57",
        height=0.6,
    )
    ax.set_xlabel("Quantidade de Obras com o Termo no Resumo")
    ax.set_title("Top 15 Palavras Mais Frequentes nos Resumos (Família 01)")
    ax.grid(axis="x", linestyle="--", alpha=0.4)

    for bar, (_, row) in zip(bars, df_top.iterrows()):
        w = bar.get_width()
        ax.text(
            w + 0.25,
            bar.get_y() + bar.get_height() / 2,
            f"{int(w)} obras ({row['cobertura_corpus_pct']}%)",
            va="center",
            fontsize=8.2,
        )

    ax.set_xlim(0, max(df_top["obras_presentes"].max(), 1) * 1.24)
    plt.tight_layout()
    plt.savefig(FIG_DIR / "01_top_palavras_resumos.png")
    plt.close(fig)


def plotar_palavras_titulos(df_titulos_kw: pd.DataFrame) -> None:
    """Gera gráfico horizontal das 15 palavras mais frequentes nos títulos.

    Args:
        df_titulos_kw: DataFrame produzido por
            ``analisar_frequencia_palavras_titulos``.
    """
    if df_titulos_kw.empty:
        return
    df_top = df_titulos_kw.head(15).iloc[::-1]
    fig, ax = plt.subplots(figsize=(8.8, 5.2))

    bars = ax.barh(
        df_top["palavra_titulo"],
        df_top["obras_presentes"],
        color="#2E75B6",
        height=0.6,
    )
    ax.set_xlabel("Quantidade de Obras com o Termo no Título")
    ax.set_title("Top 15 Palavras Mais Frequentes nos Títulos (Família 01)")
    ax.grid(axis="x", linestyle="--", alpha=0.4)

    for bar, (_, row) in zip(bars, df_top.iterrows()):
        w = bar.get_width()
        ax.text(
            w + 0.25,
            bar.get_y() + bar.get_height() / 2,
            f"{int(w)} obras ({row['cobertura_corpus_pct']}%)",
            va="center",
            fontsize=8.2,
        )

    ax.set_xlim(0, max(df_top["obras_presentes"].max(), 1) * 1.24)
    plt.tight_layout()
    plt.savefig(FIG_DIR / "01_top_palavras_titulos.png")
    plt.close(fig)


def plotar_strings_por_base(df_str_base: pd.DataFrame) -> None:
    """Gera mapa de calor de alcance cruzando base de busca e string.

    Args:
        df_str_base: DataFrame produzido por ``analisar_strings_por_base``.
    """
    if df_str_base.empty:
        return

    matriz = (
        df_str_base.pivot(
            index="nome_base", columns="id_string", values="alcance_total_unicos"
        )
        .fillna(0)
        .astype(int)
    )

    fig, ax = plt.subplots(
        figsize=(
            max(7.5, len(matriz.columns) * 1.15),
            max(4.2, len(matriz.index) * 0.75),
        )
    )
    im = ax.imshow(matriz.values, cmap="Blues", aspect="auto")

    ax.set_xticks(range(len(matriz.columns)))
    ax.set_xticklabels(matriz.columns, rotation=30, ha="right")
    ax.set_yticks(range(len(matriz.index)))
    ax.set_yticklabels(matriz.index)
    ax.set_title(
        "Obras Únicas Identificadas por String × Base de Busca (Alcance)"
    )

    limite_cor = matriz.values.max() * 0.55 if matriz.values.max() > 0 else 0
    for i in range(len(matriz.index)):
        for j in range(len(matriz.columns)):
            val = matriz.values[i, j]
            ax.text(
                j,
                i,
                str(val),
                ha="center",
                va="center",
                color="white" if val > limite_cor else "#111111",
                fontsize=9,
                fontweight="bold",
            )

    fig.colorbar(im, ax=ax, label="Obras Únicas (Alcance)")
    plt.tight_layout()
    plt.savefig(FIG_DIR / "01_strings_por_base.png")
    plt.close(fig)


def plotar_prisma_bases(df_bases: pd.DataFrame) -> None:
    """Gera gráfico comparativo de registros brutos vs. únicos por base.

    Args:
        df_bases: DataFrame produzido por ``calcular_metricas_bases``.
    """
    df_plot = df_bases.sort_values("registros_brutos", ascending=True)
    fig, ax = plt.subplots(figsize=(9.2, 4.8))

    y = range(len(df_plot))
    ax.barh(
        y,
        df_plot["registros_brutos"],
        color="#B0C4DE",
        label="Registros Brutos Recuperados",
    )
    ax.barh(
        y,
        df_plot["registros_unicos_primarios"],
        color="#1F4E78",
        label="Únicos (Atribuição Primária)",
    )

    ax.set_yticks(list(y))
    ax.set_yticklabels(df_plot["nome_base"])
    ax.set_xlabel("Número de Registros")
    ax.set_title(
        "Família 01 — Recuperação Bruta vs. Registros Únicos por Base de Busca"
    )
    ax.legend(frameon=False, loc="lower right")
    ax.grid(axis="x", linestyle="--", alpha=0.4)

    for idx, (_, row) in enumerate(df_plot.iterrows()):
        ax.text(
            row["registros_brutos"] + 1.5,
            idx,
            f"{row['registros_unicos_primarios']}/{row['registros_brutos']} (alcance: {row['alcance_total_unicos']})",
            va="center",
            fontsize=8.5,
            color="#222222",
        )

    ax.set_xlim(0, max(df_plot["registros_brutos"].max(), 1) * 1.18)
    plt.tight_layout()
    plt.savefig(FIG_DIR / "01_prisma_identificacao_bases.png")
    plt.close(fig)


def plotar_rendimento_strings(df_strings: pd.DataFrame) -> None:
    """Gera gráfico comparativo de rendimento bruto vs. único por string.

    Args:
        df_strings: DataFrame produzido por ``calcular_rendimento_strings``.
    """
    if df_strings.empty:
        return
    df_plot = df_strings.sort_values(
        "registros_unicos_primarios", ascending=True
    )
    fig, ax = plt.subplots(figsize=(9.2, 4.6))

    y = range(len(df_plot))
    ax.barh(y, df_plot["registros_brutos"], color="#D9E1F2", label="Brutos")
    ax.barh(
        y,
        df_plot["registros_unicos_primarios"],
        color="#2F5597",
        label="Únicos (Atribuição Primária)",
    )

    ax.set_yticks(list(y))
    ax.set_yticklabels(df_plot["id_string"])
    ax.set_xlabel("Número de Registros")
    ax.set_title("Rendimento por String de Busca (Brutos vs. Únicos)")
    ax.legend(frameon=False, loc="lower right")
    ax.grid(axis="x", linestyle="--", alpha=0.4)

    for idx, (_, row) in enumerate(df_plot.iterrows()):
        ax.text(
            row["registros_brutos"] + 1.5,
            idx,
            f"{row['registros_unicos_primarios']}/{row['registros_brutos']} ({row['precisao_primaria_pct']}% | alcance: {row['alcance_total_unicos']})",
            va="center",
            fontsize=8.5,
            color="#222222",
        )

    ax.set_xlim(0, max(df_plot["registros_brutos"].max(), 1) * 1.25)
    plt.tight_layout()
    plt.savefig(FIG_DIR / "01_rendimento_strings.png")
    plt.close(fig)


def plotar_evolucao_temporal(df_tempo: pd.DataFrame) -> None:
    """Gera gráfico de colunas verticais da distribuição anual das publicações.

    Args:
        df_tempo: DataFrame produzido por ``analisar_distribuicao_anual``.
    """
    if df_tempo.empty:
        return

    fig, ax = plt.subplots(figsize=(8.8, 4.4))
    bars = ax.bar(
        df_tempo["ano"].astype(str),
        df_tempo["publicacoes"],
        color="#2E75B6",
        width=0.6,
    )
    ax.set_title("Distribuição Anual das Obras na Base Completa (Família 01)")
    ax.set_xlabel("Ano de Publicação")
    ax.set_ylabel("Quantidade de Obras")
    ax.grid(axis="y", linestyle="--", alpha=0.4)

    for bar, (_, row) in zip(bars, df_tempo.iterrows()):
        h = bar.get_height()
        ax.text(
            bar.get_x() + bar.get_width() / 2,
            h + 0.4,
            f"{int(h)}\n({row['participacao_validos_pct']}%)",
            ha="center",
            va="bottom",
            fontsize=8.2,
        )

    ax.set_ylim(0, df_tempo["publicacoes"].max() * 1.22)
    plt.tight_layout()
    plt.savefig(FIG_DIR / "01_evolucao_temporal.png")
    plt.close(fig)


def plotar_completude(df_comp_stats: pd.DataFrame) -> None:
    """Gera gráfico de barras agrupadas comparando completude pré e pós-enriquecimento.

    Args:
        df_comp_stats: DataFrame produzido por ``calcular_completude``.
    """
    if df_comp_stats.empty:
        return
    fig, ax = plt.subplots(figsize=(8.8, 4.5))
    x = range(len(df_comp_stats))
    width = 0.38

    ax.bar(
        [i - width / 2 for i in x],
        df_comp_stats["completude_bruta_pct"],
        width=width,
        color="#A6A6A6",
        label="Base Bruta (01_bruta)",
    )
    ax.bar(
        [i + width / 2 for i in x],
        df_comp_stats["completude_completa_pct"],
        width=width,
        color="#2E8B57",
        label="Base Enriquecida (01_completa)",
    )

    ax.set_xticks(list(x))
    ax.set_xticklabels(df_comp_stats["campo"], rotation=25, ha="right")
    ax.set_ylabel("Preenchimento (%)")
    ax.set_ylim(0, 112)
    ax.set_title("Completude dos Metadados: Pré vs. Pós-Enriquecimento")
    ax.legend(frameon=False, loc="upper right")
    ax.grid(axis="y", linestyle="--", alpha=0.4)

    plt.tight_layout()
    plt.savefig(FIG_DIR / "01_completude_enriquecimento.png")
    plt.close(fig)


def plotar_acesso_aberto(df_oa: pd.DataFrame) -> None:
    """Gera gráfico horizontal de distribuição por status de acesso aberto.

    Args:
        df_oa: DataFrame produzido por ``analisar_acesso_aberto``.
    """
    if df_oa.empty:
        return
    df_plot = df_oa.sort_values("registros", ascending=True)
    fig, ax = plt.subplots(figsize=(8.2, 4.0))

    cores = [
        "#2E8B57"
        if "Aberto" in s
        else ("#C0392B" if "Paywall" in s else "#95A5A6")
        for s in df_plot["status_acesso"]
    ]
    bars = ax.barh(
        df_plot["status_acesso"],
        df_plot["registros"],
        color=cores,
        height=0.55,
    )
    ax.set_xlabel("Quantidade de Registros")
    ax.set_title("Disponibilidade do Texto Completo: Acesso Aberto vs. Paywall")
    ax.grid(axis="x", linestyle="--", alpha=0.4)

    for bar, (_, row) in zip(bars, df_plot.iterrows()):
        w = bar.get_width()
        ax.text(
            w + 1.0,
            bar.get_y() + bar.get_height() / 2,
            f"{int(w)} ({row['participacao_pct']}%)",
            va="center",
            fontsize=8.5,
        )

    ax.set_xlim(0, max(df_plot["registros"].max(), 1) * 1.22)
    plt.tight_layout()
    plt.savefig(FIG_DIR / "01_acesso_aberto.png")
    plt.close(fig)


def plotar_resolucao_links_doi(df_links: pd.DataFrame) -> None:
    """Gera gráfico horizontal de cobertura de DOIs e resolução HTTP de URLs.

    Args:
        df_links: DataFrame produzido por ``analisar_resolucao_links_doi``.
    """
    if df_links.empty:
        return
    df_plot = df_links.iloc[::-1]
    fig, ax = plt.subplots(figsize=(8.8, 4.2))

    bars = ax.barh(
        df_plot["indicador"],
        df_plot["participacao_pct"],
        color="#2874A6",
        height=0.55,
    )
    ax.set_xlabel("Percentual do Corpus (%)")
    ax.set_xlim(0, 115)
    ax.set_title(
        "Auditoria de Identificadores Digitais (DOI) e Resolução de Links"
    )
    ax.grid(axis="x", linestyle="--", alpha=0.4)

    for bar, (_, row) in zip(bars, df_plot.iterrows()):
        w = bar.get_width()
        ax.text(
            w + 1.2,
            bar.get_y() + bar.get_height() / 2,
            f"{row['participacao_pct']}% ({row['registros']})",
            va="center",
            fontsize=8.5,
        )

    plt.tight_layout()
    plt.savefig(FIG_DIR / "01_resolucao_links_doi.png")
    plt.close(fig)


def plotar_veiculos_publicacao(df_veiculos: pd.DataFrame) -> None:
    """Gera gráfico horizontal dos Top 15 veículos de publicação mais frequentes.

    Args:
        df_veiculos: DataFrame produzido por ``analisar_veiculos_publicacao``.
    """
    if df_veiculos.empty:
        return
    df_plot = df_veiculos.head(15).iloc[::-1]
    fig, ax = plt.subplots(figsize=(9.5, 5.4))

    labels = [
        (nome[:52] + "...") if len(nome) > 55 else nome
        for nome in df_plot["veiculo_publicacao"]
    ]
    bars = ax.barh(labels, df_plot["registros"], color="#1F4E78", height=0.6)
    ax.set_xlabel("Número de Estudos Publicados")
    ax.set_title("Top 15 Veículos de Publicação na Base Completa (Família 01)")
    ax.grid(axis="x", linestyle="--", alpha=0.4)

    for bar, (_, row) in zip(bars, df_plot.iterrows()):
        w = bar.get_width()
        ax.text(
            w + 0.25,
            bar.get_y() + bar.get_height() / 2,
            f"{int(w)} ({row['participacao_validos_pct']}%)",
            va="center",
            fontsize=8.2,
        )

    ax.set_xlim(0, max(df_plot["registros"].max(), 1) * 1.22)
    plt.tight_layout()
    plt.savefig(FIG_DIR / "01_top_veiculos_publicacao.png")
    plt.close(fig)


def plotar_autores_recorrentes(df_autores: pd.DataFrame) -> None:
    """Gera gráfico horizontal dos Top 15 autores mais produtivos no corpus.

    Args:
        df_autores: DataFrame produzido por ``analisar_autores_recorrentes``.
    """
    if df_autores.empty:
        return
    df_plot = df_autores.head(15).iloc[::-1]
    fig, ax = plt.subplots(figsize=(9.0, 5.2))

    labels = [
        (nome[:42] + "...") if len(nome) > 45 else nome
        for nome in df_plot["autor"]
    ]
    bars = ax.barh(labels, df_plot["obras"], color="#2F5597", height=0.6)
    ax.set_xlabel("Número de Obras no Corpus")
    ax.set_title("Top 15 Autores Mais Recorrentes na Base Completa (Família 01)")
    ax.grid(axis="x", linestyle="--", alpha=0.4)

    for bar, (_, row) in zip(bars, df_plot.iterrows()):
        w = bar.get_width()
        ax.text(
            w + 0.15,
            bar.get_y() + bar.get_height() / 2,
            f"{int(w)} ({row['participacao_corpus_pct']}%)",
            va="center",
            fontsize=8.3,
        )

    ax.set_xlim(0, max(df_plot["obras"].max(), 1) * 1.22)
    plt.tight_layout()
    plt.savefig(FIG_DIR / "01_top_autores_recorrentes.png")
    plt.close(fig)


def plotar_palavras_chave(df_kw: pd.DataFrame) -> None:
    """Gera gráfico horizontal das 15 palavras-chave/descritores mais frequentes.

    Args:
        df_kw: DataFrame produzido por ``extrair_top_palavras_chave``.
    """
    if df_kw.empty:
        return
    df_top = df_kw.head(15).iloc[::-1]
    fig, ax = plt.subplots(figsize=(8.5, 5.2))
    ax.barh(df_top["termo"], df_top["frequencia"], color="#3B6998")
    ax.set_xlabel("Frequência nas Publicações")
    ax.set_title("Top 15 Palavras-Chave / Descritores (Família 01)")
    ax.grid(axis="x", linestyle="--", alpha=0.4)
    plt.tight_layout()
    plt.savefig(FIG_DIR / "01_top_palavras_chave.png")
    plt.close(fig)


def gerar_relatorio_markdown(
    df_bruta: pd.DataFrame,
    df_comp: pd.DataFrame,
    df_bases: pd.DataFrame,
    df_strings: pd.DataFrame,
    df_dedup_resumo: pd.DataFrame,
    df_completude: pd.DataFrame,
    df_oa: pd.DataFrame,
    df_links: pd.DataFrame,
    df_tempo: pd.DataFrame,
    stats_tempo: dict[str, int],
    df_idiomas: pd.DataFrame,
    df_tipos: pd.DataFrame,
    df_veiculos: pd.DataFrame,
    stats_veiculos: dict[str, float | int],
    df_autores: pd.DataFrame,
    stats_autores: dict[str, float | int],
    df_kw: pd.DataFrame,
    stats_bases: dict[str, float | int],
    stats_strings: dict[str, float | int],
    df_str_base: pd.DataFrame,
    df_titulos_kw: pd.DataFrame,
    df_resumos_kw: pd.DataFrame,
    df_autores_multiplas: pd.DataFrame,
    df_ano_str: pd.DataFrame,
    df_ano_base: pd.DataFrame,
    df_veic_str: pd.DataFrame,
    df_veic_base: pd.DataFrame,
    df_doi_str: pd.DataFrame,
    df_doi_base: pd.DataFrame,
    df_idioma_est: pd.DataFrame,
    stats_idioma_est: dict[str, float | int],
    df_coautoria: pd.DataFrame,
    stats_coautoria: dict[str, float | int],
    df_diag_qualidade: pd.DataFrame,
    stats_diag_qualidade: dict[str, float | int],
    df_tipologia_veiculo: pd.DataFrame,
    stats_tipologia_veiculo: dict[str, float | int],
) -> None:
    """Consolida todas as tabelas e estatísticas em ``report/analise_familia_01.md``.

    Args:
        df_bruta: Base bruta da Família 01.
        df_comp: Base completa deduplicada e enriquecida da Família 01.
        df_bases: Métricas PRISMA por base de busca.
        df_strings: Métricas de rendimento por string de busca.
        df_dedup_resumo: Resumo do log de critérios de deduplicação.
        df_completude: Comparativo de completude pré vs. pós-enriquecimento.
        df_oa: Distribuição por status de acesso aberto.
        df_links: Auditoria de resolução de DOI e URLs.
        df_tempo: Série anual de publicações.
        stats_tempo: Estatísticas agregadas da série temporal.
        df_idiomas: Distribuição categórica do metadado oficial de idioma.
        df_tipos: Distribuição categórica do metadado oficial de tipo.
        df_veiculos: Ranking dos principais veículos de publicação.
        stats_veiculos: Métricas de concentração e dispersão de veículos.
        df_autores: Ranking dos autores mais recorrentes.
        stats_autores: Métricas de produtividade e transitoriedade autoral.
        df_kw: Ranking das palavras-chave mais frequentes.
        stats_bases: Estatísticas de sobreposição multi-base.
        stats_strings: Estatísticas de sobreposição multi-string.
        df_str_base: Cruzamento string × base de busca.
        df_titulos_kw: Frequência lexical nos títulos.
        df_resumos_kw: Frequência lexical nos resumos.
        df_autores_multiplas: Listagem completa de autores com ≥ 2 obras.
        df_ano_str: Cruzamento ano × string de busca.
        df_ano_base: Cruzamento ano × base de busca.
        df_veic_str: Cruzamento veículo × string de busca.
        df_veic_base: Cruzamento veículo × base de busca.
        df_doi_str: Cobertura de DOI e URL por string de busca.
        df_doi_base: Cobertura de DOI e URL por base de busca.
        df_idioma_est: Distribuição híbrida de idioma (metadado + heurística).
        stats_idioma_est: Métricas de recuperação de lacunas de idioma.
        df_coautoria: Distribuição por configuração de tamanho de equipe.
        stats_coautoria: Média, mediana e máximo de autores por obra.
        df_diag_qualidade: Indicadores de qualidade semântica dos metadados.
        stats_diag_qualidade: Resumo de integridade plena do corpus.
        df_tipologia_veiculo: Tipologia documental estimada por veículo.
        stats_tipologia_veiculo: Estatísticas de inferência heurística de tipo.
    """
    total_bruto = len(df_bruta)
    total_unico = len(df_comp)
    total_dup = total_bruto - total_unico
    taxa_dup_global = (total_dup / max(total_bruto, 1)) * 100

    linhas = [
        "# Relatório Analítico — Família 01 (Identificação PRISMA e Qualidade de Metadados)",
        "",
        "## 1. Síntese PRISMA (Etapa de Identificação)",
        f"- **Registros recuperados nas bases de dados (`01_identificacao_bruta.csv`):** {total_bruto}",
        f"- **Registros duplicados removidos:** {total_dup} ({taxa_dup_global:.2f}%)",
        f"- **Registros únicos elegíveis para triagem (`01_identificacao_completa.csv`):** {total_unico}",
        "",
        "### 1.1 Recuperação, Deduplicação e Alcance por Base de Busca",
        f"- **Obras indexadas simultaneamente em múltiplas bases:** {stats_bases['obras_multi_base']} ({stats_bases['taxa_sobreposicao_pct']}% do corpus único)",
        "",
        df_bases.to_markdown(index=False),
        "",
    ]

    if not df_strings.empty:
        linhas.extend(
            [
                "### 1.2 Rendimento e Alcance por String de Busca",
                f"- **Obras recuperadas por múltiplas strings simultaneamente:** {stats_strings['obras_multi_string']} ({stats_strings['taxa_sobreposicao_pct']}% do corpus único)",
                "",
                df_strings.to_markdown(index=False),
                "",
            ]
        )

    if not df_str_base.empty:
        linhas.extend(
            [
                "### 1.3 Strings com Obras Identificadas por Base de Busca",
                df_str_base.to_markdown(index=False),
                "",
            ]
        )

    if not df_dedup_resumo.empty:
        linhas.extend(
            [
                "### 1.4 Critérios de Remoção de Duplicatas (`01_deduplicacao_log.csv`)",
                df_dedup_resumo.to_markdown(index=False),
                "",
            ]
        )

    linhas.extend(
        [
            "## 2. Auditoria de Completude e Acessibilidade (Pré vs. Pós-Enriquecimento)",
            df_completude.to_markdown(index=False),
            "",
        ]
    )

    if not df_oa.empty:
        linhas.extend(
            [
                "### 2.1 Disponibilidade (Acesso Aberto vs. Paywall)",
                df_oa.to_markdown(index=False),
                "",
            ]
        )

    if not df_links.empty:
        linhas.extend(
            [
                "### 2.2 Resolução de DOIs e Acessibilidade HTTP",
                df_links.to_markdown(index=False),
                "",
            ]
        )

    if not df_doi_str.empty:
        linhas.extend(
            [
                "### 2.2.1 Disponibilidade de DOI e URL por String de Busca (Base Completa)",
                df_doi_str.to_markdown(index=False),
                "",
            ]
        )

    if not df_doi_base.empty:
        linhas.extend(
            [
                "### 2.2.2 Disponibilidade de DOI e URL por Base de Busca (Base Completa)",
                df_doi_base.to_markdown(index=False),
                "",
            ]
        )

    if not df_diag_qualidade.empty:
        linhas.extend(
            [
                "### 2.3 Diagnóstico de Qualidade e Integridade dos Metadados (Base Completa)",
                f"- **Obras com metadados essenciais 100% íntegros:** {stats_diag_qualidade['obras_metadados_integros']} ({stats_diag_qualidade['taxa_integridade_plena_pct']}% do corpus)",
                f"- **Obras com pelo menos uma pendência ou anomalia:** {stats_diag_qualidade['obras_com_alguma_pendencia']}",
                "",
                df_diag_qualidade.to_markdown(index=False),
                "",
            ]
        )

    linhas.extend(
        [
            "## 3. Perfil Bibliométrico Descritivo do Corpus Identificado",
            "",
            "### 3.1 Distribuição Anual das Obras (Base Completa)",
        ]
    )

    if not df_tempo.empty:
        linhas.extend(
            [
                f"- **Obras com ano de publicação válido:** {stats_tempo['total_validos']} (sem ano informado/fora do intervalo: {stats_tempo['sem_ano']})",
                f"- **Intervalo temporal identificado:** {int(df_tempo['ano'].min())} a {int(df_tempo['ano'].max())}",
                f"- **Ano de maior produção (pico):** {stats_tempo['ano_pico']} ({stats_tempo['qtd_pico']} obras)",
                "",
                df_tempo.to_markdown(index=False),
                "",
            ]
        )
    else:
        linhas.extend(["_Sem dados temporais válidos._", ""])

    if not df_ano_str.empty:
        linhas.extend(
            [
                "### 3.1.1 Anos de Publicação por String de Busca",
                df_ano_str.to_markdown(index=False),
                "",
            ]
        )

    if not df_ano_base.empty:
        linhas.extend(
            [
                "### 3.1.2 Anos de Publicação por Base de Busca",
                df_ano_base.to_markdown(index=False),
                "",
            ]
        )

    if not df_idiomas.empty:
        linhas.extend(
            [
                "### 3.2 Distribuição por Idioma",
                df_idiomas.to_markdown(index=False),
                "",
            ]
        )

    if not df_idioma_est.empty:
        linhas.extend(
            [
                "### 3.2.1 Distribuição Estimada por Idioma do Título (Base Completa)",
                f"- **Registros sem metadado oficial de idioma:** {stats_idioma_est['sem_metadado_oficial']}",
                f"- **Registros classificados via heurística léxica do título:** {stats_idioma_est['recuperados_via_titulo']} ({stats_idioma_est['taxa_recuperacao_lacunas_pct']}% das lacunas)",
                "",
                df_idioma_est.to_markdown(index=False),
                "",
            ]
        )

    if not df_tipos.empty:
        linhas.extend(
            [
                "### 3.3 Distribuição por Tipo de Documento",
                df_tipos.to_markdown(index=False),
                "",
            ]
        )

    if not df_tipologia_veiculo.empty:
        linhas.extend(
            [
                "### 3.3.1 Tipologia Documental Estimada por Veículo de Publicação (Base Completa)",
                f"- **Registros classificados por inferência léxica do veículo:** {stats_tipologia_veiculo['classificadas_via_heuristica']} ({stats_tipologia_veiculo['taxa_inferencia_heuristica_pct']}% do corpus)",
                "",
                df_tipologia_veiculo.to_markdown(index=False),
                "",
            ]
        )

    if not df_veiculos.empty:
        linhas.extend(
            [
                "### 3.4 Principais Veículos de Publicação e Padrões de Concentração",
                f"- **Registros com veículo identificado:** {stats_veiculos['total_validos']} (sem informação: {stats_veiculos['sem_veiculo']})",
                f"- **Total de veículos distintos:** {stats_veiculos['veiculos_distintos']}",
                f"- **Veículos com apenas 1 registro (dispersão):** {stats_veiculos['veiculos_unicos_1_artigo']} ({stats_veiculos['taxa_dispersao_pct']}% dos veículos)",
                "",
                df_veiculos.to_markdown(index=False),
                "",
                "* **Como interpretar os padrões gerados por essa tabela**",
                "  * **Concentração (`acumulado_validos_pct`):** Mostra rapidamente se os 5 ou 10 primeiros veículos concentram uma parcela relevante do corpus (ex.: >30%) ou se a produção acadêmica está pulverizada entre conferências, repositórios de preprints (arXiv) e periódicos.",
                "  * **Taxa de dispersão (`taxa_dispersao_pct`):** Indica a proporção de veículos que aparecem uma única vez — valores altos (>75%) confirmam que o tema ainda é emergente e multidisciplinar, sem periódicos-âncora consolidados.",
                "",
            ]
        )

    if not df_veic_str.empty:
        linhas.extend(
            [
                "### 3.4.1 Veículos de Publicação por String de Busca (Base Completa)",
                df_veic_str.to_markdown(index=False),
                "",
            ]
        )

    if not df_veic_base.empty:
        linhas.extend(
            [
                "### 3.4.2 Veículos de Publicação por Base de Busca (Base Completa)",
                df_veic_base.to_markdown(index=False),
                "",
            ]
        )

    if not df_autores.empty:
        linhas.extend(
            [
                "### 3.5 Autores Mais Recorrentes (Base Completa)",
                f"- **Obras com autoria identificada:** {stats_autores['obras_com_autor']} (sem autor informado: {stats_autores['sem_autor']})",
                f"- **Total de autores distintos:** {stats_autores['autores_distintos']} (média de {stats_autores['media_autores_obra']} autores/obra)",
                f"- **Autores com múltiplas obras (≥ 2 obras):** {stats_autores['autores_multiplas_obras']}",
                f"- **Autores com apenas 1 obra (índice de transitoriedade):** {stats_autores['autores_1_obra']} ({stats_autores['taxa_transitoriedade_pct']}% dos autores)",
                "",
                df_autores.to_markdown(index=False),
                "",
                "### 3.5.1 Autores com Múltiplas Obras no Conjunto de Dados Completo",
                (
                    df_autores_multiplas.to_markdown(index=False)
                    if not df_autores_multiplas.empty
                    else "_Nenhum autor com 2 ou mais obras identificado na base completa._"
                ),
                "",
            ]
        )

    if not df_coautoria.empty:
        linhas.extend(
            [
                "### 3.5.2 Perfil de Coautoria e Tamanho das Equipes (Base Completa)",
                f"- **Média de autores por obra:** {stats_coautoria['media_autores_obra']}",
                f"- **Mediana de autores por obra:** {stats_coautoria['mediana_autores_obra']}",
                f"- **Número máximo de autores em uma obra:** {stats_coautoria['max_autores_obra']}",
                "",
                df_coautoria.to_markdown(index=False),
                "",
            ]
        )

    linhas.extend(
        [
            "### 3.6 Top 20 Palavras-Chave / Descritores",
            (
                df_kw.to_markdown(index=False)
                if not df_kw.empty
                else "_Sem palavras-chave disponíveis._"
            ),
            "",
            "### 3.7 Frequência de Palavras nos Títulos (Base Completa)",
            (
                df_titulos_kw.to_markdown(index=False)
                if not df_titulos_kw.empty
                else "_Sem títulos disponíveis._"
            ),
            "",
            "### 3.8 Frequência de Palavras nos Resumos (Base Completa)",
            (
                df_resumos_kw.to_markdown(index=False)
                if not df_resumos_kw.empty
                else "_Sem resumos disponíveis._"
            ),
            "",
            "## 4. Artefatos Gerados",
            "- `dados/resumo_01_prisma_bases.csv`",
            "- `dados/resumo_01_rendimento_strings.csv`",
            "- `dados/resumo_01_veiculos_publicacao.csv`",
            "- `dados/resumo_01_distribuicao_anual.csv`",
            "- `dados/resumo_01_autores_recorrentes.csv`",
            "- `dados/resumo_01_strings_por_base.csv`",
            "- `dados/resumo_01_autores_multiplas_obras.csv`",
            "- `figuras/01_strings_por_base.png`",
            "- `dados/resumo_01_palavras_titulos.csv`",
            "- `dados/resumo_01_palavras_resumos.csv`",
            "- `dados/resumo_01_anos_por_string.csv`",
            "- `dados/resumo_01_anos_por_base.csv`",
            "- `dados/resumo_01_veiculos_por_string.csv`",
            "- `dados/resumo_01_veiculos_por_base.csv`",
            "- `dados/resumo_01_doi_url_por_string.csv`",
            "- `dados/resumo_01_doi_url_por_base.csv`",
            "- `dados/resumo_01_idioma_estimado_titulos.csv`",
            "- `dados/resumo_01_perfil_coautoria.csv`",
            "- `dados/resumo_01_diagnostico_qualidade_metadados.csv`",
            "- `dados/resumo_01_tipologia_por_veiculo.csv`",
            "- `figuras/01_tipologia_por_veiculo.png`",
            "- `figuras/01_diagnostico_qualidade_metadados.png`",
            "- `figuras/01_perfil_coautoria.png`",
            "- `figuras/01_idioma_estimado_titulos.png`",
            "- `figuras/01_doi_url_por_base.png`",
            "- `figuras/01_doi_url_por_string.png`",
            "- `figuras/01_veiculos_por_base.png`",
            "- `figuras/01_veiculos_por_string.png`",
            "- `figuras/01_anos_por_base.png`",
            "- `figuras/01_anos_por_string.png`",
            "- `figuras/01_top_palavras_resumos.png`",
            "- `figuras/01_top_palavras_titulos.png`",
            "- `figuras/01_prisma_identificacao_bases.png`",
            "- `figuras/01_rendimento_strings.png`",
            "- `figuras/01_evolucao_temporal.png`",
            "- `figuras/01_completude_enriquecimento.png`",
            "- `figuras/01_acesso_aberto.png`",
            "- `figuras/01_resolucao_links_doi.png`",
            "- `figuras/01_top_veiculos_publicacao.png`",
            "- `figuras/01_top_autores_recorrentes.png`",
            "- `figuras/01_top_palavras_chave.png`",
        ]
    )

    (REPORT_DIR / "analise_familia_01.md").write_text(
        "".join(linhas), encoding="utf-8"
    )


def main() -> None:
    """Executa o fluxo completo de análise, exportação de CSVs, figuras e relatório."""
    dados = carregar_dados()

    df_bases, stats_bases = calcular_metricas_bases(dados)
    df_strings, stats_strings = calcular_rendimento_strings(dados)
    df_dedup_resumo = auditar_deduplicacao_log(dados["dedup"])
    df_completude = calcular_completude(dados["bruta"], dados["completa"])
    df_oa = analisar_acesso_aberto(dados["completa"])
    df_links = analisar_resolucao_links_doi(dados["completa"])
    df_idiomas = resumir_distribuicao_categorica(
        dados["completa"], ("idioma", "language"), top_n=10
    )
    df_tipos = resumir_distribuicao_categorica(
        dados["completa"], ("tipo_documento", "tipo", "type"), top_n=10
    )
    df_veiculos, stats_veiculos = analisar_veiculos_publicacao(
        dados["completa"], top_n=15
    )
    df_tempo, stats_tempo = analisar_distribuicao_anual(dados["completa"])
    df_autores, df_autores_multiplas, stats_autores = (
        analisar_autores_recorrentes(dados["completa"], top_n=15)
    )
    df_kw = extrair_top_palavras_chave(dados["completa"], top_n=20)
    df_str_base = analisar_strings_por_base(dados)
    df_titulos_kw = analisar_frequencia_palavras_titulos(
        dados["completa"], top_n=20
    )
    df_resumos_kw = analisar_frequencia_palavras_resumos(
        dados["completa"], top_n=20
    )
    df_ano_str = analisar_anos_por_string(dados)
    df_ano_base = analisar_anos_por_base(dados)
    df_veic_str = analisar_veiculos_por_string(dados, top_n_veiculos=15)
    df_veic_base = analisar_veiculos_por_base(dados, top_n_veiculos=15)
    df_doi_str = analisar_doi_url_por_string(dados)
    df_doi_base = analisar_doi_url_por_base(dados)
    df_idioma_est, stats_idioma_est = analisar_idioma_estimado_titulos(
        dados["completa"]
    )
    df_coautoria, stats_coautoria = analisar_perfil_coautoria(
        dados["completa"]
    )
    df_diag_qualidade, stats_diag_qualidade = (
        analisar_diagnostico_qualidade_metadados(dados)
    )
    df_tipologia_veiculo, stats_tipologia_veiculo = (
        analisar_tipologia_por_veiculo(dados["completa"])
    )

    df_bases.to_csv(DATA_DIR / "resumo_01_prisma_bases.csv", index=False)
    if not df_strings.empty:
        df_strings.to_csv(
            DATA_DIR / "resumo_01_rendimento_strings.csv", index=False
        )
    if not df_veiculos.empty:
        df_veiculos.to_csv(
            DATA_DIR / "resumo_01_veiculos_publicacao.csv", index=False
        )
    if not df_tempo.empty:
        df_tempo.to_csv(
            DATA_DIR / "resumo_01_distribuicao_anual.csv", index=False
        )
    if not df_autores.empty:
        df_autores.to_csv(
            DATA_DIR / "resumo_01_autores_recorrentes.csv", index=False
        )
    if not df_autores_multiplas.empty:
        df_autores_multiplas.to_csv(
            DATA_DIR / "resumo_01_autores_multiplas_obras.csv", index=False
        )
    if not df_str_base.empty:
        df_str_base.to_csv(
            DATA_DIR / "resumo_01_strings_por_base.csv", index=False
        )
    if not df_titulos_kw.empty:
        df_titulos_kw.to_csv(
            DATA_DIR / "resumo_01_palavras_titulos.csv", index=False
        )
    if not df_resumos_kw.empty:
        df_resumos_kw.to_csv(
            DATA_DIR / "resumo_01_palavras_resumos.csv", index=False
        )
    if not df_ano_str.empty:
        df_ano_str.to_csv(
            DATA_DIR / "resumo_01_anos_por_string.csv", index=False
        )
    if not df_ano_base.empty:
        df_ano_base.to_csv(
            DATA_DIR / "resumo_01_anos_por_base.csv", index=False
        )
    if not df_veic_str.empty:
        df_veic_str.to_csv(
            DATA_DIR / "resumo_01_veiculos_por_string.csv", index=False
        )
    if not df_veic_base.empty:
        df_veic_base.to_csv(
            DATA_DIR / "resumo_01_veiculos_por_base.csv", index=False
        )
    if not df_doi_str.empty:
        df_doi_str.to_csv(
            DATA_DIR / "resumo_01_doi_url_por_string.csv", index=False
        )
    if not df_doi_base.empty:
        df_doi_base.to_csv(
            DATA_DIR / "resumo_01_doi_url_por_base.csv", index=False
        )
    if not df_idioma_est.empty:
        df_idioma_est.to_csv(
            DATA_DIR / "resumo_01_idioma_estimado_titulos.csv", index=False
        )
    if not df_coautoria.empty:
        df_coautoria.to_csv(
            DATA_DIR / "resumo_01_perfil_coautoria.csv", index=False
        )
    if not df_diag_qualidade.empty:
        df_diag_qualidade.to_csv(
            DATA_DIR / "resumo_01_diagnostico_qualidade_metadados.csv",
            index=False,
        )
    if not df_tipologia_veiculo.empty:
        df_tipologia_veiculo.to_csv(
            DATA_DIR / "resumo_01_tipologia_por_veiculo.csv", index=False
        )

    plotar_prisma_bases(df_bases)
    plotar_rendimento_strings(df_strings)
    plotar_evolucao_temporal(df_tempo)
    plotar_completude(df_completude)
    plotar_acesso_aberto(df_oa)
    plotar_resolucao_links_doi(df_links)
    plotar_veiculos_publicacao(df_veiculos)
    plotar_autores_recorrentes(df_autores)
    plotar_palavras_chave(df_kw)
    plotar_strings_por_base(df_str_base)
    plotar_palavras_titulos(df_titulos_kw)
    plotar_palavras_resumos(df_resumos_kw)
    plotar_anos_por_string(df_ano_str)
    plotar_anos_por_base(df_ano_base)
    plotar_veiculos_por_string(df_veic_str)
    plotar_veiculos_por_base(df_veic_base)
    plotar_doi_url_por_string(df_doi_str)
    plotar_doi_url_por_base(df_doi_base)
    plotar_idioma_estimado_titulos(df_idioma_est)
    plotar_perfil_coautoria(df_coautoria)
    plotar_diagnostico_qualidade_metadados(df_diag_qualidade)
    plotar_tipologia_por_veiculo(df_tipologia_veiculo)

    gerar_relatorio_markdown(
        df_bruta=dados["bruta"],
        df_comp=dados["completa"],
        df_bases=df_bases,
        df_strings=df_strings,
        df_dedup_resumo=df_dedup_resumo,
        df_completude=df_completude,
        df_oa=df_oa,
        df_links=df_links,
        df_tempo=df_tempo,
        stats_tempo=stats_tempo,
        df_idiomas=df_idiomas,
        df_tipos=df_tipos,
        df_veiculos=df_veiculos,
        stats_veiculos=stats_veiculos,
        df_kw=df_kw,
        stats_bases=stats_bases,
        stats_strings=stats_strings,
        df_str_base=df_str_base,
        df_titulos_kw=df_titulos_kw,
        df_resumos_kw=df_resumos_kw,
        df_autores=df_autores,
        df_autores_multiplas=df_autores_multiplas,
        stats_autores=stats_autores,
        df_ano_str=df_ano_str,
        df_ano_base=df_ano_base,
        df_veic_str=df_veic_str,
        df_veic_base=df_veic_base,
        df_doi_str=df_doi_str,
        df_doi_base=df_doi_base,
        df_idioma_est=df_idioma_est,
        stats_idioma_est=stats_idioma_est,
        df_coautoria=df_coautoria,
        stats_coautoria=stats_coautoria,
        df_diag_qualidade=df_diag_qualidade,
        stats_diag_qualidade=stats_diag_qualidade,
        df_tipologia_veiculo=df_tipologia_veiculo,
        stats_tipologia_veiculo=stats_tipologia_veiculo,
    )
    print("Análise da Família 01 concluída: report/analise_familia_01.md")


if __name__ == "__main__":
    main()
