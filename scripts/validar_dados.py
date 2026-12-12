"""Valida a integridade referencial, estrutural e FAIR das bases da RSL.

Este módulo atua como auditor de qualidade e portão de validação incremental
(*quality gate*) do pipeline da Revisão Sistemática da Literatura (protocolo
PRISMA), verificando a conformidade das famílias de tabelas ``00`` a ``04``
tanto antes quanto após as etapas de enriquecimento e sincronização.

As verificações executadas abrangem:
    - Conformidade com o contrato FAIR declarado em ``datapackage.json``
      (existência dos recursos e correspondência exata de colunas).
    - Unicidade e preenchimento de chaves primárias e estrangeiras nas
      famílias ``00`` (critérios, bases e strings de busca), ``01``
      (identificação bruta, deduplicação e derivados), ``02`` (triagem),
      ``03`` (elegibilidade temática) e ``04`` (corpus final).
    - Consistência da partição de deduplicação (``01_identificacao_unica`` +
      ``01_deduplicacao_log`` == ``01_identificacao_bruta``) e bloqueio de
      vazamento de duplicatas para a triagem.
    - Qualidade textual e padronização de formatos (ausência de *mojibake*,
      tags HTML/JATS residuais, anos decimais não normalizados e DOIs fora
      do formato ``https://doi.org/10.xxxx/...``).
    - Completude dos campos de elegibilidade temática (``03``) e extração
      final (``04``).

Entradas:
    - ``datapackage.json`` (opcional): Contrato de esquemas Frictionless Data.
    - ``dados/00_*.csv`` até ``dados/04_*.csv``: Tabelas CSV do escopo
      cumulativo selecionado via ``--familia``.

Saídas:
    - ``logs/relatorio_validacao.md``: Relatório técnico de auditoria
      gravado atomicamente em Markdown.
    - Código de saída do processo: ``0`` quando aprovado ou ``1`` quando há
      erros críticos bloqueantes.
"""

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import sys

import pandas as pd

DIRETORIO_RAIZ: Path = Path(__file__).resolve().parent.parent
ARQUIVO_LOG: Path = DIRETORIO_RAIZ / "logs" / "relatorio_validacao.md"

PADRAO_MOJIBAKE: re.Pattern[str] = re.compile(
    r"(?:Ã[§£¡©ª­³´º¼]|â€[œ”™–—]|�)"
)
PADRAO_TAG_HTML: re.Pattern[str] = re.compile(
    r"<(?:jats:|p |div |span |i |b |em |strong |sup |sub )[^>]*>",
    re.IGNORECASE,
)
PADRAO_DOI_CRU: re.Pattern[str] = re.compile(
    r"^(?:doi:\s*|https?://(?:dx\.)?doi\.org/)?10\.\d{4,9}/",
    re.IGNORECASE,
)

ORDEM_FAMILIAS: tuple[str, ...] = ("00", "01", "02", "03", "04")


def familias_ativas(familia_alvo: str) -> set[str]:
    """Retorna o conjunto cumulativo de famílias a validar até a família alvo.

    Args:
        familia_alvo: Código da família limite (``"00"`` a ``"04"``) ou
            ``"all"`` para incluir todas as famílias.

    Returns:
        Conjunto de prefixos numéricos de dois dígitos pertencentes ao
        escopo cumulativo da auditoria.
    """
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
) -> None:
    """Grava atomicamente o relatório de auditoria em ``logs/relatorio_validacao.md``.

    Consolida o inventário de datasets auditados, as métricas quantitativas
    do fluxo PRISMA, a distribuição por origem de aquisição e a listagem de
    erros críticos e avisos de atenção.

    Args:
        etapa: Rótulo da etapa avaliada (``"Portão de Entrada"`` ou
            ``"Pós-Enriquecimento"``).
        familia_alvo: Escopo de família informado na execução.
        resumo_arquivos: Lista de tuplas ``(arquivo, registros, colunas,
            situacao)``.
        metricas_prisma: Dicionário com os totais contabilizados em cada
            etapa PRISMA.
        contagem_origens: Distribuição de registros brutos por origem
            (``Manual``, ``Online``, ``Arquivo Fonte``).
        erros: Lista de mensagens de erros críticos bloqueantes.
        avisos: Lista de mensagens de avisos não bloqueantes.
    """
    ARQUIVO_LOG.parent.mkdir(parents=True, exist_ok=True)
    agora = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    status_geral = "APROVADO" if not erros else "REPROVADO"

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

    tmp_path = ARQUIVO_LOG.with_suffix(f"{ARQUIVO_LOG.suffix}.tmp")
    tmp_path.write_text("".join(linhas), encoding="utf-8")
    os.replace(tmp_path, ARQUIVO_LOG)
    print(f"[LOG] Relatório salvo em: {ARQUIVO_LOG}")


def _prefixo_pertence_escopo(nome_arquivo: str, escopo: set[str]) -> bool:
    """Verifica se o prefixo numérico de um arquivo CSV pertence ao escopo.

    Args:
        nome_arquivo: Nome base do arquivo CSV (ex.: ``"01_identificacao_bruta.csv"``).
        escopo: Conjunto de códigos de família ativos.

    Returns:
        ``True`` caso o prefixo do arquivo esteja em ``escopo`` ou o arquivo
        não possua prefixo numérico de dois dígitos.
    """
    m = re.match(r"^(\d{2})_", nome_arquivo)
    if not m:
        return True
    return m.group(1) in escopo


def validar_datapackage(
    base_dir: Path,
    escopo: set[str],
    pos_enriquecimento: bool,
    erros: list[str],
    avisos: list[str],
) -> None:
    """Valida o contrato FAIR do ``datapackage.json`` para o escopo ativo.

    Verifica a sintaxe JSON, a existência física dos recursos declarados, a
    correspondência exata entre os campos definidos nos esquemas e os
    cabeçalhos dos CSVs, além de apontar CSVs não catalogados em ``dados/``.

    Args:
        base_dir: Diretório contendo os arquivos CSV de dados.
        escopo: Conjunto de famílias ativas na auditoria.
        pos_enriquecimento: Indica se a execução ocorre após o enriquecimento
            e normalização completa dos derivados.
        erros: Lista mutável acumuladora de erros críticos.
        avisos: Lista mutável acumuladora de avisos de atenção.
    """
    caminho_dp = DIRETORIO_RAIZ / "datapackage.json"
    if not caminho_dp.exists():
        avisos.append(
            "[AVISO] Arquivo `datapackage.json` não encontrado na raiz para validação FAIR."
        )
        return

    try:
        dp = json.loads(caminho_dp.read_text(encoding="utf-8"))
    except Exception as e:
        erros.append(
            f"[ERRO] `datapackage.json` possui sintaxe JSON inválida: {e}"
        )
        return

    recursos = dp.get("resources", [])
    if not recursos:
        erros.append(
            "[ERRO] `datapackage.json` não possui recursos definidos em `resources`."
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
        arq_csv = DIRETORIO_RAIZ / rel_path
        nome_arq = arq_csv.name

        if not _prefixo_pertence_escopo(nome_arq, escopo):
            continue

        if not arq_csv.exists():
            if (
                nome_arq in derivados_pos_enriquecimento
                and not pos_enriquecimento
            ):
                avisos.append(
                    f"[AVISO] Recurso derivado `{rel_path}` ainda não gerado (etapa pré-enriquecimento)."
                )
            else:
                erros.append(
                    f"[ERRO] Recurso declarado em `datapackage.json` não existe: `{rel_path}`"
                )
            continue

        campos_dp = [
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
            # Antes do enriquecimento/extração de resumos, os derivados da Família 01 ainda podem ter colunas antigas
            if (
                nome_arq in derivados_pos_enriquecimento
                and not pos_enriquecimento
            ):
                avisos.append(f"[AVISO] (Pré-enriquecimento) {msg}")
            else:
                erros.append(f"[ERRO] {msg}")

    for csv_real in sorted(base_dir.glob("*.csv")):
        if not _prefixo_pertence_escopo(csv_real.name, escopo):
            continue
        if csv_real.name.startswith("resumo_"):
            continue
        rel_real = f"dados/{csv_real.name}"
        if rel_real not in caminhos_declarados:
            avisos.append(
                f"[AVISO] CSV `{rel_real}` existe em `dados/`, mas não está catalogado no `datapackage.json`."
            )


def validar_familia_00(
    df_00_criterios: pd.DataFrame,
    df_00_bases: pd.DataFrame,
    df_00_strings: pd.DataFrame,
    erros: list[str],
) -> tuple[set[str], set[str], set[str]]:
    """Valida chaves primárias e domínios das tabelas de domínio da Família 00.

    Args:
        df_00_criterios: DataFrame de ``00_criterios_inclusao_exclusao.csv``.
        df_00_bases: DataFrame de ``00_base_busca.csv``.
        df_00_strings: DataFrame de ``00_string_busca.csv``.
        erros: Lista mutável acumuladora de erros críticos.

    Returns:
        Tupla ``(codigos_validos, bases_validas, strings_validas)`` contendo
        os conjuntos de chaves primárias válidas para validação referencial.
    """
    # 00a: Critérios
    if "codigo_criterio" not in df_00_criterios.columns:
        erros.append(
            "[ERRO] Coluna `codigo_criterio` ausente em `00_criterios_inclusao_exclusao.csv`."
        )
        codigos_validos: set[str] = set()
    else:
        vazios_idx = df_00_criterios[
            df_00_criterios["codigo_criterio"] == ""
        ].index.tolist()
        if vazios_idx:
            linhas_vazias = [i + 2 for i in vazios_idx]
            erros.append(
                f"[ERRO] Registros com `codigo_criterio` vazio em `00_criterios_inclusao_exclusao.csv` (linhas: {linhas_vazias})."
            )
        if df_00_criterios["codigo_criterio"].duplicated().any():
            dups = df_00_criterios[
                df_00_criterios["codigo_criterio"].duplicated()
            ]["codigo_criterio"].tolist()
            erros.append(
                f"[ERRO] Chaves `codigo_criterio` duplicadas em `00_criterios_inclusao_exclusao.csv`: {dups}"
            )
        codigos_validos = set(df_00_criterios["codigo_criterio"]) - {""}

    # 00b: Bases de Busca
    if "base_busca" not in df_00_bases.columns:
        erros.append("[ERRO] Coluna `base_busca` ausente em `00_base_busca.csv`.")
        bases_validas: set[str] = set()
    else:
        if (df_00_bases["base_busca"] == "").any():
            erros.append(
                "[ERRO] Registros com `base_busca` vazio em `00_base_busca.csv`."
            )
        if df_00_bases["base_busca"].duplicated().any():
            dups = df_00_bases[df_00_bases["base_busca"].duplicated()][
                "base_busca"
            ].tolist()
            erros.append(
                f"[ERRO] Chaves `base_busca` duplicadas em `00_base_busca.csv`: {dups}"
            )
        bases_validas = set(df_00_bases["base_busca"]) - {""}

        for col_bool in ("acesso_restrito", "ativa"):
            if col_bool in df_00_bases.columns:
                invalidos = df_00_bases[
                    ~df_00_bases[col_bool].isin(["Sim", "Não"])
                ]["base_busca"].tolist()
                if invalidos:
                    erros.append(
                        f"[ERRO] Valor inválido em `{col_bool}` (esperado 'Sim' ou 'Não') em `00_base_busca.csv`: {invalidos}"
                    )

    # 00c: Strings de Busca
    if "string_busca" not in df_00_strings.columns:
        erros.append(
            "[ERRO] Coluna `string_busca` ausente em `00_string_busca.csv`."
        )
        strings_validas: set[str] = set()
    else:
        if (df_00_strings["string_busca"] == "").any():
            erros.append(
                "[ERRO] Registros com `string_busca` vazio em `00_string_busca.csv`."
            )
        if df_00_strings["string_busca"].duplicated().any():
            dups = df_00_strings[df_00_strings["string_busca"].duplicated()][
                "string_busca"
            ].tolist()
            erros.append(
                f"[ERRO] Chaves `string_busca` duplicadas em `00_string_busca.csv`: {dups}"
            )
        strings_validas = set(df_00_strings["string_busca"]) - {""}

        if "expressao_booleana" in df_00_strings.columns:
            vazias = df_00_strings[
                df_00_strings["expressao_booleana"].str.strip() == ""
            ]["string_busca"].tolist()
            if vazias:
                erros.append(
                    f"[ERRO] `expressao_booleana` vazia em `00_string_busca.csv` para: {vazias}"
                )

        if "idioma" in df_00_strings.columns:
            idiomas_ok = {"Português", "Inglês", "Espanhol", "Multilíngue"}
            invalidos_id = df_00_strings[
                ~df_00_strings["idioma"].isin(idiomas_ok)
            ]["string_busca"].tolist()
            if invalidos_id:
                erros.append(
                    f"[ERRO] Valor inválido em `idioma` em `00_string_busca.csv`: {invalidos_id}"
                )

        if "ativa" in df_00_strings.columns:
            invalidos_at = df_00_strings[
                ~df_00_strings["ativa"].isin(["Sim", "Não"])
            ]["string_busca"].tolist()
            if invalidos_at:
                erros.append(
                    f"[ERRO] Valor inválido em `ativa` em `00_string_busca.csv`: {invalidos_at}"
                )

    return codigos_validos, bases_validas, strings_validas


def validar_regras_identificacao_bruta(
    df_01: pd.DataFrame,
    bases_validas: set[str],
    strings_validas: set[str],
    pos_enriquecimento: bool,
    erros: list[str],
    avisos: list[str],
) -> dict[str, int]:
    """Valida regras de domínio, chaves estrangeiras e encoding de ``01_identificacao_bruta.csv``.

    Args:
        df_01: DataFrame da tabela ``01_identificacao_bruta.csv``.
        bases_validas: Conjunto de chaves válidas de ``00_base_busca.csv``.
        strings_validas: Conjunto de chaves válidas de ``00_string_busca.csv``.
        pos_enriquecimento: Indica se anos decimais devem ser tratados como
            erro bloqueante.
        erros: Lista mutável acumuladora de erros críticos.
        avisos: Lista mutável acumuladora de avisos de atenção.

    Returns:
        Dicionário contabilizando os registros por ``origem_dados``
        (``"Manual"``, ``"Online"`` e ``"Arquivo Fonte"``).
    """
    contagem_origens: dict[str, int] = {
        "Manual": 0,
        "Online": 0,
        "Arquivo Fonte": 0,
    }
    ids_mojibake: list[str] = []
    ids_ano_float: list[str] = []
    bases_orfas: set[str] = set()
    strings_orfas: set[str] = set()

    for idx, row in df_01.iterrows():
        linha_num = int(idx) + 2
        id_ref = row.get("id_ref", "").strip()

        if not re.match(r"^REF[0-9]{3,}$", id_ref):
            erros.append(
                f"[ERRO] Linha {linha_num} de `01_identificacao_bruta.csv`: `id_ref` inválido (`{id_ref}`)."
            )

        base_busca = row.get("base_busca", "").strip()
        if not base_busca:
            erros.append(
                f"[ERRO] Registro `{id_ref}` (linha {linha_num}): campo obrigatório `base_busca` vazio."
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
                f"[ERRO] Registro `{id_ref}` (linha {linha_num}): campo obrigatório `titulo` vazio."
            )

        texto_inspecao = (
            f"{titulo} {row.get('autores', '')} {row.get('resumo', '')}"
        )
        if PADRAO_MOJIBAKE.search(texto_inspecao):
            ids_mojibake.append(id_ref)

        ano = row.get("ano", "").strip()
        if ano:
            if re.match(r"^[0-9]{4}\.0+$", ano):
                # Antes da normalização (normalizar_csv.py), pandas exporta anos com NaN como float (ex: 2026.0)
                if pos_enriquecimento:
                    erros.append(
                        f"[ERRO] Registro `{id_ref}` (linha {linha_num}): formato de `ano` inválido (`{ano}`)."
                    )
                else:
                    ids_ano_float.append(id_ref)
            elif not re.match(r"^([0-9]{4}|XXXX)$", ano):
                erros.append(
                    f"[ERRO] Registro `{id_ref}` (linha {linha_num}): formato de `ano` inválido (`{ano}`)."
                )

        origem = row.get("origem_dados", "").strip()
        if origem.lower() == "manual":
            contagem_origens["Manual"] += 1
        elif origem.lower() == "online":
            contagem_origens["Online"] += 1
        elif origem.lower() == "arquivo fonte":
            contagem_origens["Arquivo Fonte"] += 1
        else:
            erros.append(
                f"[ERRO] Registro `{id_ref}` (linha {linha_num}): `origem_dados` inválido (`{origem}`). "
                "Valores aceitos: Manual, Online ou Arquivo Fonte."
            )

    if ids_ano_float:
        avisos.append(
            f"[AVISO] {len(ids_ano_float)} registro(s) com `ano` em formato decimal (ex: `2026.0`) serão convertidos para inteiro na etapa de normalização."
        )

    if bases_orfas:
        erros.append(
            f"[ERRO] Violação de chave estrangeira (`01_identificacao_bruta.base_busca` -> `00_base_busca.base_busca`): "
            f"valores não cadastrados={sorted(bases_orfas)}"
        )

    if strings_orfas:
        erros.append(
            f"[ERRO] Violação de chave estrangeira (`01_identificacao_bruta.string_busca` -> `00_string_busca.string_busca`): "
            f"valores não cadastrados={sorted(strings_orfas)}"
        )

    if ids_mojibake:
        avisos.append(
            f"[AVISO] Possível erro de codificação (mojibake) detectado em `01_identificacao_bruta.csv`: {ids_mojibake[:15]}"
        )

    return contagem_origens


def auditar_qualidade_textual_derivados(
    dfs: dict[str, pd.DataFrame],
    pos_enriquecimento: bool,
    erros: list[str],
    avisos: list[str],
) -> None:
    """Audita resíduos de HTML/JATS, mojibake, ano e DOI nos derivados da Família 01.

    Args:
        dfs: Dicionário de DataFrames carregados na validação.
        pos_enriquecimento: Indica se formatos de ano inválidos devem gerar
            erro crítico.
        erros: Lista mutável acumuladora de erros críticos.
        avisos: Lista mutável acumuladora de avisos de atenção.
    """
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
        ids_ano_invalido: list[str] = []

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
            if PADRAO_TAG_HTML.search(bloco):
                ids_html.append(id_ref)
            if PADRAO_MOJIBAKE.search(bloco):
                ids_moji.append(id_ref)

            ano = str(row.get("ano", "")).strip()
            if ano and not re.match(r"^([0-9]{4}|XXXX)$", ano):
                ids_ano_invalido.append(f"{id_ref}({ano})")

            doi_val = str(row.get("doi_ou_url", row.get("doi", ""))).strip()
            if (
                doi_val
                and PADRAO_DOI_CRU.match(doi_val)
                and not doi_val.startswith("https://doi.org/10.")
            ):
                ids_doi_nao_canonico.append(id_ref)

        if ids_ano_invalido and pos_enriquecimento:
            erros.append(
                f"[ERRO] Formato de `ano` inválido em `{nome_arq}` após normalização: {ids_ano_invalido[:15]}"
            )
        if ids_html:
            avisos.append(
                f"[AVISO] Tags HTML/JATS residuais detectadas em `{nome_arq}`: {ids_html[:15]}"
            )
        if ids_moji:
            avisos.append(
                f"[AVISO] Mojibake residual detectado em `{nome_arq}`: {ids_moji[:15]}"
            )
        if ids_doi_nao_canonico:
            avisos.append(
                f"[AVISO] DOIs fora do padrão canonicalizado `https://doi.org/10.xxxx/...` em `{nome_arq}`: {ids_doi_nao_canonico[:15]}"
            )


def validar_regras_elegibilidade_e_corpus(
    df_03: pd.DataFrame | None,
    df_04: pd.DataFrame | None,
    avisos: list[str],
) -> None:
    """Verifica preenchimento de campos críticos nas famílias 03 e 04.

    Args:
        df_03: DataFrame de ``03_elegibilidade_eixos_tematicos.csv`` ou ``None``.
        df_04: DataFrame de ``04_corpus_final_extracao.csv`` ou ``None``.
        avisos: Lista mutável acumuladora de avisos de atenção.
    """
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
                    f"[AVISO] Registros em `03_elegibilidade_eixos_tematicos.csv` com `{col}` vazio: {vazios[:15]}"
                )

    if df_04 is not None and not df_04.empty:
        for col in df_04.columns:
            if col == "id_ref":
                continue
            vazios = df_04[df_04[col].str.strip() == ""]["id_ref"].tolist()
            if vazios:
                avisos.append(
                    f"[AVISO] Campo `{col}` vazio em `04_corpus_final_extracao.csv` para: {vazios[:15]}"
                )


def validar_repositorio(
    diretorio_dados: str = "dados",
    familia: str = "all",
    pos_enriquecimento: bool = False,
) -> None:
    """Orquestra a auditoria completa de integridade do repositório PRISMA.

    Carrega os datasets dentro do escopo cumulativo selecionado, executa as
    regras de validação estrutural, referencial e textual de cada família,
    grava o relatório em ``logs/relatorio_validacao.md`` e encerra o
    processo com código ``1`` caso existam erros bloqueantes.

    Args:
        diretorio_dados: Nome do subdiretório relativo à raiz onde residem os
            arquivos CSV (padrão: ``"dados"``).
        familia: Família limite a validar (``"00"`` a ``"04"`` ou ``"all"``).
        pos_enriquecimento: Quando ``True``, exige a presença e conformidade
            estrita de todos os artefatos derivados do enriquecimento.

    Raises:
        SystemExit: Encerra com código ``1`` se arquivos obrigatórios
            estiverem ausentes ou se forem detectados erros bloqueantes.
    """
    base_dir = DIRETORIO_RAIZ / diretorio_dados
    escopo = familias_ativas(familia)
    etapa_nome = (
        "Pós-Enriquecimento" if pos_enriquecimento else "Portão de Entrada"
    )

    # Mapeamento de arquivos obrigatórios por família
    catalogo_obrigatorios: dict[str, tuple[str, Path]] = {
        "criterios": ("00", base_dir / "00_criterios_inclusao_exclusao.csv"),
        "bases": ("00", base_dir / "00_base_busca.csv"),
        "strings": ("00", base_dir / "00_string_busca.csv"),
        "identificacao": ("01", base_dir / "01_identificacao_bruta.csv"),
        "triagem": ("02", base_dir / "02_triagem_decisao.csv"),
        "elegibilidade": (
            "03",
            base_dir / "03_elegibilidade_eixos_tematicos.csv",
        ),
        "corpus": ("04", base_dir / "04_corpus_final_extracao.csv"),
    }

    arquivos_obrigatorios = {
        nome: caminho
        for nome, (fam, caminho) in catalogo_obrigatorios.items()
        if fam in escopo
    }

    arquivos_derivados_01 = {
        "unica": base_dir / "01_identificacao_unica.csv",
        "dedup_log": base_dir / "01_deduplicacao_log.csv",
        "enriquecido": base_dir / "01_identificacao_bruta_enriquecido.csv",
        "completa": base_dir / "01_identificacao_completa.csv",
    }

    erros: list[str] = []
    avisos: list[str] = []
    dfs: dict[str, pd.DataFrame] = {}
    resumo_arquivos: list[tuple[str, int, int, str]] = []

    # 1. Validar contrato datapackage.json apenas para o escopo ativo
    validar_datapackage(base_dir, escopo, pos_enriquecimento, erros, avisos)

    # 2. Carregar arquivos obrigatórios do escopo ativo
    for nome, caminho in arquivos_obrigatorios.items():
        if not caminho.exists():
            erros.append(
                f"[ERRO] Arquivo obrigatório ausente: `{caminho.name}`"
            )
            resumo_arquivos.append((caminho.name, 0, 0, "Ausente (Erro)"))
            continue
        try:
            df = pd.read_csv(
                caminho, sep=",", encoding="utf-8", dtype=str
            ).fillna("")
            df.columns = [c.strip() for c in df.columns]
            for col_chave in (
                "id_ref",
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
            print(
                f"[OK] {caminho.name}: {len(df)} registros carregados ({len(df.columns)} colunas)."
            )
        except Exception as e:
            erros.append(
                f"[ERRO] Falha ao ler `{caminho.name}` (verifique UTF-8 e vírgulas): {e}"
            )
            resumo_arquivos.append((caminho.name, 0, 0, "Erro de leitura"))

    # 3. Carregar arquivos derivados da Família 01 (se a Família 01 estiver no escopo)
    if "01" in escopo:
        for nome, caminho in arquivos_derivados_01.items():
            if not caminho.exists():
                if pos_enriquecimento:
                    erros.append(
                        f"[ERRO] Artefato derivado esperado não foi gerado: `{caminho.name}`"
                    )
                    resumo_arquivos.append(
                        (caminho.name, 0, 0, "Não gerado (Erro)")
                    )
                else:
                    avisos.append(
                        f"[AVISO] Artefato derivado `{caminho.name}` ainda não existe (será gerado pelo pipeline)."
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
                print(
                    f"[OK] {caminho.name}: {len(df_der)} registros carregados ({len(df_der.columns)} colunas)."
                )
            except Exception as e:
                erros.append(f"[ERRO] Falha ao ler `{caminho.name}`: {e}")
                resumo_arquivos.append((caminho.name, 0, 0, "Erro de leitura"))

    if len(set(arquivos_obrigatorios.keys()) - set(dfs.keys())) > 0:
        gravar_relatorio(
            etapa_nome, familia, resumo_arquivos, {}, {}, erros, avisos
        )
        for err in erros:
            print(err)
        sys.exit(1)

    # 4. Validar Família 00 (sempre presente no escopo)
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
        if ("unica" in dfs) != ("dedup_log" in dfs):
            faltante = (
                "01_deduplicacao_log.csv"
                if "unica" in dfs
                else "01_identificacao_unica.csv"
            )
            erros.append(
                f"[ERRO] Pareamento de deduplicação quebrado: `{faltante}` está ausente enquanto seu par existe."
            )

        df_01 = dfs["identificacao"]
        contagem_origens = validar_regras_identificacao_bruta(
            df_01,
            bases_validas,
            strings_validas,
            pos_enriquecimento,
            erros,
            avisos,
        )

        for nome in ("identificacao", "unica", "enriquecido", "completa"):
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
                erros.append(
                    f"[ERRO] Chaves `id_ref` duplicadas em `{nome}`: {dups}"
                )

        ids_01_bruta = set(df_01["id_ref"])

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
                    f"[ERRO] IDs marcados simultaneamente como duplicado e canônico em `01_deduplicacao_log.csv`: {conflito}"
                )

            fora_da_bruta = (
                ids_duplicados_log | ids_canonicos_log
            ) - ids_01_bruta
            if fora_da_bruta:
                erros.append(
                    f"[ERRO] `01_deduplicacao_log.csv` referencia IDs inexistentes em `01_identificacao_bruta.csv`: {sorted(fora_da_bruta)}"
                )

        if "unica" in dfs and "id_ref" in dfs["unica"].columns:
            ids_base_canonica = set(dfs["unica"]["id_ref"])
            vazamento_dup = ids_base_canonica.intersection(ids_duplicados_log)
            if vazamento_dup:
                erros.append(
                    f"[ERRO] IDs duplicados vazaram para `01_identificacao_unica.csv`: {sorted(vazamento_dup)}"
                )

            if (
                "dedup_log" in dfs
                and (ids_base_canonica | ids_duplicados_log) != ids_01_bruta
            ):
                erros.append(
                    "[ERRO] Partição inconsistente: `01_identificacao_unica` + `01_deduplicacao_log` não fecham o total de `01_identificacao_bruta`."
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
                            f"[ERRO] Dessincronização entre base canônica `01` e `{arq_der}`: {sorted(diff_der)}"
                        )
                    else:
                        avisos.append(
                            f"[AVISO] {len(diff_der)} ID(s) aguardando sincronização em `{arq_der}`."
                        )

        auditar_qualidade_textual_derivados(
            dfs, pos_enriquecimento, erros, avisos
        )

        metricas_prisma.update(
            {
                "total_01_bruta": len(df_01),
                "duplicatas_pre_triagem": len(ids_duplicados_log),
                "total_01_unica": len(ids_base_canonica),
            }
        )

    # 6. Validar Família 02 (se ativa)
    if "02" in escopo:
        df_02 = dfs["triagem"]
        if "id_ref" not in df_02.columns:
            erros.append(
                "[ERRO] Coluna `id_ref` ausente em `02_triagem_decisao.csv`."
            )
        else:
            if (df_02["id_ref"] == "").any():
                erros.append(
                    "[ERRO] Registros com `id_ref` vazio em `02_triagem_decisao.csv`."
                )
            if df_02["id_ref"].duplicated().any():
                dups = df_02[df_02["id_ref"].duplicated()]["id_ref"].tolist()
                erros.append(
                    f"[ERRO] Chaves `id_ref` duplicadas em `02_triagem_decisao.csv`: {dups}"
                )

        ids_02 = set(df_02["id_ref"])

        if ids_duplicados_log and ids_02.intersection(ids_duplicados_log):
            dups_na_triagem = sorted(ids_02.intersection(ids_duplicados_log))
            erros.append(
                f"[ERRO] Registros duplicados (já removidos na deduplicação) presentes em `02_triagem_decisao.csv`: {dups_na_triagem}"
            )

        orfaos_02 = ids_02 - ids_base_canonica
        if orfaos_02:
            erros.append(
                f"[ERRO] Registros em `02_triagem_decisao` ausentes na base canônica `01`: {sorted(orfaos_02)}"
            )

        faltantes_02 = ids_base_canonica - ids_02
        if faltantes_02:
            if pos_enriquecimento:
                erros.append(
                    f"[ERRO] Registros canônicos de `01` ausentes em `02_triagem_decisao`: {sorted(faltantes_02)}"
                )
            else:
                avisos.append(
                    f"[AVISO] {len(faltantes_02)} registro(s) canônico(s) novo(s) serão adicionados como 'Pendente' em `02_triagem_decisao.csv`."
                )

        if "codigo_criterio" in df_02.columns:
            for _, row in df_02.iterrows():
                cod = row["codigo_criterio"].strip()
                st = row.get("status_triagem", "").strip()
                if st != "Pendente" and cod not in codigos_validos:
                    erros.append(
                        f"[ERRO] Critério inválido `{cod}` no registro `{row['id_ref']}` de `02_triagem_decisao.csv`."
                    )

        status_02 = (
            df_02["status_triagem"].str.strip()
            if "status_triagem" in df_02.columns
            else pd.Series(dtype=str)
        )
        metricas_prisma.update(
            {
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
        )

    # 7. Validar Família 03 (se ativa)
    if "03" in escopo:
        df_03 = dfs["elegibilidade"]
        df_02 = dfs["triagem"]
        if "id_ref" not in df_03.columns:
            erros.append(
                "[ERRO] Coluna `id_ref` ausente em `03_elegibilidade_eixos_tematicos.csv`."
            )
        else:
            if (df_03["id_ref"] == "").any():
                erros.append(
                    "[ERRO] Registros com `id_ref` vazio em `03_elegibilidade_eixos_tematicos.csv`."
                )
            if df_03["id_ref"].duplicated().any():
                dups = df_03[df_03["id_ref"].duplicated()]["id_ref"].tolist()
                erros.append(
                    f"[ERRO] Chaves `id_ref` duplicadas em `03_elegibilidade_eixos_tematicos.csv`: {dups}"
                )

        ids_03 = set(df_03["id_ref"])
        if "status_triagem" in df_02.columns:
            aprovados_02 = set(
                df_02[df_02["status_triagem"].str.strip() == "Aprovado"][
                    "id_ref"
                ]
            )
            divergencia_02_03 = aprovados_02.symmetric_difference(ids_03)
            if divergencia_02_03:
                erros.append(
                    f"[ERRO] Divergência entre 'Aprovado' em `02_triagem_decisao` ({len(aprovados_02)}) "
                    f"e registros em `03_elegibilidade` ({len(ids_03)}): {sorted(divergencia_02_03)}"
                )

        metricas_prisma["total_03"] = len(df_03)

    # 8. Validar Família 04 (se ativa)
    if "04" in escopo:
        df_04 = dfs["corpus"]
        df_03 = dfs["elegibilidade"]
        if "id_ref" not in df_04.columns:
            erros.append(
                "[ERRO] Coluna `id_ref` ausente em `04_corpus_final_extracao.csv`."
            )
        else:
            if (df_04["id_ref"] == "").any():
                erros.append(
                    "[ERRO] Registros com `id_ref` vazio em `04_corpus_final_extracao.csv`."
                )
            if df_04["id_ref"].duplicated().any():
                dups = df_04[df_04["id_ref"].duplicated()]["id_ref"].tolist()
                erros.append(
                    f"[ERRO] Chaves `id_ref` duplicadas em `04_corpus_final_extracao.csv`: {dups}"
                )

        orfaos_04 = set(df_04["id_ref"]) - set(df_03["id_ref"])
        if orfaos_04:
            erros.append(
                f"[ERRO] Registros em `04_corpus_final` ausentes em `03_elegibilidade`: {sorted(orfaos_04)}"
            )

        metricas_prisma["total_04"] = len(df_04)

    validar_regras_elegibilidade_e_corpus(
        dfs.get("elegibilidade"),
        dfs.get("corpus"),
        avisos,
    )

    gravar_relatorio(
        etapa_nome,
        familia,
        resumo_arquivos,
        metricas_prisma,
        contagem_origens,
        erros,
        avisos,
    )

    if erros:
        print("--- FALHAS ENCONTRADAS ---")
        for err in erros:
            print(err)
        sys.exit(1)
    else:
        print(
            f"[SUCESSO] Auditoria ({etapa_nome} | Família {familia}) concluída sem falhas!"
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Validador incremental de integridade dos dados PRISMA (00–04)."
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
    args = parser.parse_args()
    validar_repositorio(
        familia=args.familia, pos_enriquecimento=args.pos_enriquecimento
    )
