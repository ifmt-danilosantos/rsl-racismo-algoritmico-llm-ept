#!/usr/bin/env python3
"""Deduplica registros da identificação bruta da RSL (fluxograma PRISMA).

Este módulo consolida os registros coletados na etapa de identificação da
Revisão Sistemática da Literatura, eliminando duplicatas intra-base e
inter-bases antes da etapa de triagem, mantendo rastreabilidade completa dos
agrupamentos realizados.

O fluxo algorítmico de deduplicação compreende:
    1. Blocagem eficiente por DOI normalizado e por prefixo de título sem
       artigos iniciais (evitando comparações quadráticas exaustivas).
    2. Verificação de equivalência em três níveis: DOI exato, combinação de
       título + ano (±1 ano) + sobrenomes de autoria (similaridade >= 0.90) e
       título estrito (similaridade >= 0.96) quando faltam autores.
    3. Agrupamento transitivo via estrutura de conjuntos disjuntos
       (``UnionFind``) e eleição do registro canônico por escore de completude
       de metadados, herdando campos vazios dos registros duplicados.
    4. Exportação da base única, do log granular em CSV e do relatório
       auditável em Markdown para o fluxograma PRISMA.

Entradas:
    - ``dados/01_identificacao_bruta.csv`` (ou caminho via ``--entrada``)
    - ``datapackage.json`` (opcional, para resolução dinâmica de caminhos)

Saídas:
    - ``dados/01_identificacao_unica.csv`` (ou caminho via ``--saida``)
    - ``dados/01_deduplicacao_log.csv``
    - ``logs/relatorio_deduplicacao_prisma.md``
"""

from __future__ import annotations

import argparse
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
import re
import sys

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from base import (
    ARQUIVO_DEDUP_LOG_PADRAO,
    ARQUIVO_IDENTIFICACAO_BRUTA_PADRAO,
    ARQUIVO_IDENTIFICACAO_UNICA_PADRAO,
    DIRETORIO_RAIZ,
    PASTA_LOGS,
    UnionFind,
    calcular_similaridade_titulos,
    extrair_doi_puro,
    extrair_sobrenomes,
    limpar_texto_bibliografico,
    normalizar_ano,
    pontuar_completude_registro,
    remover_acentos,
    resolver_recurso_datapackage,
    salvar_csv_atomico,
    salvar_texto_atomico,
)

ARQUIVO_RELATORIO_MD: Path = PASTA_LOGS / "relatorio_deduplicacao_prisma.md"

COLUNAS_LOG_DEDUP: tuple[str, ...] = (
    "id_ref_duplicado",
    "id_ref_canonico",
    "tipo_duplicata",
    "base_duplicado",
    "base_canonico",
    "regra_match",
    "similaridade_titulo",
    "titulo_duplicado",
    "titulo_canonico",
)

CAMPOS_HERDAVEIS: tuple[str, ...] = (
    "autores",
    "ano",
    "veiculo_publicacao",
    "doi_ou_url",
    "resumo",
)


def resolver_caminhos(
    entrada_cli: str | None = None,
    saida_cli: str | None = None,
) -> tuple[Path, Path, Path]:
    """Resolve caminhos de entrada, saída única e log de deduplicação.

    Consulta ``datapackage.json`` para localizar dinamicamente os recursos
    ``01_identificacao_bruta``, ``01_identificacao_unica`` e
    ``01_deduplicacao_log``, usando os caminhos padrão como fallback e
    respeitando eventuais argumentos fornecidos via CLI.

    Args:
        entrada_cli: Caminho opcional via linha de comando para o CSV bruto.
        saida_cli: Caminho opcional via linha de comando para o CSV único.

    Returns:
        Tupla ``(arq_bruto, arq_unico, arq_log)`` com objetos ``Path``.
    """
    arq_bruto = resolver_recurso_datapackage(
        "01_identificacao_bruta", ARQUIVO_IDENTIFICACAO_BRUTA_PADRAO
    )
    arq_unico = resolver_recurso_datapackage(
        "01_identificacao_unica", ARQUIVO_IDENTIFICACAO_UNICA_PADRAO
    )
    arq_log = resolver_recurso_datapackage(
        "01_deduplicacao_log", ARQUIVO_DEDUP_LOG_PADRAO
    )

    if entrada_cli:
        p = Path(entrada_cli)
        arq_bruto = p if p.is_absolute() else DIRETORIO_RAIZ / p
    if saida_cli:
        p = Path(saida_cli)
        arq_unico = p if p.is_absolute() else DIRETORIO_RAIZ / p

    return arq_bruto, arq_unico, arq_log


def _norm_basico(texto: str | None) -> str:
    """Normaliza texto removendo acentos, pontuação e caixa alta."""
    if not texto or pd.isna(texto):
        return ""
    sem_acento = remover_acentos(str(texto).lower())
    return re.sub(r"[^a-z0-9\s]", " ", sem_acento).strip()


def _chave_prefixo_titulo(titulo: str) -> str:
    """Gera chave de blocagem removendo artigos iniciais comuns.

    Evita falhas de agrupamento quando uma base indexa o título com artigo
    definido/indefinido inicial (ex.: ``"The ..."`` ou ``"A ..."``) e outra
    base o omite.

    Args:
        titulo: Título da referência bibliográfica.

    Returns:
        Prefixo normalizado de até 18 caracteres sem artigos iniciais.
    """
    norm = re.sub(r"\s+", " ", _norm_basico(titulo))
    norm_sem_artigo = re.sub(
        r"^(?:o|a|os|as|um|uma|the|an|el|la|los|las)\s+", "", norm
    )
    return norm_sem_artigo[:18]


def extrair_marcadores_seriados(titulo: str) -> set[str]:
    """Detecta indicadores de partes, volumes, edições ou anos no título.

    Utilizado como barreira de segurança para impedir que partes distintas
    de uma mesma série (ex.: ``"Parte 1"`` vs. ``"Parte 2"``) sejam fundidas.

    Args:
        titulo: Título da referência bibliográfica.

    Returns:
        Conjunto de marcadores seriais normalizados identificados.
    """
    t = _norm_basico(titulo)
    padroes = (
        r" (?:parte|part|pt|vol|volume|v|etapa|fase|capitulo|cap|ed|edicao|tomo|t)\s*([ivxlcdm]+|\d+) ",
        r" ([ivxlcdm]{1,5}|\d{1,2})\s*(?:parte|etapa|fase|edicao) ",
        r" (20\d{2}) ",
    )
    marcadores: set[str] = set()
    for padrao in padroes:
        for m in re.finditer(padrao, t):
            marcadores.add(m.group(0).strip())
    return marcadores


def verificar_duplicata(
    r1: dict[str, str], r2: dict[str, str]
) -> tuple[bool, str, float]:
    """Avalia se dois registros representam a mesma obra bibliográfica.

    Aplica regras hierárquicas de correspondência:
        1. ``DOI_EXATO``: ambos possuem DOI válido e idêntico.
        2. ``TITULO_ANO_AUTOR``: ausência de conflito de série/ano (±1 ano),
           interseção de sobrenomes e similaridade de título >= ``0.90``.
        3. ``TITULO_ESTRITO``: quando falta autoria em ao menos um registro,
           exige similaridade de título >= ``0.96``.

    Args:
        r1: Primeiro registro bibliográfico.
        r2: Segundo registro bibliográfico.

    Returns:
        Tupla ``(eh_duplicata, regra_match, similaridade_titulo)``.
    """
    doi1 = extrair_doi_puro(r1.get("doi_ou_url", ""))
    doi2 = extrair_doi_puro(r2.get("doi_ou_url", ""))

    # 1. Match exato por DOI
    if doi1 and doi2:
        if doi1 == doi2:
            return True, "DOI_EXATO", 1.0
        return False, "", 0.0

    t1 = limpar_texto_bibliografico(r1.get("titulo", ""))
    t2 = limpar_texto_bibliografico(r2.get("titulo", ""))
    if not t1 or not t2:
        return False, "", 0.0

    # Bloqueio de séries/volumes/anos no título
    if extrair_marcadores_seriados(t1) != extrair_marcadores_seriados(t2):
        return False, "", 0.0

    # Verificação de ano (±1 ano de tolerância)
    ano1 = re.sub(r"\D", "", normalizar_ano(r1.get("ano", "")))
    ano2 = re.sub(r"\D", "", normalizar_ano(r2.get("ano", "")))
    if len(ano1) == 4 and len(ano2) == 4:
        if abs(int(ano1) - int(ano2)) > 1:
            return False, "", 0.0

    sim = calcular_similaridade_titulos(t1, t2)
    sob1 = extrair_sobrenomes(r1.get("autores", ""))
    sob2 = extrair_sobrenomes(r2.get("autores", ""))

    # 2. Match por Título + Autor
    if sob1 and sob2:
        if sob1.intersection(sob2) and sim >= 0.90:
            return True, "TITULO_ANO_AUTOR", sim
        return False, "", sim

    # 3. Match estrito apenas por título (quando falta autor em um dos lados)
    if sim >= 0.96:
        return True, "TITULO_ESTRITO", sim

    return False, "", sim


def agrupar_duplicatas(
    registros: list[dict[str, str]],
) -> tuple[dict[int, list[int]], dict[tuple[int, int], tuple[str, float]]]:
    """Executa blocagem e agrupamento transitivo via ``UnionFind``.

    Args:
        registros: Lista de dicionários extraídos do CSV bruto.

    Returns:
        Tupla ``(clusters, pares_detectados)`` mapeando cada raiz de cluster
        aos índices agrupados e cada par validado à sua regra e similaridade.
    """
    n = len(registros)
    uf = UnionFind(n)
    pares_detectados: dict[tuple[int, int], tuple[str, float]] = {}

    indice_doi: dict[str, list[int]] = defaultdict(list)
    indice_prefixo: dict[str, list[int]] = defaultdict(list)

    for i, reg in enumerate(registros):
        doi = extrair_doi_puro(reg.get("doi_ou_url", ""))
        if doi:
            indice_doi[doi].append(i)
        chave_pref = _chave_prefixo_titulo(reg.get("titulo", ""))
        if len(chave_pref) >= 12:
            indice_prefixo[chave_pref].append(i)

    candidatos_pares: set[tuple[int, int]] = set()
    for indice in (indice_doi, indice_prefixo):
        for grupo in indice.values():
            for idx_a in range(len(grupo)):
                for idx_b in range(idx_a + 1, len(grupo)):
                    candidatos_pares.add((grupo[idx_a], grupo[idx_b]))

    for i, j in sorted(candidatos_pares):
        eh_dup, regra, sim = verificar_duplicata(registros[i], registros[j])
        if eh_dup:
            uf.union(i, j)
            pares_detectados[(i, j)] = (regra, sim)

    clusters: dict[int, list[int]] = defaultdict(list)
    for i in range(n):
        clusters[uf.find(i)].append(i)

    return clusters, pares_detectados


def consolidar_clusters(
    registros: list[dict[str, str]],
    clusters: dict[int, list[int]],
    pares_detectados: dict[tuple[int, int], tuple[str, float]],
) -> tuple[list[dict[str, str]], list[dict[str, str]]]:
    """Elege o registro canônico de cada cluster, herda campos e gera o log.

    Args:
        registros: Lista completa dos registros brutos.
        clusters: Mapeamento ``raiz -> indices`` produzido por
            ``agrupar_duplicatas``.
        pares_detectados: Pares diretamente pareados com regra e similaridade.

    Returns:
        Tupla ``(registros_unicos, logs_duplicatas)``.
    """
    registros_unicos: list[dict[str, str]] = []
    logs_duplicatas: list[dict[str, str]] = []

    for _, indices in sorted(clusters.items(), key=lambda item: item[1][0]):
        indices_ordenados = sorted(
            indices,
            key=lambda idx: (
                pontuar_completude_registro(registros[idx])[0],
                -idx,
            ),
            reverse=True,
        )
        idx_canon = indices_ordenados[0]
        canon = dict(registros[idx_canon])

        bases_cluster: list[str] = []
        ids_duplicados: list[str] = []

        for idx_membro in indices:
            base_m = limpar_texto_bibliografico(
                registros[idx_membro].get("base_busca", "")
            )
            if base_m and base_m not in bases_cluster:
                bases_cluster.append(base_m)

        for idx_dup in indices_ordenados[1:]:
            dup = registros[idx_dup]
            ids_duplicados.append(dup["id_ref"])

            for campo in CAMPOS_HERDAVEIS:
                if not limpar_texto_bibliografico(
                    canon.get(campo, "")
                ) and limpar_texto_bibliografico(dup.get(campo, "")):
                    canon[campo] = dup[campo]

            par_key = (min(idx_canon, idx_dup), max(idx_canon, idx_dup))
            regra_usada, sim_usada = pares_detectados.get(
                par_key, ("TRANSITIVO_CLUSTER", 1.0)
            )
            base_canon = limpar_texto_bibliografico(
                canon.get("base_busca", "")
            )
            base_dup = limpar_texto_bibliografico(dup.get("base_busca", ""))
            mesma_base = base_canon.lower() == base_dup.lower()

            logs_duplicatas.append(
                {
                    "id_ref_duplicado": dup["id_ref"],
                    "id_ref_canonico": canon["id_ref"],
                    "tipo_duplicata": (
                        "INTRA_BASE" if mesma_base else "INTER_BASES"
                    ),
                    "base_duplicado": base_dup,
                    "base_canonico": base_canon,
                    "regra_match": regra_usada,
                    "similaridade_titulo": f"{sim_usada:.4f}",
                    "titulo_duplicado": limpar_texto_bibliografico(
                        dup.get("titulo", "")
                    ),
                    "titulo_canonico": limpar_texto_bibliografico(
                        canon.get("titulo", "")
                    ),
                }
            )

        canon["bases_encontradas"] = "; ".join(bases_cluster)
        canon["ids_duplicados_agrupados"] = "; ".join(ids_duplicados)
        registros_unicos.append(canon)

    return registros_unicos, logs_duplicatas


def gerar_relatorio_markdown(
    df_bruto: pd.DataFrame,
    df_unico: pd.DataFrame,
    df_log: pd.DataFrame,
    logs_duplicatas: list[dict[str, str]],
    arq_bruto: Path,
    arq_unico: Path,
) -> None:
    """Gera o relatório auditável de deduplicação em Markdown para o PRISMA."""
    agora = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    total_bruto = len(df_bruto)
    total_unicos = len(df_unico)
    total_removidos = len(df_log)
    qtd_intra = sum(
        1 for x in logs_duplicatas if x["tipo_duplicata"] == "INTRA_BASE"
    )
    qtd_inter = sum(
        1 for x in logs_duplicatas if x["tipo_duplicata"] == "INTER_BASES"
    )

    contagem_por_base = (
        df_bruto["base_busca"]
        .apply(limpar_texto_bibliografico)
        .value_counts()
        .to_dict()
        if "base_busca" in df_bruto.columns and not df_bruto.empty
        else {}
    )

    linhas_md = [
        "# Relatório Auditável de Deduplicação (Fluxograma PRISMA)",
        "",
        f"- **Data/Hora da Execução:** `{agora}`",
        f"- **Total de registros identificados nas bases (`{arq_bruto.name}`):** `{total_bruto}`",
        f"- **Registros duplicados removidos antes da triagem:** `{total_removidos}` "
        f"(`{qtd_inter}` inter-bases | `{qtd_intra}` intra-base)",
        f"- **Registros únicos rastreados (`{arq_unico.name}`):** `{total_unicos}`",
        "",
        "## 1. Identificação por Base de Dados (Topo do Fluxograma PRISMA)",
        "",
        "| Base de Busca | Registros Identificados (`n`) |",
        "| :--- | :---: |",
    ]
    if contagem_por_base:
        for base, qtd in contagem_por_base.items():
            linhas_md.append(f"| {base or 'Não informada'} | {qtd} |")
    else:
        linhas_md.append("| _Nenhum registro na base bruta_ | 0 |")

    linhas_md.extend(
        [
            "",
            "## 2. Resumo por Regra de Deduplicação",
            "",
            "| Regra Aplicada | Duplicatas Removidas |",
            "| :--- | :---: |",
        ]
    )
    contagem_regras = (
        df_log["regra_match"].value_counts().to_dict()
        if not df_log.empty
        else {}
    )
    if contagem_regras:
        for regra, qtd in contagem_regras.items():
            linhas_md.append(f"| `{regra}` | {qtd} |")
    else:
        linhas_md.append("| _Nenhuma duplicata detectada_ | 0 |")

    salvar_texto_atomico("\n".join(linhas_md) + "\n", ARQUIVO_RELATORIO_MD)


def main() -> None:
    """Orquestra a deduplicação do corpus bruto e gera artefatos PRISMA."""
    parser = argparse.ArgumentParser(
        description=(
            "Deduplica 01_identificacao_bruta.csv gerando "
            "01_identificacao_unica.csv e log PRISMA."
        )
    )
    parser.add_argument(
        "--entrada",
        type=str,
        default=None,
        help=(
            "Caminho alternativo para o CSV bruto "
            "(padrão: dados/01_identificacao_bruta.csv)."
        ),
    )
    parser.add_argument(
        "--saida",
        type=str,
        default=None,
        help=(
            "Caminho alternativo para o CSV único "
            "(padrão: dados/01_identificacao_unica.csv)."
        ),
    )
    args = parser.parse_args()

    arq_bruto, arq_unico, arq_log_csv = resolver_caminhos(
        args.entrada, args.saida
    )
    if not arq_bruto.exists():
        raise FileNotFoundError(f"Arquivo bruto não encontrado: {arq_bruto}")

    df = pd.read_csv(arq_bruto, sep=",", encoding="utf-8", dtype=str).fillna("")
    if "id_ref" in df.columns:
        df["id_ref"] = df["id_ref"].str.strip()

    colunas_base = list(df.columns)
    for col_extra in ("bases_encontradas", "ids_duplicados_agrupados"):
        if col_extra not in colunas_base:
            colunas_base.append(col_extra)

    registros: list[dict[str, str]] = df.to_dict(orient="records")
    clusters, pares_detectados = agrupar_duplicatas(registros)
    registros_unicos, logs_duplicatas = consolidar_clusters(
        registros, clusters, pares_detectados
    )

    df_unico = pd.DataFrame(registros_unicos, columns=colunas_base)
    salvar_csv_atomico(df_unico, arq_unico)

    df_log = pd.DataFrame(logs_duplicatas, columns=COLUNAS_LOG_DEDUP)
    salvar_csv_atomico(df_log, arq_log_csv)

    gerar_relatorio_markdown(
        df_bruto=df,
        df_unico=df_unico,
        df_log=df_log,
        logs_duplicatas=logs_duplicatas,
        arq_bruto=arq_bruto,
        arq_unico=arq_unico,
    )

    print(
        f"Deduplicação concluída: {len(df)} brutos -> {len(df_unico)} únicos "
        f"({len(df_log)} duplicatas removidas)."
    )
    print(
        f"Arquivos gerados: - {arq_unico} - {arq_log_csv} - {ARQUIVO_RELATORIO_MD}"
    )


if __name__ == "__main__":
    main()
