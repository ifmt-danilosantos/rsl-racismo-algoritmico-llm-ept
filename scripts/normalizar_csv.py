#!/usr/bin/env python3
"""Padroniza e higieniza os arquivos CSV da arquitetura 00–04 da RSL.

Este módulo executa a normalização estrutural, sintática e semântica de
todas as tabelas CSV do pipeline da Revisão Sistemática da Literatura
(protocolo PRISMA), alinhando cada arquivo aos esquemas declarados em
``datapackage.json`` (padrão Frictionless Data).

As operações aplicadas sobre cada tabela incluem:
    1. Leitura resiliente com detecção automática de separador e tentativa
       sequencial de codificações (``UTF-8``, ``UTF-8-SIG``, ``Latin-1`` e
       ``CP1252``).
    2. Higienização textual via ``base`` (reparo de *mojibake*, remoção de
       tags HTML/JATS, decodificação de entidades e colapso de espaços) e
       eliminação de linhas inteiramente vazias.
    3. Alinhamento da ordem e presença de colunas conforme o esquema de
       cada recurso definido em ``datapackage.json``.
    4. Padronização de chaves primárias/estrangeiras (``REFXXX``, ``CIXX``,
       ``CEXX``), anos (``YYYY`` ou ``XXXX``), DOIs/URLs, origem de dados,
       status de triagem e indicadores binários (``Sim``/``Não``).
    5. Gravação atômica em disco em ``UTF-8`` com separador vírgula e
       geração de relatório de auditoria em ``logs/relatorio_normalizacao.md``.

Entradas:
    - ``datapackage.json`` (opcional): Definição de esquemas e ordem de
      colunas esperada para os recursos CSV.
    - ``dados/00_criterios_inclusao_exclusao.csv`` até
      ``dados/04_corpus_final_extracao.csv``: Tabelas CSV do pipeline.

Saídas:
    - Arquivos CSV normalizados sobrescritos atomicamente em ``dados/``.
    - ``logs/relatorio_normalizacao.md``: Resumo técnico da execução.
"""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
import re
import sys
from typing import Any

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from base import (
    PASTA_DADOS,
    PASTA_LOGS,
    limpar_texto_bibliografico,
    normalizar_ano,
    normalizar_doi_ou_url,
    obter_esquema_datapackage,
    salvar_csv_atomico,
    salvar_texto_atomico,
)

ARQUIVOS_CSV: tuple[str, ...] = (
    "00_config_global.csv",
    "00_criterios_inclusao_exclusao.csv",
    "01_identificacao_bruta.csv",
    "01_identificacao_unica.csv",
    "01_identificacao_bruta_enriquecido.csv",
    "01_identificacao_completa.csv",
    "02_triagem_decisao.csv",
    "03_elegibilidade_eixos_tematicos.csv",
    "04_corpus_final_extracao.csv",
)

MARCADORES_AUSENTES: frozenset[str] = frozenset(
    {
        "",
        "n/a",
        "na",
        "nan",
        "none",
        "null",
        "nil",
        "-",
        "—",
        "não informado",
        "nao informado",
        "sem resumo",
        "não disponível",
        "nao disponivel",
    }
)

COLUNAS_TEXTUAIS_01: tuple[str, ...] = (
    "string_busca",
    "autores",
    "veiculo_publicacao",
    "doi_ou_url",
    "resumo",
    "palavras_chave",
)

ARQUIVOS_FAMILIA_01: frozenset[str] = frozenset(
    {
        "01_identificacao_bruta.csv",
        "01_identificacao_unica.csv",
        "01_identificacao_bruta_enriquecido.csv",
        "01_identificacao_completa.csv",
    }
)


def carregar_schemas_datapackage() -> dict[str, list[str]]:
    """Obtém a ordem esperada das colunas para cada CSV via ``datapackage.json``."""
    schemas: dict[str, list[str]] = {}
    for nome_arq in ARQUIVOS_CSV:
        nome_recurso = Path(nome_arq).stem
        campos = obter_esquema_datapackage(nome_recurso)
        if campos:
            schemas[nome_arq] = campos
    return schemas


def normalizar_ausente(valor: object) -> str:
    """Converte marcadores textuais de ausência em string vazia (``""``)."""
    if valor is None or pd.isna(valor):
        return ""
    texto = str(valor).strip()
    if texto.lower() in MARCADORES_AUSENTES:
        return ""
    return texto


def ler_csv_robusto(caminho: Path) -> tuple[pd.DataFrame, str]:
    """Lê arquivo CSV testando múltiplas codificações e detectando separador."""
    encodings = ("utf-8", "utf-8-sig", "latin-1", "cp1252")
    for enc in encodings:
        try:
            df = pd.read_csv(
                caminho, sep=None, engine="python", encoding=enc, dtype=str
            )
            return df, enc
        except UnicodeDecodeError:
            continue
    raise ValueError(f"Não foi possível decodificar o arquivo {caminho.name}.")


def padronizar_id_ref(id_val: str) -> str:
    """Padroniza identificadores de referência para o formato ``REFXXX``."""
    if not id_val:
        return ""
    numeros = re.findall(r"\d+", id_val)
    if numeros:
        return f"REF{int(numeros[0]):03d}"
    return id_val.upper()


def padronizar_id_cfg(id_val: str) -> str:
    """Padroniza identificadores de configuração para o formato ``CFGXXX``."""
    if not id_val:
        return ""
    numeros = re.findall(r"\d+", id_val)
    if numeros:
        return f"CFG{int(numeros[0]):03d}"
    return id_val.strip().upper()


def padronizar_codigo_criterio(cod: str) -> str:
    """Padroniza códigos de critério para ``CIXX``, ``CEXX`` ou ``N/A``."""
    if not cod or cod.upper() == "N/A":
        return "N/A" if cod.upper() == "N/A" else ""
    match = re.match(
        r"^(CI|CE)\s*[-_]?\s*(\d+)$", cod.strip(), flags=re.IGNORECASE
    )
    if match:
        return f"{match.group(1).upper()}{int(match.group(2)):02d}"
    return cod.strip().upper()


def padronizar_tipo_criterio(valor: str) -> str:
    """Padroniza o tipo de critério na tabela 00 para ``Inclusão``/``Exclusão``."""
    if not valor:
        return ""
    v = valor.strip().lower()
    if v in {"inclusao", "inclusão", "incluir", "ci"}:
        return "Inclusão"
    if v in {"exclusao", "exclusão", "excluir", "ce"}:
        return "Exclusão"
    return valor.strip()


def padronizar_ano_coluna(valor: str) -> str:
    """Garante conformidade estrita do campo ``ano`` com ``^([0-9]{4}|XXXX)$``."""
    if not valor:
        return ""
    v = valor.strip().upper()
    if v in {"XXXX", "S.D.", "S/D", "N/A", "NAN", "NONE"}:
        return "XXXX"
    v_sem_float = re.sub(r"\.0+$", "", v)
    return normalizar_ano(v_sem_float)


def padronizar_origem_dados(valor: str) -> str:
    """Padroniza variações de ``origem_dados`` para os domínios do protocolo."""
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


def padronizar_status_triagem(valor: str) -> str:
    """Padroniza variações de escrita da coluna ``status_triagem``."""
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
    """Padroniza respostas binárias para ``"Sim"`` ou ``"Não"``."""
    if not valor:
        return ""
    v = valor.strip().lower()
    if v in {"sim", "s", "yes", "y", "true", "1"}:
        return "Sim"
    if v in {"nao", "não", "n", "no", "false", "0"}:
        return "Não"
    return valor.strip()


def _aplicar_regras_familia(nome_arquivo: str, df: pd.DataFrame) -> tuple[pd.DataFrame, int]:
    """Aplica transformações e domínios específicos de cada família (00 a 04)."""
    dois_corrigidos = 0
    
    if nome_arquivo == "00_criterios_inclusao_exclusao.csv":
        if "tipo" in df.columns:
            df["tipo"] = df["tipo"].apply(padronizar_tipo_criterio)
        if "codigo_criterio" in df.columns:
            df = df.sort_values(by="codigo_criterio", kind="mergesort").reset_index(drop=True)
            
    elif nome_arquivo == "00_config_global.csv":
        if "id_cfg" in df.columns:
            df["id_cfg"] = df["id_cfg"].apply(padronizar_id_cfg)
        if "cfg_key" in df.columns:
            df["cfg_key"] = df["cfg_key"].str.strip().str.upper()
        if "id_cfg" in df.columns:
            df = df.sort_values(by="id_cfg", kind="mergesort").reset_index(drop=True)
    
    elif nome_arquivo in ARQUIVOS_FAMILIA_01:
        if "doi_ou_url" in df.columns:
            dois_antes = df["doi_ou_url"].copy()
            df["doi_ou_url"] = df["doi_ou_url"].apply(normalizar_doi_ou_url)
            dois_corrigidos = int((dois_antes != df["doi_ou_url"]).sum())

        if (
            nome_arquivo
            in {"01_identificacao_bruta.csv", "01_identificacao_unica.csv"}
            and "origem_dados" in df.columns
        ):
            df["origem_dados"] = df["origem_dados"].apply(
                padronizar_origem_dados
            )

    elif nome_arquivo == "02_triagem_decisao.csv":
        if "status_triagem" in df.columns:
            df["status_triagem"] = df["status_triagem"].apply(
                padronizar_status_triagem
            )
        if "motivo_triagem" in df.columns and "status_triagem" in df.columns:
            mask_aprovado_sem_motivo = (
                df["status_triagem"] == "Aprovado"
            ) & (df["motivo_triagem"] == "")
            df.loc[mask_aprovado_sem_motivo, "motivo_triagem"] = "N/A"

    elif nome_arquivo == "03_elegibilidade_eixos_tematicos.csv":
        if "motivo_exclusao_qualitativa" in df.columns:
            df["motivo_exclusao_qualitativa"] = df[
                "motivo_exclusao_qualitativa"
            ].replace("", "N/A")
        for col_bin in ("aprovado_interseccional", "aprovado_resolutividade"):
            if col_bin in df.columns:
                df[col_bin] = df[col_bin].apply(padronizar_sim_nao)

    return df, dois_corrigidos


def normalizar_arquivo(
    nome_arquivo: str, schemas_dp: dict[str, list[str]]
) -> dict[str, Any]:
    """Executa o pipeline completo de normalização sobre um arquivo CSV."""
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
    df.columns = [limpar_texto_bibliografico(col) for col in df.columns]

    # 2. Aplica higienização completa (mojibake, HTML/JATS, entidades, espaços)
    for col in df.columns:
        df[col] = df[col].fillna("").apply(limpar_texto_bibliografico)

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
        extras = [c for c in df.columns if c not in colunas_esperadas]
        df = df[colunas_esperadas + extras]

    # 5. Padroniza chaves primárias/estrangeiras e ano
    if "id_ref" in df.columns:
        df["id_ref"] = df["id_ref"].apply(padronizar_id_ref)
    if "codigo_criterio" in df.columns:
        df["codigo_criterio"] = df["codigo_criterio"].apply(
            padronizar_codigo_criterio
        )
    if "ano" in df.columns:
        df["ano"] = df["ano"].apply(padronizar_ano_coluna)

    # 6. Converte marcadores textuais de ausência em ""
    for col in COLUNAS_TEXTUAIS_01:
        if col in df.columns:
            df[col] = df[col].apply(normalizar_ausente)

    # 7. Regras específicas por família (00 a 04)
    df, dois_corrigidos = _aplicar_regras_familia(nome_arquivo, df)

    # 8. Ordena pelo id_ref mantendo estabilidade
    if "id_ref" in df.columns:
        df = df.sort_values(by="id_ref", kind="mergesort").reset_index(
            drop=True
        )

    # 9. Salva estritamente em UTF-8 com separador vírgula e escrita atômica
    salvar_csv_atomico(df, caminho)
    print(
        f"  -> OK! {len(df)} registros normalizados (encoding origem: {enc_origem})."
    )

    return {
        "arquivo": f"dados/{nome_arquivo}",
        "status": "✅ Normalizado",
        "encoding_origem": enc_origem,
        "registros": len(df),
        "linhas_vazias_removidas": linhas_vazias_removidas,
        "dois_corrigidos": dois_corrigidos,
    }


def gerar_log_normalizacao(resultados: list[dict[str, Any]]) -> None:
    """Gera o relatório técnico de normalização em ``logs/relatorio_normalizacao.md``."""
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

    salvar_texto_atomico("\n".join(linhas) + "\n", caminho_log)
    print(f"[LOG] Relatório salvo em '{caminho_log}'.")


def main() -> None:
    """Orquestra a normalização de todos os arquivos CSV e gera o log final."""
    print("=== Iniciando normalização dos arquivos CSV ===")
    schemas_dp = carregar_schemas_datapackage()
    resultados = [
        normalizar_arquivo(arquivo, schemas_dp) for arquivo in ARQUIVOS_CSV
    ]
    gerar_log_normalizacao(resultados)
    print("=== Normalização concluída com sucesso! ===")


if __name__ == "__main__":
    main()
