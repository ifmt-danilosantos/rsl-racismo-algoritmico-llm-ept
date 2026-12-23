"""Testes unitários para scripts/triar_obras_criterios.py."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

import pandas as pd
import pytest

import triar_obras_criterios as etapa_triagem
from base import CodigoRetorno, ConfigGlobal, ResultadoEtapa
from familia_02.catalogo import CatalogoCriterios, PlanoResolucaoProtocolo, criar_catalogo_padrao
from familia_02.constantes import (
    AcaoAvaliacao,
    ContextoAvaliacao,
    CriterioProtocolo,
    FaseExecucao,
    INTERFACE_VERSION_FAMILIA_02,
    MetadadosCriterio,
    OrigemDecisao,
    PoliticaRevisao,
    RegistroDecisaoPrevia,
    ResultadoAvaliacao,
    StatusTriagem,
    TipoCriterio,
)
from familia_02.governanca import ApoiosExecucao02, ContextoGovernanca02
from familia_02.regras_padrao import registrar_regras_padrao


class _AvaliadorExcluirCI01Fake:
    """Avaliador sintético de exclusão para validar precedência sobre inclusão."""

    metadados = MetadadosCriterio(
        codigo_criterio="CE99",
        tipo_esperado=TipoCriterio.EXCLUSAO,
        interface_version=INTERFACE_VERSION_FAMILIA_02,
        campos_obrigatorios=("titulo",),
        presets_suportados=(),
        descricao="Exclui obra com marcador de teste",
    )

    def __call__(self, obra: dict[str, str], ctx: ContextoAvaliacao) -> ResultadoAvaliacao:
        if "excluir_teste" in obra.get("titulo", "").lower():
            return ResultadoAvaliacao(
                aplicou=True,
                codigo_criterio="CE99",
                acao=AcaoAvaliacao.EXCLUIR,
                status_sugerido=StatusTriagem.EXCLUIDO,
                motivo_triagem="Marcador de exclusão",
                observacao="fake",
                confianca=1.0,
            )
        return ResultadoAvaliacao(
            aplicou=False,
            codigo_criterio="CE99",
            acao=AcaoAvaliacao.IGNORAR,
            status_sugerido=None,
            motivo_triagem="",
            observacao="",
            confianca=0.0,
        )


class _AvaliadorIncluirFake:
    """Avaliador sintético de inclusão para validar fase CI."""

    metadados = MetadadosCriterio(
        codigo_criterio="CI99",
        tipo_esperado=TipoCriterio.INCLUSAO,
        interface_version=INTERFACE_VERSION_FAMILIA_02,
        campos_obrigatorios=("titulo",),
        presets_suportados=(),
        descricao="Aprova obra com marcador de teste",
    )

    def __call__(self, obra: dict[str, str], ctx: ContextoAvaliacao) -> ResultadoAvaliacao:
        if "incluir_teste" in obra.get("titulo", "").lower():
            return ResultadoAvaliacao(
                aplicou=True,
                codigo_criterio="CI99",
                acao=AcaoAvaliacao.APROVAR,
                status_sugerido=StatusTriagem.APROVADO,
                motivo_triagem="Marcador de inclusão",
                observacao="fake",
                confianca=0.9,
            )
        return ResultadoAvaliacao(
            aplicou=False,
            codigo_criterio="CI99",
            acao=AcaoAvaliacao.IGNORAR,
            status_sugerido=None,
            motivo_triagem="",
            observacao="",
            confianca=0.0,
        )


@pytest.fixture()
def config_fake() -> ConfigGlobal:
    """Fornece ConfigGlobal isolada em memória."""
    return ConfigGlobal.de_dicionario({"AMBIENTE": "teste"})


@pytest.fixture()
def catalogo_com_fakes() -> CatalogoCriterios:
    """Catálogo com regras padrão e avaliadores sintéticos CE99/CI99."""
    catalogo = criar_catalogo_padrao()
    registrar_regras_padrao(catalogo)
    catalogo.registrar(_AvaliadorExcluirCI01Fake(), origem="teste")
    catalogo.registrar(_AvaliadorIncluirFake(), origem="teste")
    return catalogo


def _montar_contexto(
    *,
    preservados: dict[str, RegistroDecisaoPrevia] | None = None,
    orfas: tuple[str, ...] = (),
) -> ContextoGovernanca02:
    """Monta um ContextoGovernanca02 mínimo para testes isolados."""
    politica = PoliticaRevisao(
        id_revisao="REV-02",
        titulo_revisao="Revisão Teste",
        ano_inicio=2020,
        ano_fim=2026,
        idiomas_permitidos=("pt", "en"),
        permitir_auto_exclusao=True,
        permitir_auto_inclusao=True,
        status_protocolo="ativo",
        versao_protocolo="1.0",
    )
    c_exc = CriterioProtocolo(
        id_revisao="REV-02",
        codigo_criterio="CE99",
        tipo=TipoCriterio.EXCLUSAO,
        etapa_aplicacao="triagem",
        execucao_automatica=True,
        status_uso="ativo",
        prioridade=1,
        parametros={},
        presets=(),
        observacao="",
    )
    c_inc = CriterioProtocolo(
        id_revisao="REV-02",
        codigo_criterio="CI99",
        tipo=TipoCriterio.INCLUSAO,
        etapa_aplicacao="triagem",
        execucao_automatica=True,
        status_uso="ativo",
        prioridade=1,
        parametros={},
        presets=(),
        observacao="",
    )
    plano = PlanoResolucaoProtocolo(
        id_revisao="REV-02",
        criterios_ativos=(c_exc, c_inc),
        elegiveis_por_fase={
            FaseExecucao.EXCLUSAO: (c_exc,),
            FaseExecucao.INCLUSAO: (c_inc,),
        },
        fila_humana_criterios=(),
        sem_avaliador=(),
        incompativeis=(),
        alertas=(),
    )
    apoios = ApoiosExecucao02(
        ids_duplicados=frozenset(),
        ids_canonicos=frozenset({"REF001", "REF002", "REF003", "REF004"}),
        decisoes_previas=dict(preservados or {}),
        preservados_humanos=dict(preservados or {}),
        orfas_removidas_log=orfas,
        alertas=(),
    )
    return ContextoGovernanca02(
        politica=politica,
        criterios_protocolo=(c_exc, c_inc),
        plano=plano,
        apoios=apoios,
    )


def test_triar_obras_prioriza_exclusao_preserva_humano_e_marca_pendente(
    catalogo_com_fakes: CatalogoCriterios,
) -> None:
    """CE vence CI, decisão humana é preservada e lacunas vão para Pendente."""
    preservado = RegistroDecisaoPrevia(
        id_ref="REF003",
        titulo="Título antigo",
        status_triagem=StatusTriagem.APROVADO,
        codigo_criterio="MANUAL",
        motivo_triagem="Revisado por pares",
        observacao="manter",
        origem=OrigemDecisao.MANUAL,
    )
    ctx = _montar_contexto(preservados={"REF003": preservado})
    df_obras = pd.DataFrame(
        [
            {"id_ref": "REF001", "titulo": "excluir_teste e incluir_teste"},
            {"id_ref": "REF002", "titulo": "incluir_teste"},
            {"id_ref": "REF003", "titulo": "Título atual"},
            {"id_ref": "REF004", "titulo": "Sem regra aplicável"},
        ]
    )

    df_out, contagens = etapa_triagem.triar_obras(df_obras, ctx, catalogo_com_fakes)
    por_id = {row["id_ref"]: row for _, row in df_out.iterrows()}

    assert por_id["REF001"]["status_triagem"] == StatusTriagem.EXCLUIDO.value
    assert por_id["REF001"]["codigo_criterio"] == "CE99"
    assert por_id["REF002"]["status_triagem"] == StatusTriagem.APROVADO.value
    assert por_id["REF002"]["codigo_criterio"] == "CI99"
    assert por_id["REF003"]["status_triagem"] == StatusTriagem.APROVADO.value
    assert por_id["REF003"]["codigo_criterio"] == "MANUAL"
    assert por_id["REF003"]["motivo_triagem"] == "Revisado por pares"
    assert len(df_out) == 4
    assert isinstance(contagens, dict)
    assert sum(contagens.values()) >= 4


def test_executar_dry_run_nao_persiste_csv_nem_relatorio(
    monkeypatch: pytest.MonkeyPatch,
    config_fake: ConfigGlobal,
    catalogo_com_fakes: CatalogoCriterios,
    tmp_path: Path,
) -> None:
    """Em dry-run, não chama escrita atômica de CSV ou Markdown."""
    entrada = tmp_path / "01_identificacao_unica.csv"
    pd.DataFrame([{"id_ref": "REF001", "titulo": "incluir_teste"}]).to_csv(
        entrada, index=False
    )
    escritas: list[Path] = []

    monkeypatch.setattr(
        etapa_triagem,
        "resolver_governanca_familia_02",
        lambda *args, **kwargs: _montar_contexto(),
    )
    monkeypatch.setattr(
        etapa_triagem,
        "salvar_csv_atomico",
        lambda df, destino, *args, **kwargs: escritas.append(Path(destino)),
    )
    monkeypatch.setattr(
        etapa_triagem,
        "salvar_texto_atomico",
        lambda conteudo, destino, *args, **kwargs: escritas.append(Path(destino)),
    )

    resultado = etapa_triagem.executar(
        config_fake,
        dry_run=True,
        entrada=entrada,
        saida=tmp_path / "02_triagem_decisao_previa.csv",
        pasta_dados=tmp_path,
        id_revisao="REV-02",
        relatorio_md=tmp_path / "relatorio.md",
        catalogo=catalogo_com_fakes,
    )

    assert resultado.sucesso is True
    assert resultado.dry_run is True
    assert escritas == []


def test_executar_sucesso_persiste_csv_e_relatorio(
    monkeypatch: pytest.MonkeyPatch,
    config_fake: ConfigGlobal,
    catalogo_com_fakes: CatalogoCriterios,
    tmp_path: Path,
) -> None:
    """Execução normal persiste CSV e relatório Markdown e registra artefatos."""
    entrada = tmp_path / "01_identificacao_unica.csv"
    saida = tmp_path / "02_triagem_decisao_previa.csv"
    relatorio = tmp_path / "relatorio.md"
    pd.DataFrame([{"id_ref": "REF001", "titulo": "incluir_teste"}]).to_csv(
        entrada, index=False
    )
    gravados: list[Path] = []

    def fake_csv(df: pd.DataFrame, destino: Path, *args: Any, **kwargs: Any) -> None:
        destino.write_text("id_ref,status_triagem\nREF001,Aprovado\n", encoding="utf-8")
        gravados.append(destino)

    def fake_md(conteudo: str, destino: Path, *args: Any, **kwargs: Any) -> None:
        destino.write_text(conteudo, encoding="utf-8")
        gravados.append(destino)

    monkeypatch.setattr(
        etapa_triagem,
        "resolver_governanca_familia_02",
        lambda *args, **kwargs: _montar_contexto(),
    )
    monkeypatch.setattr(etapa_triagem, "salvar_csv_atomico", fake_csv)
    monkeypatch.setattr(etapa_triagem, "salvar_texto_atomico", fake_md)

    resultado = etapa_triagem.executar(
        config_fake,
        dry_run=False,
        entrada=entrada,
        saida=saida,
        pasta_dados=tmp_path,
        id_revisao="REV-02",
        relatorio_md=relatorio,
        catalogo=catalogo_com_fakes,
    )

    assert resultado.sucesso is True
    assert saida in gravados
    assert relatorio in gravados
    assert str(saida) in resultado.artefatos_gerados
    assert str(relatorio) in resultado.artefatos_gerados


def test_executar_erro_governanca_retorna_erro_bloqueante(
    monkeypatch: pytest.MonkeyPatch,
    config_fake: ConfigGlobal,
    tmp_path: Path,
) -> None:
    """Falha de governança retorna ERRO_BLOQUEANTE sem interromper com exceção."""
    entrada = tmp_path / "01_identificacao_unica.csv"
    pd.DataFrame([{"id_ref": "REF001", "titulo": "Obra"}]).to_csv(entrada, index=False)

    def fake_gov(*args: Any, **kwargs: Any) -> ContextoGovernanca02:
        raise etapa_triagem.ErroGovernanca("protocolo inválido")

    monkeypatch.setattr(etapa_triagem, "resolver_governanca_familia_02", fake_gov)

    resultado = etapa_triagem.executar(
        config_fake,
        dry_run=False,
        entrada=entrada,
        pasta_dados=tmp_path,
    )

    assert resultado.sucesso is False
    assert resultado.codigo_retorno == CodigoRetorno.ERRO_BLOQUEANTE
    assert len(resultado.erros) >= 1


def test_main_encaminha_argumentos_cli(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """CLI repassa flags para executar_cli_etapa e executar."""
    captura_cli: dict[str, Any] = {}
    captura_exec: dict[str, Any] = {}

    def fake_executar(
        cfg: ConfigGlobal | None,
        dry_run: bool = False,
        **kwargs: Any,
    ) -> ResultadoEtapa:
        captura_exec.update({"cfg": cfg, "dry_run": dry_run, **kwargs})
        return ResultadoEtapa(
            etapa="triar_obras_criterios",
            familia="02",
            codigo_retorno=CodigoRetorno.SUCESSO,
            mensagem="ok",
            dry_run=dry_run,
        )

    def fake_cli(fn: Any, **kwargs: Any) -> None:
        captura_cli.update(kwargs)
        fn(None, kwargs["dry_run"])

    monkeypatch.setattr(etapa_triagem, "executar", fake_executar)
    monkeypatch.setattr(etapa_triagem, "executar_cli_etapa", fake_cli)
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "triar_obras_criterios.py",
            "--id-revisao",
            "REV-02",
            "--pasta-dados",
            str(tmp_path),
            "--dry-run",
            "--json",
        ],
    )

    etapa_triagem.main()

    assert captura_cli["etapa"] == "triar_obras_criterios"
    assert captura_cli["familia"] == "02"
    assert captura_cli["dry_run"] is True
    assert captura_cli["emitir_json"] is True
    assert captura_exec["id_revisao"] == "REV-02"
    assert captura_exec["pasta_dados"] == tmp_path
