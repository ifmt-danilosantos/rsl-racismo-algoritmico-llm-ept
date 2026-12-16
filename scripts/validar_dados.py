#!/usr/bin/env python3
"""Valida a integridade referencial, estrutural e FAIR das bases da RSL.

Este módulo atua como auditor de qualidade e portão de validação incremental
(*quality gate*) do pipeline da Revisão Sistemática da Literatura (protocolo
PRISMA), verificando a conformidade das famílias de tabelas ``00`` a ``04``
tanto antes quanto após as etapas de enriquecimento e sincronização, dirigidas
pelos esquemas e ``constraints`` (``enum``, ``pattern``, ``required``)
declarados em ``datapackage.json``.

Implementa o contrato padrão ``EtapaPipeline`` (``executar(config, dry_run) ->
ResultadoEtapa``) e o sistema unificado de logging (``obter_logger``),
emitindo métricas estruturadas, alertas não-bloqueantes (código 2), erros
bloqueantes (código 1) e suporte completo a execução simulada (``--dry-run``)
e saída JSON (``--json``).
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
from pathlib import Path
import re
import sys
from typing import Any

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import base as _base_mod
from base import (
    CONFIG,
    DIRETORIO_RAIZ,
    PADRAO_DOI_CRU,
    PASTA_LOGS,
    CodigoRetorno,
    ConfigGlobal,
    ResultadoEtapa,
    carregar_datapackage,
    executar_cli_etapa,
    extrair_doi_puro,
    limpar_texto_bibliografico,
    normalizar_doi_ou_url,
    obter_esquema_datapackage,
    obter_logger,
    obter_restricoes_recurso,
    registrar_separador_etapa,
    reparar_mojibake,
    resolver_recurso_datapackage,
    salvar_texto_atomico,
)

_SENTINELAS_NULAS_PADRAO: frozenset[str] = frozenset(
    {"", "na", "n/a", "none", "null", "nan", "nat", "-"}
)

# Resolve SENTINELAS_NULAS de base com fallback para stubs de teste incompletos.
SENTINELAS_NULAS: frozenset[str] = frozenset(
    getattr(_base_mod, "SENTINELAS_NULAS", _SENTINELAS_NULAS_PADRAO)
)

ARQUIVO_LOG: Path = PASTA_LOGS / "relatorio_validacao.md"

ORDEM_FAMILIAS: tuple[str, ...] = ("00", "01", "02", "03", "04")
ANO_MINIMO_PADRAO: int = 2000
ANO_MAXIMO_PADRAO: int = 2026

MAPA_DATASET_RECURSO: dict[str, str] = {
    "config_global": "00_config_global",
    "criterios": "00_criterios_inclusao_exclusao",
    "bases": "00_base_busca",
    "strings": "00_string_busca",
    "identificacao": "01_identificacao_bruta",
    "unica": "01_identificacao_unica",
    "dedup_log": "01_deduplicacao_log",
    "enriquecido": "01_identificacao_bruta_enriquecido",
    "completa": "01_identificacao_completa",
    "triagem": "02_triagem_decisao",
    "elegibilidade": "03_elegibilidade_eixos_tematicos",
    "corpus": "04_corpus_final_extracao",
}


DERIVADOS_POS_ENRIQUECIMENTO: frozenset[str] = frozenset(
    {
        "01_identificacao_bruta_enriquecido.csv",
        "01_identificacao_completa.csv",
    }
)

DERIVADOS_PRE_ENRIQUECIMENTO: frozenset[str] = (
    DERIVADOS_POS_ENRIQUECIMENTO
    | frozenset(
        {
            "01_identificacao_unica.csv",
            "01_deduplicacao_log.csv",
        }
    )
)

COLUNAS_CHAVE_PADRAO: tuple[str, ...] = (
    "id_ref",
    "id_cfg",
    "cfg_key",
    "codigo_criterio",
    "base_busca",
    "string_busca",
)

COLUNAS_ID_DERIVADOS: tuple[str, ...] = (
    "id_ref",
    "id_ref_duplicado",
    "id_ref_canonico",
)

EXCECOES_LEITURA_CSV: tuple[type[Exception], ...] = (
    OSError,
    UnicodeDecodeError,
    ValueError,
    pd.errors.EmptyDataError,
    pd.errors.ParserError,
)

_VALORES_VAZIOS_NORM: frozenset[str] = frozenset(
    {"", *(str(s).strip().lower() for s in SENTINELAS_NULAS)}
)


def _esta_vazio_ou_sentinela(valor: Any) -> bool:
    """Verifica se um valor está vazio ou corresponde a uma sentinela nula.

    Args:
        valor: Valor bruto a ser avaliado.

    Returns:
        ``True`` se o valor for nulo, vazio ou sentinela de ausência; caso contrário, ``False``.
    """
    if valor is None or pd.isna(valor):
        return True
    return str(valor).strip().lower() in _VALORES_VAZIOS_NORM


def familias_ativas(familia_alvo: str) -> set[str]:
    """Retorna o conjunto cumulativo de famílias a validar até a família alvo.

    Args:
        familia_alvo: Identificador da família alvo (``00`` a ``04``) ou ``all``.

    Returns:
        Conjunto de prefixos de famílias incluídas no escopo cumulativo.

    Raises:
        ValueError: Se ``familia_alvo`` não estiver em ``ORDEM_FAMILIAS`` nem for
            ``all``.
    """
    if familia_alvo == "all":
        return set(ORDEM_FAMILIAS)
    if familia_alvo not in ORDEM_FAMILIAS:
        raise ValueError(f"Família alvo inválida para validação: {familia_alvo!r}")
    idx = ORDEM_FAMILIAS.index(familia_alvo)
    return set(ORDEM_FAMILIAS[: idx + 1])


def _montar_tabela_prisma(metricas_prisma: dict[str, int]) -> list[str]:
    """Monta as linhas Markdown da seção de resumo do fluxo PRISMA.

    Args:
        metricas_prisma: Dicionário com contagens consolidadas por etapa.

    Returns:
        Lista de linhas Markdown formatadas.
    """
    if not metricas_prisma:
        return []

    linhas = [
        "",
        "## 2. Resumo do Fluxo PRISMA (Até a Etapa Atual)",
        "",
        "| Etapa do Fluxo | Quantidade |",
        "| :--- | :---: |",
        "| 0a. Critérios protocolados (`00_criterios_inclusao_exclusao`) | "
        f"{metricas_prisma.get('total_00_criterios', 0)} |",
        "| 0b. Bases de busca catalogadas (`00_base_busca`) | "
        f"{metricas_prisma.get('total_00_bases', 0)} |",
        "| 0c. Strings de busca catalogadas (`00_string_busca`) | "
        f"{metricas_prisma.get('total_00_strings', 0)} |",
    ]
    if "total_01_bruta" in metricas_prisma:
        linhas.extend(
            [
                "| 1a. Identificação bruta nas bases (`01_identificacao_bruta`) | "
                f"{metricas_prisma.get('total_01_bruta', 0)} |",
                "| 1b. Duplicatas removidas antes da triagem (`01_deduplicacao_log`) | "
                f"{metricas_prisma.get('duplicatas_pre_triagem', 0)} |",
                "| 1c. Registros únicos elegíveis para triagem (`01_identificacao_unica`) | "
                f"{metricas_prisma.get('total_01_unica', 0)} |",
            ]
        )
    if "excluidos" in metricas_prisma:
        linhas.extend(
            [
                "| 2a. Excluídos/Duplicados na triagem (`02`) | "
                f"{metricas_prisma.get('excluidos', 0)} |",
                "| 2b. Pendentes na triagem (`02`) | "
                f"{metricas_prisma.get('pendentes', 0)} |",
            ]
        )
    if "total_03" in metricas_prisma:
        linhas.append(
            f"| 3. Elegibilidade temática (`03`) | {metricas_prisma.get('total_03', 0)} |"
        )
    if "total_04" in metricas_prisma:
        linhas.append(
            f"| 4. Corpus final incluído (`04`) | {metricas_prisma.get('total_04', 0)} |"
        )
    return linhas


def gravar_relatorio(
    etapa: str,
    familia_alvo: str,
    resumo_arquivos: list[tuple[str, int, int, str]],
    metricas_prisma: dict[str, int],
    contagem_origens: dict[str, int],
    erros: list[str],
    avisos: list[str],
    caminho_log: Path | None = None,
) -> None:
    """Grava atomicamente o relatório de auditoria em ``logs/relatorio_validacao.md``.

    Args:
        etapa: Rótulo descritivo da etapa de validação executada.
        familia_alvo: Escopo de família informado na execução.
        resumo_arquivos: Tuplas ``(arquivo, registros, colunas, situacao)``.
        metricas_prisma: Métricas acumuladas do fluxo PRISMA.
        contagem_origens: Quantidade de registros brutos por origem.
        erros: Lista de mensagens de erro bloqueantes.
        avisos: Lista de mensagens de alerta não-bloqueantes.
        caminho_log: Caminho de destino do relatório; resolve ``ARQUIVO_LOG``
            dinamicamente quando ``None``.

    Returns:
        Nenhum valor; persiste o relatório atomicamente em disco.
    """
    destino = caminho_log if caminho_log is not None else ARQUIVO_LOG
    agora = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    if erros:
        status_geral = "REPROVADO"
    elif avisos:
        status_geral = "APROVADO COM ALERTAS"
    else:
        status_geral = "APROVADO"

    linhas = [
        f"# Relatório de Auditoria de Integridade ({etapa} | Escopo: Família {familia_alvo})",
        "",
        f"- **Data/Hora da Execução:** `{agora}`",
        f"- **Escopo Cumulativo:** `{sorted(familias_ativas(familia_alvo))}`",
        f"- **Status Geral:** **{status_geral}**",
        "",
        "## 1. Inventário de Datasets Auditados",
        "",
        "| Arquivo | Registros | Colunas | Situação |",
        "| :--- | :---: | :---: | :--- |",
    ]
    for nome_arq, qtd_reg, qtd_col, sit in resumo_arquivos:
        linhas.append(f"| `{nome_arq}` | {qtd_reg} | {qtd_col} | {sit} |")

    linhas.extend(_montar_tabela_prisma(metricas_prisma))

    if contagem_origens:
        linhas.extend(
            [
                "",
                "## 3. Distribuição por Origem dos Dados Brutos (`01_identificacao_bruta`)",
                "",
                "| Origem da Aquisição | Registros |",
                "| :--- | :---: |",
            ]
        )
        for origem, qtd in contagem_origens.items():
            linhas.append(f"| `{origem}` | {qtd} |")

    linhas.extend(["", "## 4. Diagnóstico de Erros e Avisos", ""])
    if erros:
        linhas.append("### Erros Críticos (Bloqueantes)")
        linhas.extend(f"- {err}" for err in erros)
        linhas.append("")
    if avisos:
        linhas.append("### Avisos de Atenção")
        linhas.extend(f"- {av}" for av in avisos)
        linhas.append("")
    if not erros and not avisos:
        linhas.append(
            "_Nenhuma inconsistência estrutural ou referencial encontrada neste escopo._"
        )

    salvar_texto_atomico("\n".join(linhas) + "\n", destino)


def _prefixo_pertence_escopo(nome_arquivo: str, escopo: set[str]) -> bool:
    """Verifica se o prefixo numérico de um arquivo CSV pertence ao escopo.

    Args:
        nome_arquivo: Nome do arquivo CSV avaliado.
        escopo: Conjunto de códigos de família ativos (ex.: ``{"00", "01"}``).

    Returns:
        ``True`` se o arquivo pertence ao escopo ou não possui prefixo de família.
    """
    match = re.match(r"^(\d{2})_", nome_arquivo)
    if not match:
        return True
    return match.group(1) in escopo


def _contem_mojibake(texto: str) -> bool:
    """Detecta mojibake reaproveitando ``reparar_mojibake`` da camada base.

    Args:
        texto: String a ser inspecionada.

    Returns:
        ``True`` se ``reparar_mojibake`` alterar o texto; caso contrário, ``False``.
    """
    if not texto:
        return False
    return reparar_mojibake(texto) != texto


def _contem_tags_html_ou_jats(texto: str) -> bool:
    """Detecta marcações HTML/JATS residuais reaproveitando utilitários da base.

    Args:
        texto: String bibliográfica a ser inspecionada.

    Returns:
        ``True`` se houver marcações removidas pela higienização; caso contrário, ``False``.
    """
    if not texto or "<" not in texto:
        return False
    sem_mojibake = reparar_mojibake(texto)
    return limpar_texto_bibliografico(sem_mojibake) != sem_mojibake


def _validar_chave_primaria_id_ref(
    df: pd.DataFrame, nome_arquivo: str, erros: list[str]
) -> bool:
    """Valida existência, não-nulidade e unicidade da coluna ``id_ref``.

    Args:
        df: ``DataFrame`` a ser verificado.
        nome_arquivo: Nome do arquivo CSV para mensagens de erro.
        erros: Lista mutável onde erros bloqueantes são acumulados.

    Returns:
        ``True`` se a coluna ``id_ref`` estiver presente; caso contrário, ``False``.
    """
    if "id_ref" not in df.columns:
        erros.append(f"Coluna `id_ref` ausente em `{nome_arquivo}`.")
        return False
    if (df["id_ref"] == "").any():
        erros.append(f"Registros com `id_ref` vazio em `{nome_arquivo}`.")
    if df["id_ref"].duplicated().any():
        dups = df[df["id_ref"].duplicated()]["id_ref"].tolist()
        erros.append(f"Chaves `id_ref` duplicadas em `{nome_arquivo}`: {dups[:15]}")
    return True


def _validar_regra_pattern_coluna(
    nao_vazios: pd.Series,
    coluna: str,
    nome_arq: str,
    pattern: str,
    pos_enriquecimento: bool,
    erros: list[str],
    avisos: list[str],
) -> None:
    """Valida a restrição regex ``constraints.pattern`` em valores não vazios.

    Args:
        nao_vazios: Série contendo apenas valores não vazios da coluna.
        coluna: Nome da coluna avaliada.
        nome_arq: Nome do arquivo CSV correspondente.
        pattern: Expressão regular declarada em ``constraints.pattern``.
        pos_enriquecimento: Indica se a validação ocorre após o enriquecimento.
        erros: Lista mutável para registro de erros bloqueantes.
        avisos: Lista mutável para registro de alertas não-bloqueantes.
    """
    try:
        regex = re.compile(pattern)
    except re.error as exc:
        avisos.append(
            f"Regex inválida em `datapackage.json` para `{nome_arq}.{coluna}` "
            f"(`{pattern}`): {exc}"
        )
        return

    invalidos_pat = ~nao_vazios.apply(lambda v: bool(regex.match(v)))
    if not invalidos_pat.any():
        return

    valores_inv = nao_vazios[invalidos_pat]
    if (
        coluna == "ano"
        and not pos_enriquecimento
        and valores_inv.apply(lambda v: bool(re.match(r"^[0-9]{4}\.0+$", v))).all()
    ):
        avisos.append(
            f"{len(valores_inv)} registro(s) com `ano` em formato decimal em "
            f"`{nome_arq}` serão convertidos para inteiro na normalização."
        )
        return

    exemplos = sorted(valores_inv.unique().tolist())[:10]
    erros.append(
        f"Valor(es) violam `pattern` (`{pattern}`) em `{nome_arq}.{coluna}`: "
        f"{exemplos}"
    )


def validar_constraints_recurso(
    df: pd.DataFrame,
    nome_recurso: str,
    pos_enriquecimento: bool,
    erros: list[str],
    avisos: list[str],
) -> None:
    """Valida ``required``, ``enum`` e ``pattern`` declarados em ``datapackage.json``.

    Args:
        df: ``DataFrame`` carregado do recurso.
        nome_recurso: Nome lógico do recurso no ``datapackage.json``.
        pos_enriquecimento: Indica se a validação ocorre na etapa pós-enriquecimento.
        erros: Lista mutável para registro de erros bloqueantes.
        avisos: Lista mutável para registro de alertas não-bloqueantes.
    """
    restricoes = obter_restricoes_recurso(nome_recurso)
    if not restricoes:
        return

    nome_arq = f"{nome_recurso}.csv"
    for coluna, regras in restricoes.items():
        if coluna not in df.columns:
            if regras.get("required"):
                erros.append(
                    f"Coluna obrigatória `{coluna}` ausente em `{nome_arq}`."
                )
            continue

        serie = df[coluna].fillna("").astype(str).str.strip()
        if regras.get("required"):
            vazios = serie.eq("")
            if vazios.any():
                linhas_err = (df.index[vazios] + 2).tolist()[:10]
                erros.append(
                    f"Campo obrigatório `{coluna}` vazio em `{nome_arq}` "
                    f"({int(vazios.sum())} ocorrência(s), ex. linhas: {linhas_err})."
                )

        nao_vazios = serie[serie.ne("")]
        if nao_vazios.empty:
            continue

        enum_vals = regras.get("enum")
        if isinstance(enum_vals, list) and enum_vals:
            invalidos_enum = ~nao_vazios.isin(enum_vals)
            if invalidos_enum.any():
                exemplos = sorted(nao_vazios[invalidos_enum].unique().tolist())[:10]
                erros.append(
                    f"Valor(es) fora do domínio `enum` declarado em "
                    f"`datapackage.json` para `{nome_arq}.{coluna}` "
                    f"(permitidos={enum_vals}): {exemplos}"
                )

        pattern = regras.get("pattern")
        if isinstance(pattern, str) and pattern:
            _validar_regra_pattern_coluna(
                nao_vazios=nao_vazios,
                coluna=coluna,
                nome_arq=nome_arq,
                pattern=pattern,
                pos_enriquecimento=pos_enriquecimento,
                erros=erros,
                avisos=avisos,
            )


def _validar_recurso_datapackage(
    recurso: dict[str, Any],
    base_dir: Path,
    escopo: set[str],
    pos_enriquecimento: bool,
    caminhos_declarados: set[str],
    erros: list[str],
    avisos: list[str],
) -> None:
    """Valida existência e aderência de schema de um único recurso do datapackage.

    Args:
        recurso: Definição do recurso extraída de ``datapackage.json``.
        base_dir: Diretório onde os CSVs são inspecionados.
        escopo: Conjunto de prefixos de família no escopo atual.
        pos_enriquecimento: Indica se a validação ocorre após o enriquecimento.
        caminhos_declarados: Conjunto mutável de caminhos declarados no pacote.
        erros: Lista mutável para registro de erros bloqueantes.
        avisos: Lista mutável para registro de alertas não-bloqueantes.
    """
    rel_path = str(recurso.get("path", "")).strip()
    if rel_path:
        caminhos_declarados.add(rel_path)
    arq_csv = base_dir / Path(rel_path).name
    nome_arq = arq_csv.name

    if not _prefixo_pertence_escopo(nome_arq, escopo):
        return

    if not arq_csv.exists():
        if (
            nome_arq in (DERIVADOS_POS_ENRIQUECIMENTO | DERIVADOS_PRE_ENRIQUECIMENTO)
            and not pos_enriquecimento
        ):
            avisos.append(
                f"Recurso derivado `{rel_path}` ainda não gerado "
                "(etapa pré-enriquecimento)."
            )
        else:
            erros.append(
                f"Recurso declarado em `datapackage.json` não existe: `{rel_path}`"
            )
        return

    nome_recurso = str(recurso.get("name", "")).strip() or arq_csv.stem
    campos_dp = list(obter_esquema_datapackage(nome_recurso)) or [
        str(campo.get("name", "")).strip()
        for campo in recurso.get("schema", {}).get("fields", [])
        if isinstance(campo, dict)
    ]

    try:
        df_head = pd.read_csv(arq_csv, nrows=0, sep=",", encoding="utf-8")
    except EXCECOES_LEITURA_CSV as exc:
        erros.append(f"Falha ao ler cabeçalho do recurso `{nome_arq}`: {exc}")
        return

    colunas_csv = [str(c).strip() for c in df_head.columns]
    if campos_dp != colunas_csv:
        faltando_no_dp = [c for c in colunas_csv if c not in campos_dp]
        sobrando_no_dp = [c for c in campos_dp if c not in colunas_csv]
        msg = (
            f"Esquema FAIR dessincronizado em `{rel_path}`: "
            f"faltando no datapackage={faltando_no_dp}, "
            f"sobrando no datapackage={sobrando_no_dp}."
        )
        if nome_arq in DERIVADOS_POS_ENRIQUECIMENTO and not pos_enriquecimento:
            avisos.append(f"(Pré-enriquecimento) {msg}")
        else:
            erros.append(msg)


def validar_datapackage(
    base_dir: Path,
    diretorio_dados: str,
    escopo: set[str],
    pos_enriquecimento: bool,
    erros: list[str],
    avisos: list[str],
) -> None:
    """Valida o contrato FAIR do ``datapackage.json`` para o escopo ativo.

    Args:
        base_dir: Diretório base dos arquivos CSV.
        diretorio_dados: Nome ou caminho do diretório de dados configurado.
        escopo: Conjunto de famílias incluídas na validação.
        pos_enriquecimento: Indica se a validação ocorre após o enriquecimento.
        erros: Lista mutável para registro de erros bloqueantes.
        avisos: Lista mutável para registro de alertas não-bloqueantes.
    """
    dp = carregar_datapackage()
    if not dp:
        avisos.append(
            "Arquivo `datapackage.json` ausente ou ilegível na raiz para validação FAIR."
        )
        return

    recursos = dp.get("resources", [])
    if not recursos:
        erros.append(
            "`datapackage.json` não possui recursos definidos em `resources`."
        )
        return

    caminhos_declarados: set[str] = set()
    for recurso in recursos:
        if isinstance(recurso, dict):
            _validar_recurso_datapackage(
                recurso=recurso,
                base_dir=base_dir,
                escopo=escopo,
                pos_enriquecimento=pos_enriquecimento,
                caminhos_declarados=caminhos_declarados,
                erros=erros,
                avisos=avisos,
            )

    if not base_dir.exists():
        return

    for csv_real in sorted(base_dir.glob("*.csv")):
        if not _prefixo_pertence_escopo(csv_real.name, escopo):
            continue
        if csv_real.name.startswith("resumo_"):
            continue
        rel_real = f"dados/{csv_real.name}"
        rel_dir = f"{diretorio_dados}/{csv_real.name}"
        if rel_real not in caminhos_declarados and rel_dir not in caminhos_declarados:
            avisos.append(
                f"CSV `{diretorio_dados}/{csv_real.name}` existe, mas não está "
                "catalogado no `datapackage.json`."
            )


def validar_config_global(
    df_00_config: pd.DataFrame,
    erros: list[str],
) -> None:
    """Valida unicidade e preenchimento de ``00_config_global.csv``.

    Args:
        df_00_config: ``DataFrame`` de configuração global.
        erros: Lista mutável para registro de erros bloqueantes.
    """
    colunas_req = {"id_cfg", "cfg_key", "cfg_value"}
    faltantes = colunas_req - set(df_00_config.columns)
    if faltantes:
        erros.append(
            "Coluna(s) obrigatória(s) ausente(s) em `00_config_global.csv`: "
            f"{sorted(faltantes)}"
        )
        return

    restricoes = obter_restricoes_recurso("00_config_global")
    tem_pattern_id = bool(restricoes.get("id_cfg", {}).get("pattern"))
    tem_pattern_key = bool(restricoes.get("cfg_key", {}).get("pattern"))

    for idx, row in df_00_config.iterrows():
        linha_num = int(idx) + 2
        id_cfg = str(row.get("id_cfg", "")).strip()
        cfg_key = str(row.get("cfg_key", "")).strip()
        cfg_val = str(row.get("cfg_value", "")).strip()

        if not tem_pattern_id and not re.match(r"^CFG[0-9]{3,}$", id_cfg):
            erros.append(
                f"Linha {linha_num} de `00_config_global.csv`: "
                f"`id_cfg` inválido (`{id_cfg}`)."
            )
        if not tem_pattern_key and not re.match(r"^[A-Z0-9_]+$", cfg_key):
            erros.append(
                f"Linha {linha_num} de `00_config_global.csv`: "
                f"`cfg_key` inválida (`{cfg_key}`)."
            )
        if _esta_vazio_ou_sentinela(cfg_val):
            erros.append(
                f"Linha {linha_num} (`{id_cfg}` / `{cfg_key}`) de "
                "`00_config_global.csv`: `cfg_value` vazio."
            )

    if df_00_config["id_cfg"].duplicated().any():
        dups_id = df_00_config[df_00_config["id_cfg"].duplicated()][
            "id_cfg"
        ].tolist()
        erros.append(
            f"Chaves `id_cfg` duplicadas em `00_config_global.csv`: {dups_id}"
        )

    if df_00_config["cfg_key"].duplicated().any():
        dups_key = df_00_config[df_00_config["cfg_key"].duplicated()][
            "cfg_key"
        ].tolist()
        erros.append(
            f"Chaves `cfg_key` duplicadas em `00_config_global.csv`: {dups_key}"
        )


def _validar_chave_unica_tabela(
    df: pd.DataFrame,
    coluna: str,
    nome_arquivo: str,
    erros: list[str],
) -> set[str]:
    """Valida existência, não-nulidade e unicidade de uma chave em tabela de domínio.

    Args:
        df: ``DataFrame`` da tabela de domínio.
        coluna: Nome da coluna chave primária.
        nome_arquivo: Nome do arquivo CSV para mensagens de erro.
        erros: Lista mutável para registro de erros bloqueantes.

    Returns:
        Conjunto de valores válidos não vazios da coluna chave.
    """
    if coluna not in df.columns:
        erros.append(f"Coluna `{coluna}` ausente em `{nome_arquivo}`.")
        return set()

    vazios_idx = df[df[coluna] == ""].index.tolist()
    if vazios_idx:
        linhas_vazias = [int(i) + 2 for i in vazios_idx]
        erros.append(
            f"Registros com `{coluna}` vazio em `{nome_arquivo}` "
            f"(linhas: {linhas_vazias})."
        )
    if df[coluna].duplicated().any():
        dups = df[df[coluna].duplicated()][coluna].tolist()
        erros.append(f"Chaves `{coluna}` duplicadas em `{nome_arquivo}`: {dups}")

    return set(df[coluna]) - {""}


def validar_familia_00(
    df_00_criterios: pd.DataFrame,
    df_00_bases: pd.DataFrame,
    df_00_strings: pd.DataFrame,
    erros: list[str],
) -> tuple[set[str], set[str], set[str]]:
    """Valida chaves primárias e integridade das tabelas de domínio da Família 00.

    Args:
        df_00_criterios: ``DataFrame`` de critérios de inclusão e exclusão.
        df_00_bases: ``DataFrame`` de bases de busca catalogadas.
        df_00_strings: ``DataFrame`` de strings de busca catalogadas.
        erros: Lista mutável para registro de erros bloqueantes.

    Returns:
        Tupla ``(codigos_validos, bases_validas, strings_validas)``.
    """
    codigos_validos = _validar_chave_unica_tabela(
        df_00_criterios,
        "codigo_criterio",
        "00_criterios_inclusao_exclusao.csv",
        erros,
    )
    bases_validas = _validar_chave_unica_tabela(
        df_00_bases,
        "base_busca",
        "00_base_busca.csv",
        erros,
    )
    strings_validas = _validar_chave_unica_tabela(
        df_00_strings,
        "string_busca",
        "00_string_busca.csv",
        erros,
    )

    if (
        "expressao_booleana" in df_00_strings.columns
        and "string_busca" in df_00_strings.columns
    ):
        vazias = df_00_strings[
            df_00_strings["expressao_booleana"].apply(_esta_vazio_ou_sentinela)
        ]["string_busca"].tolist()
        if vazias:
            erros.append(
                "`expressao_booleana` vazia em `00_string_busca.csv` para: "
                f"{vazias}"
            )

    return codigos_validos, bases_validas, strings_validas


def _validar_ano_registro(
    ano: str,
    id_ref: str,
    linha_num: int,
    pos_enriquecimento: bool,
    tem_pattern_ano: bool,
    ano_minimo: int,
    ano_maximo: int,
    ids_ano_fora_janela: list[str],
    erros: list[str],
) -> None:
    """Valida formato e janela temporal do campo ``ano`` em um registro.

    Args:
        ano: Valor textual do ano do registro.
        id_ref: Identificador da referência bibliográfica.
        linha_num: Número da linha no CSV para diagnóstico.
        pos_enriquecimento: Indica se a validação ocorre após o enriquecimento.
        tem_pattern_ano: Indica se há regex ``pattern`` já validada para ``ano``.
        ano_minimo: Limite inferior da janela temporal válida.
        ano_maximo: Limite superior da janela temporal válida.
        ids_ano_fora_janela: Lista mutável de ocorrências fora da janela.
        erros: Lista mutável para registro de erros bloqueantes.
    """
    if not ano:
        return
    if not tem_pattern_ano and not re.match(r"^([0-9]{4}|XXXX)$", ano):
        if not (not pos_enriquecimento and re.match(r"^[0-9]{4}\.0+$", ano)):
            erros.append(
                f"Registro `{id_ref}` (linha {linha_num}): "
                f"formato de `ano` inválido (`{ano}`)."
            )
    if ano.isdigit() and len(ano) == 4 and not (ano_minimo <= int(ano) <= ano_maximo):
        ids_ano_fora_janela.append(f"{id_ref}({ano})")


def _avaliar_linha_identificacao_bruta(
    row: pd.Series,
    linha_num: int,
    bases_validas: set[str],
    strings_validas: set[str],
    tem_pattern_id_ref: bool,
    tem_pattern_ano: bool,
    pos_enriquecimento: bool,
    ano_minimo: int,
    ano_maximo: int,
    bases_orfas: set[str],
    strings_orfas: set[str],
    ids_mojibake: list[str],
    ids_ano_fora_janela: list[str],
    contagem_origens: dict[str, int],
    erros: list[str],
) -> None:
    """Aplica validações de campos e chaves estrangeiras em uma linha da base bruta.

    Args:
        row: Linha do ``DataFrame`` de identificação bruta.
        linha_num: Número da linha na planilha de origem.
        bases_validas: Conjunto de bases cadastradas na Família 00.
        strings_validas: Conjunto de strings de busca cadastradas na Família 00.
        tem_pattern_id_ref: Indica se há padrão regex já aplicado a ``id_ref``.
        tem_pattern_ano: Indica se há padrão regex já aplicado a ``ano``.
        pos_enriquecimento: Indica se a validação ocorre após o enriquecimento.
        ano_minimo: Limite inferior da janela temporal válida.
        ano_maximo: Limite superior da janela temporal válida.
        bases_orfas: Conjunto mutável de ``base_busca`` não cadastradas.
        strings_orfas: Conjunto mutável de ``string_busca`` não cadastradas.
        ids_mojibake: Lista mutável de ``id_ref`` com suspeita de mojibake.
        ids_ano_fora_janela: Lista mutável de ``id_ref(ano)`` fora da janela.
        contagem_origens: Dicionário acumulado por ``origem_dados``.
        erros: Lista mutável para registro de erros bloqueantes.
    """
    id_ref = str(row.get("id_ref", "")).strip()
    if not tem_pattern_id_ref and not re.match(r"^REF[0-9]{3,}$", id_ref):
        erros.append(
            f"Linha {linha_num} de `01_identificacao_bruta.csv`: "
            f"`id_ref` inválido (`{id_ref}`)."
        )

    base_busca = str(row.get("base_busca", "")).strip()
    if not base_busca:
        erros.append(
            f"Registro `{id_ref}` (linha {linha_num}): "
            "campo obrigatório `base_busca` vazio."
        )
    elif bases_validas and base_busca not in bases_validas:
        bases_orfas.add(base_busca)

    string_busca = str(row.get("string_busca", "")).strip()
    if string_busca and strings_validas and string_busca not in strings_validas:
        strings_orfas.add(string_busca)

    if _esta_vazio_ou_sentinela(row.get("titulo", "")):
        erros.append(
            f"Registro `{id_ref}` (linha {linha_num}): "
            "campo obrigatório `titulo` vazio."
        )

    texto_inspecao = (
        f"{row.get('titulo', '')} {row.get('autores', '')} {row.get('resumo', '')}"
    )
    if _contem_mojibake(texto_inspecao):
        ids_mojibake.append(id_ref)

    _validar_ano_registro(
        ano=str(row.get("ano", "")).strip(),
        id_ref=id_ref,
        linha_num=linha_num,
        pos_enriquecimento=pos_enriquecimento,
        tem_pattern_ano=tem_pattern_ano,
        ano_minimo=ano_minimo,
        ano_maximo=ano_maximo,
        ids_ano_fora_janela=ids_ano_fora_janela,
        erros=erros,
    )

    origem = str(row.get("origem_dados", "")).strip()
    if origem:
        contagem_origens[origem] = contagem_origens.get(origem, 0) + 1


def validar_regras_identificacao_bruta(
    df_01: pd.DataFrame,
    bases_validas: set[str],
    strings_validas: set[str],
    pos_enriquecimento: bool,
    ano_minimo: int,
    ano_maximo: int,
    erros: list[str],
    avisos: list[str],
) -> dict[str, int]:
    """Valida chaves estrangeiras, janela temporal e qualidade de ``01_identificacao_bruta.csv``.

    Args:
        df_01: ``DataFrame`` de identificação bruta.
        bases_validas: Conjunto de bases válidas da Família 00.
        strings_validas: Conjunto de strings válidas da Família 00.
        pos_enriquecimento: Indica se a validação ocorre após o enriquecimento.
        ano_minimo: Limite inferior da janela temporal válida.
        ano_maximo: Limite superior da janela temporal válida.
        erros: Lista mutável para registro de erros bloqueantes.
        avisos: Lista mutável para registro de alertas não-bloqueantes.

    Returns:
        Dicionário com contagem de registros brutos por ``origem_dados``.
    """
    restricoes_01 = obter_restricoes_recurso("01_identificacao_bruta")
    enum_origens = restricoes_01.get("origem_dados", {}).get("enum") or [
        "Manual",
        "Online",
        "Arquivo Fonte",
    ]
    tem_pattern_id_ref = bool(restricoes_01.get("id_ref", {}).get("pattern"))
    tem_pattern_ano = bool(restricoes_01.get("ano", {}).get("pattern"))

    contagem_origens: dict[str, int] = {str(op): 0 for op in enum_origens}
    ids_mojibake: list[str] = []
    ids_ano_fora_janela: list[str] = []
    bases_orfas: set[str] = set()
    strings_orfas: set[str] = set()

    for idx, row in df_01.iterrows():
        _avaliar_linha_identificacao_bruta(
            row=row,
            linha_num=int(idx) + 2,
            bases_validas=bases_validas,
            strings_validas=strings_validas,
            tem_pattern_id_ref=tem_pattern_id_ref,
            tem_pattern_ano=tem_pattern_ano,
            pos_enriquecimento=pos_enriquecimento,
            ano_minimo=ano_minimo,
            ano_maximo=ano_maximo,
            bases_orfas=bases_orfas,
            strings_orfas=strings_orfas,
            ids_mojibake=ids_mojibake,
            ids_ano_fora_janela=ids_ano_fora_janela,
            contagem_origens=contagem_origens,
            erros=erros,
        )

    if ids_ano_fora_janela:
        avisos.append(
            f"{len(ids_ano_fora_janela)} registro(s) com `ano` fora da janela "
            f"{ano_minimo}–{ano_maximo} em `01_identificacao_bruta.csv`: "
            f"{ids_ano_fora_janela[:15]}"
        )
    if bases_orfas:
        erros.append(
            "Violação de chave estrangeira (`01_identificacao_bruta.base_busca` -> "
            f"`00_base_busca.base_busca`): valores não cadastrados={sorted(bases_orfas)}"
        )
    if strings_orfas:
        erros.append(
            "Violação de chave estrangeira (`01_identificacao_bruta.string_busca` -> "
            f"`00_string_busca.string_busca`): valores não cadastrados={sorted(strings_orfas)}"
        )
    if ids_mojibake:
        avisos.append(
            "Possível erro de codificação (mojibake) detectado em "
            f"`01_identificacao_bruta.csv`: {ids_mojibake[:15]}"
        )

    return contagem_origens


def _doi_fora_padrao_canonico(doi_val: str) -> bool:
    """Indica se um DOI cru não está normalizado no padrão ``https://doi.org/...``.

    Args:
        doi_val: Valor bruto do campo de DOI/URL.

    Returns:
        ``True`` se for um DOI cru fora da forma canônica; caso contrário, ``False``.
    """
    if not doi_val or not PADRAO_DOI_CRU.match(doi_val):
        return False
    doi_puro = extrair_doi_puro(doi_val)
    if not doi_puro:
        return False
    return normalizar_doi_ou_url(doi_val) != doi_val


def _auditar_dataframe_derivado(
    df: pd.DataFrame,
    nome_arq: str,
    ano_minimo: int,
    ano_maximo: int,
    avisos: list[str],
) -> None:
    """Audita um único DataFrame derivado da Família 01 e registra avisos.

    Args:
        df: ``DataFrame`` derivado a ser auditado.
        nome_arq: Nome do arquivo CSV derivado.
        ano_minimo: Limite inferior da janela temporal válida.
        ano_maximo: Limite superior da janela temporal válida.
        avisos: Lista mutável para registro de alertas não-bloqueantes.
    """
    ids_html: list[str] = []
    ids_moji: list[str] = []
    ids_doi_nao_canonico: list[str] = []
    ids_ano_fora_janela: list[str] = []

    for _, row in df.iterrows():
        id_ref = str(row.get("id_ref", ""))
        bloco = " ".join(
            str(row.get(c, ""))
            for c in ("titulo", "veiculo_publicacao", "resumo", "palavras_chave")
        )
        if _contem_tags_html_ou_jats(bloco):
            ids_html.append(id_ref)
        if _contem_mojibake(bloco):
            ids_moji.append(id_ref)

        ano = str(row.get("ano", "")).strip()
        if (
            ano.isdigit()
            and len(ano) == 4
            and not (ano_minimo <= int(ano) <= ano_maximo)
        ):
            ids_ano_fora_janela.append(f"{id_ref}({ano})")

        doi_val = str(row.get("doi_ou_url", row.get("doi", ""))).strip()
        if _doi_fora_padrao_canonico(doi_val):
            ids_doi_nao_canonico.append(id_ref)

    if ids_ano_fora_janela:
        avisos.append(
            f"Registros com `ano` fora da janela {ano_minimo}–{ano_maximo} "
            f"em `{nome_arq}`: {ids_ano_fora_janela[:15]}"
        )
    if ids_html:
        avisos.append(
            f"Tags HTML/JATS residuais detectadas em `{nome_arq}`: "
            f"{ids_html[:15]}"
        )
    if ids_moji:
        avisos.append(
            f"Mojibake residual detectado em `{nome_arq}`: {ids_moji[:15]}"
        )
    if ids_doi_nao_canonico:
        avisos.append(
            "DOIs fora do padrão canonicalizado `https://doi.org/10.xxxx/...` "
            f"em `{nome_arq}`: {ids_doi_nao_canonico[:15]}"
        )


def auditar_qualidade_textual_derivados(
    dfs: dict[str, pd.DataFrame],
    pos_enriquecimento: bool,
    ano_minimo: int,
    ano_maximo: int,
    erros: list[str],
    avisos: list[str],
) -> None:
    """Audita resíduos de HTML/JATS, mojibake, ano e DOI nos derivados da Família 01.

    Args:
        dfs: Dicionário de ``DataFrame``s carregados por nome lógico.
        pos_enriquecimento: Indica se a validação ocorre após o enriquecimento.
        ano_minimo: Limite inferior da janela temporal válida.
        ano_maximo: Limite superior da janela temporal válida.
        erros: Lista mutável para registro de erros bloqueantes.
        avisos: Lista mutável para registro de alertas não-bloqueantes.
    """
    del erros, pos_enriquecimento
    for nome, nome_arq in (
        ("enriquecido", "01_identificacao_bruta_enriquecido.csv"),
        ("completa", "01_identificacao_completa.csv"),
    ):
        if nome in dfs:
            _auditar_dataframe_derivado(
                df=dfs[nome],
                nome_arq=nome_arq,
                ano_minimo=ano_minimo,
                ano_maximo=ano_maximo,
                avisos=avisos,
            )


def _validar_consistencia_deduplicacao(
    dfs: dict[str, pd.DataFrame],
    ids_01_bruta: set[str],
    erros: list[str],
) -> tuple[set[str], set[str]]:
    """Valida integridade entre ``01_identificacao_unica`` e ``01_deduplicacao_log``.

    Args:
        dfs: Dicionário de ``DataFrame``s carregados por nome lógico.
        ids_01_bruta: Conjunto de ``id_ref`` presentes na identificação bruta.
        erros: Lista mutável para registro de erros bloqueantes.

    Returns:
        Tupla ``(ids_base_canonica, ids_duplicados_log)``.
    """
    ids_duplicados_log: set[str] = set()
    if "dedup_log" in dfs and {"id_ref_duplicado", "id_ref_canonico"}.issubset(
        dfs["dedup_log"].columns
    ):
        df_dedup = dfs["dedup_log"]
        ids_duplicados_log = set(df_dedup["id_ref_duplicado"]) - {""}
        ids_canonicos_log = set(df_dedup["id_ref_canonico"]) - {""}

        conflito = sorted(ids_duplicados_log.intersection(ids_canonicos_log))
        if conflito:
            erros.append(
                "IDs marcados simultaneamente como duplicado e canônico em "
                f"`01_deduplicacao_log.csv`: {conflito}"
            )

        fora_da_bruta = (ids_duplicados_log | ids_canonicos_log) - ids_01_bruta
        if fora_da_bruta:
            erros.append(
                "`01_deduplicacao_log.csv` referencia IDs inexistentes em "
                f"`01_identificacao_bruta.csv`: {sorted(fora_da_bruta)}"
            )

    if "unica" in dfs and "id_ref" in dfs["unica"].columns:
        ids_base_canonica = set(dfs["unica"]["id_ref"])
        vazamento_dup = sorted(ids_base_canonica.intersection(ids_duplicados_log))
        if vazamento_dup:
            erros.append(
                "IDs duplicados vazaram para `01_identificacao_unica.csv`: "
                f"{vazamento_dup}"
            )

        if (
            "dedup_log" in dfs
            and (ids_base_canonica | ids_duplicados_log) != ids_01_bruta
        ):
            erros.append(
                "Partição inconsistente: `01_identificacao_unica` + "
                "`01_deduplicacao_log` não fecham o total de "
                "`01_identificacao_bruta`."
            )
        return ids_base_canonica, ids_duplicados_log

    return ids_01_bruta, ids_duplicados_log


def validar_familia_01(
    dfs: dict[str, pd.DataFrame],
    bases_validas: set[str],
    strings_validas: set[str],
    pos_enriquecimento: bool,
    ano_minimo: int,
    ano_maximo: int,
    erros: list[str],
    avisos: list[str],
) -> tuple[dict[str, int], set[str], set[str], dict[str, int]]:
    """Valida a integridade referencial, deduplicação e qualidade textual da Família 01.

    Args:
        dfs: Dicionário de ``DataFrame``s carregados por nome lógico.
        bases_validas: Conjunto de bases válidas da Família 00.
        strings_validas: Conjunto de strings válidas da Família 00.
        pos_enriquecimento: Indica se a validação ocorre após o enriquecimento.
        ano_minimo: Limite inferior da janela temporal válida.
        ano_maximo: Limite superior da janela temporal válida.
        erros: Lista mutável para registro de erros bloqueantes.
        avisos: Lista mutável para registro de alertas não-bloqueantes.

    Returns:
        Tupla ``(contagem_origens, ids_base_canonica, ids_duplicados_log, metricas_01)``.
    """
    if ("unica" in dfs) != ("dedup_log" in dfs):
        faltante = (
            "01_deduplicacao_log.csv"
            if "unica" in dfs
            else "01_identificacao_unica.csv"
        )
        erros.append(
            "Pareamento de deduplicação quebrado: "
            f"`{faltante}` está ausente enquanto seu par existe."
        )

    df_01 = dfs["identificacao"]
    contagem_origens = validar_regras_identificacao_bruta(
        df_01,
        bases_validas,
        strings_validas,
        pos_enriquecimento,
        ano_minimo,
        ano_maximo,
        erros,
        avisos,
    )

    nomes_arquivos_01 = {
        "identificacao": "01_identificacao_bruta.csv",
        "unica": "01_identificacao_unica.csv",
        "enriquecido": "01_identificacao_bruta_enriquecido.csv",
        "completa": "01_identificacao_completa.csv",
    }
    for nome, nome_arq in nomes_arquivos_01.items():
        if nome in dfs:
            _validar_chave_primaria_id_ref(dfs[nome], nome_arq, erros)

    ids_01_bruta = set(df_01["id_ref"]) if "id_ref" in df_01.columns else set()
    ids_base_canonica, ids_duplicados_log = _validar_consistencia_deduplicacao(
        dfs=dfs,
        ids_01_bruta=ids_01_bruta,
        erros=erros,
    )

    for nome_der, arq_der in (
        ("enriquecido", "01_identificacao_bruta_enriquecido.csv"),
        ("completa", "01_identificacao_completa.csv"),
    ):
        if nome_der in dfs and "id_ref" in dfs[nome_der].columns:
            diff_der = ids_base_canonica.symmetric_difference(
                set(dfs[nome_der]["id_ref"])
            )
            if diff_der:
                if pos_enriquecimento:
                    erros.append(
                        "Dessincronização entre base canônica `01` e "
                        f"`{arq_der}`: {sorted(diff_der)}"
                    )
                else:
                    avisos.append(
                        f"{len(diff_der)} ID(s) aguardando sincronização em `{arq_der}`."
                    )

    auditar_qualidade_textual_derivados(
        dfs, pos_enriquecimento, ano_minimo, ano_maximo, erros, avisos
    )

    metricas_01 = {
        "total_01_bruta": len(df_01),
        "duplicatas_pre_triagem": len(ids_duplicados_log),
        "total_01_unica": len(ids_base_canonica),
    }
    return contagem_origens, ids_base_canonica, ids_duplicados_log, metricas_01


def validar_familia_02(
    df_02: pd.DataFrame,
    ids_base_canonica: set[str],
    ids_duplicados_log: set[str],
    codigos_validos: set[str],
    pos_enriquecimento: bool,
    erros: list[str],
    avisos: list[str],
) -> dict[str, int]:
    """Valida chaves, partição pós-deduplicação e critérios da Família 02.

    Args:
        df_02: ``DataFrame`` de triagem (`02_triagem_decisao.csv`).
        ids_base_canonica: Conjunto de ``id_ref`` únicos da Família 01.
        ids_duplicados_log: Conjunto de ``id_ref`` removidos na deduplicação.
        codigos_validos: Códigos de critério válidos da Família 00.
        pos_enriquecimento: Indica se a validação ocorre após o enriquecimento.
        erros: Lista mutável para registro de erros bloqueantes.
        avisos: Lista mutável para registro de alertas não-bloqueantes.

    Returns:
        Dicionário com contagens de ``excluidos`` e ``pendentes`` na triagem.
    """
    _validar_chave_primaria_id_ref(df_02, "02_triagem_decisao.csv", erros)

    ids_02 = set(df_02["id_ref"]) if "id_ref" in df_02.columns else set()
    dups_na_triagem = sorted(ids_02.intersection(ids_duplicados_log))
    if dups_na_triagem:
        erros.append(
            "Registros duplicados (já removidos na deduplicação) presentes em "
            f"`02_triagem_decisao.csv`: {dups_na_triagem}"
        )

    orfaos_02 = sorted(ids_02 - ids_base_canonica)
    if orfaos_02:
        erros.append(
            "Registros em `02_triagem_decisao` ausentes na base canônica `01`: "
            f"{orfaos_02}"
        )

    faltantes_02 = sorted(ids_base_canonica - ids_02)
    if faltantes_02:
        if pos_enriquecimento:
            erros.append(
                "Registros canônicos de `01` ausentes em "
                f"`02_triagem_decisao`: {faltantes_02}"
            )
        else:
            avisos.append(
                f"{len(faltantes_02)} registro(s) canônico(s) novo(s) serão "
                "adicionados como 'Pendente' em `02_triagem_decisao.csv`."
            )

    if "codigo_criterio" in df_02.columns:
        for _, row in df_02.iterrows():
            cod = str(row.get("codigo_criterio", "")).strip()
            st = str(row.get("status_triagem", "")).strip()
            if st != "Pendente" and cod not in codigos_validos:
                erros.append(
                    f"Critério inválido `{cod}` no registro "
                    f"`{row.get('id_ref', '')}` de `02_triagem_decisao.csv`."
                )

    status_02 = (
        df_02["status_triagem"].astype(str).str.strip()
        if "status_triagem" in df_02.columns
        else pd.Series(dtype=str)
    )
    return {
        "excluidos": (
            int(status_02.isin(["Excluído", "Duplicado"]).sum())
            if not status_02.empty
            else 0
        ),
        "pendentes": (
            int((status_02 == "Pendente").sum())
            if not status_02.empty
            else 0
        ),
    }


def validar_familia_03(
    df_03: pd.DataFrame,
    df_02: pd.DataFrame,
    erros: list[str],
) -> dict[str, int]:
    """Valida chaves primárias e consistência entre triagem aprovada e elegibilidade.

    Args:
        df_03: ``DataFrame`` da Família 03 (`03_elegibilidade_eixos_tematicos.csv`).
        df_02: ``DataFrame`` da Família 02 (`02_triagem_decisao.csv`).
        erros: Lista mutável para registro de erros bloqueantes.

    Returns:
        Dicionário contendo ``total_03``.
    """
    _validar_chave_primaria_id_ref(
        df_03, "03_elegibilidade_eixos_tematicos.csv", erros
    )

    ids_03 = set(df_03["id_ref"]) if "id_ref" in df_03.columns else set()
    if "status_triagem" in df_02.columns and "id_ref" in df_02.columns:
        aprovados_02 = set(
            df_02[df_02["status_triagem"].astype(str).str.strip() == "Aprovado"][
                "id_ref"
            ]
        )
        divergencia_02_03 = sorted(aprovados_02.symmetric_difference(ids_03))
        if divergencia_02_03:
            erros.append(
                f"Divergência entre 'Aprovado' em `02_triagem_decisao` "
                f"({len(aprovados_02)}) e registros em `03_elegibilidade` "
                f"({len(ids_03)}): {divergencia_02_03}"
            )

    return {"total_03": len(df_03)}


def validar_familia_04(
    df_04: pd.DataFrame,
    df_03: pd.DataFrame,
    erros: list[str],
) -> dict[str, int]:
    """Valida chaves primárias e integridade referencial do corpus final (Família 04).

    Args:
        df_04: ``DataFrame`` da Família 04 (`04_corpus_final_extracao.csv`).
        df_03: ``DataFrame`` da Família 03 (`03_elegibilidade_eixos_tematicos.csv`).
        erros: Lista mutável para registro de erros bloqueantes.

    Returns:
        Dicionário contendo ``total_04``.
    """
    _validar_chave_primaria_id_ref(df_04, "04_corpus_final_extracao.csv", erros)

    if "id_ref" in df_04.columns and "id_ref" in df_03.columns:
        orfaos_04 = sorted(set(df_04["id_ref"]) - set(df_03["id_ref"]))
        if orfaos_04:
            erros.append(
                "Registros em `04_corpus_final` ausentes em "
                f"`03_elegibilidade`: {orfaos_04}"
            )

    return {"total_04": len(df_04)}


def validar_regras_elegibilidade_e_corpus(
    df_03: pd.DataFrame | None,
    df_04: pd.DataFrame | None,
    avisos: list[str],
) -> None:
    """Verifica preenchimento de campos críticos nas famílias 03 e 04.

    Args:
        df_03: ``DataFrame`` opcional da Família 03.
        df_04: ``DataFrame`` opcional da Família 04.
        avisos: Lista mutável para registro de alertas não-bloqueantes.
    """
    if df_03 is not None and not df_03.empty and "id_ref" in df_03.columns:
        for col in (
            "decisao_elegibilidade",
            "status_elegibilidade",
            "eixo_tematico",
        ):
            if col not in df_03.columns:
                continue
            vazios = df_03[df_03[col].apply(_esta_vazio_ou_sentinela)][
                "id_ref"
            ].tolist()
            if vazios:
                avisos.append(
                    "Registros em `03_elegibilidade_eixos_tematicos.csv` com "
                    f"`{col}` vazio: {vazios[:15]}"
                )

    if df_04 is not None and not df_04.empty and "id_ref" in df_04.columns:
        for col in df_04.columns:
            if col == "id_ref":
                continue
            vazios = df_04[df_04[col].apply(_esta_vazio_ou_sentinela)][
                "id_ref"
            ].tolist()
            if vazios:
                avisos.append(
                    f"Campo `{col}` vazio em `04_corpus_final_extracao.csv` "
                    f"para: {vazios[:15]}"
                )


def _resolver_caminho_dataset(
    recurso: str,
    base_dir: Path,
    nome_padrao: str,
    usar_datapackage: bool,
) -> Path:
    """Resolve o caminho de um dataset via ``datapackage.json`` ou diretório informado.

    Args:
        recurso: Nome lógico do recurso no ``datapackage.json``.
        base_dir: Diretório base alternativo para resolução direta.
        nome_padrao: Nome padrão do arquivo CSV no diretório.
        usar_datapackage: Indica se deve consultar ``resolver_recurso_datapackage``.

    Returns:
        Objeto ``Path`` resolvido para o dataset.
    """
    fallback = base_dir / nome_padrao
    if usar_datapackage:
        return resolver_recurso_datapackage(recurso, fallback)
    return fallback


def _carregar_csv_normalizado(
    caminho: Path,
    colunas_chave: tuple[str, ...],
) -> pd.DataFrame:
    """Lê um CSV em UTF-8, normaliza nomes de colunas e apara chaves textuais.

    Args:
        caminho: Caminho do arquivo CSV a ser lido.
        colunas_chave: Colunas cujos valores devem ter espaços nas extremidades removidos.

    Returns:
        ``DataFrame`` com strings normalizadas e sem valores nulos ``NaN``.
    """
    df = pd.read_csv(caminho, sep=",", encoding="utf-8", dtype=str).fillna("")
    df.columns = [limpar_texto_bibliografico(str(c)) for c in df.columns]
    for col in colunas_chave:
        if col in df.columns:
            df[col] = df[col].astype(str).str.strip()
    return df


def _carregar_grupo_datasets(
    arquivos: dict[str, Path],
    colunas_chave: tuple[str, ...],
    rotulo_grupo: str,
    pos_enriquecimento: bool,
    logger: Any,
    *,
    ausente_e_erro: bool,
) -> tuple[dict[str, pd.DataFrame], list[tuple[str, int, int, str]], list[str], list[str]]:
    """Carrega um grupo de datasets CSV e acumula resumo, erros e avisos.

    Args:
        arquivos: Mapeamento de chave lógica para ``Path`` do CSV.
        colunas_chave: Colunas de chave a serem aparadas na leitura.
        rotulo_grupo: Rótulo descritivo do grupo para logs (ex.: ``"obrigatório"``).
        pos_enriquecimento: Indica se a validação ocorre após o enriquecimento.
        logger: Logger estruturado da etapa.
        ausente_e_erro: Se ``True``, trata arquivo inexistente como erro bloqueante.

    Returns:
        Tupla ``(dfs_carregados, resumo_arquivos, erros, avisos)``.
    """
    dfs: dict[str, pd.DataFrame] = {}
    resumo: list[tuple[str, int, int, str]] = []
    erros: list[str] = []
    avisos: list[str] = []

    for nome, caminho in arquivos.items():
        if not caminho.exists():
            if ausente_e_erro:
                erros.append(f"Arquivo obrigatório ausente: `{caminho.name}`")
                resumo.append((caminho.name, 0, 0, "Ausente (Erro)"))
            elif pos_enriquecimento:
                erros.append(
                    f"Artefato derivado esperado não foi gerado: `{caminho.name}`"
                )
                resumo.append((caminho.name, 0, 0, "Não gerado (Erro)"))
            else:
                avisos.append(
                    f"Artefato derivado `{caminho.name}` ainda não existe "
                    "(será gerado pelo pipeline)."
                )
                resumo.append((caminho.name, 0, 0, "Pendente de geração"))
            continue

        try:
            df = _carregar_csv_normalizado(caminho, colunas_chave)
        except EXCECOES_LEITURA_CSV as exc:
            detalhe = (
                " (verifique UTF-8 e vírgulas)" if ausente_e_erro else ""
            )
            erros.append(f"Falha ao ler `{caminho.name}`{detalhe}: {exc}")
            resumo.append((caminho.name, 0, 0, "Erro de leitura"))
            continue

        dfs[nome] = df
        resumo.append((caminho.name, len(df), len(df.columns), "OK"))
        logger.debug(
            "Dataset %s carregado: '%s' (%d registros, %d colunas).",
            rotulo_grupo,
            caminho.name,
            len(df),
            len(df.columns),
        )

    return dfs, resumo, erros, avisos


def _carregar_datasets_escopo(
    arquivos_obrigatorios: dict[str, Path],
    arquivos_derivados_01: dict[str, Path],
    escopo: set[str],
    pos_enriquecimento: bool,
    logger: Any,
) -> tuple[dict[str, pd.DataFrame], list[tuple[str, int, int, str]], list[str], list[str]]:
    """Carrega datasets obrigatórios e derivados da Família 01 para o escopo ativo.

    Args:
        arquivos_obrigatorios: Caminhos de CSV obrigatórios no escopo.
        arquivos_derivados_01: Caminhos de CSV derivados da Família 01.
        escopo: Conjunto de famílias incluídas no escopo.
        pos_enriquecimento: Indica se a validação ocorre após o enriquecimento.
        logger: Logger estruturado da etapa.

    Returns:
        Tupla ``(dfs_carregados, resumo_arquivos, erros, avisos)``.
    """
    dfs, resumo, erros, avisos = _carregar_grupo_datasets(
        arquivos=arquivos_obrigatorios,
        colunas_chave=COLUNAS_CHAVE_PADRAO,
        rotulo_grupo="obrigatório",
        pos_enriquecimento=pos_enriquecimento,
        logger=logger,
        ausente_e_erro=True,
    )
    if "01" not in escopo:
        return dfs, resumo, erros, avisos

    dfs_der, res_der, err_der, av_der = _carregar_grupo_datasets(
        arquivos=arquivos_derivados_01,
        colunas_chave=COLUNAS_ID_DERIVADOS,
        rotulo_grupo="derivado",
        pos_enriquecimento=pos_enriquecimento,
        logger=logger,
        ausente_e_erro=False,
    )
    dfs.update(dfs_der)
    resumo.extend(res_der)
    erros.extend(err_der)
    avisos.extend(av_der)
    return dfs, resumo, erros, avisos


def _montar_catalogo_arquivos(
    base_dir: Path,
    escopo: set[str],
    usar_dp: bool,
) -> tuple[dict[str, Path], dict[str, Path]]:
    """Constrói os dicionários de arquivos obrigatórios e derivados da Família 01.

    Args:
        base_dir: Diretório base dos arquivos CSV.
        escopo: Conjunto de prefixos de família ativos.
        usar_dp: Indica se os caminhos devem ser resolvidos via ``datapackage.json``.

    Returns:
        Tupla ``(arquivos_obrigatorios, arquivos_derivados_01)``.
    """
    catalogo_obrigatorios: dict[str, tuple[str, Path]] = {
        "config_global": (
            "00",
            _resolver_caminho_dataset(
                "00_config_global", base_dir, "00_config_global.csv", usar_dp
            ),
        ),
        "criterios": (
            "00",
            _resolver_caminho_dataset(
                "00_criterios_inclusao_exclusao",
                base_dir,
                "00_criterios_inclusao_exclusao.csv",
                usar_dp,
            ),
        ),
        "bases": (
            "00",
            _resolver_caminho_dataset(
                "00_base_busca", base_dir, "00_base_busca.csv", usar_dp
            ),
        ),
        "strings": (
            "00",
            _resolver_caminho_dataset(
                "00_string_busca", base_dir, "00_string_busca.csv", usar_dp
            ),
        ),
        "identificacao": (
            "01",
            _resolver_caminho_dataset(
                "01_identificacao_bruta",
                base_dir,
                "01_identificacao_bruta.csv",
                usar_dp,
            ),
        ),
        "triagem": (
            "02",
            _resolver_caminho_dataset(
                "02_triagem_decisao",
                base_dir,
                "02_triagem_decisao.csv",
                usar_dp,
            ),
        ),
        "elegibilidade": (
            "03",
            _resolver_caminho_dataset(
                "03_elegibilidade_eixos_tematicos",
                base_dir,
                "03_elegibilidade_eixos_tematicos.csv",
                usar_dp,
            ),
        ),
        "corpus": (
            "04",
            _resolver_caminho_dataset(
                "04_corpus_final_extracao",
                base_dir,
                "04_corpus_final_extracao.csv",
                usar_dp,
            ),
        ),
    }
    arquivos_obrigatorios = {
        nome: caminho
        for nome, (fam, caminho) in catalogo_obrigatorios.items()
        if fam in escopo
    }
    arquivos_derivados_01 = {
        "unica": _resolver_caminho_dataset(
            "01_identificacao_unica",
            base_dir,
            "01_identificacao_unica.csv",
            usar_dp,
        ),
        "dedup_log": _resolver_caminho_dataset(
            "01_deduplicacao_log",
            base_dir,
            "01_deduplicacao_log.csv",
            usar_dp,
        ),
        "enriquecido": _resolver_caminho_dataset(
            "01_identificacao_bruta_enriquecido",
            base_dir,
            "01_identificacao_bruta_enriquecido.csv",
            usar_dp,
        ),
        "completa": _resolver_caminho_dataset(
            "01_identificacao_completa",
            base_dir,
            "01_identificacao_completa.csv",
            usar_dp,
        ),
    }
    return arquivos_obrigatorios, arquivos_derivados_01


def _finalizar_resultado(
    resultado: ResultadoEtapa,
    etapa_nome: str,
    familia: str,
    erros: list[str],
    avisos: list[str],
    metricas_prisma: dict[str, int],
    qtd_datasets: int,
    logger: Any,
) -> ResultadoEtapa:
    """Registra métricas, alertas, erros e código final em ``ResultadoEtapa``.

    Args:
        resultado: Instância de ``ResultadoEtapa`` a ser preenchida.
        etapa_nome: Nome legível da etapa de validação.
        familia: Escopo de família avaliado.
        erros: Lista de erros bloqueantes identificados.
        avisos: Lista de alertas não-bloqueantes identificados.
        metricas_prisma: Métricas acumuladas do fluxo PRISMA.
        qtd_datasets: Quantidade de datasets carregados com sucesso.
        logger: Logger estruturado da etapa.

    Returns:
        Objeto ``ResultadoEtapa`` atualizado com status e mensagem final.
    """
    for chave_m, valor_m in metricas_prisma.items():
        resultado.registrar_metrica(chave_m, valor_m)
    resultado.registrar_metrica("datasets_auditados", qtd_datasets)
    resultado.registrar_metrica("erros_bloqueantes", len(erros))
    resultado.registrar_metrica("alertas_nao_bloqueantes", len(avisos))

    for av in avisos:
        resultado.registrar_alerta(av)
        logger.warning("%s", av)
    for err in erros:
        resultado.registrar_erro(err)
        logger.error("%s", err)

    if erros:
        # Garante saída com código 1 quando há falhas bloqueantes registradas.
        resultado.codigo_retorno = CodigoRetorno.ERRO_BLOQUEANTE
        resultado.mensagem = (
            f"Auditoria ({etapa_nome} | Família {familia}) reprovada com "
            f"{len(erros)} erro(s) bloqueante(s) e {len(avisos)} alerta(s)."
        )
        logger.error("%s", resultado.mensagem)
    elif avisos:
        resultado.codigo_retorno = CodigoRetorno.ALERTA_NAO_BLOQUEANTE
        resultado.mensagem = (
            f"Auditoria ({etapa_nome} | Família {familia}) aprovada com "
            f"{len(avisos)} alerta(s) não-bloqueante(s)."
        )
        logger.warning("%s", resultado.mensagem)
    else:
        resultado.codigo_retorno = CodigoRetorno.SUCESSO
        resultado.mensagem = (
            f"Auditoria ({etapa_nome} | Família {familia}) concluída sem falhas!"
        )
        logger.info("%s", resultado.mensagem)

    return resultado


def _validar_familias_carregadas(
    dfs: dict[str, pd.DataFrame],
    escopo: set[str],
    pos_enriquecimento: bool,
    ano_minimo: int,
    ano_maximo: int,
    erros: list[str],
    avisos: list[str],
) -> tuple[dict[str, int], dict[str, int]]:
    """Executa validações de constraints e regras de domínio para as famílias ativas.

    Args:
        dfs: Dicionário de ``DataFrame``s carregados por nome lógico.
        escopo: Conjunto de famílias incluídas no escopo.
        pos_enriquecimento: Indica se a validação ocorre após o enriquecimento.
        ano_minimo: Limite inferior da janela temporal válida.
        ano_maximo: Limite superior da janela temporal válida.
        erros: Lista mutável para registro de erros bloqueantes.
        avisos: Lista mutável para registro de alertas não-bloqueantes.

    Returns:
        Tupla ``(metricas_prisma, contagem_origens)``.
    """
    for nome_ds, df_ds in dfs.items():
        nome_recurso = MAPA_DATASET_RECURSO.get(nome_ds)
        if nome_recurso:
            validar_constraints_recurso(
                df=df_ds,
                nome_recurso=nome_recurso,
                pos_enriquecimento=pos_enriquecimento,
                erros=erros,
                avisos=avisos,
            )

    validar_config_global(dfs["config_global"], erros)
    codigos_validos, bases_validas, strings_validas = validar_familia_00(
        dfs["criterios"], dfs["bases"], dfs["strings"], erros
    )

    metricas_prisma: dict[str, int] = {
        "total_00_criterios": len(dfs["criterios"]),
        "total_00_bases": len(dfs["bases"]),
        "total_00_strings": len(dfs["strings"]),
    }
    contagem_origens: dict[str, int] = {}
    ids_base_canonica: set[str] = set()
    ids_duplicados_log: set[str] = set()

    if "01" in escopo:
        (
            contagem_origens,
            ids_base_canonica,
            ids_duplicados_log,
            metricas_01,
        ) = validar_familia_01(
            dfs=dfs,
            bases_validas=bases_validas,
            strings_validas=strings_validas,
            pos_enriquecimento=pos_enriquecimento,
            ano_minimo=ano_minimo,
            ano_maximo=ano_maximo,
            erros=erros,
            avisos=avisos,
        )
        metricas_prisma.update(metricas_01)

    if "02" in escopo:
        metricas_prisma.update(
            validar_familia_02(
                df_02=dfs["triagem"],
                ids_base_canonica=ids_base_canonica,
                ids_duplicados_log=ids_duplicados_log,
                codigos_validos=codigos_validos,
                pos_enriquecimento=pos_enriquecimento,
                erros=erros,
                avisos=avisos,
            )
        )

    if "03" in escopo:
        metricas_prisma.update(
            validar_familia_03(dfs["elegibilidade"], dfs["triagem"], erros)
        )

    if "04" in escopo:
        metricas_prisma.update(
            validar_familia_04(dfs["corpus"], dfs["elegibilidade"], erros)
        )

    validar_regras_elegibilidade_e_corpus(
        dfs.get("elegibilidade"),
        dfs.get("corpus"),
        avisos,
    )
    return metricas_prisma, contagem_origens


def executar(
    config: ConfigGlobal = CONFIG,
    dry_run: bool = False,
    *,
    diretorio_dados: str = "dados",
    familia: str = "all",
    pos_enriquecimento: bool = False,
    caminho_relatorio: Path | None = None,
) -> ResultadoEtapa:
    """Orquestra a auditoria de integridade do repositório PRISMA seguindo ``EtapaPipeline``.

    Args:
        config: Instância de configuração global do pipeline.
        dry_run: Quando ``True``, executa em memória sem gravar o relatório em disco.
        diretorio_dados: Diretório relativo a ``DIRETORIO_RAIZ`` ou caminho absoluto.
        familia: Família alvo cumulativa (``00`` a ``04``) ou ``all``.
        pos_enriquecimento: Indica se valida artefatos derivados pós-enriquecimento.
        caminho_relatorio: Caminho customizado do relatório; resolve ``ARQUIVO_LOG``
            dinamicamente em tempo de execução quando omitido.

    Returns:
        Envelope ``ResultadoEtapa`` com métricas, alertas, erros e artefatos.
    """
    logger = obter_logger("validar_dados", familia=familia)
    resultado = ResultadoEtapa(
        etapa="validar_dados",
        familia=familia,
        dry_run=dry_run,
    )
    destino_relatorio = (
        caminho_relatorio if caminho_relatorio is not None else ARQUIVO_LOG
    )
    ano_minimo = config.get_int("ANO_MINIMO_VALIDO", ANO_MINIMO_PADRAO)
    ano_maximo = config.get_int("ANO_MAXIMO_VALIDO", ANO_MAXIMO_PADRAO)

    base_dir = Path(diretorio_dados)
    if not base_dir.is_absolute():
        base_dir = DIRETORIO_RAIZ / base_dir
    usar_dp = diretorio_dados == "dados"
    escopo = familias_ativas(familia)
    etapa_nome = (
        "Pós-Enriquecimento" if pos_enriquecimento else "Portão de Entrada"
    )

    registrar_separador_etapa(
        logger,
        f"Auditoria de Integridade ({etapa_nome} | Família {familia})",
        dry_run=dry_run,
    )

    arquivos_obrigatorios, arquivos_derivados_01 = _montar_catalogo_arquivos(
        base_dir=base_dir,
        escopo=escopo,
        usar_dp=usar_dp,
    )

    erros: list[str] = []
    avisos: list[str] = []
    validar_datapackage(
        base_dir,
        diretorio_dados,
        escopo,
        pos_enriquecimento,
        erros,
        avisos,
    )

    dfs, resumo_arquivos, erros_leitura, avisos_leitura = _carregar_datasets_escopo(
        arquivos_obrigatorios=arquivos_obrigatorios,
        arquivos_derivados_01=arquivos_derivados_01,
        escopo=escopo,
        pos_enriquecimento=pos_enriquecimento,
        logger=logger,
    )
    erros.extend(erros_leitura)
    avisos.extend(avisos_leitura)

    faltantes_obrigatorios = set(arquivos_obrigatorios.keys()) - set(dfs.keys())
    metricas_prisma: dict[str, int] = {}
    contagem_origens: dict[str, int] = {}

    if faltantes_obrigatorios:
        resultado.mensagem = (
            f"Auditoria ({etapa_nome} | Família {familia}) reprovada: "
            f"{len(faltantes_obrigatorios)} arquivo(s) obrigatório(s) "
            "ausente(s) ou ilegível(is)."
        )
    else:
        metricas_prisma, contagem_origens = _validar_familias_carregadas(
            dfs=dfs,
            escopo=escopo,
            pos_enriquecimento=pos_enriquecimento,
            ano_minimo=ano_minimo,
            ano_maximo=ano_maximo,
            erros=erros,
            avisos=avisos,
        )

    if not dry_run:
        gravar_relatorio(
            etapa_nome,
            familia,
            resumo_arquivos,
            metricas_prisma,
            contagem_origens,
            erros,
            avisos,
            caminho_log=destino_relatorio,
        )
        resultado.registrar_artefato(destino_relatorio)
        logger.info("Relatório de auditoria salvo em: %s", destino_relatorio)

    return _finalizar_resultado(
        resultado=resultado,
        etapa_nome=etapa_nome,
        familia=familia,
        erros=erros,
        avisos=avisos,
        metricas_prisma=metricas_prisma,
        qtd_datasets=len(dfs),
        logger=logger,
    )


def validar_repositorio(
    diretorio_dados: str = "dados",
    familia: str = "all",
    pos_enriquecimento: bool = False,
) -> None:
    """Wrapper de compatibilidade legado que encerra o processo conforme ``ResultadoEtapa``.

    Args:
        diretorio_dados: Diretório relativo a ``DIRETORIO_RAIZ`` ou caminho absoluto.
        familia: Família alvo cumulativa (``00`` a ``04``) ou ``all``.
        pos_enriquecimento: Indica se valida artefatos derivados pós-enriquecimento.
    """
    res = executar(
        config=CONFIG,
        dry_run=False,
        diretorio_dados=diretorio_dados,
        familia=familia,
        pos_enriquecimento=pos_enriquecimento,
    )
    sys.exit(int(res.codigo_retorno))


def main() -> None:
    """Ponto de entrada CLI seguindo o contrato padrão do pipeline."""
    parser = argparse.ArgumentParser(
        description="Validador incremental de integridade dos dados PRISMA (00–04)."
    )
    parser.add_argument(
        "--diretorio-dados",
        default="dados",
        help="Diretório relativo ou absoluto onde os CSVs estão armazenados (padrão: dados).",
    )
    parser.add_argument(
        "--familia",
        choices=["00", "01", "02", "03", "04", "all"],
        default="all",
        help="Escopo cumulativo da validação até a família indicada (padrão: all).",
    )
    parser.add_argument(
        "--pos-enriquecimento",
        action="store_true",
        help="Valida também a sincronização completa e formatação estrita dos arquivos derivados após o pipeline.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Executa todas as verificações em memória sem gravar logs/relatorio_validacao.md.",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Emite o resultado estruturado da auditoria em formato JSON.",
    )
    args = parser.parse_args()

    executar_cli_etapa(
        lambda config, dry_run: executar(
            config=config,
            dry_run=dry_run,
            diretorio_dados=args.diretorio_dados,
            familia=args.familia,
            pos_enriquecimento=args.pos_enriquecimento,
        ),
        etapa="validar_dados",
        familia=args.familia,
        dry_run=args.dry_run,
        emitir_json=args.json,
    )


if __name__ == "__main__":
    main()
