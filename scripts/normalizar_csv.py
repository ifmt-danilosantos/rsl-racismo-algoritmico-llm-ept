from datetime import datetime, timezone
import json
from pathlib import Path
import re
import pandas as pd

# Caminhos dos arquivos relativos à raiz do repositório
DIRETORIO_RAIZ = Path(__file__).resolve().parent.parent
DATAPACKAGE_PATH = DIRETORIO_RAIZ / "datapackage.json"
PASTA_DADOS = DIRETORIO_RAIZ / "dados"
PASTA_LOGS = DIRETORIO_RAIZ / "logs"

ARQUIVOS_CSV = [
    "00_criterios_inclusao_exclusao.csv",
    "01_identificacao_bruta.csv",
    "01_identificacao_bruta_enriquecido.csv",
    "01_identificacao_completa.csv",
    "02_triagem_decisao.csv",
    "03_elegibilidade_eixos_tematicos.csv",
    "04_corpus_final_extracao.csv",
]

MARCADORES_AUSENTES = {
    "", "n/a", "na", "nan", "none", "null", "nil", "-", "—",
    "não informado", "nao informado", "sem resumo", "não disponível", "nao disponivel"
}


def carregar_schemas_datapackage() -> dict[str, list[str]]:
    """Lê a ordem esperada das colunas de cada recurso a partir do datapackage.json."""
    if not DATAPACKAGE_PATH.exists():
        return {}
    try:
        dp = json.loads(DATAPACKAGE_PATH.read_text(encoding="utf-8"))
        schemas = {}
        for res in dp.get("resources", []):
            nome_arq = Path(res.get("path", "")).name
            campos = [f.get("name", "").strip() for f in res.get("schema", {}).get("fields", [])]
            if nome_arq and campos:
                schemas[nome_arq] = campos
        return schemas
    except Exception:
        return {}


def normalizar_ausente(valor: str) -> str:
    """Converte marcadores textuais de ausência (ex: 'N/A', 'nan') em string vazia ''."""
    if valor is None or pd.isna(valor):
        return ""
    texto = str(valor).strip()
    if texto.lower() in MARCADORES_AUSENTES:
        return ""
    return texto
    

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
    """Remove tags HTML simples, quebras de linha, espaços nas pontas e múltiplos espaços internos."""
    if pd.isna(valor):
        return ""
    texto = str(valor)
    texto = re.sub(r"<[^>]+>", " ", texto)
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


def padronizar_codigo_criterio(cod: str) -> str:
    """Padroniza códigos de critério (ex: 'ci-1', 'CE 2') para 'CI01', 'CE02' ou 'N/A'."""
    if not cod or cod.upper() == "N/A":
        return "N/A" if cod.upper() == "N/A" else ""
    match = re.match(r"^(CI|CE)\s*[-_]?\s*(\d+)$", cod.strip(), flags=re.IGNORECASE)
    if match:
        return f"{match.group(1).upper()}{int(match.group(2)):02d}"
    return cod.strip().upper()


def padronizar_tipo_criterio(valor: str) -> str:
    """Padroniza o tipo de critério na tabela 00 para 'Inclusão' ou 'Exclusão'."""
    if not valor:
        return ""
    v = valor.strip().lower()
    if v in {"inclusao", "inclusão", "incluir", "ci"}:
        return "Inclusão"
    if v in {"exclusao", "exclusão", "excluir", "ce"}:
        return "Exclusão"
    return valor.strip()


def padronizar_ano(valor: str) -> str:
    """Corrige anos lidos como float ('2024.0') e padroniza valores ausentes."""
    if not valor:
        return ""
    v = valor.strip().upper()
    if v in {"XXXX", "S.D.", "S/D", "N/A"}:
        return "XXXX"
    match = re.match(r"^(\d{4})(?:\.0+)?$", v)
    if match:
        return match.group(1)
    return valor.strip()


def padronizar_origem_dados(valor: str) -> str:
    """Padroniza variações de escrita de origem_dados para 'Manual', 'Online' ou 'Arquivo Fonte'."""
    if not valor:
        return ""
    v = valor.strip().lower()
    if v == "manual":
        return "Manual"
    if v == "online":
        return "Online"
    if v in {"arquivo fonte", "arquivofonte", "arquivo_fonte", "bib", "ris"}:
        return "Arquivo Fonte"
    return valor.strip()


def padronizar_doi_url(valor: str) -> str:
    """Garante que DOIs puros ou com prefixo 'doi:' sejam convertidos para https://doi.org/..."""
    if not valor or valor.upper() == "N/A":
        return "N/A" if valor.upper() == "N/A" else ""

    val_limpo = valor.strip()
    val_limpo = re.sub(r"^doi:\s*", "", val_limpo, flags=re.IGNORECASE).replace(" ", "")

    if re.match(r"^10\.\d{4,9}/[-._;()/:A-Za-z0-9]+$", val_limpo):
        return f"https://doi.org/{val_limpo}"

    val_limpo = re.sub(r"^https?://(dx\.)?doi\.org/", "https://doi.org/", val_limpo, flags=re.IGNORECASE)
    return val_limpo


def padronizar_status_triagem(valor: str) -> str:
    """Padroniza variações de escrita em status_triagem para 'Aprovado', 'Excluído', 'Duplicado' ou 'Pendente'."""
    if not valor:
        return "Pendente"
    v = valor.strip().lower()
    if v in {"aprovado", "aprovada", "sim", "incluido", "incluído"}:
        return "Aprovado"
    if v in {"excluido", "excluído", "excluida", "excluída", "nao", "não"}:
        return "Excluído"
    if v in {"duplicado", "duplicada"}:
        return "Duplicado"
    if v in {"pendente", "aguardando", "em analise", "em análise"}:
        return "Pendente"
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


def normalizar_arquivo(nome_arquivo: str, schemas_dp: dict[str, list[str]]) -> dict:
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

    # 3. Remove linhas 100% vazias
    antes_limpeza = len(df)
    df = df[~(df == "").all(axis=1)].copy()
    linhas_vazias_removidas = antes_limpeza - len(df)

    # 4. Garante colunas declaradas no datapackage.json (preenchendo com "" se ausentes)
    if nome_arquivo in schemas_dp:
        colunas_esperadas = schemas_dp[nome_arquivo]
        for col_esp in colunas_esperadas:
            if col_esp not in df.columns:
                df[col_esp] = ""
        # Mantém a ordem oficial do schema e preserva eventuais colunas extras ao final
        extras = [c for c in df.columns if c not in colunas_esperadas]
        df = df[colunas_esperadas + extras]

    # 5. Padroniza chaves primárias/estrangeiras e ano
    if "id_ref" in df.columns:
        df["id_ref"] = df["id_ref"].apply(padronizar_id_ref)
    if "codigo_criterio" in df.columns:
        df["codigo_criterio"] = df["codigo_criterio"].apply(padronizar_codigo_criterio)
    if "ano" in df.columns:
        df["ano"] = df["ano"].apply(padronizar_ano)

    # 6. Convertendo qualquer marcador de ausência ("N/A", "n/a", "nan", "None", "null", "-", "não informado") em ""
    COLUNAS_TEXTUAIS_01 = [
        "string_busca",
        "autores",
        "veiculo_publicacao",
        "doi_ou_url",
        "resumo",
        "palavras_chave",
        ]

    for col in COLUNAS_TEXTUAIS_01:
        if col in df.columns:
            df[col] = df[col].apply(normalizar_ausente)

    # 7. Regras específicas por família (00 a 04)
    dois_corrigidos = 0
    if nome_arquivo == "00_criterios_inclusao_exclusao.csv":
        if "tipo" in df.columns:
            df["tipo"] = df["tipo"].apply(padronizar_tipo_criterio)
        if "codigo_criterio" in df.columns:
            df = df.sort_values(by="codigo_criterio", kind="mergesort").reset_index(drop=True)
    elif nome_arquivo in {
        "01_identificacao_bruta.csv",
        "01_identificacao_bruta_enriquecido.csv",
        "01_identificacao_completa.csv",
    }:
        if "doi_ou_url" in df.columns:
            dois_antes = df["doi_ou_url"].copy()
            df["doi_ou_url"] = df["doi_ou_url"].apply(padronizar_doi_url)
            dois_corrigidos = int((dois_antes != df["doi_ou_url"]).sum())

        if nome_arquivo == "01_identificacao_bruta.csv" and "origem_dados" in df.columns:
            df["origem_dados"] = df["origem_dados"].apply(padronizar_origem_dados)

    elif nome_arquivo == "02_triagem_decisao.csv":
        if "status_triagem" in df.columns:
            df["status_triagem"] = df["status_triagem"].apply(padronizar_status_triagem)
        if "motivo_triagem" in df.columns:
            df["motivo_triagem"] = df["motivo_triagem"].replace("", "N/A")

    elif nome_arquivo == "03_elegibilidade_eixos_tematicos.csv":
        if "motivo_exclusao_qualitativa" in df.columns:
            df["motivo_exclusao_qualitativa"] = df["motivo_exclusao_qualitativa"].replace("", "N/A")
        for col_bin in ["aprovado_interseccional", "aprovado_resolutividade"]:
            if col_bin in df.columns:
                df[col_bin] = df[col_bin].apply(padronizar_sim_nao)

    # 8. Ordena pelo id_ref mantendo estabilidade
    if "id_ref" in df.columns:
        df = df.sort_values(by="id_ref", kind="mergesort").reset_index(drop=True)

    # 9. Salva estritamente em UTF-8 com separador vírgula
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
        "# Relatório de Normalização dos Arquivos CSV (Arquitetura 00–04)",
        "",
        f"- **Data/Hora da Execução:** `{agora}`",
        "- **Padrão de Saída:** `UTF-8` | Separador `,` | Chaves `REFXXX` e `CIXX`/`CEXX`",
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
    schemas_dp = carregar_schemas_datapackage()
    resultados = [normalizar_arquivo(arquivo, schemas_dp) for arquivo in ARQUIVOS_CSV]
    gerar_log_normalizacao(resultados)
    print("=== Normalização concluída com sucesso! ===")


if __name__ == "__main__":
    main()
