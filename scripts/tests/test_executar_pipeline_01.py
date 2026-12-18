from __future__ import annotations

from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch
from dataclasses import dataclass, field
from datetime import datetime, timezone
import importlib.util
import sys
import argparse
import importlib
import logging
import time

import pytest

from base import CodigoRetorno, ConfigGlobal, ResultadoEtapa

SCRIPTS_DIR = Path(__file__).resolve().parents[1]
PIPELINE_SCRIPT_NAME = "executar_pipeline_01.py"


def _load_pipeline_01_module(script_name: str = PIPELINE_SCRIPT_NAME) -> Any:
    """Carrega o orquestrador da Família 01 a partir de ``scripts/``."""
    module_path = SCRIPTS_DIR / script_name
    if not module_path.is_file():
        candidato_exec = SCRIPTS_DIR / "exec" / script_name
        if candidato_exec.is_file():
            module_path = candidato_exec
        else:
            raise FileNotFoundError(
                f"Script do orquestrador nao encontrado em {module_path} nem {candidato_exec}"
            )

    module_name = module_path.stem
    spec = importlib.util.spec_from_file_location(module_name, module_path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Nao foi possivel carregar o modulo em {module_path}")

    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def pipeline_mod() -> Any:
    """Retorna o modulo do orquestrador da Familia 01 carregado para o teste."""
    return _load_pipeline_01_module()


@pytest.fixture
def cfg_isolada() -> ConfigGlobal:
    """Cria uma ``ConfigGlobal`` isolada em memoria sem tocar em disco."""
    return ConfigGlobal.de_dicionario(
        {
            "RELATORIO_ORQUESTRADOR_MAX_VERSOES": "2",
            "TIMEOUT_REQUISICAO_HTTP_SEGUNDOS": "5",
        },
        respeitar_env=False,
    )


def test_formatar_chamada_com_argumentos_e_dry_run(pipeline_mod: Any) -> None:
    """Valida a formatacao da assinatura equivalente para auditoria."""
    spec = pipeline_mod.EspecificacaoEtapa01(
        chave="validar_entrada",
        nome="1. Portao de Validacao Inicial",
        modulo="validar_dados",
        kwargs={"familia": "01"},
    )

    assinatura = pipeline_mod._formatar_chamada(spec, {"familia": "01"}, dry_run=True)

    assert assinatura == "validar_dados.executar(dry_run=True, familia='01')"


def test_invocar_etapa_modulo_sucesso_e_forcar_reconsulta(
    pipeline_mod: Any, cfg_isolada: ConfigGlobal
) -> None:
    """Valida invocacao bem-sucedida de etapa que aceita ``forcar_reconsulta``."""
    spec = pipeline_mod.EspecificacaoEtapa01(
        chave="enriquecer",
        nome="4. Enriquecimento",
        modulo="fake_etapa_enriquecer",
        aceita_forcar_reconsulta=True,
    )
    resultado_esperado = ResultadoEtapa(
        etapa="fake_etapa_enriquecer",
        familia="01",
        codigo_retorno=CodigoRetorno.SUCESSO,
        mensagem="Enriquecimento concluido",
        dry_run=False,
    )
    modulo_fake = MagicMock()
    modulo_fake.executar = MagicMock(return_value=resultado_esperado)

    with patch("importlib.import_module", return_value=modulo_fake) as mock_import:
        resultado, duracao, assinatura = pipeline_mod.invocar_etapa_modulo(
            spec=spec,
            config=cfg_isolada,
            dry_run=False,
            forcar_reconsulta=True,
        )

    mock_import.assert_called_once_with("fake_etapa_enriquecer")
    modulo_fake.executar.assert_called_once_with(
        config=cfg_isolada,
        dry_run=False,
        forcar_reconsulta=True,
    )
    assert resultado.codigo_retorno == CodigoRetorno.SUCESSO
    assert resultado.mensagem == "Enriquecimento concluido"
    assert duracao >= 0.0
    assert "forcar_reconsulta=True" in assinatura


@pytest.mark.parametrize(
    ("configurar_modulo", "mensagem_esperada"),
    [
        (lambda m: delattr(m, "executar"), "Contrato EtapaPipeline ausente"),
        (
            lambda m: setattr(m, "executar", lambda config, dry_run: "retorno_invalido"),
            "Tipo de retorno inválido",
        ),
        (
            lambda m: setattr(
                m,
                "executar",
                lambda config, dry_run: (_ for _ in ()).throw(RuntimeError("falha interna")),
            ),
            "Falha interna ao executar",
        ),
    ],
)


def test_invocar_etapa_modulo_falhas_contratuais_ou_excecao(
    pipeline_mod: Any,
    cfg_isolada: ConfigGlobal,
    configurar_modulo: Any,
    mensagem_esperada: str,
) -> None:
    """Garante captura segura quando o modulo viola o contrato ou lanca excecao."""
    spec = pipeline_mod.EspecificacaoEtapa01(
        chave="normalizar",
        nome="2. Normalizacao",
        modulo="fake_etapa_invalida",
    )
    modulo_fake = MagicMock()
    modulo_fake.executar = MagicMock(return_value=ResultadoEtapa(etapa="x", familia="01"))
    configurar_modulo(modulo_fake)

    with patch("importlib.import_module", return_value=modulo_fake):
        resultado, _, _ = pipeline_mod.invocar_etapa_modulo(
            spec=spec,
            config=cfg_isolada,
            dry_run=False,
        )

    assert resultado.codigo_retorno == CodigoRetorno.ERRO
    assert len(resultado.erros) == 1
    assert mensagem_esperada in resultado.mensagem


def test_gerar_relatorio_orquestracao_grava_relatorio_e_historico(
    pipeline_mod: Any, tmp_path: Path
) -> None:
    """Verifica gravacao atomica do relatorio e rotacao de versoes no historico."""
    caminho_relatorio = tmp_path / "relatorio_pipeline_01.md"
    linhas = [
        {
            "nome": "1. Portao de Validacao Inicial",
            "script": "validar_dados.py",
            "status": "✅ OK",
            "codigo": "0",
            "duracao": "0.12s",
            "resumo": "Valido | 10 registros",
        }
    ]

    with patch.object(pipeline_mod, "RELATORIO_ORQUESTRADOR_MAX_VERSOES", 2, create=True):
        pipeline_mod.gerar_relatorio_orquestracao(
            linhas_etapas=linhas,
            detalhes_alertas=["[verificar_links] Timeout pontual"],
            tempo_total_s=1.25,
            status_geral="CONCLUÍDO COM ALERTAS (CÓD. 2)",
            execucao_id="exec-20261216-001",
            caminho_relatorio=caminho_relatorio,
        )

    conteudo_gerado = caminho_relatorio.read_text(encoding="utf-8")
    historico = list((tmp_path / ".historico").glob("relatorio_pipeline_01_*.md"))
    assert caminho_relatorio.is_file()
    assert "exec-20261216-001" in conteudo_gerado
    assert "Valido \\| 10 registros" in conteudo_gerado
    assert "Timeout pontual" in conteudo_gerado
    assert len(historico) == 1


def test_executar_etapa_inicial_invalida_retorna_erro(
    pipeline_mod: Any, cfg_isolada: ConfigGlobal, tmp_path: Path
) -> None:
    """Retorna ``CodigoRetorno.ERRO`` quando ``inicio_etapa`` nao existe."""
    resultado = pipeline_mod.executar(
        config=cfg_isolada,
        dry_run=True,
        inicio_etapa="etapa_inexistente",
        diretorio_raiz_override=tmp_path,
    )

    assert resultado.codigo_retorno == CodigoRetorno.ERRO
    assert len(resultado.erros) == 1
    assert "etapa_inexistente" in resultado.erros[0]


def test_executar_modo_offline_pula_etapas_de_rede_e_gera_manifesto(
    pipeline_mod: Any, cfg_isolada: ConfigGlobal, tmp_path: Path
) -> None:
    """Executa fluxo em modo offline pulando etapas de rede e gerando artefatos."""
    relatorio_path = tmp_path / "logs" / "relatorio_pipeline_01.md"
    manifesto_path = tmp_path / "logs" / "manifesto_execucao.json"

    def _invocar_simulado(spec: Any, config: ConfigGlobal, dry_run: bool = False, **kwargs: Any):
        res = ResultadoEtapa(
            etapa=spec.modulo,
            familia="01",
            codigo_retorno=CodigoRetorno.SUCESSO,
            mensagem=f"{spec.chave} ok",
            dry_run=dry_run,
        )
        res.registrar_metrica("registros", 5)
        return res, 0.05, f"{spec.modulo}.executar()"

    with patch.object(pipeline_mod, "invocar_etapa_modulo", side_effect=_invocar_simulado):
        resultado = pipeline_mod.executar(
            config=cfg_isolada,
            dry_run=False,
            inicio_etapa="validar_entrada",
            offline=True,
            silencioso=True,
            caminho_relatorio_override=relatorio_path,
            caminho_manifesto_override=manifesto_path,
            diretorio_raiz_override=tmp_path,
        )

    assert resultado.codigo_retorno == CodigoRetorno.SUCESSO
    assert resultado.metricas["etapas_puladas"] == 3
    assert resultado.metricas["etapas_concluidas"] == 7
    assert relatorio_path.is_file()
    assert manifesto_path.is_file()


def test_executar_falha_critica_interrompe_pipeline_antecipadamente(
    pipeline_mod: Any, cfg_isolada: ConfigGlobal, tmp_path: Path
) -> None:
    """Interrompe as etapas seguintes quando uma etapa critica retorna erro."""
    chamadas: list[str] = []

    def _invocar_com_falha(spec: Any, config: ConfigGlobal, dry_run: bool = False, **kwargs: Any):
        chamadas.append(spec.chave)
        if spec.chave == "normalizar":
            res_erro = ResultadoEtapa(
                etapa=spec.modulo,
                familia="01",
                codigo_retorno=CodigoRetorno.ERRO,
                mensagem="Falha estrutural no CSV",
                dry_run=dry_run,
            )
            res_erro.registrar_erro("Coluna obrigatoria ausente")
            return res_erro, 0.02, f"{spec.modulo}.executar()"
        return (
            ResultadoEtapa(
                etapa=spec.modulo,
                familia="01",
                codigo_retorno=CodigoRetorno.SUCESSO,
                mensagem="OK",
                dry_run=dry_run,
            ),
            0.01,
            f"{spec.modulo}.executar()",
        )

    with patch.object(pipeline_mod, "invocar_etapa_modulo", side_effect=_invocar_com_falha):
        resultado = pipeline_mod.executar(
            config=cfg_isolada,
            dry_run=True,
            diretorio_raiz_override=tmp_path,
        )

    assert resultado.codigo_retorno == CodigoRetorno.ERRO
    assert chamadas == ["validar_entrada", "normalizar"]
    assert len(resultado.erros) == 1


def test_executar_dry_run_nao_grava_relatorio_nem_manifesto(
    pipeline_mod: Any, cfg_isolada: ConfigGlobal, tmp_path: Path
) -> None:
    """Garante que ``dry_run=True`` nao persiste relatorio nem manifesto."""
    relatorio_path = tmp_path / "logs" / "relatorio_pipeline_01.md"
    manifesto_path = tmp_path / "logs" / "manifesto_execucao.json"

    def _invocar_alerta(spec: Any, config: ConfigGlobal, dry_run: bool = False, **kwargs: Any):
        res = ResultadoEtapa(
            etapa=spec.modulo,
            familia="01",
            codigo_retorno=CodigoRetorno.ALERTA_NAO_BLOQUEANTE,
            mensagem="Aviso de teste",
            dry_run=dry_run,
        )
        res.registrar_alerta("Item pendente", promover_codigo=False)
        return res, 0.01, f"{spec.modulo}.executar()"

    with patch.object(pipeline_mod, "invocar_etapa_modulo", side_effect=_invocar_alerta):
        resultado = pipeline_mod.executar(
            config=cfg_isolada,
            dry_run=True,
            pular=["enriquecer", "extrair_resumos", "verificar_links"],
            caminho_relatorio_override=relatorio_path,
            caminho_manifesto_override=manifesto_path,
            diretorio_raiz_override=tmp_path,
        )

    assert resultado.codigo_retorno == CodigoRetorno.ALERTA_NAO_BLOQUEANTE
    assert resultado.metricas["etapas_puladas"] == 3
    assert not relatorio_path.exists()
    assert not manifesto_path.exists()
