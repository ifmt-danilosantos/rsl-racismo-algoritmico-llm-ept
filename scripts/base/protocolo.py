from __future__ import annotations

from dataclasses import dataclass
import logging
from pathlib import Path
from typing import Any

import pandas as pd


class ProtocoloError(ValueError):
    """Erro de governança ou consistência no protocolo da revisão."""

    def __init__(self, message: str, *, codigo: str = "PROTOCOLO_INVALIDO") -> None:
        super().__init__(message)
        self.codigo = codigo


@dataclass(frozen=True)
class ProtocoloAtivo:
    """Representa o protocolo resolvido e suas strings ativas."""

    id_revisao: str
    titulo_revisao: str
    ano_inicio: int
    ano_fim: int
    idiomas_permitidos: tuple[str, ...]
    permitir_auto_exclusao: bool
    status_protocolo: str
    strings_ativas: pd.DataFrame


def _ler_csv_texto(caminho: Path) -> pd.DataFrame:
    """Lê CSV como texto sem converter sentinelas como 'N/A' em NaN."""
    if not caminho.exists():
        raise FileNotFoundError(f"Arquivo obrigatório não encontrado: {caminho}")
    df = pd.read_csv(caminho, dtype=str, keep_default_na=False)
    df.columns = [str(c).strip() for c in df.columns]
    for col in df.columns:
        df[col] = df[col].astype(str).str.strip()
    return df


def _parse_ano_protocolo(
    linha: pd.Series,
    campo: str,
    id_revisao: str,
) -> int:
    """Converte ano do protocolo para inteiro ou lança ProtocoloError."""
    valor = str(linha.get(campo, "")).strip()
    if not valor:
        raise ProtocoloError(
            f"Protocolo '{id_revisao}' sem valor em '{campo}'.",
            codigo="ANO_INVALIDO",
        )
    try:
        return int(valor)
    except ValueError as exc:
        raise ProtocoloError(
            f"Protocolo '{id_revisao}' com '{campo}' inválido: {valor!r}.",
            codigo="ANO_INVALIDO",
        ) from exc


def _normalizar_chave_serie(df: pd.DataFrame, coluna: str) -> pd.Series:
    """Normaliza coluna de chave para comparação case-insensitive."""
    return df[coluna].astype(str).str.strip().str.upper()


def resolver_protocolo_ativo(
    pasta_dados: Path,
    *,
    id_revisao_explicito: str | None = None,
    logger: logging.Logger | None = None,
) -> ProtocoloAtivo:
    """Resolve o protocolo ativo, valida unicidade e filtra strings ativas.

    Args:
        pasta_dados: Diretório contendo os CSVs da Família 00.
        id_revisao_explicito: ID de revisão opcional para inspecionar um ciclo específico.
        logger: Logger opcional para diagnóstico.

    Returns:
        Instância de ``ProtocoloAtivo`` com metadados e ``strings_ativas``.

    Raises:
        FileNotFoundError: Se algum CSV obrigatório da Família 00 não existir.
        ProtocoloError: Se houver duplicidade de PK, mais de um protocolo ativo,
            ausência de protocolo ativo, ID explícito inexistente ou ano inválido.
    """
    log = logger or logging.getLogger(__name__)
    df_rev = _ler_csv_texto(pasta_dados / "00_protocolo_revisao.csv")
    df_bridge = _ler_csv_texto(pasta_dados / "00_protocolo_strings.csv")

    if "id_revisao" not in df_rev.columns or "status_protocolo" not in df_rev.columns:
        raise ProtocoloError(
            "00_protocolo_revisao.csv sem colunas obrigatórias.",
            codigo="SCHEMA_INVALIDO",
        )

    rev_norm = _normalizar_chave_serie(df_rev, "id_revisao")
    dups = rev_norm[rev_norm.duplicated()].tolist()
    if dups:
        raise ProtocoloError(
            f"Chaves id_revisao duplicadas: {sorted(set(dups))}",
            codigo="PK_DUPLICADA",
        )

    status_norm = df_rev["status_protocolo"].str.lower()
    ativos = df_rev[status_norm == "ativo"]

    # Garante cardinalidade 0..1 para o protocolo ativo antes de qualquer seleção.
    if len(ativos) > 1:
        ids_ativos = sorted(_normalizar_chave_serie(ativos, "id_revisao").tolist())
        raise ProtocoloError(
            f"Mais de um protocolo ativo encontrado em 00_protocolo_revisao.csv: {ids_ativos}",
            codigo="MULTIPLOS_ATIVOS",
        )

    if id_revisao_explicito:
        alvo = id_revisao_explicito.strip().upper()
        selecionados = df_rev[rev_norm == alvo]
        if selecionados.empty:
            raise ProtocoloError(
                f"Protocolo '{alvo}' não encontrado em 00_protocolo_revisao.csv.",
                codigo="NAO_ENCONTRADO",
            )
        linha: Any = selecionados.iloc[0]
    else:
        if ativos.empty:
            raise ProtocoloError(
                "Nenhum protocolo com status_protocolo == 'ativo'.",
                codigo="SEM_ATIVO",
            )
        linha = ativos.iloc[0]

    id_rev = str(linha["id_revisao"]).strip().upper()
    strings_ativas = _filtrar_strings_ativas(pasta_dados, df_bridge, id_rev)

    idiomas_raw = str(linha.get("idiomas_permitidos", ""))
    idiomas = tuple(tok.strip() for tok in idiomas_raw.split("|") if tok.strip())
    auto_excl = str(linha.get("permitir_auto_exclusao", "")).strip().lower() == "sim"
    ano_inicio = _parse_ano_protocolo(linha, "ano_inicio", id_rev)
    ano_fim = _parse_ano_protocolo(linha, "ano_fim", id_rev)

    log.debug("Protocolo resolvido: %s (%d strings ativas)", id_rev, len(strings_ativas))
    return ProtocoloAtivo(
        id_revisao=id_rev,
        titulo_revisao=str(linha.get("titulo_revisao", "")),
        ano_inicio=ano_inicio,
        ano_fim=ano_fim,
        idiomas_permitidos=idiomas,
        permitir_auto_exclusao=auto_excl,
        status_protocolo=str(linha["status_protocolo"]).strip().lower(),
        strings_ativas=strings_ativas,
    )


def _filtrar_strings_ativas(
    pasta_dados: Path,
    df_bridge: pd.DataFrame,
    id_revisao: str,
) -> pd.DataFrame:
    """Filtra strings com status_uso == 'ativa' para o id_revisao informado."""
    req = {"id_revisao", "id_string", "status_uso"}
    if not req.issubset(df_bridge.columns):
        faltantes = sorted(req - set(df_bridge.columns))
        raise ProtocoloError(
            f"00_protocolo_strings.csv sem colunas: {faltantes}",
            codigo="SCHEMA_INVALIDO",
        )

    bridge_rev = _normalizar_chave_serie(df_bridge, "id_revisao")
    mask = (bridge_rev == id_revisao.upper()) & (
        df_bridge["status_uso"].str.lower() == "ativa"
    )
    filtrado = df_bridge.loc[mask].copy()
    filtrado["id_revisao"] = id_revisao.upper()
    filtrado["id_string"] = _normalizar_chave_serie(filtrado, "id_string")

    if "ordem_execucao" in filtrado.columns:
        filtrado["_ordem"] = pd.to_numeric(filtrado["ordem_execucao"], errors="coerce")
        cols_ord = [c for c in ("_ordem", "id_string") if c in filtrado.columns]
        filtrado = filtrado.sort_values(by=cols_ord, kind="mergesort").drop(columns=["_ordem"])
    elif "id_string" in filtrado.columns:
        filtrado = filtrado.sort_values(by="id_string", kind="mergesort")

    caminho_cat = pasta_dados / "00_string_busca.csv"
    if caminho_cat.exists() and "id_string" in filtrado.columns:
        df_cat = _ler_csv_texto(caminho_cat)
        if "id_string" in df_cat.columns:
            df_cat = df_cat.copy()
            df_cat["id_string"] = _normalizar_chave_serie(df_cat, "id_string")
            filtrado = filtrado.merge(
                df_cat,
                on="id_string",
                how="left",
                suffixes=("", "_catalogo"),
            )

    return filtrado.reset_index(drop=True)