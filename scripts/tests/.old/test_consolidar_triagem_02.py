"""Testes unitários para scripts/consolidar_triagem_02.py."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

import consolidar_triagem_02 as mod
from base import CodigoRetorno, ConfigGlobal


def test_exportar_fila_revisao_filtra_pendentes_e_anexa_contexto(
    tmp_path: Path,
    csv_identificacao_unica: Path,
) -> None:
    """Exporta apenas registros Pendente enriquecidos com metadados da Família 01."""
    # Arrange
    triagem = tmp_path / "02_triagem_decisao.csv"
    pd.DataFrame(
        [
            {"id_ref": "REF001", "titulo": "T1", "status_triagem": "Pendente"},
            {"id_ref": "REF002", "titulo": "T2", "status_triagem": "Excluído"},
        ]
    ).to_csv(triagem, index=False)
    fila = tmp_path / "fila.csv"

    # Act
    qtd = mod.exportar_fila_revisao(triagem, csv_identificacao_unica, fila)

    # Assert
    assert qtd == 1
    df_fila = pd.read_csv(fila, dtype=str).fillna("")
    assert list(df_fila["id_ref"]) == ["REF001"]
    assert df_fila.loc[0, "ano"] == "2024"
    assert "doi.org/10.1000/ref001" in df_fila.loc[0, "doi_ou_url"]


def test_validar_linha_revisada_normaliza_status_e_fk_invalidos() -> None:
    """Sinaliza alertas e normaliza status/código inválidos sem quebrar FK."""
    # Arrange
    codigos_validos = {"N/A", "CI01", "CE01"}
    tipos = {"N/A": "Em análise", "CI01": "Inclusão", "CE01": "Exclusão"}
    alertas: list[str] = []
    row = pd.Series(
        {
            "id_ref": "REF010",
            "titulo": "Titulo",
            "status_triagem": "Talvez",
            "codigo_criterio": "INEXISTENTE",
            "motivo_triagem": "",
            "observacao": "",
        }
    )

    # Act
    validada = mod._validar_linha_revisada(row, codigos_validos, tipos, alertas)

    # Assert
    assert validada["status_triagem"] == "Pendente"
    assert validada["codigo_criterio"] == "N/A"
    assert len(alertas) == 2


def test_executar_sem_revisao_humana_retorna_erro_bloqueante(
    tmp_path: Path,
    config_triagem_02: ConfigGlobal,
) -> None:
    """Bloqueia consolidação quando --revisao-humana não é fornecida."""
    # Arrange
    triagem = tmp_path / "02_triagem_decisao.csv"
    pd.DataFrame([{"id_ref": "REF001", "status_triagem": "Pendente"}]).to_csv(
        triagem, index=False
    )

    # Act
    resultado = mod.executar(config_triagem_02, triagem_base=triagem)

    # Assert
    assert resultado.codigo_retorno == CodigoRetorno.ERRO_BLOQUEANTE


def test_executar_consolida_decisoes_humanas_e_registra_alerta_conflito(
    tmp_path: Path,
    csv_criterios_00: Path,
    config_triagem_02: ConfigGlobal,
) -> None:
    """Aplica decisões Aprovado/Excluído, preserva Duplicado e promove alerta."""
    # Arrange
    triagem = tmp_path / "02_triagem_decisao.csv"
    pd.DataFrame(
        [
            {
                "id_ref": "REF001",
                "titulo": "T1",
                "status_triagem": "Pendente",
                "codigo_criterio": "N/A",
                "motivo_triagem": "",
                "observacao": "",
            },
            {
                "id_ref": "REF003",
                "titulo": "T3",
                "status_triagem": "Duplicado",
                "codigo_criterio": "CE02",
                "motivo_triagem": "Log",
                "observacao": "",
            },
        ]
    ).to_csv(triagem, index=False)

    revisao = tmp_path / "revisao.csv"
    pd.DataFrame(
        [
            {
                "id_ref": "REF001",
                "titulo": "T1",
                "status_triagem": "Aprovado",
                "codigo_criterio": "CE01",
                "motivo_triagem": "Conflito proposital",
                "observacao": "",
            }
        ]
    ).to_csv(revisao, index=False)
    relatorio = tmp_path / "relatorio_consolidacao_02.md"

    # Act
    resultado = mod.executar(
        config_triagem_02,
        triagem_base=triagem,
        revisao_humana=revisao,
        criterios=csv_criterios_00,
        relatorio_md=relatorio,
    )

    # Assert
    assert resultado.codigo_retorno == CodigoRetorno.ALERTA_NAO_BLOQUEANTE
    assert resultado.metricas["decisoes_humanas_aplicadas"] == 1
    assert relatorio.exists()
    df_final = pd.read_csv(triagem, dtype=str).fillna("")
    mapa = dict(zip(df_final["id_ref"], df_final["status_triagem"]))
    assert mapa["REF001"] == "Aprovado"
    assert mapa["REF003"] == "Duplicado"