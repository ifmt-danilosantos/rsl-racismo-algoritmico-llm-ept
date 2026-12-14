"""Testes unitários e de integração para ``scripts/deduplicar_identificacao.py``."""

from __future__ import annotations

from pathlib import Path
import sys
from unittest.mock import patch

import pandas as pd
import pytest

SCRIPTS_DIR = Path(__file__).resolve().parents[1]
if str(SCRIPTS_DIR.parent) in sys.path:
    sys.path.remove(str(SCRIPTS_DIR.parent))
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from base import (  # noqa: E402
    COLUNAS_IDENTIFICACAO_BRUTA,
    CodigoRetorno,
    ConfigGlobal,
    normalizar_titulo_para_match,
    similaridade_titulos,
)
import deduplicar_identificacao as dedup_mod  # noqa: E402
from deduplicar_identificacao import (  # noqa: E402
    COLUNAS_LOG_DEDUP,
    ParametrosDeduplicacao,
    UnionFind,
    agrupar_duplicatas,
    consolidar_clusters,
    executar,
    extrair_marcadores_seriados,
    gerar_relatorio_deduplicacao,
    pontuar_completude,
    resolver_caminhos_execucao,
    verificar_duplicata,
)


def _registro_base(**overrides: str) -> dict[str, str]:
    """Cria um registro bibliográfico válido com valores padrão consistentes."""
    registro: dict[str, str] = {col: "" for col in COLUNAS_IDENTIFICACAO_BRUTA}
    registro.update(
        {
            "id_ref": "REF001",
            "data_coleta": "2026-01-10",
            "base_busca": "scopus",
            "string_busca": "STR01",
            "titulo": "Algorithmic racism in large language models",
            "autores": "Silva, Ana; Souza, Bruno",
            "ano": "2024",
            "veiculo_publicacao": "Journal of AI Ethics",
            "doi_ou_url": "https://doi.org/10.1000/xyz123",
            "resumo": (
                "An empirical investigation of racial bias and representation in "
                "large language models across multilingual benchmarks."
            ),
        }
    )
    registro.update(overrides)
    return registro


def _escrever_csv_bruto(caminho: Path, registros: list[dict[str, str]]) -> Path:
    """Grava um CSV bruto UTF-8 com todas as colunas canônicas da identificação."""
    colunas = list(COLUNAS_IDENTIFICACAO_BRUTA)
    df = pd.DataFrame(registros, columns=colunas).fillna("")
    df.to_csv(caminho, sep=",", encoding="utf-8", index=False)
    return caminho


def test_normalizar_titulo_para_match_remove_acentos_e_pontuacao() -> None:
    """Verifica normalização de título para comparação lexical."""
    # Arrange
    titulo = "Algoritmos, Racismo e LLMs: Uma Análise Crítica!"

    # Act
    normalizado = normalizar_titulo_para_match(titulo)

    # Assert: espaços consecutivos são colapsados em espaço simples pela camada base.
    assert normalizado == "algoritmos racismo e llms uma analise critica"


def test_extrair_marcadores_seriados_identifica_parte_volume_e_ano() -> None:
    """Verifica detecção de marcadores seriados no título normalizado."""
    # Arrange
    titulo = "Estudo sobre vieses algorítmicos - Parte 2, Vol. 3 (2024)"

    # Act
    marcadores = extrair_marcadores_seriados(titulo)

    # Assert
    assert "parte 2" in marcadores
    assert "vol 3" in marcadores
    assert "2024" in marcadores


def test_similaridade_titulos_retorna_escore_esperado() -> None:
    """Verifica cálculo de similaridade entre títulos equivalentes e distintos."""
    sim_alta = similaridade_titulos(
        "Algorithmic racism in large language models",
        "Algorithmic racism in large language models!",
    )
    sim_baixa = similaridade_titulos(
        "Algorithmic racism in large language models",
        "Quantum computing protocols for error correction",
    )

    assert sim_alta > 0.95
    assert sim_baixa < 0.5


def test_union_find_une_e_comprime_caminhos() -> None:
    """Verifica união de componentes disjuntos e compressão de caminhos."""
    uf = UnionFind(4)

    uf.union(0, 1)
    uf.union(1, 2)
    uf.union(0, 2)

    assert uf.find(0) == uf.find(2)
    assert uf.find(3) != uf.find(0)


def test_parametros_deduplicacao_a_partir_config_carrega_valores() -> None:
    """Verifica carregamento de parâmetros a partir de ``ConfigGlobal``."""
    cfg = ConfigGlobal.de_dicionario(
        {
            "DEDUP_SIMILARIDADE_AUTOR": "0.85",
            "DEDUP_SIMILARIDADE_TITULO_ESTRITO": "0.94",
            "DEDUP_TOLERANCIA_ANOS": "2",
            "DEDUP_TAMANHO_PREFIXO": "20",
            "DEDUP_TAMANHO_MINIMO_PREFIXO": "10",
        }
    )

    params = ParametrosDeduplicacao.a_partir_config(cfg)

    assert params.limiar_sim_autor == pytest.approx(0.85)
    assert params.limiar_sim_titulo_estrito == pytest.approx(0.94)
    assert params.tolerancia_anos == 2
    assert params.tamanho_prefixo == 20
    assert params.tamanho_minimo_prefixo == 10


def test_pontuar_completude_prioriza_metadados_mais_completos() -> None:
    """Verifica pontuação de completude entre registro rico e registro incompleto."""
    registro_rico = _registro_base(id_ref="REF001")
    registro_pobre = _registro_base(
        id_ref="REF002",
        doi_ou_url="",
        resumo="Resumo curto.",
        autores="",
        veiculo_publicacao="",
        ano="XXXX",
    )

    score_rico, id_rico = pontuar_completude(registro_rico)
    score_pobre, id_pobre = pontuar_completude(registro_pobre)

    assert score_rico > score_pobre
    assert id_rico == "REF001"
    assert id_pobre == "REF002"


@pytest.mark.parametrize(
    ("r1_overrides", "r2_overrides", "esperado_dup", "regra_esperada"),
    [
        (
            {"doi_ou_url": "10.1000/ABC.1", "titulo": "Título A"},
            {"doi_ou_url": "https://doi.org/10.1000/abc.1", "titulo": "Título B"},
            True,
            "DOI_EXATO",
        ),
        (
            {"doi_ou_url": "10.1000/doi-1", "titulo": "Mesmo Título"},
            {"doi_ou_url": "10.1000/doi-2", "titulo": "Mesmo Título"},
            False,
            "",
        ),
        (
            {
                "doi_ou_url": "",
                "titulo": "Algorithmic bias in large language models",
                "autores": "Silva, Maria; Santos, João",
                "ano": "2024",
            },
            {
                "doi_ou_url": "",
                "titulo": "Algorithmic bias in large language models",
                "autores": "Silva, M.; Costa, Pedro",
                "ano": "2025",
            },
            True,
            "TITULO_ANO_AUTOR",
        ),
        (
            {
                "doi_ou_url": "",
                "titulo": "Algorithmic bias in large language models",
                "autores": "",
                "ano": "2024",
            },
            {
                "doi_ou_url": "",
                "titulo": "Algorithmic bias in large language models",
                "autores": "",
                "ano": "2024",
            },
            True,
            "TITULO_ESTRITO",
        ),
        (
            {
                "doi_ou_url": "",
                "titulo": "Bias in language models Part 1",
                "autores": "Silva, Maria",
                "ano": "2024",
            },
            {
                "doi_ou_url": "",
                "titulo": "Bias in language models Part 2",
                "autores": "Silva, Maria",
                "ano": "2024",
            },
            False,
            "",
        ),
        (
            {
                "doi_ou_url": "",
                "titulo": "Bias in language models",
                "autores": "Silva, Maria",
                "ano": "2020",
            },
            {
                "doi_ou_url": "",
                "titulo": "Bias in language models",
                "autores": "Silva, Maria",
                "ano": "2024",
            },
            False,
            "",
        ),
    ],
)
def test_verificar_duplicata_cenarios_principais(
    r1_overrides: dict[str, str],
    r2_overrides: dict[str, str],
    esperado_dup: bool,
    regra_esperada: str,
) -> None:
    """Verifica regras de correspondência e bloqueio de ``verificar_duplicata``."""
    r1 = _registro_base(**r1_overrides)
    r2 = _registro_base(**r2_overrides)

    eh_dup, regra, _ = verificar_duplicata(r1, r2)

    assert eh_dup is esperado_dup
    assert regra == regra_esperada


def test_agrupar_e_consolidar_clusters_inter_bases_e_heranca_campos() -> None:
    """Verifica agrupamento transitivo, consolidação e herança de campos ausentes."""
    r0 = _registro_base(
        id_ref="REF001",
        base_busca="scopus",
        doi_ou_url="https://doi.org/10.1000/scopus-dup",
        resumo="Resumo curto.",
        veiculo_publicacao="",
    )
    r1 = _registro_base(
        id_ref="REF002",
        base_busca="scopus",
        doi_ou_url="https://doi.org/10.1000/scopus-dup",
        veiculo_publicacao="ACM Computing Surveys",
        resumo=(
            "Resumo completo com mais de oitenta caracteres para garantir maior "
            "completude bibliográfica na eleição do registro canônico."
        ),
    )
    r2 = _registro_base(
        id_ref="REF003",
        base_busca="openalex",
        doi_ou_url="https://doi.org/10.1000/scopus-dup",
        titulo="Algorithmic racism in large language models",
        autores="Silva, Ana",
        ano="2024",
    )

    clusters, pares = agrupar_duplicatas([r0, r1, r2])
    unicos, logs = consolidar_clusters([r0, r1, r2], clusters, pares)

    assert len(unicos) == 1
    assert len(logs) == 2
    canonico = unicos[0]
    assert canonico["id_ref"] == "REF002"
    assert canonico["bases_encontradas"] == "scopus; openalex"
    assert set(canonico["ids_duplicados_agrupados"].split("; ")) == {
        "REF001",
        "REF003",
    }
    assert {item["tipo_duplicata"] for item in logs} == {
        "INTER_BASES",
        "INTRA_BASE",
    }


def test_resolver_caminhos_execucao_respeita_overrides_cli(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verifica resolução de caminhos quando argumentos CLI são fornecidos."""
    monkeypatch.setattr(dedup_mod, "DIRETORIO_RAIZ", tmp_path)

    arq_bruto, arq_unico, arq_log = resolver_caminhos_execucao(
        entrada_cli="entrada_custom.csv",
        saida_cli=tmp_path / "saida_custom.csv",
        log_csv_cli="log_custom.csv",
    )

    assert arq_bruto == tmp_path / "entrada_custom.csv"
    assert arq_unico == tmp_path / "saida_custom.csv"
    assert arq_log == tmp_path / "log_custom.csv"


def test_gerar_relatorio_deduplicacao_escreve_markdown_com_metricas(
    tmp_path: Path,
) -> None:
    """Verifica geração do relatório Markdown de deduplicação PRISMA."""
    df_bruto = pd.DataFrame(
        [
            {"id_ref": "REF001", "base_busca": "scopus"},
            {"id_ref": "REF002", "base_busca": "openalex"},
        ]
    )
    df_unico = pd.DataFrame([{"id_ref": "REF001"}])
    logs = [
        {col: "" for col in COLUNAS_LOG_DEDUP}
        | {
            "id_ref_duplicado": "REF002",
            "id_ref_canonico": "REF001",
            "tipo_duplicata": "INTER_BASES",
            "regra_match": "DOI_EXATO",
        }
    ]
    df_log = pd.DataFrame(logs, columns=COLUNAS_LOG_DEDUP)
    destino_md = tmp_path / "relatorio_dedup.md"

    gerar_relatorio_deduplicacao(
        df_bruto=df_bruto,
        df_unico=df_unico,
        df_log=df_log,
        logs_duplicatas=logs,
        nome_bruto="01_identificacao_bruta.csv",
        nome_unico="01_identificacao_unica.csv",
        caminho_relatorio=destino_md,
    )

    assert destino_md.exists()
    conteudo = destino_md.read_text(encoding="utf-8")
    assert "Relatório Auditável de Deduplicação" in conteudo
    assert "`DOI_EXATO`" in conteudo
    assert "`1` inter-bases | `0` intra-base" in conteudo


def test_executar_persiste_artefatos_e_registra_metricas(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verifica fluxo completo de ``executar`` com deduplicação e persistência."""
    monkeypatch.setattr(dedup_mod, "obter_esquema_datapackage", lambda _nome: [])
    entrada = _escrever_csv_bruto(
        tmp_path / "bruta.csv",
        [
            _registro_base(id_ref="REF001", base_busca="scopus"),
            _registro_base(id_ref="REF002", base_busca="openalex"),
            _registro_base(
                id_ref="REF003",
                base_busca="wos",
                titulo="Fairness evaluation in vision transformers",
                doi_ou_url="https://doi.org/10.1000/outro999",
            ),
        ],
    )
    saida = tmp_path / "unica.csv"
    log_csv = tmp_path / "dedup_log.csv"
    relatorio = tmp_path / "relatorio.md"

    resultado = executar(
        config=ConfigGlobal.de_dicionario({}),
        dry_run=False,
        entrada=entrada,
        saida=saida,
        log_csv=log_csv,
        relatorio_md=relatorio,
        criar_backup=False,
    )

    assert resultado.codigo_retorno == CodigoRetorno.SUCESSO
    assert resultado.sucesso is True
    assert resultado.metricas["registros_brutos"] == 3
    assert resultado.metricas["registros_unicos"] == 2
    assert resultado.metricas["duplicatas_removidas"] == 1
    assert saida.exists()
    assert log_csv.exists()
    assert relatorio.exists()


def test_executar_dry_run_nao_grava_arquivos_em_disco(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verifica que ``dry_run=True`` simula sem criar artefatos de saída."""
    monkeypatch.setattr(dedup_mod, "obter_esquema_datapackage", lambda _nome: [])
    entrada = _escrever_csv_bruto(
        tmp_path / "bruta.csv",
        [_registro_base(id_ref="REF001")],
    )
    saida = tmp_path / "unica.csv"
    log_csv = tmp_path / "dedup_log.csv"
    relatorio = tmp_path / "relatorio.md"

    resultado = executar(
        config=ConfigGlobal.de_dicionario({}),
        dry_run=True,
        entrada=entrada,
        saida=saida,
        log_csv=log_csv,
        relatorio_md=relatorio,
        criar_backup=False,
    )

    assert resultado.codigo_retorno == CodigoRetorno.SUCESSO
    assert resultado.dry_run is True
    assert not saida.exists()
    assert not log_csv.exists()
    assert not relatorio.exists()


def test_executar_arquivo_inexistente_retorna_erro_bloqueante(
    tmp_path: Path,
) -> None:
    """Verifica retorno de erro bloqueante quando o arquivo bruto não existe."""
    ausente = tmp_path / "nao_existe.csv"

    resultado = executar(
        config=ConfigGlobal.de_dicionario({}),
        dry_run=True,
        entrada=ausente,
        criar_backup=False,
    )

    assert resultado.codigo_retorno == CodigoRetorno.ERRO_BLOQUEANTE
    assert resultado.sucesso is False
    assert len(resultado.erros) == 1


def test_executar_csv_vazio_retorna_alerta_nao_bloqueante(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verifica retorno de alerta não-bloqueante quando a base bruta está vazia."""
    monkeypatch.setattr(dedup_mod, "obter_esquema_datapackage", lambda _nome: [])
    entrada = _escrever_csv_bruto(tmp_path / "vazia.csv", [])

    resultado = executar(
        config=ConfigGlobal.de_dicionario({}),
        dry_run=True,
        entrada=entrada,
        criar_backup=False,
    )

    assert resultado.codigo_retorno == CodigoRetorno.ALERTA_NAO_BLOQUEANTE
    assert resultado.sucesso is True
    assert resultado.metricas["registros_brutos"] == 0
    assert len(resultado.alertas) == 1


def test_executar_erro_leitura_csv_malformado_retorna_erro_bloqueante(
    tmp_path: Path,
) -> None:
    """Verifica tratamento de erro de decodificação UTF-8 na leitura do CSV."""
    entrada = tmp_path / "invalido.csv"
    entrada.write_bytes(b"\xff\xfe\x00\x00")

    with patch.object(
        pd, "read_csv", side_effect=UnicodeDecodeError("utf-8", b"", 0, 1, "erro")
    ):
        resultado = executar(
            config=ConfigGlobal.de_dicionario({}),
            dry_run=True,
            entrada=entrada,
            criar_backup=False,
        )

    assert resultado.codigo_retorno == CodigoRetorno.ERRO_BLOQUEANTE
    assert resultado.sucesso is False
    assert len(resultado.erros) == 1
