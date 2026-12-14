"""Testes unitários e de integração para `auditar_falsos_positivos.py`."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path
import sys
from typing import Any

import pandas as pd
import pytest

from base.config_global import ConfigGlobal
from base.etapa_protocolo import CodigoRetorno, ResultadoEtapa


def _localizar_arquivo_alvo() -> Path:
    """Resolve o caminho do script alvo independentemente do diretório de teste."""
    aqui = Path(__file__).resolve().parent
    pasta_scripts = aqui if (aqui / "base").exists() else aqui.parent
    raiz_projeto = pasta_scripts.parent

    for diretorio in (raiz_projeto, pasta_scripts):
        if diretorio.exists() and str(diretorio) not in sys.path:
            sys.path.insert(0, str(diretorio))

    candidatos = [
        pasta_scripts / "auditar_falsos_positivos.py",
        pasta_scripts / "auditar_falsos_positivos_2.py",
        raiz_projeto / "auditar_falsos_positivos.py",
        raiz_projeto / "auditar_falsos_positivos_2.py",
    ]
    for candidato in candidatos:
        if candidato.exists():
            return candidato

    raise FileNotFoundError(
        "Não foi encontrado `auditar_falsos_positivos.py` em "
        + ", ".join(str(p) for p in candidatos)
    )


def _carregar_modulo_auditoria() -> Any:
    """Carrega o módulo alvo com nome canônico `auditar_falsos_positivos`."""
    caminho_script = _localizar_arquivo_alvo()
    spec = importlib.util.spec_from_file_location(
        "auditar_falsos_positivos", caminho_script
    )
    if spec is None or spec.loader is None:
        raise ImportError(f"Não foi possível carregar o módulo em {caminho_script}")

    modulo = importlib.util.module_from_spec(spec)
    sys.modules["auditar_falsos_positivos"] = modulo
    spec.loader.exec_module(modulo)
    return modulo


@pytest.fixture
def mod_fp() -> Any:
    """Retorna o módulo `auditar_falsos_positivos` carregado de forma isolada."""
    return _carregar_modulo_auditoria()


@pytest.fixture
def config_padrao() -> ConfigGlobal:
    """Cria instância isolada de `ConfigGlobal` em memória para testes."""
    return ConfigGlobal.de_dicionario(
        {
            "FP_LIMIAR_COMPATIBILIDADE": "0.25",
            "FP_MIN_CHARS_RESUMO": "100",
        },
        respeitar_env=False,
    )


def _escrever_csv_identificacao(caminho: Path, registros: list[dict[str, str]]) -> Path:
    """Grava um CSV mínimo de identificação completa no diretório temporário."""
    colunas = [
        "id_ref",
        "titulo",
        "resumo",
        "doi_ou_url",
        "status_triagem",
    ]
    df = pd.DataFrame(registros, columns=colunas).fillna("")
    df.to_csv(caminho, index=False, encoding="utf-8")
    return caminho


def _escrever_csv_triagem(caminho: Path, registros: list[dict[str, str]]) -> Path:
    """Grava um CSV mínimo de triagem com `id_ref` e `status_triagem`."""
    df = pd.DataFrame(registros, columns=["id_ref", "status_triagem"]).fillna("")
    df.to_csv(caminho, index=False, encoding="utf-8")
    return caminho


def test_normalizar_remove_acentos_pontuacao_e_trata_nulos(mod_fp: Any) -> None:
    """Verifica remoção de acentos e pontuação e tratamento de valores nulos."""
    # Arrange
    texto_bruto = "Racismo Algorítmico: LLMs, Ética & Justiça (2025)!"

    # Act
    resultado_texto = mod_fp.normalizar(texto_bruto)
    resultado_nulo = mod_fp.normalizar(None)
    resultado_nan = mod_fp.normalizar(float("nan"))

    # Assert
    assert resultado_texto == "racismo algoritmico  llms  etica   justica  2025  "
    assert resultado_nulo == ""
    assert resultado_nan == ""


@pytest.mark.parametrize(
    ("texto", "esperado"),
    [
        ("Este é um estudo sobre o tema e a análise do caso", "pt_es"),
        ("This is a study on the topic and the analysis of the paper", "en"),
        ("", "desconhecido"),
    ],
)
def test_detectar_idioma_predominante_casos_conhecidos(
    mod_fp: Any, texto: str, esperado: str
) -> None:
    """Verifica detecção de idioma predominante para textos em PT/ES, EN e vazio."""
    # Arrange / Act
    idioma = mod_fp.detectar_idioma_predominante(texto)

    # Assert
    assert idioma == esperado


def test_extrair_radicais_retorna_radicais_e_numeros(mod_fp: Any) -> None:
    """Verifica extração de radicais lexicais e tokens numéricos relevantes."""
    # Arrange
    texto = "Auditoria algorítmica em modelos de linguagem 2026"

    # Act
    radicais = mod_fp.extrair_radicais(texto)

    # Assert
    assert "audit" in radicais
    assert "algor" in radicais
    assert "model" in radicais
    assert "lingu" in radicais
    assert "2026" in radicais


def test_avaliar_compatibilidade_resumo_vazio_retorna_score_um(mod_fp: Any) -> None:
    """Verifica que resumo vazio retorna pontuação máxima sem penalidade."""
    # Arrange
    titulo = "Racismo algorítmico em grandes modelos de linguagem"

    # Act
    score, ausentes, alerta = mod_fp.avaliar_compatibilidade(titulo, "   ")

    # Assert
    assert score == 1.0
    assert ausentes == []
    assert alerta == ""


def test_avaliar_compatibilidade_padrao_generico_retorna_zero(mod_fp: Any) -> None:
    """Verifica sinalização e pontuação zero para resumos com padrão genérico."""
    # Arrange
    titulo = "Bias in transformer language models"
    resumo = "Esta coletânea reúne capítulos diversos sobre cultura digital sem relação."

    # Act
    score, ausentes, alerta = mod_fp.avaliar_compatibilidade(titulo, resumo)

    # Assert
    assert score == 0.0
    assert ausentes == []
    assert "genérico" in alerta.lower()


def test_avaliar_compatibilidade_resumo_curto_retorna_score_baixo(mod_fp: Any) -> None:
    """Verifica pontuação baixa e aviso de tamanho mínimo para resumos curtos."""
    # Arrange
    titulo = "Algorithmic fairness in hiring systems"
    resumo_curto = "Short abstract."

    # Act
    score, ausentes, alerta = mod_fp.avaliar_compatibilidade(
        titulo, resumo_curto, min_chars_resumo=100
    )

    # Assert
    assert score == 0.10
    assert ausentes == []
    assert "100 caracteres" in alerta


def test_avaliar_compatibilidade_obra_bilingue_sinaliza_alerta_especifico(
    mod_fp: Any,
) -> None:
    """Verifica alerta específico quando título e resumo estão em idiomas distintos."""
    # Arrange
    titulo_en = "The impact of algorithmic bias on the fairness of automated decisions"
    resumo_pt = (
        "Este trabalho analisa as dimensões sociais da automação e dos sistemas "
        "computacionais em contextos contemporâneos de decisão pública."
    )

    # Act
    score, ausentes, alerta = mod_fp.avaliar_compatibilidade(
        titulo_en, resumo_pt, limiar=0.50
    )

    # Assert
    assert score < 0.50
    assert len(ausentes) > 0
    assert "bilíngue" in alerta.lower()


def test_auditar_registros_prioriza_aprovado_e_separa_bilingues(mod_fp: Any) -> None:
    """Verifica ordenação por prioridade e isolamento de casos bilíngues e vazios."""
    # Arrange
    df = pd.DataFrame(
        [
            {
                "id_ref": "REF002",
                "titulo": "Racismo algorítmico em modelos neurais",
                "resumo": (
                    "Estudo detalhado sobre botânica tropical, cultivo de soja e "
                    "manejo de solo no cerrado brasileiro durante a safra anual."
                ),
                "doi_ou_url": "https://doi.org/10.1000/ref002",
                "status_triagem": "Excluído",
            },
            {
                "id_ref": "REF001",
                "titulo": "Racismo algorítmico em modelos neurais",
                "resumo": (
                    "Estudo detalhado sobre botânica tropical, cultivo de soja e "
                    "manejo de solo no cerrado brasileiro durante a safra anual."
                ),
                "doi_ou_url": "https://doi.org/10.1000/ref001",
                "status_triagem": "Aprovado",
            },
            {
                "id_ref": "REF003",
                "titulo": "The impact of algorithmic bias on the fairness of models",
                "resumo": (
                    "Este artigo discute as dimensões da automação e dos sistemas "
                    "computacionais na sociedade contemporânea em português."
                ),
                "doi_ou_url": "",
                "status_triagem": "Pendente",
            },
            {
                "id_ref": "REF004",
                "titulo": "Sem resumo na base",
                "resumo": "",
                "doi_ou_url": "",
                "status_triagem": "Aprovado",
            },
        ]
    )
    mapa_triagem = {"REF001": "Aprovado", "REF002": "Excluído", "REF003": "Pendente"}
    blacklist_atual = {"REF002": "Bloqueado anteriormente"}

    # Act
    total_resumo, suspeitos, novos_suspeitos = mod_fp.auditar_registros(
        df=df,
        mapa_triagem=mapa_triagem,
        blacklist_atual=blacklist_atual,
        limiar=0.50,
    )

    # Assert
    assert total_resumo == 3
    assert [item["id_ref"] for item in suspeitos] == ["REF001", "REF002", "REF003"]
    assert [item["id_ref"] for item in novos_suspeitos] == ["REF001"]


def test_carregar_blacklist_suporta_dict_lista_e_arquivo_inexistente(
    mod_fp: Any, tmp_path: Path
) -> None:
    """Verifica leitura de *blacklist* em formato dicionário, lista ou ausente."""
    # Arrange
    arq_dict = tmp_path / "bl_dict.json"
    arq_dict.write_text(
        json.dumps({"ids_bloqueados": {"REF010": "Falso positivo confirmado"}}),
        encoding="utf-8",
    )
    arq_lista = tmp_path / "bl_lista.json"
    arq_lista.write_text(
        json.dumps({"ids_bloqueados": ["REF020"]}),
        encoding="utf-8",
    )
    arq_inexistente = tmp_path / "nao_existe.json"

    # Act
    res_dict = mod_fp.carregar_blacklist(arq_dict)
    res_lista = mod_fp.carregar_blacklist(arq_lista)
    res_ausente = mod_fp.carregar_blacklist(arq_inexistente)

    # Assert
    assert res_dict == {"REF010": "Falso positivo confirmado"}
    assert res_lista == {"REF020": "Bloqueado manualmente"}
    assert res_ausente == {}


def test_renderizar_relatorio_markdown_omite_bilingues_do_bloco_json(
    mod_fp: Any, tmp_path: Path
) -> None:
    """Verifica que o relatório Markdown inclui suspeitos e omite bilíngues no JSON."""
    # Arrange
    suspeitos = [
        {
            "id_ref": "REF001",
            "status": "Aprovado",
            "prioridade": 0,
            "na_blacklist": False,
            "bilingue": False,
            "score": 0.0,
            "alerta": "Baixa correspondência temática entre título e resumo",
            "titulo": "Título A",
            "resumo_inicio": "Resumo incompatível sobre agricultura.",
            "ausentes": "racismo, modelos",
            "link": "https://example.org/ref001",
        },
        {
            "id_ref": "REF005",
            "status": "Pendente",
            "prioridade": 1,
            "na_blacklist": False,
            "bilingue": True,
            "score": 0.1,
            "alerta": "Possível obra bilíngue",
            "titulo": "English Title",
            "resumo_inicio": "Resumo em português.",
            "ausentes": "english, title",
            "link": "Vazio",
        },
    ]
    novos_suspeitos = [suspeitos[0]]

    # Act
    md = mod_fp.renderizar_relatorio_markdown(
        total_obras=2,
        total_com_resumo=2,
        suspeitos=suspeitos,
        novos_suspeitos=novos_suspeitos,
        arq_entrada=tmp_path / "01_identificacao_completa.csv",
        arq_triagem=tmp_path / "02_triagem_decisao.csv",
        limiar=0.25,
    )

    # Assert
    assert "# Relatório de Auditoria de Falsos Positivos" in md
    assert '"REF001"' in md
    assert '"REF005"' not in md


def test_executar_gera_relatorio_e_retorna_alerta_quando_ha_suspeitos(
    mod_fp: Any,
    config_padrao: ConfigGlobal,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """Verifica geração de relatório e código de alerta quando há suspeitos."""
    # Arrange
    arq_entrada = _escrever_csv_identificacao(
        tmp_path / "01_identificacao_completa.csv",
        [
            {
                "id_ref": "REF001",
                "titulo": "Racismo algorítmico em modelos de linguagem",
                "resumo": (
                    "Esta coletânea reúne artigos variados sobre arquitetura medieval, "
                    "cerâmica artesanal e rotas comerciais do século quinze."
                ),
                "doi_ou_url": "https://doi.org/10.1000/suspeito",
                "status_triagem": "Aprovado",
            }
        ],
    )
    arq_triagem = _escrever_csv_triagem(
        tmp_path / "02_triagem_decisao.csv",
        [{"id_ref": "REF001", "status_triagem": "Aprovado"}],
    )
    arq_blacklist = tmp_path / "blacklist_enriquecimento.json"
    arq_blacklist.write_text(json.dumps({"ids_bloqueados": {}}), encoding="utf-8")
    arq_relatorio = tmp_path / "relatorio_falsos_positivos.md"

    monkeypatch.setattr(
        mod_fp, "resolver_caminhos", lambda _ent, _tri: (arq_entrada, arq_triagem)
    )

    # Act
    resultado: ResultadoEtapa = mod_fp.executar(
        config=config_padrao,
        dry_run=False,
        caminho_blacklist=arq_blacklist,
        caminho_relatorio=arq_relatorio,
    )

    # Assert
    assert resultado.codigo_retorno == CodigoRetorno.ALERTA_NAO_BLOQUEANTE
    assert resultado.metricas["novos_candidatos_blacklist"] == 1
    assert resultado.metricas["aprovados_sinalizados"] == 1
    assert arq_relatorio.exists()
    assert str(arq_relatorio) in resultado.artefatos_gerados


def test_executar_dry_run_nao_grava_relatorio_em_disco(
    mod_fp: Any,
    config_padrao: ConfigGlobal,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """Verifica que `dry_run=True` não persiste relatório nem registra artefatos."""
    # Arrange
    arq_entrada = _escrever_csv_identificacao(
        tmp_path / "01_identificacao_completa.csv",
        [
            {
                "id_ref": "REF001",
                "titulo": "Algorithmic fairness in language models",
                "resumo": (
                    "Algorithmic fairness in language models is evaluated across "
                    "benchmark datasets to measure bias mitigation and model stability."
                ),
                "doi_ou_url": "https://doi.org/10.1000/ok",
                "status_triagem": "Aprovado",
            }
        ],
    )
    arq_triagem = _escrever_csv_triagem(
        tmp_path / "02_triagem_decisao.csv",
        [{"id_ref": "REF001", "status_triagem": "Aprovado"}],
    )
    arq_relatorio = tmp_path / "relatorio_dry_run.md"
    monkeypatch.setattr(
        mod_fp, "resolver_caminhos", lambda _ent, _tri: (arq_entrada, arq_triagem)
    )

    # Act
    resultado = mod_fp.executar(
        config=config_padrao,
        dry_run=True,
        caminho_blacklist=tmp_path / "inexistente.json",
        caminho_relatorio=arq_relatorio,
    )

    # Assert
    assert resultado.codigo_retorno == CodigoRetorno.SUCESSO
    assert resultado.dry_run is True
    assert not arq_relatorio.exists()
    assert resultado.artefatos_gerados == []


def test_executar_arquivo_ausente_retorna_erro_bloqueante(
    mod_fp: Any,
    config_padrao: ConfigGlobal,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """Verifica retorno de `ERRO_BLOQUEANTE` quando o CSV de entrada inexiste."""
    # Arrange
    arq_ausente = tmp_path / "nao_existe.csv"
    arq_triagem = tmp_path / "triagem.csv"
    monkeypatch.setattr(
        mod_fp, "resolver_caminhos", lambda _ent, _tri: (arq_ausente, arq_triagem)
    )

    # Act
    resultado = mod_fp.executar(
        config=config_padrao,
        dry_run=False,
        caminho_relatorio=tmp_path / "relatorio.md",
    )

    # Assert
    assert resultado.codigo_retorno == CodigoRetorno.ERRO_BLOQUEANTE
    assert resultado.sucesso is False
    assert len(resultado.erros) == 1
