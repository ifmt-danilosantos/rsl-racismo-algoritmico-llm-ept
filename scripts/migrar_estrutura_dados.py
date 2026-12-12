"""Migra a estrutura tabular da RSL para o modelo relacional normalizado.

Este módulo executa uma migração única e idempotente dos arquivos CSV da
Revisão Sistemática da Literatura (protocolo PRISMA), desacoplando as
decisões de triagem da tabela de identificação bruta e reorganizando as
famílias de tabelas em ordem sequencial de etapas.

As cinco etapas executadas pela migração são:
    1. Backup de segurança de todos os arquivos ``*.csv`` existentes em
       ``dados/backup_pre_migracao/``.
    2. Criação da tabela de domínio ``00_criterios_inclusao_exclusao.csv``
       com os critérios padrão do protocolo (``CI01``, ``CE01`` a ``CE05``)
       e eventuais motivos personalizados encontrados na base bruta.
    3. Extração das decisões de triagem de ``01_identificacao_bruta.csv`` para
       a nova tabela relacional ``02_triagem_decisao.csv``.
    4. Deslocamento das famílias anteriores para acomodar a nova etapa:
       - ``03_corpus_final_extracao.csv`` -> ``04_corpus_final_extracao.csv``
       - ``02_triagem_eixos_tematicos.csv`` ->
         ``03_elegibilidade_eixos_tematicos.csv``
    5. Remoção das colunas redundantes ``status_triagem`` e
       ``motivo_exclusao`` dos arquivos da família 01
       (``01_identificacao_bruta.csv``,
       ``01_identificacao_bruta_enriquecido.csv`` e
       ``01_identificacao_completa.csv``).

Entradas:
    - ``dados/01_identificacao_bruta.csv`` (contendo ``status_triagem``).
    - ``dados/02_triagem_eixos_tematicos.csv`` (opcional).
    - ``dados/03_corpus_final_extracao.csv`` (opcional).

Saídas:
    - ``dados/backup_pre_migracao/*.csv``: Cópias de segurança pré-migração.
    - ``dados/00_criterios_inclusao_exclusao.csv``: Catálogo de critérios.
    - ``dados/02_triagem_decisao.csv``: Tabela normalizada de decisões.
    - ``dados/03_elegibilidade_eixos_tematicos.csv`` e
      ``dados/04_corpus_final_extracao.csv``: Bases renomeadas.
"""

from pathlib import Path
import shutil

import pandas as pd

DIRETORIO_RAIZ: Path = Path(__file__).resolve().parent.parent
DIR_DADOS: Path = DIRETORIO_RAIZ / "dados"
DIR_BACKUP: Path = DIR_DADOS / "backup_pre_migracao"

# Mapeamento inicial de critérios padrão do protocolo
CRITERIOS_PADRAO: tuple[dict[str, str], ...] = (
    {
        "codigo_criterio": "CI01",
        "tipo": "Inclusão",
        "rotulo": "Aprovado na triagem",
        "descricao": (
            "Atende ao recorte temporal, idioma, tipo de documento e "
            "articula temática relevante para a RSL."
        ),
        "etapa_aplicacao": "Triagem",
    },
    {
        "codigo_criterio": "CE01",
        "tipo": "Exclusão",
        "rotulo": "Fora do escopo",
        "descricao": (
            "Estudo não aborda Educação Profissional e Tecnológica (EPT), "
            "inteligência artificial/LLMs ou educação."
        ),
        "etapa_aplicacao": "Triagem",
    },
    {
        "codigo_criterio": "CE02",
        "tipo": "Exclusão",
        "rotulo": "Sem recorte étnico-racial/viés",
        "descricao": (
            "Não discute racismo algorítmico, vieses raciais, relações "
            "étnico-raciais ou ações afirmativas."
        ),
        "etapa_aplicacao": "Triagem",
    },
    {
        "codigo_criterio": "CE03",
        "tipo": "Exclusão",
        "rotulo": "Fora do recorte temporal",
        "descricao": (
            "Obra publicada fora da janela temporal estabelecida no "
            "protocolo (2016–2026)."
        ),
        "etapa_aplicacao": "Triagem",
    },
    {
        "codigo_criterio": "CE04",
        "tipo": "Exclusão",
        "rotulo": "Tipo de documento inválido",
        "descricao": (
            "Não constitui produção científica elegível (ex.: notícia, "
            "edital, resumo simples, expediente ou link quebrado)."
        ),
        "etapa_aplicacao": "Triagem",
    },
    {
        "codigo_criterio": "CE05",
        "tipo": "Exclusão",
        "rotulo": "Duplicado/Erro de arquivo",
        "descricao": (
            "Registro duplicado na base de identificação ou metadado corrompido."
        ),
        "etapa_aplicacao": "Triagem",
    },
)

COLUNAS_TRIAGEM: tuple[str, ...] = ("status_triagem", "motivo_exclusao")

ARQUIVOS_FAMILIA_01: tuple[str, ...] = (
    "01_identificacao_bruta.csv",
    "01_identificacao_bruta_enriquecido.csv",
    "01_identificacao_completa.csv",
)


def main() -> None:
    """Executa a migração da estrutura de dados CSV da RSL com backup prévio.

    Verifica se ``01_identificacao_bruta.csv`` ainda contém a coluna
    ``status_triagem``. Caso já tenha sido migrada, encerra sem alterações.
    Caso contrário, realiza o backup dos CSVs atuais, cria as tabelas
    ``00_criterios_inclusao_exclusao.csv`` e ``02_triagem_decisao.csv``,
    renomeia as famílias 02 e 03 e remove as colunas de triagem da família 01.

    Raises:
        FileNotFoundError: Se o arquivo base ``01_identificacao_bruta.csv``
            não for encontrado em ``DIR_DADOS``.
    """
    arq_01 = DIR_DADOS / "01_identificacao_bruta.csv"
    if not arq_01.exists():
        raise FileNotFoundError(f"Arquivo base não encontrado: {arq_01}")

    df_01 = pd.read_csv(arq_01, dtype=str).fillna("")
    if "status_triagem" not in df_01.columns:
        print(
            "A tabela 01_identificacao_bruta.csv já parece estar migrada "
            "(sem coluna 'status_triagem')."
        )
        return

    # 1. Backup de segurança antes de alterar qualquer arquivo
    DIR_BACKUP.mkdir(parents=True, exist_ok=True)
    for csv_file in DIR_DADOS.glob("*.csv"):
        shutil.copy2(csv_file, DIR_BACKUP / csv_file.name)
    print(f"[BACKUP] Cópia de segurança salva em: {DIR_BACKUP}")

    # 2. Construir mapa de critérios (incluindo eventuais motivos personalizados presentes no CSV)
    criterios: list[dict[str, str]] = [dict(c) for c in CRITERIOS_PADRAO]
    mapa_rotulo_codigo: dict[str, str] = {
        c["rotulo"].lower(): c["codigo_criterio"] for c in criterios
    }

    motivos_existentes = sorted(
        {
            m.strip()
            for m in df_01.get(
                "motivo_exclusao", pd.Series(dtype=str)
            ).tolist()
            if m.strip() and m.strip().upper() != "N/A"
        }
    )

    proximo_idx_ce = (
        len([c for c in criterios if c["tipo"] == "Exclusão"]) + 1
    )
    for motivo in motivos_existentes:
        if motivo.lower() not in mapa_rotulo_codigo:
            codigo = f"CE{proximo_idx_ce:02d}"
            proximo_idx_ce += 1
            criterios.append(
                {
                    "codigo_criterio": codigo,
                    "tipo": "Exclusão",
                    "rotulo": motivo,
                    "descricao": (
                        "Critério de exclusão migrado da triagem inicial: "
                        f"{motivo}."
                    ),
                    "etapa_aplicacao": "Triagem",
                }
            )
            mapa_rotulo_codigo[motivo.lower()] = codigo

    df_00 = pd.DataFrame(criterios)
    arq_00 = DIR_DADOS / "00_criterios_inclusao_exclusao.csv"
    df_00.to_csv(arq_00, index=False, encoding="utf-8")
    print(f"[OK] Criado: {arq_00.name} ({len(df_00)} critérios)")

    # 3. Gerar 02_triagem_decisao.csv a partir das decisões de 01_identificacao_bruta.csv
    linhas_02: list[dict[str, str]] = []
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

        linhas_02.append(
            {
                "id_ref": row["id_ref"].strip(),
                "titulo": row["titulo"].strip(),
                "status_triagem": status,
                "codigo_criterio": codigo,
                "motivo_triagem": rotulo_motivo,
                "observacao": "",
            }
        )

    df_02_novo = pd.DataFrame(linhas_02)
    arq_02_novo = DIR_DADOS / "02_triagem_decisao.csv"
    df_02_novo.to_csv(arq_02_novo, index=False, encoding="utf-8")
    print(f"[OK] Criado: {arq_02_novo.name} ({len(df_02_novo)} decisões)")

    # 4. Deslocar famílias antigas (03 -> 04 e 02 -> 03)
    arq_03_antigo = DIR_DADOS / "03_corpus_final_extracao.csv"
    arq_04_novo = DIR_DADOS / "04_corpus_final_extracao.csv"
    if arq_03_antigo.exists():
        arq_03_antigo.replace(arq_04_novo)
        print(
            f"[OK] Deslocado: 03_corpus_final_extracao.csv -> {arq_04_novo.name}"
        )

    arq_02_antigo = DIR_DADOS / "02_triagem_eixos_tematicos.csv"
    arq_03_novo = DIR_DADOS / "03_elegibilidade_eixos_tematicos.csv"
    if arq_02_antigo.exists():
        arq_02_antigo.replace(arq_03_novo)
        print(
            f"[OK] Deslocado: 02_triagem_eixos_tematicos.csv -> {arq_03_novo.name}"
        )

    # 5. Limpar colunas de triagem da família 01 (bruta, enriquecida e completa)
    for nome_01 in ARQUIVOS_FAMILIA_01:
        caminho_01 = DIR_DADOS / nome_01
        if caminho_01.exists():
            df_temp = pd.read_csv(caminho_01, dtype=str).fillna("")
            cols_remover = [c for c in COLUNAS_TRIAGEM if c in df_temp.columns]
            if cols_remover:
                df_temp = df_temp.drop(columns=cols_remover)
                df_temp.to_csv(caminho_01, index=False, encoding="utf-8")
                print(
                    f"[OK] Limpo: {nome_01} (removidas colunas {cols_remover})"
                )

    print("Migração concluída com sucesso!")


if __name__ == "__main__":
    main()
