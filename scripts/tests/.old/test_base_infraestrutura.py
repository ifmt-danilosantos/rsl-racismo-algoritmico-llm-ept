#!/usr/bin/env python3
"""Suíte de testes unitários isolados para a infraestrutura compartilhada de execução.

Valida os submódulos ``base.etapa_protocolo``, ``base.http_client``, ``base.logger``
e ``base.manifesto_execucao`` completamente offline utilizando diretórios temporários
(``tempfile.TemporaryDirectory``) e simulações HTTP (``unittest.mock``):
    - Ciclo de vida de ``ResultadoEtapa``, códigos de retorno (``SUCESSO``,
      ``ERRO_BLOQUEANTE``, ``ALERTA_NAO_BLOQUEANTE``), formatação Markdown e
      invocação segura via ``invocar_etapa_segura``.
    - Resiliência de ``ClienteHTTPResiliente`` (retries com backoff exponencial em
      HTTP 429, respeito a ``Retry-After``, parsing de ``get_json`` e falha
      definitiva após esgotar tentativas).
    - Inicialização de logging em arquivo e silenciamento de console via
      ``configurar_modo_json`` (``base.logger``).
    - Rastreabilidade, cálculo de SHA-256 de artefatos e histórico rotacionado em
      ``ManifestoExecucao``.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

import requests

# Garante que a pasta scripts/ (onde o pacote base/ reside) esteja no sys.path
ARQUIVO_ATUAL = Path(__file__).resolve()
for pai in (ARQUIVO_ATUAL.parent.parent, ARQUIVO_ATUAL.parent.parent.parent):
    if (pai / "base" / "__init__.py").exists():
        if str(pai) not in sys.path:
            sys.path.insert(0, str(pai))
        break

from base.config_global import ConfigGlobal  # noqa: E402
from base.etapa_protocolo import (  # noqa: E402
    CodigoRetorno,
    ResultadoEtapa,
    invocar_etapa_segura,
)
from base.http_client import ClienteHTTPResiliente  # noqa: E402
import base.logger as base_logger  # noqa: E402
from base.logger import (  # noqa: E402
    configurar_modo_json,
    inicializar_logging,
    obter_logger,
    registrar_separador_etapa,
)
from base.manifesto_execucao import (  # noqa: E402
    ManifestoExecucao,
    calcular_sha256_arquivo,
    coletar_ambiente_execucao,
    coletar_inventario_arquivos,
)


class TestEtapaProtocolo(unittest.TestCase):
    """Testes unitários para ``base.etapa_protocolo``."""

    def setUp(self) -> None:
        """Cria diretório temporário e ``00_config_global.csv`` vazio de teste."""
        self._tmp_dir = tempfile.TemporaryDirectory()
        self.raiz = Path(self._tmp_dir.name)
        arq_cfg = self.raiz / "00_config_global.csv"
        arq_cfg.write_text("cfg_key,cfg_value\n", encoding="utf-8")
        self.config = ConfigGlobal(arq_cfg)

    def tearDown(self) -> None:
        """Remove o diretório temporário criado no ``setUp``."""
        self._tmp_dir.cleanup()

    def test_resultado_etapa_promove_codigo_e_formata_markdown(self) -> None:
        """Verifica promoção de códigos de retorno, serialização e resumo Markdown."""
        res = ResultadoEtapa(etapa="01.teste_etapa", familia="01", dry_run=True)
        self.assertEqual(res.codigo_retorno, CodigoRetorno.SUCESSO)

        res.registrar_metrica("registros_lidos", 42)
        res.registrar_artefato(self.raiz / "dados" / "saida.csv")
        res.registrar_alerta("Campo opcional ausente em 2 linhas.", promover_codigo=True)
        self.assertEqual(res.codigo_retorno, CodigoRetorno.ALERTA_NAO_BLOQUEANTE)

        # Um erro deve promover ALERTA_NAO_BLOQUEANTE para ERRO_BLOQUEANTE
        res.registrar_erro("Falha de validação crítica.")
        self.assertEqual(res.codigo_retorno, CodigoRetorno.ERRO_BLOQUEANTE)

        payload = res.to_dict()
        self.assertEqual(payload["etapa"], "01.teste_etapa")
        self.assertEqual(payload["metricas"]["registros_lidos"], 42)
        self.assertEqual(len(payload["alertas"]), 1)
        self.assertEqual(len(payload["erros"]), 1)

        md = res.formatar_resumo_markdown()
        self.assertIn("01.teste_etapa", md)
        self.assertIn("42", md)

    def test_invocar_etapa_segura_captura_excecoes_e_preenche_duracao(self) -> None:
        """Verifica execução normal, duração e conversão de exceções em erro."""
        def etapa_ok(cfg: ConfigGlobal, dry_run: bool = False) -> ResultadoEtapa:
            """Simula etapa concluída com sucesso."""
            r = ResultadoEtapa(etapa="01.ok", familia="01", dry_run=dry_run)
            r.registrar_metrica("processados", 10)
            return r

        res_ok = invocar_etapa_segura(
            etapa_ok,
            etapa="01.ok",
            familia="01",
            config=self.config,
            dry_run=True,
        )
        self.assertEqual(res_ok.codigo_retorno, CodigoRetorno.SUCESSO)
        self.assertGreaterEqual(res_ok.duracao_segundos, 0.0)

        def etapa_falha_rede(cfg: ConfigGlobal, dry_run: bool = False) -> ResultadoEtapa:
            """Simula falha de conexão de rede."""
            raise requests.ConnectionError("Timeout simulado na API externa")

        res_rede = invocar_etapa_segura(
            etapa_falha_rede,
            etapa="01.rede",
            familia="01",
            config=self.config,
        )
        self.assertEqual(res_rede.codigo_retorno, CodigoRetorno.ERRO_BLOQUEANTE)
        self.assertTrue(any("Timeout simulado" in e for e in res_rede.erros))

        def etapa_falha_generica(cfg: ConfigGlobal, dry_run: bool = False) -> ResultadoEtapa:
            """Simula falha de validação de dados."""
            raise ValueError("Coluna obrigatória inexistente")

        res_err = invocar_etapa_segura(
            etapa_falha_generica,
            etapa="01.dados",
            familia="01",
            config=self.config,
        )
        self.assertEqual(res_err.codigo_retorno, CodigoRetorno.ERRO_BLOQUEANTE)
        self.assertGreaterEqual(len(res_err.erros), 1)


class TestClienteHTTPResiliente(unittest.TestCase):
    """Testes unitários para ``base.http_client`` sem acesso real à rede."""

    @staticmethod
    def _criar_resposta(
        status_code: int,
        payload: dict | None = None,
        headers: dict[str, str] | None = None,
    ) -> requests.Response:
        """Constrói uma instância ``requests.Response`` simulada para testes.

        Args:
            status_code: Código HTTP da resposta simulada.
            payload: Dicionário opcional serializado como corpo JSON.
            headers: Cabeçalhos HTTP adicionais da resposta.

        Returns:
            Resposta ``requests.Response`` configurada com URL, status,
            cabeçalhos e conteúdo.
        """
        resp = requests.Response()
        resp.status_code = status_code
        resp.url = "https://api.exemplo.org/works"
        resp.headers.update(headers or {})
        if payload is not None:
            resp._content = json.dumps(payload).encode("utf-8")
            resp.headers.setdefault("Content-Type", "application/json")
        else:
            resp._content = b""
        return resp

    def test_get_json_faz_retry_em_429_e_retorna_json_na_tentativa_seguinte(self) -> None:
        """Verifica *retry* em HTTP 429 com espera e retorno JSON válido."""
        cliente = ClienteHTTPResiliente(
            timeout_padrao=5,
            max_tentativas=3,
            backoff_base=0.01,
            email_contato="teste@instituicao.edu.br",
        )
        self.addCleanup(cliente.fechar)

        resp_429 = self._criar_resposta(429, headers={"Retry-After": "0"})
        resp_200 = self._criar_resposta(200, payload={"status": "ok", "total": 3})

        with (
            mock.patch.object(
                cliente._sessao,
                "request",
                side_effect=[resp_429, resp_200],
            ) as mock_req,
            mock.patch("base.http_client.time.sleep") as mock_sleep,
        ):
            dados = cliente.get_json("https://api.exemplo.org/works", params={"q": "rsl"})

        self.assertEqual(dados, {"status": "ok", "total": 3})
        self.assertEqual(mock_req.call_count, 2)
        self.assertTrue(mock_sleep.called)

        
    def test_get_json_propaga_connection_error_quando_esgota_tentativas(self) -> None:
        """Verifica propagação de ``ConnectionError`` ao esgotar tentativas."""
        cliente = ClienteHTTPResiliente(
            timeout_padrao=5,
            max_tentativas=2,
            backoff_base=0.01,
        )
        self.addCleanup(cliente.fechar)

        with (
            mock.patch.object(
                cliente._sessao,
                "request",
                side_effect=requests.ConnectionError("Falha de socket simulada"),
            ) as mock_req,
            mock.patch("base.http_client.time.sleep"),
        ):
            with self.assertRaises(requests.ConnectionError):
                cliente.get_json("https://api.exemplo.org/works")

        self.assertEqual(mock_req.call_count, 2)


class TestLoggerEManifestoExecucao(unittest.TestCase):
    """Testes unitários para ``base.logger`` e ``base.manifesto_execucao``."""

    def setUp(self) -> None:
        """Cria diretório temporário para testes de *logging* e manifesto."""
        self._tmp_dir = tempfile.TemporaryDirectory()
        self.raiz = Path(self._tmp_dir.name)

    def tearDown(self) -> None:
        """Fecha e remove *handlers* do logger ``rsl`` e limpa o diretório."""
        for handler in list(logging.getLogger("rsl").handlers):
            handler.close()
            logging.getLogger("rsl").removeHandler(handler)
        self._tmp_dir.cleanup()

    def test_inicializar_logging_grava_arquivo_e_configura_modo_json(self) -> None:
        """Verifica gravação em arquivo, separador e ajuste de console em ``--json``."""
        arq_log = self.raiz / "logs" / "teste_pipeline.log"
        inicializar_logging(
            arquivo_log=arq_log,
            nivel_console="INFO",
            nivel_arquivo="INFO",
            forcar_reconfiguracao=True,
        )
        logger = obter_logger("01.teste_logger", familia="01")
        registrar_separador_etapa(logger, "Etapa de Teste", dry_run=True)

        # Ativar modo JSON deve elevar o console para ERROR sem interromper o arquivo
        configurar_modo_json(True)
        if base_logger._HANDLER_CONSOLE is not None:
            self.assertEqual(base_logger._HANDLER_CONSOLE.level, logging.ERROR)

        logger.info("Mensagem de auditoria registrada apenas em arquivo durante --json")
        configurar_modo_json(False)
        if base_logger._HANDLER_CONSOLE is not None:
            self.assertEqual(base_logger._HANDLER_CONSOLE.level, logging.INFO)

        for handler in logging.getLogger("rsl").handlers:
            handler.flush()

        self.assertTrue(arq_log.exists())
        conteudo_log = arq_log.read_text(encoding="utf-8")
        self.assertIn("Etapa de Teste", conteudo_log)
        self.assertIn("Mensagem de auditoria registrada apenas em arquivo durante --json", conteudo_log)

    def test_manifesto_execucao_calcula_hashes_e_rotaciona_historico(self) -> None:
        """Verifica hashes SHA-256, inventário, persistência e rotação de histórico."""
        arq_entrada = self.raiz / "dados" / "entrada.csv"
        arq_saida = self.raiz / "dados" / "saida.csv"
        arq_entrada.parent.mkdir(parents=True, exist_ok=True)
        arq_entrada.write_text("id_ref,titulo\nREF_001,Estudo 1\n", encoding="utf-8")
        arq_saida.write_text("id_ref,titulo,doi\nREF_001,Estudo 1,10.1000/xyz\n", encoding="utf-8")

        sha_entrada = calcular_sha256_arquivo(arq_entrada)
        self.assertIsNotNone(sha_entrada)
        self.assertEqual(len(sha_entrada or ""), 64)
        self.assertIsNone(calcular_sha256_arquivo(self.raiz / "inexistente.csv"))

        ambiente = coletar_ambiente_execucao()
        self.assertIn("python_versao", ambiente)

        inventario = coletar_inventario_arquivos([arq_entrada, self.raiz / "ausente.csv"])
        self.assertEqual(len(inventario), 2)
        self.assertTrue(inventario[0]["existe"])
        self.assertFalse(inventario[1]["existe"])

        caminho_manifesto = self.raiz / "logs" / "manifesto_execucao.json"

        # Gera 3 execuções com limite_historico=2 para validar retenção
        for idx in range(3):
            manifesto = ManifestoExecucao(
                familia="01",
                orquestrador="orquestrar_identificacao.py",
                argumentos_cli={"dry_run": False, "execucao": idx},
                caminho_manifesto=caminho_manifesto,
            )
            manifesto.registrar_entradas([arq_entrada])
            manifesto.registrar_etapa(
                chave="01.enriquecer",
                nome="Enriquecimento",
                status="SUCESSO",
                codigo_retorno=0,
                duracao_segundos=0.15,
            )
            manifesto.registrar_saidas([arq_saida])
            dados_salvos = manifesto.finalizar_e_salvar(
                status_geral="SUCESSO",
                limite_historico=2,
            )

        self.assertTrue(caminho_manifesto.exists())
        conteudo_disco = json.loads(caminho_manifesto.read_text(encoding="utf-8"))
        self.assertEqual(conteudo_disco["schema_version"], "1.0.0")
        self.assertEqual(conteudo_disco["ultima_execucao"]["status_geral"], "SUCESSO")
        self.assertEqual(len(conteudo_disco["historico_execucoes"]), 2)

        entradas_por_nome = {
            Path(item["caminho"]).name: item
            for item in dados_salvos["artefatos_entrada"]
        }
        self.assertIn("entrada.csv", entradas_por_nome)
        self.assertEqual(entradas_por_nome["entrada.csv"]["sha256"], sha_entrada)
        self.assertEqual(len(dados_salvos["etapas_executadas"]), 1)


if __name__ == "__main__":
    unittest.main()
