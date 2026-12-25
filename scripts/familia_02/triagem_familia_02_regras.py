"""Avaliadores determinísticos adicionais para a Família 02 da RSL.

Estende o conjunto padrão (`CE01`–`CE04`, `CI01`) com critérios objetivos de
triagem baseados em metadados, deduplicação e integridade documental:

    - `CE07`: Fora do recorte temporal (genérico, configurável via protocolo).
    - `CE08`: Idioma não elegível (lista controlada de idiomas aceitos).
    - `CE10`: Duplicata confirmada (chave canônica DOI / título normalizado).
    - `CE11`: Metadados incompletos ou corrompidos (título, autoria, ano ou ID).
    - `CE34`: Preprint não revisado por pares (detecção por fonte/DOI/repositório).
    - `CE57`: Tradução duplicada ou republicação sem novidade.

Cada avaliador retorna um `dict` compatível com o motor de regras da Família 02,
com `decisao`, `motivo`, `confianca` e `evidencias`, sem excluir obras de forma
cega quando o sinal for ambíguo.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
import re
import unicodedata
from typing import Any


AvaliadorRegra = Callable[[Mapping[str, Any], "ConfigTriagem02"], dict[str, Any]]

_PREPRINT_HOSTS: tuple[str, ...] = (
    "arxiv.org",
    "biorxiv.org",
    "medrxiv.org",
    "ssrn.com",
    "preprints.org",
    "researchsquare.com",
    "osf.io/preprints",
)

_DOI_PREPRINT_PREFIXOS: tuple[str, ...] = (
    "10.1101/",  # bioRxiv / medRxiv
    "10.48550/",  # arXiv
    "10.2139/",  # SSRN
    "10.31219/",  # OSF Preprints
)


@dataclass(frozen=True)
class ConfigTriagem02:
    """Parâmetros de protocolo para avaliação determinística na Família 02."""

    ano_minimo: int = 2016
    ano_maximo: int = 2026
    idiomas_aceitos: frozenset[str] = frozenset({"pt", "en", "es"})
    permitir_preprint: bool = False
    marcar_ambiguidade_em_analise: bool = True


def _normalizar_texto(valor: Any) -> str:
    if valor is None:
        return ""
    texto = str(valor).strip().lower()
    texto = unicodedata.normalize("NFKD", texto)
    texto = "".join(ch for ch in texto if not unicodedata.combining(ch))
    texto = re.sub(r"[^a-z0-9]+", " ", texto)
    return " ".join(texto.split())


def _normalizar_doi(valor: Any) -> str:
    if valor is None:
        return ""
    doi = str(valor).strip().lower()
    doi = re.sub(r"^https?://(dx\.)?doi\.org/", "", doi)
    return doi.strip()


def _extrair_ano(registro: Mapping[str, Any]) -> int | None:
    for campo in ("ano", "year", "ano_publicacao", "publication_year"):
        bruto = registro.get(campo)
        if bruto is None or bruto == "":
            continue
        match = re.search(r"\b(19|20)\d{2}\b", str(bruto))
        if match:
            return int(match.group(0))
    return None


def _extrair_idioma(registro: Mapping[str, Any]) -> str:
    for campo in ("idioma", "language", "lang"):
        bruto = registro.get(campo)
        if bruto:
            codigo = str(bruto).strip().lower().replace("_", "-")
            return codigo.split("-")[0]
    return ""


def _resultado(
    codigo: str,
    decisao: str,
    motivo: str,
    confianca: float,
    evidencias: dict[str, Any] | None = None,
) -> dict[str, Any]:
    return {
        "codigo_criterio": codigo,
        "decisao": decisao,  # "EXCLUIR" | "MANTER" | "EM_ANALISE"
        "motivo": motivo,
        "confianca": round(max(0.0, min(1.0, confianca)), 3),
        "evidencias": evidencias or {},
    }


def avaliar_ce07_janela_temporal(
    registro: Mapping[str, Any],
    config: ConfigTriagem02,
) -> dict[str, Any]:
    """Avalia `CE07`: fora do recorte temporal configurado no protocolo."""
    ano = _extrair_ano(registro)
    if ano is None:
        decisao = "EM_ANALISE" if config.marcar_ambiguidade_em_analise else "MANTER"
        return _resultado(
            "CE07",
            decisao,
            "Ano de publicação ausente ou inválido para validar janela temporal.",
            0.4,
        )
    if ano < config.ano_minimo or ano > config.ano_maximo:
        return _resultado(
            "CE07",
            "EXCLUIR",
            f"Ano {ano} fora da janela {config.ano_minimo}-{config.ano_maximo}.",
            0.98,
            {"ano": ano, "intervalo": [config.ano_minimo, config.ano_maximo]},
        )
    return _resultado("CE07", "MANTER", f"Ano {ano} dentro da janela.", 0.98, {"ano": ano})


def avaliar_ce08_idioma(
    registro: Mapping[str, Any],
    config: ConfigTriagem02,
) -> dict[str, Any]:
    """Avalia `CE08`: idioma fora do conjunto aceito pelo protocolo."""
    idioma = _extrair_idioma(registro)
    if not idioma:
        decisao = "EM_ANALISE" if config.marcar_ambiguidade_em_analise else "MANTER"
        return _resultado("CE08", decisao, "Idioma não informado nos metadados.", 0.45)
    if idioma not in config.idiomas_aceitos:
        return _resultado(
            "CE08",
            "EXCLUIR",
            f"Idioma '{idioma}' não consta em {sorted(config.idiomas_aceitos)}.",
            0.95,
            {"idioma": idioma},
        )
    return _resultado("CE08", "MANTER", f"Idioma '{idioma}' elegível.", 0.95)


def avaliar_ce11_metadados_minimos(
    registro: Mapping[str, Any],
    config: ConfigTriagem02,
) -> dict[str, Any]:
    """Avalia `CE11`: metadados mínimos ausentes ou corrompidos."""
    titulo = _normalizar_texto(registro.get("titulo") or registro.get("title"))
    autores = str(
        registro.get("autores") or registro.get("authors") or registro.get("autor") or ""
    ).strip()
    ano = _extrair_ano(registro)
    identificador = (
        _normalizar_doi(registro.get("doi"))
        or str(registro.get("id") or registro.get("pmid") or registro.get("url") or "").strip()
    )

    faltantes: list[str] = []
    if len(titulo) < 4:
        faltantes.append("titulo")
    if not autores:
        faltantes.append("autores")
    if ano is None:
        faltantes.append("ano")
    if not identificador:
        faltantes.append("identificador")

    if len(faltantes) >= 2:
        return _resultado(
            "CE11",
            "EXCLUIR",
            f"Metadados mínimos insuficientes: {', '.join(faltantes)}.",
            0.92,
            {"faltantes": faltantes},
        )
    if faltantes:
        decisao = "EM_ANALISE" if config.marcar_ambiguidade_em_analise else "MANTER"
        return _resultado(
            "CE11",
            decisao,
            f"Metadado incompleto para conferência: {', '.join(faltantes)}.",
            0.7,
            {"faltantes": faltantes},
        )
    return _resultado("CE11", "MANTER", "Metadados mínimos íntegros.", 0.95)


def avaliar_ce34_preprint(
    registro: Mapping[str, Any],
    config: ConfigTriagem02,
) -> dict[str, Any]:
    """Avalia `CE34`: preprint sem revisão por pares quando vedado pelo protocolo."""
    if config.permitir_preprint:
        return _resultado("CE34", "MANTER", "Protocolo permite preprints.", 0.9)

    tipo_doc = _normalizar_texto(
        registro.get("tipo_documento") or registro.get("document_type") or registro.get("tipo")
    )
    fonte = _normalizar_texto(
        registro.get("fonte") or registro.get("venue") or registro.get("journal") or registro.get("url")
    )
    doi = _normalizar_doi(registro.get("doi"))

    eh_preprint = (
        "preprint" in tipo_doc
        or any(host in fonte for host in _PREPRINT_HOSTS)
        or any(doi.startswith(pref) for pref in _DOI_PREPRINT_PREFIXOS)
    )
    if eh_preprint:
        return _resultado(
            "CE34",
            "EXCLUIR",
            "Registro identificado como preprint sem revisão por pares.",
            0.93,
            {"doi": doi or None, "tipo_documento": tipo_doc or None},
        )
    return _resultado("CE34", "MANTER", "Sem indício de preprint.", 0.85)


def construir_avaliador_ce10_duplicatas(
    registros: list[Mapping[str, Any]],
) -> Callable[[Mapping[str, Any], ConfigTriagem02], dict[str, Any]]:
    """Cria avaliador `CE10` com índice de chaves canônicas (DOI e título+ano)."""
    vistos_doi: dict[str, int] = {}
    vistos_chave: dict[tuple[str, int | None], int] = {}

    for idx, reg in enumerate(registros):
        doi = _normalizar_doi(reg.get("doi"))
        if doi and doi not in vistos_doi:
            vistos_doi[doi] = idx
        titulo = _normalizar_texto(reg.get("titulo") or reg.get("title"))
        ano = _extrair_ano(reg)
        if titulo:
            chave = (titulo, ano)
            if chave not in vistos_chave:
                vistos_chave[chave] = idx

    def avaliar_ce10(
        registro: Mapping[str, Any],
        config: ConfigTriagem02,
    ) -> dict[str, Any]:
        idx_atual = registro.get("_idx")
        doi = _normalizar_doi(registro.get("doi"))
        if doi and doi in vistos_doi and vistos_doi[doi] != idx_atual:
            return _resultado(
                "CE10",
                "EXCLUIR",
                f"Duplicata confirmada por DOI ({doi}).",
                0.99,
                {"canonico_idx": vistos_doi[doi], "doi": doi},
            )

        titulo = _normalizar_texto(registro.get("titulo") or registro.get("title"))
        ano = _extrair_ano(registro)
        chave = (titulo, ano)
        if titulo and chave in vistos_chave and vistos_chave[chave] != idx_atual:
            return _resultado(
                "CE10",
                "EXCLUIR",
                "Possível duplicata por título normalizado e ano.",
                0.84,
                {"canonico_idx": vistos_chave[chave]},
            )
        return _resultado("CE10", "MANTER", "Registro canônico.", 0.9)

    return avaliar_ce10


def avaliar_ce57_republicacao(
    registro: Mapping[str, Any],
    config: ConfigTriagem02,
) -> dict[str, Any]:
    """Avalia `CE57`: sinaliza tradução/republicação sem novidade explícita."""
    marcadores = _normalizar_texto(
        " ".join(
            str(registro.get(k) or "")
            for k in ("notas", "notes", "titulo", "title", "observacao")
        )
    )
    if any(
        termo in marcadores
        for termo in ("translated from", "traducao de", "republished", "republicacao")
    ):
        decisao = "EM_ANALISE" if config.marcar_ambiguidade_em_analise else "EXCLUIR"
        return _resultado(
            "CE57",
            decisao,
            "Indício de tradução ou republicação; requer conferência de novidade.",
            0.78,
        )
    return _resultado("CE57", "MANTER", "Sem indício de republicação.", 0.85)


def triar_lote_familia_02(
    registros: list[Mapping[str, Any]],
    config: ConfigTriagem02 | None = None,
    avaliadores_extras: Mapping[str, AvaliadorRegra] | None = None,
) -> list[dict[str, Any]]:
    """Executa triagem determinística em lote preservando rastreabilidade."""
    cfg = config or ConfigTriagem02()
    avaliadores: dict[str, AvaliadorRegra] = {
        "CE07": avaliar_ce07_janela_temporal,
        "CE08": avaliar_ce08_idioma,
        "CE10": construir_avaliador_ce10_duplicatas(registros),
        "CE11": avaliar_ce11_metadados_minimos,
        "CE34": avaliar_ce34_preprint,
        "CE57": avaliar_ce57_republicacao,
    }
    if avaliadores_extras:
        avaliadores.update(avaliadores_extras)

    saidas: list[dict[str, Any]] = []
    for idx, reg in enumerate(registros):
        registro_com_idx = dict(reg)
        registro_com_idx.setdefault("_idx", idx)

        avaliacoes: list[dict[str, Any]] = []
        codigos_exclusao: list[str] = []
        codigos_analise: list[str] = []

        for codigo, fn in avaliadores.items():
            res = fn(registro_com_idx, cfg)
            avaliacoes.append(res)
            if res["decisao"] == "EXCLUIR":
                codigos_exclusao.append(codigo)
            elif res["decisao"] == "EM_ANALISE":
                codigos_analise.append(codigo)

        if codigos_exclusao:
            status_final = "EXCLUIDO_AUTOMATICO"
        elif codigos_analise:
            status_final = "EM_ANALISE"
        else:
            status_final = "ELEGIVEL_TRIAGEM"

        saidas.append(
            {
                "indice": idx,
                "status_triagem": status_final,
                "codigos_exclusao": codigos_exclusao,
                "codigos_analise": codigos_analise,
                "avaliacoes": avaliacoes,
            }
        )
    return saidas
