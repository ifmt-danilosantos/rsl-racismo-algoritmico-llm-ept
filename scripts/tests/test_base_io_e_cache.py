#!/usr/bin/env python3
"""Suíte de testes unitários isolados para E/S atômica, Frictionless e cache negativo.

Valida os submódulos compartilhados ``base.io_datapackage``, ``base.cache_negativo``
e ``base.config_global`` completamente offline utilizando diretórios temporários
(``tempfile.TemporaryDirectory``):
    - Resolução de recursos e esquemas de colunas a partir de ``datapackage.json``.
    - Extração de restrições (``enum``, ``required``, ``pattern``) e normalização de
      valores por vocabulário controlado (correspondência exata, sem acento e aliases).
    - Escrita atômica de CSV e texto sem deixar arquivos temporários residuais.
    - Criação de snapshots pré-escrita com deduplicação por hash e retenção máxima
      de versões.
    - Geração determinística de assinaturas SHA-256 de registros bibliográficos.
    - Persistência, consulta, purga/expiração por TTL e remoção manual de entradas no
      ``CacheNegativo``.
    - Leitura tipada, cache por ``mtime`` e retrocompatibilidade (``.get()``) em
      ``ConfigGlobal`` (esquema ``cfg_key,cfg_value``).
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

import pandas as pd

# Garante que a pasta scripts/ (onde o pacote base/ reside) esteja no sys.path
ARQUIVO_ATUAL = Path(__file__).resolve()
for pai in (ARQUIVO_ATUAL.parent.parent, ARQUIVO_ATUAL.parent.parent.parent):
    if (pai / "base" / "__init__.py").exists():
        if str(pai) not in sys.path:
            sys.path.insert(0, str(pai))
        break

import base.io_datapackage as io_dp  # noqa: E402
from base.cache_negativo import CacheNegativo, gerar_assinatura_registro  # noqa: E402
from base.config_global import ConfigGlobal  # noqa: E402
from base.io_datapackage import (  # noqa: E402
    criar_snapshot_pre_escrita,
    normalizar_valor_por_enum,
    obter_esquema_datapackage,
    obter_restricoes_recurso,
    resolver_recurso_datapackage,
    salvar_csv_atomico,
    salvar_texto_atomico,
)


class TestIoDatapackage(unittest.TestCase):
    """Testes unitários para ``base.io_datapackage``."""

    def setUp(self) -> None:
        """Cria diretório temporário e ``datapackage.json`` de teste."""
        self._tmp_dir = tempfile.TemporaryDirectory()
        self.raiz = Path(self._tmp_dir.name)
        self.dp_path = self.raiz / "datapackage.json"

        contrato = {
            "name": "rsl-teste",
            "resources": [
                {
                    "name": "01_identificacao_unica",
                    "path": "dados/01_identificacao_unica.csv",
                    "schema": {
                        "fields": [
                            {
                                "name": "id_ref",
                                "type": "string",
                                "constraints": {
                                    "required": True,
                                    "pattern": "^REF_[0-9]{3,}$",
                                },
                            },
                            {
                                "name": "base_busca",
                                "type": "string",
                                "constraints": {
                                    "required": True,
                                    "enum": [
                                        "SciELO",
                                        "Portal CAPES",
                                        "OpenAlex",
                                        "Semantic Scholar",
                                    ],
                                },
                            },
                            {"name": "titulo", "type": "string"},
                            {"name": "ano", "type": "string"},
                        ]
                    },
                }
            ],
        }
        self.dp_path.write_text(json.dumps(contrato, ensure_ascii=False), encoding="utf-8")

    def tearDown(self) -> None:
        """Remove o diretório temporário criado no ``setUp``."""
        self._tmp_dir.cleanup()

    def test_resolver_recurso_e_obter_esquema_datapackage(self) -> None:
        """Verifica resolução de caminho, extração de campos e uso de *fallback*."""
        caminho = resolver_recurso_datapackage(
            "01_identificacao_unica",
            datapackage_path=self.dp_path,
            diretorio_raiz=self.raiz,
        )
        self.assertEqual(caminho, (self.raiz / "dados" / "01_identificacao_unica.csv").resolve())

        esquema = obter_esquema_datapackage(
            "01_identificacao_unica",
            datapackage_path=self.dp_path,
        )
        self.assertIsInstance(esquema, list)
        self.assertEqual(esquema, ["id_ref", "base_busca", "titulo", "ano"])

        # Recurso inexistente deve usar o fallback quando fornecido
        fallback = self.raiz / "dados" / "reserva.csv"
        caminho_fb = resolver_recurso_datapackage(
            "recurso_inexistente",
            fallback=fallback,
            datapackage_path=self.dp_path,
            diretorio_raiz=self.raiz,
        )
        self.assertEqual(caminho_fb, fallback.resolve())

    def test_obter_restricoes_e_normalizar_valor_por_enum(self) -> None:
        """Verifica leitura de restrições e normalização por ``enum`` e *aliases*."""
        restricoes = obter_restricoes_recurso(
            "01_identificacao_unica",
            datapackage_path=self.dp_path,
        )
        self.assertIn("base_busca", restricoes)
        enum_bases = restricoes["base_busca"]["enum"]
        self.assertIn("Portal CAPES", enum_bases)

        # Correspondência case-insensitive
        self.assertEqual(
            normalizar_valor_por_enum("scielo", enum_bases),
            "SciELO",
        )
        # Correspondência por alias explícito
        self.assertEqual(
            normalizar_valor_por_enum(
                "capes",
                enum_bases,
                aliases={"capes": "Portal CAPES"},
            ),
            "Portal CAPES",
        )
        # Valor fora do vocabulário sem alias é preservado para posterior auditoria de schema
        self.assertEqual(
            normalizar_valor_por_enum("Base Desconhecida", enum_bases),
            "Base Desconhecida",
        )

    def test_salvar_csv_e_texto_atomico_sem_arquivos_temporarios_residuais(self) -> None:
        """Verifica persistência atômica de CSV e texto sem sobras ``*.tmp``."""
        destino_csv = self.raiz / "dados" / "saida.csv"
        df = pd.DataFrame(
            [
                {"id_ref": "REF_001", "titulo": "Estudo A"},
                {"id_ref": "REF_002", "titulo": "Estudo B"},
            ]
        )

        salvar_csv_atomico(df, destino_csv, criar_backup=False)
        self.assertTrue(destino_csv.exists())
        arquivos_tmp = list(destino_csv.parent.glob("*.tmp"))
        self.assertEqual(arquivos_tmp, [])

        df_lido = pd.read_csv(destino_csv, dtype=str)
        self.assertEqual(len(df_lido), 2)
        self.assertEqual(df_lido.iloc[0]["id_ref"], "REF_001")

        destino_txt = self.raiz / "logs" / "relatorio.txt"
        salvar_texto_atomico("Linha 1\nLinha 2\n", destino_txt)
        self.assertTrue(destino_txt.exists())
        self.assertEqual(destino_txt.read_text(encoding="utf-8"), "Linha 1\nLinha 2\n")

    def test_snapshot_pre_escrita_deduplica_conteudo_e_aplica_retencao(self) -> None:
        """Verifica deduplicação de *snapshots* iguais e limite de retenção."""
        pasta_dados_tmp = self.raiz / "dados"
        pasta_hist_tmp = pasta_dados_tmp / ".historico"
        destino_csv = pasta_dados_tmp / "01_identificacao_unica.csv"

        df1 = pd.DataFrame([{"id_ref": "REF_001", "titulo": "Versao 1"}])
        df2 = pd.DataFrame([{"id_ref": "REF_001", "titulo": "Versao 2"}])
        df3 = pd.DataFrame([{"id_ref": "REF_001", "titulo": "Versao 3"}])

        with (
            mock.patch.object(io_dp, "PASTA_DADOS", pasta_dados_tmp),
            mock.patch.object(io_dp, "BACKUP_PRE_ESCRITA_ATIVO", True),
            mock.patch.object(
                io_dp,
                "BACKUP_PRE_ESCRITA_ARQUIVOS",
                {"01_identificacao_unica.csv"},
            ),
        ):
            # 1ª escrita cria o arquivo inicial
            salvar_csv_atomico(df1, destino_csv, criar_backup=False)
            self.assertFalse(pasta_hist_tmp.exists())

            # 1º snapshot (salva Versao 1) e sobrescreve com Versao 2
            snap1 = criar_snapshot_pre_escrita(
                destino_csv, pasta_historico=pasta_hist_tmp, max_versoes=2
            )
            self.assertIsNotNone(snap1)
            salvar_csv_atomico(df2, destino_csv, criar_backup=False)

            # 2º snapshot (salva Versao 2)
            snap2 = criar_snapshot_pre_escrita(
                destino_csv, pasta_historico=pasta_hist_tmp, max_versoes=2
            )
            self.assertIsNotNone(snap2)

            # Tentar criar snapshot novamente sem alterar destino_csv (ainda Versao 2) deve retornar None
            snap_dup = criar_snapshot_pre_escrita(
                destino_csv, pasta_historico=pasta_hist_tmp, max_versoes=2
            )
            self.assertIsNone(snap_dup)

            # Sobrescreve com Versao 3 e cria 3º snapshot -> retenção mantém apenas os 2 últimos
            salvar_csv_atomico(df3, destino_csv, criar_backup=False)
            snap3 = criar_snapshot_pre_escrita(
                destino_csv, pasta_historico=pasta_hist_tmp, max_versoes=2
            )
            self.assertIsNotNone(snap3)
            snapshots = sorted(pasta_hist_tmp.glob("01_identificacao_unica_*.csv"))
            self.assertEqual(len(snapshots), 2)


class TestCacheNegativoEConfigGlobal(unittest.TestCase):
    """Testes unitários para ``base.cache_negativo`` e ``base.config_global``."""

    def setUp(self) -> None:
        """Cria diretório temporário para testes de cache e configuração."""
        self._tmp_dir = tempfile.TemporaryDirectory()
        self.raiz = Path(self._tmp_dir.name)

    def tearDown(self) -> None:
        """Remove o diretório temporário criado no ``setUp``."""
        self._tmp_dir.cleanup()

    def test_gerar_assinatura_registro_deterministica_e_sensivel_a_mudancas(self) -> None:
        """Verifica invariância a ordem/caixa/espaços e sensibilidade a alterações."""
        sig1 = gerar_assinatura_registro(
            {
                "titulo": "  Racismo Algorítmico na Educação ",
                "autores": "Silva, João",
                "ano": "2023",
            }
        )
        # Mesmos dados com ordem diferente de chaves, espaços extras e caixa alta
        sig2 = gerar_assinatura_registro(
            {
                "ano": " 2023 ",
                "autores": "SILVA, JOÃO",
                "titulo": "racismo algorítmico na educação",
            }
        )
        sig_alterada = gerar_assinatura_registro(
            {
                "titulo": "Racismo Algorítmico na Educação",
                "autores": "Silva, João",
                "ano": "2024",
            }
        )

        self.assertEqual(sig1, sig2)
        self.assertEqual(len(sig1), 64)
        self.assertNotEqual(sig1, sig_alterada)

    def test_cache_negativo_persiste_invalida_por_assinatura_e_expira_ttl(self) -> None:
        """Verifica persistência em disco, invalidação por assinatura, TTL e limpeza."""
        caminho_cache = self.raiz / "cache" / "blacklist.json"
        cache = CacheNegativo(
            etapa="01.enriquecer_metadados",
            ativo=True,
            ttl_dias=30,
            arquivo_cache=caminho_cache,
        )

        sig_inicial = gerar_assinatura_registro(
            {"titulo": "Artigo Sem Indexacao", "autores": "Autor X", "ano": "2022"}
        )
        cache.registrar_falha(
            id_ref="REF_010",
            assinatura=sig_inicial,
            motivo="nao_encontrado_em_nenhuma_api",
        )
        cache.salvar()

        # Recarrega do disco para validar persistência
        cache_recarregado = CacheNegativo(
            etapa="01.enriquecer_metadados",
            ativo=True,
            ttl_dias=30,
            arquivo_cache=caminho_cache,
        )
        self.assertTrue(cache_recarregado.deve_pular("REF_010", sig_inicial))

        # Se o título/autor for corrigido (nova assinatura), o cache não deve pular
        sig_corrigida = gerar_assinatura_registro(
            {"titulo": "Artigo Indexado Corrigido", "autores": "Autor X", "ano": "2022"}
        )
        self.assertFalse(cache_recarregado.deve_pular("REF_010", sig_corrigida))

        # Registra entrada expirada além do TTL de 30 dias usando timestamp_utc explícito
        data_antiga = datetime.now(timezone.utc) - timedelta(days=45)
        cache_recarregado.registrar_falha(
            id_ref="REF_011",
            assinatura=sig_inicial,
            motivo="expirado_teste",
            timestamp_utc=data_antiga,
        )
        self.assertFalse(cache_recarregado.deve_pular("REF_011", sig_inicial))
        removidos = cache_recarregado.purgar_expirados()
        self.assertGreaterEqual(removidos, 1)

        # Limpeza manual de um registro ativo
        cache_recarregado.limpar_registro("REF_010")
        self.assertFalse(cache_recarregado.deve_pular("REF_010", sig_inicial))

    def test_config_global_getters_tipados_e_compatibilidade_get(self) -> None:
        """Verifica *getters* tipados e fallback de ``ConfigGlobal.get``."""
        arq_cfg = self.raiz / "00_config_global.csv"
        df_cfg = pd.DataFrame(
            [
                {"cfg_key": "EMAIL_CONTATO", "cfg_value": "pesquisador@instituicao.edu.br"},
                {"cfg_key": "MAX_WORKERS", "cfg_value": "8"},
                {"cfg_key": "LIMIAR_SIMILARIDADE", "cfg_value": "0.88"},
                {"cfg_key": "CACHE_ATIVO", "cfg_value": "Sim"},
                {"cfg_key": "BASES_ATIVAS", "cfg_value": "SciELO | OpenAlex | Crossref"},
            ]
        )
        df_cfg.to_csv(arq_cfg, index=False, encoding="utf-8")

        cfg = ConfigGlobal(arq_cfg)
        self.assertEqual(cfg.get_str("EMAIL_CONTATO"), "pesquisador@instituicao.edu.br")
        self.assertEqual(cfg.get("EMAIL_CONTATO"), "pesquisador@instituicao.edu.br")
        self.assertEqual(cfg.get("CHAVE_INEXISTENTE", "padrao"), "padrao")
        self.assertEqual(cfg.get_int("MAX_WORKERS", 4), 8)
        self.assertAlmostEqual(cfg.get_float("LIMIAR_SIMILARIDADE", 0.5), 0.88)
        self.assertTrue(cfg.get_bool("CACHE_ATIVO", False))
        self.assertEqual(
            cfg.get_tuple("BASES_ATIVAS", ()),
            ("SciELO", "OpenAlex", "Crossref"),
        )


if __name__ == "__main__":
    unittest.main()
