#!/usr/bin/env python3
"""Suíte de testes unitários isolados para normalização e matching bibliográfico.

Valida as primitivas puras dos submódulos compartilhados ``base.normalizacao_campos``
e ``base.matching_bibliografico``:
    - Reparo de *mojibake* (UTF-8 interpretado como Latin-1/CP1252) sem corrupção.
    - Higienização de HTML/JATS, entidades HTML, espaços e sentinelas nulas.
    - Extração e canonicalização de identificadores DOI e URLs HTTP(S).
    - Normalização estrita de anos de publicação (1900–2099 ou ``XXXX``).
    - Remoção de diacríticos, normalização lexical e chaves de prefixo sem artigos.
    - Detecção de marcadores seriados (partes, volumes, capítulos, edições).
    - Extração de sobrenomes em formatos diretos, invertidos e múltiplos.
    - Cálculo de similaridade entre títulos, detecção de idioma e radicais lexicais.
"""

from __future__ import annotations

from pathlib import Path
import sys
import unittest

# Garante que a pasta scripts/ (onde o pacote base/ reside) esteja no sys.path
ARQUIVO_ATUAL = Path(__file__).resolve()
for pai in (ARQUIVO_ATUAL.parent.parent, ARQUIVO_ATUAL.parent.parent.parent):
    if (pai / "base" / "__init__.py").exists():
        if str(pai) not in sys.path:
            sys.path.insert(0, str(pai))
        break

from base.matching_bibliografico import (  # noqa: E402
    calcular_similaridade_titulos,
    chave_prefixo_titulo,
    detectar_idioma_predominante,
    extrair_marcadores_seriados,
    extrair_radicais_lexicais,
    extrair_sobrenomes,
    normalizar_texto_comparacao,
    normalizar_url_canonica,
    remover_acentos,
)
from base.normalizacao_campos import (  # noqa: E402
    extrair_doi_puro,
    limpar_texto_bibliografico,
    normalizar_ano,
    normalizar_doi_ou_url,
    reparar_mojibake,
)


class TestNormalizacaoCampos(unittest.TestCase):
    """Testes unitários para ``base.normalizacao_campos``."""

    def test_reparar_mojibake_converte_utf8_duplo_e_preserva_texto_limpo(self) -> None:
        """Verifica reparo de *mojibake* e preservação de strings UTF-8 válidas."""
        corrompido = "EducaÃ§Ã£o Profissional e TecnolÃ³gica: anÃ¡lise social"
        esperado = "Educação Profissional e Tecnológica: análise social"
        self.assertEqual(reparar_mojibake(corrompido), esperado)

        # Texto já válido em UTF-8 não deve sofrer alterações
        valido = "Inteligência Artificial e Racismo Algorítmico na Educação"
        self.assertEqual(reparar_mojibake(valido), valido)
        self.assertEqual(reparar_mojibake(""), "")

    def test_limpar_texto_bibliografico_remove_html_entidades_e_sentinelas(self) -> None:
        """Verifica remoção de tags/entidades HTML, espaços extras e sentinelas."""
        bruto = "<p>Análise de <i>Large Language Models</i> &amp; Viés\n\tRacial</p>"
        self.assertEqual(
            limpar_texto_bibliografico(bruto),
            "Análise de Large Language Models & Viés Racial",
        )

        for sentinela in ("N/A", "nan", "None", "NULL", "undefined", "   "):
            with self.subTest(sentinela=sentinela):
                self.assertEqual(limpar_texto_bibliografico(sentinela), "")

        self.assertEqual(limpar_texto_bibliografico(None), "")  # type: ignore[arg-type]

    def test_extrair_doi_puro_e_normalizar_doi_ou_url(self) -> None:
        """Verifica extração de DOI puro e canonicalização de DOI ou URL."""
        self.assertEqual(
            extrair_doi_puro("https://doi.org/10.1590/0102-311X00123423."),
            "10.1590/0102-311x00123423",
        )
        self.assertEqual(
            extrair_doi_puro("(DOI: 10.1145/3531146.3533083);"),
            "10.1145/3531146.3533083",
        )
        # Parênteses internos balanceados no sufixo do DOI devem ser preservados
        self.assertEqual(
            extrair_doi_puro("(10.1002/(SICI)1097-4571(1999)50:12)"),
            "10.1002/(sici)1097-4571(1999)50:12",
        )
        self.assertEqual(extrair_doi_puro("https://scielo.br/artigo/123"), "")

        self.assertEqual(
            normalizar_doi_ou_url("doi: 10.1016/j.eswa.2023.120001"),
            "https://doi.org/10.1016/j.eswa.2023.120001",
        )
        self.assertEqual(
            normalizar_doi_ou_url("  https://arxiv.org/abs/2305.10403  "),
            "https://arxiv.org/abs/2305.10403",
        )
        self.assertEqual(normalizar_doi_ou_url("N/A"), "")

    def test_normalizar_ano_aceita_seculos_20_21_e_sentinela_xxxx(self) -> None:
        """Verifica normalização de anos válidos, ``XXXX`` e rejeição de inválidos."""
        self.assertEqual(normalizar_ano("2024"), "2024")
        self.assertEqual(normalizar_ano("Publicado em 1998."), "1998")
        self.assertEqual(normalizar_ano("xxxx"), "XXXX")
        self.assertEqual(normalizar_ano("XXXX"), "XXXX")

        for invalido in ("1899", "2100", "23", "s.d.", "N/A", ""):
            with self.subTest(invalido=invalido):
                self.assertEqual(normalizar_ano(invalido), "")


class TestMatchingBibliografico(unittest.TestCase):
    """Testes unitários para ``base.matching_bibliografico``."""

    def test_remover_acentos_e_normalizar_texto_comparacao(self) -> None:
        """Verifica remoção de acentos e normalização para comparação textual."""
        self.assertEqual(
            remover_acentos("Ação Afirmativa, Étnico-Racial & Educação"),
            "Acao Afirmativa, Etnico-Racial & Educacao",
        )
        self.assertEqual(
            normalizar_texto_comparacao("Racismo Algorítmico: desafios!"),
            "racismo algoritmico  desafios",
        )
        self.assertEqual(normalizar_texto_comparacao(None), "")

    def test_chave_prefixo_titulo_ignora_artigos_iniciais(self) -> None:
        """Verifica que prefixos de título ignoram artigos iniciais em EN e PT."""
        c1 = chave_prefixo_titulo("The Algorithmic Bias in Education", tamanho=20)
        c2 = chave_prefixo_titulo("Algorithmic Bias in Education", tamanho=20)
        self.assertEqual(c1, c2)
        self.assertEqual(c1, "algorithmic bias in ")

        c_pt1 = chave_prefixo_titulo("O Racismo Estrutural nas Escolas", tamanho=18)
        c_pt2 = chave_prefixo_titulo("Racismo Estrutural nas Escolas", tamanho=18)
        self.assertEqual(c_pt1, c_pt2)

    def test_extrair_marcadores_seriados_distingue_partes_e_volumes(self) -> None:
        """Verifica extração e distinção de marcadores seriados em títulos."""
        m_parte_1 = extrair_marcadores_seriados("Algoritmos e Justiça Social - Parte I")
        m_parte_2 = extrair_marcadores_seriados("Algoritmos e Justiça Social - Parte II")
        self.assertEqual(m_parte_1, {"parte i"})
        self.assertEqual(m_parte_2, {"parte ii"})
        self.assertNotEqual(m_parte_1, m_parte_2)

        m_vol = extrair_marcadores_seriados("Anais do Congresso, Vol. 3 (2023)")
        self.assertIn("vol  3", m_vol)
        self.assertIn("2023", m_vol)

    def test_extrair_sobrenomes_suporta_formatos_invertidos_e_diretos(self) -> None:
        """Verifica extração de sobrenomes válidos em múltiplos formatos de autor."""
        autores_inv = "SILVA, João Pedro; Almeida, Maria Clara"
        self.assertEqual(extrair_sobrenomes(autores_inv), {"silva", "almeida"})

        autores_dir = "Ruha Benjamin and Safiya Umoja Noble"
        self.assertEqual(extrair_sobrenomes(autores_dir), {"benjamin", "noble"})

        # Sobrenomes muito curtos (< 3 caracteres) são descartados
        self.assertEqual(extrair_sobrenomes("Li, Wei; Oliveira, Ana"), {"oliveira"})
        self.assertEqual(extrair_sobrenomes(""), set())

    def test_calcular_similaridade_titulos(self) -> None:
        """Verifica similaridade entre títulos idênticos, distintos e abaixo do mínimo."""
        t1 = "Algorithmic Racism in Large Language Models"
        t2 = "Algorithmic Racism in Large Language Models!"
        self.assertEqual(calcular_similaridade_titulos(t1, t2), 1.0)

        t_diferente = "Quantum Computing for Climate Modeling"
        self.assertLess(calcular_similaridade_titulos(t1, t_diferente), 0.45)

        # Respeita tamanho mínimo exigido
        self.assertEqual(
            calcular_similaridade_titulos("Curto", "Curto", tamanho_minimo=10),
            0.0,
        )

    def test_normalizar_url_canonica(self) -> None:
        """Verifica canonicalização de URLs com caminho e rejeição de raiz/DOI."""
        self.assertEqual(
            normalizar_url_canonica("HTTP://www.Scielo.br/j/es/a/12345/"),
            "scielo.br/j/es/a/12345",
        )
        # Domínio raiz sem caminho específico deve retornar vazio
        self.assertEqual(normalizar_url_canonica("https://www.scielo.br/"), "")
        self.assertEqual(normalizar_url_canonica("10.1590/1234"), "")

    def test_detectar_idioma_predominante_e_extrair_radicais(self) -> None:
        """Verifica detecção de idioma predominante e extração de radicais lexicais."""
        self.assertEqual(
            detectar_idioma_predominante(
                "A systematic analysis of algorithmic bias in the education system"
            ),
            "en",
        )
        self.assertEqual(
            detectar_idioma_predominante(
                "Uma análise social sobre o racismo algorítmico na educação"
            ),
            "pt_es",
        )
        self.assertEqual(detectar_idioma_predominante(""), "desconhecido")

        radicais = extrair_radicais_lexicais(
            "Racismo algorítmico na educação profissional em 2024"
        )
        self.assertIn("racis", radicais)
        self.assertIn("algor", radicais)
        self.assertIn("profi", radicais)
        self.assertNotIn("educa", radicais)
        self.assertIn("2024", radicais)
        # Stopwords e tokens curtos (< 3 chars) não devem estar presentes
        self.assertNotIn("na", radicais)
        self.assertNotIn("em", radicais)


if __name__ == "__main__":
    unittest.main()
