
import re
from pathlib import Path
import pandas as pd

# Caminhos dos arquivos relativos à raiz do repositório
DIRETORIO_RAIZ = Path(__file__).resolve().parent.parent
PASTA_DADOS = DIRETORIO_RAIZ / "dados"

ARQUIVOS_CSV = [
    "01_identificacao_bruta.csv",
    "02_triagem_eixos_tematicos.csv",
    "03_corpus_final_extracao.csv",
]


def ler_csv_robusto(caminho: Path) -> pd.DataFrame:
    """Lê o CSV lidando com possíveis variações de encoding e separador (vírgula ou ponto e vírgula)."""
    encodings = ["utf-8", "utf-8-sig", "latin-1", "cp1252"]
    for enc in encodings:
        try:
            # sep=None com engine='python' detecta automaticamente ',' ou ';'
            df = pd.read_csv(caminho, sep=None, engine="python", encoding=enc, dtype=str)
            return df
        except UnicodeDecodeError:
            continue
    raise ValueError(f"Não foi possível decodificar o arquivo {caminho.name}.")


def limpar_texto(valor) -> str:
    """Remove quebras de linha, espaços nas pontas e múltiplos espaços internos."""
    if pd.isna(valor):
        return ""
    texto = str(valor)
    # Substitui quebras de linha e tabulações por espaço simples
    texto = re.sub(r"[\r\n\t]+", " ", texto)
    # Remove espaços duplicados
    texto = re.sub(r"\s{2,}", " ", texto)
    return texto.strip()


def padronizar_id_ref(id_val: str) -> str:
    """Padroniza identificadores (ex: 'ref-1', 'REF 01', 'REF-001') para o formato 'REF001'."""
    if not id_val:
        return ""
    # Extrai apenas os dígitos do identificador
    numeros = re.findall(r"\d+", id_val)
    if numeros:
        return f"REF{int(numeros[0]):03d}"
    return id_val.upper()


def padronizar_doi_url(valor: str) -> str:
    """Garante que DOIs puros sejam convertidos para URLs completas https://doi.org..."""
    if not valor or valor.upper() == "N/A":
        return valor
    val_limpo = valor.replace(" ", "")
    # Se começar com o prefixo padrão de DOI (10.xxxx/...), adiciona o resolver
    if re.match(r"^10\.\d{4,9}/[-._;()/:A-Za-z0-9]+$", val_limpo):
        return f"https://doi.org{val_limpo}"
    # Padroniza http://doi.org para https://doi.org
    val_limpo = re.sub(r"^http://(dx\.)?doi\.org/", "https://doi.org", val_limpo)
    return val_limpo


def normalizar_arquivo(nome_arquivo: str) -> None:
    caminho = PASTA_DADOS / nome_arquivo
    if not caminho.exists():
        print(f"[AVISO] Arquivo não encontrado: {caminho}")
        return

    print(f"Processando: {nome_arquivo}...")
    df = ler_csv_robusto(caminho)

    # 1. Limpa os nomes das colunas (remove espaços invisíveis no cabeçalho)
    df.columns = [limpar_texto(col) for col in df.columns]

    # 2. Aplica limpeza geral de texto em todas as células
    for col in df.columns:
        df[col] = df[col].apply(limpar_texto)

    # 3. Padroniza a chave primária/estrangeira id_ref
    if "id_ref" in df.columns:
        df["id_ref"] = df["id_ref"].apply(padronizar_id_ref)

    # 4. Regras específicas por tabela
    if nome_arquivo == "01_identificacao_bruta.csv":
        if "doi_ou_url" in df.columns:
            df["doi_ou_url"] = df["doi_ou_url"].apply(padronizar_doi_url)
        if "motivo_exclusao" in df.columns:
            df["motivo_exclusao"] = df["motivo_exclusao"].replace("", "N/A")

    elif nome_arquivo == "02_triagem_eixos_tematicos.csv":
        if "motivo_exclusao_qualitativa" in df.columns:
            df["motivo_exclusao_qualitativa"] = df["motivo_exclusao_qualitativa"].replace("", "N/A")

    # 5. Ordena pelo id_ref (opcional, mantém a organização sequencial)
    if "id_ref" in df.columns:
        df = df.sort_values(by="id_ref", kind="mergesort").reset_index(drop=True)

    # 6. Salva estritamente em UTF-8 com separador vírgula
    df.to_csv(caminho, index=False, encoding="utf-8", sep=",")
    print(f"  -> OK! {len(df)} registros normalizados e salvos em UTF-8.")


def main():
    print("=== Iniciando normalização dos arquivos CSV ===\n")
    for arquivo in ARQUIVOS_CSV:
        normalizar_arquivo(arquivo)
    print("\n=== Normalização concluída com sucesso! ===")


if __name__ == "__main__":
    main()
