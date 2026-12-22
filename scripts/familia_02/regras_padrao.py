"""Regras padrão determinísticas e avaliadores nativos da Família 02 da RSL."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from .catalogo import CatalogoCriterios
from .constantes import (
    INTERFACE_VERSION_FAMILIA_02,
    AcaoAvaliacao,
    AvaliadorCriterio,
    ContextoAvaliacao,
    FaseExecucao,
    MetadadosCriterio,
    ResultadoAvaliacao,
    StatusTriagem,
    TipoCriterio,
)

_SENTINELAS_AUSENCIA: frozenset[str] = frozenset(
    {
        "",
        "-",
        "--",
        "n/a",
        "na",
        "nan",
        "none",
        "null",
        "nil",
        "s/d",
        "s.d.",
        "xxxx",
        "sem resumo",
        "nao informado",
        "não informado",
    }
)
_PADRAO_ANO_4_DIGITOS: re.Pattern[str] = re.compile(r"^(?:19|20)\d{2}$")
_PADRAO_RESUMOS_GENERICOS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\bbiografia dos organizadores\b", re.IGNORECASE),
    re.compile(r"\be-book\b.*\bre[uú]ne um conjunto\b", re.IGNORECASE),
    re.compile(r"\bexpediente\b.*\bficha catalogr[aá]fica\b", re.IGNORECASE),
)
_MAPA_IDIOMAS: dict[str, frozenset[str]] = {
    "pt": frozenset({"portuguese", "pt", "pt-br", "pt-pt", "portugues", "português"}),
    "en": frozenset({"english", "en", "en-us", "en-gb", "ingles", "inglês"}),
    "es": frozenset({"spanish", "es", "es-es", "espanhol", "español"}),
}
_STOPWORDS_IDIOMA: dict[str, frozenset[str]] = {
    "pt": frozenset({"de", "da", "do", "em", "para", "com", "uma", "dos", "das", "no"}),
    "en": frozenset({"the", "of", "and", "in", "to", "for", "with", "on", "a", "an"}),
    "es": frozenset({"el", "la", "los", "las", "de", "del", "en", "para", "con", "por"}),
}


def _texto_limpo(obra: dict[str, str], campo: str) -> str:
    valor = obra.get(campo, "")
    return "" if valor is None else str(valor).strip()


def _esta_ausente(valor: str) -> bool:
    return valor.strip().lower() in _SENTINELAS_AUSENCIA


def _ignorar(
    ctx: ContextoAvaliacao,
    motivo: str,
    *,
    observacao: str = "",
    sinais: dict[str, Any] | None = None,
) -> ResultadoAvaliacao:
    return ResultadoAvaliacao(
        aplicou=False,
        codigo_criterio=ctx.criterio.codigo_criterio,
        acao=AcaoAvaliacao.IGNORAR,
        status_sugerido=None,
        motivo_triagem=motivo,
        observacao=observacao,
        confianca=1.0,
        sinais_extras=sinais or {},
    )


def _parametro_efetivo(ctx: ContextoAvaliacao, chave: str, padrao: Any) -> Any:
    if chave in ctx.parametros:
        return ctx.parametros[chave]
    if chave in ctx.criterio.parametros:
        return ctx.criterio.parametros[chave]
    return padrao


def _normalizar_idioma_alvo(rotulo: str) -> str:
    limpo = rotulo.strip().lower()
    for canonico, aliases in _MAPA_IDIOMAS.items():
        if limpo == canonico or limpo in aliases:
            return canonico
    return limpo


def _estimar_idioma_texto(texto: str) -> tuple[str, int]:
    tokens = re.findall(r"[a-zà-ÿ]+", texto.lower())
    if not tokens:
        return "", 0
    conjunto = set(tokens)
    pontuacoes = {
        idioma: len(conjunto & termos) for idioma, termos in _STOPWORDS_IDIOMA.items()
    }
    melhor_idioma, melhor_score = max(pontuacoes.items(), key=lambda item: item[1])
    return (melhor_idioma, melhor_score) if melhor_score > 0 else ("", 0)


@dataclass(frozen=True)
class RegraJanelaTemporalCE01:
    """Exclui obras fora da janela temporal definida no protocolo ativo."""

    metadados: MetadadosCriterio = MetadadosCriterio(
        codigo_criterio="CE01",
        tipo_esperado=TipoCriterio.EXCLUSAO,
        interface_version=INTERFACE_VERSION_FAMILIA_02,
        campos_obrigatorios=("id_ref", "ano"),
        presets_suportados=("estrito", "tolerante"),
        descricao="Verifica se o ano de publicação está dentro de [ano_inicio, ano_fim].",
    )

    def __call__(
        self, obra: dict[str, str], ctx: ContextoAvaliacao
    ) -> ResultadoAvaliacao:
        if not ctx.politica.autoriza_fase(FaseExecucao.EXCLUSAO):
            return _ignorar(ctx, "Auto-exclusão desabilitada no protocolo.")

        ano_bruto = _texto_limpo(obra, "ano")
        if _esta_ausente(ano_bruto) or not _PADRAO_ANO_4_DIGITOS.match(ano_bruto):
            return _ignorar(
                ctx,
                "Ano ausente ou não padronizado para decisão automática.",
                sinais={"ano_bruto": ano_bruto},
            )

        ano = int(ano_bruto)
        ano_inicio = int(
            _parametro_efetivo(ctx, "ano_inicio", ctx.politica.ano_inicio)
        )
        ano_fim = int(_parametro_efetivo(ctx, "ano_fim", ctx.politica.ano_fim))

        if ano < ano_inicio or ano > ano_fim:
            return ResultadoAvaliacao(
                aplicou=True,
                codigo_criterio=self.metadados.codigo_criterio,
                acao=AcaoAvaliacao.EXCLUIR,
                status_sugerido=StatusTriagem.EXCLUIDO,
                motivo_triagem=f"Ano {ano} fora da janela [{ano_inicio}, {ano_fim}].",
                observacao="Regra objetiva CE01.",
                confianca=1.0,
                sinais_extras={"ano": ano, "ano_inicio": ano_inicio, "ano_fim": ano_fim},
            )

        return _ignorar(ctx, "Ano dentro da janela temporal.", sinais={"ano": ano})


@dataclass(frozen=True)
class RegraIdiomaCE02:
    """Exclui obras cujo idioma declarado ou inferido não consta no protocolo."""

    metadados: MetadadosCriterio = MetadadosCriterio(
        codigo_criterio="CE02",
        tipo_esperado=TipoCriterio.EXCLUSAO,
        interface_version=INTERFACE_VERSION_FAMILIA_02,
        campos_obrigatorios=("id_ref", "titulo"),
        presets_suportados=("metadado_e_heuristica", "apenas_metadado"),
        descricao="Avalia compatibilidade do idioma com idiomas_permitidos do protocolo.",
    )

    def __call__(
        self, obra: dict[str, str], ctx: ContextoAvaliacao
    ) -> ResultadoAvaliacao:
        if not ctx.politica.autoriza_fase(FaseExecucao.EXCLUSAO):
            return _ignorar(ctx, "Auto-exclusão desabilitada no protocolo.")

        permitidos = {
            _normalizar_idioma_alvo(item)
            for item in ctx.politica.idiomas_permitidos
            if str(item).strip()
        }
        if not permitidos:
            return _ignorar(ctx, "Protocolo sem restrição explícita de idioma.")

        idioma_meta = _normalizar_idioma_alvo(_texto_limpo(obra, "idioma"))
        if idioma_meta and not _esta_ausente(idioma_meta):
            if idioma_meta not in permitidos:
                return ResultadoAvaliacao(
                    aplicou=True,
                    codigo_criterio=self.metadados.codigo_criterio,
                    acao=AcaoAvaliacao.EXCLUIR,
                    status_sugerido=StatusTriagem.EXCLUIDO,
                    motivo_triagem=f"Idioma '{idioma_meta}' fora do protocolo.",
                    observacao="Fonte: metadado idioma.",
                    confianca=0.95,
                    sinais_extras={"idioma_detectado": idioma_meta},
                )
            return _ignorar(ctx, "Idioma oficial compatível.")

        if "apenas_metadado" in ctx.criterio.presets:
            return _ignorar(ctx, "Idioma oficial ausente; preset exige metadado.")

        texto_apoio = " ".join(
            parte
            for parte in (_texto_limpo(obra, "titulo"), _texto_limpo(obra, "resumo"))
            if not _esta_ausente(parte)
        )
        idioma_est, score = _estimar_idioma_texto(texto_apoio)
        if idioma_est and score >= 2 and idioma_est not in permitidos:
            return ResultadoAvaliacao(
                aplicou=True,
                codigo_criterio=self.metadados.codigo_criterio,
                acao=AcaoAvaliacao.EXCLUIR,
                status_sugerido=StatusTriagem.EXCLUIDO,
                motivo_triagem=f"Idioma inferido '{idioma_est}' fora do protocolo.",
                observacao="Fonte: heurística lexical de stopwords.",
                confianca=0.75,
                sinais_extras={"idioma_inferido": idioma_est, "score": score},
            )

        return _ignorar(ctx, "Evidência de idioma insuficiente para auto-exclusão.")


@dataclass(frozen=True)
class RegraDuplicataLogCE03:
    """Marca como duplicado registros presentes no conjunto injetado de duplicatas."""

    metadados: MetadadosCriterio = MetadadosCriterio(
        codigo_criterio="CE03",
        tipo_esperado=TipoCriterio.EXCLUSAO,
        interface_version=INTERFACE_VERSION_FAMILIA_02,
        campos_obrigatorios=("id_ref",),
        presets_suportados=("log_dedup",),
        descricao="Cruza id_ref com ids_duplicados injetados em ctx.apoios.",
    )

    def __call__(
        self, obra: dict[str, str], ctx: ContextoAvaliacao
    ) -> ResultadoAvaliacao:
        if not ctx.politica.autoriza_fase(FaseExecucao.EXCLUSAO):
            return _ignorar(ctx, "Auto-exclusão desabilitada no protocolo.")

        id_ref = _texto_limpo(obra, "id_ref").upper()
        if not id_ref:
            return _ignorar(ctx, "id_ref ausente.")

        ids_brutos = ctx.apoios.get("ids_duplicados", ())
        ids_duplicados = {str(item).strip().upper() for item in ids_brutos if item}
        if id_ref in ids_duplicados:
            return ResultadoAvaliacao(
                aplicou=True,
                codigo_criterio=self.metadados.codigo_criterio,
                acao=AcaoAvaliacao.EXCLUIR,
                status_sugerido=StatusTriagem.DUPLICADO,
                motivo_triagem="Registro consolidado no log de deduplicação.",
                observacao="Cruzamento via ctx.apoios['ids_duplicados'].",
                confianca=1.0,
                sinais_extras={"id_ref": id_ref},
            )

        return _ignorar(ctx, "Registro não consta no log de duplicatas.")


@dataclass(frozen=True)
class RegraResumoAusenteOuGenericoCE04:
    """Sinaliza ou exclui obras sem resumo útil ou com texto genérico de paratexto."""

    metadados: MetadadosCriterio = MetadadosCriterio(
        codigo_criterio="CE04",
        tipo_esperado=TipoCriterio.EXCLUSAO,
        interface_version=INTERFACE_VERSION_FAMILIA_02,
        campos_obrigatorios=("id_ref", "resumo"),
        presets_suportados=("fila_humana", "auto_excluir_generico"),
        descricao="Detecta resumos vazios, sentenças sentinela ou paratextos genéricos.",
    )

    def __call__(
        self, obra: dict[str, str], ctx: ContextoAvaliacao
    ) -> ResultadoAvaliacao:
        resumo = _texto_limpo(obra, "resumo")
        min_chars = int(_parametro_efetivo(ctx, "min_chars_resumo", 80))

        generico = any(padrao.search(resumo) for padrao in _PADRAO_RESUMOS_GENERICOS)
        ausente_ou_curto = _esta_ausente(resumo) or len(resumo) < min_chars

        if not generico and not ausente_ou_curto:
            return _ignorar(ctx, "Resumo presente e acima do limiar mínimo.")

        if (
            "auto_excluir_generico" in ctx.criterio.presets
            and generico
            and ctx.politica.autoriza_fase(FaseExecucao.EXCLUSAO)
        ):
            return ResultadoAvaliacao(
                aplicou=True,
                codigo_criterio=self.metadados.codigo_criterio,
                acao=AcaoAvaliacao.EXCLUIR,
                status_sugerido=StatusTriagem.EXCLUIDO,
                motivo_triagem="Resumo corresponde a paratexto genérico.",
                observacao="Preset auto_excluir_generico.",
                confianca=0.9,
                sinais_extras={"tamanho_resumo": len(resumo), "generico": True},
            )

        return ResultadoAvaliacao(
            aplicou=True,
            codigo_criterio=self.metadados.codigo_criterio,
            acao=AcaoAvaliacao.SINALIZAR_FILA,
            status_sugerido=StatusTriagem.EM_ANALISE,
            motivo_triagem="Resumo ausente, curto ou genérico; requer revisão humana.",
            observacao=f"Tamanho atual={len(resumo)}, mínimo={min_chars}.",
            confianca=0.85,
            sinais_extras={"tamanho_resumo": len(resumo), "generico": generico},
        )


@dataclass(frozen=True)
class RegraCoberturaTematicaCI01:
    """Sugere aprovação automática apenas quando há forte cobertura lexical configurada."""

    metadados: MetadadosCriterio = MetadadosCriterio(
        codigo_criterio="CI01",
        tipo_esperado=TipoCriterio.INCLUSAO,
        interface_version=INTERFACE_VERSION_FAMILIA_02,
        campos_obrigatorios=("id_ref", "titulo", "resumo"),
        presets_suportados=("conservador",),
        descricao="Avalia presença de termos temáticos mínimos sem substituir revisão final.",
    )

    def __call__(
        self, obra: dict[str, str], ctx: ContextoAvaliacao
    ) -> ResultadoAvaliacao:
        if not ctx.politica.autoriza_fase(FaseExecucao.INCLUSAO):
            return _ignorar(ctx, "Auto-inclusão desabilitada no protocolo.")

        termos_raw = _parametro_efetivo(ctx, "termos_obrigatorios", ())
        termos = [str(t).strip().lower() for t in termos_raw if str(t).strip()]
        if not termos:
            return _ignorar(ctx, "Sem termos temáticos configurados para CI01.")

        texto_alvo = " ".join(
            (
                _texto_limpo(obra, "titulo").lower(),
                _texto_limpo(obra, "resumo").lower(),
                _texto_limpo(obra, "palavras_chave").lower(),
            )
        )
        cobertos = [termo for termo in termos if termo in texto_alvo]
        min_cobertura = int(_parametro_efetivo(ctx, "min_termos_cobertos", len(termos)))

        if len(cobertos) >= min_cobertura:
            return ResultadoAvaliacao(
                aplicou=True,
                codigo_criterio=self.metadados.codigo_criterio,
                acao=AcaoAvaliacao.APROVAR,
                status_sugerido=StatusTriagem.APROVADO,
                motivo_triagem=(
                    f"Cobertura temática atingida ({len(cobertos)}/{len(termos)})."
                ),
                observacao="Critério de inclusão CI01.",
                confianca=min(1.0, len(cobertos) / max(1, len(termos))),
                sinais_extras={"termos_cobertos": cobertos},
            )

        return _ignorar(
            ctx,
            "Cobertura temática insuficiente para aprovação automática.",
            sinais={"termos_cobertos": cobertos, "min_cobertura": min_cobertura},
        )


def criar_avaliadores_padrao() -> tuple[AvaliadorCriterio, ...]:
    """Retorna a coleção imutável de avaliadores nativos da Família 02."""
    return (
        RegraJanelaTemporalCE01(),
        RegraIdiomaCE02(),
        RegraDuplicataLogCE03(),
        RegraResumoAusenteOuGenericoCE04(),
        RegraCoberturaTematicaCI01(),
    )


def registrar_regras_padrao(
    catalogo: CatalogoCriterios,
    *,
    sobrescrever: bool = False,
) -> tuple[str, ...]:
    """Registra os avaliadores padrão no catálogo e retorna os códigos registrados."""
    codigos: list[str] = []
    for avaliador in criar_avaliadores_padrao():
        metadados = catalogo.registrar(
            avaliador,
            origem="nativo:regras_padrao",
            habilitado=True,
            sobrescrever=sobrescrever,
        )
        codigos.append(metadados.codigo_criterio)
    return tuple(codigos)