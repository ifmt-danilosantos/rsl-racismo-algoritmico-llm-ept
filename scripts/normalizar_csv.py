#!/usr/bin/env python3
"""Padroniza e higieniza os arquivos CSV da arquitetura 00–04 da RSL.

Este módulo executa a normalização estrutural, sintática e semântica de
todas as tabelas CSV do pipeline da Revisão Sistemática da Literatura
(protocolo PRISMA), alinhando cada arquivo aos esquemas e restrições
(``constraints.enum`` e ``constraints.pattern``) declarados em
``datapackage.json`` (padrão Frictionless Data).

Implementa o contrato padrão ``EtapaPipeline`` (``executar(config, dry_run) ->
ResultadoEtapa``) e o sistema unificado de logging (``obter_logger``),
emitindo métricas estruturadas, alertas não-bloqueantes (código 2), erros
bloqueantes (código 1) e suporte completo a execução simulada (``--dry-run``)
e saída JSON (``--json``).
"""

from __future__ import annotations

import argparse
import csv
from datetime import datetime, timezone
import logging
from pathlib import Path
import re
import sys
from typing import Any

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from base import (  # noqa: E402
    CONFIG,
    PASTA_DADOS,
    PASTA_LOGS,
    SENTINELAS_NULAS,
    CodigoRetorno,
    ConfigGlobal,
    ResultadoEtapa,
    _e_nulo,
    executar_cli_etapa,
    limpar_texto_bibliografico,
    normalizar_ano,
    normalizar_doi_ou_url,
    normalizar_valor_por_enum,
    obter_esquema_datapackage,
    obter_logger,
    obter_restricoes_recurso,
    registrar_separador_etapa,
    resolver_recurso_datapackage,
    salvar_csv_atomico,
    salvar_texto_atomico,
)

ARQUIVO_LOG: Path = PASTA_LOGS / "relatorio_normalizacao.md"

ANO_MINIMO_PADRAO: int = 2000
ANO_MAXIMO_PADRAO: int = 2026

ARQUIVOS_CSV: tuple[str, ...] = (
    "00_config_global.csv",
    "00_criterios_inclusao_exclusao.csv",
    "00_base_busca.csv",
    "00_string_busca.csv",
    "01_identificacao_bruta.csv",
    "01_identificacao_unica.csv",
    "01_identificacao_bruta_enriquecido.csv",
    "01_identificacao_completa.csv",
    "02_triagem_decisao.csv",
    "03_elegibilidade_eixos_tematicos.csv",
    "04_corpus_final_extracao.csv",
)

_MARCADORES_AUSENTES_RSL: frozenset[str] = frozenset(
    {
        "não informado",
        "nao informado",
        "sem resumo",
        "não disponível",
        "nao disponivel",
    }
)

# Reaproveita SENTINELAS_NULAS da camada base e adiciona marcadores específicos da RSL.
MARCADORES_AUSENTES: frozenset[str] = frozenset(
    item.strip().lower() for item in SENTINELAS_NULAS
) | _MARCADORES_AUSENTES_RSL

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

_ALIASES_BINARIOS: dict[str, str] = {
    "s": "Sim",
    "yes": "Sim",
    "y": "Sim",
    "true": "Sim",
    "1": "Sim",
    "n": "Não",
    "no": "Não",
    "false": "Não",
    "0": "Não",
}

ALIASES_LEGADOS: dict[str, dict[str, str]] = {
    "tipo": {
        "incluir": "Inclusão",
        "ci": "Inclusão",
        "excluir": "Exclusão",
        "ce": "Exclusão",
    },
    "origem_dados": {
        "online": "Online",
        "api": "API",
        "arquivo_fonte": "Arquivo Fonte",
        "arquivofonte": "Arquivo Fonte",
        "bib": "Arquivo Fonte",
        "ris": "Arquivo Fonte",
        "manual": "Manual",
    },
    "status_triagem": {
        "aprovada": "Aprovado",
        "sim": "Aprovado",
        "incluido": "Aprovado",
        "excluida": "Excluído",
        "nao": "Excluído",
        "duplicada": "Duplicado",
        "aguardando": "Pendente",
        "em analise": "Pendente",
    },
    "ativa": _ALIASES_BINARIOS,
    "acesso_restrito": _ALIASES_BINARIOS,
    "aprovado_interseccional": _ALIASES_BINARIOS,
    "aprovado_resolutividade": _ALIASES_BINARIOS,
}

_ANOS_SEM_DATA: frozenset[str] = frozenset(
    {"XXXX", "S.D.", "S/D", "N/A", "NAN", "NONE"}
)


def carregar_schemas_datapackage(
    arquivos: tuple[str, ...] = ARQUIVOS_CSV,
) -> dict[str, list[str]]:
    """Obtém a ordem esperada das colunas para cada CSV via ``datapackage.json``.

    Args:
        arquivos: Tupla com nomes de arquivos CSV a consultar.

    Returns:
        Mapeamento de nome de arquivo para lista ordenada de colunas.
    """
    schemas: dict[str, list[str]] = {}
    for nome_arq in arquivos:
        nome_recurso = Path(nome_arq).stem
        campos = list(obter_esquema_datapackage(nome_recurso))
        if campos:
            schemas[nome_arq] = campos
    return schemas


def aplicar_regras_schema_df(
    df: pd.DataFrame,
    nome_recurso: str,
    logger: logging.Logger,
) -> pd.DataFrame:
    """Normaliza colunas automaticamente conforme ``constraints.enum`` e ``pattern``.

    Args:
        df: DataFrame com dados higienizados.
        nome_recurso: Nome lógico do recurso no ``datapackage.json``.
        logger: Instância de logger para registro de ajustes.

    Returns:
        DataFrame com valores ajustados às restrições declaradas.
    """
    restricoes = obter_restricoes_recurso(nome_recurso)
    if not restricoes:
        return df

    df_norm = df.copy()
    for coluna, regras in restricoes.items():
        if coluna not in df_norm.columns:
            continue

        enum_vals = regras.get("enum")
        if isinstance(enum_vals, list) and enum_vals:
            aliases_col = ALIASES_LEGADOS.get(coluna)
            antes = df_norm[coluna].copy()
            df_norm[coluna] = df_norm[coluna].apply(
                lambda v: normalizar_valor_por_enum(v, enum_vals, aliases_col)
            )
            alterados = int((antes != df_norm[coluna]).sum())
            if alterados > 0:
                logger.debug(
                    "[%s.%s] %d valor(es) ajustado(s) para o enum do datapackage.json.",
                    nome_recurso,
                    coluna,
                    alterados,
                )

        pattern = regras.get("pattern")
        if (
            isinstance(pattern, str)
            and pattern.startswith("^")
            and "[a-z]" not in pattern
            and "[A-Z]" in pattern
        ):
            df_norm[coluna] = df_norm[coluna].apply(
                lambda v: str(v).strip().upper() if str(v).strip() else ""
            )

    return df_norm


def normalizar_ausente(valor: object) -> str:
    """Converte marcadores textuais de ausência em string vazia (``""``).

    Args:
        valor: Valor bruto lido da célula.

    Returns:
        String vazia se for marcador sentinela ou texto aparado caso contrário.
    """
    if _e_nulo(valor):
        return ""
    texto = str(valor).strip()
    if texto.lower() in MARCADORES_AUSENTES:
        return ""
    return texto


def ler_csv_robusto(caminho: Path) -> tuple[pd.DataFrame, str]:
    """Lê arquivo CSV testando múltiplas codificações e detectando separador.

    Args:
        caminho: Caminho do arquivo CSV de entrada.

    Returns:
        Tupla ``(dataframe, encoding_utilizado)``.

    Raises:
        ValueError: Se nenhuma codificação suportada conseguir decodificar ou
            interpretar o arquivo como CSV válido.
        OSError: Se houver falha de acesso ao sistema de arquivos.
    """
    encodings = ("utf-8", "utf-8-sig", "latin-1", "cp1252")
    for enc in encodings:
        try:
            df = pd.read_csv(
                caminho,
                sep=None,
                engine="python",
                encoding=enc,
                encoding_errors="strict",
                dtype=str,
            )
            return df, enc
        except UnicodeDecodeError:
            continue
        except (csv.Error, pd.errors.ParserError) as exc:
            raise ValueError(
                f"Não foi possível decodificar ou interpretar `{caminho.name}` como CSV."
            ) from exc

    raise ValueError(f"Não foi possível decodificar o arquivo {caminho.name}.")


def padronizar_id_ref(id_val: str) -> str:
    """Padroniza identificadores de referência para o formato ``REFXXX``.

    Args:
        id_val: Identificador bruto de referência.

    Returns:
        Identificador padronizado ou string vazia se ausente.
    """
    if not id_val:
        return ""
    numeros = re.findall(r"\d+", id_val)
    if numeros:
        return f"REF{int(numeros[0]):03d}"
    return id_val.upper()


def padronizar_id_cfg(id_val: str) -> str:
    """Padroniza identificadores de configuração para o formato ``CFGXXX``.

    Args:
        id_val: Identificador bruto de configuração.

    Returns:
        Identificador padronizado ou string vazia se ausente.
    """
    if not id_val:
        return ""
    numeros = re.findall(r"\d+", id_val)
    if numeros:
        return f"CFG{int(numeros[0]):03d}"
    return id_val.strip().upper()


def padronizar_codigo_criterio(cod: str) -> str:
    """Padroniza códigos de critério para ``CIXX``, ``CEXX`` ou ``N/A``.

    Args:
        cod: Código bruto do critério de inclusão/exclusão.

    Returns:
        Código padronizado.
    """
    if not cod or cod.upper() == "N/A":
        return "N/A" if cod and cod.upper() == "N/A" else ""
    match = re.match(
        r"^(CI|CE)\s*[-_]?\s*(\d+)$", cod.strip(), flags=re.IGNORECASE
    )
    if match:
        return f"{match.group(1).upper()}{int(match.group(2)):02d}"
    return cod.strip().upper()


def padronizar_ano_coluna(valor: str) -> str:
    """Garante conformidade estrita do campo ``ano`` com ``^([0-9]{4}|XXXX)$``.

    Args:
        valor: Valor bruto do campo ``ano``.

    Returns:
        Ano em 4 dígitos, ``XXXX`` ou string vazia.
    """
    if not valor:
        return ""
    v = valor.strip().upper()
    if v in _ANOS_SEM_DATA:
        return "XXXX"
    v_sem_float = re.sub(r"\.0+$", "", v)
    return normalizar_ano(v_sem_float)


def _ordenar_estavel(df: pd.DataFrame, coluna: str) -> pd.DataFrame:
    """Ordena o DataFrame de forma estável pela coluna informada, se existir.

    Args:
        df: ``DataFrame`` a ser ordenado.
        coluna: Nome da coluna de ordenação.

    Returns:
        ``DataFrame`` ordenado estavelmente ou inalterado caso a coluna não exista.
    """
    if coluna not in df.columns:
        return df
    return df.sort_values(by=coluna, kind="mergesort").reset_index(drop=True)


def _aplicar_regras_familia_00(
    nome_arquivo: str, df: pd.DataFrame
) -> pd.DataFrame:
    """Aplica padronizações específicas aos arquivos da Família 00.

    Args:
        nome_arquivo: Nome do arquivo CSV pertencente à Família 00.
        df: ``DataFrame`` higienizado do arquivo.

    Returns:
        ``DataFrame`` após padronização e ordenação específicas da Família 00.
    """
    if nome_arquivo == "00_criterios_inclusao_exclusao.csv":
        return _ordenar_estavel(df, "codigo_criterio")
    if nome_arquivo == "00_config_global.csv":
        if "id_cfg" in df.columns:
            df["id_cfg"] = df["id_cfg"].apply(padronizar_id_cfg)
        if "cfg_key" in df.columns:
            df["cfg_key"] = df["cfg_key"].str.strip().str.upper()
        return _ordenar_estavel(df, "id_cfg")
    if nome_arquivo == "00_base_busca.csv":
        return _ordenar_estavel(df, "base_busca")
    if nome_arquivo == "00_string_busca.csv":
        return _ordenar_estavel(df, "string_busca")
    return df


def _aplicar_regras_familia(
    nome_arquivo: str, df: pd.DataFrame
) -> tuple[pd.DataFrame, int]:
    """Aplica transformações estruturais e ordenação específicas de cada família.

    Args:
        nome_arquivo: Nome do arquivo CSV processado.
        df: ``DataFrame`` já alinhado ao esquema.

    Returns:
        Tupla ``(dataframe_atualizado, quantidade_dois_padronizados)``.
    """
    dois_corrigidos = 0
    df = _aplicar_regras_familia_00(nome_arquivo, df)

    if nome_arquivo in ARQUIVOS_FAMILIA_01 and "doi_ou_url" in df.columns:
        dois_antes = df["doi_ou_url"].copy()
        df["doi_ou_url"] = df["doi_ou_url"].apply(normalizar_doi_ou_url)
        dois_corrigidos = int((dois_antes != df["doi_ou_url"]).sum())
    elif nome_arquivo == "02_triagem_decisao.csv":
        if "status_triagem" in df.columns:
            df["status_triagem"] = df["status_triagem"].replace("", "Pendente")
        if "motivo_triagem" in df.columns and "status_triagem" in df.columns:
            mask_aprovado_sem_motivo = (df["status_triagem"] == "Aprovado") & (
                df["motivo_triagem"] == ""
            )
            df.loc[mask_aprovado_sem_motivo, "motivo_triagem"] = "N/A"
    elif (
        nome_arquivo == "03_elegibilidade_eixos_tematicos.csv"
        and "motivo_exclusao_qualitativa" in df.columns
    ):
        df["motivo_exclusao_qualitativa"] = df[
            "motivo_exclusao_qualitativa"
        ].replace("", "N/A")

    return df, dois_corrigidos


def _detectar_anos_fora_janela(
    df: pd.DataFrame, ano_minimo: int, ano_maximo: int
) -> list[str]:
    """Identifica registros cujo ``ano`` está fora do intervalo permitido.

    Args:
        df: ``DataFrame`` contendo a coluna ``ano`` a ser inspecionada.
        ano_minimo: Limite inferior inclusivo da janela temporal.
        ano_maximo: Limite superior inclusivo da janela temporal.

    Returns:
        Lista de rótulos ``id_ref(ano)`` fora do intervalo configurado.
    """
    if "ano" not in df.columns:
        return []
    fora: list[str] = []
    for idx, row in df.iterrows():
        ano_str = str(row["ano"]).strip()
        if not (ano_str.isdigit() and len(ano_str) == 4):
            continue
        ano_int = int(ano_str)
        if not (ano_minimo <= ano_int <= ano_maximo):
            id_ref = str(row.get("id_ref", f"linha_{int(idx) + 2}")).strip()
            fora.append(f"{id_ref}({ano_int})")
    return fora


def _resolver_caminho_arquivo(nome_arquivo: str, pasta_dados: Path) -> Path:
    """Resolve o caminho do CSV respeitando ``datapackage.json`` na pasta padrão.

    Args:
        nome_arquivo: Nome do arquivo CSV alvo.
        pasta_dados: Diretório base onde o arquivo é procurado.

    Returns:
        Objeto ``Path`` resolvido para o arquivo CSV.
    """
    nome_recurso = Path(nome_arquivo).stem
    fallback = pasta_dados / nome_arquivo
    # Resolve em tempo de execução para respeitar monkeypatches de PASTA_DADOS.
    if pasta_dados.resolve() == PASTA_DADOS.resolve():
        return resolver_recurso_datapackage(nome_recurso, fallback)
    return fallback


def _higienizar_e_alinhar_df(
    df: pd.DataFrame,
    nome_arquivo: str,
    schemas_dp: dict[str, list[str]],
) -> tuple[pd.DataFrame, int, list[str]]:
    """Limpa células, remove linhas vazias, alinha colunas e padroniza chaves/ano.

    Args:
        df: ``DataFrame`` bruto recém-lido do CSV.
        nome_arquivo: Nome do arquivo CSV correspondente.
        schemas_dp: Esquemas de colunas esperados por arquivo.

    Returns:
        Tupla ``(df_higienizado, linhas_vazias_removidas, colunas_adicionadas)``.
    """
    df.columns = [limpar_texto_bibliografico(col) for col in df.columns]
    for col in df.columns:
        df[col] = df[col].fillna("").apply(limpar_texto_bibliografico)

    antes_limpeza = len(df)
    df = df[~(df == "").all(axis=1)].copy()
    linhas_vazias_removidas = antes_limpeza - len(df)

    colunas_adicionadas: list[str] = []
    if nome_arquivo in schemas_dp:
        colunas_esperadas = schemas_dp[nome_arquivo]
        for col_esp in colunas_esperadas:
            if col_esp not in df.columns:
                df[col_esp] = ""
                colunas_adicionadas.append(col_esp)
        extras = [c for c in df.columns if c not in colunas_esperadas]
        df = df[colunas_esperadas + extras]

    if "id_ref" in df.columns:
        df["id_ref"] = df["id_ref"].apply(padronizar_id_ref)
    if "codigo_criterio" in df.columns:
        df["codigo_criterio"] = df["codigo_criterio"].apply(
            padronizar_codigo_criterio
        )
    if "ano" in df.columns:
        df["ano"] = df["ano"].apply(padronizar_ano_coluna)

    for col in COLUNAS_TEXTUAIS_01:
        if col in df.columns:
            df[col] = df[col].apply(normalizar_ausente)

    return df, linhas_vazias_removidas, colunas_adicionadas


def _resultado_ausente(
    nome_arquivo: str, pasta_dados: Path, caminho: Path
) -> dict[str, Any]:
    """Monta o dicionário de retorno padrão para arquivos ausentes.

    Args:
        nome_arquivo: Nome do arquivo CSV ausente.
        pasta_dados: Diretório base do arquivo.
        caminho: Caminho completo esperado do arquivo.

    Returns:
        Dicionário estruturado indicando ausência do arquivo.
    """
    return {
        "arquivo": f"{pasta_dados.name}/{nome_arquivo}",
        "caminho": caminho,
        "presente": False,
        "status": "⚠️ Ausente",
        "encoding_origem": "—",
        "registros": 0,
        "linhas_vazias_removidas": 0,
        "dois_corrigidos": 0,
        "anos_fora_janela": [],
        "erro": None,
    }


def normalizar_arquivo(
    nome_arquivo: str,
    schemas_dp: dict[str, list[str]],
    *,
    pasta_dados: Path | None = None,
    ano_minimo: int = ANO_MINIMO_PADRAO,
    ano_maximo: int = ANO_MAXIMO_PADRAO,
    dry_run: bool = False,
    criar_backup: bool = True,
    logger: logging.Logger | None = None,
) -> dict[str, Any]:
    """Executa o pipeline completo de normalização sobre um arquivo CSV.

    Args:
        nome_arquivo: Nome do arquivo CSV alvo.
        schemas_dp: Esquemas de colunas carregados do ``datapackage.json``.
        pasta_dados: Diretório base dos CSVs (padrão: ``PASTA_DADOS``).
        ano_minimo: Limite inferior da janela temporal válida.
        ano_maximo: Limite superior da janela temporal válida.
        dry_run: Se ``True``, não grava alterações em disco.
        criar_backup: Se ``True``, cria snapshot pré-escrita ao salvar CSV.
        logger: Logger opcional da etapa.

    Returns:
        Dicionário com métricas e status de processamento do arquivo.
    """
    log = logger or obter_logger("normalizar_csv")
    base_dados = pasta_dados if pasta_dados is not None else PASTA_DADOS
    caminho = _resolver_caminho_arquivo(nome_arquivo, base_dados)

    if not caminho.exists():
        log.debug("Dataset não localizado em '%s'; pulando.", caminho)
        return _resultado_ausente(nome_arquivo, base_dados, caminho)

    try:
        df, enc_origem = ler_csv_robusto(caminho)
    except (ValueError, OSError) as exc:
        return {
            "arquivo": f"{base_dados.name}/{nome_arquivo}",
            "caminho": caminho,
            "presente": True,
            "status": "❌ Erro de leitura",
            "encoding_origem": "—",
            "registros": 0,
            "linhas_vazias_removidas": 0,
            "dois_corrigidos": 0,
            "anos_fora_janela": [],
            "erro": f"Falha ao ler `{nome_arquivo}`: {exc}",
        }

    df, linhas_vazias_removidas, colunas_adicionadas = _higienizar_e_alinhar_df(
        df, nome_arquivo, schemas_dp
    )
    df = aplicar_regras_schema_df(df, Path(nome_arquivo).stem, log)
    df, dois_corrigidos = _aplicar_regras_familia(nome_arquivo, df)
    df = _ordenar_estavel(df, "id_ref")

    anos_fora = _detectar_anos_fora_janela(df, ano_minimo, ano_maximo)
    log.debug(
        "Processado '%s': encoding=%s, registros=%d, vazias_removidas=%d, "
        "dois_corrigidos=%d, colunas_adicionadas=%s",
        nome_arquivo,
        enc_origem,
        len(df),
        linhas_vazias_removidas,
        dois_corrigidos,
        colunas_adicionadas or "nenhuma",
    )

    if not dry_run:
        salvar_csv_atomico(df, caminho, criar_backup=criar_backup)

    return {
        "arquivo": f"{base_dados.name}/{nome_arquivo}",
        "caminho": caminho,
        "presente": True,
        "status": "🔍 Simulado (dry-run)" if dry_run else "✅ Normalizado",
        "encoding_origem": enc_origem,
        "registros": len(df),
        "linhas_vazias_removidas": linhas_vazias_removidas,
        "dois_corrigidos": dois_corrigidos,
        "anos_fora_janela": anos_fora,
        "erro": None,
    }


def gerar_log_normalizacao(
    resultados: list[dict[str, Any]],
    caminho_log: Path | None = None,
) -> None:
    """Gera o relatório técnico de normalização em Markdown.

    Args:
        resultados: Lista de dicionários gerados por ``normalizar_arquivo``.
        caminho_log: Caminho do relatório de saída (padrão: ``ARQUIVO_LOG``).
    """
    destino = caminho_log if caminho_log is not None else ARQUIVO_LOG
    agora = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")

    linhas = [
        "# Relatório de Normalização dos Arquivos CSV (Arquitetura 00–04)",
        "",
        f"- **Data/Hora da Execução:** `{agora}`",
        "- **Padrão de Saída:** `UTF-8` | Separador `,` | Chaves `REFXXX`, `CFGXXX` e `CIXX`/`CEXX`",
        "",
        "| Arquivo | Status | Encoding Origem | Registros | Linhas Vazias Removidas | DOIs Padronizados |",
        "| :--- | :---: | :---: | :---: | :---: | :---: |",
    ]

    for r in resultados:
        registros_str = str(r["registros"]) if r["presente"] else "—"
        linhas.append(
            f"| `{r['arquivo']}` | {r['status']} | `{r['encoding_origem']}` | "
            f"{registros_str} | {r['linhas_vazias_removidas']} | {r['dois_corrigidos']} |"
        )

    salvar_texto_atomico("\n".join(linhas) + "\n", destino)


def _selecionar_arquivos_por_familia(familia: str) -> tuple[str, ...]:
    """Filtra o catálogo de CSVs pelo prefixo numérico da família (ou ``all``).

    Args:
        familia: Identificador de família (``"00"``..``"04"``) ou ``"all"``.

    Returns:
        Tupla com os nomes de arquivos CSV selecionados.
    """
    if familia == "all":
        return ARQUIVOS_CSV
    return tuple(arq for arq in ARQUIVOS_CSV if arq.startswith(f"{familia}_"))


def _registrar_alertas_arquivo(
    res_arq: dict[str, Any],
    ano_minimo: int,
    ano_maximo: int,
    resultado: ResultadoEtapa,
    logger: logging.Logger,
) -> bool:
    """Registra alertas de encoding ou janela temporal e retorna se houve encoding legado.

    Args:
        res_arq: Resultado de normalização retornado para o arquivo.
        ano_minimo: Limite inferior da janela temporal válida.
        ano_maximo: Limite superior da janela temporal válida.
        resultado: Objeto ``ResultadoEtapa`` onde os alertas são registrados.
        logger: Logger da etapa para emissão de avisos.

    Returns:
        ``True`` se o arquivo de origem usava codificação legada; caso contrário, ``False``.
    """
    enc_origem = str(res_arq["encoding_origem"])
    encoding_legado = False
    if enc_origem.lower() not in {"utf-8", "—"}:
        encoding_legado = True
        msg_enc = (
            f"`{res_arq['arquivo']}` estava codificado em `{enc_origem}` "
            "e foi convertido para UTF-8."
        )
        resultado.registrar_alerta(msg_enc)
        logger.warning("%s", msg_enc)

    anos_fora = res_arq["anos_fora_janela"]
    if anos_fora:
        msg_ano = (
            f"`{res_arq['arquivo']}` contém {len(anos_fora)} registro(s) com `ano` "
            f"fora da janela {ano_minimo}–{ano_maximo}: {anos_fora[:10]}"
        )
        resultado.registrar_alerta(msg_ano)
        logger.warning("%s", msg_ano)

    return encoding_legado


def executar(
    config: ConfigGlobal | None = None,
    dry_run: bool = False,
    *,
    familia: str = "all",
    criar_backup: bool = True,
    pasta_dados: Path | None = None,
    caminho_log: Path | None = None,
) -> ResultadoEtapa:
    """Executa a normalização estrutural dos CSVs seguindo ``EtapaPipeline``.

    Args:
        config: Instância de ``ConfigGlobal`` (padrão: ``CONFIG``).
        dry_run: Se ``True``, simula a execução sem gravar arquivos.
        familia: Escopo de família (``"00"``..``"04"`` ou ``"all"``).
        criar_backup: Se ``True``, cria snapshot pré-escrita nos CSVs.
        pasta_dados: Diretório base dos CSVs (padrão: ``PASTA_DADOS``).
        caminho_log: Caminho do relatório Markdown (padrão: ``ARQUIVO_LOG``).

    Returns:
        Instância de ``ResultadoEtapa`` com métricas, alertas, erros e artefatos.
    """
    cfg = config if config is not None else CONFIG
    base_dados = pasta_dados if pasta_dados is not None else PASTA_DADOS
    log_path = caminho_log if caminho_log is not None else ARQUIVO_LOG

    logger = obter_logger("normalizar_csv", familia=familia)
    resultado = ResultadoEtapa(
        etapa="normalizar_csv",
        familia=familia,
        dry_run=dry_run,
    )

    ano_minimo = cfg.get_int("ANO_MINIMO_VALIDO", ANO_MINIMO_PADRAO)
    ano_maximo = cfg.get_int("ANO_MAXIMO_VALIDO", ANO_MAXIMO_PADRAO)

    arquivos_alvo = _selecionar_arquivos_por_familia(familia)
    schemas_dp = carregar_schemas_datapackage(arquivos_alvo)

    registrar_separador_etapa(
        logger,
        f"Normalização Estrutural CSV (Escopo: Família {familia})",
        dry_run=dry_run,
    )

    resultados: list[dict[str, Any]] = []
    arquivos_processados = 0
    arquivos_ausentes = 0
    total_registros = 0
    total_linhas_vazias = 0
    total_dois_corrigidos = 0
    encodings_legados = 0

    for arquivo in arquivos_alvo:
        res_arq = normalizar_arquivo(
            arquivo,
            schemas_dp,
            pasta_dados=base_dados,
            ano_minimo=ano_minimo,
            ano_maximo=ano_maximo,
            dry_run=dry_run,
            criar_backup=criar_backup,
            logger=logger,
        )
        resultados.append(res_arq)

        if res_arq["erro"]:
            resultado.registrar_erro(res_arq["erro"])
            logger.error("%s", res_arq["erro"])
            continue

        if not res_arq["presente"]:
            arquivos_ausentes += 1
            msg_ausente = (
                f"Arquivo opcional/pendente não encontrado: `{res_arq['arquivo']}`."
            )
            resultado.registrar_alerta(msg_ausente)
            logger.warning("%s", msg_ausente)
            continue

        arquivos_processados += 1
        total_registros += int(res_arq["registros"])
        total_linhas_vazias += int(res_arq["linhas_vazias_removidas"])
        total_dois_corrigidos += int(res_arq["dois_corrigidos"])

        if _registrar_alertas_arquivo(
            res_arq, ano_minimo, ano_maximo, resultado, logger
        ):
            encodings_legados += 1

        if not dry_run:
            resultado.registrar_artefato(res_arq["caminho"])

    if not dry_run:
        gerar_log_normalizacao(resultados, log_path)
        resultado.registrar_artefato(log_path)
        logger.info("Relatório de normalização salvo em: %s", log_path)

    resultado.registrar_metrica("arquivos_alvo", len(arquivos_alvo))
    resultado.registrar_metrica("arquivos_normalizados", arquivos_processados)
    resultado.registrar_metrica("arquivos_ausentes", arquivos_ausentes)
    resultado.registrar_metrica("registros_normalizados", total_registros)
    resultado.registrar_metrica("linhas_vazias_removidas", total_linhas_vazias)
    resultado.registrar_metrica("dois_padronizados", total_dois_corrigidos)
    resultado.registrar_metrica("encodings_legados_convertidos", encodings_legados)

    modo = "Simulação (dry-run)" if dry_run else "Normalização"
    if resultado.erros:
        resultado.mensagem = (
            f"Normalização concluída com {len(resultado.erros)} erro(s) de leitura "
            f"({arquivos_processados}/{len(arquivos_alvo)} arquivos processados)."
        )
        logger.error("%s", resultado.mensagem)
    elif resultado.alertas:
        resultado.codigo_retorno = CodigoRetorno.ALERTA_NAO_BLOQUEANTE
        resultado.mensagem = (
            f"{modo} concluída com alertas: {arquivos_processados} arquivo(s) "
            f"({total_registros} registros, {total_dois_corrigidos} DOIs padronizados)."
        )
        logger.warning("%s", resultado.mensagem)
    else:
        resultado.mensagem = (
            f"{modo} concluída com sucesso: {arquivos_processados} arquivo(s) "
            f"({total_registros} registros, {total_dois_corrigidos} DOIs padronizados)."
        )
        logger.info("%s", resultado.mensagem)

    return resultado


def main() -> None:
    """Ponto de entrada CLI seguindo o contrato padrão do pipeline."""
    parser = argparse.ArgumentParser(
        description="Padroniza e higieniza os arquivos CSV da arquitetura 00–04 da RSL."
    )
    parser.add_argument(
        "--familia",
        choices=["00", "01", "02", "03", "04", "all"],
        default="all",
        help="Filtra a normalização para uma família específica ou todas (padrão: all).",
    )
    parser.add_argument(
        "--sem-backup",
        action="store_true",
        help="Não gera snapshots pré-escrita em dados/.historico/ antes de sobrescrever os CSVs.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Executa toda a higienização em memória sem modificar CSVs ou gravar logs.",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Emite o resultado estruturado da etapa em formato JSON.",
    )
    args = parser.parse_args()

    executar_cli_etapa(
        lambda config, dry_run: executar(
            config=config,
            dry_run=dry_run,
            familia=args.familia,
            criar_backup=not args.sem_backup,
        ),
        etapa="normalizar_csv",
        familia=args.familia,
        dry_run=args.dry_run,
        emitir_json=args.json,
    )


if __name__ == "__main__":
    main()