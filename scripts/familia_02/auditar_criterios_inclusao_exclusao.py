"""Audita critérios do CSV contra os avaliadores padrão da Família 02."""

from __future__ import annotations

import argparse
import json
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from pathlib import Path
import sys

_SCRIPTS_DIR = Path(__file__).resolve().parents[1]
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

from base import (
    DIRETORIO_RAIZ,
    PASTA_DADOS,
    PASTA_LOGS,
    obter_logger,
    salvar_texto_atomico,
)
from familia_02.catalogo import CatalogoCriterios, carregar_criterios_protocolo_csv
from familia_02.constantes import CriterioProtocolo, TipoCriterio
from familia_02.regras_padrao import registrar_regras_padrao


@dataclass(frozen=True)
class DiagnosticoCriterio:
    """Diagnóstico de um critério do CSV frente ao catálogo padrão."""

    codigo_criterio: str
    id_revisao: str
    tipo_protocolo: str
    execucao_automatica_csv: bool
    status_uso: str
    possui_avaliador_padrao: bool
    habilitado_catalogo: bool
    tipo_esperado_catalogo: str | None
    elegivel_automatico: bool
    inconsistencia_automacao: bool
    motivo: str


def _resolver_caminho(valor: Path | None, padrao: Path) -> Path:
    if valor is None:
        return padrao
    return valor if valor.is_absolute() else DIRETORIO_RAIZ / valor


def _classificar_criterio(
    criterio: CriterioProtocolo,
    catalogo: CatalogoCriterios,
) -> DiagnosticoCriterio:
    codigo = criterio.codigo_criterio.strip().upper()
    entrada = catalogo.obter(codigo)
    possui_avaliador = entrada is not None
    habilitado = bool(entrada and entrada.habilitado)
    tipo_catalogo = entrada.metadados.tipo_esperado.value if entrada else None

    inconsistencia = criterio.execucao_automatica and (
        not possui_avaliador or not habilitado
    )
    elegivel = (
        possui_avaliador
        and habilitado
        and criterio.execucao_automatica
        and criterio.permite_decisao_automatica()
    )

    if criterio.execucao_automatica and not possui_avaliador:
        motivo = "ERRO_AUTO_SEM_AVALIADOR"
    elif criterio.execucao_automatica and not habilitado:
        motivo = "ERRO_AUTO_AVALIADOR_DESABILITADO"
    elif not possui_avaliador:
        motivo = "SEM_AVALIADOR_PADRAO"
    elif not criterio.execucao_automatica:
        motivo = "AUTO_DESABILITADO_NO_CSV"
    elif criterio.tipo == TipoCriterio.EM_ANALISE:
        motivo = "EM_ANALISE_EXIGE_REVISAO_HUMANA"
    else:
        motivo = "OK_AUTOMATICO"

    return DiagnosticoCriterio(
        codigo_criterio=codigo,
        id_revisao=criterio.id_revisao,
        tipo_protocolo=criterio.tipo.value,
        execucao_automatica_csv=criterio.execucao_automatica,
        status_uso=criterio.status_uso,
        possui_avaliador_padrao=possui_avaliador,
        habilitado_catalogo=habilitado,
        tipo_esperado_catalogo=tipo_catalogo,
        elegivel_automatico=elegivel,
        inconsistencia_automacao=inconsistencia,
        motivo=motivo,
    )


def auditar_criterios(
    caminho_criterios: Path | None = None,
    *,
    id_revisao: str = "",
    apenas_elegiveis: bool = False,
) -> dict[str, Any]:
    """Cruza critérios do CSV com avaliadores nativos de ``regras_padrao.py``."""
    arq_criterios = _resolver_caminho(
        caminho_criterios,
        PASTA_DADOS / "00_criterios_inclusao_exclusao.csv",
    )
    catalogo = CatalogoCriterios()
    codigos_padrao = registrar_regras_padrao(catalogo)

    criterios = carregar_criterios_protocolo_csv(
        arq_criterios,
        id_revisao_padrao=id_revisao,
    )
    diagnosticos = [_classificar_criterio(c, catalogo) for c in criterios]

    # Consulta prévia: apenas critérios do CSV que têm função/avaliador em regras_padrao.py.
    com_avaliador_no_csv = [
        d.codigo_criterio
        for d in diagnosticos
        if d.possui_avaliador_padrao
        and (not apenas_elegiveis or d.elegivel_automatico)
    ]
    inconsistentes = [
        d.codigo_criterio for d in diagnosticos if d.inconsistencia_automacao
    ]
    codigos_csv = {d.codigo_criterio for d in diagnosticos}

    return {
        "gerado_em_utc": datetime.now(timezone.utc).isoformat(),
        "arquivo_criterios": str(arq_criterios),
        "total_criterios_csv": len(diagnosticos),
        "criterios_csv_com_avaliador_padrao": com_avaliador_no_csv,
        "automaticos_habilitados": [
            d.codigo_criterio for d in diagnosticos if d.elegivel_automatico
        ],
        "inconsistencias_automacao": inconsistentes,
        "sem_avaliador_padrao": [
            d.codigo_criterio for d in diagnosticos if not d.possui_avaliador_padrao
        ],
        "apenas_em_regras_padrao": sorted(set(codigos_padrao) - codigos_csv),
        "criterios": [asdict(d) for d in diagnosticos],
    }


def _construir_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Audita critérios automáticos da Família 02."
    )
    parser.add_argument(
        "--criterios",
        type=Path,
        default=None,
        help="CSV de critérios (padrão: dados/00_criterios_inclusao_exclusao.csv).",
    )
    parser.add_argument(
        "--id-revisao",
        default="",
        help="ID de revisão padrão caso ausente no CSV.",
    )
    parser.add_argument(
        "--somente-com-avaliador",
        action="store_true",
        help="Imprime apenas os códigos do CSV que têm avaliador em regras_padrao.py.",
    )
    parser.add_argument(
        "--apenas-elegiveis",
        action="store_true",
        help="Com --somente-com-avaliador, restringe aos elegíveis (auto + habilitado).",
    )
    parser.add_argument(
        "--estrito",
        action="store_true",
        help="Retorna saída 1 se houver critério automático no CSV sem avaliador.",
    )
    parser.add_argument(
        "--saida-json",
        type=Path,
        default=None,
        help="JSON de saída (padrão: logs/auditoria_criterios_02.json).",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    logger = obter_logger("auditar_criterios_02", familia="02")
    args = _construir_parser().parse_args(argv)

    try:
        payload = auditar_criterios(
            args.criterios,
            id_revisao=args.id_revisao,
            apenas_elegiveis=args.apenas_elegiveis,
        )
    except (OSError, ValueError) as exc:
        logger.error("Falha ao auditar critérios: %s", exc)
        return 1

    saida_json = _resolver_caminho(
        args.saida_json,
        PASTA_LOGS / "auditoria_criterios_02.json",
    )
    salvar_texto_atomico(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
        saida_json,
    )

    if args.somente_com_avaliador:
        for codigo in payload["criterios_csv_com_avaliador_padrao"]:
            print(codigo)
    else:
        logger.info(
            "Com avaliador no CSV: %s | Inconsistências: %s",
            payload["criterios_csv_com_avaliador_padrao"],
            payload["inconsistencias_automacao"],
        )

    if args.estrito and payload["inconsistencias_automacao"]:
        logger.error(
            "Critérios marcados como automáticos sem avaliador válido: %s",
            payload["inconsistencias_automacao"],
        )
        return 1

    return 0


if __name__ == "__main__":
    """
    # 1. Bloquear execução se houver critério automático sem função em regras_padrao.py
    PYTHONPATH=. python familia_02/auditar_criterios_inclusao_exclusao.py --estrito

    # 2. Listar apenas códigos do CSV com avaliador registrado (consulta prévia)
    PYTHONPATH=. python familia_02/auditar_criterios_inclusao_exclusao.py --somente-com-avaliador

    # 3. Listar apenas os que também estão elegíveis para execução automática
    PYTHONPATH=. python familia_02/auditar_criterios_inclusao_exclusao.py --somente-com-avaliador --apenas-elegiveis
    
        Como documentar para quem clona
        Validação antes da triagem (--estrito): python familia_02/auditar_criterios_inclusao_exclusao.py --estrito

        Consulta rápida dos critérios com avaliador no CSV: python familia_02/auditar_criterios_inclusao_exclusao.py --somente-com-avaliador

        Artefato de auditoria: logs/auditoria_criterios_02.json (útil para anexar em apêndice metodológico ou checagem de versão do protocolo)
    """
    raise SystemExit(main())
