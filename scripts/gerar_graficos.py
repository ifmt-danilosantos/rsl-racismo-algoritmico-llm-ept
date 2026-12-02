import os
import pandas as pd
import matplotlib.pyplot as plt

# Configuração visual acadêmica e de alta resolução (300 DPI)
plt.rcParams.update({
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
    "savefig.bbox": "tight"
})

PALETA = ["#1B365D", "#2E6B9E", "#4A90E2", "#7FB3D5", "#D9822B", "#6C757D"]


def carregar_csv_seguro(caminho):
    """Carrega CSV em UTF-8 detectando automaticamente separador (',' ou ';')."""
    return pd.read_csv(caminho, sep=None, engine="python", encoding="utf-8")


def gerar_graficos(diretorio_dados="dados", diretorio_saida="figuras"):
    os.makedirs(diretorio_saida, exist_ok=True)

    df_id = carregar_csv_seguro(os.path.join(diretorio_dados, "01_identificacao_bruta.csv"))
    df_tri = carregar_csv_seguro(os.path.join(diretorio_dados, "02_triagem_eixos_tematicos.csv"))
    df_cor = carregar_csv_seguro(os.path.join(diretorio_dados, "03_corpus_final_extracao.csv"))

    # ---------------------------------------------------------
    # GRÁFICO 1: Distribuição por Base de Dados e String (n = 234)
    # ---------------------------------------------------------
    if "base_busca" in df_id.columns and "string_busca" in df_id.columns:
        tabela_base = pd.crosstab(df_id["string_busca"], df_id["base_busca"])
        fig, ax = plt.subplots(figsize=(8, 4.5))
        tabela_base.plot(kind="bar", stacked=True, ax=ax, color=PALETA[:len(tabela_base.columns)], edgecolor="white")
        ax.set_title("Distribuição dos Registros Recuperados por String e Base de Dados")
        ax.set_xlabel("Expressão de Busca (String)")
        ax.set_ylabel("Número de Registros (n)")
        ax.legend(title="Base de Dados", frameon=False)
        plt.xticks(rotation=0)

        for container in ax.containers:
            labels = [int(v) if v > 0 else "" for v in container.datavalues]
            ax.bar_label(container, labels=labels, label_type="center", color="white", fontweight="bold", fontsize=8.5)

        plt.savefig(os.path.join(diretorio_saida, "fig1_distribuicao_bases_strings.png"))
        plt.close()

    # ---------------------------------------------------------
    # GRÁFICO 2: Motivos de Exclusão na Triagem Inicial
    # ---------------------------------------------------------
    if "status_triagem" in df_id.columns and "motivo_exclusao" in df_id.columns:
        excluidos = df_id[df_id["status_triagem"] == "Excluído"]
        contagem_motivos = excluidos["motivo_exclusao"].fillna("Não especificado").value_counts().sort_values(ascending=True)

        fig, ax = plt.subplots(figsize=(8.5, 4.5))
        bars = ax.barh(contagem_motivos.index, contagem_motivos.values, color="#2E6B9E")
        ax.set_title(f"Motivos de Exclusão na Triagem Inicial (n = {len(excluidos)})")
        ax.set_xlabel("Quantidade de Registros Excluídos")
        ax.set_xlim(0, contagem_motivos.max() * 1.18)

        total_exc = len(excluidos)
        for bar in bars:
            largura = bar.get_width()
            pct = (largura / total_exc * 100) if total_exc > 0 else 0
            ax.text(largura + 1.5, bar.get_y() + bar.get_height() / 2,
                    f"{int(largura)} ({pct:.1f}%)", va="center", fontsize=9)

        plt.savefig(os.path.join(diretorio_saida, "fig2_motivos_exclusao_triagem.png"))
        plt.close()

    # ---------------------------------------------------------
    # GRÁFICO 3: Categorização Temática e Filtro Interseccional (n = 88)
    # ---------------------------------------------------------
    if "eixo_tematico" in df_tri.columns:
        fig, ax = plt.subplots(figsize=(8.5, 4.5))
        if "aprovado_interseccional" in df_tri.columns:
            tabela_eixos = pd.crosstab(df_tri["eixo_tematico"], df_tri["aprovado_interseccional"])
            colunas_ord = [c for c in ["Sim", "Não"] if c in tabela_eixos.columns]
            tabela_eixos = tabela_eixos[colunas_ord]
            tabela_eixos.plot(kind="barh", stacked=True, ax=ax, color=["#1B365D", "#A9CCE3"], edgecolor="white")
            ax.legend(title="Articulação Interseccional (>= 2 eixos)", frameon=False, loc="lower right")
        else:
            contagem_eixos = df_tri["eixo_tematico"].value_counts()
            contagem_eixos.plot(kind="barh", ax=ax, color="#1B365D")

        ax.set_title(f"Obras Triadas por Eixo Temático e Interseccionalidade (n = {len(df_tri)})")
        ax.set_xlabel("Número de Publicações")
        ax.set_ylabel("")

        for container in ax.containers:
            labels = [int(v) if v > 0 else "" for v in container.datavalues]
            ax.bar_label(container, labels=labels, label_type="center", color="white", fontweight="bold", fontsize=9)

        plt.savefig(os.path.join(diretorio_saida, "fig3_eixos_tematicos_interseccionalidade.png"))
        plt.close()

    # ---------------------------------------------------------
    # GRÁFICO 4: Evolução Temporal do Corpus Final (2016–2026)
    # ---------------------------------------------------------
    if "ano" in df_cor.columns:
        anos_validos = pd.to_numeric(df_cor["ano"], errors="coerce").dropna().astype(int)
        serie_anos = anos_validos.value_counts().reindex(range(2016, 2027), fill_value=0)

        fig, ax = plt.subplots(figsize=(8.5, 4))
        bars = ax.bar(serie_anos.index.astype(str), serie_anos.values, color="#1B365D", width=0.6)
        ax.set_title(f"Distribuição Temporal dos Estudos Incluídos no Corpus Final (n = {len(df_cor)})")
        ax.set_xlabel("Ano de Publicação")
        ax.set_ylabel("Número de Artigos")
        ax.set_ylim(0, max(serie_anos.values.max() + 2, 4))

        for bar in bars:
            altura = bar.get_height()
            if altura > 0:
                ax.text(bar.get_x() + bar.get_width() / 2, altura + 0.2,
                        f"{int(altura)}", ha="center", va="bottom", fontweight="bold", fontsize=9)

        plt.savefig(os.path.join(diretorio_saida, "fig4_evolucao_temporal_corpus.png"))
        plt.close()

    # ---------------------------------------------------------
    # GRÁFICO 5: Cobertura das Quatro Dimensões Analíticas no Corpus Final
    # ---------------------------------------------------------
    cols_dimensoes = {
        "dim_1_representatividade": "Dim. 1: Representatividade\ne Protagonismo",
        "dim_2_descolonizacao": "Dim. 2: Descolonização\nEpistêmica e Curricular",
        "dim_3_vieses_alucinacoes": "Dim. 3: Detecção de Vieses,\nApagamentos e Alucinações",
        "dim_4_mediacao_docente": "Dim. 4: Mediação Docente,\nAutoria e Transparência",
    }

    presentes = [c for c in cols_dimensoes if c in df_cor.columns]
    if presentes:
        contagens_dim = {}
        for col in presentes:
            validos = df_cor[col].dropna().astype(str).str.strip()
            validos = validos[~validos.isin(["", "N/A", "nan", "None", "-"])]
            contagens_dim[cols_dimensoes[col]] = len(validos)

        fig, ax = plt.subplots(figsize=(8.5, 4.2))
        nomes = list(contagens_dim.keys())[::-1]
        valores = list(contagens_dim.values())[::-1]
        bars = ax.barh(nomes, valores, color="#2E6B9E", height=0.55)
        ax.set_title(f"Incidência das Dimensões Operacionais no Corpus Final (n = {len(df_cor)})")
        ax.set_xlabel("Número de Estudos com Contribuição Explícita")
        ax.set_xlim(0, len(df_cor) * 1.18)

        for bar in bars:
            largura = bar.get_width()
            pct = (largura / len(df_cor) * 100) if len(df_cor) > 0 else 0
            ax.text(largura + 0.4, bar.get_y() + bar.get_height() / 2,
                    f"{int(largura)}/{len(df_cor)} ({pct:.0f}%)", va="center", fontsize=9, fontweight="bold")

        plt.savefig(os.path.join(diretorio_saida, "fig5_dimensoes_analiticas_corpus.png"))
        plt.close()

    print(f"[SUCESSO] Gráficos gerados em alta resolução (300 DPI) na pasta '{diretorio_saida}/'.")


if __name__ == "__main__":
    gerar_graficos()
