"""Catálogo de critérios e registro de avaliadores da Família 02 da RSL."""

from __future__ import annotations

import csv
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .constantes import (
    INTERFACE_VERSION_FAMILIA_02,
    AvaliadorCriterio,
    CriterioProtocolo,
    FaseExecucao,
    MetadadosCriterio,
    PoliticaRevisao,
    TipoCriterio,
)

_SENTINELAS_VAZIAS: frozenset[str] = frozenset(
    {"", "na", "n/a", "none", "null", "nan", "-"}
)
_VALORES_ATIVOS: frozenset[str] = frozenset(
    {"ativo", "ativa", "sim", "true", "1", "habilitado"}
)
_VALORES_BOOLEANOS_VERDADEIROS: frozenset[str] = frozenset(
    {"sim", "s", "true", "1", "yes", "y", "ativo", "ativa"}
)


class ErroCatalogo(ValueError):
    """Erro de validação, conflito ou resolução no catálogo de critérios."""


@dataclass(frozen=True)
class EntradaCatalogo:
    """Entrada registrada associando metadados e avaliador executável."""

    metadados: MetadadosCriterio
    avaliador: AvaliadorCriterio
    origem: str = "nativo"
    habilitado: bool = True

    @property
    def codigo_criterio(self) -> str:
        """Retorna o código canônico em maiúsculas do critério."""
        return self.metadados.codigo_criterio


@dataclass(frozen=True)
class PlanoResolucaoProtocolo:
    """Resultado da resolução de critérios de um protocolo contra o catálogo."""

    id_revisao: str
    criterios_ativos: tuple[CriterioProtocolo, ...]
    elegiveis_por_fase: dict[FaseExecucao, tuple[CriterioProtocolo, ...]]
    fila_humana_criterios: tuple[CriterioProtocolo, ...]
    sem_avaliador: tuple[str, ...] = ()
    incompativeis: tuple[str, ...] = ()
    alertas: tuple[str, ...] = ()


@dataclass
class CatalogoCriterios:
    """Registro governado de avaliadores nativos e plugins da Família 02."""

    interface_version: str = INTERFACE_VERSION_FAMILIA_02
    _entradas: dict[str, EntradaCatalogo] = field(default_factory=dict)

    def registrar(
        self,
        avaliador: AvaliadorCriterio,
        *,
        origem: str = "nativo",
        habilitado: bool = True,
        sobrescrever: bool = False,
    ) -> MetadadosCriterio:
        """Registra um avaliador validando o Protocol e a versão de interface.

        Args:
            avaliador: Instância que implementa ``AvaliadorCriterio``.
            origem: Identificador da origem (ex.: ``"nativo"`` ou ``"contrib:plugin"``).
            habilitado: Indica se o critério pode participar de execuções.
            sobrescrever: Permite substituir um código já registrado.

        Returns:
            Metadados canônicos do critério registrado.

        Raises:
            ErroCatalogo: Se o avaliador for inválido, incompatível ou duplicado.
        """
        if not isinstance(avaliador, AvaliadorCriterio):
            raise ErroCatalogo(
                "Avaliador deve implementar o protocolo AvaliadorCriterio."
            )

        metadados = avaliador.metadados
        self._validar_versao_interface(metadados)

        codigo = metadados.codigo_criterio
        if codigo in self._entradas and not sobrescrever:
            raise ErroCatalogo(
                f"Critério '{codigo}' já registrado; use sobrescrever=True."
            )

        origem_limpa = origem.strip() or "nativo"
        self._entradas[codigo] = EntradaCatalogo(
            metadados=metadados,
            avaliador=avaliador,
            origem=origem_limpa,
            habilitado=habilitado,
        )
        return metadados

    def obter(self, codigo_criterio: str) -> EntradaCatalogo | None:
        """Busca uma entrada pelo código do critério (case-insensitive)."""
        codigo = _normalizar_codigo(codigo_criterio)
        if not codigo:
            return None
        return self._entradas.get(codigo)

    def contem(self, codigo_criterio: str) -> bool:
        """Verifica se o código consta no catálogo."""
        return self.obter(codigo_criterio) is not None

    def listar(
        self,
        *,
        tipo: TipoCriterio | None = None,
        apenas_habilitados: bool = False,
    ) -> tuple[EntradaCatalogo, ...]:
        """Lista entradas ordenadas por código com filtros opcionais."""
        selecionadas = [
            entrada
            for entrada in self._entradas.values()
            if (tipo is None or entrada.metadados.tipo_esperado == tipo)
            and (not apenas_habilitados or entrada.habilitado)
        ]
        selecionadas.sort(key=lambda item: item.codigo_criterio)
        return tuple(selecionadas)

    def __iter__(self) -> Iterator[EntradaCatalogo]:
        return iter(self.listar())

    def __len__(self) -> int:
        return len(self._entradas)

    def validar_compatibilidade(
        self,
        criterio: CriterioProtocolo,
    ) -> tuple[bool, str]:
        """Valida se o vínculo do protocolo é compatível com o catálogo."""
        entrada = self.obter(criterio.codigo_criterio)
        if entrada is None:
            return False, f"Critério '{criterio.codigo_criterio}' ausente no catálogo."
        if not entrada.habilitado:
            return False, f"Critério '{criterio.codigo_criterio}' desabilitado."

        tipo_catalogo = entrada.metadados.tipo_esperado
        if tipo_catalogo != criterio.tipo:
            return (
                False,
                f"Tipo divergente para '{criterio.codigo_criterio}': "
                f"protocolo={criterio.tipo.value}, catálogo={tipo_catalogo.value}.",
            )
        return True, ""

    def filtrar_por_fase(
        self,
        criterios: Iterable[CriterioProtocolo],
        fase: FaseExecucao,
        politica: PoliticaRevisao | None = None,
    ) -> tuple[CriterioProtocolo, ...]:
        """Filtra critérios elegíveis para decisão automática na fase informada.

        Garante que critérios ``Em análise`` nunca entrem em execução automática
        e respeita a ``PoliticaRevisao`` quando fornecida.
        """
        tipo_alvo = (
            TipoCriterio.EXCLUSAO
            if fase == FaseExecucao.EXCLUSAO
            else TipoCriterio.INCLUSAO
        )
        if politica is not None and not politica.autoriza_fase(fase):
            return ()

        elegiveis: list[CriterioProtocolo] = []
        for criterio in criterios:
            if criterio.tipo != tipo_alvo:
                continue
            if not criterio.permite_decisao_automatica():
                continue
            valido, _ = self.validar_compatibilidade(criterio)
            if valido:
                elegiveis.append(criterio)

        elegiveis.sort(key=lambda item: (item.prioridade, item.codigo_criterio))
        return tuple(elegiveis)

    def resolver_protocolo(
        self,
        politica: PoliticaRevisao,
        criterios: Iterable[CriterioProtocolo],
        *,
        campos_disponiveis: frozenset[str] = frozenset(),
    ) -> PlanoResolucaoProtocolo:
        """Constrói o plano auditável de execução para a revisão ativa."""
        ativos: list[CriterioProtocolo] = []
        fila_humana: list[CriterioProtocolo] = []
        sem_avaliador: list[str] = []
        incompativeis: list[str] = []
        alertas: list[str] = []

        for criterio in criterios:
            if criterio.id_revisao != politica.id_revisao:
                continue
            if criterio.status_uso.strip().lower() not in _VALORES_ATIVOS:
                continue

            ativos.append(criterio)
            entrada = self.obter(criterio.codigo_criterio)

            if entrada is None:
                sem_avaliador.append(criterio.codigo_criterio)
                fila_humana.append(criterio)
                alertas.append(
                    f"Critério '{criterio.codigo_criterio}' sem avaliador no catálogo."
                )
                continue

            valido, motivo = self.validar_compatibilidade(criterio)
            if not valido:
                incompativeis.append(criterio.codigo_criterio)
                fila_humana.append(criterio)
                alertas.append(motivo)
                continue

            faltantes = _campos_ausentes(
                entrada.metadados.campos_obrigatorios,
                campos_disponiveis,
            )
            if faltantes:
                alertas.append(
                    f"Critério '{criterio.codigo_criterio}' sem campos "
                    f"opcionais/esperados: {', '.join(faltantes)}."
                )

            if criterio.tipo == TipoCriterio.EM_ANALISE or not criterio.execucao_automatica:
                fila_humana.append(criterio)

        ativos.sort(key=lambda item: (item.prioridade, item.codigo_criterio))
        fila_humana.sort(key=lambda item: (item.prioridade, item.codigo_criterio))

        # Fase de exclusão tem precedência estrita sobre inclusão.
        elegiveis_por_fase = {
            FaseExecucao.EXCLUSAO: self.filtrar_por_fase(
                ativos, FaseExecucao.EXCLUSAO, politica
            ),
            FaseExecucao.INCLUSAO: self.filtrar_por_fase(
                ativos, FaseExecucao.INCLUSAO, politica
            ),
        }

        return PlanoResolucaoProtocolo(
            id_revisao=politica.id_revisao,
            criterios_ativos=tuple(ativos),
            elegiveis_por_fase=elegiveis_por_fase,
            fila_humana_criterios=tuple(fila_humana),
            sem_avaliador=tuple(dict.fromkeys(sem_avaliador)),
            incompativeis=tuple(dict.fromkeys(incompativeis)),
            alertas=tuple(alertas),
        )

    def _validar_versao_interface(self, metadados: MetadadosCriterio) -> None:
        """Garante compatibilidade da versão de contrato do avaliador."""
        versao = metadados.interface_version.strip()
        major_catalogo = self.interface_version.split(".", maxsplit=1)[0]
        major_criterio = versao.split(".", maxsplit=1)[0]
        if major_catalogo != major_criterio:
            raise ErroCatalogo(
                f"Versão incompatível para '{metadados.codigo_criterio}': "
                f"esperado major {major_catalogo}, recebido '{versao}'."
            )


def carregar_criterios_protocolo_csv(
    caminho_csv: Path,
    *,
    id_revisao_padrao: str = "",
) -> list[CriterioProtocolo]:
    """Carrega vínculos de critérios de ``00_criterios_inclusao_exclusao.csv``.

    Args:
        caminho_csv: Caminho do CSV de critérios da Família 00.
        id_revisao_padrao: Fallback de ``id_revisao`` caso a coluna não exista.

    Returns:
        Lista de ``CriterioProtocolo`` parseados e normalizados.

    Raises:
        FileNotFoundError: Se o arquivo não existir.
        ErroCatalogo: Se o arquivo não contiver ``codigo_criterio``.
    """
    if not caminho_csv.exists():
        raise FileNotFoundError(f"Arquivo de critérios não encontrado: {caminho_csv}")

    with caminho_csv.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if not reader.fieldnames:
            raise ErroCatalogo(f"CSV de critérios sem cabeçalho: {caminho_csv}")

        colunas = {nome.strip().lower(): nome for nome in reader.fieldnames if nome}
        if "codigo_criterio" not in colunas:
            raise ErroCatalogo(
                f"Coluna 'codigo_criterio' ausente em {caminho_csv}."
            )

        criterios: list[CriterioProtocolo] = []
        for linha in reader:
            codigo = _normalizar_codigo(
                _valor_linha(linha, colunas, "codigo_criterio")
            )
            if not codigo:
                continue

            tipo = _interpretar_tipo_criterio(
                _valor_linha(linha, colunas, "tipo"),
                codigo,
            )
            id_revisao = (
                _valor_linha(linha, colunas, "id_revisao") or id_revisao_padrao
            ).strip()
            etapa = (
                _valor_linha(linha, colunas, "etapa_aplicacao") or "02_triagem"
            ).strip()
            status_uso = (
                _valor_linha(linha, colunas, "status_uso") or "Ativo"
            ).strip()
            exec_auto = _interpretar_booleano(
                _valor_linha(linha, colunas, "execucao_automatica")
            )
            prioridade = _interpretar_inteiro(
                _valor_linha(linha, colunas, "prioridade"),
                padrao=100,
            )
            presets_raw = _valor_linha(linha, colunas, "presets")
            presets = tuple(
                item.strip()
                for item in presets_raw.replace(";", "|").split("|")
                if item.strip()
            )
            observacao = _valor_linha(linha, colunas, "observacao").strip()

            criterios.append(
                CriterioProtocolo(
                    id_revisao=id_revisao,
                    codigo_criterio=codigo,
                    tipo=tipo,
                    etapa_aplicacao=etapa,
                    execucao_automatica=exec_auto,
                    status_uso=status_uso,
                    prioridade=prioridade,
                    parametros={},
                    presets=presets,
                    observacao=observacao,
                )
            )
    return criterios


def criar_catalogo_padrao(
    avaliadores: Iterable[AvaliadorCriterio] = (),
) -> CatalogoCriterios:
    """Instancia um catálogo vazio ou pré-populado com avaliadores nativos."""
    catalogo = CatalogoCriterios()
    for avaliador in avaliadores:
        catalogo.registrar(avaliador, origem="nativo")
    return catalogo


def _normalizar_codigo(valor: str) -> str:
    limpo = valor.strip().upper()
    return "" if limpo.lower() in _SENTINELAS_VAZIAS else limpo


def _valor_linha(
    linha: dict[str, Any],
    colunas: dict[str, str],
    chave: str,
) -> str:
    coluna_real = colunas.get(chave)
    if coluna_real is None:
        return ""
    bruto = linha.get(coluna_real)
    if bruto is None:
        return ""
    texto = str(bruto).strip()
    return "" if texto.lower() in _SENTINELAS_VAZIAS else texto


def _interpretar_tipo_criterio(tipo_bruto: str, codigo: str) -> TipoCriterio:
    norm = tipo_bruto.strip().lower()
    if norm in {"exclusao", "exclusão", "ce"}:
        return TipoCriterio.EXCLUSAO
    if norm in {"inclusao", "inclusão", "ci"}:
        return TipoCriterio.INCLUSAO
    if norm in {"em analise", "em análise", "analise", "análise", "fila"}:
        return TipoCriterio.EM_ANALISE
    if codigo.startswith("CE"):
        return TipoCriterio.EXCLUSAO
    if codigo.startswith("CI"):
        return TipoCriterio.INCLUSAO
    return TipoCriterio.EM_ANALISE


def _interpretar_booleano(valor: str) -> bool:
    return valor.strip().lower() in _VALORES_BOOLEANOS_VERDADEIROS


def _interpretar_inteiro(valor: str, *, padrao: int) -> int:
    try:
        return int(valor.strip())
    except (ValueError, AttributeError):
        return padrao


def _campos_ausentes(
    obrigatorios: tuple[str, ...],
    disponiveis: frozenset[str],
) -> tuple[str, ...]:
    if not obrigatorios or not disponiveis:
        return ()
    disp_norm = {item.strip().lower() for item in disponiveis}
    return tuple(
        campo for campo in obrigatorios if campo.strip().lower() not in disp_norm
    )