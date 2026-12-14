"""Testes unitários e de integração end-to-end para a Família 01 da RSL."""

from __future__ import annotations

import contextlib
import json
import logging
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import pandas as pd

RAIZ_REPO = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = RAIZ_REPO / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))

import analisar_identificacao
import base
import deduplicar_identificacao
import executar_pipeline_01
import normalizar_csv
import validar_dados


class TestCamadaBase(unittest.TestCase):
    """Valida as funções compartilhadas e contratos do pacote ``scripts/base/``."""

    def test_normalizacao_doi_e_extracao_puro(self) -> None:
        """Verifica canonicalização de DOIs/URLs e extração do DOI puro."""
        casos = [
            (
                "doi:10.1145/3531146.3533088",
                "https://doi.org/10.1145/3531146.3533088",
            ),
            (
                "http://dx.doi.org/10.1007/s00146-023-01650-z",
                "https://doi.org/10.1007/s00146-023-01650-z",
            ),
            ("10.5555/12345678", "https://doi.org/10.5555/12345678"),
        ]
        for bruto, esperado_url in casos:
            norm = base.normalizar_doi_ou_url(bruto)
            self.assertEqual(norm, esperado_url)
            self.assertTrue(base.extrair_doi_puro(norm).startswith("10."))

    def test_limpeza_texto_bibliografico_mojibake_e_jats(self) -> None:
        """Verifica remoção de tags JATS, entidades HTML e *mojibake*."""
        texto_sujo = "<jats:p>ViÃ©s algorÃ­tmico &amp;   educaÃ§Ã£o</jats:p>"
        limpo = base.limpar_texto_bibliografico(texto_sujo)
        self.assertNotIn("<jats:p>", limpo)
        self.assertNotIn("&amp;", limpo)
        self.assertIn("educação", limpo.lower())

    def test_cache_negativo_persistencia_e_invalidacao(self) -> None:
        """Verifica gravação, recarga e invalidação por assinatura em ``CacheNegativo``."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            arq_cache = Path(tmp_dir) / "cache_negativo.json"
            cache = base.CacheNegativo(
                etapa="teste_unit", caminho_arquivo=arq_cache
            )

            assinatura_v1 = base.gerar_assinatura_registro(
                {"titulo": "Obra A", "ano": "2024"}
            )
            assinatura_v2 = base.gerar_assinatura_registro(
                {"titulo": "Obra A", "ano": "2025"}
            )

            self.assertFalse(cache.deve_pular("REF001", assinatura_v1))
            cache.registrar_falha("REF001", assinatura_v1, motivo="sem_match")
            cache.salvar()

            cache_recarregado = base.CacheNegativo(
                etapa="teste_unit", caminho_arquivo=arq_cache
            )
            self.assertTrue(cache_recarregado.deve_pular("REF001", assinatura_v1))
            self.assertFalse(cache_recarregado.deve_pular("REF001", assinatura_v2))

    def test_config_global_cache_e_recarregamento(self) -> None:
        """Verifica leitura tipada, valores padrão e recarga em ``ConfigGlobal``."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            arq_cfg = Path(tmp_dir) / "00_config_global.csv"
            arq_cfg.write_text(
                "id_cfg,cfg_key,cfg_value\n"
                "CFG001,LIMIAR_TESTE,0.85\n"
                "CFG002,MAX_WORKERS,4\n"
                "CFG003,MODO_ATIVO,Sim\n"
                "CFG004,COLUNAS_TESTE,col_a|col_b|col_c\n",
                encoding="utf-8",
            )

            cfg = base.ConfigGlobal(arq_cfg)
            self.assertEqual(cfg.get_float("LIMIAR_TESTE", 0.50), 0.85)
            self.assertEqual(cfg.get_int("MAX_WORKERS", 1), 4)
            self.assertTrue(cfg.get_bool("MODO_ATIVO", False))
            self.assertEqual(
                cfg.get_tuple("COLUNAS_TESTE", ()),
                ("col_a", "col_b", "col_c"),
            )
            self.assertEqual(cfg.get_int("CHAVE_INEXISTENTE", 99), 99)

            arq_cfg.write_text(
                "id_cfg,cfg_key,cfg_value\n"
                "CFG001,LIMIAR_TESTE,0.92\n",
                encoding="utf-8",
            )
            cfg.recarregar()
            self.assertEqual(cfg.get_float("LIMIAR_TESTE", 0.50), 0.92)


class TestInterfaceLogging(unittest.TestCase):
    """Valida a interface unificada de logging (``obter_logger`` e ``pipeline.log``)."""

    def test_obter_logger_grava_arquivo_sem_duplicar_handlers(self) -> None:
        """Verifica idempotência de *handlers*, separadores e escrita em arquivo."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            arq_log = Path(tmp_dir) / "logs" / "pipeline.log"
            nome_logger = "rsl.01.teste_unitario_logger"

            log_instancia_1 = base.obter_logger(
                "teste_unitario_logger",
                familia="01",
                arquivo_log=arq_log,
                nivel_console=logging.CRITICAL,
            )
            qtd_handlers_inicial = len(log_instancia_1.handlers)

            # Segunda chamada com o mesmo nome não deve duplicar handlers
            log_instancia_2 = base.obter_logger(
                "teste_unitario_logger",
                familia="01",
                arquivo_log=arq_log,
                nivel_console=logging.CRITICAL,
            )
            self.assertEqual(log_instancia_1.name, nome_logger)
            self.assertIs(log_instancia_1, log_instancia_2)
            self.assertEqual(
                len(log_instancia_2.handlers), qtd_handlers_inicial
            )

            base.registrar_separador_etapa(
                log_instancia_1,
                "Etapa de Teste Isolada",
                dry_run=True,
            )
            log_instancia_1.info("Mensagem estruturada de auditoria.")
            log_instancia_1.warning("Alerta não-bloqueante simulado.")

            for handler in list(log_instancia_1.handlers):
                handler.flush()
                handler.close()
                log_instancia_1.removeHandler(handler)

            self.assertTrue(arq_log.exists())
            conteudo = arq_log.read_text(encoding="utf-8")
            self.assertIn("[DRY-RUN] Etapa de Teste Isolada", conteudo)
            self.assertIn("Mensagem estruturada de auditoria.", conteudo)
            self.assertIn("Alerta não-bloqueante simulado.", conteudo)


class _AmbienteIsoladoFamilia01Mixin(unittest.TestCase):
    """Fornece diretório temporário com ``datapackage.json`` e CSVs da Família 01."""

    def setUp(self) -> None:
        """Cria estrutura temporária, configuração, ``datapackage.json`` e CSVs."""
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp_dir.name)
        self.dados_dir = self.root / "dados"
        self.logs_dir = self.root / "logs"
        self.figuras_dir = self.root / "figuras"
        self.report_dir = self.root / "report"

        self.dados_dir.mkdir(parents=True)
        self.logs_dir.mkdir(parents=True)
        self.figuras_dir.mkdir(parents=True)
        self.report_dir.mkdir(parents=True)

        self._criar_config_global()
        self._criar_datapackage_minimo()
        self._criar_csvs_iniciais()
        self.config = base.ConfigGlobal(
            self.dados_dir / "00_config_global.csv"
        )

    def tearDown(self) -> None:
        """Remove o diretório temporário criado para o teste."""
        self.tmp_dir.cleanup()

    def _criar_config_global(self) -> None:
        """Grava o CSV mínimo de configuração global no diretório temporário."""
        (self.dados_dir / "00_config_global.csv").write_text(
            "id_cfg,cfg_key,cfg_value\n"
            "CFG001,ANO_MINIMO_VALIDO,2000\n"
            "CFG002,ANO_MAXIMO_VALIDO,2026\n"
            "CFG003,ANALISE_TOP_N_PADRAO,10\n"
            "CFG004,ANALISE_TOP_N_LEXICO,15\n",
            encoding="utf-8",
        )

    def _criar_datapackage_minimo(self) -> None:
        """Grava um descritor ``datapackage.json`` mínimo para os recursos da Família 01."""
        dp = {
            "name": "rsl-test",
            "resources": [
                {
                    "name": "00_criterios_inclusao_exclusao",
                    "path": "dados/00_criterios_inclusao_exclusao.csv",
                    "schema": {
                        "fields": [
                            {"name": "codigo_criterio"},
                            {"name": "tipo"},
                            {"name": "descricao"},
                        ]
                    },
                },
                {
                    "name": "00_base_busca",
                    "path": "dados/00_base_busca.csv",
                    "schema": {
                        "fields": [
                            {"name": "base_busca"},
                            {"name": "acesso_restrito"},
                            {"name": "ativa"},
                        ]
                    },
                },
                {
                    "name": "00_string_busca",
                    "path": "dados/00_string_busca.csv",
                    "schema": {
                        "fields": [
                            {"name": "string_busca"},
                            {"name": "expressao_booleana"},
                            {"name": "idioma"},
                            {"name": "ativa"},
                        ]
                    },
                },
                {
                    "name": "01_identificacao_bruta",
                    "path": "dados/01_identificacao_bruta.csv",
                    "schema": {
                        "fields": [
                            {"name": "id_ref"},
                            {"name": "data_coleta"},
                            {"name": "base_busca"},
                            {"name": "string_busca"},
                            {"name": "titulo"},
                            {"name": "autores"},
                            {"name": "ano"},
                            {"name": "veiculo_publicacao"},
                            {"name": "doi_ou_url"},
                            {"name": "resumo"},
                            {"name": "origem_dados"},
                        ]
                    },
                },
                {
                    "name": "01_identificacao_unica",
                    "path": "dados/01_identificacao_unica.csv",
                    "schema": {
                        "fields": [
                            {"name": "id_ref"},
                            {"name": "data_coleta"},
                            {"name": "base_busca"},
                            {"name": "string_busca"},
                            {"name": "titulo"},
                            {"name": "autores"},
                            {"name": "ano"},
                            {"name": "veiculo_publicacao"},
                            {"name": "doi_ou_url"},
                            {"name": "resumo"},
                            {"name": "origem_dados"},
                            {"name": "bases_encontradas"},
                            {"name": "ids_duplicados_agrupados"},
                        ]
                    },
                },
                {
                    "name": "01_identificacao_completa",
                    "path": "dados/01_identificacao_completa.csv",
                    "schema": {
                        "fields": [
                            {"name": "id_ref"},
                            {"name": "data_coleta"},
                            {"name": "base_busca"},
                            {"name": "string_busca"},
                            {"name": "titulo"},
                            {"name": "autores"},
                            {"name": "ano"},
                            {"name": "veiculo_publicacao"},
                            {"name": "doi_ou_url"},
                            {"name": "resumo"},
                            {"name": "origem_dados"},
                        ]
                    },
                },
                {
                    "name": "01_deduplicacao_log",
                    "path": "dados/01_deduplicacao_log.csv",
                    "schema": {
                        "fields": [
                            {"name": "id_ref_duplicado"},
                            {"name": "id_ref_canonico"},
                            {"name": "tipo_duplicata"},
                            {"name": "base_duplicado"},
                            {"name": "base_canonico"},
                            {"name": "regra_match"},
                            {"name": "similaridade_titulo"},
                            {"name": "titulo_duplicado"},
                            {"name": "titulo_canonico"},
                        ]
                    },
                },
            ],
        }
        (self.root / "datapackage.json").write_text(
            json.dumps(dp, ensure_ascii=False, indent=2), encoding="utf-8"
        )

    def _criar_csvs_iniciais(self) -> None:
        """Popula os CSVs de referência e identificação bruta do cenário de teste."""
        pd.DataFrame(
            [
                {
                    "codigo_criterio": "ci-1",
                    "tipo": "inclusao",
                    "descricao": "Estudos sobre LLM e vies",
                }
            ]
        ).to_csv(
            self.dados_dir / "00_criterios_inclusao_exclusao.csv", index=False
        )

        pd.DataFrame(
            [
                {
                    "base_busca": "OpenAlex",
                    "acesso_restrito": "Não",
                    "ativa": "Sim",
                },
                {
                    "base_busca": "SciELO",
                    "acesso_restrito": "Não",
                    "ativa": "Sim",
                },
            ]
        ).to_csv(self.dados_dir / "00_base_busca.csv", index=False)

        pd.DataFrame(
            [
                {
                    "string_busca": "STR01",
                    "expressao_booleana": "LLM AND bias",
                    "idioma": "Inglês",
                    "ativa": "Sim",
                }
            ]
        ).to_csv(self.dados_dir / "00_string_busca.csv", index=False)

        # REF001 e REF002 são duplicatas pelo mesmo DOI (inter-bases); REF003 é obra distinta
        pd.DataFrame(
            [
                {
                    "id_ref": "ref-1",
                    "data_coleta": "2026-01-10",
                    "base_busca": "OpenAlex",
                    "string_busca": "STR01",
                    "titulo": "Algorithmic Bias in Large Language Models",
                    "autores": "Silva, J.; Santos, M.",
                    "ano": "2024.0",
                    "veiculo_publicacao": "AI & Society",
                    "doi_ou_url": "doi:10.1007/s00146-024-0001-x",
                    "resumo": (
                        "Este artigo analisa o vies algoritmico em modelos de "
                        "linguagem aplicados a educacao profissional."
                    ),
                    "origem_dados": "online",
                },
                {
                    "id_ref": "2",
                    "data_coleta": "2026-01-11",
                    "base_busca": "SciELO",
                    "string_busca": "STR01",
                    "titulo": "Algorithmic Bias in Large Language Models",
                    "autores": "Silva, J.",
                    "ano": "2024",
                    "veiculo_publicacao": "",
                    "doi_ou_url": "https://doi.org/10.1007/s00146-024-0001-x",
                    "resumo": "",
                    "origem_dados": "arquivo_fonte",
                },
                {
                    "id_ref": "REF003",
                    "data_coleta": "2026-01-12",
                    "base_busca": "OpenAlex",
                    "string_busca": "STR01",
                    "titulo": (
                        "Racismo Algorítmico e Educação Profissional e "
                        "Tecnológica"
                    ),
                    "autores": "Oliveira, A.",
                    "ano": "2025",
                    "veiculo_publicacao": "Revista Brasileira de EPT",
                    "doi_ou_url": "https://doi.org/10.1590/rbept.2025.01",
                    "resumo": (
                        "Investigacao critica sobre impactos raciais de "
                        "sistemas automatizados no ensino tecnico."
                    ),
                    "origem_dados": "Manual",
                },
            ]
        ).to_csv(self.dados_dir / "01_identificacao_bruta.csv", index=False)

    @contextlib.contextmanager
    def _aplicar_patches_ambiente(self):
        """Redireciona caminhos globais dos módulos para o diretório temporário."""
        dp_path = self.root / "datapackage.json"
        arq_log_pipeline = self.logs_dir / "pipeline.log"

        with contextlib.ExitStack() as stack:
            patches = [
                patch.object(base, "DIRETORIO_RAIZ", self.root),
                patch.object(base, "DATAPACKAGE_PATH", dp_path),
                patch.object(base, "PASTA_DADOS", self.dados_dir),
                patch.object(base, "PASTA_LOGS", self.logs_dir),
                patch.object(base, "PASTA_FIGURAS", self.figuras_dir),
                patch.object(base, "PASTA_REPORT", self.report_dir),
                patch.object(base, "ARQUIVO_LOG_PADRAO", arq_log_pipeline),
                patch.object(
                    base,
                    "ARQUIVO_CONFIG_GLOBAL",
                    self.dados_dir / "00_config_global.csv",
                ),
                patch.object(
                    base,
                    "ARQUIVO_IDENTIFICACAO_BRUTA_PADRAO",
                    self.dados_dir / "01_identificacao_bruta.csv",
                ),
                patch.object(
                    base,
                    "ARQUIVO_IDENTIFICACAO_UNICA_PADRAO",
                    self.dados_dir / "01_identificacao_unica.csv",
                ),
                patch.object(
                    base,
                    "ARQUIVO_IDENTIFICACAO_COMPLETA_PADRAO",
                    self.dados_dir / "01_identificacao_completa.csv",
                ),
                patch.object(
                    base,
                    "ARQUIVO_DEDUP_LOG_PADRAO",
                    self.dados_dir / "01_deduplicacao_log.csv",
                ),
                patch.object(
                    base,
                    "ARQUIVO_MANIFESTO_PADRAO",
                    self.logs_dir / "manifesto_execucao.json",
                ),
                patch.object(base.io_datapackage, "DIRETORIO_RAIZ", self.root),
                patch.object(
                    base.io_datapackage, "DATAPACKAGE_PATH", dp_path
                ),
                patch.object(normalizar_csv, "PASTA_DADOS", self.dados_dir),
                patch.object(normalizar_csv, "PASTA_LOGS", self.logs_dir),
                patch.object(
                    deduplicar_identificacao, "DIRETORIO_RAIZ", self.root
                ),
                patch.object(
                    deduplicar_identificacao,
                    "ARQUIVO_IDENTIFICACAO_BRUTA_PADRAO",
                    self.dados_dir / "01_identificacao_bruta.csv",
                ),
                patch.object(
                    deduplicar_identificacao,
                    "ARQUIVO_IDENTIFICACAO_UNICA_PADRAO",
                    self.dados_dir / "01_identificacao_unica.csv",
                ),
                patch.object(
                    deduplicar_identificacao,
                    "ARQUIVO_LOG_CSV_PADRAO",
                    self.dados_dir / "01_deduplicacao_log.csv",
                ),
                patch.object(
                    deduplicar_identificacao,
                    "ARQUIVO_RELATORIO_MD",
                    self.logs_dir / "relatorio_deduplicacao_prisma.md",
                ),
                patch.object(validar_dados, "DIRETORIO_RAIZ", self.root),
                patch.object(
                    validar_dados,
                    "ARQUIVO_LOG",
                    self.logs_dir / "relatorio_validacao.md",
                ),
                patch.object(
                    analisar_identificacao, "PASTA_DADOS", self.dados_dir
                ),
                patch.object(
                    analisar_identificacao, "PASTA_LOGS", self.logs_dir
                ),
                patch.object(
                    analisar_identificacao, "PASTA_FIGURAS", self.figuras_dir
                ),
                patch.object(
                    analisar_identificacao, "PASTA_REPORT", self.report_dir
                ),
                patch.object(
                    analisar_identificacao,
                    "ARQUIVO_IDENTIFICACAO_BRUTA_PADRAO",
                    self.dados_dir / "01_identificacao_bruta.csv",
                ),
                patch.object(
                    analisar_identificacao,
                    "ARQUIVO_IDENTIFICACAO_COMPLETA_PADRAO",
                    self.dados_dir / "01_identificacao_completa.csv",
                ),
                patch.object(
                    analisar_identificacao,
                    "ARQUIVO_DEDUP_LOG_PADRAO",
                    self.dados_dir / "01_deduplicacao_log.csv",
                ),
                patch.object(
                    executar_pipeline_01, "PASTA_DADOS", self.dados_dir
                ),
                patch.object(
                    executar_pipeline_01, "PASTA_LOGS", self.logs_dir
                ),
                patch.object(
                    executar_pipeline_01,
                    "ARQUIVO_CONFIG_GLOBAL",
                    self.dados_dir / "00_config_global.csv",
                ),
                patch.object(
                    executar_pipeline_01,
                    "ARQUIVO_IDENTIFICACAO_BRUTA_PADRAO",
                    self.dados_dir / "01_identificacao_bruta.csv",
                ),
                patch.object(
                    executar_pipeline_01,
                    "ARQUIVO_IDENTIFICACAO_UNICA_PADRAO",
                    self.dados_dir / "01_identificacao_unica.csv",
                ),
                patch.object(
                    executar_pipeline_01,
                    "ARQUIVO_IDENTIFICACAO_COMPLETA_PADRAO",
                    self.dados_dir / "01_identificacao_completa.csv",
                ),
                patch.object(
                    executar_pipeline_01,
                    "ARQUIVO_DEDUP_LOG_PADRAO",
                    self.dados_dir / "01_deduplicacao_log.csv",
                ),
                patch.object(
                    executar_pipeline_01,
                    "RELATORIO_ORQUESTRADOR",
                    self.logs_dir / "relatorio_pipeline_01.md",
                ),
                patch.object(
                    executar_pipeline_01,
                    "ARQUIVO_MANIFESTO_PADRAO",
                    self.logs_dir / "manifesto_execucao.json",
                ),
            ]
            for p in patches:
                stack.enter_context(p)
            yield


class TestIntegracaoPipelineFamilia01(_AmbienteIsoladoFamilia01Mixin):
    """Testa o fluxo normalizar -> deduplicar -> validar via contrato EtapaPipeline."""

    def test_fluxo_normalizar_deduplicar_e_validar(self) -> None:
        """Executa normalização, deduplicação e validação em sequência."""
        with self._aplicar_patches_ambiente():
            # 1. Normalização via contrato EtapaPipeline
            res_norm = normalizar_csv.executar(
                config=self.config, dry_run=False
            )
            self.assertIsInstance(res_norm, base.ResultadoEtapa)
            self.assertEqual(
                res_norm.codigo_retorno, base.CodigoRetorno.SUCESSO
            )

            df_bruta_norm = pd.read_csv(
                self.dados_dir / "01_identificacao_bruta.csv", dtype=str
            )
            self.assertEqual(
                list(df_bruta_norm["id_ref"]), ["REF001", "REF002", "REF003"]
            )
            self.assertEqual(df_bruta_norm.loc[0, "ano"], "2024")
            self.assertEqual(
                df_bruta_norm.loc[0, "doi_ou_url"],
                "https://doi.org/10.1007/s00146-024-0001-x",
            )

            # 2. Deduplicação via contrato EtapaPipeline
            res_dedup = deduplicar_identificacao.executar(
                config=self.config, dry_run=False
            )
            self.assertIsInstance(res_dedup, base.ResultadoEtapa)
            self.assertIn(
                res_dedup.codigo_retorno,
                (
                    base.CodigoRetorno.SUCESSO,
                    base.CodigoRetorno.ALERTA_NAO_BLOQUEANTE,
                ),
            )

            df_unica = pd.read_csv(
                self.dados_dir / "01_identificacao_unica.csv", dtype=str
            ).fillna("")
            df_log = pd.read_csv(
                self.dados_dir / "01_deduplicacao_log.csv", dtype=str
            ).fillna("")

            self.assertEqual(len(df_unica), 2)
            self.assertEqual(len(df_log), 1)
            self.assertEqual(df_log.loc[0, "id_ref_duplicado"], "REF002")
            self.assertEqual(df_log.loc[0, "id_ref_canonico"], "REF001")
            self.assertEqual(df_log.loc[0, "tipo_duplicata"], "INTER_BASES")

            # 3. Validação FAIR e referencial (até Família 01)
            res_val = validar_dados.executar(
                config=self.config,
                dry_run=False,
                familia="01",
                pos_enriquecimento=False,
            )
            self.assertIsInstance(res_val, base.ResultadoEtapa)
            self.assertEqual(
                res_val.codigo_retorno, base.CodigoRetorno.SUCESSO
            )
            self.assertTrue(
                (self.logs_dir / "relatorio_validacao.md").exists()
            )


class TestAnaliseEOrquestracaoFamilia01(_AmbienteIsoladoFamilia01Mixin):
    """Valida a análise PRISMA/bibliométrica e o orquestrador da Família 01."""

    def test_analisar_identificacao_dry_run_e_geracao_artefatos(self) -> None:
        """Verifica ``dry_run=True`` sem artefatos e geração real de saídas."""
        with self._aplicar_patches_ambiente():
            normalizar_csv.executar(config=self.config, dry_run=False)
            deduplicar_identificacao.executar(
                config=self.config, dry_run=False
            )

            # Simula a base completa a partir da base única deduplicada
            df_unica = pd.read_csv(
                self.dados_dir / "01_identificacao_unica.csv", dtype=str
            ).fillna("")
            df_unica["doi"] = df_unica["doi_ou_url"]
            df_unica["url"] = df_unica["doi_ou_url"]
            df_unica.to_csv(
                self.dados_dir / "01_identificacao_completa.csv", index=False
            )

            # Execução em modo --dry-run não deve gravar relatório nem figuras
            res_dry = analisar_identificacao.executar(
                config=self.config, dry_run=True
            )
            self.assertEqual(res_dry.metricas["registros_brutos"], 3)
            self.assertEqual(res_dry.metricas["registros_unicos"], 2)
            self.assertEqual(res_dry.metricas["duplicatas_removidas"], 1)
            self.assertFalse(
                (self.report_dir / "analise_familia_01.md").exists()
            )
            self.assertEqual(list(self.figuras_dir.glob("01_*.png")), [])

            # Execução real gera CSVs, figuras e relatório Markdown
            res_real = analisar_identificacao.executar(
                config=self.config, dry_run=False
            )
            self.assertIn(
                res_real.codigo_retorno,
                (
                    base.CodigoRetorno.SUCESSO,
                    base.CodigoRetorno.ALERTA_NAO_BLOQUEANTE,
                ),
            )
            self.assertTrue(
                (self.report_dir / "analise_familia_01.md").exists()
            )
            self.assertTrue(
                (self.dados_dir / "resumo_01_prisma_bases.csv").exists()
            )
            self.assertGreater(res_real.metricas["figuras_geradas"], 0)

    def test_orquestrador_pipeline_01_offline_e_manifesto(self) -> None:
        """Verifica execução *offline* do orquestrador, relatório e manifesto."""
        with self._aplicar_patches_ambiente():
            # Prepara 01_identificacao_completa.csv para etapas posteriores ao enriquecimento offline
            df_bruta = pd.read_csv(
                self.dados_dir / "01_identificacao_bruta.csv", dtype=str
            ).fillna("")
            df_comp = df_bruta.iloc[[0, 2]].copy()
            df_comp["id_ref"] = ["REF001", "REF003"]
            df_comp["ano"] = ["2024", "2025"]
            df_comp["doi_ou_url"] = [
                "https://doi.org/10.1007/s00146-024-0001-x",
                "https://doi.org/10.1590/rbept.2025.01",
            ]
            df_comp["origem_dados"] = ["online", "Manual"]
            df_comp.to_csv(
                self.dados_dir / "01_identificacao_completa.csv", index=False
            )

            res_orq = executar_pipeline_01.executar(
                config=self.config,
                dry_run=False,
                offline=True,
                pular=["auditar_fp", "deduplicar_corpus"],
                silencioso=True,
            )

            self.assertIsInstance(res_orq, base.ResultadoEtapa)
            self.assertNotEqual(
                res_orq.codigo_retorno, base.CodigoRetorno.ERRO
            )
            # 3 etapas de rede puladas por --offline + 2 etapas em --pular = 5 puladas
            self.assertEqual(res_orq.metricas["etapas_puladas"], 5)
            self.assertTrue(
                (self.logs_dir / "relatorio_pipeline_01.md").exists()
            )
            self.assertTrue(
                (self.logs_dir / "manifesto_execucao.json").exists()
            )

            manifesto_dados = json.loads(
                (self.logs_dir / "manifesto_execucao.json").read_text(
                    encoding="utf-8"
                )
            )
            self.assertEqual(manifesto_dados["familia"], "01")
            self.assertIn("etapas", manifesto_dados)


if __name__ == "__main__":
    unittest.main()
