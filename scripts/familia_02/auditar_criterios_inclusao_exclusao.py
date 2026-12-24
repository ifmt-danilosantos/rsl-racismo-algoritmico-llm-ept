"""Audita critérios do protocolo contra os avaliadores padrão da Família 02."""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from pathlib import Path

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
    """Resultado do cruzamento entre um critério do CSV e o catálogo."""

    codigo_criterio: str
    id_revisao: str
    tipo_protocolo: str
    execucao_automatica_csv: bool
    status_uso: str
    possui_avaliador_padrao: bool
    tipo_esperado_catalogo: str | None
    habilitado_catalogo: bool
    elegivel_automatico: bool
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

    # Critérios "em_analise" nunca disparam decisão automática no contrato da Família 02.
    elegivel = (
        possui_avaliador
        and habilitado
        and criterio.execucao_automatica
        and criterio.permite_decisao_automatica()
    )

    if not possui_avaliador:
        motivo = "sem_avaliador_em_regras_padrao"
    elif not habilitado:
        motivo = "avaliador_desabilitado_no_catalogo"
    elif not criterio.execucao_automatica:
        motivo = "execucao_automatica_desabilitada_no_csv"
    elif criterio.tipo == TipoCriterio.EM_ANALISE:
        motivo = "tipo_em_analise_exige_revisao_humana"
    else:
        motivo = "automatico_habilitado"

    return DiagnosticoCriterio(
        codigo_criterio=codigo,
        id_revisao=criterio.id_revisao,
        tipo_protocolo=criterio.tipo.value,
        execucao_automatica_csv=criterio.execucao_automatica,
        status_uso=criterio.status_uso,
        possui_avaliador_padrao=possui_avaliador,
        tipo_esperado_catalogo=tipo_catalogo,
        habilitado_catalogo=habilitado,
        elegivel_automatico=elegivel,
        motivo=motivo,
    )


def auditar_criterios(
    caminho_criterios: Path | None = None,
    *,
    id_revisao: str = "",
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

    codigos_csv = {d.codigo_criterio for d in diagnosticos}
    apenas_em_regras_padrao = sorted(set(codigos_padrao) - codigos_csv)

    return {
        "gerado_em_utc": datetime.now(timezone.utc).isoformat(),
        "arquivo_criterios": str(arq_criterios),
        "total_criterios_csv": len(diagnosticos),
        "automaticos_habilitados": [
            d.codigo_criterio for d in diagnosticos if d.elegivel_automatico
        ],
        "sem_avaliador_padrao": [
            d.codigo_criterio for d in diagnosticos if not d.possui_avaliador_padrao
        ],
        "apenas_em_regras_padrao": apenas_em_regras_padrao,
        "criterios": [asdict(d) for d in diagnosticos],
    }


def _renderizar_markdown(payload: dict[str, Any]) -> str:
    linhas = [
        "# Auditoria de Critérios Automáticos — Família 02",
        "",
        f"- **Gerado em (UTC):** `{payload['gerado_em_utc']}`",
        f"- **Fonte:** `{payload['arquivo_criterios']}`",
        f"- **Total no CSV:** `{payload['total_criterios_csv']}`",
        f"- **Automáticos habilitados:** `{', '.join(payload['automaticos_habilitados']) or 'nenhum'}`",
        f"- **Sem avaliador padrão:** `{', '.join(payload['sem_avaliador_padrao']) or 'nenhum'}`",
        f"- **Apenas em regras_padrao.py:** `{', '.join(payload['apenas_em_regras_padrao']) or 'nenhum'}`",
        "",
        "| Código | Revisão | Tipo CSV | Auto CSV | Avaliador Padrão | Elegível | Motivo |",
        "| :--- | :--- | :--- | :---: | :---: | :---: | :--- |",
    ]
    for item in payload["criterios"]:
        linhas.append(
            f"| {item['codigo_criterio']} | {item['id_revisao']} | "
            f"{item['tipo_protocolo']} | {item['execucao_automatica_csv']} | "
            f"{item['possui_avaliador_padrao']} | {item['elegivel_automatico']} | "
            f"{item['motivo']} |"
        )
    return "\n".join(linhas) + "\n"


def _construir_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Verifica critérios automáticos da Família 02 em regras_padrao.py."
    )
    parser.add_argument(
        "--criterios",
        type=Path,
        default=None,
        help="Caminho para 00_criterios_inclusao_exclusao.csv.",
    )
    parser.add_argument(
        "--id-revisao",
        default="",
        help="ID de revisão padrão caso ausente no CSV.",
    )
    parser.add_argument(
        "--saida-json",
        type=Path,
        default=None,
        help="Arquivo JSON de saída (padrão: logs/auditoria_criterios_02.json).",
    )
    parser.add_argument(
        "--saida-md",
        type=Path,
        default=None,
        help="Arquivo Markdown opcional para consulta humana.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    logger = obter_logger("auditar_criterios_02", familia="02")
    args = _construir_parser().parse_args(argv)

    try:
        payload = auditar_criterios(args.criterios, id_revisao=args.id_revisao)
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
    logger.info("Diagnóstico JSON salvo em %s", saida_json)

    if args.saida_md is not None:
        saida_md = _resolver_caminho(args.saida_md, PASTA_LOGS / "auditoria_criterios_02.md")
        salvar_texto_atomico(_renderizar_markdown(payload), saida_md)
        logger.info("Relatório Markdown salvo em %s", saida_md)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
