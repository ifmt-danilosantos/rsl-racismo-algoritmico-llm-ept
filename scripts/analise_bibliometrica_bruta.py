"""Executa análises bibliométricas e metodológicas sobre a identificação bruta.

Este módulo integra o pipeline da Revisão Sistemática da Literatura (RSL) no
protocolo PRISMA, processando os registros brutos identificados nas bases de
dados para avaliar a eficácia da estratégia de busca e a composição inicial
do corpus.

As quatro dimensões analíticas consolidadas no relatório final são:
    1. Taxa de precisão (rendimento) e conversão por string de busca.
    2. Perfil do ruído (distribuição dos motivos de exclusão por string e base).
    3. Principais veículos de publicação entre os aprovados (Lei de Bradford).
    4. Curva temporal de produção (2016–2026) e autores mais recorrentes.

Entradas:
    - ``dados/01_identificacao_bruta.csv``: Base bruta com decisões de triagem.
    - ``dados/03_corpus_final_extracao.csv``: Corpus final aprovado (opcional,
      utilizado para calcular a taxa de conversão ponta a ponta).

Saídas:
    - ``report/analise_bibliometrica_bruta.md``: Relatório técnico em Markdown
      com tabelas comparativas e indicadores bibliométricos.
"""

from pathlib import Path

import pandas as pd

CAMINHO_CSV_PADRAO: str = "dados/01_identificacao_bruta.csv"
CAMINHO_CORPUS_PADRAO: str = "dados/03_corpus_final_extracao.csv"
CAMINHO_SAIDA_PADRAO: str = "report/analise_bibliometrica_bruta.md"


def executar_analises_brutas(
    caminho_csv: str | Path = CAMINHO_CSV_PADRAO,
    caminho_corpus: str | Path = CAMINHO_CORPUS_PADRAO,
    caminho_saida: str | Path = CAMINHO_SAIDA_PADRAO,
) -> Path:
    """Executa análises bibliométricas na identificação bruta e salva relatório.

    Lê os registros da etapa de identificação bruta, cruza os identificadores
    com o corpus final (quando disponível) para rastrear a taxa de conversão e
    compila quatro seções analíticas em formato Markdown.

    Args:
        caminho_csv: Caminho para o arquivo CSV da identificação bruta contendo
            as colunas ``id_ref``, ``string_busca``, ``base_busca``,
            ``status_triagem``, ``motivo_exclusao``, ``veiculo_publicacao``,
            ``ano`` e ``autores``.
        caminho_corpus: Caminho para o arquivo CSV do corpus final aprovado.
            Caso o arquivo não exista no disco, a taxa de conversão final é
            calculada considerando um conjunto vazio de aprovados.
        caminho_saida: Caminho de destino para gravação do relatório Markdown.
            Diretórios intermediários inexistentes são criados automaticamente.

    Returns:
        Objeto ``Path`` apontando para o arquivo Markdown gerado.

    Raises:
        FileNotFoundError: Se ``caminho_csv`` não existir no sistema de arquivos.
        KeyError: Se alguma coluna obrigatória estiver ausente no CSV de entrada.
    """
    arq_csv = Path(caminho_csv)
    arq_corpus = Path(caminho_corpus)
    arq_saida = Path(caminho_saida)

    df = pd.read_csv(arq_csv, encoding="utf-8")

    # Identifica os registros que chegaram ao corpus final para taxa de conversão
    if arq_corpus.exists():
        df_final = pd.read_csv(arq_corpus, encoding="utf-8")
        ids_finais: set[str] = set(df_final["id_ref"].astype(str).str.strip())
    else:
        ids_finais = set()

    df["no_corpus_final"] = df["id_ref"].astype(str).str.strip().isin(ids_finais)

    linhas_relatorio: list[str] = [
        f"# Análise Bibliométrica e Metodológica da Identificação Bruta (n = {len(df)})",
        f"Relatório gerado automaticamente a partir de `{arq_csv.as_posix()}`.",
    ]

    # 1. Taxa de Precisão (Rendimento) por String de Busca
    linhas_relatorio.append(
        "## 1. Taxa de Precisão (Rendimento) por String de Busca"
    )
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
    linhas_relatorio.extend([rendimento.to_markdown(index=False), ""])

    # 2. Perfil do "Ruído" (Motivos de Exclusão)
    linhas_relatorio.append("## 2. Perfil do Ruído: Motivos de Exclusão")
    excluidos = df[df["status_triagem"] == "Excluído"].copy()
    excluidos["motivo_exclusao"] = excluidos["motivo_exclusao"].fillna(
        "Não especificado"
    )

    linhas_relatorio.append("### 2.1. Motivos de Exclusão por String de Busca")
    linhas_relatorio.append(
        pd.crosstab(
            excluidos["string_busca"],
            excluidos["motivo_exclusao"],
            margins=True,
            margins_name="Total",
        ).to_markdown()
    )
    linhas_relatorio.append("### 2.2. Motivos de Exclusão por Base de Dados")
    linhas_relatorio.append(
        pd.crosstab(
            excluidos["base_busca"],
            excluidos["motivo_exclusao"],
            margins=True,
            margins_name="Total",
        ).to_markdown()
    )
    linhas_relatorio.append("")

    # 3. Principais Veículos de Publicação (Lei de Bradford)
    linhas_relatorio.append(
        "## 3. Principais Veículos de Publicação (Top 15 na Triagem Aprovada)"
    )
    aprovados = df[df["status_triagem"] == "Aprovado"].copy()
    aprovados["veiculo_limpo"] = (
        aprovados["veiculo_publicacao"].fillna("Não informado").str.strip()
    )
    top_veiculos = aprovados["veiculo_limpo"].value_counts().head(15).reset_index()
    top_veiculos.columns = ["Veículo de Publicação", "Obras Aprovadas (n)"]
    total_aprovados = len(aprovados)
    top_veiculos["% do Total Aprovado"] = (
        (top_veiculos["Obras Aprovadas (n)"] / total_aprovados * 100).round(1)
        if total_aprovados > 0
        else 0.0
    )
    linhas_relatorio.extend([top_veiculos.to_markdown(index=False), ""])

    # 4. Curva de Produção Bruta vs. Triagem e Autores Recorrentes
    linhas_relatorio.append(
        "## 4. Evolução Temporal (Bruta vs. Aprovados) e Autores Recorrentes"
    )
    linhas_relatorio.append("### 4.1. Distribuição Anual (2016–2026)")
    df["ano_str"] = df["ano"].astype(str).str.strip()
    evolucao_ano = (
        df.groupby("ano_str")
        .agg(
            Total_Bruto=("id_ref", "count"),
            Aprovados_Triagem=("status_triagem", lambda x: (x == "Aprovado").sum()),
            Corpus_Final=("no_corpus_final", "sum"),
        )
        .reset_index()
        .rename(columns={"ano_str": "Ano"})
    )
    linhas_relatorio.extend([evolucao_ano.to_markdown(index=False), ""])

    linhas_relatorio.append(
        "### 4.2. Autores Mais Recorrentes na Identificação Bruta (Top 15)"
    )
    # Autores são armazenados como string separada por ponto e vírgula
    series_autores = df["autores"].dropna().str.split(";").explode().str.strip()
    series_autores = series_autores[series_autores != ""]
    top_autores = series_autores.value_counts().head(15).reset_index()
    top_autores.columns = ["Autor(a)", "Ocorrências na Busca Bruta (n)"]
    linhas_relatorio.extend([top_autores.to_markdown(index=False), ""])

    arq_saida.parent.mkdir(parents=True, exist_ok=True)
    arq_saida.write_text("".join(linhas_relatorio), encoding="utf-8")

    print(f"Relatório gerado com sucesso em: {arq_saida}")
    return arq_saida


if __name__ == "__main__":
    executar_analises_brutas()
