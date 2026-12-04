import re
from datetime import datetime, timezone
from pathlib import Path
import pandas as pd

# Caminhos dos arquivos relativos à raiz do repositório
DIRETORIO_RAIZ = Path(__file__).resolve().parent.parent
PASTA_DADOS = DIRETORIO_RAIZ / "dados"
PASTA_LOGS = DIRETORIO_RAIZ / "logs"

ARQUIVOS_CSV = [
    "01_identificacao_bruta.csv",
    "01_identificacao_bruta_enriquecido.csv",
    "01_identificacao_completa.csv",
    "02_triagem_eixos_tematicos.csv",
    "03_corpus_final_extracao.csv",
]


def ler_csv_robusto(caminho: Path) -> tuple[pd.DataFrame, str]:
    """Lê o CSV lidando com variações de encoding e separador (',' ou ';')."""
    encodings = ["utf-8", "utf-8-sig", "latin-1", "cp1252"]
    for enc in encodings:
        try:
            df = pd.read_csv(caminho, sep=None, engine="python", encoding=enc, dtype=str)
            return df, enc
        except UnicodeDecodeError:
            continue
    raise ValueError(f"Não foi possível decodificar o arquivo {caminho.name}.")


def limpar_texto(valor) -> str:
    """Remove quebras de linha, espaços nas pontas e múltiplos espaços internos."""
    if pd.isna(valor):
        return ""
    texto = str(valor)
    texto = re.sub(r"[\r\n\t]+", " ", texto)
    texto = re.sub(r"\s{2,}", " ", texto)
    return texto.strip()


def padronizar_id_ref(id_val: str) -> str:
    """Padroniza identificadores (ex: 'ref-1', 'REF 01', 'REF-001') para 'REF001'."""
    if not id_val:
        return ""
    numeros = re.findall(r"\d+", id_val)
    if numeros:
        return f"REF{int(numeros[0]):03d}"
    return id_val.upper()


def padronizar_doi_url(valor: str) -> str:
    """Garante que DOIs puros ou com prefixo 'doi:' sejam convertidos para https://doi.org/..."""
    if not valor or valor.upper() == "N/A":
        return "N/A" if valor.upper() == "N/A" else ""

    val_limpo = valor.strip()
    # Remove prefixo 'doi:' ou 'DOI:' caso exista
    val_limpo = re.sub(r"^doi:\s*", "", val_limpo, flags=re.IGNORECASE).replace(" ", "")

    # Se começar com o prefixo padrão de DOI (10.xxxx/...), adiciona o resolver com barra
    if re.match(r"^10\.\d{4,9}/[-._;()/:A-Za-z0-9]+$", val_limpo):
        return f"https://doi.org/{val_limpo}"

    # Padroniza http://doi.org/, http://dx.doi.org/ e https://dx.doi.org/ para https://doi.org/
    val_limpo = re.sub(r"^https?://(dx\.)?doi\.org/", "https://doi.org/", val_limpo, flags=re.IGNORECASE)
    return val_limpo


def padronizar_status_triagem(valor: str) -> str:
    """Padroniza variações de escrita em status_triagem para 'Aprovado' ou 'Excluído'."""
    if not valor:
        return ""
    v = valor.strip().lower()
    if v in {"aprovado", "aprovada", "sim", "incluido", "incluído"}:
        return "Aprovado"
    if v in {"excluido", "excluído", "excluida", "excluída", "nao", "não"}:
        return "Excluído"
    return valor.strip()


def padronizar_sim_nao(valor: str) -> str:
    """Padroniza respostas binárias para 'Sim' ou 'Não'."""
    if not valor:
        return ""
    v = valor.strip().lower()
    if v in {"sim", "s", "yes", "y", "true", "1"}:
        return "Sim"
    if v in {"nao", "não", "n", "no", "false", "0"}:
        return "Não"
    return valor.strip()


def normalizar_arquivo(nome_arquivo: str) -> dict:
    caminho = PASTA_DADOS / nome_arquivo
    if not caminho.exists():
        print(f"[AVISO] Arquivo não encontrado: {caminho}")
        return {
            "arquivo": f"dados/{nome_arquivo}",
            "status": "⚠️ Ausente",
            "encoding_origem": "—",
            "registros": "—",
            "linhas_vazias_removidas": 0,
            "dois_corrigidos": 0,
        }

    print(f"Processando: {nome_arquivo}...")
    df, enc_origem = ler_csv_robusto(caminho)

    # 1. Limpa os nomes das colunas
    df.columns = [limpar_texto(col) for col in df.columns]

    # 2. Aplica limpeza geral de texto em todas as células
    for col in df.columns:
        df[col] = df[col].apply(limpar_texto)

    # 3. Remove linhas 100% vazias (artefato comum de exportação de planilhas)
    antes_limpeza = len(df)
    df = df[~(df == "").all(axis=1)].copy()
    linhas_vazias_removidas = antes_limpeza - len(df)

    # 4. Padroniza a chave primária/estrangeira id_ref
    if "id_ref" in df.columns:
        df["id_ref"] = df["id_ref"].apply(padronizar_id_ref)

    # 5. Regras específicas por tabela
    dois_corrigidos = 0
    if nome_arquivo in {
        "01_identificacao_bruta.csv",
        "01_identificacao_bruta_enriquecido.csv",
        "01_identificacao_completa.csv",
    }:
        if "doi_ou_url" in df.columns:
            dois_antes = df["doi_ou_url"].copy()
            df["doi_ou_url"] = df["doi_ou_url"].apply(padronizar_doi_url)
            dois_corrigidos = int((dois_antes != df["doi_ou_url"]).sum())

        if "status_triagem" in df.columns:
            df["status_triagem"] = df["status_triagem"].apply(padronizar_status_triagem)

        if "motivo_exclusao" in df.columns:
            df["motivo_exclusao"] = df["motivo_exclusao"].replace("", "N/A")

    elif nome_arquivo == "02_triagem_eixos_tematicos.csv":
        if "motivo_exclusao_qualitativa" in df.columns:
            df["motivo_exclusao_qualitativa"] = df["motivo_exclusao_qualitativa"].replace("", "N/A")
        for col_bin in ["aprovado_interseccional", "aprovado_resolutividade"]:
            if col_bin in df.columns:
                df[col_bin] = df[col_bin].apply(padronizar_sim_nao)

    # 6. Ordena pelo id_ref mantendo estabilidade
    if "id_ref" in df.columns:
        df = df.sort_values(by="id_ref", kind="mergesort").reset_index(drop=True)

    # 7. Salva estritamente em UTF-8 com separador vírgula
    df.to_csv(caminho, index=False, encoding="utf-8", sep=",")
    print(f"  -> OK! {len(df)} registros normalizados (encoding origem: {enc_origem}).")

    return {
        "arquivo": f"dados/{nome_arquivo}",
        "status": "✅ Normalizado",
        "encoding_origem": enc_origem,
        "registros": len(df),
        "linhas_vazias_removidas": linhas_vazias_removidas,
        "dois_corrigidos": dois_corrigidos,
    }


def gerar_log_normalizacao(resultados: list[dict]) -> None:
    PASTA_LOGS.mkdir(parents=True, exist_ok=True)
    caminho_log = PASTA_LOGS / "relatorio_normalizacao.md"
    agora = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")

    linhas = [
        "# Relatório de Normalização dos Arquivos CSV",
        "",
        f"- **Data/Hora da Execução:** `{agora}`",
        "- **Padrão de Saída:** `UTF-8` | Separador `,` | Chaves `REFXXX`",
        "",
        "| Arquivo | Status | Encoding Origem | Registros | Linhas Vazias Removidas | DOIs Padronizados |",
        "| :--- | :---: | :---: | :---: | :---: | :---: |",
    ]

    for r in resultados:
        linhas.append(
            f"| `{r['arquivo']}` | {r['status']} | `{r['encoding_origem']}` | "
            f"{r['registros']} | {r['linhas_vazias_removidas']} | {r['dois_corrigidos']} |"
        )

    caminho_log.write_text("\n".join(linhas) + "\n", encoding="utf-8")
    print(f"\n[LOG] Relatório salvo em '{caminho_log}'.")


def main():
    print("=== Iniciando normalização dos arquivos CSV ===\n")
    resultados = [normalizar_arquivo(arquivo) for arquivo in ARQUIVOS_CSV]
    gerar_log_normalizacao(resultados)
    print("=== Normalização concluída com sucesso! ===")


if __name__ == "__main__":
    main()
