"""Testes unitários e de integração end-to-end para a Família 01 da RSL."""

from __future__ import annotations

import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import pandas as pd

RAIZ_REPO = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = RAIZ_REPO / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))

import base
import deduplicar_identificacao
import normalizar_csv
import validar_dados


class TestCamadaBase(unittest.TestCase):
    """Valida as funções compartilhadas do pacote ``scripts/base/``."""

    def test_normalizacao_doi_e_extracao_puro(self) -> None:
        casos = [
            ("doi:10.1145/3531146.3533088", "https://doi.org/10.1145/3531146.3533088"),
            ("http://dx.doi.org/10.1007/s00146-023-01650-z", "https://doi.org/10.1007/s00146-023-01650-z"),
            ("10.5555/12345678", "https://doi.org/10.5555/12345678"),
        ]
        for bruto, esperado_url in casos:
            norm = base.normalizar_doi_ou_url(bruto)
            self.assertEqual(norm, esperado_url)
            self.assertTrue(base.extrair_doi_puro(norm).startswith("10."))

    def test_limpeza_texto_bibliografico_mojibake_e_jats(self) -> None:
        texto_sujo = "<jats:p>ViÃ©s algorÃ­tmico &amp;   educaÃ§Ã£o</jats:p>"
        limpo = base.limpar_texto_bibliografico(texto_sujo)
        self.assertNotIn("<jats:p>", limpo)
        self.assertNotIn("&amp;", limpo)
        self.assertIn("educação", limpo.lower())

    def test_cache_negativo_persistencia_e_invalidacao(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            arq_cache = Path(tmp_dir) / "cache_negativo.json"
            cache = base.CacheNegativo(etapa="teste_unit", caminho_arquivo=arq_cache)

            assinatura_v1 = base.gerar_assinatura_registro({"titulo": "Obra A", "ano": "2024"})
            assinatura_v2 = base.gerar_assinatura_registro({"titulo": "Obra A", "ano": "2025"})

            self.assertFalse(cache.deve_pular("REF001", assinatura_v1))
            cache.registrar_falha("REF001", assinatura_v1, motivo="sem_match")
            cache.salvar()

            cache_recarregado = base.CacheNegativo(etapa="teste_unit", caminho_arquivo=arq_cache)
            self.assertTrue(cache_recarregado.deve_pular("REF001", assinatura_v1))
            self.assertFalse(cache_recarregado.deve_pular("REF001", assinatura_v2))
            
    def test_config_global_cache_e_recarregamento(self) -> None:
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

            # Atualiza o arquivo e força recarregamento
            arq_cfg.write_text(
                "id_cfg,cfg_key,cfg_value\n"
                "CFG001,LIMIAR_TESTE,0.92\n",
                encoding="utf-8",
            )
            cfg.recarregar()
            self.assertEqual(cfg.get_float("LIMIAR_TESTE", 0.50), 0.92)


class TestIntegracaoPipelineFamilia01(unittest.TestCase):
    """Testa o fluxo normalizar -> deduplicar -> validar em ambiente isolado."""

    def setUp(self) -> None:
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp_dir.name)
        self.dados_dir = self.root / "dados"
        self.logs_dir = self.root / "logs"
        self.dados_dir.mkdir(parents=True)
        self.logs_dir.mkdir(parents=True)

        self._criar_datapackage_minimo()
        self._criar_csvs_iniciais()

    def tearDown(self) -> None:
        self.tmp_dir.cleanup()

    def _criar_datapackage_minimo(self) -> None:
        dp = {
            "name": "rsl-test",
            "resources": [
                {
                    "name": "00_criterios_inclusao_exclusao",
                    "path": "dados/00_criterios_inclusao_exclusao.csv",
                    "schema": {"fields": [{"name": "codigo_criterio"}, {"name": "tipo"}, {"name": "descricao"}]},
                },
                {
                    "name": "00_base_busca",
                    "path": "dados/00_base_busca.csv",
                    "schema": {"fields": [{"name": "base_busca"}, {"name": "acesso_restrito"}, {"name": "ativa"}]},
                },
                {
                    "name": "00_string_busca",
                    "path": "dados/00_string_busca.csv",
                    "schema": {"fields": [{"name": "string_busca"}, {"name": "expressao_booleana"}, {"name": "idioma"}, {"name": "ativa"}]},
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
        pd.DataFrame(
            [{"codigo_criterio": "ci-1", "tipo": "inclusao", "descricao": "Estudos sobre LLM e vies"}]
        ).to_csv(self.dados_dir / "00_criterios_inclusao_exclusao.csv", index=False)

        pd.DataFrame(
            [
                {"base_busca": "OpenAlex", "acesso_restrito": "Não", "ativa": "Sim"},
                {"base_busca": "SciELO", "acesso_restrito": "Não", "ativa": "Sim"},
            ]
        ).to_csv(self.dados_dir / "00_base_busca.csv", index=False)

        pd.DataFrame(
            [{"string_busca": "STR01", "expressao_booleana": "LLM AND bias", "idioma": "Inglês", "ativa": "Sim"}]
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
                    "resumo": "Este artigo analisa o vies algoritmico em modelos de linguagem aplicados a educacao profissional.",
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
                    "titulo": "Racismo Algorítmico e Educação Profissional e Tecnológica",
                    "autores": "Oliveira, A.",
                    "ano": "2025",
                    "veiculo_publicacao": "Revista Brasileira de EPT",
                    "doi_ou_url": "https://doi.org/10.1590/rbept.2025.01",
                    "resumo": "Investigacao critica sobre impactos raciais de sistemas automatizados no ensino tecnico.",
                    "origem_dados": "Manual",
                },
            ]
        ).to_csv(self.dados_dir / "01_identificacao_bruta.csv", index=False)

    def test_fluxo_normalizar_deduplicar_e_validar(self) -> None:
        dp_path = self.root / "datapackage.json"

        with (
            patch.object(base, "DIRETORIO_RAIZ", self.root),
            patch.object(base, "DATAPACKAGE_PATH", dp_path),
            patch.object(base, "PASTA_DADOS", self.dados_dir),
            patch.object(base, "PASTA_LOGS", self.logs_dir),
            patch.object(base.io_datapackage, "DIRETORIO_RAIZ", self.root),
            patch.object(base.io_datapackage, "DATAPACKAGE_PATH", dp_path),
            patch.object(normalizar_csv, "PASTA_DADOS", self.dados_dir),
            patch.object(normalizar_csv, "PASTA_LOGS", self.logs_dir),
            patch.object(deduplicar_identificacao, "DIRETORIO_RAIZ", self.root),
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
        ):
            # 1. Normalização
            normalizar_csv.main()

            df_bruta_norm = pd.read_csv(
                self.dados_dir / "01_identificacao_bruta.csv", dtype=str
            )
            self.assertEqual(list(df_bruta_norm["id_ref"]), ["REF001", "REF002", "REF003"])
            self.assertEqual(df_bruta_norm.loc[0, "ano"], "2024")
            self.assertEqual(
                df_bruta_norm.loc[0, "doi_ou_url"],
                "https://doi.org/10.1007/s00146-024-0001-x",
            )

            # 2. Deduplicação
            with patch.object(sys, "argv", ["deduplicar_identificacao.py"]):
                deduplicar_identificacao.main()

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
            validar_dados.validar_repositorio(
                diretorio_dados="dados",
                familia="01",
                pos_enriquecimento=False,
            )
            self.assertTrue((self.logs_dir / "relatorio_validacao.md").exists())


if __name__ == "__main__":
    unittest.main()
