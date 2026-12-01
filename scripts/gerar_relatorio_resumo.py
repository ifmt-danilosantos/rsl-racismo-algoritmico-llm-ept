from pathlib import Path
import pandas as pd

DIRETORIO_RAIZ = Path(__file__).resolve().parent.parent
PASTA_DADOS = DIRETORIO_RAIZ / "dados"

ARQ_01 = PASTA_DADOS / "01_identificacao_bruta.csv"
ARQ_02 = PASTA_DADOS / "02_triagem_eixos_tematicos.csv"
ARQ_03 = PASTA_DADOS / "03_corpus_final_extracao.csv"
ARQ_SAIDA = DIRETORIO_RAIZ / "report/relatorio_metricas.md"

def carregar_csv(caminho: Path) -> pd.DataFrame:
    if not caminho.exists():
        raise FileNotFoundError(f"Arquivo não encontrado: {caminho}")
    return pd.read_csv(caminho, encoding="utf-8", dtype=str).fillna("")

def formatar_contagem(serie: pd.Series) -> str:
    contagens = serie.value_counts()
    return "\n".join([f"  - **{cat or '(Vazio)'}:** $n = {qtd}$" for cat, qtd in contagens.items()])

def gerar_relatorio() -> str:
    df1, df2, df3 = carregar_csv(ARQ_01), carregar_csv(ARQ_02), carregar_csv(ARQ_03)
    # Processamento das etapas PRISMA e montagem do Markdown...
    # (O código completo para manipulação dos DataFrames e escrita do relatório pode ser consultado diretamente no script do repositório)

