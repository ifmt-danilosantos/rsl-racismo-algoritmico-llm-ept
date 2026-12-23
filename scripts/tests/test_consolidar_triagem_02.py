"""Testes unitários para scripts/consolidar_triagem_02.py."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

import pandas as pd
import pytest

import consolidar_triagem_02 as etapa_consolidacao
from base import CodigoRetorno, ConfigGlobal, ResultadoEtapa


@pytest.fixture()
def config_fake() -> ConfigGlobal:
    """Fornece ConfigGlobal isolada em memória."""
    return ConfigGlobal.de_dicionario({"AMBIENTE": "teste"})


@pytest.fixture()
def criterios_csv(tmp_path: Path) -> Path:
    """Cria catálogo mínimo de critérios da Família 00."""
    destino = tmp_path / "00_criterios_inclusao_exclusao.csv"
    pd.DataFrame(
        [
            {"codigo_criterio": "CI01", "tipo": "Inclusão"},
            {"codigo_criterio": "CE01", "tipo": "Exclusão"},
            {"codigo_criterio": "MANUAL", "tipo": "Em análise"},
        ]
    ).to_csv(destino, index=False)
    return destino


def test_exportar_fila_revisao_filtra_pendentes_e_enriquece(tmp_path: Path) -> None:
    """Exporta apenas registros Pendente enriquecidos com 01_identificacao_unica."""
    arq_triagem = tmp_path / "02_triagem_decisao_previa.csv"
    arq_unica = tmp_path / "01_identificacao_unica.csv"
    arq_fila = tmp_path / "02_fila_revisao_humana.csv"

    pd.DataFrame(
        [
            {"id_ref": "REF001", "titulo": "Obra 1", "status_triagem": "Pendente"},
            {"id_ref": "REF002", "titulo": "Obra 2", "status_triagem": "Aprovado"},
            {"id_ref": "REF003", "titulo": "Obra 3", "status_triagem": "Pendente"},
        ]
    ).to_csv(arq_triagem, index=False)

    pd.DataFrame(
        [
            {
                "id_ref": "REF001",
                "ano": "2024",
                "veiculo_publicacao": "Revista A",
                "doi_ou_url": "https://doi.org/10.1000/1",
                "titulo": "Obra 1",
                "resumo": "Resumo 1",
            },
            {
                "id_ref": "REF003",
                "ano": "2025",
                "veiculo_publicacao": "Revista B",
                "doi_ou_url": "https://doi.org/10.1000/3",
                "titulo": "Obra 3",
                "resumo": "Resumo 3",
            },
        ]
    ).to_csv(arq_unica, index=False)

    total = etapa_consolidacao.exportar_fila_revisao(arq_triagem, arq_unica, arq_fila)

    assert total == 2
    assert arq_fila.exists()
    df_fila = pd.read_csv(arq_fila, dtype=str).fillna("")
    assert list(df_fila["id_ref"]) == ["REF001", "REF003"]


def test_validar_linha_revisada_aceita_valida_e_registra_alerta() -> None:
    """Valida decisão final com critério conhecido e alerta em inconsistências."""
    codigos_validos = {"CI01", "CE01"}
    tipos_criterio = {"CI01": "Inclusão", "CE01": "Exclusão"}
    alertas_ok: list[str] = []

    linha_ok = pd.Series(
        {
            "id_ref": "REF001",
            "titulo": "Obra válida",
            "status_triagem": "Aprovado",
            "codigo_criterio": "CI01",
            "motivo_triagem": "Critério atendido",
            "observacao": "ok",
        }
    )
    registro_ok = etapa_consolidacao._validar_linha_revisada(
        linha_ok, codigos_validos, tipos_criterio, alertas_ok
    )
    assert registro_ok["status_triagem"] == "Aprovado"
    assert alertas_ok == []

    alertas_ruins: list[str] = []
    linha_invalida = pd.Series(
        {
            "id_ref": "REF002",
            "titulo": "Obra divergente",
            "status_triagem": "StatusInvalido",
            "codigo_criterio": "DESCONHECIDO",
            "motivo_triagem": "",
            "observacao": "",
        }
    )
    etapa_consolidacao._validar_linha_revisada(
        linha_invalida, codigos_validos, tipos_criterio, alertas_ruins
    )
    assert len(alertas_ruins) >= 1


def test_executar_apenas_exportar_fila_e_dry_run(
    monkeypatch: pytest.MonkeyPatch,
    config_fake: ConfigGlobal,
    tmp_path: Path,
) -> None:
    """Em dry-run com apenas_exportar_fila, não persiste fila em disco."""
    triagem = tmp_path / "02_triagem_decisao_previa.csv"
    unica = tmp_path / "01_identificacao_unica.csv"
    fila = tmp_path / "02_fila_revisao_humana.csv"

    pd.DataFrame(
        [{"id_ref": "REF001", "titulo": "Obra 1", "status_triagem": "Pendente"}]
    ).to_csv(triagem, index=False)
    pd.DataFrame([{"id_ref": "REF001", "titulo": "Obra 1"}]).to_csv(unica, index=False)

    escritas: list[Path] = []
    monkeypatch.setattr(
        etapa_consolidacao,
        "salvar_csv_atomico",
        lambda df, destino, *args, **kwargs: escritas.append(Path(destino)),
    )
    monkeypatch.setattr(
        etapa_consolidacao,
        "salvar_texto_atomico",
        lambda conteudo, destino, *args, **kwargs: escritas.append(Path(destino)),
    )

    resultado = etapa_consolidacao.executar(
        config_fake,
        dry_run=True,
        triagem_base=triagem,
        identificacao_unica=unica,
        fila_saida=fila,
        apenas_exportar_fila=True,
    )

    assert resultado.sucesso is True
    assert resultado.dry_run is True
    assert escritas == []


def test_executar_consolida_revisao_humana_e_gera_relatorio(
    monkeypatch: pytest.MonkeyPatch,
    config_fake: ConfigGlobal,
    criterios_csv: Path,
    tmp_path: Path,
) -> None:
    """Consolida decisões humanas, persiste CSV e gera relatório Markdown."""
    triagem_base = tmp_path / "02_triagem_decisao_previa.csv"
    revisao_humana = tmp_path / "02_fila_revisao_humana.csv"
    saida_csv = tmp_path / "02_triagem_decisao.csv"
    relatorio_md = tmp_path / "relatorio_consolidacao_02.md"

    pd.DataFrame(
        [
            {
                "id_ref": "REF001",
                "titulo": "Obra 1",
                "status_triagem": "Pendente",
                "codigo_criterio": "",
                "motivo_triagem": "",
                "observacao": "",
            },
            {
                "id_ref": "REF002",
                "titulo": "Obra 2",
                "status_triagem": "Excluído",
                "codigo_criterio": "CE01",
                "motivo_triagem": "Fora do escopo",
                "observacao": "auto",
            },
        ]
    ).to_csv(triagem_base, index=False)

    pd.DataFrame(
        [
            {
                "id_ref": "REF001",
                "titulo": "Obra 1",
                "status_triagem": "Aprovado",
                "codigo_criterio": "CI01",
                "motivo_triagem": "Revisado",
                "observacao": "aprovado",
            }
        ]
    ).to_csv(revisao_humana, index=False)

    gravados: list[Path] = []

    def fake_csv(df: pd.DataFrame, destino: Path, *args: Any, **kwargs: Any) -> None:
        df.to_csv(destino, index=False)
        gravados.append(Path(destino))

    def fake_md(conteudo: str, destino: Path, *args: Any, **kwargs: Any) -> None:
        Path(destino).write_text(conteudo, encoding="utf-8")
        gravados.append(Path(destino))

    monkeypatch.setattr(etapa_consolidacao, "salvar_csv_atomico", fake_csv)
    monkeypatch.setattr(etapa_consolidacao, "salvar_texto_atomico", fake_md)

    resultado = etapa_consolidacao.executar(
        config_fake,
        dry_run=False,
        triagem_base=triagem_base,
        revisao_humana=revisao_humana,
        criterios=criterios_csv,
        relatorio_md=relatorio_md,
    )

    assert resultado.sucesso is True
    assert relatorio_md in gravados
    assert any(p.suffix == ".csv" for p in gravados)
    assert any(Path(a).suffix == ".csv" for a in resultado.artefatos_gerados)
    assert str(relatorio_md) in resultado.artefatos_gerados


def test_main_delega_para_executar_cli_etapa(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """CLI delega execução para executar_cli_etapa com família 02."""
    captura_cli: dict[str, Any] = {}
    captura_exec: dict[str, Any] = {}

    def fake_executar(
        cfg: ConfigGlobal | None,
        dry_run: bool = False,
        **kwargs: Any,
    ) -> ResultadoEtapa:
        captura_exec.update({"cfg": cfg, "dry_run": dry_run, **kwargs})
        return ResultadoEtapa(
            etapa="consolidar_triagem_02",
            familia="02",
            codigo_retorno=CodigoRetorno.SUCESSO,
            mensagem="ok",
            dry_run=dry_run,
        )

    def fake_cli(fn: Any, **kwargs: Any) -> None:
        captura_cli.update(kwargs)
        fn(None, kwargs["dry_run"])

    monkeypatch.setattr(etapa_consolidacao, "executar", fake_executar)
    monkeypatch.setattr(etapa_consolidacao, "executar_cli_etapa", fake_cli)
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "consolidar_triagem_02.py",
            "--exportar-fila",
            "--revisao-humana",
            str(tmp_path / "fila.csv"),
            "--dry-run",
            "--json",
        ],
    )

    etapa_consolidacao.main()

    assert captura_cli["etapa"] == "consolidar_triagem_02"
    assert captura_cli["familia"] == "02"
    assert captura_cli["dry_run"] is True
    assert captura_cli["emitir_json"] is True
    assert captura_exec["apenas_exportar_fila"] is True
