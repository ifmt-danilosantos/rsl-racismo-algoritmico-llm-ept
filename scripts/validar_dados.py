# Esse script valida os CSVs do pipeline (quando presentes), verifica regras de negócio e mantém compatibilidade total com o GitHub Action
import os
import re
import sys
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
    df = pd.read_csv(caminho, sep=None, engine="python", encoding="utf-8", dtype=str, low_memory=True, memory_map=False)
    df.columns = [c.strip() for c in df.columns]
    for col in df.columns:
        df[col] = df[col].apply(lambda x: x.strip() if isinstance(x, str) else x)
    return df


def validar_repositorio(diretorio_dados: str = "dados") -> None:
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
    dfs = {}

    # 1. Carregamento, codificação UTF-8 e verificação de colunas obrigatórias
    for nome_arq in arquivos_obrigatorios + arquivos_derivados:
        caminho = os.path.join(diretorio_dados, nome_arq)
        if not os.path.exists(caminho):
            if nome_arq in arquivos_obrigatorios:
                erros.append(f"[ERRO] Arquivo obrigatório ausente: {caminho}")
            else:
                avisos.append(f"[AVISO] Arquivo derivado opcional não encontrado: {caminho}")
            continue

        try:
            df = carregar_csv_normalizado(caminho)
            dfs[nome_arq] = df
            print(f"[OK] {caminho}: {len(df)} registros ({len(df.columns)} colunas).")

            colunas_faltantes = [c for c in COLUNAS_OBRIGATORIAS[nome_arq] if c not in df.columns]
            if colunas_faltantes:
                erros.append(f"[ERRO] Colunas obrigatórias ausentes em {nome_arq}: {colunas_faltantes}")
        except Exception as e:
            erros.append(f"[ERRO] Falha ao ler {caminho} (verifique UTF-8 e formatação): {e}")

    if any(arq not in dfs for arq in arquivos_obrigatorios):
        for err in erros:
            print(err)
        sys.exit(1)

    # 2. Validação de chaves primárias (nulos, padrão REF-XXX e duplicatas)
    for nome_arq, df in dfs.items():
        if "id_ref" not in df.columns:
            continue

        nulos = df["id_ref"].isna() | (df["id_ref"] == "")
        if nulos.any():
            erros.append(f"[ERRO] {nulos.sum()} registro(s) sem 'id_ref' em {nome_arq}.")

        ids_validos = df.loc[~nulos, "id_ref"]
        invalidos_regex = [i for i in ids_validos if not PADRAO_ID_REF.match(i)]
        if invalidos_regex:
            erros.append(f"[ERRO] Formato inválido de 'id_ref' em {nome_arq}: {invalidos_regex}")

        dups = ids_validos[ids_validos.duplicated()].unique().tolist()
        if dups:
            erros.append(f"[ERRO] Chaves 'id_ref' duplicadas em {nome_arq}: {dups}")

    df_01 = dfs["01_identificacao_bruta.csv"]
    df_02 = dfs["02_triagem_eixos_tematicos.csv"]
    df_03 = dfs["03_corpus_final_extracao.csv"]

    ids_01 = set(df_01["id_ref"].dropna())
    ids_02 = set(df_02["id_ref"].dropna())
    ids_03 = set(df_03["id_ref"].dropna())

    # 3. Integridade referencial entre as etapas PRISMA e arquivos derivados
    for arq_der in arquivos_derivados:
        if arq_der in dfs:
            ids_der = set(dfs[arq_der]["id_ref"].dropna())
            diff_der = ids_01.symmetric_difference(ids_der)
            if diff_der:
                erros.append(
                    f"[ERRO] Divergência de 'id_ref' entre 01_identificacao_bruta.csv ({len(ids_01)}) "
                    f"e {arq_der} ({len(ids_der)}): {sorted(diff_der)}"
                )

    orfaos_02 = ids_02 - ids_01
    if orfaos_02:
        erros.append(f"[ERRO] Registros em 02_triagem sem correspondência em 01_identificacao: {sorted(orfaos_02)}")

    orfaos_03 = ids_03 - ids_02
    if orfaos_03:
        erros.append(f"[ERRO] Registros em 03_corpus sem correspondência em 02_triagem: {sorted(orfaos_03)}")

    # 4. Regras de negócio da triagem e seleção qualitativa
    if "status_triagem" in df_01.columns:
        status_validos = {"Aprovado", "Excluído"}
        status_desconhecidos = set(df_01["status_triagem"].dropna()) - status_validos
        if status_desconhecidos:
            erros.append(f"[ERRO] Valores inválidos em 'status_triagem' (01): {status_desconhecidos}")

        aprovados_01 = set(df_01.loc[df_01["status_triagem"] == "Aprovado", "id_ref"].dropna())
        divergencia_triagem = aprovados_01.symmetric_difference(ids_02)
        if divergencia_triagem:
            erros.append(
                f"[ERRO] Divergência entre 'Aprovado' na tabela 01 ({len(aprovados_01)}) "
                f"e registros na tabela 02 ({len(ids_02)}): {sorted(divergencia_triagem)}"
            )

        if "motivo_exclusao" in df_01.columns:
            excluidos_sem_motivo = df_01[
                (df_01["status_triagem"] == "Excluído") &
                (df_01["motivo_exclusao"].isna() | (df_01["motivo_exclusao"].isin(["", "N/A", "-"])))
            ]["id_ref"].tolist()
            if excluidos_sem_motivo:
                erros.append(f"[ERRO] Registros 'Excluído' na tabela 01 sem 'motivo_exclusao': {excluidos_sem_motivo}")

    if {"aprovado_interseccional", "aprovado_resolutividade"}.issubset(df_02.columns):
        df_02_idx = df_02.set_index("id_ref")
        for ref_id in ids_03:
            if ref_id in df_02_idx.index:
                row = df_02_idx.loc[ref_id]
                if row["aprovado_interseccional"] != "Sim" or row["aprovado_resolutividade"] != "Sim":
                    erros.append(
                        f"[ERRO] {ref_id} está no corpus final (03), mas não possui 'Sim' em ambas "
                        f"as colunas de elegibilidade qualitativa na tabela 02."
                    )

    # 5. Relatório consolidado do fluxo PRISMA
    print("\n--- RESUMO DO FLUXO PRISMA ---")
    print(f"1. Identificação bruta: {len(df_01)}")
    if "status_triagem" in df_01.columns:
        excluidos = (df_01["status_triagem"] == "Excluído").sum()
        print(f"2. Excluídos na triagem: {excluidos}")
    print(f"3. Aprovados na triagem (eixos): {len(df_02)}")
    print(f"4. Corpus final selecionado: {len(df_03)}")

    if avisos:
        print("\n--- AVISOS ---")
        for av in avisos:
            print(av)

    if erros:
        print("\n--- FALHAS ENCONTRADAS ---")
        for err in erros:
            print(err)
        sys.exit(1)
    else:
        print("\n[SUCESSO] Todos os arquivos CSV passaram na auditoria completa de integridade!")


if __name__ == "__main__":
    validar_repositorio()
