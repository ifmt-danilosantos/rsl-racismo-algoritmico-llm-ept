"""Testes unitários e de etapa isolada para ``enriquecer_metadados.py``."""

from __future__ import annotations

import json
from pathlib import Path
import sys
from typing import Any

import pandas as pd
import pytest
import requests

_SCRIPTS_DIR = Path(__file__).resolve().parents[1]
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

from base import (
    COLUNAS_IDENTIFICACAO_ENRIQUECIDA,
    CacheNegativo,
    ClienteHTTPResiliente,
    CodigoRetorno,
    ConfigGlobal,
    gerar_assinatura_registro,
)
import enriquecer_metadados as enr


class _FakeHTTP(ClienteHTTPResiliente):
    """Cliente HTTP em memória para testes determinísticos sem rede."""

    def __init__(self, respostas: list[dict[str, Any] | Exception]) -> None:
        """Inicializa a fila de respostas ou exceções simuladas e o histórico."""
        self._respostas = list(respostas)
        self.chamadas: list[tuple[str, dict[str, Any] | None]] = []

    def get_json(
        self,
        url: str,
        params: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
        timeout: int = 8,
    ) -> dict[str, Any] | None:
        """Consome a próxima resposta configurada ou lança exceção simulada."""
        self.chamadas.append((url, params))
        if not self._respostas:
            return None
        prox = self._respostas.pop(0)
        if isinstance(prox, Exception):
            raise prox
        return prox


def _criar_config_global(tmp_path: Path) -> ConfigGlobal:
    """Cria instância válida de ``ConfigGlobal`` apontando para CSV temporário."""
    arq_cfg = tmp_path / "00_config_global.csv"
    arq_cfg.write_text("chave,valor\n", encoding="utf-8")
    return ConfigGlobal(arq_cfg)


def _criar_cache_negativo(
    monkeypatch: pytest.MonkeyPatch, ativo: bool = True
) -> CacheNegativo:
    """Instancia ``CacheNegativo`` e evita escrita em disco fora de ``tmp_path``."""
    cache = CacheNegativo(etapa="enriquecer_metadados", ativo=ativo)
    monkeypatch.setattr(cache, "salvar", lambda *args, **kwargs: None)
    return cache


def _linha_padrao(**overrides: str) -> dict[str, str]:
    """Monta linha completa com todas as colunas de identificação enriquecida."""
    base = {str(col): "" for col in COLUNAS_IDENTIFICACAO_ENRIQUECIDA}
    base.update(
        {
            "id_ref": "ID_01",
            "titulo": "Estudo sobre Governança de Dados em Pipelines",
            "autores": "Almeida, Rafael",
            "ano": "N/A",
            "veiculo_publicacao": "N/A",
            "doi_ou_url": "N/A",
            "data_coleta": "2026-01-10",
            "base_busca": "OpenAlex",
            "string_busca": "governanca dados",
            "resumo": "",
            "origem_dados": "coleta",
        }
    )
    base.update(overrides)
    return base


def _escrever_csv(caminho: Path, linhas: list[dict[str, str]]) -> Path:
    """Cria CSV no diretório temporário com as colunas da etapa."""
    # Converte explicitamente para list para evitar tratamento como tupla de índice no pandas.
    cols = [str(col) for col in COLUNAS_IDENTIFICACAO_ENRIQUECIDA]
    df = pd.DataFrame(linhas)
    for col in cols:
        if col not in df.columns:
            df[col] = ""
    df[cols].to_csv(caminho, sep=",", encoding="utf-8", index=False)
    return caminho


@pytest.mark.parametrize(
    ("texto", "esperado"),
    [
        (
            "Revisão Sistemática: IA & Saúde (2025)",
            "revisao sistematica ia  saude 2025",
        ),
        ("   ", ""),
        ("", ""),
    ],
)
def test_normalizar_higieniza_texto_e_trata_vazios(
    texto: str, esperado: str
) -> None:
    """Verifica remoção de acentos, pontuação e tratamento de strings vazias."""
    obtido = enr.normalizar(texto)

    assert obtido == esperado


@pytest.mark.parametrize(
    ("autores", "esperado"),
    [
        ("Oliveira, Lucas; Mendes, Júlia", "oliveira"),
        ("Beatriz Fernanda Rocha", "rocha"),
        ("", ""),
    ],
)
def test_extrair_primeiro_sobrenome_retorna_sobrenome_normalizado(
    autores: str, esperado: str
) -> None:
    """Verifica extração do sobrenome do primeiro autor em múltiplos formatos."""
    obtido = enr.extrair_primeiro_sobrenome(autores)

    assert obtido == esperado


def test_extrair_marcadores_seriados_identifica_ano_no_titulo() -> None:
    """Verifica extração de marcadores seriais e ano de publicação."""
    marcadores = enr.extrair_marcadores_seriados(
        "Framework para Auditoria de Dados - Parte 3 (2025)"
    )

    assert "2025" in marcadores


def test_mesclar_match_completa_campos_ausentes_e_mantem_existentes() -> None:
    """Garante que ``mesclar_match`` preenche lacunas e combina fontes."""
    atual: dict[str, object] = {
        "fonte_api": "OpenAlex",
        "similaridade": 0.94,
        "veiculo": "",
        "doi_ou_url": "https://doi.org/10.1000/existente",
        "ano": None,
    }
    novo: dict[str, object] = {
        "fonte_api": "Crossref",
        "similaridade": 0.89,
        "veiculo": "IEEE Access",
        "doi_ou_url": "https://doi.org/10.1000/novo",
        "ano": 2025,
    }

    mesclado = enr.mesclar_match(atual, novo)

    assert mesclado is not None
    assert mesclado["veiculo"] == "IEEE Access"
    assert mesclado["doi_ou_url"] == "https://doi.org/10.1000/existente"
    assert mesclado["ano"] == 2025
    assert mesclado["fonte_api"] == "OpenAlex + Crossref"


def test_consultar_por_doi_retorna_none_em_falha_http() -> None:
    """Garante retorno ``None`` quando a requisição ao Crossref falha."""
    fake_http = _FakeHTTP([requests.ConnectionError("timeout simulado")])

    obtido = enr.consultar_por_doi(fake_http, "10.1000/falha")

    assert obtido is None


def test_carregar_blacklist_e_mapa_triagem_leem_arquivos_validos(
    tmp_path: Path,
) -> None:
    """Verifica leitura de blacklist JSON e mapa de triagem CSV."""
    arq_bloq = tmp_path / "blacklist.json"
    arq_bloq.write_text(
        json.dumps({"ids_bloqueados": {"ID_01": "Duplicado manual"}}),
        encoding="utf-8",
    )
    arq_tri = tmp_path / "triagem.csv"
    arq_tri.write_text(
        "id_ref,status_triagem\nID_01,excluido\nID_02,incluido\n",
        encoding="utf-8",
    )

    bloq = enr.carregar_blacklist(arq_bloq)
    triagem = enr.carregar_mapa_triagem(arq_tri)

    assert bloq == {"ID_01": "Duplicado manual"}
    assert triagem == {"ID_01": "excluido", "ID_02": "incluido"}


def test_executar_entrada_inexistente_registra_erro(tmp_path: Path) -> None:
    """Verifica que ``executar`` registra erro quando a entrada não existe."""
    cfg = _criar_config_global(tmp_path)

    resultado = enr.executar(
        config=cfg,
        dry_run=True,
        entrada="caminho/inexistente/base.csv",
    )

    assert len(resultado.erros) == 1
    assert resultado.codigo_retorno == CodigoRetorno.ERRO_BLOQUEANTE
    assert "arquivo de identificação ausente" in resultado.mensagem


def test_executar_respeita_cache_negativo_e_dry_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verifica que ``dry_run`` respeita cache negativo e não grava artefatos."""
    cfg = _criar_config_global(tmp_path)
    linha = _linha_padrao(id_ref="ID_CACHE")
    arq_entrada = _escrever_csv(tmp_path / "entrada.csv", [linha])
    arq_saida = tmp_path / "enriquecido.csv"
    arq_log = tmp_path / "relatorio.md"
    arq_bloq = tmp_path / "blacklist.json"
    arq_bloq.write_text('{"ids_bloqueados": {}}', encoding="utf-8")

    monkeypatch.setattr(
        enr,
        "carregar_config_execucao",
        lambda _cli=None: (
            arq_entrada,
            arq_saida,
            tmp_path / "triagem.csv",
            list(COLUNAS_IDENTIFICACAO_ENRIQUECIDA),
        ),
    )
    assinatura = gerar_assinatura_registro(
        {
            "titulo": linha["titulo"],
            "autores": linha["autores"],
            "ano": linha["ano"],
            "veiculo_publicacao": linha["veiculo_publicacao"],
            "doi_ou_url": linha["doi_ou_url"],
        }
    )
    cache_neg = _criar_cache_negativo(monkeypatch, ativo=True)
    cache_neg.registrar_falha("ID_CACHE", assinatura, motivo="sem_match")
    fake_http = _FakeHTTP([])

    resultado = enr.executar(
        config=cfg,
        dry_run=True,
        http_client=fake_http,
        cache_negativo=cache_neg,
        arquivo_saida_override=arq_saida,
        arquivo_log_override=arq_log,
        arquivo_blacklist_override=arq_bloq,
    )

    assert not arq_saida.exists()
    assert not arq_log.exists()
    assert fake_http.chamadas == []
    assert resultado.metricas["ignorados_cache_negativo"] == 1
    assert resultado.metricas["registros_consultados"] == 0


def test_executar_enriquece_registro_e_gera_artefatos(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verifica enriquecimento completo via OpenAlex e gravação de CSV e log."""
    cfg = _criar_config_global(tmp_path)
    arq_entrada = _escrever_csv(
        tmp_path / "entrada.csv",
        [
            _linha_padrao(
                id_ref="ID_OK",
                titulo="Automated Literature Screening in Python",
                autores="Pereira, Carlos",
                ano="N/A",
                veiculo_publicacao="N/A",
                doi_ou_url="N/A",
            )
        ],
    )
    arq_saida = tmp_path / "enriquecido.csv"
    arq_log = tmp_path / "relatorio.md"
    arq_bloq = tmp_path / "blacklist.json"
    arq_bloq.write_text('{"ids_bloqueados": {}}', encoding="utf-8")

    monkeypatch.setattr(
        enr,
        "carregar_config_execucao",
        lambda _cli=None: (
            arq_entrada,
            arq_saida,
            tmp_path / "triagem.csv",
            list(COLUNAS_IDENTIFICACAO_ENRIQUECIDA),
        ),
    )
    cache_neg = _criar_cache_negativo(monkeypatch, ativo=True)
    fake_http = _FakeHTTP(
        [
            {
                "results": [
                    {
                        "title": "Automated Literature Screening in Python",
                        "publication_year": 2025,
                        "authorships": [
                            {"author": {"display_name": "Carlos Pereira"}}
                        ],
                        "primary_location": {
                            "source": {"display_name": "SoftwareX"},
                            "landing_page_url": (
                                "https://doi.org/10.1016/j.softx.2025.001"
                            ),
                        },
                        "doi": "https://doi.org/10.1016/j.softx.2025.001",
                    }
                ]
            }
        ]
    )

    resultado = enr.executar(
        config=cfg,
        dry_run=False,
        http_client=fake_http,
        cache_negativo=cache_neg,
        arquivo_saida_override=arq_saida,
        arquivo_log_override=arq_log,
        arquivo_blacklist_override=arq_bloq,
    )

    df_out = pd.read_csv(arq_saida, dtype=str, keep_default_na=False)
    linha_out = df_out.loc[df_out["id_ref"] == "ID_OK"].iloc[0]

    assert arq_saida.exists()
    assert arq_log.exists()
    assert resultado.codigo_retorno == CodigoRetorno.SUCESSO
    assert resultado.metricas["registros_enriquecidos"] == 1
    assert linha_out["veiculo_publicacao"] == "SoftwareX"
    assert linha_out["doi_ou_url"] == "https://doi.org/10.1016/j.softx.2025.001"
