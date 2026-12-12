"""Gera gráficos bibliométricos e analíticos em alta resolução (300 DPI) para a RSL.

Este módulo lê as bases consolidadas das etapas de identificação, triagem e
extração da Revisão Sistemática da Literatura (protocolo PRISMA) e produz cinco
figuras prontas para publicação acadêmica utilizando ``matplotlib``.

As cinco visualizações geradas cobrem:
    1. Distribuição empilhada dos registros recuperados por string e base de
       dados (``fig1_distribuicao_bases_strings.png``).
    2. Distribuição horizontal dos motivos de exclusão na triagem inicial
       (``fig2_motivos_exclusao_triagem.png``).
    3. Categorização temática das obras triadas e filtro interseccional
       (``fig3_eixos_tematicos_interseccionalidade.png``).
    4. Evolução temporal dos estudos incluídos no corpus final entre 2016 e
       2026 (``fig4_evolucao_temporal_corpus.png``).
    5. Cobertura das quatro dimensões analíticas operacionais no corpus final
       (``fig5_dimensoes_analiticas_corpus.png``).

Entradas:
    - ``dados/01_identificacao_bruta.csv``: Registros brutos identificados.
    - ``dados/02_triagem_eixos_tematicos.csv``: Classificação temática na
      triagem.
    - ``dados/03_corpus_final_extracao.csv``: Corpus final extraído com anos e
      dimensões analíticas.

Saídas:
    - ``figuras/fig1_distribuicao_bases_strings.png``
    - ``figuras/fig2_motivos_exclusao_triagem.png``
    - ``figuras/fig3_eixos_tematicos_interseccionalidade.png``
    - ``figuras/fig4_evolucao_temporal_corpus.png``
    - ``figuras/fig5_dimensoes_analiticas_corpus.png``
"""

from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd

# Configuração visual acadêmica e de alta resolução (300 DPI)
plt.rcParams.update(
    {
        "font.family": "sans-serif",
        "font.sans-serif": ["DejaVu Sans", "Arial"],
        "font.size": 10,
        "axes.titlesize": 12,
        "axes.titleweight": "bold",
        "axes.labelsize": 10,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "figure.dpi": 300,
        "savefig.dpi": 300,
        "savefig.bbox": "tight",
    }
)

PALETA: tuple[str, ...] = (
    "#1B365D",
    "#2E6B9E",
    "#4A90E2",
    "#7FB3D5",
    "#D9822B",
    "#6C757D",
)

COLS_DIMENSOES: dict[str, str] = {
    "dim_1_representatividade": "Dim. 1: Representatividade e Protagonismo",
    "dim_2_descolonizacao": "Dim. 2: Descolonização Epistêmica e Curricular",
    "dim_3_vieses_alucinacoes": (
        "Dim. 3: Detecção de Vieses, Apagamentos e Alucinações"
    ),
    "dim_4_mediacao_docente": (
        "Dim. 4: Mediação Docente, Autoria e Transparência"
    ),
}

VALORES_NULOS_DIMENSAO: frozenset[str] = frozenset(
    {"", "N/A", "nan", "None", "-"}
)


def carregar_csv_seguro(caminho: str | Path) -> pd.DataFrame:
    """Carrega arquivo CSV em UTF-8 com detecção automática de separador.

    Args:
        caminho: Caminho para o arquivo CSV (separado por ``,`` ou ``;``).

    Returns:
        DataFrame carregado com codificação UTF-8.
    """
    return pd.read_csv(caminho, sep=None, engine="python", encoding="utf-8")


def gerar_graficos(
    diretorio_dados: str | Path = "dados",
    diretorio_saida: str | Path = "figuras",
) -> None:
    """Gera e salva os cinco gráficos analíticos e bibliométricos da RSL.

    Lê as tabelas das etapas de identificação, triagem e extração do corpus
    final e exporta cada figura como arquivo PNG em 300 DPI no diretório de
    saída especificado.

    Args:
        diretorio_dados: Diretório contendo os arquivos CSV de entrada da RSL.
        diretorio_saida: Diretório de destino para os arquivos PNG gerados.
    """
    pasta_dados = Path(diretorio_dados)
    pasta_saida = Path(diretorio_saida)
    pasta_saida.mkdir(parents=True, exist_ok=True)

    df_id = carregar_csv_seguro(pasta_dados / "01_identificacao_bruta.csv")
    df_tri = carregar_csv_seguro(
        pasta_dados / "02_triagem_eixos_tematicos.csv"
    )
    df_cor = carregar_csv_seguro(pasta_dados / "03_corpus_final_extracao.csv")

    # ---------------------------------------------------------
    # GRÁFICO 1: Distribuição por Base de Dados e String
    # ---------------------------------------------------------
    if "base_busca" in df_id.columns and "string_busca" in df_id.columns:
        tabela_base = pd.crosstab(df_id["string_busca"], df_id["base_busca"])
        fig, ax = plt.subplots(figsize=(8, 4.5))
        tabela_base.plot(
            kind="bar",
            stacked=True,
            ax=ax,
            color=list(PALETA[: len(tabela_base.columns)]),
            edgecolor="white",
        )
        ax.set_title(
            "Distribuição dos Registros Recuperados por String e Base de Dados"
        )
        ax.set_xlabel("Expressão de Busca (String)")
        ax.set_ylabel("Número de Registros (n)")
        ax.legend(title="Base de Dados", frameon=False)
        plt.xticks(rotation=0)

        for container in ax.containers:
            labels = [int(v) if v > 0 else "" for v in container.datavalues]
            ax.bar_label(
                container,
                labels=labels,
                label_type="center",
                color="white",
                fontweight="bold",
                fontsize=8.5,
            )

        plt.savefig(pasta_saida / "fig1_distribuicao_bases_strings.png")
        plt.close()

    # ---------------------------------------------------------
    # GRÁFICO 2: Motivos de Exclusão na Triagem Inicial
    # ---------------------------------------------------------
    if (
        "status_triagem" in df_id.columns
        and "motivo_exclusao" in df_id.columns
    ):
        excluidos = df_id[df_id["status_triagem"] == "Excluído"]
        contagem_motivos = (
            excluidos["motivo_exclusao"]
            .fillna("Não especificado")
            .value_counts()
            .sort_values(ascending=True)
        )

        fig, ax = plt.subplots(figsize=(8.5, 4.5))
        bars = ax.barh(
            contagem_motivos.index, contagem_motivos.values, color="#2E6B9E"
        )
        ax.set_title(
            f"Motivos de Exclusão na Triagem Inicial (n = {len(excluidos)})"
        )
        ax.set_xlabel("Quantidade de Registros Excluídos")
        ax.set_xlim(0, contagem_motivos.max() * 1.18)

        total_exc = len(excluidos)
        for bar in bars:
            largura = bar.get_width()
            pct = (largura / total_exc * 100) if total_exc > 0 else 0
            ax.text(
                largura + 1.5,
                bar.get_y() + bar.get_height() / 2,
                f"{int(largura)} ({pct:.1f}%)",
                va="center",
                fontsize=9,
            )

        plt.savefig(pasta_saida / "fig2_motivos_exclusao_triagem.png")
        plt.close()

    # ---------------------------------------------------------
    # GRÁFICO 3: Categorização Temática e Filtro Interseccional
    # ---------------------------------------------------------
    if "eixo_tematico" in df_tri.columns:
        fig, ax = plt.subplots(figsize=(8.5, 4.5))
        if "aprovado_interseccional" in df_tri.columns:
            tabela_eixos = pd.crosstab(
                df_tri["eixo_tematico"], df_tri["aprovado_interseccional"]
            )
            colunas_ord = [
                c for c in ["Sim", "Não"] if c in tabela_eixos.columns
            ]
            tabela_eixos = tabela_eixos[colunas_ord]
            tabela_eixos.plot(
                kind="barh",
                stacked=True,
                ax=ax,
                color=["#1B365D", "#A9CCE3"],
                edgecolor="white",
            )
            ax.legend(
                title="Articulação Interseccional (>= 2 eixos)",
                frameon=False,
                loc="lower right",
            )
        else:
            contagem_eixos = df_tri["eixo_tematico"].value_counts()
            contagem_eixos.plot(kind="barh", ax=ax, color="#1B365D")

        ax.set_title(
            f"Obras Triadas por Eixo Temático e Interseccionalidade (n = {len(df_tri)})"
        )
        ax.set_xlabel("Número de Publicações")
        ax.set_ylabel("")

        for container in ax.containers:
            labels = [int(v) if v > 0 else "" for v in container.datavalues]
            ax.bar_label(
                container,
                labels=labels,
                label_type="center",
                color="white",
                fontweight="bold",
                fontsize=9,
            )

        plt.savefig(pasta_saida / "fig3_eixos_tematicos_interseccionalidade.png")
        plt.close()

    # ---------------------------------------------------------
    # GRÁFICO 4: Evolução Temporal do Corpus Final (2016–2026)
    # ---------------------------------------------------------
    if "ano" in df_cor.columns:
        anos_validos = (
            pd.to_numeric(df_cor["ano"], errors="coerce").dropna().astype(int)
        )
        serie_anos = anos_validos.value_counts().reindex(
            range(2016, 2027), fill_value=0
        )

        fig, ax = plt.subplots(figsize=(8.5, 4))
        bars = ax.bar(
            serie_anos.index.astype(str),
            serie_anos.values,
            color="#1B365D",
            width=0.6,
        )
        ax.set_title(
            f"Distribuição Temporal dos Estudos Incluídos no Corpus Final (n = {len(df_cor)})"
        )
        ax.set_xlabel("Ano de Publicação")
        ax.set_ylabel("Número de Artigos")
        ax.set_ylim(0, max(serie_anos.values.max() + 2, 4))

        for bar in bars:
            altura = bar.get_height()
            if altura > 0:
                ax.text(
                    bar.get_x() + bar.get_width() / 2,
                    altura + 0.2,
                    f"{int(altura)}",
                    ha="center",
                    va="bottom",
                    fontweight="bold",
                    fontsize=9,
                )

        plt.savefig(pasta_saida / "fig4_evolucao_temporal_corpus.png")
        plt.close()

    # ---------------------------------------------------------
    # GRÁFICO 5: Cobertura das Quatro Dimensões Analíticas no Corpus Final
    # ---------------------------------------------------------
    presentes = [c for c in COLS_DIMENSOES if c in df_cor.columns]
    if presentes:
        contagens_dim: dict[str, int] = {}
        for col in presentes:
            validos = df_cor[col].dropna().astype(str).str.strip()
            validos = validos[~validos.isin(VALORES_NULOS_DIMENSAO)]
            contagens_dim[COLS_DIMENSOES[col]] = len(validos)

        fig, ax = plt.subplots(figsize=(8.5, 4.2))
        nomes = list(contagens_dim.keys())[::-1]
        valores = list(contagens_dim.values())[::-1]
        bars = ax.barh(nomes, valores, color="#2E6B9E", height=0.55)
        ax.set_title(
            f"Incidência das Dimensões Operacionais no Corpus Final (n = {len(df_cor)})"
        )
        ax.set_xlabel("Número de Estudos com Contribuição Explícita")
        ax.set_xlim(0, len(df_cor) * 1.18)

        for bar in bars:
            largura = bar.get_width()
            pct = (largura / len(df_cor) * 100) if len(df_cor) > 0 else 0
            ax.text(
                largura + 0.4,
                bar.get_y() + bar.get_height() / 2,
                f"{int(largura)}/{len(df_cor)} ({pct:.0f}%)",
                va="center",
                fontsize=9,
                fontweight="bold",
            )

        plt.savefig(pasta_saida / "fig5_dimensoes_analiticas_corpus.png")
        plt.close()

    print(
        f"[SUCESSO] Gráficos gerados em alta resolução (300 DPI) "
        f"na pasta '{pasta_saida}/'."
    )


if __name__ == "__main__":
    gerar_graficos()
