# Esse script valida os CSVs do pipeline (quando presentes), verifica regras de negócio e mantém compatibilidade total com o GitHub Action
import os
import re
import sys
from datetime import datetime, timezone
import pandas as pd

PADRAO_ID_REF = re.compile(r"^REF-?[0-9]{3}$")

COLUNAS_OBRIGATORIAS = {
    "01_identificacao_bruta.csv": [
        "id_ref", "base_busca", "string_busca", "titulo", "autores",
        "ano", "veiculo_publicacao", "doi_ou_url", "status_triagem", "motivo_exclusao"
    ],
    "01_identificacao_bruta_enriquecido.csv": [
        "id_ref", "base_busca", "string_busca", "titulo", "autores",
        "ano", "veiculo_publicacao", "doi_ou_url", "status_triagem", "motivo_exclusao"
    ],
    "01_identificacao_completa.csv": [
        "id_ref", "base_busca", "string_busca", "titulo", "autores",
        "ano", "veiculo_publicacao", "doi_ou_url", "status_triagem", "motivo_exclusao",
        "resumo", "palavras_chave"
    ],
    "02_triagem_eixos_tematicos.csv": [
        "id_ref", "titulo", "autores", "ano", "eixo_tematico"
    ],
    "03_corpus_final_extracao.csv": [
        "id_ref", "eixo_principal"
    ],
}


def carregar_csv_normalizado(caminho: str) -> pd.DataFrame:
    """Carrega CSV em UTF-8 detectando separador e removendo espaços extras nos cabeçalhos e textos."""
    df = pd.read_csv(caminho, sep=None, engine="python", encoding="utf-8", dtype=str)
    df.columns = [c.strip() for c in df.columns]
    for col in df.columns:
        df[col] = df[col].apply(lambda x: x.strip() if isinstance(x, str) else x)
    return df


def gerar_relatorio_markdown(
    caminho_log: str,
    arquivos_status: list[dict],
    resumo_prisma: dict,
    erros: list[dict],
    avisos: list[str]
) -> None:
    """Gera o relatório estruturado de auditoria em Markdown na pasta logs/."""
    os.makedirs(os.path.dirname(caminho_log), exist_ok=True)
    agora = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    status_geral = "❌ FALHA DE INTEGRIDADE" if erros else "✅ APROVADO"

    linhas = [
        "# Relatório de Auditoria de Integridade dos Dados (PRISMA)",
        "",
        f"- **Data/Hora da Execução:** `{agora}`",
        f"- **Status Geral:** **{status_geral}**",
        f"- **Total de Erros Críticos:** `{len(erros)}`",
        f"- **Total de Avisos:** `{len(avisos)}`",
        "",
        "---",
        "",
        "## 1. Inventário de Arquivos Verificados",
        "",
        "| Arquivo | Status | Registros | Colunas |",
        "| :--- | :---: | :---: | :---: |",
    ]

    for arq in arquivos_status:
        linhas.append(
            f"| `{arq['arquivo']}` | {arq['status']} | {arq['registros']} | {arq['colunas']} |"
        )

    linhas.extend([
        "",
        "## 2. Resumo Quantitativo do Fluxo PRISMA",
        "",
        "| Etapa do Fluxo | Quantidade |",
        "| :--- | :---: |",
        f"| 1. Identificação bruta (`01_identificacao_bruta.csv`) | {resumo_prisma.get('identificacao', 'N/A')} |",
        f"| 2. Excluídos na triagem inicial | {resumo_prisma.get('excluidos', 'N/A')} |",
        f"| 3. Aprovados na triagem (`02_triagem_eixos_tematicos.csv`) | {resumo_prisma.get('triagem', 'N/A')} |",
        f"| 4. Corpus final selecionado (`03_corpus_final_extracao.csv`) | {resumo_prisma.get('corpus', 'N/A')} |",
        "",
    ])

    if erros:
        linhas.extend([
            "## 3. Detalhamento das Inconsistências Encontradas",
            "",
            "| Categoria | Descrição do Problema | IDs Afetados |",
            "| :--- | :--- | :--- |",
        ])
        for err in erros:
            ids_str = ", ".join(f"`{i}`" for i in err["ids"]) if err["ids"] else "—"
            linhas.append(f"| **{err['categoria']}** | {err['descricao']} | {ids_str} |")
        linhas.append("")
    else:
        linhas.extend([
            "## 3. Detalhamento das Inconsistências Encontradas",
            "",
            "Nenhuma inconsistência encontrada. Todas as chaves primárias, estrangeiras e regras de negócio estão sincronizadas.",
            "",
        ])

    if avisos:
        linhas.extend([
            "## 4. Avisos e Observações",
            "",
        ])
        for av in avisos:
            linhas.append(f"- {av}")
        linhas.append("")

    with open(caminho_log, "w", encoding="utf-8") as f:
        f.write("\n".join(linhas))


def validar_repositorio(
    diretorio_dados: str = "dados",
    caminho_log: str = "logs/relatorio_validacao.md"
) -> None:
    arquivos_obrigatorios = [
        "01_identificacao_bruta.csv",
        "02_triagem_eixos_tematicos.csv",
        "03_corpus_final_extracao.csv",
    ]
    arquivos_derivados = [
        "01_identificacao_bruta_enriquecido.csv",
        "01_identificacao_completa.csv",
    ]

    erros = []
    avisos = []
    arquivos_status = []
    dfs = {}

    # 1. Carregamento e validação estrutural
    for nome_arq in arquivos_obrigatorios + arquivos_derivados:
        caminho = os.path.join(diretorio_dados, nome_arq)
        if not os.path.exists(caminho):
            if nome_arq in arquivos_obrigatorios:
                erros.append({
                    "categoria": "Arquivo Ausente",
                    "descricao": f"Arquivo obrigatório não encontrado: `{caminho}`",
                    "ids": []
                })
                arquivos_status.append({"arquivo": caminho, "status": "❌ Ausente", "registros": "—", "colunas": "—"})
            else:
                avisos.append(f"Arquivo derivado opcional não encontrado: `{caminho}`")
                arquivos_status.append({"arquivo": caminho, "status": "⚠️ Opcional ausente", "registros": "—", "colunas": "—"})
            continue

        try:
            df = carregar_csv_normalizado(caminho)
            dfs[nome_arq] = df
            arquivos_status.append({
                "arquivo": caminho,
                "status": "✅ OK",
                "registros": len(df),
                "colunas": len(df.columns)
            })
            print(f"[OK] {caminho}: {len(df)} registros ({len(df.columns)} colunas).")

            colunas_faltantes = [c for c in COLUNAS_OBRIGATORIAS[nome_arq] if c not in df.columns]
            if colunas_faltantes:
                erros.append({
                    "categoria": "Esquema Inválido",
                    "descricao": f"Colunas obrigatórias ausentes em `{nome_arq}`: {colunas_faltantes}",
                    "ids": []
                })
        except Exception as e:
            erros.append({
                "categoria": "Erro de Leitura/UTF-8",
                "descricao": f"Falha ao ler `{caminho}`: {e}",
                "ids": []
            })
            arquivos_status.append({"arquivo": caminho, "status": "❌ Erro de leitura", "registros": "—", "colunas": "—"})

    if any(arq not in dfs for arq in arquivos_obrigatorios):
        gerar_relatorio_markdown(caminho_log, arquivos_status, {}, erros, avisos)
        print(f"[LOG] Relatório salvo em '{caminho_log}'.")
        sys.exit(1)

    # 2. Validação de chaves primárias
    for nome_arq, df in dfs.items():
        if "id_ref" not in df.columns:
            continue

        nulos = df["id_ref"].isna() | (df["id_ref"] == "")
        if nulos.any():
            erros.append({
                "categoria": "Chave Primária Nula",
                "descricao": f"{nulos.sum()} registro(s) sem `id_ref` em `{nome_arq}`.",
                "ids": []
            })

        ids_validos = df.loc[~nulos, "id_ref"]
        invalidos_regex = [i for i in ids_validos if not PADRAO_ID_REF.match(i)]
        if invalidos_regex:
            erros.append({
                "categoria": "Formato de ID Inválido",
                "descricao": f"Identificadores fora do padrão `REF-XXX` em `{nome_arq}`.",
                "ids": invalidos_regex
            })

        dups = ids_validos[ids_validos.duplicated()].unique().tolist()
        if dups:
            erros.append({
                "categoria": "Duplicidade de Chave",
                "descricao": f"Chaves `id_ref` duplicadas em `{nome_arq}`.",
                "ids": dups
            })

    df_01 = dfs["01_identificacao_bruta.csv"]
    df_02 = dfs["02_triagem_eixos_tematicos.csv"]
    df_03 = dfs["03_corpus_final_extracao.csv"]

    ids_01 = set(df_01["id_ref"].dropna())
    ids_02 = set(df_02["id_ref"].dropna())
    ids_03 = set(df_03["id_ref"].dropna())

    # 3. Integridade referencial entre etapas e derivados
    for arq_der in arquivos_derivados:
        if arq_der in dfs:
            ids_der = set(dfs[arq_der]["id_ref"].dropna())
            diff_der = sorted(ids_01.symmetric_difference(ids_der))
            if diff_der:
                erros.append({
                    "categoria": "Divergência em Derivado",
                    "descricao": f"Diferença de `id_ref` entre `01_identificacao_bruta.csv` ({len(ids_01)}) e `{arq_der}` ({len(ids_der)}).",
                    "ids": diff_der
                })

    orfaos_02 = sorted(ids_02 - ids_01)
    if orfaos_02:
        erros.append({
            "categoria": "Chave Estrangeira Órfã",
            "descricao": "Registros em `02_triagem_eixos_tematicos.csv` sem correspondência na tabela 01.",
            "ids": orfaos_02
        })

    orfaos_03 = sorted(ids_03 - ids_02)
    if orfaos_03:
        erros.append({
            "categoria": "Chave Estrangeira Órfã",
            "descricao": "Registros em `03_corpus_final_extracao.csv` sem correspondência na tabela 02.",
            "ids": orfaos_03
        })

    # 4. Regras de negócio da triagem e elegibilidade qualitativa
    if "status_triagem" in df_01.columns:
        status_validos = {"Aprovado", "Excluído"}
        status_desconhecidos = sorted(set(df_01["status_triagem"].dropna()) - status_validos)
        if status_desconhecidos:
            erros.append({
                "categoria": "Valor Inválido",
                "descricao": f"Valores não permitidos em `status_triagem` (tabela 01): {status_desconhecidos}",
                "ids": []
            })

        aprovados_01 = set(df_01.loc[df_01["status_triagem"] == "Aprovado", "id_ref"].dropna())
        divergencia_triagem = sorted(aprovados_01.symmetric_difference(ids_02))
        if divergencia_triagem:
            erros.append({
                "categoria": "Divergência de Triagem (01 vs 02)",
                "descricao": (
                    f"Divergência entre registros marcados como `Aprovado` na tabela 01 ({len(aprovados_01)}) "
                    f"e o total de registros na tabela 02 ({len(ids_02)})."
                ),
                "ids": divergencia_triagem
            })

        if "motivo_exclusao" in df_01.columns:
            excluidos_sem_motivo = df_01[
                (df_01["status_triagem"] == "Excluído") &
                (df_01["motivo_exclusao"].isna() | (df_01["motivo_exclusao"].isin(["", "N/A", "-"])))
            ]["id_ref"].tolist()
            if excluidos_sem_motivo:
                erros.append({
                    "categoria": "Motivo de Exclusão Ausente",
                    "descricao": "Registros marcados como `Excluído` na tabela 01 sem `motivo_exclusao` preenchido.",
                    "ids": excluidos_sem_motivo
                })

    if {"aprovado_interseccional", "aprovado_resolutividade"}.issubset(df_02.columns):
        df_02_idx = df_02.set_index("id_ref")
        ids_elegibilidade_pendente = []
        for ref_id in sorted(ids_03):
            if ref_id in df_02_idx.index:
                row = df_02_idx.loc[ref_id]
                if row["aprovado_interseccional"] != "Sim" or row["aprovado_resolutividade"] != "Sim":
                    ids_elegibilidade_pendente.append(ref_id)

        if ids_elegibilidade_pendente:
            erros.append({
                "categoria": "Elegibilidade Qualitativa Incompleta (02 vs 03)",
                "descricao": (
                    "Estudos presentes no corpus final (`03`), mas sem `'Sim'` em ambas as colunas "
                    "`aprovado_interseccional` e `aprovado_resolutividade` na tabela 02."
                ),
                "ids": ids_elegibilidade_pendente
            })

    resumo_prisma = {
        "identificacao": len(df_01),
        "excluidos": int((df_01["status_triagem"] == "Excluído").sum()) if "status_triagem" in df_01.columns else "N/A",
        "triagem": len(df_02),
        "corpus": len(df_03),
    }

    gerar_relatorio_markdown(caminho_log, arquivos_status, resumo_prisma, erros, avisos)
    print(f"[LOG] Relatório Markdown atualizado em '{caminho_log}'.")

    if erros:
        print(f"[FALHA] Foram encontradas {len(erros)} categoria(s) de inconsistência. Consulte '{caminho_log}'.")
        sys.exit(1)
    else:
        print("[SUCESSO] Todos os arquivos CSV passaram na auditoria de integridade!")


if __name__ == "__main__":
    validar_repositorio()
