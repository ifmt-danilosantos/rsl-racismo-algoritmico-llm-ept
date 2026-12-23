"""Orquestrador da Família 02 (pré-triagem automática, fila humana e consolidação)."""

from __future__ import annotations

import argparse
from pathlib import Path

from base import (
    CONFIG,
    CodigoRetorno,
    ConfigGlobal,
    ResultadoEtapa,
    executar_cli_etapa,
    obter_logger,
    registrar_separador_etapa,
)
from consolidar_triagem_02 import executar as executar_consolidacao
from triar_obras_criterios import executar as executar_pre_triagem


def executar(
    config: ConfigGlobal | None = None,
    dry_run: bool = False,
    *,
    modo: str = "pre-triagem",
    revisao_humana: str | Path | None = None,
    id_revisao: str | None = None,
    pasta_dados: str | Path | None = None,
) -> ResultadoEtapa:
    """Executa o fluxo da Família 02 conforme o modo solicitado."""
    cfg = config or CONFIG
    logger = obter_logger("executar_pipeline_02", familia="02")
    registrar_separador_etapa(logger, f"Pipeline Família 02 ({modo})", dry_run)

    if modo == "pre-triagem":
        res = executar_pre_triagem(
            cfg,
            dry_run,
            id_revisao=id_revisao,
            pasta_dados=pasta_dados,
        )
        if res.sucesso and not dry_run:
            fila_res = executar_consolidacao(cfg, dry_run, apenas_exportar_fila=True)
            for artefato in fila_res.artefatos_gerados:
                res.registrar_artefato(artefato)
            for alerta in fila_res.alertas:
                res.registrar_alerta(alerta)
            for erro in fila_res.erros:
                res.registrar_erro(erro)
            if not fila_res.sucesso:
                res.mensagem = f"{res.mensagem} | Falha ao exportar fila: {fila_res.mensagem}"
        return res

    if modo == "exportar-fila":
        return executar_consolidacao(cfg, dry_run, apenas_exportar_fila=True)

    if modo == "consolidar":
        return executar_consolidacao(cfg, dry_run, revisao_humana=revisao_humana)

    return ResultadoEtapa(
        etapa="executar_pipeline_02",
        familia="02",
        codigo_retorno=CodigoRetorno.ERRO_BLOQUEANTE,
        mensagem=f"Modo inválido: {modo}",
        dry_run=dry_run,
    )


def main() -> None:
    """Entrada CLI do orquestrador da Família 02."""
    parser = argparse.ArgumentParser(description="Orquestrador da Família 02.")
    parser.add_argument(
        "--modo",
        choices=("pre-triagem", "exportar-fila", "consolidar"),
        default="pre-triagem",
    )
    parser.add_argument("--revisao-humana", type=str, default=None)
    parser.add_argument("--id-revisao", type=str, default=None)
    parser.add_argument("--pasta-dados", type=str, default=None)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()

    executar_cli_etapa(
        lambda cfg, dry: executar(
            cfg,
            dry,
            modo=args.modo,
            revisao_humana=args.revisao_humana,
            id_revisao=args.id_revisao,
            pasta_dados=args.pasta_dados,
        ),
        etapa="executar_pipeline_02",
        familia="02",
        dry_run=args.dry_run,
        emitir_json=args.json,
    )


if __name__ == "__main__":
    main()
