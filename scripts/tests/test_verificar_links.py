"""Testes unitários e de integração offline para ``verificar_links.py``."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import pandas as pd
import pytest
import requests

import verificar_links
from base import CodigoRetorno, ConfigGlobal


@dataclass
class _RespostaFake:
    """Resposta HTTP simulada para testes determinísticos sem rede."""

    status_code: int
    url: str = ""
    closed: bool = False

    def close(self) -> None:
        """Simula fechamento de stream sem exigir atributo ``raw``."""
        self.closed = True


class _ClienteHTTPFake:
    """Dublê de ``ClienteHTTPResiliente`` com respostas ou exceções por URL."""

    def __init__(
        self,
        respostas_head: dict[str, _RespostaFake | Exception] | None = None,
        respostas_get: dict[str, _RespostaFake | Exception] | None = None,
    ) -> None:
        """Inicializa mapas de resposta para ``HEAD`` e ``GET``."""
        self.respostas_head = respostas_head or {}
        self.respostas_get = respostas_get or {}
        self.chamadas_head: list[tuple[str, dict[str, Any]]] = []
        self.chamadas_get: list[tuple[str, dict[str, Any]]] = []

    def head(self, url: str, **kwargs: Any) -> _RespostaFake:
        """Retorna resposta simulada ou levanta exceção configurada para ``url``."""
        self.chamadas_head.append((url, kwargs))
        alvo = self.respostas_head.get(url)
        if isinstance(alvo, Exception):
            raise alvo
        if alvo is not None:
            return alvo
        return _RespostaFake(status_code=200, url=url)

    def requisitar(self, metodo: str, url: str, **kwargs: Any) -> _RespostaFake:
        """Retorna resposta simulada para requisições via ``requisitar``."""
        if metodo.upper() == "GET":
            self.chamadas_get.append((url, kwargs))
            alvo = self.respostas_get.get(url)
            if isinstance(alvo, Exception):
                raise alvo
            if alvo is not None:
                return alvo
        return _RespostaFake(status_code=200, url=url)


@pytest.fixture
def registro_base() -> dict[str, Any]:
    """Retorna um registro bibliográfico padrão para testes de URL/DOI."""
    return {
        "id_ref": "REF001",
        "origem_dados": "OpenAlex",
        "status_triagem": "Aprovado",
        "titulo": "Auditoria de Viés Algorítmico em Modelos de Linguagem",
        "doi_ou_url": "https://doi.org/10.1000/exemplo.123",
    }


def test_parametros_a_partir_config_aplica_limites_e_minimo_workers() -> None:
    """Valida leitura de parâmetros e garantia de pelo menos um worker."""
    cfg = ConfigGlobal.de_dicionario(
        {
            "LINKS_TIMEOUT_VERIFICACAO": "4",
            "LINKS_TIMEOUT_API_DOI": "3",
            "LINKS_TIMEOUT_GLOBAL": "45",
            "LINKS_MAX_WORKERS": "0",
        }
    )

    params = verificar_links.ParametrosVerificacaoLinks.a_partir_config(cfg)

    assert params.timeout_verificacao == 4
    assert params.timeout_api_doi == 3
    assert params.timeout_global == 45
    assert params.max_workers == 1


@pytest.mark.parametrize(
    ("url", "situacao_esperada", "codigo_esperado"),
    [
        ("", "VAZIO / SEM LINK", "—"),
        ("N/A", "VAZIO / SEM LINK", "—"),
        ("nan", "VAZIO / SEM LINK", "—"),
        ("ftp://repositorio.org/artigo.pdf", "FORMATO INVÁLIDO (falta http/https)", "—"),
    ],
)
def test_testar_url_entradas_vazias_ou_invalidas_retorna_classificacao(
    registro_base: dict[str, Any],
    url: str,
    situacao_esperada: str,
    codigo_esperado: str,
) -> None:
    """Verifica classificação imediata para URLs vazias, sentinela ou sem HTTP."""
    registro = {**registro_base, "doi_ou_url": url}
    cliente = _ClienteHTTPFake()

    resultado = verificar_links.testar_url(registro, http_client=cliente)

    assert resultado["situacao"] == situacao_esperada
    assert resultado["codigo_http"] == codigo_esperado
    assert cliente.chamadas_head == []


def test_testar_url_resposta_200_retorna_ok(
    registro_base: dict[str, Any],
) -> None:
    """Confirma status OK quando o endpoint responde HTTP 200 sem soft-404."""
    url = "https://periodico.exemplo.org/artigo/10"
    registro = {**registro_base, "doi_ou_url": url}
    cliente = _ClienteHTTPFake(
        respostas_head={url: _RespostaFake(status_code=200, url=url)}
    )

    resultado = verificar_links.testar_url(registro, http_client=cliente)

    assert resultado["situacao"] == "OK"
    assert resultado["codigo_http"] == "200"


def test_testar_url_redirecionamento_home_ojs_retorna_alerta_soft_404(
    registro_base: dict[str, Any],
) -> None:
    """Detecta redirecionamento para página inicial do OJS como soft-404."""
    url_orig = "https://revista.exemplo.org/index.php/rev/article/view/99"
    url_home = "https://revista.exemplo.org/index.php/rev"
    registro = {**registro_base, "doi_ou_url": url_orig}
    cliente = _ClienteHTTPFake(
        respostas_head={url_orig: _RespostaFake(status_code=200, url=url_home)}
    )

    resultado = verificar_links.testar_url(registro, http_client=cliente)

    assert resultado["situacao"] == (
        "ALERTA SOFT-404 (redirecionou para home do periódico)"
    )
    assert resultado["codigo_http"] == "200"


def test_testar_url_fallback_get_fecha_resposta_fake_sem_erro(
    registro_base: dict[str, Any],
) -> None:
    """Garante fallback GET e fechamento seguro de mock sem raw."""
    url = "https://editora.exemplo.org/10.1000/xyz"
    registro = {**registro_base, "doi_ou_url": url}
    resp_get = _RespostaFake(status_code=200, url=url)
    cliente = _ClienteHTTPFake(
        respostas_head={url: _RespostaFake(status_code=403, url=url)},
        respostas_get={url: resp_get},
    )

    resultado = verificar_links.testar_url(registro, http_client=cliente)

    assert resultado["situacao"] == "OK"
    assert resultado["codigo_http"] == "200"
    assert len(cliente.chamadas_get) == 1
    assert cliente.chamadas_get[0][0] == url
    assert cliente.chamadas_get[0][1]["allow_redirects"] is True
    assert resp_get.closed is True


def test_testar_url_404_com_doi_valido_na_crossref_retorna_ok_contingencia(
    registro_base: dict[str, Any],
) -> None:
    """Valida contingência via Crossref quando landing page retorna HTTP 404."""
    doi = "10.1234/artigo.404"
    url = f"https://doi.org/{doi}"
    api_crossref = f"https://api.crossref.org/works/{doi.replace('/', '%2F')}"
    registro = {**registro_base, "doi_ou_url": url}
    cliente = _ClienteHTTPFake(
        respostas_head={
            url: _RespostaFake(status_code=404, url=url),
            api_crossref: _RespostaFake(status_code=200, url=api_crossref),
        },
        respostas_get={url: _RespostaFake(status_code=404, url=url)},
    )

    resultado = verificar_links.testar_url(registro, http_client=cliente)

    assert resultado["codigo_http"] == "404"
    assert resultado["situacao"] == (
        "OK (DOI ativo; landing page retornou 404 na Crossref)"
    )


def test_testar_url_404_sem_doi_valido_retorna_quebrado(
    registro_base: dict[str, Any],
) -> None:
    """Mantém situação QUEBRADO quando HTTP 404 não é validado em APIs de DOI."""
    url = "https://portal.exemplo.org/inexistente"
    registro = {**registro_base, "doi_ou_url": url}
    cliente = _ClienteHTTPFake(
        respostas_head={url: _RespostaFake(status_code=404, url=url)},
        respostas_get={url: _RespostaFake(status_code=404, url=url)},
    )

    resultado = verificar_links.testar_url(registro, http_client=cliente)

    assert resultado["situacao"] == "QUEBRADO (404 Not Found)"
    assert resultado["codigo_http"] == "404"


def test_testar_url_timeout_sem_doi_retorna_timeout(
    registro_base: dict[str, Any],
) -> None:
    """Classifica exceção de timeout sem DOI válido como TIMEOUT."""
    url = "https://lento.exemplo.org/paper"
    registro = {**registro_base, "doi_ou_url": url}
    cliente = _ClienteHTTPFake(
        respostas_head={url: requests.exceptions.Timeout("tempo esgotado")}
    )

    resultado = verificar_links.testar_url(registro, http_client=cliente)

    assert resultado["situacao"] == "TIMEOUT (demorou demais para responder)"
    assert resultado["codigo_http"] == "—"


def test_carregar_registros_alvo_mescla_triagem_e_filtra_aprovados(
    tmp_path: Path,
) -> None:
    """Verifica junção com status_triagem e filtro apenas_aprovados."""
    arq_01 = tmp_path / "01_identificacao_unica.csv"
    arq_triagem = tmp_path / "02_triagem_decisao.csv"
    pd.DataFrame(
        [
            {"id_ref": "REF001", "titulo": "Artigo A", "doi_ou_url": "https://a.org"},
            {"id_ref": "REF002", "titulo": "Artigo B", "doi_ou_url": "https://b.org"},
            {"id_ref": "REF003", "titulo": "Artigo C", "doi_ou_url": "https://c.org"},
        ]
    ).to_csv(arq_01, index=False)
    pd.DataFrame(
        [
            {"id_ref": "REF001", "status_triagem": "Aprovado"},
            {"id_ref": "REF002", "status_triagem": "Excluído"},
        ]
    ).to_csv(arq_triagem, index=False)

    aprovados = verificar_links.carregar_registros_alvo(
        arq_01, arq_triagem, apenas_aprovados=True
    )

    assert len(aprovados) == 1
    assert aprovados[0]["id_ref"] == "REF001"
    assert aprovados[0]["status_triagem"] == "Aprovado"


def test_executar_verificacao_concorrente_timeout_global_marca_pendentes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Simula estouro de timeout global e verifica marcação dos pendentes."""
    registros = [
        {"id_ref": "REF001", "titulo": "R1", "doi_ou_url": "https://r1.org"},
        {"id_ref": "REF002", "titulo": "R2", "doi_ou_url": "https://r2.org"},
    ]

    def _testar_rapido(
        reg: dict[str, Any],
        params: verificar_links.ParametrosVerificacaoLinks,
        logger: Any = None,
        http_client: Any = None,
    ) -> dict[str, str]:
        """Retorna OK imediato para o primeiro registro."""
        return {
            "id_ref": str(reg["id_ref"]),
            "origem_dados": "N/A",
            "status_triagem": "N/A",
            "titulo": str(reg["titulo"]),
            "url": str(reg["doi_ou_url"]),
            "situacao": "OK",
            "codigo_http": "200",
        }

    def _estourar_timeout(futuros: Any, timeout: float | None = None) -> Any:
        """Entrega um futuro concluído e em seguida levanta TimeoutError."""
        iterator = iter(futuros)
        yield next(iterator)
        raise verificar_links.FuturesTimeoutError("estouro simulado")

    monkeypatch.setattr(verificar_links, "testar_url", _testar_rapido)
    monkeypatch.setattr(verificar_links, "as_completed", _estourar_timeout)
    params = verificar_links.ParametrosVerificacaoLinks(
        timeout_global=1, max_workers=2
    )

    df_res, timeouts = verificar_links.executar_verificacao_concorrente(
        registros, params=params, logger=MagicMock()
    )

    assert timeouts == 1
    assert len(df_res) == 2
    situacoes = set(df_res["situacao"].tolist())
    assert "OK" in situacoes
    assert "TIMEOUT GLOBAL (servidor não respondeu)" in situacoes


def test_executar_dry_run_nao_grava_relatorio_e_retorna_metricas(
    tmp_path: Path,
) -> None:
    """Executa etapa em dry_run e valida métricas sem gravar arquivo Markdown."""
    arq_01 = tmp_path / "01_identificacao_unica.csv"
    arq_triagem = tmp_path / "02_triagem_decisao.csv"
    relatorio = tmp_path / "relatorio_links.md"
    pd.DataFrame(
        [
            {
                "id_ref": "REF001",
                "origem_dados": "Crossref",
                "titulo": "Estudo Válido",
                "doi_ou_url": "https://valido.org/1",
            },
            {
                "id_ref": "REF002",
                "origem_dados": "Crossref",
                "titulo": "Sem Link",
                "doi_ou_url": "",
            },
        ]
    ).to_csv(arq_01, index=False)
    pd.DataFrame(
        [
            {"id_ref": "REF001", "status_triagem": "Aprovado"},
            {"id_ref": "REF002", "status_triagem": "Aprovado"},
        ]
    ).to_csv(arq_triagem, index=False)
    cliente = _ClienteHTTPFake(
        respostas_head={
            "https://valido.org/1": _RespostaFake(
                status_code=200, url="https://valido.org/1"
            )
        }
    )

    resultado = verificar_links.executar(
        config=ConfigGlobal.de_dicionario({"LINKS_MAX_WORKERS": "2"}),
        dry_run=True,
        arquivo=arq_01,
        arquivo_triagem=arq_triagem,
        caminho_relatorio=relatorio,
        http_client=cliente,
    )

    assert resultado.codigo_retorno == CodigoRetorno.ALERTA_NAO_BLOQUEANTE
    assert resultado.metricas["links_analisados"] == 2
    assert resultado.metricas["links_validos"] == 1
    assert resultado.metricas["links_com_pendencia"] == 1
    assert resultado.metricas["aprovados_com_pendencia_link"] == 1
    assert not relatorio.exists()
