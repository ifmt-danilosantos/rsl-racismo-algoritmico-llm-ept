"""Contratos tipados e interface de avaliadores para a Família 02 da RSL."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any, Literal, Protocol, runtime_checkable

INTERFACE_VERSION_FAMILIA_02 = "1.0.0"

COLUNAS_TRIAGEM_PREVIA: tuple[str, ...] = (
    "id_ref",
    "titulo",
    "status_triagem",
    "codigo_criterio",
    "motivo_triagem",
    "observacao",
)

COLUNAS_OBRA_MINIMAS: tuple[str, ...] = (
    "id_ref",
    "titulo",
    "autores",
    "ano",
    "veiculo_publicacao",
    "doi_ou_url",
    "resumo",
    "palavras_chave",
)


class StatusTriagem(StrEnum):
    """Vocabulário canônico de decisão na saída da Família 02."""

    PENDENTE = "Pendente"
    EXCLUIDO = "Excluído"
    APROVADO = "Aprovado"
    EM_ANALISE = "Em análise"
    DUPLICADO = "Duplicado"


class TipoCriterio(StrEnum):
    """Classificação metodológica do critério no catálogo."""

    EXCLUSAO = "Exclusão"
    INCLUSAO = "Inclusão"
    EM_ANALISE = "Em análise"


class FaseExecucao(StrEnum):
    """Ordem estrita de execução automática da Família 02."""

    EXCLUSAO = "exclusao"
    INCLUSAO = "inclusao"


class OrigemDecisao(StrEnum):
    """Rastreabilidade da origem do registro em 02_triagem_decisao_previa.csv."""

    AUTOMATICA = "AUTO"
    MANUAL = "MANUAL"
    SUGESTAO = "SUGESTAO"
    SEM_ORIGEM = ""


class AcaoAvaliacao(StrEnum):
    """Desfecho retornado por um avaliador automático."""

    EXCLUIR = "excluir"
    APROVAR = "aprovar"
    SINALIZAR_FILA = "sinalizar_fila"
    IGNORAR = "ignorar"


@dataclass(frozen=True)
class MetadadosCriterio:
    """Metadados de um critério registrado no catálogo ou em contribuição."""

    codigo_criterio: str
    tipo_esperado: TipoCriterio
    interface_version: str = INTERFACE_VERSION_FAMILIA_02
    campos_obrigatorios: tuple[str, ...] = ()
    presets_suportados: tuple[str, ...] = ()
    descricao: str = ""

    def __post_init__(self) -> None:
        codigo = self.codigo_criterio.strip().upper()
        if not codigo:
            raise ValueError("codigo_criterio nao pode ser vazio.")
        object.__setattr__(self, "codigo_criterio", codigo)

        # Impede registro incoerente entre prefixo do catálogo e fase/tipo.
        if codigo.startswith("CI") and self.tipo_esperado == TipoCriterio.EXCLUSAO:
            raise ValueError(f"Criterio {codigo} nao pode ser registrado como Exclusao.")
        if codigo.startswith("CE") and self.tipo_esperado == TipoCriterio.INCLUSAO:
            raise ValueError(f"Criterio {codigo} nao pode ser registrado como Inclusao.")


@dataclass(frozen=True)
class CriterioProtocolo:
    """Vínculo governado entre revisão ativa, catálogo e execução automática."""

    id_revisao: str
    codigo_criterio: str
    tipo: TipoCriterio
    etapa_aplicacao: str
    execucao_automatica: bool
    status_uso: str
    prioridade: int = 100
    parametros: dict[str, Any] = field(default_factory=dict)
    presets: tuple[str, ...] = ()
    observacao: str = ""

    def permite_decisao_automatica(self) -> bool:
        """Critérios Em análise nunca disparam exclusão ou aprovação automática."""
        return (
            self.execucao_automatica
            and self.status_uso.strip().lower() == "ativo"
            and self.tipo in {TipoCriterio.EXCLUSAO, TipoCriterio.INCLUSAO}
        )


@dataclass(frozen=True)
class PoliticaRevisao:
    """Políticas da revisão ativa extraídas de 00_protocolo_revisao.csv."""

    id_revisao: str
    titulo_revisao: str
    ano_inicio: int
    ano_fim: int
    idiomas_permitidos: tuple[str, ...] = ()
    permitir_auto_exclusao: bool = False
    permitir_auto_inclusao: bool = False
    status_protocolo: str = "Ativa"
    versao_protocolo: str = ""

    def autoriza_fase(self, fase: FaseExecucao) -> bool:
        """Verifica se a revisão autoriza decisão automática na fase informada."""
        if fase == FaseExecucao.EXCLUSAO:
            return self.permitir_auto_exclusao
        return self.permitir_auto_inclusao


@dataclass(frozen=True)
class ContextoAvaliacao:
    """Contexto imutável injetado pelo orquestrador (sem I/O nos plugins)."""

    exec_id: str
    politica: PoliticaRevisao
    criterio: CriterioProtocolo
    parametros: dict[str, Any] = field(default_factory=dict)
    apoios: dict[str, Any] = field(default_factory=dict)
    colunas_disponiveis: frozenset[str] = frozenset()


@dataclass(frozen=True)
class ResultadoAvaliacao:
    """Saída padronizada de um avaliador automático para uma obra."""

    aplicou: bool
    codigo_criterio: str
    acao: AcaoAvaliacao = AcaoAvaliacao.IGNORAR
    status_sugerido: StatusTriagem | None = None
    motivo_triagem: str = ""
    observacao: str = ""
    confianca: float = 1.0
    sinais_extras: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not 0.0 <= self.confianca <= 1.0:
            raise ValueError("confianca deve estar entre 0.0 e 1.0.")
        if self.aplicou and self.acao == AcaoAvaliacao.IGNORAR:
            raise ValueError("Resultado com aplicou=True exige acao diferente de IGNORAR.")


@runtime_checkable
class AvaliadorCriterio(Protocol):
    """Interface comum para métodos automáticos nativos e de pesquisadores."""

    metadados: MetadadosCriterio

    def __call__(
        self,
        obra: dict[str, str],
        ctx: ContextoAvaliacao,
    ) -> ResultadoAvaliacao:
        """Avalia uma obra da Família 01 sob o contexto da revisão ativa."""


@dataclass(frozen=True)
class RegistroDecisaoPrevia:
    """Linha canônica de dados/02_triagem_decisao_previa.csv."""

    id_ref: str
    titulo: str
    status_triagem: StatusTriagem
    codigo_criterio: str
    motivo_triagem: str
    observacao: str
    origem: OrigemDecisao = OrigemDecisao.SEM_ORIGEM

    def to_dict(self) -> dict[str, str]:
        """Serializa exatamente nas 6 colunas do contrato CSV."""
        return {
            "id_ref": self.id_ref,
            "titulo": self.titulo,
            "status_triagem": self.status_triagem.value,
            "codigo_criterio": self.codigo_criterio,
            "motivo_triagem": self.motivo_triagem,
            "observacao": self.observacao,
        }


@dataclass(frozen=True)
class ArtefatoHash:
    """Registro de integridade com caminho relativo e digest SHA-256."""

    caminho_relativo: str
    sha256: str
    registros: int | None = None


@dataclass(frozen=True)
class ResumoExecucao02:
    """Contagens mutuamente exclusivas para auditoria PRISMA e relatórios."""

    total_entrada: int
    preservados_humanos: int
    auto_excluidos: int
    auto_aprovados: int
    fila_humana: int
    orfas_removidas_log: int = 0
    criterios_sem_avaliador: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        soma_particao = (
            self.preservados_humanos
            + self.auto_excluidos
            + self.auto_aprovados
            + self.fila_humana
        )
        if soma_particao != self.total_entrada:
            raise ValueError(
                f"Inconsistencia PRISMA: particao={soma_particao} != entrada={self.total_entrada}."
            )


@dataclass(frozen=True)
class ManifestoExecucao02:
    """Manifesto rastreável gravado em report/ para histórico em rede e UI."""

    id_revisao: str
    exec_id: str
    timestamp_utc: str
    interface_version: str
    entradas: tuple[ArtefatoHash, ...]
    saidas: tuple[ArtefatoHash, ...]
    relatorio_automatico_csv: str
    relatorio_automatico_md: str
    fila_humana_csv: str
    fila_humana_md: str
    log_execucao: str
    resumo: ResumoExecucao02
    conflitos_fase_inclusao: dict[str, list[str]] = field(default_factory=dict)
    status_execucao: Literal["sucesso", "alerta", "erro"] = "sucesso"