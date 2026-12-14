"""Testes unitários e integrados para enriquecimento de metadados em cascata."""

import importlib.util
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import MagicMock, patch
import pandas as pd
import requests

# Localiza enriquecer_metadados.py (ou variação) subindo até a raiz do projeto
ARQUIVO_ATUAL = Path(__file__).resolve()
MODULO_ALVO: Path | None = None

for pai in [ARQUIVO_ATUAL.parent.parent, ARQUIVO_ATUAL.parent.parent.parent]:
    candidatos = sorted(pai.rglob("enriquecer_metadados.py"))
    if not candidatos:
        candidatos = sorted(pai.rglob("enriquecer_metadados*.py"))
    if candidatos:
        MODULO_ALVO = candidatos[0]
        break

if MODULO_ALVO is None:
    raise FileNotFoundError(
        "Não foi possível localizar enriquecer_metadados.py no projeto."
    )

# Garante que a pasta do módulo (onde base.py também está) fique no sys.path
sys.path.insert(0, str(MODULO_ALVO.parent))

spec = importlib.util.spec_from_file_location("enriquecer_metadados", MODULO_ALVO)
em = importlib.util.module_from_spec(spec)
sys.modules["enriquecer_metadados"] = em
spec.loader.exec_module(em)


class TestEnriquecerMetadadosCascataEValidacao(unittest.TestCase):
    """Suíte offline e determinística para cascata de APIs e validação cruzada."""

    def setUp(self):
        """Inicializa *mock* HTTP, parâmetros padrão, dados alvo e *fixtures*."""
        self.http_mock = MagicMock()
        self.params_padrao = em.ParametrosEnriquecimento(
            limiar_similaridade=0.80,
            limiar_sem_autor=0.92,
            tolerancia_anos=1,
            timeout_http=5,
            max_resultados_api=5,
            email_contato="teste@rsl.local",
            core_api_key="",
        )

        self.titulo_alvo = "Deep Learning for Automated Systematic Literature Reviews"
        self.autores_alvo = "Silva, João; Santos, Maria"
        self.sobrenome_alvo = "silva"
        self.ano_alvo = "2023"

        # --- Fixtures JSON sintéticas ---
        self.fixture_openalex_completa = {
            "results": [
                {
                    "title": "Deep Learning for Automated Systematic Literature Reviews",
                    "publication_year": 2023,
                    "doi": "https://doi.org/10.1016/j.eswa.2023.120001",
                    "primary_location": {
                        "source": {"display_name": "Expert Systems with Applications"}
                    },
                    "authorships": [
                        {"author": {"display_name": "João Silva"}},
                        {"author": {"display_name": "Maria Santos"}},
                    ],
                }
            ]
        }

        self.fixture_openalex_parcial_sem_doi = {
            "results": [
                {
                    "title": "Deep Learning for Automated Systematic Literature Reviews",
                    "publication_year": 2023,
                    "doi": None,
                    "primary_location": {
                        "source": {"display_name": "Expert Systems with Applications"},
                        "landing_page_url": "",
                    },
                    "authorships": [
                        {"author": {"display_name": "João Silva"}},
                    ],
                }
            ]
        }

        self.fixture_openalex_autor_errado = {
            "results": [
                {
                    "title": "Deep Learning for Automated Systematic Literature Reviews",
                    "publication_year": 2023,
                    "doi": "https://doi.org/10.9999/falso.positivo",
                    "primary_location": {
                        "source": {"display_name": "Journal of Unrelated Studies"}
                    },
                    "authorships": [
                        {"author": {"display_name": "John Doe"}},
                        {"author": {"display_name": "Jane Roe"}},
                    ],
                }
            ]
        }

        self.fixture_crossref_completa = {
            "message": {
                "items": [
                    {
                        "title": [
                            "Deep Learning for Automated Systematic Literature Reviews"
                        ],
                        "DOI": "10.1016/j.eswa.2023.120001",
                        "container-title": ["Expert Systems with Applications"],
                        "issued": {"date-parts": [[2023, 5, 12]]},
                        "author": [
                            {"family": "Silva", "given": "João"},
                            {"family": "Santos", "given": "Maria"},
                        ],
                    }
                ]
            }
        }

        self.fixture_semantic_scholar_completa = {
            "data": [
                {
                    "title": "Deep Learning for Automated Systematic Literature Reviews",
                    "year": 2023,
                    "venue": "Expert Systems with Applications",
                    "externalIds": {"DOI": "10.1016/j.eswa.2023.120001"},
                    "authors": [
                        {"name": "João Silva"},
                        {"name": "Maria Santos"},
                    ],
                }
            ]
        }

    # ------------------------------------------------------------------
    # 1. Testes unitários de validação cruzada (autoria, ano, seriação)
    # ------------------------------------------------------------------

    def test_validacao_aceita_match_com_autor_e_ano_dentro_tolerancia(self):
        """Aceita correspondência com autoria compatível e ano na tolerância."""
        valido = em.validar_match_bibliografico(
            titulo_local=self.titulo_alvo,
            titulo_api=self.titulo_alvo,
            sim_titulo=1.0,
            ano_local="2023",
            ano_api=2024,  # +1 ano dentro de tolerancia_anos=1
            autores_local=self.autores_alvo,
            autores_api=["João Silva"],
        )
        self.assertTrue(valido)

    def test_validacao_rejeita_colisao_homonimo_por_divergencia_autor(self):
        """Rejeita correspondência quando os autores divergem do registro local."""
        valido = em.validar_match_bibliografico(
            titulo_local=self.titulo_alvo,
            titulo_api=self.titulo_alvo,
            sim_titulo=1.0,
            ano_local="2023",
            ano_api=2023,
            autores_local="Silva, João; Santos, Maria",
            autores_api=["John Doe", "Jane Roe"],
        )
        self.assertFalse(valido)

    def test_validacao_rejeita_ano_fora_da_tolerancia(self):
        """Rejeita correspondência quando a diferença de anos excede a tolerância."""
        valido = em.validar_match_bibliografico(
            titulo_local=self.titulo_alvo,
            titulo_api=self.titulo_alvo,
            sim_titulo=1.0,
            ano_local="2023",
            ano_api=2020,  # Diferença de 3 anos (> tolerancia_anos=1)
            autores_local=self.autores_alvo,
            autores_api=["João Silva"],
        )
        self.assertFalse(valido)

    def test_validacao_rejeita_marcadores_seriados_distintos(self):
        """Rejeita títulos semelhantes com partes ou volumes seriados distintos."""
        valido = em.validar_match_bibliografico(
            titulo_local="Systematic Mapping Study - Part 1",
            titulo_api="Systematic Mapping Study - Part 2",
            sim_titulo=0.97,
            ano_local="2023",
            ano_api=2023,
            autores_local=self.autores_alvo,
            autores_api=["João Silva"],
        )
        self.assertFalse(valido)

    def test_validacao_exige_limiar_mais_rigido_quando_sem_autor(self):
        """Rejeita similaridade abaixo de ``limiar_sem_autor`` sem autoria."""
        # Similaridade 0.85 (>= 0.80 base, mas < 0.92 sem autor) deve falhar
        rejeitado = em.validar_match_bibliografico(
            titulo_local=self.titulo_alvo,
            titulo_api="Deep Learning for Automated Literature Reviews",
            sim_titulo=0.85,
            ano_local="2023",
            ano_api=2023,
            autores_local="",
            autores_api=[],
        )
        self.assertFalse(rejeitado)

    # ------------------------------------------------------------------
    # 2. Testes da cascata de APIs (mocks via ClienteHTTPResiliente.get_json)
    # ------------------------------------------------------------------

    def test_cascata_curto_circuita_no_openalex_quando_preenche_tudo(self):
        """Se OpenAlex preenche veículo e link, não deve consultar Crossref nem Semantic Scholar."""
        self.http_mock.get_json.return_value = self.fixture_openalex_completa

        match, apis = em.consultar_apis_cascata(
            http=self.http_mock,
            titulo=self.titulo_alvo,
            autores=self.autores_alvo,
            sobrenome=self.sobrenome_alvo,
            ano_atual="2023",
            link_atual="",
            precisa_veiculo=True,
            precisa_link=True,
            precisa_ano=False,
            params_cfg=self.params_padrao,
        )

        self.assertIsNotNone(match)
        self.assertEqual(apis, ["OpenAlex"])
        self.assertEqual(match["veiculo"], "Expert Systems with Applications")
        self.assertEqual(
            match["doi_ou_url"], "https://doi.org/10.1016/j.eswa.2023.120001"
        )
        self.assertEqual(self.http_mock.get_json.call_count, 1)

    def test_cascata_mescla_metadados_parciais_openalex_com_crossref(self):
        """OpenAlex entrega apenas veículo; cascata deve acionar Crossref para completar o DOI."""

        def roteador_get_json(url, **kwargs):
            """Retorna *fixture* conforme o domínio da API consultada."""
            if "api.openalex.org" in url:
                return self.fixture_openalex_parcial_sem_doi
            if "api.crossref.org" in url:
                return self.fixture_crossref_completa
            return None

        self.http_mock.get_json.side_effect = roteador_get_json

        match, apis = em.consultar_apis_cascata(
            http=self.http_mock,
            titulo=self.titulo_alvo,
            autores=self.autores_alvo,
            sobrenome=self.sobrenome_alvo,
            ano_atual="2023",
            link_atual="",
            precisa_veiculo=True,
            precisa_link=True,
            precisa_ano=False,
            params_cfg=self.params_padrao,
        )

        self.assertIsNotNone(match)
        self.assertEqual(apis, ["OpenAlex", "Crossref"])
        self.assertIn("OpenAlex", str(match["fonte_api"]))
        self.assertIn("Crossref", str(match["fonte_api"]))
        self.assertEqual(match["veiculo"], "Expert Systems with Applications")
        self.assertEqual(
            match["doi_ou_url"], "https://doi.org/10.1016/j.eswa.2023.120001"
        )

    def test_cascata_descarta_falso_positivo_openalex_e_cai_para_crossref(self):
        """OpenAlex retorna homônimo de outro autor; validação bloqueia e Crossref resolve."""

        def roteador_get_json(url, **kwargs):
            """Simula colisão de autoria no OpenAlex e match válido no Crossref."""
            if "api.openalex.org" in url:
                return self.fixture_openalex_autor_errado
            if "api.crossref.org" in url:
                return self.fixture_crossref_completa
            return None

        self.http_mock.get_json.side_effect = roteador_get_json

        match, apis = em.consultar_apis_cascata(
            http=self.http_mock,
            titulo=self.titulo_alvo,
            autores=self.autores_alvo,
            sobrenome=self.sobrenome_alvo,
            ano_atual="2023",
            link_atual="",
            precisa_veiculo=True,
            precisa_link=True,
            precisa_ano=False,
            params_cfg=self.params_padrao,
        )

        self.assertIsNotNone(match)
        self.assertEqual(apis, ["OpenAlex", "Crossref"])
        self.assertEqual(
            match["doi_ou_url"], "https://doi.org/10.1016/j.eswa.2023.120001"
        )

    def test_cascata_sobrevive_a_erro_http_e_alcanca_semantic_scholar(self):
        """Quando OpenAlex lança RequestException e Crossref vem vazio, Semantic Scholar preenche."""

        def roteador_get_json(url, **kwargs):
            """Simula falha HTTP no OpenAlex, vazio no Crossref e match no Semantic Scholar."""
            if "api.openalex.org" in url:
                raise requests.RequestException("Timeout simulado OpenAlex")
            if "api.crossref.org" in url:
                return {"message": {"items": []}}
            if "api.semanticscholar.org" in url:
                return self.fixture_semantic_scholar_completa
            return None

        self.http_mock.get_json.side_effect = roteador_get_json

        match, apis = em.consultar_apis_cascata(
            http=self.http_mock,
            titulo=self.titulo_alvo,
            autores=self.autores_alvo,
            sobrenome=self.sobrenome_alvo,
            ano_atual="2023",
            link_atual="",
            precisa_veiculo=True,
            precisa_link=True,
            precisa_ano=False,
            params_cfg=self.params_padrao,
        )

        self.assertIsNotNone(match)
        self.assertEqual(apis, ["OpenAlex", "Crossref", "Semantic Scholar"])
        self.assertEqual(match["fonte_api"], "Semantic Scholar")
        self.assertEqual(
            match["doi_ou_url"], "https://doi.org/10.1016/j.eswa.2023.120001"
        )

    # ------------------------------------------------------------------
    # 3. Teste integrado de etapa (executar em modo dry_run com CSV temporário)
    # ------------------------------------------------------------------

    @patch.object(em.ClienteHTTPResiliente, "obter_instancia")
    def test_executar_dry_run_enriquece_sem_alterar_disco(self, mock_obter_http):
        """Valida o contrato EtapaPipeline.executar(..., dry_run=True) com fixture CSV temporária.

        Args:
            mock_obter_http: *Mock* do método de classe ``obter_instancia`` de
                ``ClienteHTTPResiliente``.
        """
        self.http_mock.get_json.return_value = self.fixture_openalex_completa
        mock_obter_http.return_value = self.http_mock

        with tempfile.TemporaryDirectory() as tmp_dir:
            csv_entrada = Path(tmp_dir) / "01_identificacao_teste.csv"
            df_teste = pd.DataFrame(
                [
                    {
                        "id_ref": "REF_001",
                        "origem_dados": "Scopus",
                        "titulo": self.titulo_alvo,
                        "autores": self.autores_alvo,
                        "ano": "2023",
                        "veiculo_publicacao": "",
                        "doi_ou_url": "",
                        "resumo": "",
                        "palavras_chave": "",
                    }
                ]
            )
            df_teste.to_csv(csv_entrada, index=False, encoding="utf-8")

            resultado = em.executar(
                dry_run=True,
                entrada=str(csv_entrada),
                forcar_reconsulta=True,
            )

            self.assertEqual(resultado.codigo_retorno, em.CodigoRetorno.SUCESSO)
            self.assertEqual(resultado.metricas["registros_totais"], 1)
            self.assertEqual(resultado.metricas["registros_consultados"], 1)
            self.assertEqual(resultado.metricas["registros_enriquecidos"], 1)
            self.assertEqual(resultado.metricas["registros_pendentes_manual"], 0)


if __name__ == "__main__":
    unittest.main()
