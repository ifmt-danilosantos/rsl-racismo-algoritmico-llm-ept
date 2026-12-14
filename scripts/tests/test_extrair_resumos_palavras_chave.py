"""Testes unitários e de integração isolada para ``extrair_resumos_palavras_chave.py``."""

from __future__ import annotations

import json
from pathlib import Path
import sys
from typing import Any
from unittest.mock import MagicMock

from bs4 import BeautifulSoup
import pandas as pd
import pytest
import requests

SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from base import (
    CacheNegativo,
    CodigoRetorno,
    ConfigGlobal,
    limpar_texto_bibliografico,
    obter_esquema_datapackage as _obter_esquema_base,
    resolver_recurso_datapackage as _resolver_recurso_base,
)
import extrair_resumos_palavras_chave as mod


class _FakeHttpClient:
    """Cliente HTTP simulado em memória sem acesso à rede."""

    def __init__(
        self,
        json_responses: dict[str, Any] | None = None,
        raw_responses: dict[str, Any] | None = None,
        raise_on_json: Exception | None = None,
        raise_on_req: Exception | None = None,
    ) -> None:
        """Inicializa mapas de resposta e exceções simuladas para o cliente."""
        self.json_responses = json_responses or {}
        self.raw_responses = raw_responses or {}
        self.raise_on_json = raise_on_json
        self.raise_on_req = raise_on_req
        self.chamadas_json: list[tuple[str, dict[str, Any]]] = []
        self.chamadas_req: list[tuple[str, str, dict[str, Any]]] = []

    def get_json(
        self,
        url: str,
        *,
        params: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
        timeout: int | float | None = None,
    ) -> dict[str, Any] | None:
        """Retorna payload JSON simulado para a URL informada."""
        self.chamadas_json.append((url, dict(params or {})))
        if self.raise_on_json is not None:
            raise self.raise_on_json
        for chave, payload in self.json_responses.items():
            if chave in url:
                return payload
        return None

    def requisitar(
        self,
        metodo: str,
        url: str,
        **kwargs: Any,
    ) -> Any:
        """Retorna resposta simulada (com ou sem atributos de stream)."""
        self.chamadas_req.append((metodo, url, kwargs))
        if self.raise_on_req is not None:
            raise self.raise_on_req
        for chave, resp in self.raw_responses.items():
            if chave in url:
                return resp
        resp_padrao = MagicMock()
        resp_padrao.status_code = 404
        resp_padrao.headers = {"Content-Type": "text/html"}
        resp_padrao.iter_content.return_value = []
        return resp_padrao


@pytest.fixture
def ambiente_isolado(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> dict[str, Path]:
    """Cria estrutura temporária para ``datapackage.json``, CSVs, blacklist e logs.

    Args:
        tmp_path: Diretório temporário fornecido pelo *fixture* do ``pytest``.
        monkeypatch: Utilitário do ``pytest`` para redirecionar caminhos e
            funções do módulo em teste.

    Returns:
        Dicionário mapeando nomes lógicos aos respectivos ``Path`` temporários.
    """
    pasta_dados = tmp_path / "dados"
    pasta_logs = tmp_path / "logs"
    pasta_protocolo = tmp_path / "protocolo"
    pasta_dados.mkdir(parents=True, exist_ok=True)
    pasta_logs.mkdir(parents=True, exist_ok=True)
    pasta_protocolo.mkdir(parents=True, exist_ok=True)

    arq_entrada = pasta_dados / "01_identificacao_bruta_enriquecido.csv"
    arq_saida = pasta_dados / "01_identificacao_completa.csv"
    arq_triagem = pasta_dados / "02_triagem_decisao.csv"
    arq_blacklist = pasta_protocolo / "blacklist_enriquecimento.json"
    arq_relatorio = pasta_logs / "relatorio_resumos.md"
    datapackage = tmp_path / "datapackage.json"

    datapackage_payload = {
        "resources": [
            {
                "name": "01_identificacao_bruta_enriquecido",
                "path": "dados/01_identificacao_bruta_enriquecido.csv",
                "schema": {
                    "fields": [
                        {"name": "id_ref"},
                        {"name": "titulo"},
                        {"name": "autores"},
                        {"name": "ano"},
                        {"name": "doi_ou_url"},
                        {"name": "resumo"},
                        {"name": "palavras_chave"},
                    ]
                },
            },
            {
                "name": "01_identificacao_completa",
                "path": "dados/01_identificacao_completa.csv",
                "schema": {
                    "fields": [
                        {"name": "id_ref"},
                        {"name": "titulo"},
                        {"name": "autores"},
                        {"name": "ano"},
                        {"name": "doi_ou_url"},
                        {"name": "resumo"},
                        {"name": "palavras_chave"},
                    ]
                },
            },
            {
                "name": "02_triagem_decisao",
                "path": "dados/02_triagem_decisao.csv",
                "schema": {
                    "fields": [
                        {"name": "id_ref"},
                        {"name": "status_triagem"},
                    ]
                },
            },
        ]
    }
    datapackage.write_text(
        json.dumps(datapackage_payload, ensure_ascii=False), encoding="utf-8"
    )

    monkeypatch.setattr(mod, "DIRETORIO_RAIZ", tmp_path)
    monkeypatch.setattr(mod, "PASTA_LOGS", pasta_logs)
    monkeypatch.setattr(mod, "ARQUIVO_LOG", arq_relatorio)
    monkeypatch.setattr(mod, "ARQUIVO_BLACKLIST_ENRIQUECIMENTO", arq_blacklist)
    monkeypatch.setattr(
        mod, "ARQUIVO_IDENTIFICACAO_ENRIQUECIDA_PADRAO", arq_entrada
    )
    monkeypatch.setattr(
        mod,
        "ARQUIVO_IDENTIFICACAO_UNICA_PADRAO",
        pasta_dados / "01_identificacao_unica.csv",
    )
    monkeypatch.setattr(
        mod,
        "ARQUIVO_IDENTIFICACAO_BRUTA_PADRAO",
        pasta_dados / "01_identificacao_bruta.csv",
    )
    monkeypatch.setattr(
        mod, "ARQUIVO_IDENTIFICACAO_COMPLETA_PADRAO", arq_saida
    )
    monkeypatch.setattr(mod, "ARQUIVO_TRIAGEM_DECISAO_PADRAO", arq_triagem)

    def _resolver_recurso_local(
        nome: str,
        fallback: Path | None = None,
        datapackage_path: Path | None = None,
        diretorio_raiz: Path | None = None,
    ) -> Path:
        """Resolve recursos usando o ``datapackage.json`` temporário."""
        return _resolver_recurso_base(
            nome,
            fallback=fallback,
            datapackage_path=datapackage,
            diretorio_raiz=tmp_path,
        )

    def _obter_esquema_local(
        nome: str, datapackage_path: Path | None = None
    ) -> list[str]:
        """Obtém colunas do esquema a partir do ``datapackage.json`` temporário."""
        return _obter_esquema_base(nome, datapackage_path=datapackage)

    monkeypatch.setattr(mod, "resolver_recurso_datapackage", _resolver_recurso_local)
    monkeypatch.setattr(mod, "obter_esquema_datapackage", _obter_esquema_local)

    return {
        "tmp_path": tmp_path,
        "pasta_dados": pasta_dados,
        "pasta_logs": pasta_logs,
        "arq_entrada": arq_entrada,
        "arq_saida": arq_saida,
        "arq_triagem": arq_triagem,
        "arq_blacklist": arq_blacklist,
        "arq_relatorio": arq_relatorio,
    }


def test_extrair_marcadores_seriados_identifica_parte_e_ano() -> None:
    """Verifica extração de marcadores seriados e anos em títulos."""
    titulo = "Auditoria Algoritmica Parte 2 - Edicao 2024"

    marcadores = mod.extrair_marcadores_seriados(titulo)

    assert "parte 2" in marcadores
    assert "2024" in marcadores


@pytest.mark.parametrize(
    ("titulo_local", "titulo_api", "sim", "ano_loc", "ano_api", "autores_loc", "autores_api", "esperado"),
    [
        (
            "Racismo algoritmico em modelos de linguagem",
            "Racismo algoritmico em modelos de linguagem",
            0.95,
            "2024",
            2024,
            "Silva, Joao; Santos, Maria",
            ["Joao Silva", "Maria Santos"],
            True,
        ),
        (
            "Auditoria de vieses parte 1",
            "Auditoria de vieses parte 2",
            0.96,
            "2024",
            2024,
            "Silva, Joao",
            ["Joao Silva"],
            False,
        ),
        (
            "Vies em sistemas automatizados",
            "Vies em sistemas automatizados",
            0.95,
            "2020",
            2025,
            "Silva, Joao",
            ["Joao Silva"],
            False,
        ),
        (
            "Justica algoritmica sem autor cadastrado",
            "Justica algoritmica sem autor cadastrado",
            0.85,
            "2024",
            2024,
            "",
            [],
            False,
        ),
    ],
)
def test_validar_match_bibliografico_cenarios_criticos(
    titulo_local: str,
    titulo_api: str,
    sim: float,
    ano_loc: str,
    ano_api: int | str,
    autores_loc: str,
    autores_api: list[str],
    esperado: bool,
) -> None:
    """Valida regras de bloqueio de falsos positivos em match bibliográfico."""
    resultado = mod.validar_match_bibliografico(
        titulo_local=titulo_local,
        titulo_api=titulo_api,
        sim_titulo=sim,
        ano_local=ano_loc,
        ano_api=ano_api,
        autores_local=autores_loc,
        autores_api=autores_api,
    )

    assert resultado is esperado


@pytest.mark.parametrize(
    ("inverted_index", "esperado"),
    [
        (None, ""),
        ({}, ""),
        (
            {"algoritmos": [0, 2], "de": [1], "justica": [3]},
            "algoritmos de algoritmos justica",
        ),
    ],
)
def test_reconstruir_abstract_openalex_casos_e_nulos(
    inverted_index: dict[str, list[int]] | None, esperado: str
) -> None:
    """Testa reconstrução ordenada do resumo e tratamento de índice vazio/nulo."""
    texto = mod.reconstruir_abstract_openalex(inverted_index)

    assert texto == esperado


def test_extrair_keywords_openalex_usa_fallback_de_conceitos_e_dedup_exato() -> None:
    """Usa ``concepts`` quando ``keywords`` está ausente e remove duplicatas exatas."""
    obra = {
        "keywords": [],
        "concepts": [
            {"display_name": "Algorithmic bias"},
            {"display_name": "Algorithmic bias"},
            {"display_name": "Fairness"},
        ],
    }

    kws = mod.extrair_keywords_openalex(obra)

    assert kws == "Algorithmic bias; Fairness"


def test_consultar_openalex_por_doi_falha_rede_retorna_vazio() -> None:
    """Retorna tupla vazia sem propagar erro de rede."""
    http = _FakeHttpClient(raise_on_json=requests.Timeout("tempo esgotado"))

    resumo, kw = mod.consultar_openalex_por_doi(
        http, "10.1000/exemplo", precisa_resumo=True, precisa_kw=True
    )

    assert resumo == ""
    assert kw == ""


def test_fazer_scraping_metadados_ignora_pdf_e_tolera_resposta_sem_close() -> None:
    """Ignora URLs em PDF e não falha se resposta simulada não tiver ``close``."""
    http_pdf = _FakeHttpClient()
    resumo_pdf, kw_pdf = mod.fazer_scraping_metadados(
        http_pdf,
        "https://exemplo.org/artigo.pdf",
        precisa_resumo=True,
        precisa_kw=True,
    )

    class _RespostaMinimaSemClose:
        """Resposta HTTP mínima sem método ``close`` para testar tolerância."""

        status_code = 200
        encoding = "utf-8"
        headers = {"Content-Type": "text/html; charset=utf-8"}

        def iter_content(self, chunk_size: int = 65536) -> list[bytes]:
            """Retorna HTML sintético com *meta tags* de resumo e palavras-chave."""
            html = (
                "<html><head>"
                '<meta name="citation_abstract" content="'
                + ("Resumo academico detalhado sobre vies algoritmico e governanca. " * 4)
                + '"/>'
                '<meta name="citation_keywords" content="IA; Etica; IA"/>'
                "</head><body></body></html>"
            )
            return [html.encode("utf-8")]

    http_html = _FakeHttpClient(
        raw_responses={"exemplo.org/artigo": _RespostaMinimaSemClose()}
    )
    resumo_html, kw_html = mod.fazer_scraping_metadados(
        http_html,
        "https://exemplo.org/artigo",
        precisa_resumo=True,
        precisa_kw=True,
    )

    assert resumo_pdf == ""
    assert kw_pdf == ""
    assert "Resumo academico detalhado" in resumo_html
    assert kw_html == "IA; Etica"


def test_extrair_resumo_e_palavras_chave_html_com_seletor_fallback() -> None:
    """Extrai resumo de bloco estruturado quando não há tag ``meta`` válida."""
    html = (
        "<html><body>"
        "<section class='item abstract'><p>Resumo: "
        + ("Estudo empirico sobre auditoria de modelos generativos em educacao. " * 3)
        + "</p></section>"
        "<section class='item keywords'><span class='value'>LLM, Equidade; LLM</span></section>"
        "</body></html>"
    )
    soup = BeautifulSoup(html, "html.parser")

    resumo = mod._extrair_resumo_html(soup, min_chars=80)
    kw = mod._extrair_palavras_chave_html(soup)

    assert not resumo.lower().startswith("resumo:")
    assert "Estudo empirico" in resumo
    assert kw == "LLM; Equidade"


def test_recuperar_metadados_cascata_preenche_resumo_e_keywords() -> None:
    """Executa cascata consultando OpenAlex por DOI para preencher resumo e palavras-chave."""
    http = _FakeHttpClient(
        json_responses={
            "api.openalex.org/works/https://doi.org/10.1234/abc": {
                "abstract_inverted_index": {
                    "Analise": [0],
                    "critica": [1],
                    "de": [2],
                    "vieses": [3],
                },
                "keywords": [{"display_name": "Vies algoritmico"}],
            }
        }
    )

    resumo, kw, fonte = mod.recuperar_metadados_cascata(
        http=http,
        doi="10.1234/abc",
        titulo="Analise critica de vieses",
        url_original="https://doi.org/10.1234/abc",
        ano_local="2025",
        autores_local="Pereira, Ana",
        resumo_inicial="",
        kw_inicial="",
        fonte_inicial="Não encontrado",
    )

    assert resumo == limpar_texto_bibliografico("Analise critica de vieses")
    assert kw == "Vies algoritmico"
    assert fonte == "OpenAlex (DOI)"


def test_executar_arquivo_inexistente_retorna_erro_bloqueante(
    ambiente_isolado: dict[str, Path],
) -> None:
    """Retorna ``ERRO_BLOQUEANTE`` quando CSV de entrada não existe."""
    cfg = ConfigGlobal.de_dicionario({})
    http = _FakeHttpClient()

    resultado = mod.executar(
        config=cfg,
        dry_run=False,
        http_client=http,  # type: ignore[arg-type]
    )

    assert resultado.codigo_retorno == CodigoRetorno.ERRO_BLOQUEANTE
    assert len(resultado.erros) == 1


def test_executar_dry_run_nao_grava_arquivos_e_retorna_alerta_quando_falta_resumo(
    ambiente_isolado: dict[str, Path], tmp_path: Path
) -> None:
    """Executa em ``dry_run`` sem persistir CSV/relatório e registra alerta se faltar resumo."""
    df_in = pd.DataFrame(
        [
            {
                "id_ref": "REF001",
                "titulo": "Estudo sobre racismo algoritmico e modelos generativos",
                "autores": "Silva, Joao",
                "ano": "2024",
                "doi_ou_url": "https://doi.org/10.5555/sem-resumo",
                "resumo": "",
                "palavras_chave": "",
            }
        ]
    )
    df_in.to_csv(ambiente_isolado["arq_entrada"], index=False, encoding="utf-8")

    pd.DataFrame(
        [{"id_ref": "REF001", "status_triagem": "Aprovado"}]
    ).to_csv(ambiente_isolado["arq_triagem"], index=False, encoding="utf-8")

    cache_neg = CacheNegativo(
        etapa="extrair_resumos",
        ativo=True,
        arquivo_cache=tmp_path / "cache_neg_test.json",
    )
    http = _FakeHttpClient(json_responses={})
    cfg = ConfigGlobal.de_dicionario({})

    resultado = mod.executar(
        config=cfg,
        dry_run=True,
        caminho_relatorio=ambiente_isolado["arq_relatorio"],
        caminho_blacklist=ambiente_isolado["arq_blacklist"],
        http_client=http,  # type: ignore[arg-type]
        cache_negativo=cache_neg,
    )

    assert resultado.codigo_retorno == CodigoRetorno.ALERTA_NAO_BLOQUEANTE
    assert resultado.metricas["registros_totais"] == 1
    assert resultado.metricas["registros_sem_resumo"] == 1
    assert resultado.metricas["aprovados_sem_resumo"] == 1
    assert not ambiente_isolado["arq_saida"].exists()
    assert not ambiente_isolado["arq_relatorio"].exists()


def test_executar_persiste_saida_e_relatorio_quando_todos_tem_resumo(
    ambiente_isolado: dict[str, Path], tmp_path: Path
) -> None:
    """Salva CSV consolidado e relatório Markdown quando todos os registros têm resumo."""
    resumo_valido = (
        "Resumo completo com detalhes metodologicos e resultados empiricos "
        "sobre auditoria de modelos de linguagem em contextos educacionais."
    )
    df_in = pd.DataFrame(
        [
            {
                "id_ref": "REF002",
                "titulo": "Artigo completo com resumo e palavras-chave",
                "autores": "Souza, Carla",
                "ano": "2025",
                "doi_ou_url": "",
                "resumo": resumo_valido,
                "palavras_chave": "LLM; Auditoria",
            }
        ]
    )
    df_in.to_csv(ambiente_isolado["arq_entrada"], index=False, encoding="utf-8")

    cache_neg = CacheNegativo(
        etapa="extrair_resumos",
        ativo=True,
        arquivo_cache=tmp_path / "cache_neg_ok.json",
    )
    http = _FakeHttpClient()
    cfg = ConfigGlobal.de_dicionario({})

    resultado = mod.executar(
        config=cfg,
        dry_run=False,
        caminho_relatorio=ambiente_isolado["arq_relatorio"],
        caminho_blacklist=ambiente_isolado["arq_blacklist"],
        criar_backup=False,
        http_client=http,  # type: ignore[arg-type]
        cache_negativo=cache_neg,
    )

    assert resultado.codigo_retorno == CodigoRetorno.SUCESSO
    assert resultado.metricas["registros_com_resumo"] == 1
    assert resultado.metricas["consultas_rede"] == 0
    assert ambiente_isolado["arq_saida"].exists()
    assert ambiente_isolado["arq_relatorio"].exists()

    df_out = pd.read_csv(ambiente_isolado["arq_saida"], dtype=str).fillna("")
    assert list(df_out["id_ref"]) == ["REF002"]
    assert df_out.loc[0, "resumo"] == resumo_valido
