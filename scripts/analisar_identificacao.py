#!/usr/bin/env python3
"""Análise PRISMA, auditoria de qualidade e perfil bibliométrico da Família 01.

Este módulo consolida os resultados da etapa de Identificação da Revisão
Sistemática da Literatura (protocolo PRISMA), executando métricas de
recuperação, deduplicação, alcance por base e string, completude
pós-enriquecimento, cobertura de DOI/URL, diagnóstico de qualidade dos
metadados, tipologia documental, perfil de coautoria, séries temporais,
frequência lexical em títulos/resumos/descritores e geração de tabelas CSV,
figuras PNG e relatório Markdown em ``report/analise_familia_01.md``.

Implementa o contrato padrão ``EtapaPipeline`` (``executar(config, dry_run) ->
ResultadoEtapa``) e o sistema unificado de logging (``obter_logger``),
emitindo métricas estruturadas, alertas não-bloqueantes (código 2), erros
bloqueantes (código 1) e suporte completo a execução simulada (``--dry-run``)
e saída JSON (``--json``).
"""

from __future__ import annotations

import argparse
from collections import Counter
import logging
from pathlib import Path
import re
import sys

from matplotlib.patches import Patch
import matplotlib.pyplot as plt
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from base import (
    ARQUIVO_DEDUP_LOG_PADRAO,
    ARQUIVO_IDENTIFICACAO_BRUTA_PADRAO,
    ARQUIVO_IDENTIFICACAO_COMPLETA_PADRAO,
    CONFIG,
    DIRETORIO_RAIZ,
    PASTA_DADOS,
    PASTA_FIGURAS,
    PASTA_LOGS,
    PASTA_REPORT,
    SENTINELAS_NULAS,
    STOPWORDS_TRILINGUES,
    VEICULOS_GENERICOS,
    CodigoRetorno,
    ConfigGlobal,
    ResultadoEtapa,
    detectar_idioma_predominante,
    executar_cli_etapa,
    extrair_doi_puro,
    limpar_texto_bibliografico,
    obter_logger,
    registrar_separador_etapa,
    remover_acentos,
    resolver_recurso_datapackage,
    salvar_csv_atomico,
    salvar_texto_atomico,
)

plt.rcParams.update(
    {
        "font.sans-serif": "DejaVu Sans",
        "axes.edgecolor": "#CCCCCC",
        "axes.linewidth": 0.8,
        "figure.dpi": 300,
    }
)

ANO_MINIMO_PADRAO: int = 2000
ANO_MAXIMO_PADRAO: int = 2026

STOPWORDS_TITULOS: frozenset[str] = STOPWORDS_TRILINGUES | frozenset(
    {
        "from", "that", "this", "are", "was", "were", "been", "have", "has",
        "had", "not", "what", "when", "who", "which", "their", "them", "these",
        "those", "into", "over", "under", "between", "through", "during",
        "before", "after", "above", "below", "using", "used", "based",
        "approach", "approaches", "studies", "review", "systematic",
        "literature", "survey", "towards", "toward", "new", "novel", "can",
        "how", "why", "its", "via", "per", "among", "within", "without",
        "após", "antes", "através", "estudos", "análise", "revisão",
        "sistemática", "utilizando", "baseado", "baseada", "novos", "novas",
        "novo", "nova", "são", "foi", "desde", "hasta", "mediante", "análisis",
        "revisión", "sao", "tem", "têm", "temos", "partir", "a-partir", "ser",
        "estar", "ter", "haver", "fazer"
    }
)

STOPWORDS_RESUMOS: frozenset[str] = STOPWORDS_TITULOS | frozenset(
    {
        "work", "results", "result", "findings", "method", "methods",
        "methodology", "proposed", "propose", "proposes", "present",
        "presents", "presented", "show", "shows", "showed", "shown",
        "demonstrate", "demonstrates", "demonstrated", "evaluate", "evaluated",
        "evaluation", "also", "such", "well", "however", "therefore", "thus",
        "furthermore", "moreover", "although", "while", "whereas", "both",
        "each", "other", "than", "more", "most", "some", "many", "several",
        "different", "various", "existing", "current", "recent", "future",
        "main", "key", "important", "significant", "significantly", "high",
        "low", "better", "best", "first", "second", "third", "one", "two",
        "three", "provide", "provides", "provided", "allow", "allows",
        "enable", "enables", "improve", "improves", "improved", "performance",
        "effect", "effects", "impact", "cases", "problem", "problems",
        "challenge", "challenges", "solution", "solutions", "application",
        "applications", "field", "area", "domain", "context", "level",
        "number", "set", "type", "types", "form", "part", "way", "order",
        "time", "year", "years", "due", "made", "make", "could", "would",
        "should", "may", "might", "must", "will",
        "trabalho", "resultados", "resultado", "método", "métodos",
        "metodologia", "proposto", "proposta", "apresenta", "apresentam",
        "apresentado", "mostra", "mostram", "demonstra", "demonstram",
        "avalia", "avaliação", "avaliados", "também", "assim", "portanto",
        "contudo", "entretanto", "além", "disso", "embora", "enquanto",
        "ambos", "cada", "diferentes", "diversos", "diversas", "principais",
        "principal", "importante", "importantes", "desempenho", "impacto",
        "casos", "problema", "problemas", "desafio", "desafios", "solução",
        "soluções", "aplicação", "aplicações", "área", "contexto", "nível",
        "número", "forma", "parte", "modo", "tempo", "ano", "anos", "pode",
        "podem", "poderia", "deve", "devem", "objetivo", "conclusão",
        "artículo", "trabajo", "investigación", "método", "métodos",
        "metodología", "propuesto", "propuesta", "presenta", "muestra",
        "evaluación", "también", "además", "embargo", "diferentes", "tem",
        "sao", "são", "partir", "a-partir", "ser", "estar", "ter", "haver", "fazer",
        "têm", "temos", "era", "eram", "foram", "puede", "pueden", "tiene", "tienen",
        "son", "diversos", "objetivo",
    }
)

NOMES_BASES_GENERICOS: frozenset[str] = (
    frozenset(item.strip().lower() for item in VEICULOS_GENERICOS)
    | frozenset(item.strip().lower() for item in SENTINELAS_NULAS)
    | frozenset(
        {
            "ieee", "ieee xplore", "acm", "acm digital library", "scopus",
            "web of science", "wos", "sciencedirect", "springer",
            "springerlink", "wiley", "pubmed", "eric", "scholar", "arxiv",
            "semantic scholar", "openalex", "crossref", "sem veículo",
            "sem veiculo",
        }
    )
)

_COLUNAS_VEICULO_CANDIDATAS: tuple[str, ...] = (
    "periodico",
    "veiculo",
    "veiculo_publicacao",
    "journal",
    "fonte_publicacao",
    "evento",
    "publisher",
    "revista",
)

_SENTINELAS_NORM: frozenset[str] = frozenset(
    str(item).strip().lower() for item in SENTINELAS_NULAS
)


def _normalizar_rotulo_minusculo(valor: object) -> str:
    """Normaliza acentos, espaços múltiplos e caixa baixa para comparação.

    Args:
        valor: Valor bruto a ser higienizado e normalizado.

    Returns:
        String normalizada sem acentos, em minúsculas e sem espaços extras.
    """
    limpo = limpar_texto_bibliografico(valor)
    sem_acento = remover_acentos(limpo).lower()
    return re.sub(r"\s+", " ", sem_acento).strip()


def resolver_caminhos(
    overrides: dict[str, Path] | None = None,
) -> dict[str, Path]:
    """Resolve os caminhos dos artefatos de entrada via ``datapackage.json``.

    Args:
        overrides: Dicionário opcional de caminhos alternativos por chave lógica.

    Returns:
        Mapeamento de nomes lógicos para objetos ``Path`` resolvidos.
    """
    dedup_log_padrao = (
        PASTA_LOGS / "01_deduplicacao_log.csv"
        if (PASTA_LOGS / "01_deduplicacao_log.csv").exists()
        else ARQUIVO_DEDUP_LOG_PADRAO
    )
    caminhos = {
        "bases": resolver_recurso_datapackage(
            "00_base_busca", PASTA_DADOS / "00_base_busca.csv"
        ),
        "strings": resolver_recurso_datapackage(
            "00_string_busca", PASTA_DADOS / "00_string_busca.csv"
        ),
        "bruta": resolver_recurso_datapackage(
            "01_identificacao_bruta", ARQUIVO_IDENTIFICACAO_BRUTA_PADRAO
        ),
        "completa": resolver_recurso_datapackage(
            "01_identificacao_completa", ARQUIVO_IDENTIFICACAO_COMPLETA_PADRAO
        ),
        "dedup": resolver_recurso_datapackage(
            "01_deduplicacao_log", dedup_log_padrao
        ),
    }
    if overrides:
        caminhos.update(overrides)
    return caminhos


def carregar_dados(
    logger: logging.Logger | None = None,
    caminhos_override: dict[str, Path] | None = None,
) -> dict[str, pd.DataFrame]:
    """Carrega em memória os DataFrames obrigatórios e opcionais da Família 01.

    Args:
        logger: Instância de logger opcional para registros de depuração.
        caminhos_override: Sobrescrita opcional de caminhos de arquivos de entrada.

    Returns:
        Dicionário contendo ``DataFrame``s carregados para cada artefato.

    Raises:
        FileNotFoundError: Se algum artefato obrigatório não existir em disco.
    """
    log = logger or obter_logger("analisar_identificacao", familia="01")
    caminhos = resolver_caminhos(caminhos_override)
    dados: dict[str, pd.DataFrame] = {}

    for chave in ("bases", "strings", "bruta", "completa"):
        caminho = caminhos[chave]
        if not caminho.exists():
            raise FileNotFoundError(f"Arquivo obrigatório ausente: {caminho}")
        dados[chave] = pd.read_csv(
            caminho, dtype=str, keep_default_na=False
        ).fillna("")
        log.debug(
            "Artefato '%s' carregado de '%s' (%d linha(s)).",
            chave,
            caminho,
            len(dados[chave]),
        )

    if caminhos["dedup"].exists():
        dados["dedup"] = pd.read_csv(
            caminhos["dedup"], dtype=str, keep_default_na=False
        ).fillna("")
    else:
        dados["dedup"] = pd.DataFrame()

    return dados


def detectar_coluna(
    df: pd.DataFrame,
    candidatas: list[str] | tuple[str, ...],
    obrigatoria: bool = True,
) -> str | None:
    """Identifica o primeiro nome de coluna existente entre candidatos possíveis.

    Args:
        df: ``DataFrame`` inspecionado.
        candidatas: Sequência ordenada de nomes de colunas candidatos.
        obrigatoria: Se ``True``, lança ``KeyError`` quando nenhuma coluna existe.

    Returns:
        Nome da primeira coluna encontrada ou ``None`` quando não obrigatória.

    Raises:
        KeyError: Se ``obrigatoria`` for ``True`` e nenhuma candidata estiver no
            ``DataFrame``.
    """
    for col in candidatas:
        if col in df.columns:
            return col
    if obrigatoria:
        raise KeyError(
            f"Nenhuma das colunas {candidatas} foi encontrada em {list(df.columns)}"
        )
    return None


def _extrair_series_doi_url(
    df: pd.DataFrame,
) -> tuple[pd.Series, pd.Series, bool, bool]:
    """Extrai máscaras booleanas de DOI e URL de colunas separadas ou unificadas.

    Args:
        df: ``DataFrame`` de registros bibliográficos.

    Returns:
        Tupla ``(serie_tem_doi, serie_tem_url, suporta_doi, suporta_url)``.
    """
    tem_col_doi = "doi" in df.columns
    tem_col_url = "url" in df.columns
    tem_col_unificada = "doi_ou_url" in df.columns

    # Reaproveita extrair_doi_puro de base/ para identificar DOIs em qualquer formato.
    if tem_col_doi:
        s_doi = df["doi"].apply(lambda v: bool(extrair_doi_puro(v)))
    elif tem_col_unificada:
        s_doi = df["doi_ou_url"].apply(lambda v: bool(extrair_doi_puro(v)))
    else:
        s_doi = pd.Series(False, index=df.index)

    if tem_col_url:
        s_url = df["url"].astype(str).str.strip().ne("")
    elif tem_col_unificada:
        s_url = (
            df["doi_ou_url"]
            .astype(str)
            .str.strip()
            .str.lower()
            .str.startswith(("http://", "https://"))
        )
    else:
        s_url = pd.Series(False, index=df.index)

    return s_doi, s_url, (tem_col_doi or tem_col_unificada), (
        tem_col_url or tem_col_unificada
    )


def _extrair_tokens_unicos(valor: str) -> list[str]:
    """Divide células multivaloradas por ``;``, ``|`` ou ``,`` preservando ordem.

    Args:
        valor: Valor textual bruto da célula.

    Returns:
        Lista de tokens não vazios sem duplicatas, preservando a ordem original.
    """
    tokens = [t.strip() for t in re.split(r"[;|,]", str(valor)) if t.strip()]
    return list(dict.fromkeys(tokens))


def _extrair_autores_lista(bruto: str) -> list[str]:
    """Extrai lista limpa de nomes de autores distintos de uma string bruta.

    Args:
        bruto: String bruta contendo um ou mais autores.

    Returns:
        Lista deduplicada de nomes de autores válidos.
    """
    texto = limpar_texto_bibliografico(bruto)
    if not texto:
        return []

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

    vistos: set[str] = set()
    autores_validos: list[str] = []
    for nome_raw in lista_bruta:
        nome_limpo = re.sub(r"\s+", " ", nome_raw).strip(" ,.;")
        chave = nome_limpo.lower()
        if (
            len(nome_limpo) < 3
            or chave in {"et al", "et al.", "anon", "anonymous"}
            or chave in vistos
        ):
            continue
        vistos.add(chave)
        autores_validos.append(nome_limpo)
    return autores_validos


def _enriquecer_catalogo_bases(
    tabela: pd.DataFrame, df_bases: pd.DataFrame
) -> pd.DataFrame:
    """Adiciona a coluna ``nome_base`` cruzando ``id_base`` com o catálogo.

    Args:
        tabela: ``DataFrame`` contendo a coluna ``id_base``.
        df_bases: Catálogo de bases de busca (`00_base_busca.csv`).

    Returns:
        ``DataFrame`` enriquecido com ``nome_base``.
    """
    col_id = detectar_coluna(
        df_bases, ("id_base", "codigo", "id"), obrigatoria=False
    )
    col_nome = detectar_coluna(
        df_bases, ("nome_base", "base", "nome", "descricao"), obrigatoria=False
    )
    if not (col_id and col_nome):
        tabela["nome_base"] = tabela["id_base"]
        return tabela

    ref = (
        df_bases[[col_id, col_nome]]
        .drop_duplicates()
        .rename(columns={col_id: "id_base", col_nome: "nome_base"})
    )
    enriquecida = tabela.merge(ref, on="id_base", how="left")
    enriquecida["nome_base"] = enriquecida["nome_base"].fillna(
        enriquecida["id_base"]
    )
    return enriquecida


def _enriquecer_catalogo_strings(
    tabela: pd.DataFrame, df_strings: pd.DataFrame
) -> pd.DataFrame:
    """Adiciona ``descricao_string`` cruzando ``id_string`` com o catálogo.

    Args:
        tabela: ``DataFrame`` contendo a coluna ``id_string``.
        df_strings: Catálogo de strings de busca (`00_string_busca.csv`).

    Returns:
        ``DataFrame`` enriquecido com ``descricao_string``.
    """
    col_id = detectar_coluna(
        df_strings, ("id_string", "codigo", "id"), obrigatoria=False
    )
    col_desc = detectar_coluna(
        df_strings,
        ("eixo", "descricao", "objetivo", "nome"),
        obrigatoria=False,
    )
    if not (col_id and col_desc):
        tabela["descricao_string"] = tabela["id_string"]
        return tabela

    ref = (
        df_strings[[col_id, col_desc]]
        .drop_duplicates()
        .rename(columns={col_id: "id_string", col_desc: "descricao_string"})
    )
    enriquecida = tabela.merge(ref, on="id_string", how="left")
    enriquecida["descricao_string"] = enriquecida["descricao_string"].fillna(
        enriquecida["id_string"]
    )
    return enriquecida


def _acumular_contagens_multivalor(
    df: pd.DataFrame, col_chave: str
) -> tuple[Counter[str], Counter[str], int]:
    """Contabiliza atribuição primária, alcance total e ocorrências múltiplas.

    Args:
        df: ``DataFrame`` avaliado.
        col_chave: Nome da coluna multivalorada (ex.: base ou string).

    Returns:
        Tupla ``(contagem_primaria, contagem_alcance, qtd_registros_multiplos)``.
    """
    primaria: Counter[str] = Counter()
    alcance: Counter[str] = Counter()
    multiplos = 0

    for bruto in df[col_chave]:
        tokens = _extrair_tokens_unicos(bruto)
        if not tokens:
            continue
        if len(tokens) > 1:
            multiplos += 1
        primaria[tokens[0]] += 1
        for token in tokens:
            alcance[token] += 1

    return primaria, alcance, multiplos


def calcular_metricas_bases(
    dados: dict[str, pd.DataFrame],
) -> tuple[pd.DataFrame, dict[str, float | int]]:
    """Calcula métricas PRISMA de recuperação, deduplicação e alcance por base.

    Args:
        dados: Dicionário com ``DataFrame``s carregados da Família 01.

    Returns:
        Tupla ``(tabela_metricas_bases, estatisticas_sobreposicao)``.
    """
    df_bruta = dados["bruta"]
    df_comp = dados["completa"]
    df_bases = dados["bases"]

    col_b = detectar_coluna(df_bruta, ("id_base", "base_busca", "base", "fonte"))
    col_c = detectar_coluna(df_comp, ("id_base", "base_busca", "base", "fonte"))

    bruta_cnt = df_bruta.groupby(col_b).size().rename("registros_brutos")
    comp_primaria_cnt, comp_alcance_cnt, obras_multi_base = (
        _acumular_contagens_multivalor(df_comp, col_c)
    )

    tabela = (
        pd.concat(
            [
                bruta_cnt,
                pd.Series(comp_primaria_cnt, name="registros_unicos_primarios"),
                pd.Series(comp_alcance_cnt, name="alcance_total_unicos"),
            ],
            axis=1,
        )
        .fillna(0)
        .astype(int)
        .reset_index()
        .rename(columns={"index": "id_base", col_b: "id_base"})
    )
    tabela = _enriquecer_catalogo_bases(tabela, df_bases)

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
        dados: Dicionário com ``DataFrame``s carregados da Família 01.

    Returns:
        Tupla ``(tabela_rendimento_strings, estatisticas_sobreposicao)``.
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

    bruta_cnt = df_bruta.groupby(col_sb).size().rename("registros_brutos")
    comp_primaria_cnt, comp_alcance_cnt, obras_multi_string = (
        _acumular_contagens_multivalor(df_comp, col_sc)
    )

    tabela = (
        pd.concat(
            [
                bruta_cnt,
                pd.Series(comp_primaria_cnt, name="registros_unicos_primarios"),
                pd.Series(comp_alcance_cnt, name="alcance_total_unicos"),
            ],
            axis=1,
        )
        .fillna(0)
        .astype(int)
        .reset_index()
        .rename(columns={"index": "id_string", col_sb: "id_string"})
    )
    tabela = _enriquecer_catalogo_strings(tabela, df_strings)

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

    Args:
        df_comp: ``DataFrame`` da base completa (`01_identificacao_completa.csv`).

    Returns:
        Tupla ``(tabela_configuracoes_autoria, estatisticas_coautoria)``.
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
        autores_validos = _extrair_autores_lista(bruto)
        if not autores_validos:
            sem_autor += 1
            continue
        tamanhos_equipe.append(len(autores_validos))

    if not tamanhos_equipe:
        return pd.DataFrame(), {}

    serie_tam = pd.Series(tamanhos_equipe, dtype="int64")
    total_validas = len(serie_tam)
    total_corpus = max(len(df_comp), 1)

    categorias = (
        ("Autoria única (1 autor)", int((serie_tam == 1).sum())),
        (
            "Coautoria pequena (2 a 3 autores)",
            int(((serie_tam >= 2) & (serie_tam <= 3)).sum()),
        ),
        (
            "Coautoria ampliada (4 ou mais autores)",
            int((serie_tam >= 4).sum()),
        ),
    )

    linhas = [
        {
            "configuracao_autoria": rotulo,
            "obras": qtd,
            "participacao_obras_validas_pct": round(
                (qtd / max(total_validas, 1)) * 100, 2
            ),
            "participacao_corpus_pct": round((qtd / total_corpus) * 100, 2),
        }
        for rotulo, qtd in categorias
    ]
    stats_coautoria: dict[str, float | int] = {
        "obras_com_autor": total_validas,
        "sem_autor": sem_autor,
        "media_autores_obra": round(float(serie_tam.mean()), 2),
        "mediana_autores_obra": round(float(serie_tam.median()), 1),
        "max_autores_obra": int(serie_tam.max()),
    }
    return pd.DataFrame(linhas), stats_coautoria


def _cruzar_cobertura_doi_url_por_grupo(
    df_comp: pd.DataFrame,
    col_grupo: str,
    nome_chave: str,
) -> pd.DataFrame:
    """Cruza cobertura de DOI e URL por tokens de uma coluna categórica.

    Args:
        df_comp: ``DataFrame`` da base completa.
        col_grupo: Coluna multivalorada usada para agrupamento.
        nome_chave: Nome da coluna chave na tabela resultante.

    Returns:
        ``DataFrame`` com contagens e percentuais de cobertura por grupo.
    """
    s_doi, s_url, suporta_doi, suporta_url = _extrair_series_doi_url(df_comp)
    if not suporta_doi and not suporta_url:
        return pd.DataFrame()

    total_grupo: Counter[str] = Counter()
    com_doi: Counter[str] = Counter()
    com_url: Counter[str] = Counter()
    com_doi_ou_url: Counter[str] = Counter()

    for idx, row in df_comp.iterrows():
        tokens = _extrair_tokens_unicos(row[col_grupo])
        if not tokens:
            continue
        tem_doi = bool(s_doi.loc[idx])
        tem_url = bool(s_url.loc[idx])
        for grp in tokens:
            total_grupo[grp] += 1
            if tem_doi:
                com_doi[grp] += 1
            if tem_url:
                com_url[grp] += 1
            if tem_doi or tem_url:
                com_doi_ou_url[grp] += 1

    if not total_grupo:
        return pd.DataFrame()

    linhas = []
    for grp, total_g in sorted(total_grupo.items()):
        qtd_doi = int(com_doi[grp])
        qtd_url = int(com_url[grp])
        qtd_ambos = int(com_doi_ou_url[grp])
        linhas.append(
            {
                nome_chave: grp,
                "alcance_total_unicos": int(total_g),
                "com_doi": qtd_doi,
                "cobertura_doi_pct": round((qtd_doi / max(total_g, 1)) * 100, 2),
                "com_url": qtd_url,
                "cobertura_url_pct": round((qtd_url / max(total_g, 1)) * 100, 2),
                "com_doi_ou_url": qtd_ambos,
                "cobertura_doi_ou_url_pct": round(
                    (qtd_ambos / max(total_g, 1)) * 100, 2
                ),
            }
        )
    return pd.DataFrame(linhas)


def analisar_doi_url_por_base(dados: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """Cruza disponibilidade de DOI e URL por base de busca na base completa.

    Args:
        dados: Dicionário contendo ``completa`` e ``bases``.

    Returns:
        ``DataFrame`` ordenado por alcance total por base de busca.
    """
    df_comp = dados["completa"]
    col_bc = detectar_coluna(
        df_comp, ("id_base", "base_busca", "base", "fonte"), obrigatoria=False
    )
    if not col_bc:
        return pd.DataFrame()

    tabela = _cruzar_cobertura_doi_url_por_grupo(df_comp, col_bc, "id_base")
    if tabela.empty:
        return tabela
    tabela = _enriquecer_catalogo_bases(tabela, dados["bases"])
    colunas = [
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
    return tabela[colunas].sort_values(
        by="alcance_total_unicos", ascending=False
    )


def analisar_doi_url_por_string(dados: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """Cruza disponibilidade de DOI e URL por string de busca na base completa.

    Args:
        dados: Dicionário contendo ``completa`` e ``strings``.

    Returns:
        ``DataFrame`` ordenado por alcance total por string de busca.
    """
    df_comp = dados["completa"]
    col_sc = detectar_coluna(
        df_comp,
        ("id_string", "string_busca", "codigo_string"),
        obrigatoria=False,
    )
    if not col_sc:
        return pd.DataFrame()

    tabela = _cruzar_cobertura_doi_url_por_grupo(df_comp, col_sc, "id_string")
    if tabela.empty:
        return tabela
    tabela = _enriquecer_catalogo_strings(tabela, dados["strings"])
    colunas = [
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
    return tabela[colunas].sort_values(
        by="alcance_total_unicos", ascending=False
    )


def _cruzar_veiculo_por_dimensao(
    df_comp: pd.DataFrame,
    col_veiculo: str,
    col_dim: str,
    nome_dim: str,
    top_n_veiculos: int,
) -> pd.DataFrame:
    """Cruza os principais veículos por uma dimensão multivalorada (base/string).

    Args:
        df_comp: ``DataFrame`` da base completa.
        col_veiculo: Coluna do veículo de publicação.
        col_dim: Coluna multivalorada de agrupamento.
        nome_dim: Nome da coluna da dimensão na tabela resultante.
        top_n_veiculos: Quantidade máxima de veículos principais selecionados.

    Returns:
        ``DataFrame`` com métricas primárias e de alcance por veículo e dimensão.
    """
    cont_primario: Counter[tuple[str, str]] = Counter()
    cont_alcance: Counter[tuple[str, str]] = Counter()
    mapa_nomes: dict[str, Counter[str]] = {}
    total_por_veiculo: Counter[str] = Counter()

    for _, row in df_comp.iterrows():
        v_raw = limpar_texto_bibliografico(row[col_veiculo])
        if not v_raw:
            continue
        v_norm = _normalizar_rotulo_minusculo(v_raw)
        tokens = _extrair_tokens_unicos(row[col_dim])
        if not tokens:
            continue

        mapa_nomes.setdefault(v_norm, Counter())[v_raw] += 1
        total_por_veiculo[v_norm] += 1
        cont_primario[(v_norm, tokens[0])] += 1
        for tok in tokens:
            cont_alcance[(v_norm, tok)] += 1

    if not total_por_veiculo:
        return pd.DataFrame()

    top_veiculos = {
        v for v, _ in total_por_veiculo.most_common(top_n_veiculos)
    }
    nomes_oficiais = {
        v: cnt.most_common(1)[0][0] for v, cnt in mapa_nomes.items()
    }
    total_comp = max(len(df_comp), 1)

    linhas = [
        {
            "veiculo_publicacao": nomes_oficiais[v_norm],
            nome_dim: dim_id,
            "registros_unicos_primarios": int(
                cont_primario.get((v_norm, dim_id), 0)
            ),
            "participacao_primaria_pct": round(
                (int(cont_primario.get((v_norm, dim_id), 0)) / total_comp)
                * 100,
                2,
            ),
            "alcance_total_unicos": int(alc),
            "alcance_corpus_pct": round((alc / total_comp) * 100, 2),
            "_total_veiculo": total_por_veiculo[v_norm],
        }
        for (v_norm, dim_id), alc in cont_alcance.items()
        if v_norm in top_veiculos
    ]
    return pd.DataFrame(linhas)


def analisar_veiculos_por_base(
    dados: dict[str, pd.DataFrame], top_n_veiculos: int = 15
) -> pd.DataFrame:
    """Cruza os principais veículos de publicação por base de busca.

    Args:
        dados: Dicionário com ``DataFrame``s da Família 01.
        top_n_veiculos: Número de veículos mais frequentes considerados.

    Returns:
        ``DataFrame`` enriquecido com ``nome_base`` e ordenado por volume.
    """
    df_comp = dados["completa"]
    col_veiculo = detectar_coluna(
        df_comp, _COLUNAS_VEICULO_CANDIDATAS, obrigatoria=False
    )
    col_bc = detectar_coluna(
        df_comp, ("id_base", "base_busca", "base", "fonte"), obrigatoria=False
    )
    if not (col_veiculo and col_bc):
        return pd.DataFrame()

    tabela = _cruzar_veiculo_por_dimensao(
        df_comp, col_veiculo, col_bc, "id_base", top_n_veiculos
    )
    if tabela.empty:
        return tabela

    tabela = _enriquecer_catalogo_bases(tabela, dados["bases"]).sort_values(
        by=[
            "_total_veiculo",
            "veiculo_publicacao",
            "alcance_total_unicos",
            "id_base",
        ],
        ascending=[False, True, False, True],
    )
    return tabela[
        [
            "veiculo_publicacao",
            "id_base",
            "nome_base",
            "registros_unicos_primarios",
            "participacao_primaria_pct",
            "alcance_total_unicos",
            "alcance_corpus_pct",
        ]
    ]


def analisar_veiculos_por_string(
    dados: dict[str, pd.DataFrame], top_n_veiculos: int = 15
) -> pd.DataFrame:
    """Cruza os principais veículos de publicação por string de busca.

    Args:
        dados: Dicionário com ``DataFrame``s da Família 01.
        top_n_veiculos: Número de veículos mais frequentes considerados.

    Returns:
        ``DataFrame`` enriquecido com ``descricao_string`` e ordenado por volume.
    """
    df_comp = dados["completa"]
    col_veiculo = detectar_coluna(
        df_comp, _COLUNAS_VEICULO_CANDIDATAS, obrigatoria=False
    )
    col_sc = detectar_coluna(
        df_comp,
        ("id_string", "string_busca", "codigo_string"),
        obrigatoria=False,
    )
    if not (col_veiculo and col_sc):
        return pd.DataFrame()

    tabela = _cruzar_veiculo_por_dimensao(
        df_comp, col_veiculo, col_sc, "id_string", top_n_veiculos
    )
    if tabela.empty:
        return tabela

    tabela = _enriquecer_catalogo_strings(
        tabela, dados["strings"]
    ).sort_values(
        by=[
            "_total_veiculo",
            "veiculo_publicacao",
            "alcance_total_unicos",
            "id_string",
        ],
        ascending=[False, True, False, True],
    )
    return tabela[
        [
            "veiculo_publicacao",
            "id_string",
            "descricao_string",
            "registros_unicos_primarios",
            "participacao_primaria_pct",
            "alcance_total_unicos",
            "alcance_corpus_pct",
        ]
    ]


def _cruzar_ano_por_dimensao(
    df_bruta: pd.DataFrame,
    df_comp: pd.DataFrame,
    col_ab: str | None,
    col_db: str | None,
    col_ac: str,
    col_dc: str,
    nome_dim: str,
    ano_minimo: int,
    ano_maximo: int,
) -> pd.DataFrame:
    """Cruza ano de publicação válido por dimensão multivalorada.

    Args:
        df_bruta: ``DataFrame`` da identificação bruta.
        df_comp: ``DataFrame`` da identificação completa.
        col_ab: Coluna de ano na base bruta, se disponível.
        col_db: Coluna da dimensão na base bruta, se disponível.
        col_ac: Coluna de ano na base completa.
        col_dc: Coluna multivalorada da dimensão na base completa.
        nome_dim: Nome da coluna da dimensão na saída.
        ano_minimo: Limite inferior da janela temporal válida.
        ano_maximo: Limite superior da janela temporal válida.

    Returns:
        ``DataFrame`` com contagens brutas, primárias e de alcance por ano e grupo.
    """
    bruta_pares: dict[tuple[int, str], int] = {}
    if col_ab and col_db:
        for _, row in df_bruta.iterrows():
            ano_val = pd.to_numeric(row[col_ab], errors="coerce")
            dim_id = str(row[col_db]).strip()
            if (
                pd.notna(ano_val)
                and ano_minimo <= int(ano_val) <= ano_maximo
                and dim_id
            ):
                chave = (int(ano_val), dim_id)
                bruta_pares[chave] = bruta_pares.get(chave, 0) + 1

    cont_primario: Counter[tuple[int, str]] = Counter()
    cont_alcance: Counter[tuple[int, str]] = Counter()

    for _, row in df_comp.iterrows():
        ano_val = pd.to_numeric(row[col_ac], errors="coerce")
        if pd.isna(ano_val) or not (ano_minimo <= int(ano_val) <= ano_maximo):
            continue
        ano_int = int(ano_val)
        tokens = _extrair_tokens_unicos(row[col_dc])
        if not tokens:
            continue
        cont_primario[(ano_int, tokens[0])] += 1
        for tok in tokens:
            cont_alcance[(ano_int, tok)] += 1

    idx_todos = sorted(
        set(bruta_pares) | set(cont_primario) | set(cont_alcance)
    )
    if not idx_todos:
        return pd.DataFrame()

    total_comp = max(len(df_comp), 1)
    linhas = [
        {
            "ano": ano_int,
            nome_dim: dim_id,
            "registros_brutos": int(bruta_pares.get((ano_int, dim_id), 0)),
            "registros_unicos_primarios": int(
                cont_primario.get((ano_int, dim_id), 0)
            ),
            "participacao_primaria_pct": round(
                (int(cont_primario.get((ano_int, dim_id), 0)) / total_comp)
                * 100,
                2,
            ),
            "alcance_total_unicos": int(
                cont_alcance.get((ano_int, dim_id), 0)
            ),
            "alcance_corpus_pct": round(
                (int(cont_alcance.get((ano_int, dim_id), 0)) / total_comp)
                * 100,
                2,
            ),
        }
        for ano_int, dim_id in idx_todos
    ]
    return pd.DataFrame(linhas)


def analisar_anos_por_base(
    dados: dict[str, pd.DataFrame],
    ano_minimo: int = ANO_MINIMO_PADRAO,
    ano_maximo: int = ANO_MAXIMO_PADRAO,
) -> pd.DataFrame:
    """Cruza ano de publicação por base de busca dentro da janela temporal.

    Args:
        dados: Dicionário com ``DataFrame``s da Família 01.
        ano_minimo: Limite inferior da janela temporal válida.
        ano_maximo: Limite superior da janela temporal válida.

    Returns:
        ``DataFrame`` enriquecido com ``nome_base`` e ordenado por ano e base.
    """
    df_bruta = dados["bruta"]
    df_comp = dados["completa"]
    col_ac = detectar_coluna(
        df_comp, ("ano", "year", "ano_publicacao"), obrigatoria=False
    )
    col_bc = detectar_coluna(
        df_comp, ("id_base", "base_busca", "base", "fonte"), obrigatoria=False
    )
    if not (col_ac and col_bc):
        return pd.DataFrame()

    col_ab = detectar_coluna(
        df_bruta, ("ano", "year", "ano_publicacao"), obrigatoria=False
    )
    col_bb = detectar_coluna(
        df_bruta, ("id_base", "base_busca", "base", "fonte"), obrigatoria=False
    )
    tabela = _cruzar_ano_por_dimensao(
        df_bruta,
        df_comp,
        col_ab,
        col_bb,
        col_ac,
        col_bc,
        "id_base",
        ano_minimo,
        ano_maximo,
    )
    if tabela.empty:
        return tabela

    tabela = _enriquecer_catalogo_bases(tabela, dados["bases"]).sort_values(
        by=["ano", "id_base"], ascending=[True, True]
    )
    return tabela[
        [
            "ano",
            "id_base",
            "nome_base",
            "registros_brutos",
            "registros_unicos_primarios",
            "participacao_primaria_pct",
            "alcance_total_unicos",
            "alcance_corpus_pct",
        ]
    ]


def analisar_anos_por_string(
    dados: dict[str, pd.DataFrame],
    ano_minimo: int = ANO_MINIMO_PADRAO,
    ano_maximo: int = ANO_MAXIMO_PADRAO,
) -> pd.DataFrame:
    """Cruza ano de publicação por string de busca dentro da janela temporal.

    Args:
        dados: Dicionário com ``DataFrame``s da Família 01.
        ano_minimo: Limite inferior da janela temporal válida.
        ano_maximo: Limite superior da janela temporal válida.

    Returns:
        ``DataFrame`` enriquecido com ``descricao_string`` e ordenado por ano e string.
    """
    df_bruta = dados["bruta"]
    df_comp = dados["completa"]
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

    col_ab = detectar_coluna(
        df_bruta, ("ano", "year", "ano_publicacao"), obrigatoria=False
    )
    col_sb = detectar_coluna(
        df_bruta,
        ("id_string", "string_busca", "codigo_string"),
        obrigatoria=False,
    )
    tabela = _cruzar_ano_por_dimensao(
        df_bruta,
        df_comp,
        col_ab,
        col_sb,
        col_ac,
        col_sc,
        "id_string",
        ano_minimo,
        ano_maximo,
    )
    if tabela.empty:
        return tabela

    tabela = _enriquecer_catalogo_strings(
        tabela, dados["strings"]
    ).sort_values(
        by=["ano", "id_string"], ascending=[True, True]
    )
    return tabela[
        [
            "ano",
            "id_string",
            "descricao_string",
            "registros_brutos",
            "registros_unicos_primarios",
            "participacao_primaria_pct",
            "alcance_total_unicos",
            "alcance_corpus_pct",
        ]
    ]


def _contabilizar_frequencia_lexical(
    serie_textos: pd.Series,
    total_corpus: int,
    stopwords: frozenset[str],
    nome_coluna_termo: str,
    top_n: int,
) -> pd.DataFrame:
    """Conta ocorrências totais e cobertura por obra de termos filtrados.

    Args:
        serie_textos: Série textual inspecionada.
        total_corpus: Quantidade total de registros do corpus.
        stopwords: Conjunto de palavras irrelevantes a serem filtradas.
        nome_coluna_termo: Nome da coluna do termo na tabela gerada.
        top_n: Número máximo de termos mais frequentes retornados.

    Returns:
        ``DataFrame`` com frequências e percentuais de cobertura.
    """
    freq_total: Counter[str] = Counter()
    freq_obras: Counter[str] = Counter()
    obras_validas = 0

    for bruto in serie_textos:
        texto = _normalizar_rotulo_minusculo(bruto)
        if not texto:
            continue
        obras_validas += 1
        tokens = re.findall(r"[a-z0-9]+(?:-[a-z0-9]+)*", texto)
        validos = [
            tok
            for tok in tokens
            if len(tok) >= 3 and not tok.isdigit() and tok not in stopwords
        ]
        for tok in validos:
            freq_total[tok] += 1
        for tok_unico in set(validos):
            freq_obras[tok_unico] += 1

    if not freq_total:
        return pd.DataFrame()

    denominador_corpus = max(total_corpus, 1)
    linhas = [
        {
            nome_coluna_termo: termo,
            "ocorrencias_totais": ocorrencias,
            "obras_presentes": freq_obras[termo],
            "cobertura_obras_validas_pct": round(
                (freq_obras[termo] / max(obras_validas, 1)) * 100, 2
            ),
            "cobertura_corpus_pct": round(
                (freq_obras[termo] / denominador_corpus) * 100, 2
            ),
        }
        for termo, ocorrencias in freq_total.most_common(top_n)
    ]
    return pd.DataFrame(linhas)


def analisar_frequencia_palavras_resumos(
    df_comp: pd.DataFrame, top_n: int = 20
) -> pd.DataFrame:
    """Extrai os termos mais frequentes nos resumos após remoção de stopwords.

    Args:
        df_comp: ``DataFrame`` da base completa.
        top_n: Número máximo de palavras retornadas.

    Returns:
        ``DataFrame`` com estatísticas lexicais dos resumos.
    """
    col_resumo = detectar_coluna(
        df_comp, ("resumo", "abstract", "summary"), obrigatoria=False
    )
    if not col_resumo:
        return pd.DataFrame()
    return _contabilizar_frequencia_lexical(
        df_comp[col_resumo],
        len(df_comp),
        STOPWORDS_RESUMOS,
        "palavra_resumo",
        top_n,
    )


def analisar_frequencia_palavras_titulos(
    df_comp: pd.DataFrame, top_n: int = 20
) -> pd.DataFrame:
    """Extrai os termos mais frequentes nos títulos após remoção de stopwords.

    Args:
        df_comp: ``DataFrame`` da base completa.
        top_n: Número máximo de palavras retornadas.

    Returns:
        ``DataFrame`` com estatísticas lexicais dos títulos.
    """
    col_titulo = detectar_coluna(
        df_comp, ("titulo", "title", "nome_obra"), obrigatoria=False
    )
    if not col_titulo:
        return pd.DataFrame()
    return _contabilizar_frequencia_lexical(
        df_comp[col_titulo],
        len(df_comp),
        STOPWORDS_TITULOS,
        "palavra_titulo",
        top_n,
    )


def analisar_strings_por_base(dados: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """Cruza string de busca por base de busca na base completa.

    Args:
        dados: Dicionário com ``DataFrame``s da Família 01.

    Returns:
        ``DataFrame`` cruzando bases, strings, contagens brutas e alcance único.
    """
    df_bruta = dados["bruta"]
    df_comp = dados["completa"]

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
        bases_tokens = _extrair_tokens_unicos(row[col_bc])
        strings_tokens = _extrair_tokens_unicos(row[col_sc])
        if not bases_tokens or not strings_tokens:
            continue
        cont_primario[(bases_tokens[0], strings_tokens[0])] += 1
        for b_id in bases_tokens:
            for s_id in strings_tokens:
                cont_alcance[(b_id, s_id)] += 1

    idx_todos = sorted(
        set(bruta_pares.index) | set(cont_primario) | set(cont_alcance)
    )
    if not idx_todos:
        return pd.DataFrame()

    total_comp = max(len(df_comp), 1)
    linhas = [
        {
            "id_base": b_id,
            "id_string": s_id,
            "registros_brutos": int(bruta_pares.get((b_id, s_id), 0)),
            "registros_unicos_primarios": int(
                cont_primario.get((b_id, s_id), 0)
            ),
            "participacao_primaria_pct": round(
                (int(cont_primario.get((b_id, s_id), 0)) / total_comp) * 100,
                2,
            ),
            "alcance_total_unicos": int(cont_alcance.get((b_id, s_id), 0)),
            "alcance_corpus_pct": round(
                (int(cont_alcance.get((b_id, s_id), 0)) / total_comp) * 100,
                2,
            ),
        }
        for b_id, s_id in idx_todos
    ]

    tabela = _enriquecer_catalogo_bases(pd.DataFrame(linhas), dados["bases"])
    tabela = _enriquecer_catalogo_strings(tabela, dados["strings"]).sort_values(
        by=["id_base", "alcance_total_unicos", "registros_brutos"],
        ascending=[True, False, False],
    )
    return tabela[
        [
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
    ]


def calcular_completude(
    df_bruta: pd.DataFrame, df_comp: pd.DataFrame
) -> pd.DataFrame:
    """Compara a taxa de preenchimento dos campos entre a base bruta e a completa.

    Args:
        df_bruta: ``DataFrame`` da identificação bruta.
        df_comp: ``DataFrame`` da identificação completa.

    Returns:
        ``DataFrame`` com percentuais de preenchimento e ganho em pontos percentuais.
    """
    campos_candidatos = (
        "doi",
        "doi_ou_url",
        "titulo",
        "autores",
        "ano",
        "periodico",
        "veiculo_publicacao",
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
        pct_comp = (df_comp[campo].astype(str).str.strip().ne("").mean()) * 100
        pct_bruta = (
            (df_bruta[campo].astype(str).str.strip().ne("").mean()) * 100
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
    ano_minimo: int = ANO_MINIMO_PADRAO,
    ano_maximo: int = ANO_MAXIMO_PADRAO,
) -> tuple[pd.DataFrame, dict[str, float | int]]:
    """Audita a qualidade semântica e a integridade dos metadados na base completa.

    Args:
        dados: Dicionário com ``DataFrame``s da Família 01.
        ano_minimo: Limite inferior da janela temporal válida.
        ano_maximo: Limite superior da janela temporal válida.

    Returns:
        Tupla ``(tabela_indicadores_qualidade, resumo_integridade)``.
    """
    df_comp = dados["completa"]
    df_bases = dados["bases"]
    total = max(len(df_comp), 1)

    nomes_bases_norm: set[str] = {
        _normalizar_rotulo_minusculo(item) for item in NOMES_BASES_GENERICOS
    }
    for col_b in ("id_base", "nome_base", "base", "nome"):
        if col_b in df_bases.columns:
            for val in df_bases[col_b]:
                v_norm = _normalizar_rotulo_minusculo(val)
                if len(v_norm) >= 2:
                    nomes_bases_norm.add(v_norm)

    col_titulo = detectar_coluna(
        df_comp, ("titulo", "title", "nome_obra"), obrigatoria=False
    )
    col_veiculo = detectar_coluna(
        df_comp, _COLUNAS_VEICULO_CANDIDATAS, obrigatoria=False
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

    def registrar(nome: str, dimensao: str, qtd: int, severidade: str) -> None:
        """Adiciona um indicador de qualidade à lista acumulada.

        Args:
            nome: Descrição do indicador avaliado.
            dimensao: Dimensão de qualidade (ex.: Completude, Unicidade).
            qtd: Quantidade de registros afetados.
            severidade: Nível de severidade do indicador.
        """
        indicadores.append(
            {
                "indicador_qualidade": nome,
                "dimensao": dimensao,
                "severidade": severidade,
                "registros_afetados": int(qtd),
                "participacao_corpus_pct": round((qtd / total) * 100, 2),
            }
        )

    mascara_integra = pd.Series(True, index=df_comp.index)

    if col_titulo:
        titulos_raw = df_comp[col_titulo].astype(str).str.strip()
        vazio_titulo = titulos_raw.eq("")
        registrar("Título ausente ou vazio", "Completude", int(vazio_titulo.sum()), "Alta")
        titulos_norm = (
            titulos_raw[~vazio_titulo]
            .apply(lambda t: re.sub(r"[^\w\s]", "", remover_acentos(t.lower())))
            .str.replace(r"\s+", " ", regex=True)
            .str.strip()
        )
        registrar(
            "Registros com títulos idênticos/duplicados residuais",
            "Unicidade",
            int(titulos_norm.duplicated(keep=False).sum()),
            "Alta",
        )
        registrar(
            "Título excessivamente curto (< 15 caracteres)",
            "Consistência",
            int((titulos_raw[~vazio_titulo].str.len() < 15).sum()),
            "Média",
        )
        mascara_integra &= ~vazio_titulo

    if col_veiculo:
        veic_norm = df_comp[col_veiculo].apply(_normalizar_rotulo_minusculo)
        veic_invalido = veic_norm.eq("") | veic_norm.isin(nomes_bases_norm)
        registrar(
            "Veículo genérico (nome da base) ou não informado",
            "Consistência",
            int(veic_invalido.sum()),
            "Média",
        )
        mascara_integra &= ~veic_invalido

    if col_ano:
        anos_num = pd.to_numeric(df_comp[col_ano], errors="coerce")
        ano_valido = (
            anos_num.notna()
            & (anos_num >= ano_minimo)
            & (anos_num <= ano_maximo)
        )
        registrar(
            "Ano de publicação ausente ou inválido",
            "Completude",
            int((~ano_valido).sum()),
            "Alta",
        )
        mascara_integra &= ano_valido

    if col_autores:
        aut_norm = df_comp[col_autores].apply(_normalizar_rotulo_minusculo)
        aut_invalido = aut_norm.isin(
            _SENTINELAS_NORM | {"et al", "et al.", "anon", "anonymous"}
        )
        registrar(
            "Autoria ausente ou genérica (ex.: anonymous / et al.)",
            "Completude",
            int(aut_invalido.sum()),
            "Média",
        )
        mascara_integra &= ~aut_invalido.isin({"", "anon", "anonymous"})

    tem_doi, tem_url, suporta_doi, suporta_url = _extrair_series_doi_url(
        df_comp
    )
    if suporta_doi or suporta_url:
        sem_identificador = (~tem_doi) & (~tem_url)
        registrar(
            "Sem identificador digital (DOI e URL ausentes)",
            "Rastreabilidade",
            int(sem_identificador.sum()),
            "Alta",
        )
        mascara_integra &= ~sem_identificador
        if suporta_doi:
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
        mascara_integra &= ~sem_resumo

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
    ano_minimo: int = ANO_MINIMO_PADRAO,
    ano_maximo: int = ANO_MAXIMO_PADRAO,
) -> tuple[pd.DataFrame, dict[str, int]]:
    """Calcula a série histórica anual com participação e variação YoY.

    Args:
        df_comp: ``DataFrame`` da base completa.
        ano_minimo: Limite inferior da janela temporal válida.
        ano_maximo: Limite superior da janela temporal válida.

    Returns:
        Tupla ``(tabela_serie_anual, estatisticas_temporais)``.
    """
    col_ano = detectar_coluna(df_comp, ("ano", "year", "ano_publicacao"))
    anos_num = pd.to_numeric(df_comp[col_ano], errors="coerce")
    total_corpus = len(df_comp)

    anos_validos = anos_num.dropna().astype(int)
    anos_validos = anos_validos[
        (anos_validos >= ano_minimo) & (anos_validos <= ano_maximo)
    ]
    if anos_validos.empty:
        return pd.DataFrame(), {
            "total_corpus": total_corpus,
            "total_validos": 0,
            "sem_ano": total_corpus,
            "ano_pico": 0,
            "qtd_pico": 0,
        }

    df_tempo = anos_validos.value_counts().sort_index().reset_index()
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
        df_comp: ``DataFrame`` da base completa.

    Returns:
        ``DataFrame`` com frequências e percentuais por modalidade de acesso.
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

    vias_oa = {"gold", "green", "hybrid", "bronze", "diamond"}

    def padronizar_oa(valor: str) -> str:
        """Padroniza rótulos brutos de acesso aberto/restrito.

        Args:
            valor: Valor bruto da coluna de acesso.

        Returns:
            Categoria padronizada de disponibilidade de acesso.
        """
        v = str(valor).strip().lower()
        if v in {"true", "sim", "yes", "1", "open", "aberto"} | vias_oa:
            return f"Acesso Aberto ({v})" if v in vias_oa else "Acesso Aberto"
        if v in {
            "false", "nao", "não", "no", "0",
            "closed", "paywall", "restrito", "fechado",
        }:
            return "Restrito / Paywall"
        return "Não identificado"

    resumo = df_comp[col_oa].apply(padronizar_oa).value_counts().reset_index()
    resumo.columns = ["status_acesso", "registros"]
    resumo["participacao_pct"] = (
        (resumo["registros"] / max(len(df_comp), 1)) * 100
    ).round(2)
    return resumo


def _formatar_periodo_anos(anos: list[int]) -> str:
    """Formata faixa ou ano único de atuação.

    Args:
        anos: Lista de anos numéricos associados a um autor.

    Returns:
        Ano único (``"2024"``), faixa (``"2020–2024"``) ou ``"-"`` se vazio.
    """
    if not anos:
        return "-"
    return (
        f"{min(anos)}"
        if len(anos) == 1 or min(anos) == max(anos)
        else f"{min(anos)}–{max(anos)}"
    )


def analisar_autores_recorrentes(
    df_comp: pd.DataFrame, top_n: int = 15
) -> tuple[pd.DataFrame, pd.DataFrame, dict[str, float | int]]:
    """Contabiliza produtividade autoral, obras múltiplas e transitoriedade.

    Args:
        df_comp: ``DataFrame`` da base completa.
        top_n: Número máximo de autores ranqueados na tabela principal.

    Returns:
        Tupla ``(top_autores, autores_multiplas_obras, estatisticas_autorais)``.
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
        df_comp,
        ("id_ref", "id_obra", "id_registro", "id", "doi"),
        obrigatoria=False,
    )

    contador: Counter[str] = Counter()
    mapa_nomes: dict[str, Counter[str]] = {}
    anos_por_autor: dict[str, list[int]] = {}
    obras_por_autor: dict[str, list[str]] = {}
    obras_com_autor = 0
    total_ocorrencias_autoria = 0

    for _, row in df_comp.iterrows():
        autores_na_obra = _extrair_autores_lista(row[col_autores])
        if not autores_na_obra:
            continue

        obras_com_autor += 1
        ano_val = (
            pd.to_numeric(row[col_ano], errors="coerce") if col_ano else pd.NA
        )
        titulo_str = str(row[col_titulo]).strip() if col_titulo else ""
        id_str = str(row[col_id]).strip() if col_id else ""
        ano_str = f" ({int(ano_val)})" if pd.notna(ano_val) else ""

        if titulo_str:
            curto = (
                (titulo_str[:65] + "...") if len(titulo_str) > 68 else titulo_str
            )
            ref_obra = f"{curto}{ano_str}"
        elif id_str:
            ref_obra = f"{id_str}{ano_str}"
        else:
            ref_obra = f"Registro{ano_str}"

        for nome_limpo in autores_na_obra:
            chave = nome_limpo.lower()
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
    linhas_top = [
        {
            "autor": mapa_nomes[chave].most_common(1)[0][0],
            "obras": freq,
            "participacao_corpus_pct": round((freq / total_corpus) * 100, 2),
            "participacao_obras_validas_pct": round(
                (freq / max(obras_com_autor, 1)) * 100, 2
            ),
            "periodo_atuacao": _formatar_periodo_anos(
                anos_por_autor.get(chave, [])
            ),
        }
        for chave, freq in contador.most_common(top_n)
    ]
    linhas_multiplas = [
        {
            "autor": mapa_nomes[chave].most_common(1)[0][0],
            "obras": freq,
            "participacao_corpus_pct": round((freq / total_corpus) * 100, 2),
            "periodo_atuacao": _formatar_periodo_anos(
                anos_por_autor.get(chave, [])
            ),
            "obras_identificadas": " | ".join(obras_por_autor.get(chave, [])),
        }
        for chave, freq in contador.most_common()
        if freq >= 2
    ]
    stats_autores: dict[str, float | int] = {
        "obras_com_autor": obras_com_autor,
        "sem_autor": sem_autor,
        "autores_distintos": autores_distintos,
        "media_autores_obra": round(
            total_ocorrencias_autoria / max(obras_com_autor, 1), 2
        ),
        "autores_1_obra": autores_1_obra,
        "autores_multiplas_obras": autores_distintos - autores_1_obra,
        "taxa_transitoriedade_pct": round(
            (autores_1_obra / max(autores_distintos, 1)) * 100, 2
        ),
    }
    return pd.DataFrame(linhas_top), pd.DataFrame(linhas_multiplas), stats_autores


def analisar_resolucao_links_doi(df_comp: pd.DataFrame) -> pd.DataFrame:
    """Audita o preenchimento de DOI e o status de resolução HTTP dos links.

    Args:
        df_comp: ``DataFrame`` da base completa.

    Returns:
        ``DataFrame`` com contagens e percentuais por indicador de link/DOI.
    """
    total = max(len(df_comp), 1)
    linhas = []

    s_doi, s_url, suporta_doi, suporta_url = _extrair_series_doi_url(df_comp)
    if suporta_doi:
        com_doi = int(s_doi.sum())
        linhas.append(
            {
                "indicador": "Registros com DOI válido/preenchido",
                "registros": com_doi,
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
    elif suporta_url:
        com_url = int(s_url.sum())
        linhas.append(
            {
                "indicador": "Registros com URL preenchida",
                "registros": com_url,
                "participacao_pct": round((com_url / total) * 100, 2),
            }
        )

    return pd.DataFrame(linhas)


def analisar_veiculos_publicacao(
    df_comp: pd.DataFrame, top_n: int = 15
) -> tuple[pd.DataFrame, dict[str, float | int]]:
    """Analisa concentração e dispersão dos veículos de publicação.

    Args:
        df_comp: ``DataFrame`` da base completa.
        top_n: Número máximo de veículos exibidos na tabela principal.

    Returns:
        Tupla ``(tabela_top_veiculos, estatisticas_dispersao)``.
    """
    col_veiculo = detectar_coluna(
        df_comp, _COLUNAS_VEICULO_CANDIDATAS, obrigatoria=False
    )
    if not col_veiculo:
        return pd.DataFrame(), {}

    col_ano = detectar_coluna(
        df_comp, ("ano", "year", "ano_publicacao"), obrigatoria=False
    )
    df_aux = df_comp.copy()
    df_aux["_veiculo_raw"] = df_aux[col_veiculo].apply(
        limpar_texto_bibliografico
    )
    df_validos = df_aux[df_aux["_veiculo_raw"].ne("")].copy()

    total_corpus = max(len(df_comp), 1)
    total_validos = len(df_validos)
    sem_veiculo = len(df_comp) - total_validos

    if total_validos == 0:
        return pd.DataFrame(), {
            "total_validos": 0,
            "sem_veiculo": sem_veiculo,
            "veiculos_distintos": 0,
            "veiculos_unicos_1_artigo": 0,
            "taxa_dispersao_pct": 0.0,
        }

    df_validos["_chave_norm"] = df_validos["_veiculo_raw"].apply(
        _normalizar_rotulo_minusculo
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

    colunas_finais = [
        "veiculo_publicacao",
        "registros",
        "participacao_validos_pct",
        "acumulado_validos_pct",
        "participacao_corpus_pct",
    ]
    if col_ano:
        df_validos["_ano_num"] = pd.to_numeric(
            df_validos[col_ano], errors="coerce"
        )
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
        colunas_finais.append("periodo_publicacao")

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


def _classificar_tipologia_registro(veiculo: str, tipo_oficial: str) -> str:
    """Classifica um único registro por metadado oficial ou heurística.

    Args:
        veiculo: Nome do veículo de publicação.
        tipo_oficial: Valor oficial do tipo documental, se presente.

    Returns:
        Rótulo padronizado da tipologia documental.
    """
    t_of = _normalizar_rotulo_minusculo(tipo_oficial)
    v = _normalizar_rotulo_minusculo(veiculo)

    if t_of and t_of not in _SENTINELAS_NORM:
        if any(
            k in t_of
            for k in ("journal", "article", "periodico", "artigo")
        ):
            return "Periódico Científico"
        if any(
            k in t_of
            for k in (
                "conf", "proceeding", "anais",
                "evento", "workshop", "symposium",
            )
        ):
            return "Conferência / Anais de Evento"
        if any(k in t_of for k in ("preprint", "arxiv", "repository", "repositorio")):
            return "Repositório / Preprint"
        if any(k in t_of for k in ("book", "chapter", "livro", "capitulo")):
            return "Livro / Capítulo"
        if any(k in t_of for k in ("thesis", "dissertation", "tese", "dissertacao")):
            return "Tese / Dissertação"

    if not v or v in _SENTINELAS_NORM:
        return "Não identificado"
    if any(
        k in v
        for k in (
            "arxiv", "biorxiv", "medrxiv", "ssrn",
            "preprint", "zenodo", "osf",
        )
    ):
        return "Repositório / Preprint"
    if any(
        k in v
        for k in (
            "proceedings", "conference", "workshop", "symposium",
            "congress", "anais", "congresso", "simposio", "encontro",
            "coloquio", "icml", "neurips", "iclr", "acl", "emnlp",
            "cvpr", "aaai", "ijcai", "sigir", "chi",
        )
    ):
        return "Conferência / Anais de Evento"
    if any(
        k in v
        for k in (
            "lecture notes", "book", "springer series",
            "advances in", "handbook",
        )
    ):
        return "Livro / Série Editorial"
    if any(
        k in v
        for k in (
            "journal", "transactions", "magazine", "letters",
            "review", "revista", "cadernos", "boletim", "acta",
            "annals", "communications", "access", "sensors",
            "plos", "nature", "science", "frontiers", "applied sciences",
        )
    ):
        return "Periódico Científico"

    return "Outros / Não classificado"


def analisar_tipologia_por_veiculo(
    df_comp: pd.DataFrame,
) -> tuple[pd.DataFrame, dict[str, float | int]]:
    """Classifica a tipologia documental combinando metadado oficial e heurística.

    Args:
        df_comp: ``DataFrame`` da base completa.

    Returns:
        Tupla ``(tabela_tipologia, estatisticas_heuristica)``.
    """
    col_veiculo = detectar_coluna(
        df_comp, _COLUNAS_VEICULO_CANDIDATAS, obrigatoria=False
    )
    if not col_veiculo:
        return pd.DataFrame(), {}

    col_tipo = detectar_coluna(
        df_comp, ("tipo_documento", "tipo", "type"), obrigatoria=False
    )
    registros_tipologia: list[str] = []
    veiculos_por_tipo: dict[str, set[str]] = {}
    via_heuristica = 0

    for _, row in df_comp.iterrows():
        v_raw = limpar_texto_bibliografico(row[col_veiculo])
        t_raw = str(row[col_tipo]).strip() if col_tipo else ""
        if not t_raw or t_raw.lower() in _SENTINELAS_NORM:
            via_heuristica += 1
        cat = _classificar_tipologia_registro(v_raw, t_raw)
        registros_tipologia.append(cat)
        if v_raw:
            veiculos_por_tipo.setdefault(cat, set()).add(
                _normalizar_rotulo_minusculo(v_raw)
            )

    contagem = pd.Series(registros_tipologia).value_counts()
    total_corpus = max(len(df_comp), 1)
    linhas = [
        {
            "tipologia_documental": cat,
            "obras": int(qtd),
            "participacao_corpus_pct": round((qtd / total_corpus) * 100, 2),
            "veiculos_distintos": len(veiculos_por_tipo.get(cat, set())),
        }
        for cat, qtd in contagem.items()
    ]
    stats_tipologia: dict[str, float | int] = {
        "total_obras": len(df_comp),
        "classificadas_via_heuristica": via_heuristica,
        "taxa_inferencia_heuristica_pct": round(
            (via_heuristica / total_corpus) * 100, 2
        ),
    }
    return pd.DataFrame(linhas), stats_tipologia


def resumir_distribuicao_categorica(
    df_comp: pd.DataFrame,
    candidatas: list[str] | tuple[str, ...],
    top_n: int = 10,
) -> pd.DataFrame:
    """Sumariza a distribuição de frequências de uma coluna categórica.

    Args:
        df_comp: ``DataFrame`` da base completa.
        candidatas: Nomes candidatos da coluna categórica.
        top_n: Número máximo de categorias exibidas.

    Returns:
        ``DataFrame`` com contagens e percentuais de participação no corpus.
    """
    col = detectar_coluna(df_comp, candidatas, obrigatoria=False)
    if not col:
        return pd.DataFrame()
    serie = df_comp[col].astype(str).str.strip().replace("", "Não informado")
    contagem = serie.value_counts().head(top_n).reset_index()
    contagem.columns = [col, "registros"]
    contagem["participacao_pct"] = (
        (contagem["registros"] / max(len(df_comp), 1)) * 100
    ).round(2)
    return contagem


def analisar_idioma_estimado_titulos(
    df_comp: pd.DataFrame,
) -> tuple[pd.DataFrame, dict[str, float | int]]:
    """Estima o idioma dos registros combinando metadado oficial e heurística.

    Args:
        df_comp: ``DataFrame`` da base completa.

    Returns:
        Tupla ``(tabela_idiomas_estimados, estatisticas_inferencia)``.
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
        "en": "Inglês", "eng": "Inglês", "english": "Inglês",
        "inglês": "Inglês", "ingles": "Inglês",
        "pt": "Português", "por": "Português", "portuguese": "Português",
        "português": "Português", "portugues": "Português",
        "es": "Espanhol", "spa": "Espanhol", "spanish": "Espanhol",
        "espanhol": "Espanhol", "español": "Espanhol",
        "fr": "Francês", "fra": "Francês", "fre": "Francês",
        "french": "Francês", "francês": "Francês",
        "de": "Alemão", "deu": "Alemão", "ger": "Alemão",
        "german": "Alemão", "alemão": "Alemão",
    }

    cont_total: Counter[str] = Counter()
    cont_metadado: Counter[str] = Counter()
    cont_inferido: Counter[str] = Counter()
    recuperados_via_titulo = 0
    sem_metadado_oficial = 0

    for _, row in df_comp.iterrows():
        raw_meta = str(row[col_idioma]).strip().lower() if col_idioma else ""
        titulo_txt = (
            limpar_texto_bibliografico(row[col_titulo]) if col_titulo else ""
        )

        if raw_meta and raw_meta not in _SENTINELAS_NORM:
            idioma_final = mapa_iso.get(raw_meta, raw_meta.capitalize())
            cont_total[idioma_final] += 1
            cont_metadado[idioma_final] += 1
            continue

        sem_metadado_oficial += 1
        # Reaproveita detectar_idioma_predominante da camada base/.
        idioma_base = detectar_idioma_predominante(titulo_txt)
        idioma_inf = {
            "en": "Inglês",
            "pt": "Português",
            "es": "Espanhol",
        }.get(idioma_base, "Não identificado")
        cont_total[idioma_inf] += 1
        cont_inferido[idioma_inf] += 1
        if idioma_inf != "Não identificado":
            recuperados_via_titulo += 1

    total_corpus = max(len(df_comp), 1)
    linhas = [
        {
            "idioma_estimado": idioma,
            "registros_totais": int(qtd),
            "participacao_corpus_pct": round((qtd / total_corpus) * 100, 2),
            "via_metadado_oficial": int(cont_metadado[idioma]),
            "inferido_pelo_titulo": int(cont_inferido[idioma]),
        }
        for idioma, qtd in cont_total.most_common()
    ]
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
        df_comp: ``DataFrame`` da base completa.
        top_n: Número máximo de descritores retornados.

    Returns:
        ``DataFrame`` com colunas ``termo`` e ``frequencia``.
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
        if not str(bruto).strip():
            continue
        for item in re.split(r"[;|,]", str(bruto)):
            termo = _normalizar_rotulo_minusculo(item)
            if len(termo) > 2:
                contador[termo] += 1

    return pd.DataFrame(
        contador.most_common(top_n), columns=["termo", "frequencia"]
    )


def auditar_deduplicacao_log(df_dedup: pd.DataFrame) -> pd.DataFrame:
    """Sumariza os critérios/regras de remoção registrados no log de deduplicação.

    Args:
        df_dedup: ``DataFrame`` carregado de `01_deduplicacao_log.csv`.

    Returns:
        ``DataFrame`` com ocorrências e participação percentual por critério.
    """
    if df_dedup.empty:
        return pd.DataFrame()
    col_motivo = detectar_coluna(
        df_dedup,
        (
            "regra_match",
            "criterio",
            "motivo",
            "metodo",
            "regra",
            "tipo_duplicata",
        ),
        obrigatoria=False,
    )
    if not col_motivo:
        return pd.DataFrame()

    resumo = (
        df_dedup[col_motivo]
        .astype(str)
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



GLOSSARIO_CAMPOS_TABELAS: dict[str, str] = {
    "id_base": "Identificador da base ou fonte de busca conforme `00_base_busca.csv` / `datapackage.json`.",
    "nome_base": "Nome legível da base de busca enriquecido a partir do catálogo da Família 00.",
    "id_string": "Identificador da expressão booleana/string de busca conforme `00_string_busca.csv`.",
    "descricao_string": "Descrição ou eixo temático associado à string de busca no catálogo da Família 00.",
    "registros_brutos": "Total de linhas recuperadas na identificação bruta (`01_identificacao_bruta.csv`) antes da deduplicação.",
    "duplicatas_removidas": "Diferença não negativa entre registros brutos e únicos primários atribuídos ao grupo.",
    "registros_unicos_primarios": "Obras únicas atribuídas primariamente (primeiro token) ao grupo na base consolidada.",
    "participacao_primaria_pct": "Percentual de `registros_unicos_primarios` em relação ao total do corpus único.",
    "alcance_total_unicos": "Total de obras únicas em que o grupo aparece (considerando coocorrência multivalorada).",
    "alcance_corpus_pct": "Percentual de `alcance_total_unicos` em relação ao total do corpus único.",
    "taxa_duplicacao_pct": "Proporção percentual de duplicatas removidas em relação aos registros brutos do grupo.",
    "precisao_primaria_pct": "Razão percentual entre registros únicos primários e registros brutos recuperados pela string.",
    "criterio_deduplicacao": "Regra de correspondência registrada em `01_deduplicacao_log.csv` (ex.: `DOI_EXATO`, `TITULO_ANO_AUTOR`).",
    "ocorrencias": "Quantidade de pares duplicados removidos sob o critério ou termo indicado.",
    "participacao_pct": "Percentual de participação do item em relação ao total avaliado na tabela.",
    "campo": "Nome do atributo bibliográfico auditado entre pré e pós-enriquecimento.",
    "completude_bruta_pct": "Percentual de preenchimento não vazio na base bruta (`01_identificacao_bruta.csv`).",
    "completude_completa_pct": "Percentual de preenchimento não vazio na base consolidada (`01_identificacao_completa.csv`).",
    "ganho_pp": "Variação em pontos percentuais (p.p.) entre a completude completa e a bruta.",
    "status_acesso": "Modalidade padronizada de disponibilidade (acesso aberto, paywall/restrito ou não identificado).",
    "registros": "Quantidade de registros enquadrados na categoria ou indicador.",
    "indicador": "Métrica específica de identificação digital (DOI/URL) ou resposta HTTP auditada.",
    "com_doi": "Quantidade de obras únicas com identificador DOI válido no escopo do grupo.",
    "cobertura_doi_pct": "Percentual de `com_doi` sobre `alcance_total_unicos` do grupo.",
    "com_url": "Quantidade de obras únicas com URL HTTP/HTTPS preenchida no escopo do grupo.",
    "cobertura_url_pct": "Percentual de `com_url` sobre `alcance_total_unicos` do grupo.",
    "com_doi_ou_url": "Quantidade de obras únicas com ao menos um identificador digital (DOI ou URL).",
    "cobertura_doi_ou_url_pct": "Percentual de `com_doi_ou_url` sobre `alcance_total_unicos` do grupo.",
    "indicador_qualidade": "Regra de auditoria semântica ou estrutural aplicada à base completa.",
    "dimensao": "Dimensão DAMA/FAIR avaliada (Completude, Unicidade, Consistência ou Rastreabilidade).",
    "severidade": "Classificação de criticidade da pendência (Alta, Média ou Baixa).",
    "registros_afetados": "Total de registros da base completa que acionaram o indicador de qualidade.",
    "participacao_corpus_pct": "Percentual do item em relação ao total de registros da base completa.",
    "ano": "Ano de publicação em quatro dígitos (YYYY) dentro da janela temporal válida.",
    "publicacoes": "Quantidade de obras únicas válidas publicadas no ano.",
    "participacao_validos_pct": "Percentual do item em relação ao subconjunto de registros válidos (não nulos).",
    "acumulado_pct": "Soma acumulada de `participacao_validos_pct` ao longo da série ordenada.",
    "variacao_anual_pct": "Variação percentual interanual (YoY) em relação ao ano anterior (`-` no primeiro ano).",
    "idioma_estimado": "Idioma consolidado a partir do metadado oficial ou de heurística léxica sobre o título.",
    "registros_totais": "Total de obras atribuídas ao idioma na base completa.",
    "via_metadado_oficial": "Quantidade de registros cujo idioma veio preenchido na coluna de origem.",
    "inferido_pelo_titulo": "Quantidade de registros sem metadado oficial classificados por stopwords/heurística do título.",
    "tipologia_documental": "Categoria documental estimada (periódico, evento, repositório, livro ou não classificado).",
    "obras": "Quantidade de obras vinculadas à categoria ou ao autor.",
    "veiculos_distintos": "Quantidade de veículos de publicação distintos dentro da tipologia.",
    "veiculo_publicacao": "Nome normalizado do periódico, conferência, repositório ou fonte informada.",
    "acumulado_validos_pct": "Soma acumulada de `participacao_validos_pct` para medir concentração.",
    "periodo_publicacao": "Intervalo (`YYYY–YYYY`) ou ano único de ocorrência do veículo no corpus.",
    "autor": "Nome padronizado do autor extraído do campo `autores`.",
    "participacao_obras_validas_pct": "Percentual em relação ao total de obras com metadado válido na dimensão.",
    "periodo_atuacao": "Faixa temporal (`YYYY–YYYY`) ou ano único de produção do autor no corpus.",
    "obras_identificadas": "Lista resumida das obras associadas ao autor (título truncado e ano).",
    "configuracao_autoria": "Faixa de tamanho da equipe autoral (autoria única, pequena ou ampliada).",
    "termo": "Descritor ou palavra-chave normalizada extraída de `palavras_chave`.",
    "frequencia": "Número de ocorrências do descritor nos registros do corpus.",
    "palavra_titulo": "Token lexical relevante extraído do título após remoção de stopwords.",
    "palavra_resumo": "Token lexical relevante extraído do resumo após remoção de stopwords.",
    "ocorrencias_totais": "Total de vezes que o termo aparece somando todas as ocorrências no corpus.",
    "obras_presentes": "Quantidade de obras distintas que contêm o termo ao menos uma vez.",
    "cobertura_obras_validas_pct": "Percentual de `obras_presentes` sobre o total de obras com texto válido.",
}


def _formatar_glossario_campos(
    df: pd.DataFrame,
    campos_extras: list[str] | tuple[str, ...] | None = None,
) -> list[str]:
    """Monta explicações concisas dos campos presentes na tabela Markdown."""
    nomes = list(df.columns) if not df.empty else []
    if campos_extras:
        for campo in campos_extras:
            if campo not in nomes:
                nomes.append(campo)
    itens = [
        f"`{col}`: {GLOSSARIO_CAMPOS_TABELAS[col]}"
        for col in nomes
        if col in GLOSSARIO_CAMPOS_TABELAS
    ]
    if not itens:
        return []
    return ["  * **Campos da tabela:** " + "; ".join(itens)]


def _montar_bloco_rodape_tabela(
    df: pd.DataFrame,
    notas_dados: list[str] | None = None,
    campos_extras: list[str] | tuple[str, ...] | None = None,
) -> list[str]:
    """Formata rodapé informativo dinâmico + glossário de campos após uma tabela."""
    linhas: list[str] = ["* **Notas informativas e dicionário de campos:**"]
    if notas_dados:
        for nota in notas_dados:
            linhas.append(f"  * {nota}")
    linhas.extend(_formatar_glossario_campos(df, campos_extras=campos_extras))
    if len(linhas) == 1:
        return []
    return linhas


def _gerar_nota_bases(
    df_bases: pd.DataFrame, stats_bases: dict[str, float | int]
) -> list[str]:
    """Gera notas informativas a partir das métricas calculadas por base."""
    if df_bases.empty:
        return []
    lider = df_bases.sort_values("registros_brutos", ascending=False).iloc[0]
    total_bruto = int(df_bases["registros_brutos"].sum())
    total_dup = int(df_bases["duplicatas_removidas"].sum())
    return [
        (
            f"Base de maior volume bruto: **{lider['nome_base']}** "
            f"({int(lider['registros_brutos'])}/{total_bruto} brutos; "
            f"{lider['participacao_primaria_pct']}% de participação primária)."
        ),
        (
            f"Total de duplicatas inferidas por diferença entre bases: {total_dup}; "
            f"sobreposição inter-bases: {stats_bases.get('obras_multi_base', 0)} obra(s) "
            f"({stats_bases.get('taxa_sobreposicao_pct', 0.0)}%)."
        ),
    ]


def _gerar_nota_strings(
    df_strings: pd.DataFrame, stats_strings: dict[str, float | int]
) -> list[str]:
    """Gera notas informativas a partir do rendimento por string de busca."""
    if df_strings.empty:
        return []
    top_str = df_strings.sort_values(
        "registros_unicos_primarios", ascending=False
    ).iloc[0]
    return [
        (
            f"String de maior rendimento primário: **{top_str['id_string']}** "
            f"({int(top_str['registros_unicos_primarios'])} obras únicas; "
            f"precisão primária de {top_str['precisao_primaria_pct']}%)."
        ),
        (
            f"Sobreposição entre strings: {stats_strings.get('obras_multi_string', 0)} obra(s) "
            f"({stats_strings.get('taxa_sobreposicao_pct', 0.0)}%)."
        ),
    ]


def _gerar_nota_completude(df_completude: pd.DataFrame) -> list[str]:
    """Gera notas informativas sobre ganhos e perdas pós-enriquecimento."""
    if df_completude.empty:
        return []
    maior_ganho = df_completude.sort_values("ganho_pp", ascending=False).iloc[0]
    perdas = df_completude[df_completude["ganho_pp"] < 0]
    notas = [
        (
            f"Maior ganho de completude: **{maior_ganho['campo']}** "
            f"({maior_ganho['ganho_pp']:+.2f} p.p., de {maior_ganho['completude_bruta_pct']}% "
            f"para {maior_ganho['completude_completa_pct']}%)."
        )
    ]
    if not perdas.empty:
        desc_perdas = ", ".join(
            f"`{r['campo']}` ({r['ganho_pp']:+.2f} p.p.)"
            for _, r in perdas.iterrows()
        )
        notas.append(
            f"Campos com redução percentual após deduplicação/consolidação: {desc_perdas}."
        )
    return notas


def _gerar_nota_doi_grupo(df_doi: pd.DataFrame, rotulo_grupo: str) -> list[str]:
    """Gera notas informativas para tabelas de cobertura DOI/URL."""
    if df_doi.empty:
        return []
    media_doi = round(float(df_doi["cobertura_doi_pct"].mean()), 2)
    media_url = round(float(df_doi["cobertura_url_pct"].mean()), 2)
    sem_id = df_doi[df_doi["com_doi_ou_url"] == 0]
    notas = [
        (
            f"Cobertura média por {rotulo_grupo}: DOI {media_doi}% e URL {media_url}% "
            f"({len(df_doi)} grupo(s) avaliado(s))."
        )
    ]
    if not sem_id.empty:
        col_nome = "nome_base" if "nome_base" in df_doi.columns else "id_string"
        lista_sem = ", ".join(str(v) for v in sem_id[col_nome].tolist())
        notas.append(f"Grupos sem DOI nem URL registrados: {lista_sem}.")
    return notas


def _gerar_nota_diagnostico(
    df_diag: pd.DataFrame, stats_diag: dict[str, float | int]
) -> list[str]:
    """Gera notas informativas para o diagnóstico de qualidade."""
    if df_diag.empty:
        return []
    top_pend = df_diag.sort_values("registros_afetados", ascending=False).iloc[0]
    return [
        (
            f"Pendência mais frequente: **{top_pend['indicador_qualidade']}** "
            f"({int(top_pend['registros_afetados'])} registro(s), "
            f"{top_pend['participacao_corpus_pct']}% do corpus; severidade {top_pend['severidade']})."
        ),
        (
            f"Integridade plena: {stats_diag.get('obras_metadados_integros', 0)} obra(s) "
            f"({stats_diag.get('taxa_integridade_plena_pct', 0.0)}%) sem pendências essenciais."
        ),
    ]


def _gerar_nota_kw(df_kw: pd.DataFrame) -> list[str]:
    if df_kw.empty:
        return []
    topo = df_kw.iloc[0]
    termo = topo.get("termo", "N/A")
    freq = topo.get("frequencia", "N/A")
    return [f"Termo líder: {termo} ({freq} ocorrências)."]


def _gerar_nota_lexico(df_lex: pd.DataFrame, rotulo: str) -> list[str]:
    if df_lex.empty:
        return []
    if {"ocorrencias_totais", "obras_presentes", "cobertura_corpus_pct"}.issubset(df_lex.columns):
        topo = df_lex.iloc[0]
        return [
            (
                f"Resumo de {rotulo}: {topo['ocorrencias_totais']} ocorrências totais, "
                f"presentes em {topo['obras_presentes']} obras "
                f"({topo['cobertura_corpus_pct']}% do corpus)."
            )
        ]
    return _gerar_nota_kw(df_lex)


def _adicionar_nota_rodape_figura(
    fig: plt.Figure,
    texto_nota: str,
    y_pos: float = 0.012,
    fontsize: float = 7.4,
) -> None:
    """Adiciona nota informativa discreta no rodapé de uma figura Matplotlib."""
    fig.subplots_adjust(bottom=max(fig.subplotpars.bottom, 0.16))
    fig.text(
        0.01,
        y_pos,
        texto_nota,
        ha="left",
        va="bottom",
        fontsize=fontsize,
        color="#4A5568",
        style="italic",
        wrap=True,
    )


def _plotar_barra_horizontal(
    df: pd.DataFrame,
    col_y: str,
    col_x: str,
    cores: str | list[str],
    xlabel: str,
    titulo: str,
    caminho_saida: Path,
    rotulos: list[str],
    xlim_fator: float = 1.24,
    figsize: tuple[float, float] = (8.8, 4.8),
    handles_legenda: list[Patch] | None = None,
) -> None:
    """Helper compartilhado para renderizar gráficos de barras horizontais.

    Args:
        df: ``DataFrame`` ordenado com os dados do gráfico.
        col_y: Coluna usada no eixo vertical.
        col_x: Coluna numérica usada no comprimento das barras.
        cores: Cor única ou sequência de cores por barra.
        xlabel: Rótulo do eixo horizontal.
        titulo: Título principal do gráfico.
        caminho_saida: Caminho do arquivo PNG de destino.
        rotulos: Textos anotados ao lado de cada barra.
        xlim_fator: Multiplicador sobre o valor máximo para margem de rótulos.
        figsize: Dimensões ``(largura, altura)`` da figura em polegadas.
        handles_legenda: Elementos opcionais de legenda.
    """
    fig, ax = plt.subplots(figsize=figsize)
    bars = ax.barh(df[col_y], df[col_x], color=cores, height=0.58)
    ax.set_xlabel(xlabel)
    ax.set_title(titulo)
    ax.grid(axis="x", linestyle="--", alpha=0.4)

    for bar, texto in zip(bars, rotulos):
        w = bar.get_width()
        ax.text(
            w + max(float(df[col_x].max()), 1.0) * 0.012,
            bar.get_y() + bar.get_height() / 2,
            texto,
            va="center",
            fontsize=8.2,
        )

    if handles_legenda:
        ax.legend(handles=handles_legenda, frameon=False, loc="lower right")

    ax.set_xlim(0, max(float(df[col_x].max()), 1.0) * xlim_fator)
    plt.tight_layout()
    plt.savefig(caminho_saida)
    plt.close(fig)


def _plotar_heatmap_matriz(
    matriz: pd.DataFrame,
    xlabel: str,
    ylabel: str,
    titulo: str,
    caminho_saida: Path,
    labels_y: list[str] | None = None,
    figsize: tuple[float, float] = (8.5, 5.0),
) -> None:
    """Helper compartilhado para renderizar mapas de calor annotados.

    Args:
        matriz: Matriz pivotada com valores numéricos.
        xlabel: Rótulo do eixo horizontal.
        ylabel: Rótulo do eixo vertical.
        titulo: Título principal do mapa de calor.
        caminho_saida: Caminho do arquivo PNG de destino.
        labels_y: Rótulos customizados opcionais para o eixo vertical.
        figsize: Dimensões ``(largura, altura)`` da figura em polegadas.
    """
    fig, ax = plt.subplots(figsize=figsize)
    im = ax.imshow(matriz.values, cmap="Blues", aspect="auto")

    ax.set_xticks(range(len(matriz.columns)))
    ax.set_xticklabels(matriz.columns, rotation=30, ha="right")
    ax.set_yticks(range(len(matriz.index)))
    ax.set_yticklabels(
        labels_y if labels_y is not None else list(matriz.index)
    )
    if xlabel:
        ax.set_xlabel(xlabel)
    if ylabel:
        ax.set_ylabel(ylabel)
    ax.set_title(titulo)

    max_val = int(matriz.values.max()) if matriz.size else 0
    limite_cor = max_val * 0.55
    for i in range(len(matriz.index)):
        for j in range(len(matriz.columns)):
            val = int(matriz.values[i, j])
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
    plt.savefig(caminho_saida)
    plt.close(fig)


def plotar_tipologia_por_veiculo(
    df_tipologia: pd.DataFrame, pasta_figuras: Path = PASTA_FIGURAS
) -> None:
    """Gera gráfico de barras horizontais da tipologia documental por veículo.

    Args:
        df_tipologia: Tabela de tipologia documental calculada.
        pasta_figuras: Diretório de saída para o PNG.
    """
    if df_tipologia.empty:
        return
    df_plot = df_tipologia.sort_values("obras", ascending=True)
    rotulos = [
        f"{int(r['obras'])} ({r['participacao_corpus_pct']}% | {int(r['veiculos_distintos'])} veículos)"
        for _, r in df_plot.iterrows()
    ]
    _plotar_barra_horizontal(
        df_plot,
        "tipologia_documental",
        "obras",
        "#2E75B6",
        "Quantidade de Obras na Base Completa",
        "Tipologia Documental Estimada por Veículo de Publicação",
        pasta_figuras / "01_tipologia_por_veiculo.png",
        rotulos,
        xlim_fator=1.32,
        figsize=(8.8, max(3.8, len(df_plot) * 0.6)),
    )


def plotar_diagnostico_qualidade_metadados(
    df_diag: pd.DataFrame, pasta_figuras: Path = PASTA_FIGURAS
) -> None:
    """Gera gráfico horizontal do diagnóstico de qualidade por severidade.

    Args:
        df_diag: Tabela de indicadores de qualidade dos metadados.
        pasta_figuras: Diretório de saída para o PNG.
    """
    if df_diag.empty:
        return
    df_plot = df_diag.sort_values("registros_afetados", ascending=True)
    mapa_cores = {"Alta": "#C0392B", "Média": "#E67E22", "Baixa": "#2874A6"}
    cores = [mapa_cores.get(sev, "#7F8C8D") for sev in df_plot["severidade"]]
    rotulos = [
        f"{int(r['registros_afetados'])} ({r['participacao_corpus_pct']}%)"
        for _, r in df_plot.iterrows()
    ]
    handles = [
        Patch(facecolor="#C0392B", label="Severidade Alta"),
        Patch(facecolor="#E67E22", label="Severidade Média"),
        Patch(facecolor="#2874A6", label="Severidade Baixa"),
    ]
    _plotar_barra_horizontal(
        df_plot,
        "indicador_qualidade",
        "registros_afetados",
        cores,
        "Quantidade de Registros Afetados na Base Completa",
        "Diagnóstico de Qualidade dos Metadados (Base Completa)",
        pasta_figuras / "01_diagnostico_qualidade_metadados.png",
        rotulos,
        figsize=(9.5, max(4.4, len(df_plot) * 0.48)),
        handles_legenda=handles,
    )


def plotar_perfil_coautoria(
    df_coautoria: pd.DataFrame, pasta_figuras: Path = PASTA_FIGURAS
) -> None:
    """Gera gráfico horizontal das configurações de tamanho de equipe autoral.

    Args:
        df_coautoria: Tabela de distribuição por tamanho de equipe.
        pasta_figuras: Diretório de saída para o PNG.
    """
    if df_coautoria.empty:
        return
    df_plot = df_coautoria.iloc[::-1]
    rotulos = [
        f"{int(r['obras'])} ({r['participacao_obras_validas_pct']}%)"
        for _, r in df_plot.iterrows()
    ]
    _plotar_barra_horizontal(
        df_plot,
        "configuracao_autoria",
        "obras",
        ["#2F5597", "#2E75B6", "#1F4E78"][: len(df_plot)],
        "Número de Obras na Base Completa",
        "Perfil de Coautoria e Tamanho das Equipes (Família 01)",
        pasta_figuras / "01_perfil_coautoria.png",
        rotulos,
        figsize=(8.6, 3.8),
    )


def plotar_idioma_estimado_titulos(
    df_idioma_est: pd.DataFrame, pasta_figuras: Path = PASTA_FIGURAS
) -> None:
    """Gera gráfico empilhado de idiomas (metadado oficial vs. inferido).

    Args:
        df_idioma_est: Tabela de idiomas estimados e oficiais.
        pasta_figuras: Diretório de saída para o PNG.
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
    plt.savefig(pasta_figuras / "01_idioma_estimado_titulos.png")
    plt.close(fig)


def _plotar_cobertura_doi_url(
    df_plot: pd.DataFrame,
    col_rotulo_y: str,
    titulo: str,
    caminho_saida: Path,
) -> None:
    """Helper para gráficos comparativos de cobertura DOI e URL.

    Args:
        df_plot: ``DataFrame`` ordenado com colunas de cobertura de DOI e URL.
        col_rotulo_y: Coluna usada como rótulo no eixo vertical.
        titulo: Título do gráfico comparativo.
        caminho_saida: Caminho do arquivo PNG de saída.
    """
    fig, ax = plt.subplots(figsize=(9.2, max(4.2, len(df_plot) * 0.68)))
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
    ax.set_yticklabels(df_plot[col_rotulo_y])
    ax.set_xlabel("Percentual de Obras (%)")
    ax.set_xlim(0, 118)
    ax.set_title(titulo)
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
    plt.savefig(caminho_saida)
    plt.close(fig)


def plotar_doi_url_por_base(
    df_doi_base: pd.DataFrame, pasta_figuras: Path = PASTA_FIGURAS
) -> None:
    """Gera gráfico comparativo de cobertura percentual de DOI e URL por base.

    Args:
        df_doi_base: Tabela de cobertura de DOI/URL por base.
        pasta_figuras: Diretório de saída para o PNG.
    """
    if df_doi_base.empty:
        return
    df_plot = df_doi_base.sort_values("alcance_total_unicos", ascending=True)
    _plotar_cobertura_doi_url(
        df_plot,
        "nome_base",
        "Disponibilidade de DOI e URL por Base de Busca (Base Completa)",
        pasta_figuras / "01_doi_url_por_base.png",
    )


def plotar_doi_url_por_string(
    df_doi_str: pd.DataFrame, pasta_figuras: Path = PASTA_FIGURAS
) -> None:
    """Gera gráfico comparativo de cobertura percentual de DOI e URL por string.

    Args:
        df_doi_str: Tabela de cobertura de DOI/URL por string.
        pasta_figuras: Diretório de saída para o PNG.
    """
    if df_doi_str.empty:
        return
    df_plot = df_doi_str.sort_values("alcance_total_unicos", ascending=True)
    _plotar_cobertura_doi_url(
        df_plot,
        "id_string",
        "Disponibilidade de DOI e URL por String de Busca (Base Completa)",
        pasta_figuras / "01_doi_url_por_string.png",
    )


def plotar_veiculos_por_base(
    df_veic_base: pd.DataFrame, pasta_figuras: Path = PASTA_FIGURAS
) -> None:
    """Gera mapa de calor (heatmap) dos Top veículos por base de busca.

    Args:
        df_veic_base: Tabela de veículos cruzados por base.
        pasta_figuras: Diretório de saída para o PNG.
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
    _plotar_heatmap_matriz(
        matriz,
        "Base de Busca",
        "Veículo de Publicação",
        "Principais Veículos de Publicação × Base de Busca (Alcance)",
        pasta_figuras / "01_veiculos_por_base.png",
        labels_y=labels_y,
        figsize=(
            max(8.0, len(matriz.columns) * 1.25),
            max(4.8, len(matriz.index) * 0.45),
        ),
    )


def plotar_veiculos_por_string(
    df_veic_str: pd.DataFrame, pasta_figuras: Path = PASTA_FIGURAS
) -> None:
    """Gera mapa de calor (heatmap) dos Top veículos por string de busca.

    Args:
        df_veic_str: Tabela de veículos cruzados por string.
        pasta_figuras: Diretório de saída para o PNG.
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
    _plotar_heatmap_matriz(
        matriz,
        "String de Busca",
        "Veículo de Publicação",
        "Principais Veículos de Publicação × String de Busca (Alcance)",
        pasta_figuras / "01_veiculos_por_string.png",
        labels_y=labels_y,
        figsize=(
            max(8.0, len(matriz.columns) * 1.15),
            max(4.8, len(matriz.index) * 0.45),
        ),
    )


def plotar_anos_por_base(
    df_ano_base: pd.DataFrame, pasta_figuras: Path = PASTA_FIGURAS
) -> None:
    """Gera mapa de calor da distribuição anual por base de busca.

    Args:
        df_ano_base: Tabela de anos cruzados por base de busca.
        pasta_figuras: Diretório de saída para o PNG.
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
    _plotar_heatmap_matriz(
        matriz,
        "Base de Busca",
        "Ano de Publicação",
        "Obras Únicas por Ano de Publicação × Base de Busca (Alcance)",
        pasta_figuras / "01_anos_por_base.png",
        labels_y=matriz.index.astype(str).tolist(),
        figsize=(
            max(7.5, len(matriz.columns) * 1.25),
            max(4.4, len(matriz.index) * 0.55),
        ),
    )


def plotar_anos_por_string(
    df_ano_str: pd.DataFrame, pasta_figuras: Path = PASTA_FIGURAS
) -> None:
    """Gera mapa de calor da distribuição anual por string de busca.

    Args:
        df_ano_str: Tabela de anos cruzados por string de busca.
        pasta_figuras: Diretório de saída para o PNG.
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
    _plotar_heatmap_matriz(
        matriz,
        "String de Busca",
        "Ano de Publicação",
        "Obras Únicas por Ano de Publicação × String de Busca (Alcance)",
        pasta_figuras / "01_anos_por_string.png",
        labels_y=matriz.index.astype(str).tolist(),
        figsize=(
            max(7.5, len(matriz.columns) * 1.15),
            max(4.4, len(matriz.index) * 0.55),
        ),
    )


def plotar_palavras_resumos(
    df_resumos_kw: pd.DataFrame, pasta_figuras: Path = PASTA_FIGURAS
) -> None:
    """Gera gráfico horizontal das 15 palavras mais frequentes nos resumos.

    Args:
        df_resumos_kw: Tabela de frequência lexical dos resumos.
        pasta_figuras: Diretório de saída para o PNG.
    """
    if df_resumos_kw.empty:
        return
    df_top = df_resumos_kw.head(15).iloc[::-1]
    rotulos = [
        f"{int(r['obras_presentes'])} obras ({r['cobertura_corpus_pct']}%)"
        for _, r in df_top.iterrows()
    ]
    _plotar_barra_horizontal(
        df_top,
        "palavra_resumo",
        "obras_presentes",
        "#2E8B57",
        "Quantidade de Obras com o Termo no Resumo",
        "Top 15 Palavras Mais Frequentes nos Resumos (Família 01)",
        pasta_figuras / "01_top_palavras_resumos.png",
        rotulos,
        figsize=(8.8, 5.2),
    )


def plotar_palavras_titulos(
    df_titulos_kw: pd.DataFrame, pasta_figuras: Path = PASTA_FIGURAS
) -> None:
    """Gera gráfico horizontal das 15 palavras mais frequentes nos títulos.

    Args:
        df_titulos_kw: Tabela de frequência lexical dos títulos.
        pasta_figuras: Diretório de saída para o PNG.
    """
    if df_titulos_kw.empty:
        return
    df_top = df_titulos_kw.head(15).iloc[::-1]
    rotulos = [
        f"{int(r['obras_presentes'])} obras ({r['cobertura_corpus_pct']}%)"
        for _, r in df_top.iterrows()
    ]
    _plotar_barra_horizontal(
        df_top,
        "palavra_titulo",
        "obras_presentes",
        "#2E75B6",
        "Quantidade de Obras com o Termo no Título",
        "Top 15 Palavras Mais Frequentes nos Títulos (Família 01)",
        pasta_figuras / "01_top_palavras_titulos.png",
        rotulos,
        figsize=(8.8, 5.2),
    )


def plotar_strings_por_base(
    df_str_base: pd.DataFrame, pasta_figuras: Path = PASTA_FIGURAS
) -> None:
    """Gera mapa de calor de alcance cruzando base de busca e string.

    Args:
        df_str_base: Tabela de cruzamento entre bases e strings de busca.
        pasta_figuras: Diretório de saída para o PNG.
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
    _plotar_heatmap_matriz(
        matriz,
        "",
        "",
        "Obras Únicas Identificadas por String × Base de Busca (Alcance)",
        pasta_figuras / "01_strings_por_base.png",
        figsize=(
            max(7.5, len(matriz.columns) * 1.15),
            max(4.2, len(matriz.index) * 0.75),
        ),
    )


def plotar_prisma_bases(
    df_bases: pd.DataFrame, pasta_figuras: Path = PASTA_FIGURAS
) -> None:
    """Gera gráfico comparativo de registros brutos vs. únicos por base.

    Args:
        df_bases: Tabela de métricas PRISMA por base de busca.
        pasta_figuras: Diretório de saída para o PNG.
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
    plt.savefig(pasta_figuras / "01_prisma_identificacao_bases.png")
    plt.close(fig)


def plotar_rendimento_strings(
    df_strings: pd.DataFrame, pasta_figuras: Path = PASTA_FIGURAS
) -> None:
    """Gera gráfico comparativo de rendimento bruto vs. único por string.

    Args:
        df_strings: Tabela de rendimento por string de busca.
        pasta_figuras: Diretório de saída para o PNG.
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
    plt.savefig(pasta_figuras / "01_rendimento_strings.png")
    plt.close(fig)


def plotar_evolucao_temporal(
    df_tempo: pd.DataFrame, pasta_figuras: Path = PASTA_FIGURAS
) -> None:
    """Gera gráfico de colunas verticais da distribuição anual das publicações.

    Args:
        df_tempo: Tabela da série histórica anual.
        pasta_figuras: Diretório de saída para o PNG.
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
    plt.savefig(pasta_figuras / "01_evolucao_temporal.png")
    plt.close(fig)


def plotar_completude(
    df_comp_stats: pd.DataFrame, pasta_figuras: Path = PASTA_FIGURAS
) -> None:
    """Gera gráfico de barras agrupadas comparando completude pré e pós-enriquecimento.

    Args:
        df_comp_stats: Tabela comparativa de completude por campo.
        pasta_figuras: Diretório de saída para o PNG.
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
    plt.savefig(pasta_figuras / "01_completude_enriquecimento.png")
    plt.close(fig)


def plotar_acesso_aberto(
    df_oa: pd.DataFrame, pasta_figuras: Path = PASTA_FIGURAS
) -> None:
    """Gera gráfico horizontal de distribuição por status de acesso aberto.

    Args:
        df_oa: Tabela de distribuição por modalidade de acesso.
        pasta_figuras: Diretório de saída para o PNG.
    """
    if df_oa.empty:
        return
    df_plot = df_oa.sort_values("registros", ascending=True)
    cores = [
        "#2E8B57"
        if "Aberto" in s
        else ("#C0392B" if "Paywall" in s else "#95A5A6")
        for s in df_plot["status_acesso"]
    ]
    rotulos = [
        f"{int(r['registros'])} ({r['participacao_pct']}%)"
        for _, r in df_plot.iterrows()
    ]
    _plotar_barra_horizontal(
        df_plot,
        "status_acesso",
        "registros",
        cores,
        "Quantidade de Registros",
        "Disponibilidade do Texto Completo: Acesso Aberto vs. Paywall",
        pasta_figuras / "01_acesso_aberto.png",
        rotulos,
        figsize=(8.2, 4.0),
    )


def plotar_resolucao_links_doi(
    df_links: pd.DataFrame, pasta_figuras: Path = PASTA_FIGURAS
) -> None:
    """Gera gráfico horizontal de cobertura de DOIs e resolução HTTP de URLs.

    Args:
        df_links: Tabela de indicadores de DOI e status de links.
        pasta_figuras: Diretório de saída para o PNG.
    """
    if df_links.empty:
        return
    df_plot = df_links.iloc[::-1]
    rotulos = [
        f"{r['participacao_pct']}% ({int(r['registros'])})"
        for _, r in df_plot.iterrows()
    ]
    _plotar_barra_horizontal(
        df_plot,
        "indicador",
        "participacao_pct",
        "#2874A6",
        "Percentual do Corpus (%)",
        "Auditoria de Identificadores Digitais (DOI) e Resolução de Links",
        pasta_figuras / "01_resolucao_links_doi.png",
        rotulos,
        xlim_fator=1.15,
        figsize=(8.8, 4.2),
    )


def plotar_veiculos_publicacao(
    df_veiculos: pd.DataFrame, pasta_figuras: Path = PASTA_FIGURAS
) -> None:
    """Gera gráfico horizontal dos principais veículos de publicação.

    Args:
        df_veiculos: Tabela dos veículos de publicação mais frequentes.
        pasta_figuras: Diretório de saída para o PNG.
    """
    if df_veiculos.empty:
        return
    df_plot = df_veiculos.head(15).iloc[::-1].copy()
    df_plot["_label"] = [
        (nome[:52] + "...") if len(nome) > 55 else nome
        for nome in df_plot["veiculo_publicacao"]
    ]
    rotulos = [
        f"{int(r['registros'])} ({r['participacao_validos_pct']}%)"
        for _, r in df_plot.iterrows()
    ]
    _plotar_barra_horizontal(
        df_plot,
        "_label",
        "registros",
        "#1F4E78",
        "Número de Estudos Publicados",
        "Principais Veículos de Publicação na Base Completa (Família 01)",
        pasta_figuras / "01_top_veiculos_publicacao.png",
        rotulos,
        figsize=(9.5, 5.4),
    )


def plotar_autores_recorrentes(
    df_autores: pd.DataFrame, pasta_figuras: Path = PASTA_FIGURAS
) -> None:
    """Gera gráfico horizontal dos autores mais produtivos no corpus.

    Args:
        df_autores: Tabela dos autores mais recorrentes.
        pasta_figuras: Diretório de saída para o PNG.
    """
    if df_autores.empty:
        return
    df_plot = df_autores.head(15).iloc[::-1].copy()
    df_plot["_label"] = [
        (nome[:42] + "...") if len(nome) > 45 else nome
        for nome in df_plot["autor"]
    ]
    rotulos = [
        f"{int(r['obras'])} ({r['participacao_corpus_pct']}%)"
        for _, r in df_plot.iterrows()
    ]
    _plotar_barra_horizontal(
        df_plot,
        "_label",
        "obras",
        "#2F5597",
        "Número de Obras no Corpus",
        "Autores Mais Recorrentes na Base Completa (Família 01)",
        pasta_figuras / "01_top_autores_recorrentes.png",
        rotulos,
        figsize=(9.0, 5.2),
    )


def plotar_palavras_chave(
    df_kw: pd.DataFrame, pasta_figuras: Path = PASTA_FIGURAS
) -> None:
    """Gera gráfico horizontal das 15 palavras-chave/descritores mais frequentes.

    Args:
        df_kw: Tabela de palavras-chave mais frequentes.
        pasta_figuras: Diretório de saída para o PNG.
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
    plt.savefig(pasta_figuras / "01_top_palavras_chave.png")
    plt.close(fig)


def _formatar_caminho_relativo(caminho: Path) -> str:
    """Formata um caminho relativo a ``DIRETORIO_RAIZ`` quando aplicável.

    Args:
        caminho: Caminho a ser formatado.

    Returns:
        Caminho relativo em POSIX se estiver sob ``DIRETORIO_RAIZ``, senão
        caminho absoluto em POSIX.
    """
    try:
        return caminho.relative_to(DIRETORIO_RAIZ).as_posix()
    except ValueError:
        return caminho.as_posix()


def _secao_tabela_opcional(
    titulo: str,
    df: pd.DataFrame,
    linhas_intro: list[str] | None = None,
    msg_vazio: str | None = None,
    notas_rodape: list[str] | None = None,
    campos_extras: list[str] | tuple[str, ...] | None = None,
) -> list[str]:
    """Monta seção Markdown para uma tabela opcional ou fallback vazio.

    Args:
        titulo: Título de terceiro nível da seção Markdown.
        df: ``DataFrame`` da seção.
        linhas_intro: Linhas introdutórias opcionais exibidas antes da tabela.
        msg_vazio: Mensagem exibida quando o ``DataFrame`` está vazio.
        notas_rodape: Notas dinâmicas anexadas abaixo da tabela.
        campos_extras: Campos adicionais para constar no glossário da tabela.

    Returns:
        Lista de linhas Markdown da seção.
    """
    if df.empty:
        return [f"### {titulo}", msg_vazio, ""] if msg_vazio else []
    bloco = [f"### {titulo}"]
    if linhas_intro:
        bloco.extend(linhas_intro)
    bloco.extend(["", df.to_markdown(index=False)])
    rodape = _montar_bloco_rodape_tabela(
        df,
        notas_dados=notas_rodape,
        campos_extras=campos_extras,
    )
    if rodape:
        bloco.append("")
        bloco.extend(rodape)
    bloco.append("")
    return bloco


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
    artefatos_gerados: list[Path],
    caminho_saida: Path,
) -> None:
    """Consolida todas as tabelas e estatísticas em ``report/analise_familia_01.md``.

    Args:
        df_bruta: ``DataFrame`` da identificação bruta.
        df_comp: ``DataFrame`` da identificação completa.
        df_bases: Tabela de métricas PRISMA por base de busca.
        df_strings: Tabela de rendimento por string de busca.
        df_dedup_resumo: Resumo de critérios de deduplicação.
        df_completude: Tabela de completude pré e pós-enriquecimento.
        df_oa: Tabela de acesso aberto vs. restrito.
        df_links: Tabela de resolução de DOIs e links.
        df_tempo: Tabela da série temporal anual.
        stats_tempo: Estatísticas resumidas da distribuição anual.
        df_idiomas: Tabela de distribuição oficial de idiomas.
        df_tipos: Tabela de distribuição oficial de tipos documentais.
        df_veiculos: Tabela dos principais veículos de publicação.
        stats_veiculos: Estatísticas de concentração e dispersão de veículos.
        df_autores: Tabela dos autores mais recorrentes.
        stats_autores: Estatísticas de produtividade e transitoriedade autoral.
        df_kw: Tabela dos principais descritores/palavras-chave.
        stats_bases: Estatísticas de sobreposição entre bases.
        stats_strings: Estatísticas de sobreposição entre strings.
        df_str_base: Tabela de cruzamento entre strings e bases.
        df_titulos_kw: Tabela de frequência lexical dos títulos.
        df_resumos_kw: Tabela de frequência lexical dos resumos.
        df_autores_multiplas: Tabela de autores com duas ou mais obras.
        df_ano_str: Tabela de anos cruzados por string de busca.
        df_ano_base: Tabela de anos cruzados por base de busca.
        df_veic_str: Tabela de veículos cruzados por string de busca.
        df_veic_base: Tabela de veículos cruzados por base de busca.
        df_doi_str: Tabela de cobertura de DOI/URL por string.
        df_doi_base: Tabela de cobertura de DOI/URL por base.
        df_idioma_est: Tabela de idioma estimado combinando metadado e título.
        stats_idioma_est: Estatísticas da inferência de idioma.
        df_coautoria: Tabela de configurações de tamanho de equipe.
        stats_coautoria: Estatísticas descritivas de coautoria.
        df_diag_qualidade: Tabela de indicadores do diagnóstico de qualidade.
        stats_diag_qualidade: Resumo de integridade dos metadados.
        df_tipologia_veiculo: Tabela de tipologia documental por veículo.
        stats_tipologia_veiculo: Estatísticas de inferência de tipologia.
        artefatos_gerados: Lista de caminhos de artefatos produzidos.
        caminho_saida: Caminho de destino do relatório Markdown.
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
        *_montar_bloco_rodape_tabela(df_bases, notas_dados=_gerar_nota_bases(df_bases, stats_bases)),
        "",
    ]

    linhas.extend(
        _secao_tabela_opcional(
            "1.2 Rendimento e Alcance por String de Busca",
            df_strings,
            [
                f"- **Obras recuperadas por múltiplas strings simultaneamente:** {stats_strings['obras_multi_string']} ({stats_strings['taxa_sobreposicao_pct']}% do corpus único)",
            ],
        )
    )
    linhas.extend(
        _secao_tabela_opcional(
            "1.3 Strings com Obras Identificadas por Base de Busca",
            df_str_base,
        )
    )
    linhas.extend(
        _secao_tabela_opcional(
            "1.4 Critérios de Remoção de Duplicatas (`01_deduplicacao_log.csv`)",
            df_dedup_resumo,
        )
    )

    linhas.extend(
        [
            "## 2. Auditoria de Completude e Acessibilidade (Pré vs. Pós-Enriquecimento)",
            df_completude.to_markdown(index=False),
            "",
        ]
    )
    linhas.extend(
        _secao_tabela_opcional(
            "2.1 Disponibilidade (Acesso Aberto vs. Paywall)", df_oa
        )
    )
    linhas.extend(
        _secao_tabela_opcional(
            "2.2 Resolução de DOIs e Acessibilidade HTTP", df_links
        )
    )
    linhas.extend(
        _secao_tabela_opcional(
            "2.2.1 Disponibilidade de DOI e URL por String de Busca (Base Completa)",
            df_doi_str,
        )
    )
    linhas.extend(
        _secao_tabela_opcional(
            "2.2.2 Disponibilidade de DOI e URL por Base de Busca (Base Completa)",
            df_doi_base,
        )
    )
    linhas.extend(
        _secao_tabela_opcional(
            "2.3 Diagnóstico de Qualidade e Integridade dos Metadados (Base Completa)",
            df_diag_qualidade,
            [
                f"- **Obras com metadados essenciais 100% íntegros:** {stats_diag_qualidade['obras_metadados_integros']} ({stats_diag_qualidade['taxa_integridade_plena_pct']}% do corpus)",
                f"- **Obras com pelo menos uma pendência ou anomalia:** {stats_diag_qualidade['obras_com_alguma_pendencia']}",
            ],
        )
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

    linhas.extend(
        _secao_tabela_opcional(
            "3.1.1 Anos de Publicação por String de Busca", df_ano_str
        )
    )
    linhas.extend(
        _secao_tabela_opcional(
            "3.1.2 Anos de Publicação por Base de Busca", df_ano_base
        )
    )
    linhas.extend(
        _secao_tabela_opcional("3.2 Distribuição por Idioma", df_idiomas)
    )
    linhas.extend(
        _secao_tabela_opcional(
            "3.2.1 Distribuição Estimada por Idioma do Título (Base Completa)",
            df_idioma_est,
            [
                f"- **Registros sem metadado oficial de idioma:** {stats_idioma_est['sem_metadado_oficial']}",
                f"- **Registros classificados via heurística léxica do título:** {stats_idioma_est['recuperados_via_titulo']} ({stats_idioma_est['taxa_recuperacao_lacunas_pct']}% das lacunas)",
            ],
        )
    )
    linhas.extend(
        _secao_tabela_opcional(
            "3.3 Distribuição por Tipo de Documento", df_tipos
        )
    )
    linhas.extend(
        _secao_tabela_opcional(
            "3.3.1 Tipologia Documental Estimada por Veículo de Publicação (Base Completa)",
            df_tipologia_veiculo,
            [
                f"- **Registros classificados por inferência léxica do veículo:** {stats_tipologia_veiculo['classificadas_via_heuristica']} ({stats_tipologia_veiculo['taxa_inferencia_heuristica_pct']}% do corpus)",
            ],
        )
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
                "  * **Concentração (`acumulado_validos_pct`):** Mostra rapidamente se os 5 ou 10 primeiros veículos concentram uma parcela relevante do corpus.",
                "  * **Taxa de dispersão (`taxa_dispersao_pct`):** Indica a proporção de veículos que aparecem uma única vez.",
                "",
            ]
        )

    linhas.extend(
        _secao_tabela_opcional(
            "3.4.1 Veículos de Publicação por String de Busca (Base Completa)",
            df_veic_str,
        )
    )
    linhas.extend(
        _secao_tabela_opcional(
            "3.4.2 Veículos de Publicação por Base de Busca (Base Completa)",
            df_veic_base,
        )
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
            ]
        )
        linhas.extend(
            _secao_tabela_opcional(
                "3.5.1 Autores com Múltiplas Obras no Conjunto de Dados Completo",
                df_autores_multiplas,
                msg_vazio="_Nenhum autor com 2 ou mais obras identificado na base completa._",
            )
        )

    linhas.extend(
        _secao_tabela_opcional(
            "3.5.2 Perfil de Coautoria e Tamanho das Equipes (Base Completa)",
            df_coautoria,
            [
                f"- **Média de autores por obra:** {stats_coautoria['media_autores_obra']}",
                f"- **Mediana de autores por obra:** {stats_coautoria['mediana_autores_obra']}",
                f"- **Número máximo de autores em uma obra:** {stats_coautoria['max_autores_obra']}",
            ],
        )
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
        ]
    )
    if not df_kw.empty:
        linhas.extend(
            [
                *_montar_bloco_rodape_tabela(
                    df_kw,
                    notas_dados=_gerar_nota_lexico(df_kw, "palavras-chave/descritores"),
                ),
                "",
            ]
        )

    linhas.extend(
        [
            "### 3.7 Frequência de Palavras nos Títulos (Base Completa)",
            (
                df_titulos_kw.to_markdown(index=False)
                if not df_titulos_kw.empty
                else "_Sem títulos disponíveis._"
            ),
            "",
        ]
    )
    if not df_titulos_kw.empty:
        linhas.extend(
            [
                *_montar_bloco_rodape_tabela(
                    df_titulos_kw,
                    notas_dados=_gerar_nota_lexico(df_titulos_kw, "títulos"),
                ),
                "",
            ]
        )

    linhas.extend(
        [
            "### 3.8 Frequência de Palavras nos Resumos (Base Completa)",
            (
                df_resumos_kw.to_markdown(index=False)
                if not df_resumos_kw.empty
                else "_Sem resumos disponíveis._"
            ),
            "",
        ]
    )
    if not df_resumos_kw.empty:
        linhas.extend(
            [
                *_montar_bloco_rodape_tabela(
                    df_resumos_kw,
                    notas_dados=_gerar_nota_lexico(df_resumos_kw, "resumos"),
                ),
                "",
            ]
        )

    linhas.append("## 4. Artefatos Gerados")
    for caminho in artefatos_gerados:
        linhas.append(f"- `{_formatar_caminho_relativo(caminho)}`")

    salvar_texto_atomico("\n".join(linhas) + "\n", caminho_saida)


def _gerar_todas_figuras(
    pasta_figuras: Path,
    *,
    df_bases: pd.DataFrame,
    df_strings: pd.DataFrame,
    df_tempo: pd.DataFrame,
    df_completude: pd.DataFrame,
    df_oa: pd.DataFrame,
    df_links: pd.DataFrame,
    df_veiculos: pd.DataFrame,
    df_autores: pd.DataFrame,
    df_kw: pd.DataFrame,
    df_str_base: pd.DataFrame,
    df_titulos_kw: pd.DataFrame,
    df_resumos_kw: pd.DataFrame,
    df_ano_str: pd.DataFrame,
    df_ano_base: pd.DataFrame,
    df_veic_str: pd.DataFrame,
    df_veic_base: pd.DataFrame,
    df_doi_str: pd.DataFrame,
    df_doi_base: pd.DataFrame,
    df_idioma_est: pd.DataFrame,
    df_coautoria: pd.DataFrame,
    df_diag_qualidade: pd.DataFrame,
    df_tipologia_veiculo: pd.DataFrame,
) -> None:
    """Dispara a geração de todas as visualizações da Família 01.

    Args:
        pasta_figuras: Diretório de saída das figuras PNG.
        df_bases: Tabela de métricas PRISMA por base de busca.
        df_strings: Tabela de rendimento por string de busca.
        df_tempo: Tabela da série temporal anual.
        df_completude: Tabela comparativa de completude por campo.
        df_oa: Tabela de acesso aberto vs. restrito.
        df_links: Tabela de indicadores de DOI e links.
        df_veiculos: Tabela dos principais veículos de publicação.
        df_autores: Tabela dos autores mais recorrentes.
        df_kw: Tabela de palavras-chave mais frequentes.
        df_str_base: Tabela de cruzamento entre strings e bases.
        df_titulos_kw: Tabela de frequência lexical dos títulos.
        df_resumos_kw: Tabela de frequência lexical dos resumos.
        df_ano_str: Tabela de anos cruzados por string de busca.
        df_ano_base: Tabela de anos cruzados por base de busca.
        df_veic_str: Tabela de veículos cruzados por string de busca.
        df_veic_base: Tabela de veículos cruzados por base de busca.
        df_doi_str: Tabela de cobertura de DOI/URL por string.
        df_doi_base: Tabela de cobertura de DOI/URL por base.
        df_idioma_est: Tabela de idioma estimado por registro.
        df_coautoria: Tabela de perfil de coautoria.
        df_diag_qualidade: Tabela de diagnóstico de qualidade dos metadados.
        df_tipologia_veiculo: Tabela de tipologia documental por veículo.
    """
    plotar_prisma_bases(df_bases, pasta_figuras)
    plotar_rendimento_strings(df_strings, pasta_figuras)
    plotar_evolucao_temporal(df_tempo, pasta_figuras)
    plotar_completude(df_completude, pasta_figuras)
    plotar_acesso_aberto(df_oa, pasta_figuras)
    plotar_resolucao_links_doi(df_links, pasta_figuras)
    plotar_veiculos_publicacao(df_veiculos, pasta_figuras)
    plotar_autores_recorrentes(df_autores, pasta_figuras)
    plotar_palavras_chave(df_kw, pasta_figuras)
    plotar_strings_por_base(df_str_base, pasta_figuras)
    plotar_palavras_titulos(df_titulos_kw, pasta_figuras)
    plotar_palavras_resumos(df_resumos_kw, pasta_figuras)
    plotar_anos_por_string(df_ano_str, pasta_figuras)
    plotar_anos_por_base(df_ano_base, pasta_figuras)
    plotar_veiculos_por_string(df_veic_str, pasta_figuras)
    plotar_veiculos_por_base(df_veic_base, pasta_figuras)
    plotar_doi_url_por_string(df_doi_str, pasta_figuras)
    plotar_doi_url_por_base(df_doi_base, pasta_figuras)
    plotar_idioma_estimado_titulos(df_idioma_est, pasta_figuras)
    plotar_perfil_coautoria(df_coautoria, pasta_figuras)
    plotar_diagnostico_qualidade_metadados(df_diag_qualidade, pasta_figuras)
    plotar_tipologia_por_veiculo(df_tipologia_veiculo, pasta_figuras)


def executar(
    config: ConfigGlobal | None = None,
    dry_run: bool = False,
    *,
    caminhos_entrada: dict[str, Path] | None = None,
    pasta_dados: Path | None = None,
    pasta_figuras: Path | None = None,
    pasta_report: Path | None = None,
) -> ResultadoEtapa:
    """Executa a análise bibliométrica e PRISMA da Família 01.

    Args:
        config: Instância de configuração global; usa ``CONFIG`` quando ``None``.
        dry_run: Quando ``True``, executa sem persistir CSVs, figuras ou relatório.
        caminhos_entrada: Sobrescrita opcional de caminhos dos arquivos de entrada.
        pasta_dados: Diretório de saída das tabelas CSV resumidas.
        pasta_figuras: Diretório de saída das figuras PNG.
        pasta_report: Diretório de saída do relatório Markdown consolidado.

    Returns:
        Objeto ``ResultadoEtapa`` com métricas, alertas, erros e artefatos.
    """
    # Resolve globais em tempo de execução para respeitar patches e testes isolados.
    cfg = config if config is not None else CONFIG
    dir_dados = pasta_dados if pasta_dados is not None else PASTA_DADOS
    dir_figuras = pasta_figuras if pasta_figuras is not None else PASTA_FIGURAS
    dir_report = pasta_report if pasta_report is not None else PASTA_REPORT

    logger = obter_logger("analisar_identificacao", familia="01")
    resultado = ResultadoEtapa(
        etapa="analisar_identificacao",
        familia="01",
        dry_run=dry_run,
    )

    ano_minimo = cfg.get_int("ANO_MINIMO_VALIDO", ANO_MINIMO_PADRAO)
    ano_maximo = cfg.get_int("ANO_MAXIMO_VALIDO", ANO_MAXIMO_PADRAO)
    top_n_padrao = cfg.get_int("ANALISE_TOP_N_PADRAO", 15)
    top_n_lexico = cfg.get_int("ANALISE_TOP_N_LEXICO", 20)

    registrar_separador_etapa(
        logger,
        "Análise PRISMA e Perfil Bibliométrico — Família 01",
        dry_run=dry_run,
    )

    try:
        dados = carregar_dados(logger=logger, caminhos_override=caminhos_entrada)
    except FileNotFoundError as exc:
        resultado.registrar_erro(str(exc))
        resultado.mensagem = (
            "Análise da Família 01 abortada: artefato obrigatório ausente."
        )
        logger.error("%s", exc)
        return resultado
    except (OSError, pd.errors.EmptyDataError, ValueError) as exc:
        msg = f"Falha ao carregar bases da Família 01: {exc}"
        resultado.registrar_erro(msg)
        resultado.mensagem = (
            "Análise da Família 01 abortada por erro de leitura."
        )
        logger.error("%s", msg)
        return resultado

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
        dados["completa"], top_n=top_n_padrao
    )
    df_tempo, stats_tempo = analisar_distribuicao_anual(
        dados["completa"], ano_minimo=ano_minimo, ano_maximo=ano_maximo
    )
    df_autores, df_autores_multiplas, stats_autores = (
        analisar_autores_recorrentes(dados["completa"], top_n=top_n_padrao)
    )
    df_kw = extrair_top_palavras_chave(dados["completa"], top_n=top_n_lexico)
    df_str_base = analisar_strings_por_base(dados)
    df_titulos_kw = analisar_frequencia_palavras_titulos(
        dados["completa"], top_n=top_n_lexico
    )
    df_resumos_kw = analisar_frequencia_palavras_resumos(
        dados["completa"], top_n=top_n_lexico
    )
    df_ano_str = analisar_anos_por_string(
        dados, ano_minimo=ano_minimo, ano_maximo=ano_maximo
    )
    df_ano_base = analisar_anos_por_base(
        dados, ano_minimo=ano_minimo, ano_maximo=ano_maximo
    )
    df_veic_str = analisar_veiculos_por_string(
        dados, top_n_veiculos=top_n_padrao
    )
    df_veic_base = analisar_veiculos_por_base(
        dados, top_n_veiculos=top_n_padrao
    )
    df_doi_str = analisar_doi_url_por_string(dados)
    df_doi_base = analisar_doi_url_por_base(dados)
    df_idioma_est, stats_idioma_est = analisar_idioma_estimado_titulos(
        dados["completa"]
    )
    df_coautoria, stats_coautoria = analisar_perfil_coautoria(
        dados["completa"]
    )
    df_diag_qualidade, stats_diag_qualidade = (
        analisar_diagnostico_qualidade_metadados(
            dados, ano_minimo=ano_minimo, ano_maximo=ano_maximo
        )
    )
    df_tipologia_veiculo, stats_tipologia_veiculo = (
        analisar_tipologia_por_veiculo(dados["completa"])
    )

    total_bruto = len(dados["bruta"])
    total_unico = len(dados["completa"])
    total_dup = max(total_bruto - total_unico, 0)
    taxa_dup_global = round((total_dup / max(total_bruto, 1)) * 100, 2)

    resultado.registrar_metrica("registros_brutos", total_bruto)
    resultado.registrar_metrica("registros_unicos", total_unico)
    resultado.registrar_metrica("duplicatas_removidas", total_dup)
    resultado.registrar_metrica("taxa_duplicacao_pct", taxa_dup_global)
    resultado.registrar_metrica(
        "obras_multi_base", int(stats_bases.get("obras_multi_base", 0))
    )
    resultado.registrar_metrica(
        "obras_multi_string", int(stats_strings.get("obras_multi_string", 0))
    )
    resultado.registrar_metrica(
        "obras_metadados_integros",
        int(stats_diag_qualidade.get("obras_metadados_integros", 0)),
    )
    resultado.registrar_metrica(
        "taxa_integridade_plena_pct",
        float(stats_diag_qualidade.get("taxa_integridade_plena_pct", 0.0)),
    )
    resultado.registrar_metrica(
        "veiculos_distintos", int(stats_veiculos.get("veiculos_distintos", 0))
    )
    resultado.registrar_metrica(
        "autores_distintos", int(stats_autores.get("autores_distintos", 0))
    )

    pendencias_qualidade = int(
        stats_diag_qualidade.get("obras_com_alguma_pendencia", 0)
    )
    if pendencias_qualidade > 0:
        msg_qual = (
            f"{pendencias_qualidade} registro(s) apresentam alguma pendência de metadados na auditoria de qualidade."
        )
        resultado.registrar_alerta(msg_qual)
        logger.warning("%s", msg_qual)

    sem_ano = int(stats_tempo.get("sem_ano", 0))
    if sem_ano > 0:
        msg_ano = (
            f"{sem_ano} registro(s) estão sem ano válido no intervalo {ano_minimo}–{ano_maximo}."
        )
        resultado.registrar_alerta(msg_ano)
        logger.warning("%s", msg_ano)

    saidas_csv: tuple[tuple[str, pd.DataFrame], ...] = (
        ("resumo_01_prisma_bases.csv", df_bases),
        ("resumo_01_rendimento_strings.csv", df_strings),
        ("resumo_01_completude.csv", df_completude),
        ("resumo_01_veiculos_publicacao.csv", df_veiculos),
        ("resumo_01_distribuicao_anual.csv", df_tempo),
        ("resumo_01_autores_recorrentes.csv", df_autores),
        ("resumo_01_autores_multiplas_obras.csv", df_autores_multiplas),
        ("resumo_01_strings_por_base.csv", df_str_base),
        ("resumo_01_palavras_titulos.csv", df_titulos_kw),
        ("resumo_01_palavras_resumos.csv", df_resumos_kw),
        ("resumo_01_anos_por_string.csv", df_ano_str),
        ("resumo_01_anos_por_base.csv", df_ano_base),
        ("resumo_01_veiculos_por_string.csv", df_veic_str),
        ("resumo_01_veiculos_por_base.csv", df_veic_base),
        ("resumo_01_doi_url_por_string.csv", df_doi_str),
        ("resumo_01_doi_url_por_base.csv", df_doi_base),
        ("resumo_01_idioma_estimado_titulos.csv", df_idioma_est),
        ("resumo_01_perfil_coautoria.csv", df_coautoria),
        ("resumo_01_diagnostico_qualidade_metadados.csv", df_diag_qualidade),
        ("resumo_01_tipologia_por_veiculo.csv", df_tipologia_veiculo),
    )

    csvs_ativos = [
        (nome_arquivo, df_saida)
        for nome_arquivo, df_saida in saidas_csv
        if nome_arquivo == "resumo_01_prisma_bases.csv" or not df_saida.empty
    ]
    resultado.registrar_metrica("tabelas_csv_geradas", len(csvs_ativos))
    caminho_relatorio = dir_report / "analise_familia_01.md"

    if dry_run:
        for nome_arquivo, _ in csvs_ativos:
            resultado.registrar_artefato(dir_dados / nome_arquivo)
        resultado.registrar_artefato(caminho_relatorio)
        resultado.mensagem = (
            f"Simulação (dry-run) concluída: {total_unico} registros únicos analisados "
            f"({len(csvs_ativos)} tabelas CSV previstas)."
        )
        return resultado

    dir_dados.mkdir(parents=True, exist_ok=True)
    dir_report.mkdir(parents=True, exist_ok=True)
    dir_figuras.mkdir(parents=True, exist_ok=True)

    for nome_arquivo, df_saida in csvs_ativos:
        destino_csv = dir_dados / nome_arquivo
        salvar_csv_atomico(df_saida, destino_csv, criar_backup=False)
        resultado.registrar_artefato(destino_csv)

    antes_figuras = set(dir_figuras.glob("01_*.png"))
    _gerar_todas_figuras(
        dir_figuras,
        df_bases=df_bases,
        df_strings=df_strings,
        df_tempo=df_tempo,
        df_completude=df_completude,
        df_oa=df_oa,
        df_links=df_links,
        df_veiculos=df_veiculos,
        df_autores=df_autores,
        df_kw=df_kw,
        df_str_base=df_str_base,
        df_titulos_kw=df_titulos_kw,
        df_resumos_kw=df_resumos_kw,
        df_ano_str=df_ano_str,
        df_ano_base=df_ano_base,
        df_veic_str=df_veic_str,
        df_veic_base=df_veic_base,
        df_doi_str=df_doi_str,
        df_doi_base=df_doi_base,
        df_idioma_est=df_idioma_est,
        df_coautoria=df_coautoria,
        df_diag_qualidade=df_diag_qualidade,
        df_tipologia_veiculo=df_tipologia_veiculo,
    )

    depois_figuras = sorted(dir_figuras.glob("01_*.png"))
    for fig_path in depois_figuras:
        resultado.registrar_artefato(fig_path)
    novas_figuras = len(set(depois_figuras) - antes_figuras)
    resultado.registrar_metrica("figuras_geradas", len(depois_figuras))
    resultado.registrar_metrica("novas_figuras_criadas", novas_figuras)

    artefatos_para_relatorio = [Path(p) for p in resultado.artefatos_gerados]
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
        df_autores=df_autores,
        stats_autores=stats_autores,
        df_kw=df_kw,
        stats_bases=stats_bases,
        stats_strings=stats_strings,
        df_str_base=df_str_base,
        df_titulos_kw=df_titulos_kw,
        df_resumos_kw=df_resumos_kw,
        df_autores_multiplas=df_autores_multiplas,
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
        artefatos_gerados=artefatos_para_relatorio,
        caminho_saida=caminho_relatorio,
    )
    resultado.registrar_artefato(caminho_relatorio)

    if resultado.alertas:
        resultado.codigo_retorno = CodigoRetorno.ALERTA_NAO_BLOQUEANTE

    resultado.mensagem = (
        f"Análise da Família 01 concluída ({total_unico} registros únicos, "
        f"{len(csvs_ativos)} tabelas CSV, {len(depois_figuras)} figuras): "
        f"{_formatar_caminho_relativo(caminho_relatorio)}"
    )
    logger.info("%s", resultado.mensagem)
    return resultado


def main() -> None:
    """Ponto de entrada CLI seguindo o contrato padrão do pipeline."""
    parser = argparse.ArgumentParser(
        description="Análise PRISMA, auditoria de qualidade e perfil bibliométrico da Família 01."
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Executa todas as análises em memória sem gravar CSVs, figuras ou relatório.",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Emite o resultado estruturado da etapa em formato JSON.",
    )
    args = parser.parse_args()

    executar_cli_etapa(
        executar,
        etapa="analisar_identificacao",
        familia="01",
        dry_run=args.dry_run,
        emitir_json=args.json,
    )


if __name__ == "__main__":
    main()
