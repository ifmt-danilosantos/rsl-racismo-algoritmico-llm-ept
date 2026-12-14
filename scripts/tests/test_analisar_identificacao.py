"""Testes unitários e de integração isolada para ``analisar_identificacao.py``."""

from __future__ import annotations

from contextlib import ExitStack
import importlib.util
from pathlib import Path
import sys
import types
from unittest.mock import MagicMock, patch

import pandas as pd
import pytest

RAIZ_REPOSITORIO = Path(__file__).resolve().parents[2]
PASTA_SCRIPTS = RAIZ_REPOSITORIO / "scripts"
if str(PASTA_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(PASTA_SCRIPTS))


def _preparar_ambiente_testes() -> None:
    """Garante stubs e constantes ausentes no ambiente antes de importar o alvo."""
    if importlib.util.find_spec("matplotlib") is None:
        mpl_mod = types.ModuleType("matplotlib")
        mpl_mod.use = lambda *_args, **_kwargs: None  # type: ignore[attr-defined]

        pyplot_mod = types.ModuleType("matplotlib.pyplot")
        pyplot_mod.subplots = MagicMock(  # type: ignore[attr-defined]
            return_value=(MagicMock(), MagicMock())
        )
        pyplot_mod.close = MagicMock()  # type: ignore[attr-defined]
        pyplot_mod.rcParams = {}  # type: ignore[attr-defined]

        patches_mod = types.ModuleType("matplotlib.patches")
        patches_mod.Patch = MagicMock  # type: ignore[attr-defined]

        sys.modules.setdefault("matplotlib", mpl_mod)
        sys.modules.setdefault("matplotlib.pyplot", pyplot_mod)
        sys.modules.setdefault("matplotlib.patches", patches_mod)

    import base as base_pkg  # noqa: PLC0415

    raiz = Path(getattr(base_pkg, "DIRETORIO_RAIZ", RAIZ_REPOSITORIO))
    defaults_base: dict[str, object] = {
        "PASTA_DADOS": raiz / "dados",
        "PASTA_FIGURAS": raiz / "figuras",
        "PASTA_LOGS": raiz / "logs",
        "PASTA_REPORT": raiz / "report",
        "SENTINELAS_NULAS": ["", "N/A", "NA", "NAN", "NONE", "NULL", "-"],
        "VEICULOS_GENERICOS": ["google scholar", "scielo"],
        "STOPWORDS_TRILINGUES": frozenset(
            {
                "the",
                "and",
                "of",
                "in",
                "on",
                "for",
                "to",
                "a",
                "an",
                "de",
                "da",
                "do",
                "das",
                "dos",
                "em",
                "no",
                "na",
                "el",
                "la",
                "los",
                "las",
                "en",
                "por",
                "para",
            }
        ),
    }
    for nome_attr, valor_padrao in defaults_base.items():
        if not hasattr(base_pkg, nome_attr):
            setattr(base_pkg, nome_attr, valor_padrao)


_preparar_ambiente_testes()

import analisar_identificacao as ai  # noqa: E402
from base import CodigoRetorno, ConfigGlobal  # noqa: E402


@pytest.fixture()
def dados_familia_01() -> dict[str, pd.DataFrame]:
    """Monta DataFrames sintéticos da Família 01 com sobreposição e lacunas."""
    df_bases = pd.DataFrame(
        [
            {"id_base": "B1", "nome_base": "Scopus"},
            {"id_base": "B2", "nome_base": "OpenAlex"},
        ]
    )
    df_strings = pd.DataFrame(
        [
            {"id_string": "S1", "eixo": "Eixo 1 - Racismo Algorítmico"},
            {"id_string": "S2", "eixo": "Eixo 2 - LLMs e Equidade"},
        ]
    )
    df_bruta = pd.DataFrame(
        [
            {
                "id_ref": "REF001",
                "id_base": "B1",
                "id_string": "S1",
                "titulo": "Algorithmic Bias in Large Language Models",
                "autores": "Ana Silva; Bruno Souza",
                "ano": "2024",
                "periodico": "AI and Society",
                "doi": "10.1000/xyz123",
                "url": "https://example.org/1",
                "resumo": "Auditing racial bias in language models.",
                "palavras_chave": "racism; llm",
                "idioma": "en",
                "tipo_documento": "article",
                "acesso_aberto": "gold",
            },
            {
                "id_ref": "REF002",
                "id_base": "B1",
                "id_string": "S1",
                "titulo": "Algorithmic Bias in Large Language Models",
                "autores": "Ana Silva; Bruno Souza",
                "ano": "2024",
                "periodico": "AI and Society",
                "doi": "10.1000/xyz123",
                "url": "",
                "resumo": "",
                "palavras_chave": "",
                "idioma": "",
                "tipo_documento": "",
                "acesso_aberto": "false",
            },
            {
                "id_ref": "REF003",
                "id_base": "B2",
                "id_string": "S2",
                "titulo": "Racismo Algorítmico em Modelos de Linguagem",
                "autores": "Carla Lima",
                "ano": "2025",
                "periodico": "Revista Brasileira de Computação",
                "doi": "",
                "url": "https://example.org/3",
                "resumo": "Estudo sobre vieses raciais em LLMs.",
                "palavras_chave": "racismo algorítmico, equidade",
                "idioma": "",
                "tipo_documento": "",
                "acesso_aberto": "true",
            },
        ]
    )
    df_completa = pd.DataFrame(
        [
            {
                "id_ref": "REF001",
                "id_base": "B1; B2",
                "id_string": "S1; S2",
                "titulo": "Algorithmic Bias in Large Language Models",
                "autores": "Ana Silva; Bruno Souza",
                "ano": "2024",
                "periodico": "AI and Society",
                "doi": "https://doi.org/10.1000/xyz123",
                "url": "https://example.org/1",
                "resumo": "Auditing racial bias in language models.",
                "palavras_chave": "racism; llm; fairness",
                "idioma": "en",
                "tipo_documento": "article",
                "acesso_aberto": "gold",
            },
            {
                "id_ref": "REF003",
                "id_base": "B2",
                "id_string": "S2",
                "titulo": "Racismo Algorítmico em Modelos de Linguagem",
                "autores": "Carla Lima",
                "ano": "2025",
                "periodico": "Revista Brasileira de Computação",
                "doi": "",
                "url": "https://example.org/3",
                "resumo": "Estudo sobre vieses raciais em LLMs.",
                "palavras_chave": "racismo algorítmico, equidade",
                "idioma": "",
                "tipo_documento": "",
                "acesso_aberto": "true",
            },
        ]
    )
    df_dedup = pd.DataFrame(
        [{"id_ref_duplicado": "REF002", "regra_match": "doi_exato"}]
    )
    return {
        "bases": df_bases,
        "strings": df_strings,
        "bruta": df_bruta,
        "completa": df_completa,
        "dedup": df_dedup,
    }


@pytest.fixture()
def caminhos_csv_temp(
    tmp_path: Path, dados_familia_01: dict[str, pd.DataFrame]
) -> dict[str, Path]:
    """Persiste os DataFrames sintéticos em arquivos CSV temporários."""
    caminhos: dict[str, Path] = {}
    for chave, df in dados_familia_01.items():
        destino = tmp_path / f"{chave}.csv"
        df.to_csv(destino, index=False, encoding="utf-8")
        caminhos[chave] = destino
    return caminhos


@pytest.mark.parametrize(
    ("bruto", "esperado"),
    [
        ("Ana Silva; Bruno Souza; Ana Silva", ["Ana Silva", "Bruno Souza"]),
        ("Maria Costa and João Pereira", ["Maria Costa", "João Pereira"]),
        ("et al.", []),
        ("", []),
    ],
)
def test_extrair_autores_lista_formatos_variados_deduplica_e_filtra(
    bruto: str, esperado: list[str]
) -> None:
    """Verifica extração, filtragem de ruídos e deduplicação de autores."""
    autores = ai._extrair_autores_lista(bruto)

    assert autores == esperado


def test_detectar_coluna_ausente_obrigatoria_levanta_key_error() -> None:
    """Garante KeyError quando coluna obrigatória inexiste no DataFrame."""
    df = pd.DataFrame({"coluna_incompativel": ["abc"]})

    with pytest.raises(KeyError):
        ai.detectar_coluna(df, ("id_base", "base"), obrigatoria=True)


def test_extrair_series_doi_url_colunas_separadas_e_unificada() -> None:
    """Verifica extração de DOI puro, URL doi.org, URL web e coluna unificada."""
    df_separado = pd.DataFrame(
        [
            {"doi": "10.1000/abc123", "url": "https://example.org/a"},
            {"doi": "https://doi.org/10.1000/def456", "url": ""},
            {"doi": "", "url": "https://example.org/c"},
            {"doi": "", "url": ""},
        ]
    )
    df_unificado = pd.DataFrame(
        [
            {"doi_ou_url": "10.1000/uni789"},
            {"doi_ou_url": "https://example.org/uni"},
            {"doi_ou_url": "N/A"},
        ]
    )

    s_doi_sep, s_url_sep, tem_doi_sep, tem_url_sep = ai._extrair_series_doi_url(
        df_separado
    )
    s_doi_uni, s_url_uni, tem_doi_uni, tem_url_uni = ai._extrair_series_doi_url(
        df_unificado
    )

    assert tem_doi_sep is True
    assert tem_url_sep is True
    assert s_doi_sep.tolist() == [True, True, False, False]
    assert s_url_sep.tolist() == [True, False, True, False]

    assert tem_doi_uni is True
    assert tem_url_uni is True
    assert s_doi_uni.tolist() == [True, False, False]
    assert s_url_uni.tolist() == [False, True, False]


def test_calcular_metricas_bases_com_sobreposicao_calcula_alcance_e_duplicatas(
    dados_familia_01: dict[str, pd.DataFrame],
) -> None:
    """Confere atribuição primária, alcance multivalorado e taxa de sobreposição."""
    tabela, stats = ai.calcular_metricas_bases(dados_familia_01)
    linha_b1 = tabela.loc[tabela["id_base"] == "B1"].iloc[0]
    linha_b2 = tabela.loc[tabela["id_base"] == "B2"].iloc[0]

    assert int(linha_b1["registros_brutos"]) == 2
    assert int(linha_b1["registros_unicos_primarios"]) == 1
    assert int(linha_b1["alcance_total_unicos"]) == 1
    assert int(linha_b1["duplicatas_removidas"]) == 1
    assert int(linha_b2["alcance_total_unicos"]) == 2
    assert stats["obras_multi_base"] == 1
    assert stats["taxa_sobreposicao_pct"] == 50.0


def test_calcular_completude_pos_enriquecimento_calcula_ganho_percentual(
    dados_familia_01: dict[str, pd.DataFrame],
) -> None:
    """Valida completude antes e depois do enriquecimento para campos-chave."""
    df_comp = ai.calcular_completude(
        dados_familia_01["bruta"], dados_familia_01["completa"]
    )
    linha_resumo = df_comp.loc[df_comp["campo"] == "resumo"].iloc[0]

    assert float(linha_resumo["completude_bruta_pct"]) == pytest.approx(66.67)
    assert float(linha_resumo["completude_completa_pct"]) == 100.0
    assert float(linha_resumo["ganho_pp"]) == pytest.approx(33.33)


def test_analisar_idioma_estimado_titulos_com_lacuna_infere_idioma_pelo_titulo(
    dados_familia_01: dict[str, pd.DataFrame],
) -> None:
    """Verifica inferência de idioma quando o metadado oficial está vazio."""
    df_idioma, stats = ai.analisar_idioma_estimado_titulos(
        dados_familia_01["completa"]
    )
    contagens = dict(
        zip(df_idioma["idioma_estimado"], df_idioma["registros_totais"])
    )

    assert contagens["Inglês"] == 1
    assert contagens["Português"] == 1
    assert stats["sem_metadado_oficial"] == 1
    assert stats["recuperados_via_titulo"] == 1


def test_analisar_diagnostico_qualidade_metadados_identifica_pendencias_e_integridade(
    dados_familia_01: dict[str, pd.DataFrame],
) -> None:
    """Audita pendências de metadados e taxa de integridade na base completa."""
    df_diag, stats = ai.analisar_diagnostico_qualidade_metadados(
        dados_familia_01, ano_minimo=2000, ano_maximo=2026
    )
    mapa_afetados = dict(
        zip(df_diag["indicador_qualidade"], df_diag["registros_afetados"])
    )

    assert mapa_afetados["DOI ausente"] == 1
    assert stats["total_registros"] == 2
    assert stats["obras_metadados_integros"] == 2
    assert stats["taxa_integridade_plena_pct"] == 100.0
    assert stats["obras_com_alguma_pendencia"] == 0


def test_analisar_tipologia_por_veiculo_combina_metadado_heuristica_e_genericos() -> None:
    """Verifica tipologia por metadado oficial, heurística e veículos genéricos/vazios."""
    df_comp = pd.DataFrame(
        [
            {
                "periodico": "AI and Society",
                "tipo_documento": "article",
            },
            {
                "periodico": "Proceedings of ICML",
                "tipo_documento": "",
            },
            {
                "periodico": "Google Scholar",
                "tipo_documento": "",
            },
            {
                "periodico": "",
                "tipo_documento": "",
            },
        ]
    )

    df_tipologia, stats = ai.analisar_tipologia_por_veiculo(df_comp)
    mapa_obras = dict(
        zip(df_tipologia["tipologia_documental"], df_tipologia["obras"])
    )

    assert mapa_obras["Periódico Científico"] == 1
    assert mapa_obras["Conferência / Anais de Evento"] == 1
    assert mapa_obras["Outros / Não classificado"] == 1
    assert mapa_obras["Não identificado"] == 1
    assert stats["total_obras"] == 4
    assert stats["classificadas_via_heuristica"] == 3
    assert stats["taxa_inferencia_heuristica_pct"] == 75.0


def test_auditar_deduplicacao_log_vazio_e_preenchido() -> None:
    """Garante DataFrame vazio para log vazio e agregação de regras quando preenchido."""
    df_vazio = ai.auditar_deduplicacao_log(pd.DataFrame())
    df_preenchido = ai.auditar_deduplicacao_log(
        pd.DataFrame(
            [
                {"id_ref_duplicado": "D1", "regra_match": "doi_exato"},
                {"id_ref_duplicado": "D2", "regra_match": "doi_exato"},
                {"id_ref_duplicado": "D3", "regra_match": "titulo_ano"},
            ]
        )
    )
    mapa_ocorrencias = dict(
        zip(
            df_preenchido["criterio_deduplicacao"],
            df_preenchido["ocorrencias"],
        )
    )

    assert df_vazio.empty
    assert mapa_ocorrencias["doi_exato"] == 2
    assert mapa_ocorrencias["titulo_ano"] == 1


def test_executar_dry_run_nao_persiste_artefatos_e_preenche_metricas(
    caminhos_csv_temp: dict[str, Path], tmp_path: Path
) -> None:
    """Garante que dry_run executa em memória sem criar arquivos de saída."""
    cfg = ConfigGlobal.de_dicionario(
        {"ANO_MINIMO_VALIDO": "2000", "ANO_MAXIMO_VALIDO": "2026"}
    )
    dir_dados = tmp_path / "out_dados"
    dir_fig = tmp_path / "out_fig"
    dir_rep = tmp_path / "out_rep"

    resultado = ai.executar(
        cfg,
        dry_run=True,
        caminhos_entrada=caminhos_csv_temp,
        pasta_dados=dir_dados,
        pasta_figuras=dir_fig,
        pasta_report=dir_rep,
    )

    assert resultado.dry_run is True
    assert resultado.metricas["registros_brutos"] == 3
    assert resultado.metricas["registros_unicos"] == 2
    assert not dir_dados.exists()
    assert not dir_fig.exists()
    assert not dir_rep.exists()


def test_executar_fluxo_completo_gera_csvs_e_relatorio_markdown(
    caminhos_csv_temp: dict[str, Path], tmp_path: Path
) -> None:
    """Valida geração de CSVs e relatório Markdown isolando funções plotar_*."""
    cfg = ConfigGlobal.de_dicionario(
        {
            "ANO_MINIMO_VALIDO": "2000",
            "ANO_MAXIMO_VALIDO": "2026",
            "ANALISE_TOP_N_PADRAO": "10",
            "ANALISE_TOP_N_LEXICO": "10",
        }
    )
    dir_dados = tmp_path / "dados"
    dir_fig = tmp_path / "figuras"
    dir_rep = tmp_path / "report"

    # Isola todas as funções plotar_* existentes no módulo para evitar stubs gráficos.
    nomes_plot = [nome for nome in vars(ai) if nome.startswith("plotar_")]
    with ExitStack() as stack:
        for nome_func in nomes_plot:
            stack.enter_context(patch.object(ai, nome_func, return_value=None))
        resultado = ai.executar(
            cfg,
            dry_run=False,
            caminhos_entrada=caminhos_csv_temp,
            pasta_dados=dir_dados,
            pasta_figuras=dir_fig,
            pasta_report=dir_rep,
        )

    relatorio = dir_rep / "analise_familia_01.md"
    assert resultado.codigo_retorno in (
        CodigoRetorno.SUCESSO,
        CodigoRetorno.ALERTA_NAO_BLOQUEANTE,
    )
    assert (dir_dados / "resumo_01_prisma_bases.csv").exists()
    assert relatorio.exists()
    assert "Síntese PRISMA" in relatorio.read_text(encoding="utf-8")


def test_executar_arquivo_obrigatorio_ausente_retorna_erro_bloqueante(
    tmp_path: Path,
) -> None:
    """Garante ERRO_BLOQUEANTE quando um artefato obrigatório não existe."""
    caminhos_ausentes = {
        "bases": tmp_path / "ausente_bases.csv",
        "strings": tmp_path / "ausente_strings.csv",
        "bruta": tmp_path / "ausente_bruta.csv",
        "completa": tmp_path / "ausente_completa.csv",
        "dedup": tmp_path / "ausente_dedup.csv",
    }

    resultado = ai.executar(
        ConfigGlobal.de_dicionario({}),
        dry_run=False,
        caminhos_entrada=caminhos_ausentes,
        pasta_dados=tmp_path / "dados",
        pasta_figuras=tmp_path / "figuras",
        pasta_report=tmp_path / "report",
    )

    assert resultado.codigo_retorno == CodigoRetorno.ERRO_BLOQUEANTE
    assert len(resultado.erros) >= 1
