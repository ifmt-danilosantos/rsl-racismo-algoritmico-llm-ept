from pathlib import Path
import shutil
import pandas as pd

DIRETORIO_RAIZ = Path(__file__).resolve().parent.parent
DIR_DADOS = DIRETORIO_RAIZ / "dados"
DIR_BACKUP = DIR_DADOS / "backup_pre_migracao"

# Mapeamento inicial de critérios padrão do protocolo
CRITERIOS_PADRAO = [
    {
        "codigo_criterio": "CI01",
        "tipo": "Inclusão",
        "rotulo": "Aprovado na triagem",
        "descricao": "Atende ao recorte temporal, idioma, tipo de documento e articula temática relevante para a RSL.",
        "etapa_aplicacao": "Triagem",
    },
    {
        "codigo_criterio": "CE01",
        "tipo": "Exclusão",
        "rotulo": "Fora do escopo",
        "descricao": "Estudo não aborda Educação Profissional e Tecnológica (EPT), inteligência artificial/LLMs ou educação.",
        "etapa_aplicacao": "Triagem",
    },
    {
        "codigo_criterio": "CE02",
        "tipo": "Exclusão",
        "rotulo": "Sem recorte étnico-racial/viés",
        "descricao": "Não discute racismo algorítmico, vieses raciais, relações étnico-raciais ou ações afirmativas.",
        "etapa_aplicacao": "Triagem",
    },
    {
        "codigo_criterio": "CE03",
        "tipo": "Exclusão",
        "rotulo": "Fora do recorte temporal",
        "descricao": "Obra publicada fora da janela temporal estabelecida no protocolo (2016–2026).",
        "etapa_aplicacao": "Triagem",
    },
    {
        "codigo_criterio": "CE04",
        "tipo": "Exclusão",
        "rotulo": "Tipo de documento inválido",
        "descricao": "Não constitui produção científica elegível (ex.: notícia, edital, resumo simples, expediente ou link quebrado).",
        "etapa_aplicacao": "Triagem",
    },
    {
        "codigo_criterio": "CE05",
        "tipo": "Exclusão",
        "rotulo": "Duplicado/Erro de arquivo",
        "descricao": "Registro duplicado na base de identificação ou metadado corrompido.",
        "etapa_aplicacao": "Triagem",
    },
]


def main():
    arq_01 = DIR_DADOS / "01_identificacao_bruta.csv"
    if not arq_01.exists():
        raise FileNotFoundError(f"Arquivo base não encontrado: {arq_01}")

    df_01 = pd.read_csv(arq_01, dtype=str).fillna("")
    if "status_triagem" not in df_01.columns:
        print("A tabela 01_identificacao_bruta.csv já parece estar migrada (sem coluna 'status_triagem').")
        return

    # 1. Backup de segurança antes de alterar qualquer arquivo
    DIR_BACKUP.mkdir(parents=True, exist_ok=True)
    for csv_file in DIR_DADOS.glob("*.csv"):
        shutil.copy2(csv_file, DIR_BACKUP / csv_file.name)
    print(f"[BACKUP] Cópia de segurança salva em: {DIR_BACKUP}")

    # 2. Construir mapa de critérios (incluindo eventuais motivos personalizados presentes no CSV)
    criterios = list(CRITERIOS_PADRAO)
    mapa_rotulo_codigo = {c["rotulo"].lower(): c["codigo_criterio"] for c in criterios}

    motivos_existentes = sorted({
        m.strip() for m in df_01.get("motivo_exclusao", pd.Series(dtype=str)).tolist()
        if m.strip() and m.strip().upper() != "N/A"
    })

    proximo_idx_ce = len([c for c in criterios if c["tipo"] == "Exclusão"]) + 1
    for motivo in motivos_existentes:
        if motivo.lower() not in mapa_rotulo_codigo:
            codigo = f"CE{proximo_idx_ce:02d}"
            proximo_idx_ce += 1
            criterios.append({
                "codigo_criterio": codigo,
                "tipo": "Exclusão",
                "rotulo": motivo,
                "descricao": f"Critério de exclusão migrado da triagem inicial: {motivo}.",
                "etapa_aplicacao": "Triagem",
            })
            mapa_rotulo_codigo[motivo.lower()] = codigo

    df_00 = pd.DataFrame(criterios)
    arq_00 = DIR_DADOS / "00_criterios_inclusao_exclusao.csv"
    df_00.to_csv(arq_00, index=False, encoding="utf-8")
    print(f"[OK] Criado: {arq_00.name} ({len(df_00)} critérios)")

    # 3. Gerar 02_triagem_decisao.csv a partir das decisões de 01_identificacao_bruta.csv
    linhas_02 = []
    for _, row in df_01.iterrows():
        status = row.get("status_triagem", "").strip() or "Pendente"
        motivo = row.get("motivo_exclusao", "").strip()

        if status == "Aprovado":
            codigo = "CI01"
            rotulo_motivo = "Aprovado na triagem"
        elif motivo and motivo.upper() != "N/A":
            codigo = mapa_rotulo_codigo.get(motivo.lower(), "CE01")
            rotulo_motivo = motivo
        elif status == "Excluído":
            codigo = "CE01"
            rotulo_motivo = "Fora do escopo"
        else:
            codigo = "N/A"
            rotulo_motivo = "N/A"

        linhas_02.append({
            "id_ref": row["id_ref"].strip(),
            "titulo": row["titulo"].strip(),
            "status_triagem": status,
            "codigo_criterio": codigo,
            "motivo_triagem": rotulo_motivo,
            "observacao": "",
        })

    df_02_novo = pd.DataFrame(linhas_02)
    arq_02_novo = DIR_DADOS / "02_triagem_decisao.csv"
    df_02_novo.to_csv(arq_02_novo, index=False, encoding="utf-8")
    print(f"[OK] Criado: {arq_02_novo.name} ({len(df_02_novo)} decisões)")

    # 4. Deslocar famílias antigas (03 -> 04 e 02 -> 03)
    arq_03_antigo = DIR_DADOS / "03_corpus_final_extracao.csv"
    arq_04_novo = DIR_DADOS / "04_corpus_final_extracao.csv"
    if arq_03_antigo.exists():
        arq_03_antigo.replace(arq_04_novo)
        print(f"[OK] Deslocado: 03_corpus_final_extracao.csv -> {arq_04_novo.name}")

    arq_02_antigo = DIR_DADOS / "02_triagem_eixos_tematicos.csv"
    arq_03_novo = DIR_DADOS / "03_elegibilidade_eixos_tematicos.csv"
    if arq_02_antigo.exists():
        arq_02_antigo.replace(arq_03_novo)
        print(f"[OK] Deslocado: 02_triagem_eixos_tematicos.csv -> {arq_03_novo.name}")

    # 5. Limpar colunas de triagem da família 01 (bruta, enriquecida e completa)
    colunas_triagem = ["status_triagem", "motivo_exclusao"]
    for nome_01 in [
        "01_identificacao_bruta.csv",
        "01_identificacao_bruta_enriquecido.csv",
        "01_identificacao_completa.csv",
    ]:
        caminho_01 = DIR_DADOS / nome_01
        if caminho_01.exists():
            df_temp = pd.read_csv(caminho_01, dtype=str).fillna("")
            cols_remover = [c for c in colunas_triagem if c in df_temp.columns]
            if cols_remover:
                df_temp = df_temp.drop(columns=cols_remover)
                df_temp.to_csv(caminho_01, index=False, encoding="utf-8")
                print(f"[OK] Limpo: {nome_01} (removidas colunas {cols_remover})")

    print("\nMigração concluída com sucesso!")


if __name__ == "__main__":
    main()