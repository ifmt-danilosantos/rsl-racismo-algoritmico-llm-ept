"""Gera a decisão inicial de triagem (Família 02) por critérios objetivos."""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pandas as pd

from base import (
    ARQUIVO_IDENTIFICACAO_UNICA_PADRAO,
    ARQUIVO_TRIAGEM_DECISAO_PADRAO,
    CONFIG,
    DIRETORIO_RAIZ,
    PADROES_RESUMOS_GENERICOS,
    PASTA_DADOS,
    PASTA_LOGS,
    SENTINELAS_NULAS,
    CodigoRetorno,
    ConfigGlobal,
    ProtocoloAtivo,
    ProtocoloError,
    ResultadoEtapa,
    executar_cli_etapa,
    limpar_texto_bibliografico,
    normalizar_ano,
    obter_esquema_datapackage,
    obter_logger,
    registrar_separador_etapa,
    resolver_protocolo_ativo,
    resolver_recurso_datapackage,
    salvar_csv_atomico,
    salvar_texto_atomico,
)

COLUNAS_SAIDA_02: tuple[str, ...] = (
    "id_ref",
    "titulo",
    "status_triagem",
    "codigo_criterio",
    "motivo_triagem",
    "observacao",
)
_SENTINELAS_NORM: frozenset[str] = frozenset(
    str(item).strip().lower() for item in SENTINELAS_NULAS
)
_SENTINELAS_FALLBACK: frozenset[str] = frozenset(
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
        "<na>",
        "nat",
        "undefined",
    }
)


@dataclass(frozen=True)
class ParametrosTriagem02:
    """Parâmetros objetivos de pré-triagem da Família 02."""

    ano_minimo: int = 2000
    ano_maximo: int = 2026
    codigo_pendente: str = "N/A"
    codigo_fora_janela: str = "CE01"
    codigo_duplicado: str = "CE02"

    @classmethod
    def a_partir_config(cls, config: ConfigGlobal) -> ParametrosTriagem02:
        """Carrega parâmetros de configuração com fallbacks seguros."""
        return cls(
            ano_minimo=config.get_int("ANO_MINIMO_RSL", 2000),
            ano_maximo=config.get_int("ANO_MAXIMO_RSL", 2026),
            codigo_pendente=config.get_str("TRIAGEM_CODIGO_PENDENTE", "N/A").strip().upper(),
            codigo_fora_janela=config.get_str("TRIAGEM_CODIGO_ANO", "CE01").strip().upper(),
            codigo_duplicado=config.get_str("TRIAGEM_CODIGO_DUPLICADO", "CE02").strip().upper(),
        )


def _resolver_caminho(valor: str | Path | None, padrao: Path) -> Path:
    """Resolve caminho relativo a DIRETORIO_RAIZ sem capturar globais."""
    if valor is None:
        return padrao
    caminho = Path(valor)
    return caminho if caminho.is_absolute() else DIRETORIO_RAIZ / caminho


def _esta_vazio(valor: Any) -> bool:
    """Verifica se um valor é nulo ou sentinela textual."""
    if valor is None or (isinstance(valor, float) and pd.isna(valor)):
        return True
    texto = limpar_texto_bibliografico(str(valor)).strip().lower()
    return texto in _SENTINELAS_NORM or texto in _SENTINELAS_FALLBACK


def _carregar_codigos_validos(caminho_criterios: Path) -> set[str]:
    """Carrega códigos de critérios válidos para evitar violação de FK."""
    if not caminho_criterios.exists():
        return {"N/A"}
    df_crit = pd.read_csv(caminho_criterios, encoding="utf-8", dtype=str).fillna("")
    if "codigo_criterio" not in df_crit.columns:
        return {"N/A"}
    codigos = {
        c.strip().upper() for c in df_crit["codigo_criterio"].astype(str) if c.strip()
    }
    codigos.add("N/A")
    return codigos


def _carregar_ids_duplicados_log(caminho_log_dedup: Path) -> set[str]:
    """Lê IDs duplicados do log da Família 01, se existir."""
    if not caminho_log_dedup.exists():
        return set()
    df_log = pd.read_csv(caminho_log_dedup, encoding="utf-8", dtype=str).fillna("")
    if "id_ref_duplicado" not in df_log.columns:
        return set()
    return {
        v.strip().upper() for v in df_log["id_ref_duplicado"].astype(str) if v.strip()
    }


def _carregar_escopo_revisao(
    config: ConfigGlobal,
    pasta_dados: Path = PASTA_DADOS,
) -> ProtocoloAtivo | dict[str, Any]:
    """Carrega o protocolo ativo respeitando ID explícito em config, se houver."""
    id_explicito = None
    if hasattr(config, "get"):
        valor = str(config.get("ID_REVISAO", "") or "").strip()
        id_explicito = valor or None

    return resolver_protocolo_ativo(
        pasta_dados,
        id_revisao_explicito=id_explicito,
    )


def _extrair_id_revisao(protocolo: ProtocoloAtivo | dict[str, Any] | None) -> str:
    """Extrai ``id_revisao`` de um objeto ``ProtocoloAtivo`` ou mapeamento."""
    if protocolo is None:
        return ""
    if isinstance(protocolo, dict):
        return str(protocolo.get("id_revisao", "")).strip()
    return str(getattr(protocolo, "id_revisao", "") or "").strip()


def _avaliar_registro(
    row: pd.Series,
    ids_duplicados: set[str],
    codigos_validos: set[str],
    params: ParametrosTriagem02,
) -> dict[str, str]:
    """Aplica regras objetivas e reversíveis a um registro de 01_identificacao_unica."""
    id_ref = str(row.get("id_ref", "")).strip().upper()
    titulo = limpar_texto_bibliografico(str(row.get("titulo", ""))).strip()
    ano_norm = normalizar_ano(row.get("ano", ""))
    resumo_bruto = row.get("resumo", "")
    resumo_vazio = _esta_vazio(resumo_bruto)
    resumo = "" if resumo_vazio else limpar_texto_bibliografico(str(resumo_bruto)).strip()

    status = "Pendente"
    codigo = params.codigo_pendente
    motivo = "Aguarda supervisão humana (título/resumo)"
    observacao = "auto_triagem=pendente_revisao_humana"

    if id_ref in ids_duplicados:
        status = "Duplicado"
        codigo = params.codigo_duplicado
        motivo = "Registro consta em 01_deduplicacao_log.csv"
        observacao = "auto_triagem=log_deduplicacao"
    elif ano_norm.isdigit():
        ano_int = int(ano_norm)
        if ano_int < params.ano_minimo or ano_int > params.ano_maximo:
            status = "Excluído"
            codigo = params.codigo_fora_janela
            motivo = f"Ano fora da janela ({params.ano_minimo}-{params.ano_maximo})"
            observacao = f"auto_triagem=ano:{ano_norm}"
        elif resumo_vazio:
            observacao = "auto_triagem=sem_resumo;requer_revisao"
    elif resumo_vazio:
        observacao = "auto_triagem=sem_resumo;requer_revisao"

    if status == "Pendente" and resumo:
        resumo_lower = resumo.lower()
        if any(padrao in resumo_lower for padrao in PADROES_RESUMOS_GENERICOS):
            observacao = "auto_triagem=resumo_generico;prioridade_humana"

    if codigo not in codigos_validos:
        codigo = "N/A"

    return {
        "id_ref": id_ref,
        "titulo": titulo,
        "status_triagem": status,
        "codigo_criterio": codigo,
        "motivo_triagem": motivo,
        "observacao": observacao,
    }


def _gerar_relatorio_md(
    df_triagem: pd.DataFrame,
    caminho_entrada: Path,
    caminho_saida: Path,
) -> str:
    """Monta resumo executável de auditoria da pré-triagem."""
    contagens = df_triagem["status_triagem"].value_counts().to_dict()
    linhas = [
        "# Relatório de Pré-Triagem — Família 02",
        "",
        f"- **Entrada:** `{caminho_entrada}`",
        f"- **Saída:** `{caminho_saida}`",
        f"- **Total avaliado:** {len(df_triagem)}",
        "",
        "| Status | Quantidade |",
        "| :--- | ---: |",
    ]
    for status in ("Pendente", "Excluído", "Duplicado", "Aprovado"):
        linhas.append(f"| {status} | {contagens.get(status, 0)} |")
    linhas.append("")
    return "\n".join(linhas)


def executar(
    config: ConfigGlobal | None = None,
    dry_run: bool = False,
    *,
    entrada: str | Path | None = None,
    saida: str | Path | None = None,
    criterios: str | Path | None = None,
    log_dedup: str | Path | None = None,
    relatorio_md: str | Path | None = None,
) -> ResultadoEtapa:
    """Executa a pré-triagem objetiva da Família 02 seguindo EtapaPipeline."""
    cfg = config or CONFIG
    logger = obter_logger("triar_familia_02", familia="02")
    registrar_separador_etapa(logger, "Família 02 — Pré-Triagem Objetiva", dry_run)

    resultado = ResultadoEtapa(
        etapa="triar_familia_02",
        familia="02",
        codigo_retorno=CodigoRetorno.SUCESSO,
        mensagem="Pré-triagem concluída.",
        dry_run=dry_run,
    )

    caminho_entrada = _resolver_caminho(
        entrada,
        resolver_recurso_datapackage(
            "01_identificacao_unica",
            fallback=ARQUIVO_IDENTIFICACAO_UNICA_PADRAO,
        ),
    )
    caminho_saida = _resolver_caminho(
        saida,
        resolver_recurso_datapackage(
            "02_triagem_decisao",
            fallback=ARQUIVO_TRIAGEM_DECISAO_PADRAO,
        ),
    )

    pasta_base_dados = caminho_entrada.parent if entrada is not None else PASTA_DADOS
    caminho_criterios = _resolver_caminho(
        criterios, pasta_base_dados / "00_criterios_inclusao_exclusao.csv"
    )
    caminho_log_dedup = _resolver_caminho(
        log_dedup, PASTA_LOGS / "01_deduplicacao_log.csv"
    )
    caminho_relatorio = _resolver_caminho(
        relatorio_md, PASTA_LOGS / "relatorio_triagem_02.md"
    )

    try:
        protocolo = _carregar_escopo_revisao(cfg, pasta_base_dados)
        id_revisao = _extrair_id_revisao(protocolo)
        if id_revisao:
            resultado.registrar_metrica("id_revisao_ativo", id_revisao)
    except (ProtocoloError, FileNotFoundError) as exc:
        resultado.registrar_erro(f"Governança de protocolo inválida: {exc}")
        resultado.codigo_retorno = CodigoRetorno.ERRO_BLOQUEANTE
        resultado.mensagem = "Pré-triagem bloqueada por falha de protocolo."
        return resultado

    if not caminho_entrada.exists():
        resultado.registrar_erro(f"Entrada ausente: {caminho_entrada}")
        resultado.codigo_retorno = CodigoRetorno.ERRO_BLOQUEANTE
        resultado.mensagem = "Pré-triagem abortada: entrada ausente."
        return resultado

    df_entrada = pd.read_csv(caminho_entrada, encoding="utf-8", dtype=str).fillna("")
    if "id_ref" not in df_entrada.columns:
        resultado.registrar_erro("Coluna obrigatória 'id_ref' ausente na entrada.")
        resultado.codigo_retorno = CodigoRetorno.ERRO_BLOQUEANTE
        resultado.mensagem = "Pré-triagem abortada: coluna id_ref ausente."
        return resultado

    params = ParametrosTriagem02.a_partir_config(cfg)
    codigos_validos = _carregar_codigos_validos(caminho_criterios)
    ids_duplicados = _carregar_ids_duplicados_log(caminho_log_dedup)

    registros = [
        _avaliar_registro(row, ids_duplicados, codigos_validos, params)
        for _, row in df_entrada.iterrows()
    ]
    df_saida = pd.DataFrame(registros, columns=list(COLUNAS_SAIDA_02))

    schema_dp = obter_esquema_datapackage("02_triagem_decisao")
    if schema_dp:
        cols_ordenadas = [c for c in schema_dp if c in df_saida.columns]
        df_saida = df_saida[cols_ordenadas]

    for status, qtd in df_saida["status_triagem"].value_counts().items():
        resultado.registrar_metrica(f"status_{status.lower()}", int(qtd))
    resultado.registrar_metrica("total_registros", int(len(df_saida)))

    if dry_run:
        logger.info("Dry-run ativo: nenhum arquivo gravado para Família 02.")
        return resultado

    salvar_csv_atomico(df_saida, caminho_saida, criar_backup=True)
    relatorio = _gerar_relatorio_md(df_saida, caminho_entrada, caminho_saida)
    salvar_texto_atomico(relatorio, caminho_relatorio)

    resultado.registrar_artefato(caminho_saida)
    resultado.registrar_artefato(caminho_relatorio)
    return resultado


def main() -> None:
    """Entrada CLI compatível com o protocolo do pipeline."""
    parser = argparse.ArgumentParser(description="Pré-triagem da Família 02.")
    parser.add_argument("--entrada", type=str, default=None)
    parser.add_argument("--saida", type=str, default=None)
    parser.add_argument("--criterios", type=str, default=None)
    parser.add_argument("--log-dedup", type=str, default=None)
    parser.add_argument("--relatorio-md", type=str, default=None)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()

    executar_cli_etapa(
        lambda cfg, dry: executar(
            cfg,
            dry,
            entrada=args.entrada,
            saida=args.saida,
            criterios=args.criterios,
            log_dedup=args.log_dedup,
            relatorio_md=args.relatorio_md,
        ),
        etapa="triar_familia_02",
        familia="02",
        dry_run=args.dry_run,
        emitir_json=args.json,
    )


if __name__ == "__main__":
    main()
