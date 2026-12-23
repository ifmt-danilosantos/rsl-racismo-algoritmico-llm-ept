"""Testes unitários para o orquestrador scripts/exec/executar_pipeline_02.py."""

from __future__ import annotations

import sys
from pathlib import Path

"""Configuração compartilhada do sys.path para os testes de scripts/."""
SCRIPTS_DIR = Path(__file__).resolve().parents[1]
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))
from typing import Any

import pytest

from base import CodigoRetorno, ConfigGlobal, ResultadoEtapa
from exec import executar_pipeline_02 as orq_02


def _make_resultado(
    etapa: str,
    *,
    codigo: CodigoRetorno = CodigoRetorno.SUCESSO,
    mensagem: str = "ok",
    dry_run: bool = False,
    artefatos: list[str] | None = None,
    alertas: list[str] | None = None,
    erros: list[str] | None = None,
) -> ResultadoEtapa:
    """Cria um ResultadoEtapa sintético para isolar o orquestrador."""
    resultado = ResultadoEtapa(
        etapa=etapa,
        familia="02",
        codigo_retorno=codigo,
        mensagem=mensagem,
        dry_run=dry_run,
    )
    for artefato in artefatos or []:
        resultado.registrar_artefato(artefato)
    for alerta in alertas or []:
        resultado.registrar_alerta(alerta, promover_codigo=False)
    for erro in erros or []:
        resultado.registrar_erro(erro)
    return resultado


@pytest.fixture()
def config_fake() -> ConfigGlobal:
    """Fornece uma ConfigGlobal isolada em memória."""
    return ConfigGlobal.de_dicionario({"AMBIENTE": "teste"})


def test_executar_pre_triagem_sucesso_exporta_e_anexa_fila(
    monkeypatch: pytest.MonkeyPatch,
    config_fake: ConfigGlobal,
    tmp_path: Path,
) -> None:
    """Encadeia exportação da fila humana e anexa artefatos ao resultado."""
    chamadas: list[tuple[str, dict[str, Any]]] = []
    artefato_fila = str(tmp_path / "02_fila_revisao_humana.csv")

    def fake_pre_triagem(cfg: ConfigGlobal, dry_run: bool, **kwargs: Any) -> ResultadoEtapa:
        chamadas.append(("pre_triagem", {"cfg": cfg, "dry_run": dry_run, **kwargs}))
        return _make_resultado(
            "triar_obras_criterios",
            dry_run=dry_run,
            artefatos=[str(tmp_path / "02_triagem_decisao_previa.csv")],
        )

    def fake_consolidacao(cfg: ConfigGlobal, dry_run: bool, **kwargs: Any) -> ResultadoEtapa:
        chamadas.append(("consolidacao", {"cfg": cfg, "dry_run": dry_run, **kwargs}))
        return _make_resultado(
            "consolidar_triagem_02",
            dry_run=dry_run,
            artefatos=[artefato_fila],
            alertas=["1 obra sem critério automático"],
        )

    monkeypatch.setattr(orq_02, "executar_pre_triagem", fake_pre_triagem)
    monkeypatch.setattr(orq_02, "executar_consolidacao", fake_consolidacao)

    resultado = orq_02.executar(config_fake, dry_run=False, modo="pre-triagem")

    assert resultado.sucesso is True
    assert artefato_fila in resultado.artefatos_gerados
    assert resultado.alertas == ["1 obra sem critério automático"]
    assert [nome for nome, _ in chamadas] == ["pre_triagem", "consolidacao"]
    assert chamadas[1][1]["apenas_exportar_fila"] is True


def test_executar_pre_triagem_dry_run_nao_exporta_fila(
    monkeypatch: pytest.MonkeyPatch,
    config_fake: ConfigGlobal,
) -> None:
    """Em dry-run, não dispara a exportação da fila humana."""
    chamadas_consolidacao = 0

    def fake_pre_triagem(cfg: ConfigGlobal, dry_run: bool, **kwargs: Any) -> ResultadoEtapa:
        return _make_resultado("triar_obras_criterios", dry_run=dry_run)

    def fake_consolidacao(cfg: ConfigGlobal, dry_run: bool, **kwargs: Any) -> ResultadoEtapa:
        nonlocal chamadas_consolidacao
        chamadas_consolidacao += 1
        return _make_resultado("consolidar_triagem_02", dry_run=dry_run)

    monkeypatch.setattr(orq_02, "executar_pre_triagem", fake_pre_triagem)
    monkeypatch.setattr(orq_02, "executar_consolidacao", fake_consolidacao)

    resultado = orq_02.executar(config_fake, dry_run=True, modo="pre-triagem")

    assert resultado.dry_run is True
    assert chamadas_consolidacao == 0


def test_executar_pre_triagem_falha_propaga_erro_e_nao_exporta_fila(
    monkeypatch: pytest.MonkeyPatch,
    config_fake: ConfigGlobal,
) -> None:
    """Quando a pré-triagem falha, interrompe o fluxo sem exportar fila."""
    chamadas_consolidacao = 0

    def fake_pre_triagem(cfg: ConfigGlobal, dry_run: bool, **kwargs: Any) -> ResultadoEtapa:
        return _make_resultado(
            "triar_obras_criterios",
            codigo=CodigoRetorno.ERRO_BLOQUEANTE,
            mensagem="protocolo ausente",
            erros=["00_protocolo_revisao.csv não encontrado"],
        )

    def fake_consolidacao(cfg: ConfigGlobal, dry_run: bool, **kwargs: Any) -> ResultadoEtapa:
        nonlocal chamadas_consolidacao
        chamadas_consolidacao += 1
        return _make_resultado("consolidar_triagem_02")

    monkeypatch.setattr(orq_02, "executar_pre_triagem", fake_pre_triagem)
    monkeypatch.setattr(orq_02, "executar_consolidacao", fake_consolidacao)

    resultado = orq_02.executar(config_fake, dry_run=False, modo="pre-triagem")

    assert resultado.sucesso is False
    assert resultado.codigo_retorno == CodigoRetorno.ERRO_BLOQUEANTE
    assert chamadas_consolidacao == 0


def test_executar_exportar_fila_chama_consolidacao_apenas_fila(
    monkeypatch: pytest.MonkeyPatch,
    config_fake: ConfigGlobal,
) -> None:
    """Modo exportar-fila delega diretamente com apenas_exportar_fila=True."""
    captura: dict[str, Any] = {}

    def fake_consolidacao(cfg: ConfigGlobal, dry_run: bool, **kwargs: Any) -> ResultadoEtapa:
        captura.update({"dry_run": dry_run, **kwargs})
        return _make_resultado("consolidar_triagem_02", dry_run=dry_run)

    monkeypatch.setattr(orq_02, "executar_consolidacao", fake_consolidacao)

    resultado = orq_02.executar(config_fake, dry_run=False, modo="exportar-fila")

    assert resultado.sucesso is True
    assert captura == {"dry_run": False, "apenas_exportar_fila": True}


def test_executar_consolidar_repassa_revisao_humana(
    monkeypatch: pytest.MonkeyPatch,
    config_fake: ConfigGlobal,
    tmp_path: Path,
) -> None:
    """Modo consolidar encaminha o caminho de revisão humana sem alterar."""
    caminho_revisao = tmp_path / "revisao_humana.csv"
    captura: dict[str, Any] = {}

    def fake_consolidacao(cfg: ConfigGlobal, dry_run: bool, **kwargs: Any) -> ResultadoEtapa:
        captura.update({"dry_run": dry_run, **kwargs})
        return _make_resultado("consolidar_triagem_02", dry_run=dry_run)

    monkeypatch.setattr(orq_02, "executar_consolidacao", fake_consolidacao)

    resultado = orq_02.executar(
        config_fake,
        dry_run=False,
        modo="consolidar",
        revisao_humana=caminho_revisao,
    )

    assert resultado.sucesso is True
    assert captura == {"dry_run": False, "revisao_humana": caminho_revisao}


@pytest.mark.parametrize("modo_invalido", ["", "desconhecido", "PRE-TRIAGEM"])
def test_executar_modo_invalido_retorna_erro_bloqueante(
    config_fake: ConfigGlobal,
    modo_invalido: str,
) -> None:
    """Modos fora do contrato retornam ERRO_BLOQUEANTE com mensagem descritiva."""
    resultado = orq_02.executar(config_fake, dry_run=False, modo=modo_invalido)

    assert resultado.codigo_retorno == CodigoRetorno.ERRO_BLOQUEANTE
    assert modo_invalido in resultado.mensagem


def test_main_encaminha_argumentos_cli_para_executar_cli_etapa(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """Ponto de entrada CLI repassa modo, revisão, dry-run e json."""
    revisao = tmp_path / "revisao.csv"
    captura_cli: dict[str, Any] = {}
    captura_exec: dict[str, Any] = {}

    def fake_executar(cfg: ConfigGlobal | None, dry_run: bool = False, **kwargs: Any) -> ResultadoEtapa:
        captura_exec.update({"cfg": cfg, "dry_run": dry_run, **kwargs})
        return _make_resultado("executar_pipeline_02", dry_run=dry_run)

    def fake_executar_cli_etapa(fn: Any, **kwargs: Any) -> None:
        captura_cli.update(kwargs)
        fn(None, kwargs["dry_run"])

    monkeypatch.setattr(orq_02, "executar", fake_executar)
    monkeypatch.setattr(orq_02, "executar_cli_etapa", fake_executar_cli_etapa)
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "executar_pipeline_02.py",
            "--modo",
            "consolidar",
            "--revisao-humana",
            str(revisao),
            "--dry-run",
            "--json",
        ],
    )

    orq_02.main()

    assert captura_cli["etapa"] == "executar_pipeline_02"
    assert captura_cli["familia"] == "02"
    assert captura_cli["dry_run"] is True
    assert captura_cli["emitir_json"] is True
    assert captura_exec["modo"] == "consolidar"
    assert captura_exec["revisao_humana"] == str(revisao)
