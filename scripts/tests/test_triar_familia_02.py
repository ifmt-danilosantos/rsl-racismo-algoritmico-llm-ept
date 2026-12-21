"""Testes unitários para scripts/triar_familia_02.py."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

import triar_familia_02 as mod
from base import CodigoRetorno, ConfigGlobal


@pytest.mark.parametrize(
    ("valor", "esperado"),
    [
        (None, True),
        ("", True),
        ("N/A", True),
        ("nan", True),
        ("Resumo valido", False),
    ],
)
def test_esta_vazio_variacoes_retorna_esperado(
    valor: str | None, esperado: bool
) -> None:
    """Valida detecção de nulos e sentinelas textuais."""
    # Arrange & Act
    resultado = mod._esta_vazio(valor)

    # Assert
    assert resultado is esperado


def test_carregar_codigos_validos_arquivo_inexistente_retorna_na(
    tmp_path: Path,
) -> None:
    """Garante fallback seguro para FK quando o catálogo 00 não existe."""
    # Arrange
    ausente = tmp_path / "nao_existe.csv"

    # Act
    codigos = mod._carregar_codigos_validos(ausente)

    # Assert
    assert codigos == {"N/A"}


def test_avaliar_registro_prioridade_duplicado_janela_e_generico(
    config_triagem_02: ConfigGlobal,
) -> None:
    """Verifica precedência de regras e preservação de XXXX como Pendente."""
    # Arrange
    params = mod.ParametrosTriagem02.a_partir_config(config_triagem_02)
    codigos_validos = {"N/A", "CE01", "CE02"}
    ids_dup = {"REF003"}
    df = pd.DataFrame(
        [
            {"id_ref": "REF003", "titulo": "Dup", "ano": "1990", "resumo": "Texto"},
            {"id_ref": "REF002", "titulo": "Antigo", "ano": "1999", "resumo": "Texto"},
            {
                "id_ref": "REF004",
                "titulo": "Livro",
                "ano": "XXXX",
                "resumo": "Biografia dos organizadores",
            },
            {"id_ref": "REF005", "titulo": "Sem abs", "ano": "2024", "resumo": ""},
        ]
    )

    # Act
    avaliacoes = {
        row["id_ref"]: mod._avaliar_registro(row, ids_dup, codigos_validos, params)
        for _, row in df.iterrows()
    }

    # Assert
    assert avaliacoes["REF003"]["status_triagem"] == "Duplicado"
    assert avaliacoes["REF003"]["codigo_criterio"] == "CE02"
    assert avaliacoes["REF002"]["status_triagem"] == "Excluído"
    assert avaliacoes["REF002"]["codigo_criterio"] == "CE01"
    assert avaliacoes["REF004"]["status_triagem"] == "Pendente"
    assert "resumo_generico" in avaliacoes["REF004"]["observacao"]
    assert "sem_resumo" in avaliacoes["REF005"]["observacao"]


def test_executar_entrada_ausente_retorna_erro_bloqueante(
    tmp_path: Path,
    config_triagem_02: ConfigGlobal,
) -> None:
    """Retorna ERRO_BLOQUEANTE quando 01_identificacao_unica.csv inexiste."""
    # Arrange
    entrada = tmp_path / "01_identificacao_unica.csv"
    saida = tmp_path / "02_triagem_decisao.csv"

    # Act
    resultado = mod.executar(
        config_triagem_02,
        dry_run=False,
        entrada=entrada,
        saida=saida,
        relatorio_md=tmp_path / "rel.md",
    )

    # Assert
    assert resultado.codigo_retorno == CodigoRetorno.ERRO_BLOQUEANTE
    assert not saida.exists()


def test_executar_dry_run_nao_grava_arquivos(
    tmp_path: Path,
    csv_identificacao_unica: Path,
    csv_criterios_00: Path,
    config_triagem_02: ConfigGlobal,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Garante que dry_run=True calcula métricas sem persistir artefatos."""
    # Arrange
    monkeypatch.setattr(
        mod, "_carregar_escopo_revisao", lambda *_a, **_kw: {"id_revisao": "REV001"}
    )
    saida = tmp_path / "02_triagem_decisao.csv"
    relatorio = tmp_path / "relatorio_triagem_02.md"

    # Act
    resultado = mod.executar(
        config_triagem_02,
        dry_run=True,
        entrada=csv_identificacao_unica,
        saida=saida,
        criterios=csv_criterios_00,
        log_dedup=tmp_path / "01_deduplicacao_log.csv",
        relatorio_md=relatorio,
    )

    # Assert
    assert bool(resultado.sucesso)
    assert resultado.metricas["total_registros"] == 5
    assert not saida.exists()
    assert not relatorio.exists()


def test_executar_fluxo_completo_aplica_regras_e_respeita_schema(
    tmp_path: Path,
    csv_identificacao_unica: Path,
    csv_criterios_00: Path,
    config_triagem_02: ConfigGlobal,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Persiste CSV e relatório alinhados ao esquema do datapackage."""
    # Arrange
    monkeypatch.setattr(
        mod, "_carregar_escopo_revisao", lambda *_a, **_kw: {"id_revisao": "REV001"}
    )
    log_dedup = tmp_path / "01_deduplicacao_log.csv"
    pd.DataFrame([{"id_ref_duplicado": "REF003"}]).to_csv(log_dedup, index=False)
    saida = tmp_path / "02_triagem_decisao.csv"
    relatorio = tmp_path / "relatorio_triagem_02.md"
    schema_esperado = ["id_ref", "status_triagem", "codigo_criterio", "titulo"]
    monkeypatch.setattr(
        mod, "obter_esquema_datapackage", lambda _recurso: schema_esperado
    )

    # Act
    resultado = mod.executar(
        config_triagem_02,
        dry_run=False,
        entrada=csv_identificacao_unica,
        saida=saida,
        criterios=csv_criterios_00,
        log_dedup=log_dedup,
        relatorio_md=relatorio,
    )

    # Assert
    assert resultado.codigo_retorno == CodigoRetorno.SUCESSO
    assert saida.exists()
    assert relatorio.exists()
    df_out = pd.read_csv(saida, dtype=str).fillna("")
    assert list(df_out.columns) == schema_esperado
    status_por_id = dict(zip(df_out["id_ref"], df_out["status_triagem"]))
    assert status_por_id["REF001"] == "Pendente"
    assert status_por_id["REF002"] == "Excluído"
    assert status_por_id["REF003"] == "Duplicado"
    assert status_por_id["REF004"] == "Pendente"