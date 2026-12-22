"""Governança de protocolo, critérios, apoios e decisões prévias da Família 02."""

from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .catalogo import (
    CatalogoCriterios,
    PlanoResolucaoProtocolo,
    carregar_criterios_protocolo_csv,
)
from .constantes import (
    COLUNAS_TRIAGEM_PREVIA,
    CriterioProtocolo,
    OrigemDecisao,
    PoliticaRevisao,
    RegistroDecisaoPrevia,
    StatusTriagem,
)

_SENTINELAS_VAZIAS: frozenset[str] = frozenset(
    {"", "na", "n/a", "none", "null", "nan", "-"}
)
_BOOLEANS_VERDADEIROS: frozenset[str] = frozenset(
    {"sim", "s", "true", "1", "yes", "y", "ativo", "ativa", "habilitado"}
)
_STATUS_ATIVOS_PROTOCOLO: frozenset[str] = frozenset(
    {"ativo", "ativa", "em_andamento", "em andamento", "vigente"}
)


class ErroGovernanca(ValueError):
    """Erro de governança, unicidade ou consistência do protocolo da Família 02."""


@dataclass(frozen=True)
class ApoiosExecucao02:
    """Conjuntos de apoio e decisões prévias carregados para a Família 02."""

    ids_duplicados: frozenset[str]
    ids_canonicos: frozenset[str]
    decisoes_previas: dict[str, RegistroDecisaoPrevia]
    preservados_humanos: dict[str, RegistroDecisaoPrevia]
    orfas_removidas_log: tuple[str, ...]
    alertas: tuple[str, ...] = ()


@dataclass(frozen=True)
class ContextoGovernanca02:
    """Pacote consolidado de política, critérios e apoios para a execução 02."""

    politica: PoliticaRevisao
    criterios_protocolo: tuple[CriterioProtocolo, ...]
    plano: PlanoResolucaoProtocolo
    apoios: ApoiosExecucao02


def _normalizar_texto(valor: Any) -> str:
    if valor is None:
        return ""
    texto = str(valor).strip()
    return "" if texto.lower() in _SENTINELAS_VAZIAS else texto


def _parse_bool(valor: Any, *, padrao: bool) -> bool:
    texto = _normalizar_texto(valor).lower()
    if not texto:
        return padrao
    if texto in _BOOLEANS_VERDADEIROS:
        return True
    if texto in {"nao", "não", "n", "false", "0", "no", "inativo", "desabilitado"}:
        return False
    return padrao


def _parse_int(valor: Any, *, padrao: int) -> int:
    texto = _normalizar_texto(valor)
    if not texto:
        return padrao
    try:
        return int(float(texto))
    except ValueError:
        return padrao


def _ler_csv_dict(caminho: Path) -> tuple[dict[str, str], list[dict[str, str]]]:
    """Lê CSV UTF-8 com BOM opcional retornando mapa de colunas e linhas."""
    with caminho.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if not reader.fieldnames:
            raise ErroGovernanca(f"CSV sem cabeçalho: {caminho}")
        colunas = {
            nome.strip().lower(): nome for nome in reader.fieldnames if nome and nome.strip()
        }
        linhas: list[dict[str, str]] = []
        for linha in reader:
            limpa = {
                chave.strip().lower(): _normalizar_texto(valor)
                for chave, valor in linha.items()
                if chave and chave.strip()
            }
            if any(limpa.values()):
                linhas.append(limpa)
        return colunas, linhas


def _valor_col(linha: dict[str, str], *candidatas: str) -> str:
    for col in candidatas:
        valor = linha.get(col.lower(), "")
        if valor:
            return valor
    return ""


def _parse_idiomas(raw: str) -> tuple[str, ...]:
    if not raw:
        return ()
    partes = [
        item.strip().lower()
        for item in raw.replace(";", "|").replace(",", "|").split("|")
        if item.strip()
    ]
    return tuple(dict.fromkeys(partes))


def carregar_politica_revisao(
    caminho_protocolo: Path,
    *,
    id_revisao_explicito: str | None = None,
) -> PoliticaRevisao:
    """Carrega e valida a política da revisão ativa em ``00_protocolo_revisao.csv``.

    Args:
        caminho_protocolo: Caminho do CSV de protocolos.
        id_revisao_explicito: ID opcional para desambiguar múltiplos protocolos.

    Returns:
        Instância imutável de ``PoliticaRevisao``.

    Raises:
        FileNotFoundError: Se o arquivo não existir.
        ErroGovernanca: Se não houver protocolo ativo ou houver ambiguidade.
    """
    if not caminho_protocolo.exists():
        raise FileNotFoundError(
            f"Protocolo de revisão não encontrado: {caminho_protocolo}"
        )

    colunas, linhas = _ler_csv_dict(caminho_protocolo)
    if "id_revisao" not in colunas:
        raise ErroGovernanca(
            f"Coluna 'id_revisao' ausente em {caminho_protocolo}."
        )

    alvo = _normalizar_texto(id_revisao_explicito)
    candidatas: list[dict[str, str]] = []

    if alvo:
        candidatas = [
            linha
            for linha in linhas
            if _valor_col(linha, "id_revisao").upper() == alvo.upper()
        ]
        if not candidatas:
            raise ErroGovernanca(f"Protocolo '{alvo}' não encontrado.")
    else:
        ativas = [
            linha
            for linha in linhas
            if _valor_col(linha, "status_protocolo", "status").lower()
            in _STATUS_ATIVOS_PROTOCOLO
        ]
        if len(ativas) == 1:
            candidatas = ativas
        elif len(ativas) > 1:
            raise ErroGovernanca(
                "Mais de um protocolo ativo encontrado; informe id_revisao."
            )
        elif len(linhas) == 1:
            candidatas = linhas
        else:
            raise ErroGovernanca(
                "Nenhum protocolo ativo identificado em 00_protocolo_revisao.csv."
            )

    linha = candidatas[0]
    id_revisao = _valor_col(linha, "id_revisao")
    if not id_revisao:
        raise ErroGovernanca("Protocolo sem id_revisao válido.")

    ano_inicio = _parse_int(_valor_col(linha, "ano_inicio"), padrao=2000)
    ano_fim = _parse_int(_valor_col(linha, "ano_fim"), padrao=2026)
    if ano_inicio > ano_fim:
        raise ErroGovernanca(
            f"Janela temporal inválida no protocolo '{id_revisao}': "
            f"{ano_inicio} > {ano_fim}."
        )

    permitir_exclusao = _parse_bool(
        _valor_col(linha, "permitir_auto_exclusao", "auto_exclusao"),
        padrao=True,
    )
    permitir_inclusao = _parse_bool(
        _valor_col(linha, "permitir_auto_inclusao", "auto_inclusao"),
        padrao=False,
    )

    return PoliticaRevisao(
        id_revisao=id_revisao,
        titulo_revisao=_valor_col(linha, "titulo_revisao", "titulo"),
        ano_inicio=ano_inicio,
        ano_fim=ano_fim,
        idiomas_permitidos=_parse_idiomas(
            _valor_col(linha, "idiomas_permitidos", "idiomas")
        ),
        permitir_auto_exclusao=permitir_exclusao,
        permitir_auto_inclusao=permitir_inclusao,
        status_protocolo=_valor_col(linha, "status_protocolo", "status") or "Ativo",
        versao_protocolo=_valor_col(linha, "versao_protocolo", "versao") or "1.0",
    )


def carregar_ids_duplicados_log(caminho_log_dedup: Path | None) -> frozenset[str]:
    """Lê ``id_ref_duplicado`` do log de deduplicação da Família 01, se existir."""
    if caminho_log_dedup is None or not caminho_log_dedup.exists():
        return frozenset()

    colunas, linhas = _ler_csv_dict(caminho_log_dedup)
    if "id_ref_duplicado" not in colunas:
        return frozenset()

    ids = {
        _valor_col(linha, "id_ref_duplicado").upper()
        for linha in linhas
        if _valor_col(linha, "id_ref_duplicado")
    }
    return frozenset(ids)


def carregar_ids_canonicos(caminho_unica: Path | None) -> frozenset[str]:
    """Lê ``id_ref`` válidos da base canônica ``01_identificacao_unica.csv``."""
    if caminho_unica is None or not caminho_unica.exists():
        return frozenset()

    colunas, linhas = _ler_csv_dict(caminho_unica)
    if "id_ref" not in colunas:
        return frozenset()

    return frozenset(
        _valor_col(linha, "id_ref").upper()
        for linha in linhas
        if _valor_col(linha, "id_ref")
    )


def _parse_status_triagem(valor: str) -> StatusTriagem:
    norm = valor.strip().lower()
    for membro in StatusTriagem:
        if membro.value.lower() == norm or membro.name.lower() == norm:
            return membro
    if norm in {"excluido", "excluído"}:
        return StatusTriagem.EXCLUIDO
    if norm in {"em analise", "em análise"}:
        return StatusTriagem.EM_ANALISE
    return StatusTriagem.PENDENTE


def _parse_origem_decisao(valor: str) -> OrigemDecisao:
    norm = valor.strip().lower()
    for membro in OrigemDecisao:
        if membro.value.lower() == norm or membro.name.lower() == norm:
            return membro
    if norm in {"automatica", "automática", "auto"}:
        return OrigemDecisao.AUTOMATICA
    if norm in {"manual", "humana"}:
        return OrigemDecisao.MANUAL
    if norm in {"sugestao", "sugestão"}:
        return OrigemDecisao.SUGESTAO
    return OrigemDecisao.SEM_ORIGEM


def carregar_decisoes_previas(
    caminho_previas: Path | None,
    *,
    ids_canonicos: frozenset[str] = frozenset(),
) -> tuple[dict[str, RegistroDecisaoPrevia], dict[str, RegistroDecisaoPrevia], tuple[str, ...]]:
    """Carrega decisões prévias preservando decisões humanas e sinalizando órfãs."""
    if caminho_previas is None or not caminho_previas.exists():
        return {}, {}, ()

    colunas, linhas = _ler_csv_dict(caminho_previas)
    if "id_ref" not in colunas:
        raise ErroGovernanca(
            f"Coluna 'id_ref' ausente em {caminho_previas}."
        )

    previas: dict[str, RegistroDecisaoPrevia] = {}
    preservados: dict[str, RegistroDecisaoPrevia] = {}
    orfas: list[str] = []

    for linha in linhas:
        id_ref = _valor_col(linha, "id_ref").upper()
        if not id_ref:
            continue

        origem = _parse_origem_decisao(_valor_col(linha, "origem"))
        registro = RegistroDecisaoPrevia(
            id_ref=id_ref,
            titulo=_valor_col(linha, "titulo"),
            status_triagem=_parse_status_triagem(_valor_col(linha, "status_triagem")),
            codigo_criterio=_valor_col(linha, "codigo_criterio").upper(),
            motivo_triagem=_valor_col(linha, "motivo_triagem"),
            observacao=_valor_col(linha, "observacao"),
            origem=origem,
        )
        previas[id_ref] = registro

        if ids_canonicos and id_ref not in ids_canonicos:
            orfas.append(id_ref)
            continue

        if origem in (OrigemDecisao.MANUAL, OrigemDecisao.SUGESTAO):
            preservados[id_ref] = registro

    return previas, preservados, tuple(dict.fromkeys(orfas))


def resolver_governanca_familia_02(
    catalogo: CatalogoCriterios,
    *,
    pasta_dados: Path,
    id_revisao_explicito: str | None = None,
    caminho_protocolo: Path | None = None,
    caminho_criterios: Path | None = None,
    caminho_unica: Path | None = None,
    caminho_log_dedup: Path | None = None,
    caminho_previas: Path | None = None,
    campos_disponiveis: frozenset[str] = frozenset(),
) -> ContextoGovernanca02:
    """Resolve política, critérios ativos, plano do catálogo e apoios da Família 02."""
    arq_protocolo = caminho_protocolo or (pasta_dados / "00_protocolo_revisao.csv")
    arq_criterios = caminho_criterios or (
        pasta_dados / "00_criterios_inclusao_exclusao.csv"
    )
    arq_unica = caminho_unica or (pasta_dados / "01_identificacao_unica.csv")
    arq_previas = caminho_previas or (pasta_dados / "02_triagem_decisao_previa.csv")

    politica = carregar_politica_revisao(
        arq_protocolo,
        id_revisao_explicito=id_revisao_explicito,
    )

    criterios_lista = (
        carregar_criterios_protocolo_csv(
            arq_criterios,
            id_revisao_padrao=politica.id_revisao,
        )
        if arq_criterios.exists()
        else []
    )
    criterios_tuple = tuple(criterios_lista)
    plano = catalogo.resolver_protocolo(
        politica,
        criterios_tuple,
        campos_disponiveis=campos_disponiveis,
    )

    ids_canonicos = carregar_ids_canonicos(arq_unica)
    ids_duplicados = carregar_ids_duplicados_log(caminho_log_dedup)
    previas, preservados, orfas = carregar_decisoes_previas(
        arq_previas,
        ids_canonicos=ids_canonicos,
    )

    alertas: list[str] = list(plano.alertas)
    if orfas:
        alertas.append(
            f"{len(orfas)} decisão(ões) prévia(s) órfã(s) fora de 01_identificacao_unica."
        )

    apoios = ApoiosExecucao02(
        ids_duplicados=ids_duplicados,
        ids_canonicos=ids_canonicos,
        decisoes_previas=previas,
        preservados_humanos=preservados,
        orfas_removidas_log=orfas,
        alertas=tuple(alertas),
    )

    return ContextoGovernanca02(
        politica=politica,
        criterios_protocolo=criterios_tuple,
        plano=plano,
        apoios=apoios,
    )


def colunas_contrato_previa() -> tuple[str, ...]:
    """Retorna as 6 colunas canônicas do contrato de saída da pré-triagem."""
    return COLUNAS_TRIAGEM_PREVIA