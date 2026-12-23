"""Testes unitários para familia_02/governanca.py."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

from familia_02.catalogo import CatalogoCriterios, MetadadosCriterio
from familia_02.constantes import OrigemDecisao, StatusTriagem, TipoCriterio
from familia_02.governanca import (
    ErroGovernanca,
    carregar_decisoes_previas,
    carregar_ids_canonicos,
    carregar_ids_duplicados_log,
    carregar_politica_revisao,
    colunas_contrato_previa,
    resolver_governanca_familia_02,
)


class _AvaliadorMinimo:
    """Avaliador sintético compatível com AvaliadorCriterio."""

    def __init__(self, codigo: str, tipo: TipoCriterio) -> None:
        self.metadados = MetadadosCriterio(
            codigo_criterio=codigo,
            tipo_esperado=tipo,
            interface_version="1.0.0",
            campos_obrigatorios=("titulo",),
            presets_suportados=("padrao",),
            descricao=f"Critério {codigo}",
        )

    def __call__(self, obra: dict[str, str], ctx: object) -> object:
        return {"codigo_criterio": self.metadados.codigo_criterio, "casou": False}


def test_carregar_politica_revisao_seleciona_protocolo_ativo(tmp_path: Path) -> None:
    protocolo = tmp_path / "00_protocolo_revisao.csv"
    pd.DataFrame(
        [
            {
                "id_revisao": "REV01",
                "titulo_revisao": "Revisão Ativa",
                "ano_inicio": "2015",
                "ano_fim": "2026",
                "idiomas_permitidos": "pt|en",
                "permitir_auto_exclusao": "sim",
                "permitir_auto_inclusao": "nao",
                "status_protocolo": "ativo",
                "versao_protocolo": "1.0",
            },
            {
                "id_revisao": "REV00",
                "titulo_revisao": "Revisão Arquivada",
                "ano_inicio": "2000",
                "ano_fim": "2014",
                "idiomas_permitidos": "en",
                "permitir_auto_exclusao": "nao",
                "permitir_auto_inclusao": "nao",
                "status_protocolo": "inativo",
                "versao_protocolo": "0.9",
            },
        ]
    ).to_csv(protocolo, index=False, encoding="utf-8")

    politica = carregar_politica_revisao(protocolo)

    assert politica.id_revisao == "REV01"
    assert politica.ano_inicio == 2015
    assert politica.ano_fim == 2026
    assert politica.idiomas_permitidos == ("pt", "en")
    assert politica.permitir_auto_exclusao is True
    assert politica.permitir_auto_inclusao is False


def test_carregar_politica_revisao_sem_ativo_levanta_erro(tmp_path: Path) -> None:
    protocolo = tmp_path / "00_protocolo_revisao.csv"
    pd.DataFrame(
        [
            {
                "id_revisao": "REV00",
                "titulo_revisao": "Inativa",
                "status_protocolo": "arquivado",
            }
        ]
    ).to_csv(protocolo, index=False, encoding="utf-8")

    with pytest.raises(ErroGovernanca):
        carregar_politica_revisao(protocolo, id_revisao_explicito="INEXISTENTE")


def test_carregar_ids_duplicados_log_e_canonicos_normaliza(tmp_path: Path) -> None:
    log_dedup = tmp_path / "01_deduplicacao_log.csv"
    unica = tmp_path / "01_identificacao_unica.csv"
    pd.DataFrame([{"id_ref_duplicado": " ref010 "}]).to_csv(log_dedup, index=False)
    pd.DataFrame([{"id_ref": " ref001 "}, {"id_ref": "REF002"}]).to_csv(
        unica, index=False
    )

    duplicados = carregar_ids_duplicados_log(log_dedup)
    canonicos = carregar_ids_canonicos(unica)

    assert "REF010" in duplicados
    assert canonicos == frozenset({"REF001", "REF002"})
    assert carregar_ids_duplicados_log(tmp_path / "ausente.csv") == frozenset()


def test_carregar_decisoes_previas_preserva_humano_e_sinaliza_orfas(
    tmp_path: Path,
) -> None:
    previas = tmp_path / "02_triagem_decisao_previa.csv"
    pd.DataFrame(
        [
            {
                "id_ref": "REF001",
                "titulo": "Obra 1",
                "status_triagem": "Aprovado",
                "codigo_criterio": "MANUAL",
                "motivo_triagem": "Revisado",
                "observacao": "ok",
                "origem": "manual",
            },
            {
                "id_ref": "REF999",
                "titulo": "Órfã",
                "status_triagem": "Excluído",
                "codigo_criterio": "CE01",
                "motivo_triagem": "Fora",
                "observacao": "",
                "origem": "automatica",
            },
        ]
    ).to_csv(previas, index=False, encoding="utf-8")

    decisoes, preservados, orfas = carregar_decisoes_previas(
        previas, ids_canonicos=frozenset({"REF001"})
    )

    assert "REF001" in decisoes
    assert "REF001" in preservados
    assert preservados["REF001"].status_triagem == StatusTriagem.APROVADO
    assert preservados["REF001"].origem == OrigemDecisao.MANUAL
    assert "REF999" in orfas


def test_resolver_governanca_familia_02_monta_contexto_e_contrato(
    tmp_path: Path,
) -> None:
    protocolo = tmp_path / "00_protocolo_revisao.csv"
    criterios = tmp_path / "00_criterios_inclusao_exclusao.csv"
    unica = tmp_path / "01_identificacao_unica.csv"
    pd.DataFrame(
        [
            {
                "id_revisao": "REV01",
                "titulo_revisao": "Revisão",
                "ano_inicio": "2015",
                "ano_fim": "2026",
                "idiomas_permitidos": "pt|en",
                "permitir_auto_exclusao": "sim",
                "permitir_auto_inclusao": "sim",
                "status_protocolo": "ativo",
            }
        ]
    ).to_csv(protocolo, index=False)
    pd.DataFrame(
        [
            {
                "id_revisao": "REV01",
                "codigo_criterio": "CE01",
                "tipo": "Exclusão",
                "etapa_aplicacao": "exclusao",
                "execucao_automatica": "sim",
                "status_uso": "ativo",
                "prioridade": "1",
            }
        ]
    ).to_csv(criterios, index=False)
    pd.DataFrame([{"id_ref": "REF001"}]).to_csv(unica, index=False)

    catalogo = CatalogoCriterios(interface_version="1.0.0")
    catalogo.registrar(_AvaliadorMinimo("CE01", TipoCriterio.EXCLUSAO))

    ctx = resolver_governanca_familia_02(
        catalogo,
        pasta_dados=tmp_path,
        caminho_protocolo=protocolo,
        caminho_criterios=criterios,
        caminho_unica=unica,
    )

    assert ctx.politica.id_revisao == "REV01"
    assert len(ctx.criterios_protocolo) == 1
    assert ctx.apoios.ids_canonicos == frozenset({"REF001"})
    assert colunas_contrato_previa()[0] == "id_ref"
