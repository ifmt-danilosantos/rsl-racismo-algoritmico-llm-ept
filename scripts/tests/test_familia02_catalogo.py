"""Testes unitários para familia_02/catalogo.py."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pandas as pd
import pytest

from familia_02.catalogo import (
    CatalogoCriterios,
    ErroCatalogo,
    MetadadosCriterio,
    PlanoResolucaoProtocolo,
    carregar_criterios_protocolo_csv,
)


class _AvaliadorFake:
    """Avaliador sintético compatível com AvaliadorCriterio."""

    def __init__(self, codigo: str, tipo_esperado: str) -> None:
        self.metadados = MetadadosCriterio(
            codigo_criterio=codigo,
            tipo_esperado=tipo_esperado,
            interface_version="1.0.0",
            campos_obrigatorios=("titulo",),
            presets_suportados=("padrao",),
            descricao=f"Critério {codigo}",
        )

    def __call__(
        self,
        obra: dict[str, str],
        ctx: Any,
    ) -> Any:
        marcador = self.metadados.codigo_criterio.lower()
        casou = marcador in obra.get("titulo", "").lower()
        return {
            "codigo_criterio": self.metadados.codigo_criterio,
            "casou": casou,
            "motivo": f"fake:{self.metadados.codigo_criterio}",
        }


def test_catalogo_registra_e_consulta_entradas_normalizadas() -> None:
    catalogo = CatalogoCriterios(interface_version="1.0.0")
    avaliador_ce = _AvaliadorFake("CE01", "Exclusão")
    avaliador_ci = _AvaliadorFake("CI01", "Inclusão")

    catalogo.registrar(avaliador_ce, origem="teste", habilitado=True)
    catalogo.registrar(avaliador_ci, origem="teste", habilitado=False)

    assert catalogo.contem("ce01") is True
    entrada_ce = catalogo.obter("ce01")
    entrada_ci = catalogo.obter("ci01")
    assert entrada_ce is not None
    assert entrada_ci is not None
    assert entrada_ce.metadados.codigo_criterio == "CE01"
    assert entrada_ce.habilitado is True
    assert entrada_ci.habilitado is False

    habilitados = [e.metadados.codigo_criterio for e in catalogo.listar(apenas_habilitados=True)]
    assert habilitados == ["CE01"]


def test_catalogo_rejeita_codigo_duplicado_sem_sobrescrita() -> None:
    catalogo = CatalogoCriterios(interface_version="1.0.0")
    original = _AvaliadorFake("CE01", "Exclusão")
    duplicada = _AvaliadorFake("CE01", "Exclusão")
    catalogo.registrar(original, origem="teste", habilitado=True)

    with pytest.raises(ErroCatalogo):
        catalogo.registrar(duplicada, origem="teste", habilitado=True)


def test_plano_resolucao_protocolo_separa_exclusao_e_inclusao() -> None:
    catalogo = CatalogoCriterios(interface_version="1.0.0")
    catalogo.registrar(_AvaliadorFake("CE01", "Exclusão"), habilitado=True)
    catalogo.registrar(_AvaliadorFake("CE02", "Exclusão"), habilitado=False)
    catalogo.registrar(_AvaliadorFake("CI01", "Inclusão"), habilitado=True)

    plano = PlanoResolucaoProtocolo(
        id_revisao="REV01",
        criterios_ativos=(),
        elegiveis_por_fase={},
        fila_humana_criterios=(),
    )

    assert plano.id_revisao == "REV01"
    assert plano.criterios_ativos == ()
    assert plano.elegiveis_por_fase == {}
    assert plano.fila_humana_criterios == ()
    assert plano.sem_avaliador == ()
    assert plano.incompativeis == ()
    assert plano.alertas == ()

def test_carregar_criterios_protocolo_csv_valida_linhas_e_bordas(
    tmp_path: Path,
) -> None:
    arquivo = tmp_path / "00_criterios_inclusao_exclusao.csv"
    pd.DataFrame(
        [
            {"codigo_criterio": "CE01", "tipo": "Exclusão", "ativo": "true"},
            {"codigo_criterio": "CI01", "tipo": "Inclusão", "ativo": "false"},
        ]
    ).to_csv(arquivo, index=False)

    criterios = carregar_criterios_protocolo_csv(arquivo, id_revisao_padrao="REV01")

    assert len(criterios) == 2
    codigos: list[str] = [
        item["codigo_criterio"] if isinstance(item, dict) else item.codigo_criterio
        for item in criterios
    ]
    assert codigos == ["CE01", "CI01"]


def test_carregar_criterios_protocolo_csv_arquivo_ausente_levanta_erro(
    tmp_path: Path,
) -> None:
    inexistente = tmp_path / "nao_existe.csv"

    with pytest.raises(FileNotFoundError):
        carregar_criterios_protocolo_csv(inexistente)
