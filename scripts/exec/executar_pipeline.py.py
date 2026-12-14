"""Orquestrador unificado do pipeline da RSL por família de dados ou etapa isolada.

Este módulo coordena a execução sequencial ou seletiva de etapas do pipeline
de Revisão Sistemática da Literatura (RSL) agrupadas por família de dados
(`01` a `04` ou `todas`), permitindo rodar uma única etapa ou um fluxo completo
com suporte a modo de simulação (`--dry-run`), configuração alternativa e
continuidade opcional após falhas.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass, field
import importlib
from pathlib import Path
import sys
from typing import Any

_SCRIPTS_DIR = Path(__file__).resolve().parent
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

from base import CodigoRetorno, ConfigGlobal, configurar_logger

FAMILIAS_VALIDAS: tuple[str, ...] = ("01", "02", "03", "04")


@dataclass(frozen=True)
class EtapaPipeline:
    """Define uma etapa executável pertencente a uma família de dados.

    Attributes:
        chave: Identificador único da etapa no catálogo.
        modulo: Nome do módulo Python importável que expõe ``executar``.
        familia: Código da família de dados (`01` a `04`).
        descricao: Resumo funcional da etapa executada.
    """

    chave: str
    modulo: str
    familia: str
    descricao: str


@dataclass
class ResultadoOrquestracao:
    """Consolida o status final e os resultados individuais das etapas.

    Attributes:
        codigo_retorno: Código de saída consolidado da orquestração.
        resultados_etapas: Mapeamento de ``chave`` da etapa para seu retorno.
        erros: Lista de mensagens de erro registradas durante a execução.
    """

    codigo_retorno: CodigoRetorno
    resultados_etapas: dict[str, Any] = field(default_factory=dict)
    erros: list[str] = field(default_factory=list)


# Catálogo central de etapas por família; ajuste os nomes de módulo conforme cada script da RSL.
CATALOGO_ETAPAS: tuple[EtapaPipeline, ...] = (
    EtapaPipeline(
        chave="01_enriquecer_metadados",
        modulo="enriquecer_metadados",
        familia="01",
        descricao="Enriquece metadados bibliográficos da família 01.",
    ),
    EtapaPipeline(
        chave="02_processar_familia_02",
        modulo="processar_familia_02",
        familia="02",
        descricao="Processa registros da família 02.",
    ),
    EtapaPipeline(
        chave="03_processar_familia_03",
        modulo="processar_familia_03",
        familia="03",
        descricao="Processa registros da família 03.",
    ),
    EtapaPipeline(
        chave="04_consolidar_analise",
        modulo="consolidar_analise",
        familia="04",
        descricao="Consolida e analisa dados da família 04.",
    ),
)


def selecionar_etapas(
    familia: str,
    etapa: str | None = None,
) -> list[EtapaPipeline]:
    """Seleciona etapas filtradas por família (`01`..`04` ou `todas`) e etapa opcional.

    Args:
        familia: Família alvo (`01`, `02`, `03`, `04` ou `todas`).
        etapa: Chave ou nome de módulo de uma etapa específica, se aplicável.

    Returns:
        Lista ordenada de etapas a executar.

    Raises:
        ValueError: Quando a família ou a etapa informada não existe no catálogo.
    """
    normalizada = familia.strip().lower()
    if normalizada == "todas":
        selecionadas = list(CATALOGO_ETAPAS)
    elif normalizada.zfill(2) in FAMILIAS_VALIDAS:
        alvo_familia = normalizada.zfill(2)
        selecionadas = [
            item for item in CATALOGO_ETAPAS if item.familia == alvo_familia
        ]
    else:
        raise ValueError(
            f"Família inválida '{familia}'. Use 01, 02, 03, 04 ou todas."
        )

    if etapa:
        alvo_etapa = etapa.strip()
        selecionadas = [
            item
            for item in selecionadas
            if alvo_etapa in (item.chave, item.modulo)
        ]
        if not selecionadas:
            raise ValueError(
                f"Etapa '{etapa}' não encontrada para a família '{familia}'."
            )

    return selecionadas


def _executar_etapa_modulo(
    etapa: EtapaPipeline,
    config: ConfigGlobal,
    dry_run: bool,
    logger: Any,
) -> tuple[bool, Any, str | None]:
    """Importa e executa a função ``executar`` de um módulo de etapa.

    Args:
        etapa: Metadados da etapa a rodar.
        config: Instância de configuração global do pipeline.
        dry_run: Indica execução simulada sem persistir artefatos finais.
        logger: Logger estruturado do orquestrador.

    Returns:
        Tupla ``(sucesso, resultado, mensagem_erro)``.
    """
    try:
        modulo = importlib.import_module(etapa.modulo)
    except ModuleNotFoundError as exc:
        msg = f"Módulo '{etapa.modulo}' não encontrado para a etapa '{etapa.chave}': {exc}"
        logger.error(msg)
        return False, None, msg

    fn_executar = getattr(modulo, "executar", None)
    if not callable(fn_executar):
        msg = f"Módulo '{etapa.modulo}' não expõe função 'executar' chamável."
        logger.error(msg)
        return False, None, msg

    # Mantém compatibilidade com etapas que aceitam apenas `(config, dry_run=...)`.
    resultado = fn_executar(config=config, dry_run=dry_run)
    codigo = getattr(resultado, "codigo_retorno", CodigoRetorno.SUCESSO)
    if codigo != CodigoRetorno.SUCESSO:
        detalhe = getattr(resultado, "mensagem", f"código {codigo}")
        msg = f"Etapa '{etapa.chave}' retornou falha ({detalhe})."
        logger.error(msg)
        return False, resultado, msg

    return True, resultado, None


def executar_orquestracao(
    familia: str = "todas",
    etapa: str | None = None,
    config_path: Path | None = None,
    dry_run: bool = False,
    continuar_em_erro: bool = False,
) -> ResultadoOrquestracao:
    """Executa uma etapa isolada ou o fluxo completo por família.

    Args:
        familia: Família (`01`, `02`, `03`, `04` ou `todas`).
        etapa: Etapa específica opcional dentro da família selecionada.
        config_path: Caminho opcional para ``00_config_global.csv``.
        dry_run: Executa em modo simulação sem alterar artefatos finais.
        continuar_em_erro: Se ``True``, prossegue para as próximas etapas após falha.

    Returns:
        Objeto ``ResultadoOrquestracao`` com status e métricas consolidadas.
    """
    logger = configurar_logger("orquestrador_pipeline")
    try:
        etapas = selecionar_etapas(familia=familia, etapa=etapa)
    except ValueError as exc:
        logger.error(str(exc))
        return ResultadoOrquestracao(
            codigo_retorno=CodigoRetorno.ERRO_BLOQUEANTE,
            erros=[str(exc)],
        )

    caminho_cfg = config_path or (_SCRIPTS_DIR / "00_config_global.csv")
    config = ConfigGlobal(caminho_cfg)

    resumo = ResultadoOrquestracao(codigo_retorno=CodigoRetorno.SUCESSO)
    for item in etapas:
        logger.info(
            "Iniciando etapa '%s' (família=%s, dry_run=%s).",
            item.chave,
            item.familia,
            dry_run,
        )
        ok, resultado, erro = _executar_etapa_modulo(
            etapa=item,
            config=config,
            dry_run=dry_run,
            logger=logger,
        )
        resumo.resultados_etapas[item.chave] = resultado
        if not ok and erro:
            resumo.erros.append(erro)
            resumo.codigo_retorno = CodigoRetorno.ERRO_BLOQUEANTE
            if not continuar_em_erro:
                break

    return resumo


def _construir_parser() -> argparse.ArgumentParser:
    """Cria o parser de argumentos da linha de comando.

    Returns:
        Instância de ``argparse.ArgumentParser`` configurada para o CLI.
    """
    parser = argparse.ArgumentParser(
        description="Orquestrador unificado do pipeline RSL por família ou etapa."
    )
    parser.add_argument(
        "--familia",
        default="todas",
        choices=["01", "02", "03", "04", "todas"],
        help="Família de dados a executar (01, 02, 03, 04 ou todas).",
    )
    parser.add_argument(
        "--etapa",
        default=None,
        help="Executa apenas uma etapa específica (chave ou nome do módulo).",
    )
    parser.add_argument(
        "--config",
        type=Path,
        default=None,
        help="Caminho alternativo para o arquivo de configuração global.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Simula a execução sem gravar artefatos finais.",
    )
    parser.add_argument(
        "--continuar-em-erro",
        action="store_true",
        help="Continua executando etapas seguintes mesmo se uma etapa falhar.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    """Ponto de entrada CLI do orquestrador.

    Args:
        argv: Argumentos de linha de comando opcionais para testes.

    Returns:
        Código inteiro de saída do processo.
    """
    args = _construir_parser().parse_args(argv)
    resultado = executar_orquestracao(
        familia=args.familia,
        etapa=args.etapa,
        config_path=args.config,
        dry_run=args.dry_run,
        continuar_em_erro=args.continuar_em_erro,
    )
    return int(resultado.codigo_retorno.value)


if __name__ == "__main__":
    raise SystemExit(main())