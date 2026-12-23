"""Testes unitários para familia_02/regras_padrao.py."""

from __future__ import annotations

import pytest

from familia_02.catalogo import CatalogoCriterios
from familia_02.constantes import (
    AcaoAvaliacao,
    ContextoAvaliacao,
    CriterioProtocolo,
    FaseExecucao,
    PoliticaRevisao,
    StatusTriagem,
    TipoCriterio,
)
from familia_02.regras_padrao import (
    RegraCoberturaTematicaCI01,
    RegraDuplicataLogCE03,
    RegraIdiomaCE02,
    RegraJanelaTemporalCE01,
    RegraResumoAusenteOuGenericoCE04,
    criar_avaliadores_padrao,
    registrar_regras_padrao,
)


def _politica(
    *,
    ano_inicio: int = 2015,
    ano_fim: int = 2026,
    idiomas: tuple[str, ...] = ("pt", "en"),
    auto_exclusao: bool = True,
    auto_inclusao: bool = True,
) -> PoliticaRevisao:
    return PoliticaRevisao(
        id_revisao="REV01",
        titulo_revisao="Revisão Teste",
        ano_inicio=ano_inicio,
        ano_fim=ano_fim,
        idiomas_permitidos=idiomas,
        permitir_auto_exclusao=auto_exclusao,
        permitir_auto_inclusao=auto_inclusao,
        status_protocolo="ativo",
        versao_protocolo="1.0",
    )


def _ctx(
    codigo: str,
    tipo: TipoCriterio,
    politica: PoliticaRevisao,
    *,
    parametros: dict[str, object] | None = None,
    apoios: dict[str, object] | None = None,
) -> ContextoAvaliacao:
    criterio = CriterioProtocolo(
        id_revisao=politica.id_revisao,
        codigo_criterio=codigo,
        tipo=tipo,
        etapa_aplicacao="inclusao" if tipo == TipoCriterio.INCLUSAO else "exclusao",
        execucao_automatica=True,
        status_uso="ativo",
        prioridade=1,
        parametros=dict(parametros or {}),
        presets=(),
        observacao="",
    )
    return ContextoAvaliacao(
        exec_id="exec-test",
        politica=politica,
        criterio=criterio,
        parametros=dict(parametros or {}),
        apoios=dict(apoios or {}),
        colunas_disponiveis=frozenset({"id_ref", "titulo", "ano", "resumo", "idioma"}),
    )


def test_regra_janela_temporal_ce01_exclui_fora_e_ignora_bloqueio() -> None:
    regra = RegraJanelaTemporalCE01()
    ctx = _ctx("CE01", TipoCriterio.EXCLUSAO, _politica(ano_inicio=2018, ano_fim=2025))

    res_fora = regra({"id_ref": "REF001", "ano": "2010"}, ctx)
    assert res_fora.aplicou is True
    assert res_fora.acao == AcaoAvaliacao.EXCLUIR
    assert res_fora.status_sugerido == StatusTriagem.EXCLUIDO

    res_dentro = regra({"id_ref": "REF002", "ano": "2022"}, ctx)
    assert res_dentro.aplicou is False
    assert res_dentro.acao == AcaoAvaliacao.IGNORAR

    ctx_sem_auto = _ctx(
        "CE01",
        TipoCriterio.EXCLUSAO,
        _politica(ano_inicio=2018, ano_fim=2025, auto_exclusao=False),
    )
    res_bloqueado = regra({"id_ref": "REF003", "ano": "2010"}, ctx_sem_auto)
    assert res_bloqueado.aplicou is False


def test_regra_idioma_ce02_detecta_fora_do_protocolo() -> None:
    regra = RegraIdiomaCE02()
    ctx = _ctx("CE02", TipoCriterio.EXCLUSAO, _politica(idiomas=("pt", "en")))

    res = regra(
        {
            "id_ref": "REF010",
            "titulo": "Estudio sobre algoritmos y sesgo racial en el contexto",
            "resumo": "Este articulo analiza el impacto de los modelos en la sociedad.",
        },
        ctx,
    )

    assert res.aplicou is True
    assert res.acao == AcaoAvaliacao.EXCLUIR
    assert res.status_sugerido == StatusTriagem.EXCLUIDO


def test_regra_duplicata_log_ce03_usa_apoio_injetado() -> None:
    regra = RegraDuplicataLogCE03()
    ctx = _ctx(
        "CE03",
        TipoCriterio.EXCLUSAO,
        _politica(),
        apoios={"ids_duplicados": frozenset({"REF020"})},
    )

    res_dup = regra({"id_ref": "ref020"}, ctx)
    assert res_dup.aplicou is True
    assert res_dup.status_sugerido == StatusTriagem.DUPLICADO

    res_ok = regra({"id_ref": "REF021"}, ctx)
    assert res_ok.aplicou is False


def test_regra_resumo_ausente_ou_generico_ce04_e_cobertura_ci01() -> None:
    regra_ce04 = RegraResumoAusenteOuGenericoCE04()
    ctx_ce04 = _ctx("CE04", TipoCriterio.EXCLUSAO, _politica())

    res_sem_resumo = regra_ce04({"id_ref": "REF030", "resumo": "N/A"}, ctx_ce04)
    assert res_sem_resumo.aplicou is True
    assert res_sem_resumo.acao == AcaoAvaliacao.SINALIZAR_FILA

    regra_ci01 = RegraCoberturaTematicaCI01()
    ctx_ci01 = _ctx(
        "CI01",
        TipoCriterio.INCLUSAO,
        _politica(auto_inclusao=True),
        parametros={"termos_obrigatorios": ["racismo algoritmico", "llm"], "min_hits": 2},
    )

    res_aprov = regra_ci01(
        {
            "id_ref": "REF040",
            "titulo": "Racismo algoritmico em LLM",
            "resumo": "Avaliação de racismo algoritmico em modelos LLM.",
        },
        ctx_ci01,
    )
    assert res_aprov.aplicou is True
    assert res_aprov.acao == AcaoAvaliacao.APROVAR
    assert res_aprov.status_sugerido == StatusTriagem.APROVADO


def test_criar_e_registrar_regras_padrao_no_catalogo() -> None:
    avaliadores = criar_avaliadores_padrao()
    assert len(avaliadores) == 5

    catalogo = CatalogoCriterios()
    codigos = registrar_regras_padrao(catalogo)

    assert set(codigos) == {"CE01", "CE02", "CE03", "CE04", "CI01"}
    assert len(catalogo.filtrar_por_fase((), FaseExecucao.EXCLUSAO)) == 0

    with pytest.raises(Exception):
        registrar_regras_padrao(catalogo, sobrescrever=False)
