"""Exporta fila de revisão humana e consolida decisões da Família 02."""

from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

from base import (
    ARQUIVO_IDENTIFICACAO_UNICA_PADRAO,
    ARQUIVO_TRIAGEM_DECISAO_PADRAO,
    CONFIG,
    DIRETORIO_RAIZ,
    PASTA_LOGS,
    CodigoRetorno,
    ConfigGlobal,
    ResultadoEtapa,
    executar_cli_etapa,
    limpar_texto_bibliografico,
    obter_esquema_datapackage,
    obter_logger,
    registrar_separador_etapa,
    resolver_recurso_datapackage,
    salvar_csv_atomico,
    salvar_texto_atomico,
)

STATUS_VALIDOS: frozenset[str] = frozenset(
    {"Aprovado", "Excluído", "Duplicado", "Pendente"}
)
DECISOES_HUMANAS_FINAIS: frozenset[str] = frozenset({"Aprovado", "Excluído"})
COLUNAS_FILA_HUMANA: tuple[str, ...] = (
    "id_ref",
    "ano",
    "veiculo_publicacao",
    "doi_ou_url",
    "titulo",
    "resumo",
    "status_triagem",
    "codigo_criterio",
    "motivo_triagem",
    "observacao",
)


def _resolver_caminho(valor: str | Path | None, padrao: Path) -> Path:
    """Resolve caminho relativo a DIRETORIO_RAIZ em tempo de execução."""
    if valor is None:
        return padrao
    caminho = Path(valor)
    return caminho if caminho.is_absolute() else DIRETORIO_RAIZ / caminho


def _carregar_catalogo_criterios(
    caminho_criterios: Path,
) -> tuple[set[str], dict[str, str]]:
    """Carrega códigos válidos e seus tipos (Inclusão/Exclusão/Em análise)."""
    if not caminho_criterios.exists():
        return {"N/A"}, {"N/A": "Em análise"}

    df_crit = pd.read_csv(caminho_criterios, encoding="utf-8", dtype=str).fillna("")
    if "codigo_criterio" not in df_crit.columns:
        return {"N/A"}, {"N/A": "Em análise"}

    codigos: set[str] = {"N/A"}
    tipos: dict[str, str] = {"N/A": "Em análise"}
    for _, row in df_crit.iterrows():
        codigo = str(row.get("codigo_criterio", "")).strip()
        if not codigo:
            continue
        codigos.add(codigo)
        tipos[codigo] = str(row.get("tipo", "")).strip()
    return codigos, tipos


def exportar_fila_revisao(
    caminho_triagem: Path,
    caminho_unica: Path,
    caminho_fila: Path,
) -> int:
    """Exporta registros Pendente enriquecidos com metadados de 01_identificacao_unica."""
    df_triagem = pd.read_csv(caminho_triagem, encoding="utf-8", dtype=str).fillna("")
    pendentes = df_triagem[df_triagem["status_triagem"] == "Pendente"].copy()

    if caminho_unica.exists():
        df_unica = pd.read_csv(caminho_unica, encoding="utf-8", dtype=str).fillna("")
        cols_contexto = [
            c
            for c in ("id_ref", "ano", "veiculo_publicacao", "doi_ou_url", "resumo")
            if c in df_unica.columns
        ]
        if "id_ref" in cols_contexto:
            pendentes = pendentes.drop(
                columns=[c for c in cols_contexto if c != "id_ref" and c in pendentes.columns]
            ).merge(
                df_unica[cols_contexto].drop_duplicates(subset=["id_ref"]),
                on="id_ref",
                how="left",
            )

    for col in COLUNAS_FILA_HUMANA:
        if col not in pendentes.columns:
            pendentes[col] = ""

    df_fila = pendentes[list(COLUNAS_FILA_HUMANA)].fillna("")
    salvar_csv_atomico(df_fila, caminho_fila, criar_backup=False)
    return int(len(df_fila))


def _validar_linha_revisada(
    row: pd.Series,
    codigos_validos: set[str],
    tipos_criterio: dict[str, str],
    alertas: list[str],
) -> dict[str, str]:
    """Valida status e código de critério de uma decisão humana."""
    id_ref = str(row.get("id_ref", "")).strip()
    titulo = limpar_texto_bibliografico(str(row.get("titulo", ""))).strip()
    status = str(row.get("status_triagem", "Pendente")).strip()
    codigo = str(row.get("codigo_criterio", "N/A")).strip() or "N/A"
    motivo = limpar_texto_bibliografico(str(row.get("motivo_triagem", ""))).strip()
    observacao = limpar_texto_bibliografico(str(row.get("observacao", ""))).strip()

    if status not in STATUS_VALIDOS:
        alertas.append(f"{id_ref}: status inválido '{status}' -> Pendente")
        status = "Pendente"

    if codigo not in codigos_validos:
        alertas.append(f"{id_ref}: código '{codigo}' ausente em 00_criterios -> N/A")
        codigo = "N/A"

    tipo_crit = tipos_criterio.get(codigo, "")
    if status == "Aprovado" and tipo_crit == "Exclusão":
        alertas.append(f"{id_ref}: Aprovado com critério de Exclusão ({codigo})")
    elif status == "Excluído" and tipo_crit == "Inclusão":
        alertas.append(f"{id_ref}: Excluído com critério de Inclusão ({codigo})")

    return {
        "id_ref": id_ref,
        "titulo": titulo,
        "status_triagem": status,
        "codigo_criterio": codigo,
        "motivo_triagem": motivo,
        "observacao": observacao,
    }


def _gerar_relatorio_consolidacao(
    df_final: pd.DataFrame,
    total_revisados: int,
    alertas: list[str],
    caminho_saida: Path,
) -> str:
    """Gera relatório Markdown de auditoria da consolidação da Família 02."""
    contagens = df_final["status_triagem"].value_counts().to_dict()
    linhas = [
        "# Relatório de Consolidação — Família 02",
        "",
        f"- **Saída consolidada:** `{caminho_saida}`",
        f"- **Total de registros:** {len(df_final)}",
        f"- **Decisões humanas aplicadas:** {total_revisados}",
        f"- **Alertas de integridade:** {len(alertas)}",
        "",
        "| Status | Quantidade |",
        "| :--- | ---: |",
    ]
    for status in ("Aprovado", "Excluído", "Duplicado", "Pendente"):
        linhas.append(f"| {status} | {contagens.get(status, 0)} |")

    if alertas:
        linhas.extend(["", "## Alertas", ""])
        linhas.extend(f"- {alerta}" for alerta in alertas[:50])

    linhas.append("")
    return "\n".join(linhas)


def executar(
    config: ConfigGlobal | None = None,
    dry_run: bool = False,
    *,
    triagem_base: str | Path | None = None,
    revisao_humana: str | Path | None = None,
    identificacao_unica: str | Path | None = None,
    criterios: str | Path | None = None,
    fila_saida: str | Path | None = None,
    relatorio_md: str | Path | None = None,
    apenas_exportar_fila: bool = False,
) -> ResultadoEtapa:
    """Exporta fila de revisão humana ou consolida decisões revisadas."""
    _ = config or CONFIG
    logger = obter_logger("consolidar_triagem_02", familia="02")
    registrar_separador_etapa(logger, "Família 02 — Fila e Consolidação", dry_run)

    caminho_triagem = _resolver_caminho(
        triagem_base,
        resolver_recurso_datapackage(
            "02_triagem_decisao",
            fallback=ARQUIVO_TRIAGEM_DECISAO_PADRAO,
        ),
    )
    caminho_unica = _resolver_caminho(
        identificacao_unica,
        resolver_recurso_datapackage(
            "01_identificacao_unica",
            fallback=ARQUIVO_IDENTIFICACAO_UNICA_PADRAO,
        ),
    )
    caminho_criterios = _resolver_caminho(
        criterios, DIRETORIO_RAIZ / "dados" / "00_criterios_inclusao_exclusao.csv"
    )
    caminho_fila = _resolver_caminho(
        fila_saida, PASTA_LOGS / "fila_triagem_02_humana.csv"
    )
    caminho_relatorio = _resolver_caminho(
        relatorio_md, PASTA_LOGS / "relatorio_consolidacao_02.md"
    )

    resultado = ResultadoEtapa(
        etapa="consolidar_triagem_02",
        familia="02",
        codigo_retorno=CodigoRetorno.SUCESSO,
        mensagem="Operação da Família 02 concluída.",
        dry_run=dry_run,
    )

    if not caminho_triagem.exists():
        resultado.registrar_erro(f"Base de triagem ausente: {caminho_triagem}")
        return resultado

    if apenas_exportar_fila:
        if dry_run:
            return resultado
        qtd_fila = exportar_fila_revisao(caminho_triagem, caminho_unica, caminho_fila)
        resultado.registrar_metrica("fila_pendentes", qtd_fila)
        resultado.registrar_artefato(caminho_fila)
        return resultado

    if revisao_humana is None:
        resultado.registrar_erro("Informe --revisao-humana para consolidar decisões.")
        return resultado

    caminho_revisao = _resolver_caminho(revisao_humana, caminho_fila)
    if not caminho_revisao.exists():
        resultado.registrar_erro(f"Planilha de revisão ausente: {caminho_revisao}")
        return resultado

    df_base = pd.read_csv(caminho_triagem, encoding="utf-8", dtype=str).fillna("")
    df_rev = pd.read_csv(caminho_revisao, encoding="utf-8", dtype=str).fillna("")

    codigos_validos, tipos_criterio = _carregar_catalogo_criterios(caminho_criterios)
    alertas: list[str] = []

    mapa_base = {
        str(row["id_ref"]).strip(): dict(row)
        for _, row in df_base.iterrows()
        if str(row.get("id_ref", "")).strip()
    }

    aplicadas = 0
    for _, row in df_rev.iterrows():
        validada = _validar_linha_revisada(row, codigos_validos, tipos_criterio, alertas)
        id_ref = validada["id_ref"]
        if not id_ref:
            continue
        if validada["status_triagem"] in DECISOES_HUMANAS_FINAIS or id_ref not in mapa_base:
            atual = mapa_base.get(id_ref, {})
            if not validada["titulo"]:
                validada["titulo"] = str(atual.get("titulo", ""))
            mapa_base[id_ref] = validada
            aplicadas += 1

    df_final = pd.DataFrame(list(mapa_base.values())).fillna("")
    schema_dp = obter_esquema_datapackage("02_triagem_decisao")
    if schema_dp:
        cols = [c for c in schema_dp if c in df_final.columns]
        df_final = df_final[cols]

    for alerta in alertas:
        resultado.registrar_alerta(alerta)
    resultado.registrar_metrica("decisoes_humanas_aplicadas", aplicadas)
    resultado.registrar_metrica("total_registros", int(len(df_final)))

    if dry_run:
        return resultado

    salvar_csv_atomico(df_final, caminho_triagem, criar_backup=True)
    relatorio = _gerar_relatorio_consolidacao(
        df_final, aplicadas, alertas, caminho_relatorio
    )
    salvar_texto_atomico(relatorio, caminho_relatorio)
    resultado.registrar_artefato(caminho_triagem)
    resultado.registrar_artefato(caminho_relatorio)
    return resultado


def main() -> None:
    """Entrada CLI compatível com o protocolo do pipeline."""
    parser = argparse.ArgumentParser(
        description="Exporta fila humana ou consolida decisões da Família 02."
    )
    parser.add_argument("--triagem-base", type=str, default=None)
    parser.add_argument("--revisao-humana", type=str, default=None)
    parser.add_argument("--identificacao-unica", type=str, default=None)
    parser.add_argument("--criterios", type=str, default=None)
    parser.add_argument("--fila-saida", type=str, default=None)
    parser.add_argument("--relatorio-md", type=str, default=None)
    parser.add_argument("--exportar-fila", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()

    executar_cli_etapa(
        lambda cfg, dry: executar(
            cfg,
            dry,
            triagem_base=args.triagem_base,
            revisao_humana=args.revisao_humana,
            identificacao_unica=args.identificacao_unica,
            criterios=args.criterios,
            fila_saida=args.fila_saida,
            relatorio_md=args.relatorio_md,
            apenas_exportar_fila=args.exportar_fila,
        ),
        etapa="consolidar_triagem_02",
        familia="02",
        dry_run=args.dry_run,
        emitir_json=args.json,
    )


if __name__ == "__main__":
    main()