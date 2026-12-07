import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import sys
import pandas as pd

DIRETORIO_RAIZ = Path(__file__).resolve().parent.parent
ARQUIVO_LOG = DIRETORIO_RAIZ / "logs" / "relatorio_validacao.md"


def gravar_relatorio(
    etapa: str,
    resumo_arquivos: list[tuple[str, int, int, str]],
    metricas_prisma: dict[str, int],
    contagem_origens: dict[str, int],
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
        "## 1. Inventário de Datasets (Arquitetura 00–04)",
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
            f"| 0. Critérios protocolados (`00`) | {metricas_prisma.get('total_00', 0)} |",
            f"| 1. Identificação bruta (`01`) | {metricas_prisma.get('total_01', 0)} |",
            f"| 2. Excluídos/Duplicados na triagem (`02`) | {metricas_prisma.get('excluidos', 0)} |",
            f"| 3. Pendentes na triagem (`02`) | {metricas_prisma.get('pendentes', 0)} |",
            f"| 4. Elegibilidade temática (`03`) | {metricas_prisma.get('total_03', 0)} |",
            f"| 5. Corpus final incluído (`04`) | {metricas_prisma.get('total_04', 0)} |",
        ])

    if contagem_origens:
        linhas.extend([
            "",
            "## 3. Distribuição por Origem dos Dados Brutos (`01_identificacao_bruta`)",
            "",
            "| Origem da Aquisição | Registros |",
            "| :--- | :---: |",
        ])
        for origem, qtd in contagem_origens.items():
            linhas.append(f"| `{origem}` | {qtd} |")

    linhas.extend([
        "",
        "## 4. Diagnóstico de Erros e Avisos",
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


def validar_datapackage(base_dir: Path, erros: list[str], avisos: list[str]) -> None:
    """Garante que datapackage.json está sincronizado com os arquivos e colunas reais de dados/."""
    caminho_dp = DIRETORIO_RAIZ / "datapackage.json"
    if not caminho_dp.exists():
        avisos.append("[AVISO] Arquivo `datapackage.json` não encontrado na raiz para validação FAIR.")
        return

    try:
        dp = json.loads(caminho_dp.read_text(encoding="utf-8"))
    except Exception as e:
        erros.append(f"[ERRO] `datapackage.json` possui sintaxe JSON inválida: {e}")
        return

    recursos = dp.get("resources", [])
    if not recursos:
        erros.append("[ERRO] `datapackage.json` não possui recursos definidos em `resources`.")
        return

    caminhos_declarados = set()
    for res in recursos:
        rel_path = res.get("path", "")
        caminhos_declarados.add(rel_path)
        arq_csv = DIRETORIO_RAIZ / rel_path

        if not arq_csv.exists():
            erros.append(f"[ERRO] Recurso declarado em `datapackage.json` não existe: `{rel_path}`")
            continue

        campos_dp = [f.get("name", "").strip() for f in res.get("schema", {}).get("fields", [])]
        df_head = pd.read_csv(arq_csv, nrows=0, sep=",", encoding="utf-8")
        colunas_csv = [c.strip() for c in df_head.columns]

        if campos_dp != colunas_csv:
            faltando_no_dp = [c for c in colunas_csv if c not in campos_dp]
            sobrando_no_dp = [c for c in campos_dp if c not in colunas_csv]
            erros.append(
                f"[ERRO] Esquema FAIR dessincronizado em `{rel_path}`: "
                f"faltando no datapackage={faltando_no_dp}, sobrando no datapackage={sobrando_no_dp}."
            )

    for csv_real in sorted(base_dir.glob("*.csv")):
        rel_real = f"dados/{csv_real.name}"
        if rel_real not in caminhos_declarados:
            avisos.append(f"[AVISO] CSV `{rel_real}` existe em `dados/`, mas não está catalogado no `datapackage.json`.")


def validar_regras_identificacao_bruta(df_01: pd.DataFrame, erros: list[str]) -> dict[str, int]:
    """Valida restrições de domínio e obrigatoriedade de 01_identificacao_bruta.csv."""
    contagem_origens = {"Manual": 0, "Online": 0, "Arquivo Fonte": 0}

    for idx, row in df_01.iterrows():
        linha_num = idx + 2  # +1 índice 0-based, +1 cabeçalho
        id_ref = row.get("id_ref", "").strip()

        if not re.match(r"^REF[0-9]{3,}$", id_ref):
            erros.append(f"[ERRO] Linha {linha_num} de `01_identificacao_bruta.csv`: `id_ref` inválido (`{id_ref}`).")

        if not row.get("base_busca", "").strip():
            erros.append(f"[ERRO] Registro `{id_ref}` (linha {linha_num}): campo obrigatório `base_busca` vazio.")

        if not row.get("titulo", "").strip():
            erros.append(f"[ERRO] Registro `{id_ref}` (linha {linha_num}): campo obrigatório `titulo` vazio.")

        ano = row.get("ano", "").strip()
        if ano and not re.match(r"^([0-9]{4}|XXXX)$", ano):
            erros.append(f"[ERRO] Registro `{id_ref}` (linha {linha_num}): formato de `ano` inválido (`{ano}`).")

        origem = row.get("origem_dados", "").strip()
        if origem.lower() == "manual":
            contagem_origens["Manual"] += 1
        elif origem.lower() == "online":
            contagem_origens["Online"] += 1
        elif  origem.lower() == "arquivo fonte":
            contagem_origens["Arquivo Fonte"] += 1
        else:
            erros.append(
                f"[ERRO] Registro `{id_ref}` (linha {linha_num}): `origem_dados` inválido (`{origem}`). "
                "Valores aceitos: Manual (qualquer caixa), Online ou Arquivo Fonte."
            )

    return contagem_origens


def validar_repositorio(diretorio_dados: str = "dados", pos_enriquecimento: bool = False) -> None:
    base_dir = DIRETORIO_RAIZ / diretorio_dados
    etapa_nome = "Pós-Enriquecimento" if pos_enriquecimento else "Portão de Entrada"

    arquivos_obrigatorios = {
        "criterios": base_dir / "00_criterios_inclusao_exclusao.csv",
        "identificacao": base_dir / "01_identificacao_bruta.csv",
        "triagem": base_dir / "02_triagem_decisao.csv",
        "elegibilidade": base_dir / "03_elegibilidade_eixos_tematicos.csv",
        "corpus": base_dir / "04_corpus_final_extracao.csv",
    }

    arquivos_derivados = {
        "enriquecido": base_dir / "01_identificacao_bruta_enriquecido.csv",
        "completa": base_dir / "01_identificacao_completa.csv",
    }

    erros: list[str] = []
    avisos: list[str] = []
    dfs: dict[str, pd.DataFrame] = {}
    resumo_arquivos: list[tuple[str, int, int, str]] = []

    # 1. Validar contrato datapackage.json logo na entrada
    validar_datapackage(base_dir, erros, avisos)

    # 2. Carregar e validar arquivos obrigatórios (00 a 04) com separador padrão ','
    for nome, caminho in arquivos_obrigatorios.items():
        if not caminho.exists():
            erros.append(f"[ERRO] Arquivo obrigatório ausente: `{caminho.name}`")
            resumo_arquivos.append((caminho.name, 0, 0, "Ausente (Erro)"))
            continue
        try:
            df = pd.read_csv(caminho, sep=",", encoding="utf-8", dtype=str).fillna("")
            df.columns = [c.strip() for c in df.columns]
            for col_chave in ("id_ref", "codigo_criterio"):
                if col_chave in df.columns:
                    df[col_chave] = df[col_chave].str.strip()
            dfs[nome] = df
            resumo_arquivos.append((caminho.name, len(df), len(df.columns), "OK"))
            print(f"[OK] {caminho.name}: {len(df)} registros carregados ({len(df.columns)} colunas).")
        except Exception as e:
            erros.append(f"[ERRO] Falha ao ler `{caminho.name}` (verifique UTF-8 e vírgulas): {e}")
            resumo_arquivos.append((caminho.name, 0, 0, "Erro de leitura"))

    # 3. Carregar e validar arquivos derivados da família 01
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
            df_der = pd.read_csv(caminho, sep=",", encoding="utf-8", dtype=str).fillna("")
            df_der.columns = [c.strip() for c in df_der.columns]
            if "id_ref" in df_der.columns:
                df_der["id_ref"] = df_der["id_ref"].str.strip()
            dfs[nome] = df_der
            resumo_arquivos.append((caminho.name, len(df_der), len(df_der.columns), "OK"))
            print(f"[OK] {caminho.name}: {len(df_der)} registros carregados ({len(df_der.columns)} colunas).")
        except Exception as e:
            erros.append(f"[ERRO] Falha ao ler `{caminho.name}`: {e}")
            resumo_arquivos.append((caminho.name, 0, 0, "Erro de leitura"))

    if len(set(arquivos_obrigatorios.keys()) - set(dfs.keys())) > 0:
        gravar_relatorio(etapa_nome, resumo_arquivos, {}, {}, erros, avisos)
        for err in erros:
            print(err)
        sys.exit(1)

    df_00 = dfs["criterios"]
    df_01 = dfs["identificacao"]
    df_02 = dfs["triagem"]
    df_03 = dfs["elegibilidade"]
    df_04 = dfs["corpus"]

    # 4. Validar regras de domínio e origem_dados em 01_identificacao_bruta.csv
    contagem_origens = validar_regras_identificacao_bruta(df_01, erros)

    # 5. Validar chaves primárias
    if "codigo_criterio" not in df_00.columns or df_00["codigo_criterio"].duplicated().any():
        erros.append("[ERRO] Coluna `codigo_criterio` ausente ou com duplicatas em `00_criterios_inclusao_exclusao.csv`.")

    for nome in ["identificacao", "triagem", "elegibilidade", "corpus", "enriquecido", "completa"]:
        if nome not in dfs:
            continue
        df = dfs[nome]
        if "id_ref" not in df.columns:
            erros.append(f"[ERRO] Coluna `id_ref` ausente em `{nome}`.")
            continue
        if (df["id_ref"] == "").any():
            erros.append(f"[ERRO] Registros com `id_ref` vazio em `{nome}`.")
        if df["id_ref"].duplicated().any():
            dups = df[df["id_ref"].duplicated()]["id_ref"].tolist()
            erros.append(f"[ERRO] Chaves `id_ref` duplicadas em `{nome}`: {dups}")

    # 6. Validar integridade referencial 00 -> 02 e 01 -> 02 -> 03 -> 04
    codigos_validos = set(df_00["codigo_criterio"]) if "codigo_criterio" in df_00.columns else set()
    ids_01 = set(df_01["id_ref"])
    ids_02 = set(df_02["id_ref"])
    ids_03 = set(df_03["id_ref"])
    ids_04 = set(df_04["id_ref"])

    orfaos_02 = ids_02 - ids_01
    if orfaos_02:
        erros.append(f"[ERRO] Registros em `02_triagem_decisao` ausentes em `01_identificacao`: {sorted(orfaos_02)}")

    faltantes_02 = ids_01 - ids_02
    if faltantes_02:
        if pos_enriquecimento:
            erros.append(f"[ERRO] Registros de `01_identificacao` ausentes em `02_triagem_decisao`: {sorted(faltantes_02)}")
        else:
            avisos.append(f"[AVISO] {len(faltantes_02)} registro(s) novo(s) em `01` serão adicionados como 'Pendente' em `02_triagem_decisao.csv`.")

    if "codigo_criterio" in df_02.columns:
        for _, row in df_02.iterrows():
            cod = row["codigo_criterio"].strip()
            st = row.get("status_triagem", "").strip()
            if st != "Pendente" and cod not in codigos_validos:
                erros.append(
                    f"[ERRO] Critério inválido `{cod}` no registro `{row['id_ref']}` de `02_triagem_decisao.csv`."
                )

    if "status_triagem" in df_02.columns:
        aprovados_02 = set(df_02[df_02["status_triagem"].str.strip() == "Aprovado"]["id_ref"])
        divergencia_02_03 = aprovados_02.symmetric_difference(ids_03)
        if divergencia_02_03:
            erros.append(
                f"[ERRO] Divergência entre 'Aprovado' em `02_triagem_decisao` ({len(aprovados_02)}) "
                f"e registros em `03_elegibilidade` ({len(ids_03)}): {sorted(divergencia_02_03)}"
            )

    orfaos_04 = ids_04 - ids_03
    if orfaos_04:
        erros.append(f"[ERRO] Registros em `04_corpus_final` ausentes em `03_elegibilidade`: {sorted(orfaos_04)}")

    # 7. Sincronismo da família 01
    for nome_der, arq_der in [("enriquecido", "01_identificacao_bruta_enriquecido.csv"), ("completa", "01_identificacao_completa.csv")]:
        if nome_der in dfs and "id_ref" in dfs[nome_der].columns:
            diff_der = ids_01.symmetric_difference(set(dfs[nome_der]["id_ref"]))
            if diff_der:
                if pos_enriquecimento:
                    erros.append(f"[ERRO] Dessincronização entre `01_identificacao_bruta.csv` e `{arq_der}`: {sorted(diff_der)}")
                else:
                    avisos.append(f"[AVISO] {len(diff_der)} ID(s) aguardando sincronização em `{arq_der}`.")

    # 8. Métricas PRISMA
    status_02 = df_02["status_triagem"].str.strip() if "status_triagem" in df_02.columns else pd.Series(dtype=str)
    excluidos = int(status_02.isin(["Excluído", "Duplicado"]).sum()) if not status_02.empty else 0
    pendentes = int((status_02 == "Pendente").sum()) if not status_02.empty else 0

    metricas_prisma = {
        "total_00": len(df_00),
        "total_01": len(df_01),
        "excluidos": excluidos,
        "pendentes": pendentes,
        "total_03": len(df_03),
        "total_04": len(df_04),
    }

    gravar_relatorio(etapa_nome, resumo_arquivos, metricas_prisma, contagem_origens, erros, avisos)

    if erros:
        print("\n--- FALHAS ENCONTRADAS ---")
        for err in erros:
            print(err)
        sys.exit(1)
    else:
        print(f"\n[SUCESSO] Auditoria ({etapa_nome}) concluída sem falhas!")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Validador de integridade dos dados PRISMA (00–04).")
    parser.add_argument(
        "--pos-enriquecimento",
        action="store_true",
        help="Valida também a sincronização completa dos arquivos derivados após o pipeline.",
    )
    args = parser.parse_args()
    validar_repositorio(pos_enriquecimento=args.pos_enriquecimento)
