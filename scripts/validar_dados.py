# Esse script valida os CSVs do pipeline (quando presentes), verifica regras de negócio e mantém compatibilidade total com o GitHub Action
import argparse
from datetime import datetime, timezone
from pathlib import Path
import sys
import pandas as pd

DIRETORIO_RAIZ = Path(__file__).resolve().parent.parent
ARQUIVO_LOG = DIRETORIO_RAIZ / "logs" / "relatorio_validacao.md"


def gravar_relatorio(
    etapa: str,
    resumo_arquivos: list[tuple[str, int, int, str]],
    metricas_prisma: dict[str, int],
    erros: list[str],
    avisos: list[str],
) -> None:
    """Grava o relatório de integridade referencial e estrutural em logs/relatorio_validacao.md."""
    ARQUIVO_LOG.parent.mkdir(parents=True, exist_ok=True)
    agora = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    status_geral = "APROVADO" if not erros else "REPROVADO"

    linhas = [
        f"# Relatório de Auditoria de Integridade ({etapa})",
        "",
        f"- **Data/Hora da Execução:** `{agora}`",
        f"- **Status Geral:** **{status_geral}**",
        "",
        "## 1. Inventário de Datasets",
        "",
        "| Arquivo | Registros | Colunas | Situação |",
        "| :--- | :---: | :---: | :--- |",
    ]

    for nome_arq, qtd_reg, qtd_col, sit in resumo_arquivos:
        linhas.append(f"| `{nome_arq}` | {qtd_reg} | {qtd_col} | {sit} |")

    if metricas_prisma:
        linhas.extend([
            "",
            "## 2. Resumo do Fluxo PRISMA",
            "",
            "| Etapa do Fluxo | Quantidade |",
            "| :--- | :---: |",
            f"| 1. Identificação bruta (`01`) | {metricas_prisma.get('total_01', 0)} |",
            f"| 2. Excluídos na triagem | {metricas_prisma.get('excluidos', 0)} |",
            f"| 3. Pendentes na triagem | {metricas_prisma.get('pendentes', 0)} |",
            f"| 4. Aprovados na triagem (`02`) | {metricas_prisma.get('total_02', 0)} |",
            f"| 5. Corpus final selecionado (`03`) | {metricas_prisma.get('total_03', 0)} |",
        ])

    linhas.extend([
        "",
        "## 3. Diagnóstico de Erros e Avisos",
        "",
    ])

    if erros:
        linhas.append("### Erros Críticos (Bloqueantes)\n")
        for err in erros:
            linhas.append(f"- {err}")
        linhas.append("")

    if avisos:
        linhas.append("### Avisos de Atenção\n")
        for av in avisos:
            linhas.append(f"- {av}")
        linhas.append("")

    if not erros and not avisos:
        linhas.append("_Nenhuma inconsistência estrutural ou referencial encontrada._\n")

    ARQUIVO_LOG.write_text("\n".join(linhas), encoding="utf-8")
    print(f"[LOG] Relatório salvo em: {ARQUIVO_LOG}")


def validar_repositorio(diretorio_dados: str = "dados", pos_enriquecimento: bool = False) -> None:
    base_dir = DIRETORIO_RAIZ / diretorio_dados
    etapa_nome = "Pós-Enriquecimento" if pos_enriquecimento else "Portão de Entrada"

    arquivos_obrigatorios = {
        "identificacao": base_dir / "01_identificacao_bruta.csv",
        "triagem": base_dir / "02_triagem_eixos_tematicos.csv",
        "corpus": base_dir / "03_corpus_final_extracao.csv",
    }

    arquivos_derivados = {
        "enriquecido": base_dir / "01_identificacao_bruta_enriquecido.csv",
        "completa": base_dir / "01_identificacao_completa.csv",
    }

    erros: list[str] = []
    avisos: list[str] = []
    dfs: dict[str, pd.DataFrame] = {}
    resumo_arquivos: list[tuple[str, int, int, str]] = []

    # 1. Verificar existência, codificação UTF-8 e estrutura dos arquivos obrigatórios
    for nome, caminho in arquivos_obrigatorios.items():
        if not caminho.exists():
            erros.append(f"[ERRO] Arquivo ausente: `{caminho.name}`")
            resumo_arquivos.append((caminho.name, 0, 0, "Ausente (Erro)"))
            continue
        try:
            df = pd.read_csv(caminho, sep=None, engine="python", encoding="utf-8", dtype=str).fillna("")
            df.columns = [c.strip() for c in df.columns]
            if "id_ref" in df.columns:
                df["id_ref"] = df["id_ref"].str.strip()
            dfs[nome] = df
            resumo_arquivos.append((caminho.name, len(df), len(df.columns), "OK"))
            print(f"[OK] {caminho.name}: {len(df)} registros carregados ({len(df.columns)} colunas).")
        except Exception as e:
            erros.append(f"[ERRO] Falha ao ler `{caminho.name}` (verifique codificação UTF-8): {e}")
            resumo_arquivos.append((caminho.name, 0, 0, "Erro de leitura"))

    # 2. Verificar arquivos derivados (01_enriquecido e 01_completa)
    for nome, caminho in arquivos_derivados.items():
        if not caminho.exists():
            if pos_enriquecimento:
                erros.append(f"[ERRO] Artefato derivado esperado não foi gerado: `{caminho.name}`")
                resumo_arquivos.append((caminho.name, 0, 0, "Não gerado (Erro)"))
            else:
                avisos.append(f"[AVISO] Artefato derivado `{caminho.name}` ainda não existe (será gerado pelo pipeline).")
                resumo_arquivos.append((caminho.name, 0, 0, "Pendente de geração"))
            continue

        try:
            df_der = pd.read_csv(caminho, sep=None, engine="python", encoding="utf-8", dtype=str).fillna("")
            df_der.columns = [c.strip() for c in df_der.columns]
            if "id_ref" in df_der.columns:
                df_der["id_ref"] = df_der["id_ref"].str.strip()
            dfs[nome] = df_der
            resumo_arquivos.append((caminho.name, len(df_der), len(df_der.columns), "OK"))
            print(f"[OK] {caminho.name}: {len(df_der)} registros carregados ({len(df_der.columns)} colunas).")
        except Exception as e:
            erros.append(f"[ERRO] Falha ao ler artefato derivado `{caminho.name}`: {e}")
            resumo_arquivos.append((caminho.name, 0, 0, "Erro de leitura"))

    if len({"identificacao", "triagem", "corpus"} - set(dfs.keys())) > 0:
        gravar_relatorio(etapa_nome, resumo_arquivos, {}, erros, avisos)
        for err in erros:
            print(err)
        sys.exit(1)

    df_id = dfs["identificacao"]
    df_tri = dfs["triagem"]
    df_cor = dfs["corpus"]

    # 3. Verificar unicidade de chaves primárias (id_ref) em todas as tabelas carregadas
    for nome, df in dfs.items():
        if "id_ref" not in df.columns:
            erros.append(f"[ERRO] Coluna `id_ref` ausente em `{nome}`. Colunas: {list(df.columns)}")
            continue
        if (df["id_ref"] == "").any():
            erros.append(f"[ERRO] Existem registros com `id_ref` vazio em `{nome}`.")
        if df["id_ref"].duplicated().any():
            dups = df[df["id_ref"].duplicated()]["id_ref"].tolist()
            erros.append(f"[ERRO] Chaves duplicadas em `{nome}`: {dups}")

    # 4. Verificar integridade referencial (chaves estrangeiras)
    if "id_ref" in df_id.columns and "id_ref" in df_tri.columns and "id_ref" in df_cor.columns:
        ids_01 = set(df_id["id_ref"])
        ids_02 = set(df_tri["id_ref"])
        ids_03 = set(df_cor["id_ref"])

        orfaos_02 = ids_02 - ids_01
        if orfaos_02:
            erros.append(f"[ERRO] Registros em `02_triagem` sem correspondência em `01_identificacao`: {sorted(orfaos_02)}")

        orfaos_03 = ids_03 - ids_02
        if orfaos_03:
            erros.append(f"[ERRO] Registros em `03_corpus` sem correspondência em `02_triagem`: {sorted(orfaos_03)}")

        # 5. Verificar consistência entre status_triagem na tabela 01 e registros na tabela 02
        if "status_triagem" in df_id.columns:
            status_norm = df_id["status_triagem"].str.strip()
            aprovados_01 = set(df_id[status_norm == "Aprovado"]["id_ref"])
            divergencia_triagem = aprovados_01.symmetric_difference(ids_02)
            if divergencia_triagem:
                erros.append(
                    f"[ERRO] Divergência entre `'Aprovado'` na tabela 01 ({len(aprovados_01)}) "
                    f"e registros na tabela 02 ({len(ids_02)}): {sorted(divergencia_triagem)}"
                )

        # 6. Validação específica de sincronismo pós-enriquecimento
        if pos_enriquecimento:
            for nome_der, arq_der in [("enriquecido", "01_identificacao_bruta_enriquecido.csv"), ("completa", "01_identificacao_completa.csv")]:
                if nome_der in dfs and "id_ref" in dfs[nome_der].columns:
                    ids_der = set(dfs[nome_der]["id_ref"])
                    diff_der = ids_01.symmetric_difference(ids_der)
                    if diff_der:
                        erros.append(
                            f"[ERRO] Dessincronização entre `01_identificacao_bruta.csv` e `{arq_der}`: {sorted(diff_der)}"
                        )
        else:
            for nome_der, arq_der in [("enriquecido", "01_identificacao_bruta_enriquecido.csv"), ("completa", "01_identificacao_completa.csv")]:
                if nome_der in dfs and "id_ref" in dfs[nome_der].columns:
                    novos_ids = ids_01 - set(dfs[nome_der]["id_ref"])
                    if novos_ids:
                        avisos.append(
                            f"[AVISO] {len(novos_ids)} novo(s) ID(s) em `01_identificacao_bruta.csv` aguardando enriquecimento em `{arq_der}`: {sorted(novos_ids)}"
                        )

    # 7. Métricas do fluxo PRISMA
    status_col = df_id["status_triagem"].str.strip() if "status_triagem" in df_id.columns else pd.Series(dtype=str)
    excluidos = int((status_col == "Excluído").sum()) if not status_col.empty else 0
    pendentes = int((status_col == "Pendente").sum()) if not status_col.empty else 0

    metricas_prisma = {
        "total_01": len(df_id),
        "excluidos": excluidos,
        "pendentes": pendentes,
        "total_02": len(df_tri),
        "total_03": len(df_cor),
    }

    print("\n--- RESUMO DO FLUXO PRISMA ---")
    print(f"1. Identificação bruta: {metricas_prisma['total_01']}")
    print(f"2. Excluídos na triagem: {metricas_prisma['excluidos']}")
    if pendentes:
        print(f"   Pendentes na triagem: {metricas_prisma['pendentes']}")
    print(f"3. Aprovados na triagem (eixos): {metricas_prisma['total_02']}")
    print(f"4. Corpus final selecionado: {metricas_prisma['total_03']}")

    gravar_relatorio(etapa_nome, resumo_arquivos, metricas_prisma, erros, avisos)

    if erros:
        print("\n--- FALHAS ENCONTRADAS ---")
        for err in erros:
            print(err)
        sys.exit(1)
    else:
        print(f"\n[SUCESSO] Auditoria ({etapa_nome}) concluída sem falhas!")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Validador de integridade dos dados PRISMA.")
    parser.add_argument(
        "--pos-enriquecimento",
        action="store_true",
        help="Valida também a sincronização completa dos arquivos derivados após o pipeline de enriquecimento.",
    )
    args = parser.parse_args()
    validar_repositorio(pos_enriquecimento=args.pos_enriquecimento)
