"""Fixtures compartilhadas para testes offline da Família 02."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

from base import ConfigGlobal


@pytest.fixture
def config_triagem_02() -> ConfigGlobal:
    """Retorna configuração isolada em memória para a Família 02."""
    return ConfigGlobal.de_dicionario(
        {
            "ANO_MINIMO_RSL": "2000",
            "ANO_MAXIMO_RSL": "2026",
            "TRIAGEM_CODIGO_PENDENTE": "N/A",
            "TRIAGEM_CODIGO_ANO": "CE01",
            "TRIAGEM_CODIGO_DUPLICADO": "CE02",
        }
    )


@pytest.fixture
def csv_criterios_00(tmp_path: Path) -> Path:
    """Cria catálogo sintético de critérios da Família 00."""
    caminho = tmp_path / "00_criterios_inclusao_exclusao.csv"
    df = pd.DataFrame(
        [
            {"codigo_criterio": "CI01", "tipo": "Inclusão", "rotulo": "Aprovado"},
            {"codigo_criterio": "CE01", "tipo": "Exclusão", "rotulo": "Ano fora"},
            {"codigo_criterio": "CE02", "tipo": "Exclusão", "rotulo": "Duplicado"},
            {"codigo_criterio": "N/A", "tipo": "Em análise", "rotulo": "Pendente"},
        ]
    )
    df.to_csv(caminho, index=False, encoding="utf-8")
    return caminho


@pytest.fixture
def csv_identificacao_unica(tmp_path: Path) -> Path:
    """Cria base sintética de 01_identificacao_unica.csv."""
    caminho = tmp_path / "01_identificacao_unica.csv"
    df = pd.DataFrame(
        [
            {
                "id_ref": "REF001",
                "titulo": "Racismo algoritmico em LLMs na EPT",
                "ano": "2024",
                "veiculo_publicacao": "Revista Brasileira de EPT",
                "doi_ou_url": "https://doi.org/10.1000/ref001",
                "resumo": "Analise critica de vieses em modelos de linguagem.",
            },
            {
                "id_ref": "REF002",
                "titulo": "Artigo historico antigo",
                "ano": "1995",
                "veiculo_publicacao": "Journal A",
                "doi_ou_url": "",
                "resumo": "Estudo anterior a janela.",
            },
            {
                "id_ref": "REF003",
                "titulo": "Registro duplicado residual",
                "ano": "2023",
                "veiculo_publicacao": "Journal B",
                "doi_ou_url": "",
                "resumo": "Resumo valido.",
            },
            {
                "id_ref": "REF004",
                "titulo": "Coletanea sem data",
                "ano": "XXXX",
                "veiculo_publicacao": "Editora X",
                "doi_ou_url": "",
                "resumo": "Biografia dos organizadores deste e-book.",
            },
            {
                "id_ref": "REF005",
                "titulo": "Obra sem resumo",
                "ano": "2025",
                "veiculo_publicacao": "Journal C",
                "doi_ou_url": "",
                "resumo": "N/A",
            },
        ]
    )
    df.to_csv(caminho, index=False, encoding="utf-8")
    return caminho