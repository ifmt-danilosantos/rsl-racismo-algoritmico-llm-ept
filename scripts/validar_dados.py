import os
import sys
import pandas as pd

def validar_repositorio(diretorio_dados="dados"):
    arquivos = {
        "identificacao": os.path.join(diretorio_dados, "01_identificacao_bruta.csv"),
        "triagem": os.path.join(diretorio_dados, "02_triagem_eixos_tematicos.csv"),
        "corpus": os.path.join(diretorio_dados, "03_corpus_final_extracao.csv"),
    }

    erros = []
    dfs = {}

    # 1. Verificar existência, codificação UTF-8 e detectar separador (, ou ;)
    for nome, caminho in arquivos.items():
        if not os.path.exists(caminho):
            erros.append(f"[ERRO] Arquivo ausente: {caminho}")
            continue
        try:
            df = pd.read_csv(caminho, sep=None, engine="python", encoding="utf-8")
            dfs[nome] = df
            print(f"[OK] {caminho}: {len(df)} registros carregados ({len(df.columns)} colunas).")
        except Exception as e:
            erros.append(f"[ERRO] Falha ao ler {caminho} (verifique codificação UTF-8): {e}")

    if len(dfs) < 3:
        for err in erros:
            print(err)
        sys.exit(1)

    df_id = dfs["identificacao"]
    df_tri = dfs["triagem"]
    df_cor = dfs["corpus"]

    # 2. Verificar unicidade de chaves primárias (id_ref)
    for nome, df in dfs.items():
        if "id_ref" not in df.columns:
            erros.append(f"[ERRO] Coluna 'id_ref' ausente em {nome}. Colunas encontradas: {list(df.columns)}")
            continue
        if df["id_ref"].duplicated().any():
            dups = df[df["id_ref"].duplicated()]["id_ref"].tolist()
            erros.append(f"[ERRO] Chaves duplicadas em {nome}: {dups}")

    # 3. Verificar integridade referencial (chaves estrangeiras)
    if "id_ref" in df_id.columns and "id_ref" in df_tri.columns and "id_ref" in df_cor.columns:
        ids_01 = set(df_id["id_ref"])
        ids_02 = set(df_tri["id_ref"])
        ids_03 = set(df_cor["id_ref"])

        orfaos_02 = ids_02 - ids_01
        if orfaos_02:
            erros.append(f"[ERRO] Registros em 02_triagem sem correspondência em 01_identificacao: {sorted(orfaos_02)}")

        orfaos_03 = ids_03 - ids_02
        if orfaos_03:
            erros.append(f"[ERRO] Registros em 03_corpus sem correspondência em 02_triagem: {sorted(orfaos_03)}")

        # 4. Verificar consistência entre status_triagem na tabela 01 e registros na tabela 02
        if "status_triagem" in df_id.columns:
            aprovados_01 = set(df_id[df_id["status_triagem"] == "Aprovado"]["id_ref"])
            divergencia_triagem = aprovados_01.symmetric_difference(ids_02)
            if divergencia_triagem:
                erros.append(
                    f"[ERRO] Divergência entre 'Aprovado' na tabela 01 ({len(aprovados_01)}) "
                    f"e registros na tabela 02 ({len(ids_02)}): {sorted(divergencia_triagem)}"
                )

    # 5. Exibir resumo do fluxo PRISMA
    print("\n--- RESUMO DO FLUXO PRISMA ---")
    print(f"1. Identificação bruta: {len(df_id)}")
    if "status_triagem" in df_id.columns:
        excluidos = (df_id["status_triagem"] == "Excluído").sum()
        print(f"2. Excluídos na triagem: {excluidos}")
    print(f"3. Aprovados na triagem (eixos): {len(df_tri)}")
    print(f"4. Corpus final selecionado: {len(df_cor)}")

    if erros:
        print("\n--- FALHAS ENCONTRADAS ---")
        for err in erros:
            print(err)
        sys.exit(1)
    else:
        print("\n[SUCESSO] Todos os arquivos CSV passaram na auditoria de integridade!")

if __name__ == "__main__":
    validar_repositorio()
