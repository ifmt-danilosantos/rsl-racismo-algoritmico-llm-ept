# Esse script conecta a tabela mestre enriquecida com as tabelas derivadas para garantir integridade entre os dados
from datetime import datetime, timezone
from pathlib import Path
import pandas as pd

# Caminhos do repositório
DIRETORIO_RAIZ = Path(__file__).resolve().parent.parent
ARQUIVO_MESTRE = DIRETORIO_RAIZ / "dados" / "01_identificacao_completa.csv"
ARQUIVOS_DERIVADOS = [
    DIRETORIO_RAIZ / "dados" / "02_triagem_eixos_tematicos.csv",
    DIRETORIO_RAIZ / "dados" / "03_corpus_final_extracao.csv",
]
ARQUIVO_RELATORIO = DIRETORIO_RAIZ / "logs" / "relatorio_sincronizacao.md"

# Apenas campos bibliográficos elegíveis para propagação automática
COLUNAS_BIBLIOGRAFICAS = [
    "titulo",
    "autores",
    "ano",
    "veiculo_publicacao",
    "doi_ou_url",
    "resumo",
    "palavras_chave",
]

VALORES_VAZIOS = {"", "N/A", "NA", "NAN", "NONE", "XXXX", "S.D.", "S/D"}


def eh_valor_valido(valor: str) -> bool:
    return str(valor).strip().upper() not in VALORES_VAZIOS


def limpar_md(texto: str, limite: int = 75) -> str:
    limpo = str(texto).replace("|", "\\|").replace("\n", " ").strip()
    return (limpo[:limite] + "...") if len(limpo) > limite else limpo


def main():
    if not ARQUIVO_MESTRE.exists():
        raise FileNotFoundError(f"Arquivo mestre não encontrado: {ARQUIVO_MESTRE}")

    df_mestre = pd.read_csv(ARQUIVO_MESTRE, dtype=str).fillna("")
    indice_mestre = df_mestre.set_index("id_ref").to_dict(orient="index")

    alteracoes_totais = []
    resumo_arquivos = []

    for caminho_csv in ARQUIVOS_DERIVADOS:
        if not caminho_csv.exists():
            resumo_arquivos.append((caminho_csv.name, 0, 0, "Arquivo não encontrado"))
            continue

        df_dest = pd.read_csv(caminho_csv, dtype=str).fillna("")
        if "id_ref" not in df_dest.columns:
            resumo_arquivos.append((caminho_csv.name, len(df_dest), 0, "Sem coluna id_ref"))
            continue

        colunas_alvo = [c for c in COLUNAS_BIBLIOGRAFICAS if c in df_dest.columns]
        celulas_atualizadas = 0

        for idx, row in df_dest.iterrows():
            id_ref = row["id_ref"].strip()
            if id_ref not in indice_mestre:
                continue

            ref_mestre = indice_mestre[id_ref]

            for col in colunas_alvo:
                val_novo = str(ref_mestre.get(col, "")).strip()
                val_atual = str(row.get(col, "")).strip()

                if not eh_valor_valido(val_novo):
                    continue

                # Atualiza se o destino estiver vazio/placeholder ou se ano/DOI/veículo foi corrigido no mestre
                deve_atualizar = False
                if not eh_valor_valido(val_atual):
                    deve_atualizar = True
                elif col in {"ano", "doi_ou_url", "veiculo_publicacao"} and val_novo != val_atual:
                    deve_atualizar = True

                if deve_atualizar:
                    df_dest.at[idx, col] = val_novo
                    celulas_atualizadas += 1
                    alteracoes_totais.append({
                        "arquivo": caminho_csv.name,
                        "id_ref": id_ref,
                        "campo": col,
                        "antes": limpar_md(val_atual) if val_atual else "*(vazio)*",
                        "depois": limpar_md(val_novo),
                    })

        if celulas_atualizadas > 0:
            df_dest.to_csv(caminho_csv, index=False, encoding="utf-8")

        resumo_arquivos.append((caminho_csv.name, len(df_dest), celulas_atualizadas, "Sincronizado"))

    ARQUIVO_RELATORIO.parent.mkdir(parents=True, exist_ok=True)
    agora = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")

    linhas = [
        "# Relatório de Sincronização de Metadados Derivados",
        "",
        f"- **Data/Hora da Execução:** `{agora}`",
        "- **Fonte Mestre:** `dados/01_identificacao_completa.csv`",
        f"- **Total de Células Propagadas:** `{len(alteracoes_totais)}`",
        "",
        "## 1. Resumo por Tabela Derivada",
        "",
        "| Arquivo Derivado | Registros | Células Atualizadas | Status |",
        "| :--- | :---: | :---: | :---: |",
    ]

    for nome, qtd_reg, qtd_alt, status in resumo_arquivos:
        linhas.append(f"| `{nome}` | {qtd_reg} | {qtd_alt} | {status} |")

    linhas.extend([
        "",
        "## 2. Histórico de Atualizações Propagadas",
        "",
    ])

    if alteracoes_totais:
        linhas.extend([
            "| Arquivo | ID | Campo | Valor Anterior | Novo Valor (Mestre) |",
            "| :--- | :--- | :--- | :--- | :--- |",
        ])
        for item in alteracoes_totais:
            linhas.append(
                f"| `{item['arquivo']}` | `{item['id_ref']}` | `{item['campo']}` | "
                f"{item['antes']} | {item['depois']} |"
            )
        linhas.append("")
    else:
        linhas.append("_Todos os metadados bibliográficos das tabelas derivadas já estavam sincronizados._\n")

    ARQUIVO_RELATORIO.write_text("\n".join(linhas), encoding="utf-8")
    print(f"Sincronização concluída: {len(alteracoes_totais)} célula(s) propagada(s).")
    print(f"[LOG] Relatório salvo em: {ARQUIVO_RELATORIO}")


if __name__ == "__main__":
    main()
