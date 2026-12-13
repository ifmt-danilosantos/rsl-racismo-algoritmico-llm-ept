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

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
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
    limpar_texto_bibliografico,
    obter_esquema_datapackage,
    obter_logger,
    obter_restricoes_recurso,
    registrar_separador_etapa,
    reparar_mojibake,
    resolver_recurso_datapackage,
    salvar_texto_atomico,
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


def familias_ativas(familia_alvo: str) -> set[str]:
    """Retorna o conjunto cumulativo de famílias a validar até a família alvo."""
    if familia_alvo == "all":
        return set(ORDEM_FAMILIAS)
    idx = ORDEM_FAMILIAS.index(familia_alvo)
    return set(ORDEM_FAMILIAS[: idx + 1])


def gravar_relatorio(
    etapa: str,
    familia_alvo: str,
    resumo_arquivos: list[tuple[str, int, int, str]],
    metricas_prisma: dict[str, int],
    contagem_origens: dict[str, int],
    erros: list[str],
    avisos: list[str],
    caminho_log: Path = ARQUIVO_LOG,
) -> None:
    """Grava atomicamente o relatório de auditoria em ``logs/relatorio_validacao.md``."""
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

    if metricas_prisma:
        linhas.extend(
            [
                "",
                "## 2. Resumo do Fluxo PRISMA (Até a Etapa Atual)",
                "",
                "| Etapa do Fluxo | Quantidade |",
                "| :--- | :---: |",
                f"| 0a. Critérios protocolados (`00_criterios_inclusao_exclusao`) | {metricas_prisma.get('total_00_criterios', 0)} |",
                f"| 0b. Bases de busca catalogadas (`00_base_busca`) | {metricas_prisma.get('total_00_bases', 0)} |",
                f"| 0c. Strings de busca catalogadas (`00_string_busca`) | {metricas_prisma.get('total_00_strings', 0)} |",
            ]
        )
        if "total_01_bruta" in metricas_prisma:
            linhas.extend(
                [
                    f"| 1a. Identificação bruta nas bases (`01_identificacao_bruta`) | {metricas_prisma.get('total_01_bruta', 0)} |",
                    f"| 1b. Duplicatas removidas antes da triagem (`01_deduplicacao_log`) | {metricas_prisma.get('duplicatas_pre_triagem', 0)} |",
                    f"| 1c. Registros únicos elegíveis para triagem (`01_identificacao_unica`) | {metricas_prisma.get('total_01_unica', 0)} |",
                ]
            )
        if "excluidos" in metricas_prisma:
            linhas.extend(
                [
                    f"| 2a. Excluídos/Duplicados na triagem (`02`) | {metricas_prisma.get('excluidos', 0)} |",
                    f"| 2b. Pendentes na triagem (`02`) | {metricas_prisma.get('pendentes', 0)} |",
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

    linhas.extend(
        [
            "",
            "## 4. Diagnóstico de Erros e Avisos",
            "",
        ]
    )

    if erros:
        linhas.append("### Erros Críticos (Bloqueantes)")
        for err in erros:
            linhas.append(f"- {err}")
        linhas.append("")

    if avisos:
        linhas.append("### Avisos de Atenção")
        for av in avisos:
            linhas.append(f"- {av}")
        linhas.append("")

    if not erros and not avisos:
        linhas.append(
            "_Nenhuma inconsistência estrutural ou referencial encontrada neste escopo._"
        )

    salvar_texto_atomico("\n".join(linhas) + "\n", caminho_log)


def _prefixo_pertence_escopo(nome_arquivo: str, escopo: set[str]) -> bool:
    """Verifica se o prefixo numérico de um arquivo CSV pertence ao escopo."""
    m = re.match(r"^(\d{2})_", nome_arquivo)
    if not m:
        return True
    return m.group(1) in escopo


def _contem_mojibake(texto: str) -> bool:
    """Detecta mojibake reaproveitando ``reparar_mojibake`` da camada base."""
    if not texto:
        return False
    return reparar_mojibake(texto) != texto


def _contem_tags_html_ou_jats(texto: str) -> bool:
    """Detecta marcações HTML/JATS residuais reaproveitando ``limpar_texto_bibliografico``."""
    if not texto or "<" not in texto:
        return False
    sem_mojibake = reparar_mojibake(texto)
    return limpar_texto_bibliografico(sem_mojibake) != sem_mojibake


def _validar_chave_primaria_id_ref(
    df: pd.DataFrame, nome_arquivo: str, erros: list[str]
) -> bool:
    """Valida existência, não-nulidade e unicidade da coluna ``id_ref``."""
    if "id_ref" not in df.columns:
        erros.append(f"Coluna `id_ref` ausente em `{nome_arquivo}`.")
        return False
    if (df["id_ref"] == "").any():
        erros.append(f"Registros com `id_ref` vazio em `{nome_arquivo}`.")
    if df["id_ref"].duplicated().any():
        dups = df[df["id_ref"].duplicated()]["id_ref"].tolist()
        erros.append(
            f"Chaves `id_ref` duplicadas em `{nome_arquivo}`: {dups[:15]}"
        )
    return True


def validar_constraints_recurso(
    df: pd.DataFrame,
    nome_recurso: str,
    pos_enriquecimento: bool,
    erros: list[str],
    avisos: list[str],
) -> None:
    """Valida ``required``, ``enum`` e ``pattern`` declarados em ``datapackage.json``."""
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

        # 1. Restrição required: true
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

        # 2. Restrição constraints.enum
        enum_vals = regras.get("enum")
        if isinstance(enum_vals, list) and enum_vals:
            invalidos_enum = ~nao_vazios.isin(enum_vals)
            if invalidos_enum.any():
                exemplos = sorted(nao_vazios[invalidos_enum].unique().tolist())[
                    :10
                ]
                erros.append(
                    f"Valor(es) fora do domínio `enum` declarado em `datapackage.json` "
                    f"para `{nome_arq}.{coluna}` (permitidos={enum_vals}): {exemplos}"
                )

        # 3. Restrição constraints.pattern
        pattern = regras.get("pattern")
        if isinstance(pattern, str) and pattern:
            try:
                regex = re.compile(pattern)
            except re.error as exc:
                avisos.append(
                    f"Regex inválida em `datapackage.json` para `{nome_arq}.{coluna}` (`{pattern}`): {exc}"
                )
                continue

            invalidos_pat = ~nao_vazios.apply(lambda v: bool(regex.match(v)))
            if invalidos_pat.any():
                valores_inv = nao_vazios[invalidos_pat]
                # Trata ano decimal pré-enriquecimento (ex.: 2024.0) como aviso antes de normalizar
                if (
                    coluna == "ano"
                    and not pos_enriquecimento
                    and valores_inv.apply(
                        lambda v: bool(re.match(r"^[0-9]{4}\.0+$", v))
                    ).all()
                ):
                    avisos.append(
                        f"{len(valores_inv)} registro(s) com `ano` em formato decimal em `{nome_arq}` "
                        "serão convertidos para inteiro na normalização."
                    )
                else:
                    exemplos = sorted(valores_inv.unique().tolist())[:10]
                    erros.append(
                        f"Valor(es) violam `pattern` (`{pattern}`) em `{nome_arq}.{coluna}`: {exemplos}"
                    )


def validar_datapackage(
    base_dir: Path,
    diretorio_dados: str,
    escopo: set[str],
    pos_enriquecimento: bool,
    erros: list[str],
    avisos: list[str],
) -> None:
    """Valida o contrato FAIR do ``datapackage.json`` para o escopo ativo."""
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

    derivados_pos_enriquecimento = {
        "01_identificacao_bruta_enriquecido.csv",
        "01_identificacao_completa.csv",
    }

    caminhos_declarados: set[str] = set()
    for res in recursos:
        rel_path = res.get("path", "")
        caminhos_declarados.add(rel_path)
        arq_csv = base_dir / Path(rel_path).name
        nome_arq = arq_csv.name

        if not _prefixo_pertence_escopo(nome_arq, escopo):
            continue

        if not arq_csv.exists():
            if (
                nome_arq in derivados_pos_enriquecimento
                and not pos_enriquecimento
            ):
                avisos.append(
                    f"Recurso derivado `{rel_path}` ainda não gerado (etapa pré-enriquecimento)."
                )
            else:
                erros.append(
                    f"Recurso declarado em `datapackage.json` não existe: `{rel_path}`"
                )
            continue

        nome_recurso = res.get("name", "") or arq_csv.stem
        campos_dp = list(obter_esquema_datapackage(nome_recurso)) or [
            f.get("name", "").strip()
            for f in res.get("schema", {}).get("fields", [])
        ]
        df_head = pd.read_csv(arq_csv, nrows=0, sep=",", encoding="utf-8")
        colunas_csv = [c.strip() for c in df_head.columns]

        if campos_dp != colunas_csv:
            faltando_no_dp = [c for c in colunas_csv if c not in campos_dp]
            sobrando_no_dp = [c for c in campos_dp if c not in colunas_csv]
            msg = (
                f"Esquema FAIR dessincronizado em `{rel_path}`: "
                f"faltando no datapackage={faltando_no_dp}, sobrando no datapackage={sobrando_no_dp}."
            )
            if (
                nome_arq in derivados_pos_enriquecimento
                and not pos_enriquecimento
            ):
                avisos.append(f"(Pré-enriquecimento) {msg}")
            else:
                erros.append(msg)

    if base_dir.exists():
        for csv_real in sorted(base_dir.glob("*.csv")):
            if not _prefixo_pertence_escopo(csv_real.name, escopo):
                continue
            if csv_real.name.startswith("resumo_"):
                continue
            rel_real = f"dados/{csv_real.name}"
            if rel_real not in caminhos_declarados and f"{diretorio_dados}/{csv_real.name}" not in caminhos_declarados:
                avisos.append(
                    f"CSV `{diretorio_dados}/{csv_real.name}` existe, mas não está catalogado no `datapackage.json`."
                )


def validar_config_global(
    df_00_config: pd.DataFrame,
    erros: list[str],
) -> None:
    """Valida unicidade e preenchimento de ``00_config_global.csv``."""
    colunas_req = {"id_cfg", "cfg_key", "cfg_value"}
    faltantes = colunas_req - set(df_00_config.columns)
    if faltantes:
        erros.append(
            f"Coluna(s) obrigatória(s) ausente(s) em `00_config_global.csv`: {sorted(faltantes)}"
        )
        return

    restricoes = obter_restricoes_recurso("00_config_global")
    tem_pattern_id = bool(restricoes.get("id_cfg", {}).get("pattern"))
    tem_pattern_key = bool(restricoes.get("cfg_key", {}).get("pattern"))

    for idx, row in df_00_config.iterrows():
        linha_num = int(idx) + 2
        id_cfg = row["id_cfg"].strip()
        cfg_key = row["cfg_key"].strip()
        cfg_val = row["cfg_value"].strip()

        if not tem_pattern_id and not re.match(r"^CFG[0-9]{3,}$", id_cfg):
            erros.append(
                f"Linha {linha_num} de `00_config_global.csv`: `id_cfg` inválido (`{id_cfg}`)."
            )
        if not tem_pattern_key and not re.match(r"^[A-Z0-9_]+$", cfg_key):
            erros.append(
                f"Linha {linha_num} de `00_config_global.csv`: `cfg_key` inválida (`{cfg_key}`)."
            )
        if not cfg_val:
            erros.append(
                f"Linha {linha_num} (`{id_cfg}` / `{cfg_key}`) de `00_config_global.csv`: `cfg_value` vazio."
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


def validar_familia_00(
    df_00_criterios: pd.DataFrame,
    df_00_bases: pd.DataFrame,
    df_00_strings: pd.DataFrame,
    erros: list[str],
) -> tuple[set[str], set[str], set[str]]:
    """Valida chaves primárias e integridade das tabelas de domínio da Família 00."""
    # 00a: Critérios
    if "codigo_criterio" not in df_00_criterios.columns:
        erros.append(
            "Coluna `codigo_criterio` ausente em `00_criterios_inclusao_exclusao.csv`."
        )
        codigos_validos: set[str] = set()
    else:
        vazios_idx = df_00_criterios[
            df_00_criterios["codigo_criterio"] == ""
        ].index.tolist()
        if vazios_idx:
            linhas_vazias = [i + 2 for i in vazios_idx]
            erros.append(
                f"Registros com `codigo_criterio` vazio em `00_criterios_inclusao_exclusao.csv` (linhas: {linhas_vazias})."
            )
        if df_00_criterios["codigo_criterio"].duplicated().any():
            dups = df_00_criterios[
                df_00_criterios["codigo_criterio"].duplicated()
            ]["codigo_criterio"].tolist()
            erros.append(
                f"Chaves `codigo_criterio` duplicadas em `00_criterios_inclusao_exclusao.csv`: {dups}"
            )
        codigos_validos = set(df_00_criterios["codigo_criterio"]) - {""}

    # 00b: Bases de Busca
    if "base_busca" not in df_00_bases.columns:
        erros.append("Coluna `base_busca` ausente em `00_base_busca.csv`.")
        bases_validas: set[str] = set()
    else:
        if (df_00_bases["base_busca"] == "").any():
            erros.append(
                "Registros com `base_busca` vazio em `00_base_busca.csv`."
            )
        if df_00_bases["base_busca"].duplicated().any():
            dups = df_00_bases[df_00_bases["base_busca"].duplicated()][
                "base_busca"
            ].tolist()
            erros.append(
                f"Chaves `base_busca` duplicadas em `00_base_busca.csv`: {dups}"
            )
        bases_validas = set(df_00_bases["base_busca"]) - {""}

    # 00c: Strings de Busca
    if "string_busca" not in df_00_strings.columns:
        erros.append(
            "Coluna `string_busca` ausente em `00_string_busca.csv`."
        )
        strings_validas: set[str] = set()
    else:
        if (df_00_strings["string_busca"] == "").any():
            erros.append(
                "Registros com `string_busca` vazio em `00_string_busca.csv`."
            )
        if df_00_strings["string_busca"].duplicated().any():
            dups = df_00_strings[df_00_strings["string_busca"].duplicated()][
                "string_busca"
            ].tolist()
            erros.append(
                f"Chaves `string_busca` duplicadas em `00_string_busca.csv`: {dups}"
            )
        strings_validas = set(df_00_strings["string_busca"]) - {""}

        if "expressao_booleana" in df_00_strings.columns:
            vazias = df_00_strings[
                df_00_strings["expressao_booleana"].str.strip() == ""
            ]["string_busca"].tolist()
            if vazias:
                erros.append(
                    f"`expressao_booleana` vazia em `00_string_busca.csv` para: {vazias}"
                )

    return codigos_validos, bases_validas, strings_validas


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
    """Valida chaves estrangeiras, janela temporal e qualidade de ``01_identificacao_bruta.csv``."""
    restricoes_01 = obter_restricoes_recurso("01_identificacao_bruta")
    enum_origens = restricoes_01.get("origem_dados", {}).get("enum") or [
        "Manual",
        "Online",
        "Arquivo Fonte",
    ]
    tem_pattern_id_ref = bool(restricoes_01.get("id_ref", {}).get("pattern"))
    tem_pattern_ano = bool(restricoes_01.get("ano", {}).get("pattern"))

    contagem_origens: dict[str, int] = {op: 0 for op in enum_origens}
    ids_mojibake: list[str] = []
    ids_ano_fora_janela: list[str] = []
    bases_orfas: set[str] = set()
    strings_orfas: set[str] = set()

    for idx, row in df_01.iterrows():
        linha_num = int(idx) + 2
        id_ref = row.get("id_ref", "").strip()

        if not tem_pattern_id_ref and not re.match(r"^REF[0-9]{3,}$", id_ref):
            erros.append(
                f"Linha {linha_num} de `01_identificacao_bruta.csv`: `id_ref` inválido (`{id_ref}`)."
            )

        base_busca = row.get("base_busca", "").strip()
        if not base_busca:
            erros.append(
                f"Registro `{id_ref}` (linha {linha_num}): campo obrigatório `base_busca` vazio."
            )
        elif bases_validas and base_busca not in bases_validas:
            bases_orfas.add(base_busca)

        string_busca = row.get("string_busca", "").strip()
        if (
            string_busca
            and strings_validas
            and string_busca not in strings_validas
        ):
            strings_orfas.add(string_busca)

        titulo = row.get("titulo", "").strip()
        if not titulo:
            erros.append(
                f"Registro `{id_ref}` (linha {linha_num}): campo obrigatório `titulo` vazio."
            )

        texto_inspecao = (
            f"{titulo} {row.get('autores', '')} {row.get('resumo', '')}"
        )
        if _contem_mojibake(texto_inspecao):
            ids_mojibake.append(id_ref)

        ano = row.get("ano", "").strip()
        if ano:
            if not tem_pattern_ano and not re.match(
                r"^([0-9]{4}|XXXX)$", ano
            ):
                if not pos_enriquecimento and re.match(
                    r"^[0-9]{4}\.0+$", ano
                ):
                    pass
                else:
                    erros.append(
                        f"Registro `{id_ref}` (linha {linha_num}): formato de `ano` inválido (`{ano}`)."
                    )
            if (
                ano.isdigit()
                and len(ano) == 4
                and not (ano_minimo <= int(ano) <= ano_maximo)
            ):
                ids_ano_fora_janela.append(f"{id_ref}({ano})")

        origem = row.get("origem_dados", "").strip()
        if origem in contagem_origens:
            contagem_origens[origem] += 1
        elif origem:
            contagem_origens[origem] = contagem_origens.get(origem, 0) + 1

    if ids_ano_fora_janela:
        avisos.append(
            f"{len(ids_ano_fora_janela)} registro(s) com `ano` fora da janela {ano_minimo}–{ano_maximo} em `01_identificacao_bruta.csv`: {ids_ano_fora_janela[:15]}"
        )

    if bases_orfas:
        erros.append(
            f"Violação de chave estrangeira (`01_identificacao_bruta.base_busca` -> `00_base_busca.base_busca`): "
            f"valores não cadastrados={sorted(bases_orfas)}"
        )

    if strings_orfas:
        erros.append(
            f"Violação de chave estrangeira (`01_identificacao_bruta.string_busca` -> `00_string_busca.string_busca`): "
            f"valores não cadastrados={sorted(strings_orfas)}"
        )

    if ids_mojibake:
        avisos.append(
            f"Possível erro de codificação (mojibake) detectado em `01_identificacao_bruta.csv`: {ids_mojibake[:15]}"
        )

    return contagem_origens


def auditar_qualidade_textual_derivados(
    dfs: dict[str, pd.DataFrame],
    pos_enriquecimento: bool,
    ano_minimo: int,
    ano_maximo: int,
    erros: list[str],
    avisos: list[str],
) -> None:
    """Audita resíduos de HTML/JATS, mojibake, ano e DOI nos derivados da Família 01."""
    for nome, nome_arq in (
        ("enriquecido", "01_identificacao_bruta_enriquecido.csv"),
        ("completa", "01_identificacao_completa.csv"),
    ):
        if nome not in dfs:
            continue
        df = dfs[nome]
        ids_html: list[str] = []
        ids_moji: list[str] = []
        ids_doi_nao_canonico: list[str] = []
        ids_ano_fora_janela: list[str] = []

        for _, row in df.iterrows():
            id_ref = row.get("id_ref", "")
            bloco = " ".join(
                str(row.get(c, ""))
                for c in (
                    "titulo",
                    "veiculo_publicacao",
                    "resumo",
                    "palavras_chave",
                )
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
            if (
                doi_val
                and PADRAO_DOI_CRU.match(doi_val)
                and not doi_val.startswith("https://doi.org/10.")
            ):
                ids_doi_nao_canonico.append(id_ref)

        if ids_ano_fora_janela:
            avisos.append(
                f"Registros com `ano` fora da janela {ano_minimo}–{ano_maximo} em `{nome_arq}`: {ids_ano_fora_janela[:15]}"
            )
        if ids_html:
            avisos.append(
                f"Tags HTML/JATS residuais detectadas em `{nome_arq}`: {ids_html[:15]}"
            )
        if ids_moji:
            avisos.append(
                f"Mojibake residual detectado em `{nome_arq}`: {ids_moji[:15]}"
            )
        if ids_doi_nao_canonico:
            avisos.append(
                f"DOIs fora do padrão canonicalizado `https://doi.org/10.xxxx/...` em `{nome_arq}`: {ids_doi_nao_canonico[:15]}"
            )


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
    """Valida a integridade referencial, deduplicação e qualidade textual da Família 01."""
    if ("unica" in dfs) != ("dedup_log" in dfs):
        faltante = (
            "01_deduplicacao_log.csv"
            if "unica" in dfs
            else "01_identificacao_unica.csv"
        )
        erros.append(
            f"Pareamento de deduplicação quebrado: `{faltante}` está ausente enquanto seu par existe."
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

    ids_01_bruta = (
        set(df_01["id_ref"]) if "id_ref" in df_01.columns else set()
    )
    ids_duplicados_log: set[str] = set()

    if "dedup_log" in dfs and {
        "id_ref_duplicado",
        "id_ref_canonico",
    }.issubset(dfs["dedup_log"].columns):
        df_dedup = dfs["dedup_log"]
        ids_duplicados_log = set(df_dedup["id_ref_duplicado"]) - {""}
        ids_canonicos_log = set(df_dedup["id_ref_canonico"]) - {""}

        if ids_duplicados_log.intersection(ids_canonicos_log):
            conflito = sorted(
                ids_duplicados_log.intersection(ids_canonicos_log)
            )
            erros.append(
                f"IDs marcados simultaneamente como duplicado e canônico em `01_deduplicacao_log.csv`: {conflito}"
            )

        fora_da_bruta = (
            ids_duplicados_log | ids_canonicos_log
        ) - ids_01_bruta
        if fora_da_bruta:
            erros.append(
                f"`01_deduplicacao_log.csv` referencia IDs inexistentes em `01_identificacao_bruta.csv`: {sorted(fora_da_bruta)}"
            )

    if "unica" in dfs and "id_ref" in dfs["unica"].columns:
        ids_base_canonica = set(dfs["unica"]["id_ref"])
        vazamento_dup = ids_base_canonica.intersection(ids_duplicados_log)
        if vazamento_dup:
            erros.append(
                f"IDs duplicados vazaram para `01_identificacao_unica.csv`: {sorted(vazamento_dup)}"
            )

        if (
            "dedup_log" in dfs
            and (ids_base_canonica | ids_duplicados_log) != ids_01_bruta
        ):
            erros.append(
                "Partição inconsistente: `01_identificacao_unica` + `01_deduplicacao_log` não fecham o total de `01_identificacao_bruta`."
            )
    else:
        ids_base_canonica = ids_01_bruta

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
                        f"Dessincronização entre base canônica `01` e `{arq_der}`: {sorted(diff_der)}"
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
    """Valida chaves, partição pós-deduplicação e critérios da Família 02."""
    _validar_chave_primaria_id_ref(df_02, "02_triagem_decisao.csv", erros)

    ids_02 = set(df_02["id_ref"]) if "id_ref" in df_02.columns else set()

    if ids_duplicados_log and ids_02.intersection(ids_duplicados_log):
        dups_na_triagem = sorted(ids_02.intersection(ids_duplicados_log))
        erros.append(
            f"Registros duplicados (já removidos na deduplicação) presentes em `02_triagem_decisao.csv`: {dups_na_triagem}"
        )

    orfaos_02 = ids_02 - ids_base_canonica
    if orfaos_02:
        erros.append(
            f"Registros em `02_triagem_decisao` ausentes na base canônica `01`: {sorted(orfaos_02)}"
        )

    faltantes_02 = ids_base_canonica - ids_02
    if faltantes_02:
        if pos_enriquecimento:
            erros.append(
                f"Registros canônicos de `01` ausentes em `02_triagem_decisao`: {sorted(faltantes_02)}"
            )
        else:
            avisos.append(
                f"{len(faltantes_02)} registro(s) canônico(s) novo(s) serão adicionados como 'Pendente' em `02_triagem_decisao.csv`."
            )

    if "codigo_criterio" in df_02.columns:
        for _, row in df_02.iterrows():
            cod = row["codigo_criterio"].strip()
            st = row.get("status_triagem", "").strip()
            if st != "Pendente" and cod not in codigos_validos:
                erros.append(
                    f"Critério inválido `{cod}` no registro `{row['id_ref']}` de `02_triagem_decisao.csv`."
                )

    status_02 = (
        df_02["status_triagem"].str.strip()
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
    """Valida chaves primárias e consistência entre triagem aprovada e elegibilidade."""
    _validar_chave_primaria_id_ref(
        df_03, "03_elegibilidade_eixos_tematicos.csv", erros
    )

    ids_03 = set(df_03["id_ref"]) if "id_ref" in df_03.columns else set()
    if "status_triagem" in df_02.columns and "id_ref" in df_02.columns:
        aprovados_02 = set(
            df_02[df_02["status_triagem"].str.strip() == "Aprovado"]["id_ref"]
        )
        divergencia_02_03 = aprovados_02.symmetric_difference(ids_03)
        if divergencia_02_03:
            erros.append(
                f"Divergência entre 'Aprovado' em `02_triagem_decisao` ({len(aprovados_02)}) "
                f"e registros em `03_elegibilidade` ({len(ids_03)}): {sorted(divergencia_02_03)}"
            )

    return {"total_03": len(df_03)}


def validar_familia_04(
    df_04: pd.DataFrame,
    df_03: pd.DataFrame,
    erros: list[str],
) -> dict[str, int]:
    """Valida chaves primárias e integridade referencial do corpus final (Família 04)."""
    _validar_chave_primaria_id_ref(
        df_04, "04_corpus_final_extracao.csv", erros
    )

    if "id_ref" in df_04.columns and "id_ref" in df_03.columns:
        orfaos_04 = set(df_04["id_ref"]) - set(df_03["id_ref"])
        if orfaos_04:
            erros.append(
                f"Registros em `04_corpus_final` ausentes em `03_elegibilidade`: {sorted(orfaos_04)}"
            )

    return {"total_04": len(df_04)}


def validar_regras_elegibilidade_e_corpus(
    df_03: pd.DataFrame | None,
    df_04: pd.DataFrame | None,
    avisos: list[str],
) -> None:
    """Verifica preenchimento de campos críticos nas famílias 03 e 04."""
    if df_03 is not None and not df_03.empty:
        colunas_03_verificar = [
            c
            for c in (
                "decisao_elegibilidade",
                "status_elegibilidade",
                "eixo_tematico",
            )
            if c in df_03.columns
        ]
        for col in colunas_03_verificar:
            vazios = df_03[df_03[col].str.strip() == ""]["id_ref"].tolist()
            if vazios:
                avisos.append(
                    f"Registros em `03_elegibilidade_eixos_tematicos.csv` com `{col}` vazio: {vazios[:15]}"
                )

    if df_04 is not None and not df_04.empty:
        for col in df_04.columns:
            if col == "id_ref":
                continue
            vazios = df_04[df_04[col].str.strip() == ""]["id_ref"].tolist()
            if vazios:
                avisos.append(
                    f"Campo `{col}` vazio em `04_corpus_final_extracao.csv` para: {vazios[:15]}"
                )


def _resolver_caminho_dataset(
    recurso: str, base_dir: Path, nome_padrao: str, usar_datapackage: bool
) -> Path:
    """Resolve o caminho de um dataset via ``datapackage.json`` ou diretório informado."""
    fallback = base_dir / nome_padrao
    if usar_datapackage:
        return resolver_recurso_datapackage(recurso, fallback)
    return fallback


def executar(
    config: ConfigGlobal = CONFIG,
    dry_run: bool = False,
    *,
    diretorio_dados: str = "dados",
    familia: str = "all",
    pos_enriquecimento: bool = False,
    caminho_relatorio: Path = ARQUIVO_LOG,
) -> ResultadoEtapa:
    """Orquestra a auditoria de integridade do repositório PRISMA seguindo ``EtapaPipeline``."""
    logger = obter_logger("validar_dados", familia=familia)
    resultado = ResultadoEtapa(
        etapa="validar_dados",
        familia=familia,
        dry_run=dry_run,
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
    logger.debug(
        "Parâmetros ativos: diretorio='%s', escopo=%s, janela_anos=%d..%d",
        diretorio_dados,
        sorted(escopo),
        ano_minimo,
        ano_maximo,
    )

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

    erros: list[str] = []
    avisos: list[str] = []
    dfs: dict[str, pd.DataFrame] = {}
    resumo_arquivos: list[tuple[str, int, int, str]] = []

    # 1. Validar contrato datapackage.json apenas para o escopo ativo
    validar_datapackage(
        base_dir,
        diretorio_dados,
        escopo,
        pos_enriquecimento,
        erros,
        avisos,
    )

    # 2. Carregar arquivos obrigatórios do escopo ativo
    for nome, caminho in arquivos_obrigatorios.items():
        if not caminho.exists():
            erros.append(f"Arquivo obrigatório ausente: `{caminho.name}`")
            resumo_arquivos.append((caminho.name, 0, 0, "Ausente (Erro)"))
            continue
        try:
            df = pd.read_csv(
                caminho, sep=",", encoding="utf-8", dtype=str
            ).fillna("")
            df.columns = [c.strip() for c in df.columns]
            for col_chave in (
                "id_ref",
                "id_cfg",
                "cfg_key",
                "codigo_criterio",
                "base_busca",
                "string_busca",
            ):
                if col_chave in df.columns:
                    df[col_chave] = df[col_chave].str.strip()
            dfs[nome] = df
            resumo_arquivos.append(
                (caminho.name, len(df), len(df.columns), "OK")
            )
            logger.debug(
                "Dataset obrigatório carregado: '%s' (%d registros, %d colunas).",
                caminho.name,
                len(df),
                len(df.columns),
            )
        except Exception as exc:
            erros.append(
                f"Falha ao ler `{caminho.name}` (verifique UTF-8 e vírgulas): {exc}"
            )
            resumo_arquivos.append((caminho.name, 0, 0, "Erro de leitura"))

    # 3. Carregar arquivos derivados da Família 01 (se a Família 01 estiver no escopo)
    if "01" in escopo:
        for nome, caminho in arquivos_derivados_01.items():
            if not caminho.exists():
                if pos_enriquecimento:
                    erros.append(
                        f"Artefato derivado esperado não foi gerado: `{caminho.name}`"
                    )
                    resumo_arquivos.append(
                        (caminho.name, 0, 0, "Não gerado (Erro)")
                    )
                else:
                    avisos.append(
                        f"Artefato derivado `{caminho.name}` ainda não existe (será gerado pelo pipeline)."
                    )
                    resumo_arquivos.append(
                        (caminho.name, 0, 0, "Pendente de geração")
                    )
                continue

            try:
                df_der = pd.read_csv(
                    caminho, sep=",", encoding="utf-8", dtype=str
                ).fillna("")
                df_der.columns = [c.strip() for c in df_der.columns]
                for col_id in (
                    "id_ref",
                    "id_ref_duplicado",
                    "id_ref_canonico",
                ):
                    if col_id in df_der.columns:
                        df_der[col_id] = df_der[col_id].str.strip()
                dfs[nome] = df_der
                resumo_arquivos.append(
                    (caminho.name, len(df_der), len(df_der.columns), "OK")
                )
                logger.debug(
                    "Dataset derivado carregado: '%s' (%d registros, %d colunas).",
                    caminho.name,
                    len(df_der),
                    len(df_der.columns),
                )
            except Exception as exc:
                erros.append(f"Falha ao ler `{caminho.name}`: {exc}")
                resumo_arquivos.append((caminho.name, 0, 0, "Erro de leitura"))

    faltantes_obrigatorios = set(arquivos_obrigatorios.keys()) - set(dfs.keys())
    if faltantes_obrigatorios:
        if not dry_run:
            gravar_relatorio(
                etapa_nome,
                familia,
                resumo_arquivos,
                {},
                {},
                erros,
                avisos,
                caminho_log=caminho_relatorio,
            )
            resultado.registrar_artefato(caminho_relatorio)
            logger.info("Relatório de auditoria salvo em: %s", caminho_relatorio)
        for av in avisos:
            resultado.registrar_alerta(av)
            logger.warning("%s", av)
        for err in erros:
            resultado.registrar_erro(err)
            logger.error("%s", err)
        resultado.registrar_metrica("datasets_auditados", len(dfs))
        resultado.registrar_metrica("erros_bloqueantes", len(erros))
        resultado.registrar_metrica("alertas_nao_bloqueantes", len(avisos))
        resultado.mensagem = (
            f"Auditoria ({etapa_nome} | Família {familia}) reprovada: "
            f"{len(faltantes_obrigatorios)} arquivo(s) obrigatório(s) ausente(s) ou ilegível(is)."
        )
        logger.error("%s", resultado.mensagem)
        return resultado

    # 3b. Validar constraints.enum, pattern e required do datapackage.json em todos os datasets carregados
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

    # 4. Validar Família 00 (sempre presente no escopo)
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

    # 5. Validar Família 01 (se ativa)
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

    # 6. Validar Família 02 (se ativa)
    if "02" in escopo:
        metricas_02 = validar_familia_02(
            df_02=dfs["triagem"],
            ids_base_canonica=ids_base_canonica,
            ids_duplicados_log=ids_duplicados_log,
            codigos_validos=codigos_validos,
            pos_enriquecimento=pos_enriquecimento,
            erros=erros,
            avisos=avisos,
        )
        metricas_prisma.update(metricas_02)

    # 7. Validar Família 03 (se ativa)
    if "03" in escopo:
        metricas_prisma.update(
            validar_familia_03(dfs["elegibilidade"], dfs["triagem"], erros)
        )

    # 8. Validar Família 04 (se ativa)
    if "04" in escopo:
        metricas_prisma.update(
            validar_familia_04(dfs["corpus"], dfs["elegibilidade"], erros)
        )

    validar_regras_elegibilidade_e_corpus(
        dfs.get("elegibilidade"),
        dfs.get("corpus"),
        avisos,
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
            caminho_log=caminho_relatorio,
        )
        resultado.registrar_artefato(caminho_relatorio)
        logger.info("Relatório de auditoria salvo em: %s", caminho_relatorio)

    for chave_m, valor_m in metricas_prisma.items():
        resultado.registrar_metrica(chave_m, valor_m)
    resultado.registrar_metrica("datasets_auditados", len(dfs))
    resultado.registrar_metrica("erros_bloqueantes", len(erros))
    resultado.registrar_metrica("alertas_nao_bloqueantes", len(avisos))

    for av in avisos:
        resultado.registrar_alerta(av)
        logger.warning("%s", av)
    for err in erros:
        resultado.registrar_erro(err)
        logger.error("%s", err)

    if erros:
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
        resultado.mensagem = (
            f"Auditoria ({etapa_nome} | Família {familia}) concluída sem falhas!"
        )
        logger.info("%s", resultado.mensagem)

    return resultado


def validar_repositorio(
    diretorio_dados: str = "dados",
    familia: str = "all",
    pos_enriquecimento: bool = False,
) -> None:
    """Wrapper de compatibilidade legado que encerra o processo conforme ``ResultadoEtapa``."""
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