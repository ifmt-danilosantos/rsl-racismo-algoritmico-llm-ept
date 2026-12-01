import os
import pandas as pd


def executar_analises_brutas(
    caminho_csv="dados/01_identificacao_bruta.csv",
    caminho_corpus="dados/03_corpus_final_extracao.csv",
    caminho_saida="report/analise_bibliometrica_bruta.md",
):
    """Executa 4 análises bibliométricas e gera um relatório em Markdown."""
    df = pd.read_csv(caminho_csv, encoding="utf-8")

    # Verifica corpus final para taxa de conversão
    if os.path.exists(caminho_corpus):
        df_final = pd.read_csv(caminho_corpus, encoding="utf-8")
        ids_finais = set(df_final["id_ref"].astype(str).str.strip())
    else:
        ids_finais = set()

    df["no_corpus_final"] = df["id_ref"].astype(str).str.strip().isin(ids_finais)

    linhas_relatorio = [
        "# Análise Bibliométrica e Metodológica da Identificação Bruta (n = 234)\n",
        "Relatório gerado automaticamente a partir de `dados/01_identificacao_bruta.csv`.\n",
    ]

    # 1. Taxa de Precisão (Rendimento) por String de Busca
    linhas_relatorio.append("## 1. Taxa de Precisão (Rendimento) por String de Busca\n")
    rendimento = (
        df.groupby("string_busca")
        .agg(
            Total_Recuperado=("id_ref", "count"),
            Aprovados_Triagem=("status_triagem", lambda x: (x == "Aprovado").sum()),
            Excluidos_Triagem=("status_triagem", lambda x: (x == "Excluído").sum()),
            Incluidos_Corpus_Final=("no_corpus_final", "sum"),
        )
        .reset_index()
    )
    rendimento["Taxa_Aprovacao_Triagem (%)"] = (
        rendimento["Aprovados_Triagem"] / rendimento["Total_Recuperado"] * 100
    ).round(1)
    rendimento["Taxa_Conversao_Final (%)"] = (
        rendimento["Incluidos_Corpus_Final"] / rendimento["Total_Recuperado"] * 100
    ).round(1)
    linhas_relatorio.extend([rendimento.to_markdown(index=False), "\n"])

    # 2. Perfil do "Ruído" (Motivos de Exclusão)
    linhas_relatorio.append("## 2. Perfil do Ruído: Motivos de Exclusão\n")
    excluidos = df[df["status_triagem"] == "Excluído"].copy()
    excluidos["motivo_exclusao"] = excluidos["motivo_exclusao"].fillna("Não especificado")

    linhas_relatorio.append("### 2.1. Motivos de Exclusão por String de Busca\n")
    linhas_relatorio.append(
        pd.crosstab(excluidos["string_busca"], excluidos["motivo_exclusao"], margins=True, margins_name="Total").to_markdown()
    )
    linhas_relatorio.append("\n### 2.2. Motivos de Exclusão por Base de Dados\n")
    linhas_relatorio.append(
        pd.crosstab(excluidos["base_busca"], excluidos["motivo_exclusao"], margins=True, margins_name="Total").to_markdown()
    )
    linhas_relatorio.append("\n")

    # 3. Principais Veículos de Publicação (Lei de Bradford)
    linhas_relatorio.append("## 3. Principais Veículos de Publicação (Top 15 na Triagem Aprovada)\n")
    aprovados = df[df["status_triagem"] == "Aprovado"].copy()
    aprovados["veiculo_limpo"] = aprovados["veiculo_publicacao"].fillna("Não informado").str.strip()
    top_veiculos = aprovados["veiculo_limpo"].value_counts().head(15).reset_index()
    top_veiculos.columns = ["Veículo de Publicação", "Obras Aprovadas (n)"]
    top_veiculos["% do Total Aprovado"] = (top_veiculos["Obras Aprovadas (n)"] / len(aprovados) * 100).round(1)
    linhas_relatorio.extend([top_veiculos.to_markdown(index=False), "\n"])

    # 4. Curva de Produção Bruta vs. Triagem e Autores Recorrentes
    linhas_relatorio.append("## 4. Evolução Temporal (Bruta vs. Aprovados) e Autores Recorrentes\n")
    linhas_relatorio.append("### 4.1. Distribuição Anual (2016–2026)\n")
    df["ano_str"] = df["ano"].astype(str).str.strip()
    evolucao_ano = df.groupby("ano_str").agg(
        Total_Bruto=("id_ref", "count"),
        Aprovados_Triagem=("status_triagem", lambda x: (x == "Aprovado").sum()),
        Corpus_Final=("no_corpus_final", "sum"),
    ).reset_index().rename(columns={"ano_str": "Ano"})
    linhas_relatorio.extend([evolucao_ano.to_markdown(index=False), "\n"])

    linhas_relatorio.append("### 4.2. Autores Mais Recorrentes na Identificação Bruta (Top 15)\n")
    series_autores = df["autores"].dropna().str.split(";").explode().str.strip()
    series_autores = series_autores[series_autores != ""]
    top_autores = series_autores.value_counts().head(15).reset_index()
    top_autores.columns = ["Autor(a)", "Ocorrências na Busca Bruta (n)"]
    linhas_relatorio.extend([top_autores.to_markdown(index=False), "\n"])

    # Salva o arquivo de saída
    os.makedirs(os.path.dirname(caminho_saida), exist_ok=True)
    with open(caminho_saida, "w", encoding="utf-8") as f:
        f.write("\n".join(linhas_relatorio))

    print(f"Relatório gerado com sucesso em: {caminho_saida}")


if __name__ == "__main__":
    executar_analises_brutas()

