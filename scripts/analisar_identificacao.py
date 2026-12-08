#!/usr/bin/env python3
"""
Análise exploratória, bibliométrica e PRISMA da Família 01 (Identificação).
Lê:
  - datapackage.json
  - dados/00_base_busca.csv
  - dados/00_string_busca.csv
  - dados/01_identificacao_bruta.csv
  - dados/01_identificacao_completa.csv
  - logs/01_deduplicacao_log.csv
Gera:
  - report/analise_familia_01.md
  - figuras/01_prisma_identificacao_bases.png
  - figuras/01_evolucao_temporal.png
  - figuras/01_completude_enriquecimento.png
  - figuras/01_top_palavras_chave.png
"""

from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path
import pandas as pd
import matplotlib.pyplot as plt


ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "dados"
LOGS_DIR = ROOT / "logs"
REPORT_DIR = ROOT / "report"
FIG_DIR = ROOT / "figuras"

REPORT_DIR.mkdir(parents=True, exist_ok=True)
FIG_DIR.mkdir(parents=True, exist_ok=True)

plt.rcParams.update({
    "font.sans-serif": "DejaVu Sans",
    "axes.edgecolor": "#CCCCCC",
    "axes.linewidth": 0.8,
    "figure.dpi": 300,
})


def carregar_dados() -> dict[str, pd.DataFrame]:
    arquivos = {
        "bases": DATA_DIR / "00_base_busca.csv",
        "strings": DATA_DIR / "00_string_busca.csv",
        "bruta": DATA_DIR / "01_identificacao_bruta.csv",
        "completa": DATA_DIR / "01_identificacao_completa.csv",
    }
    dados = {}
    for chave, caminho in arquivos.items():
        if not caminho.exists():
            raise FileNotFoundError(f"Arquivo obrigatório não encontrado: {caminho}")
        dados[chave] = pd.read_csv(caminho, dtype=str).fillna("")

    log_dedup = LOGS_DIR / "01_deduplicacao_log.csv"
    dados["dedup"] = pd.read_csv(log_dedup, dtype=str).fillna("") if log_dedup.exists() else pd.DataFrame()
    return dados


def normalizar_coluna_base(df: pd.DataFrame) -> str:
    for candidata in ["id_base", "base_busca", "base", "fonte"]:
        if candidata in df.columns:
            return candidata
    raise KeyError(f"Nenhuma coluna de identificação de base encontrada em: {list(df.columns)}")


def normalizar_coluna_ano(df: pd.DataFrame) -> str:
    for candidata in ["ano", "year", "ano_publicacao"]:
        if candidata in df.columns:
            return candidata
    raise KeyError(f"Nenhuma coluna de ano encontrada em: {list(df.columns)}")


def calcular_metricas_prisma(dados: dict[str, pd.DataFrame]) -> pd.DataFrame:
    df_bruta = dados["bruta"]
    df_comp = dados["completa"]
    df_bases = dados["bases"]

    col_base_b = normalizar_coluna_base(df_bruta)
    col_base_c = normalizar_coluna_base(df_comp)

    bruta_cnt = df_bruta.groupby(col_base_b).size().rename("registros_brutos")
    comp_cnt = df_comp.groupby(col_base_c).size().rename("registros_unicos")

    tabela = pd.concat([bruta_cnt, comp_cnt], axis=1).fillna(0).astype(int).reset_index()
    tabela.rename(columns={tabela.columns[0]: "id_base"}, inplace=True)

    if "id_base" in df_bases.columns and "nome_base" in df_bases.columns:
        tabela = tabela.merge(df_bases[["id_base", "nome_base"]], on="id_base", how="left")
        tabela["nome_base"] = tabela["nome_base"].fillna(tabela["id_base"])
    else:
        tabela["nome_base"] = tabela["id_base"]

    tabela["duplicatas_removidas"] = (tabela["registros_brutos"] - tabela["registros_unicos"]).clip(lower=0)
    tabela["taxa_duplicacao_pct"] = (
        (tabela["duplicatas_removidas"] / tabela["registros_brutos"].replace(0, pd.NA)) * 100
    ).fillna(0).round(2)
    tabela["participacao_final_pct"] = (
        (tabela["registros_unicos"] / max(len(df_comp), 1)) * 100
    ).round(2)

    return tabela.sort_values(by="registros_brutos", ascending=False)


def calcular_completude(df_bruta: pd.DataFrame, df_comp: pd.DataFrame) -> pd.DataFrame:
    campos_alvo = ["doi", "titulo", "autores", "ano", "periodico", "resumo", "palavras_chave", "url", "idioma"]
    linhas = []
    for campo in campos_alvo:
        if campo not in df_comp.columns:
            continue
        pct_comp = (df_comp[campo].str.strip().ne("").mean()) * 100
        pct_bruta = (
            (df_bruta[campo].str.strip().ne("").mean()) * 100
            if campo in df_bruta.columns
            else 0.0
        )
        linhas.append({
            "campo": campo,
            "completude_bruta_pct": round(pct_bruta, 2),
            "completude_completa_pct": round(pct_comp, 2),
            "ganho_pp": round(pct_comp - pct_bruta, 2),
        })
    return pd.DataFrame(linhas)


def extrair_top_palavras_chave(df_comp: pd.DataFrame, top_n: int = 20) -> pd.DataFrame:
    col_kw = next((c for c in ["palavras_chave", "keywords", "descritores"] if c in df_comp.columns), None)
    if not col_kw:
        return pd.DataFrame(columns=["termo", "frequencia"])

    contador: Counter[str] = Counter()
    for bruto in df_comp[col_kw]:
        if not bruto.strip():
            continue
        itens = re.split(r"[;|,]", bruto)
        for item in itens:
            termo = re.sub(r"\s+", " ", item.strip().lower())
            if len(termo) > 2:
                contador[termo] += 1

    return pd.DataFrame(contador.most_common(top_n), columns=["termo", "frequencia"])


def plotar_prisma_bases(df_prisma: pd.DataFrame) -> None:
    df_plot = df_prisma.sort_values("registros_brutos", ascending=True)
    fig, ax = plt.subplots(figsize=(9, 4.8))

    y = range(len(df_plot))
    ax.barh(y, df_plot["registros_brutos"], color="#B0C4DE", label="Registros Brutos Recuperados")
    ax.barh(y, df_plot["registros_unicos"], color="#1F4E78", label="Registros Únicos (Pós-Deduplicação)")

    ax.set_yticks(list(y))
    ax.set_yticklabels(df_plot["nome_base"])
    ax.set_xlabel("Número de Registros")
    ax.set_title("Família 01 — Recuperação Bruta vs. Registros Únicos por Base de Dados")
    ax.legend(frameon=False, loc="lower right")
    ax.grid(axis="x", linestyle="--", alpha=0.4)

    for idx, (_, row) in enumerate(df_plot.iterrows()):
        ax.text(
            row["registros_brutos"] + 1.5,
            idx,
            f"{row['registros_unicos']}/{row['registros_brutos']}",
            va="center",
            fontsize=8.5,
            color="#222222",
        )

    ax.set_xlim(0, df_plot["registros_brutos"].max() * 1.18)
    plt.tight_layout()
    plt.savefig(FIG_DIR / "01_prisma_identificacao_bases.png")
    plt.close(fig)


def plotar_evolucao_temporal(df_comp: pd.DataFrame) -> pd.DataFrame:
    col_ano = normalizar_coluna_ano(df_comp)
    anos_validos = pd.to_numeric(df_comp[col_ano], errors="coerce").dropna().astype(int)
    anos_validos = anos_validos[(anos_validos >= 2015) & (anos_validos <= 2026)]

    serie = anos_validos.value_counts().sort_index()
    df_tempo = serie.reset_index()
    df_tempo.columns = ["ano", "publicacoes"]

    fig, ax = plt.subplots(figsize=(8.5, 4.2))
    bars = ax.bar(df_tempo["ano"].astype(str), df_tempo["publicacoes"], color="#2E75B6", width=0.6)
    ax.set_title("Distribuição Temporal dos Estudos Identificados (Família 01)")
    ax.set_xlabel("Ano de Publicação")
    ax.set_ylabel("Quantidade de Estudos")
    ax.grid(axis="y", linestyle="--", alpha=0.4)

    for bar in bars:
        h = bar.get_height()
        ax.text(bar.get_x() + bar.get_width() / 2, h + 0.5, f"{int(h)}", ha="center", va="bottom", fontsize=9)

    ax.set_ylim(0, df_tempo["publicacoes"].max() * 1.15)
    plt.tight_layout()
    plt.savefig(FIG_DIR / "01_evolucao_temporal.png")
    plt.close(fig)
    return df_tempo


def plotar_completude(df_comp_stats: pd.DataFrame) -> None:
    fig, ax = plt.subplots(figsize=(8.5, 4.5))
    x = range(len(df_comp_stats))
    width = 0.38

    ax.bar([i - width / 2 for i in x], df_comp_stats["completude_bruta_pct"], width=width, color="#A6A6A6", label="Base Bruta (01_bruta)")
    ax.bar([i + width / 2 for i in x], df_comp_stats["completude_completa_pct"], width=width, color="#2E8B57", label="Base Enriquecida (01_completa)")

    ax.set_xticks(list(x))
    ax.set_xticklabels(df_comp_stats["campo"], rotation=25, ha="right")
    ax.set_ylabel("Preenchimento (%)")
    ax.set_ylim(0, 112)
    ax.set_title("Impacto do Pipeline de Enriquecimento na Completude dos Metadados")
    ax.legend(frameon=False, loc="upper right")
    ax.grid(axis="y", linestyle="--", alpha=0.4)

    plt.tight_layout()
    plt.savefig(FIG_DIR / "01_completude_enriquecimento.png")
    plt.close(fig)


def plotar_palavras_chave(df_kw: pd.DataFrame) -> None:
    if df_kw.empty:
        return
    df_top = df_kw.head(15).iloc[::-1]
    fig, ax = plt.subplots(figsize=(8.5, 5.2))
    ax.barh(df_top["termo"], df_top["frequencia"], color="#3B6998")
    ax.set_xlabel("Frequência nas Publicações")
    ax.set_title("Top 15 Descritores / Palavras-Chave na Etapa de Identificação")
    ax.grid(axis="x", linestyle="--", alpha=0.4)
    plt.tight_layout()
    plt.savefig(FIG_DIR / "01_top_palavras_chave.png")
    plt.close(fig)


def gerar_relatorio_markdown(
    df_bruta: pd.DataFrame,
    df_comp: pd.DataFrame,
    df_prisma: pd.DataFrame,
    df_tempo: pd.DataFrame,
    df_completude: pd.DataFrame,
    df_kw: pd.DataFrame,
) -> None:
    total_bruto = len(df_bruta)
    total_unico = len(df_comp)
    total_dup = total_bruto - total_unico
    taxa_dup_global = (total_dup / max(total_bruto, 1)) * 100

    linhas = [
        "# Relatório Analítico — Família 01 (Identificação e Enriquecimento)",
        "",
        "## 1. Síntese PRISMA (Etapa de Identificação)",
        f"- **Registros recuperados nas bases de dados (`01_identificacao_bruta.csv`):** {total_bruto}",
        f"- **Registros duplicados removidos:** {total_dup} ({taxa_dup_global:.2f}%)",
        f"- **Registros únicos consolidados (`01_identificacao_completa.csv`):** {total_unico}",
        "",
        "### Distribuição por Base de Busca",
        df_prisma.to_markdown(index=False),
        "",
        "## 2. Qualidade e Completude dos Metadados (Pré vs. Pós-Enriquecimento)",
        df_completude.to_markdown(index=False),
        "",
        "## 3. Distribuição Temporal",
        df_tempo.to_markdown(index=False),
        "",
        "## 4. Top 20 Descritores / Palavras-Chave",
        df_kw.to_markdown(index=False) if not df_kw.empty else "_Sem palavras-chave disponíveis._",
        "",
        "## 5. Artefatos Gráficos Gerados",
        "- `figuras/01_prisma_identificacao_bases.png`",
        "- `figuras/01_evolucao_temporal.png`",
        "- `figuras/01_completude_enriquecimento.png`",
        "- `figuras/01_top_palavras_chave.png`",
    ]

    (REPORT_DIR / "analise_familia_01.md").write_text("\n".join(linhas), encoding="utf-8")


def main() -> None:
    dados = carregar_dados()
    df_prisma = calcular_metricas_prisma(dados)
    df_completude = calcular_completude(dados["bruta"], dados["completa"])
    df_kw = extrair_top_palavras_chave(dados["completa"], top_n=20)

    plotar_prisma_bases(df_prisma)
    df_tempo = plotar_evolucao_temporal(dados["completa"])
    plotar_completude(df_completude)
    plotar_palavras_chave(df_kw)

    gerar_relatorio_markdown(
        df_bruta=dados["bruta"],
        df_comp=dados["completa"],
        df_prisma=df_prisma,
        df_tempo=df_tempo,
        df_completude=df_completude,
        df_kw=df_kw,
    )
    print("Análise da Família 01 concluída com sucesso.")


if __name__ == "__main__":
    main()
