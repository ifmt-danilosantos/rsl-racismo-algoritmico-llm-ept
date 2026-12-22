"""Triagem de obras por critérios governados da Família 02 da RSL."""

from __future__ import annotations

import argparse
import uuid
from collections.abc import Iterable
from pathlib import Path
from typing import Any

import pandas as pd

from base import (
    ARQUIVO_IDENTIFICACAO_UNICA_PADRAO,
    CONFIG,
    DIRETORIO_RAIZ,
    PASTA_DADOS,
    PASTA_LOGS,
    CodigoRetorno,
    ConfigGlobal,
    ResultadoEtapa,
    executar_cli_etapa,
    limpar_texto_bibliografico,
    obter_logger,
    registrar_separador_etapa,
    resolver_recurso_datapackage,
    salvar_csv_atomico,
    salvar_texto_atomico,
)
from familia_02.catalogo import CatalogoCriterios, criar_catalogo_padrao
from familia_02.constantes import (
    COLUNAS_TRIAGEM_PREVIA,
    AcaoAvaliacao,
    ContextoAvaliacao,
    CriterioProtocolo,
    FaseExecucao,
    OrigemDecisao,
    RegistroDecisaoPrevia,
    ResultadoAvaliacao,
    StatusTriagem,
)
from familia_02.governanca import (
    ContextoGovernanca02,
    ErroGovernanca,
    resolver_governanca_familia_02,
)
from familia_02.regras_padrao import registrar_regras_padrao

COLUNAS_02: list[str] = list(COLUNAS_TRIAGEM_PREVIA)
RELATORIO_PADRAO: Path = PASTA_LOGS / "relatorio_triagem_criterios_02.md"


def _resolver_caminho(valor: str | Path | None, padrao: Path) -> Path:
    """Resolve caminho relativo a ``DIRETORIO_RAIZ`` em tempo de execução."""
    if valor is None:
        return padrao
    caminho = Path(valor)
    return caminho if caminho.is_absolute() else DIRETORIO_RAIZ / caminho


def _normalizar_obra(row: pd.Series) -> dict[str, str]:
    """Converte linha do DataFrame em dicionário textual higienizado."""
    obra: dict[str, str] = {}
    for chave, valor in row.items():
        col = str(chave).strip().lower()
        if valor is None or (isinstance(valor, float) and pd.isna(valor)):
            obra[col] = ""
        else:
            texto = str(valor).strip()
            obra[col] = "" if texto.lower() in {"nan", "none", "null"} else texto

    id_ref = obra.get("id_ref", "").upper()
    obra["id_ref"] = id_ref
    obra["titulo"] = limpar_texto_bibliografico(obra.get("titulo", ""))
    return obra


def _avaliar_fase(
    obra: dict[str, str],
    criterios: Iterable[CriterioProtocolo],
    catalogo: CatalogoCriterios,
    ctx_governanca: ContextoGovernanca02,
    exec_id: str,
    colunas_disponiveis: frozenset[str],
) -> ResultadoAvaliacao | None:
    """Executa avaliadores elegíveis de uma fase até o primeiro desfecho aplicável."""
    for criterio in criterios:
        entrada = catalogo.obter(criterio.codigo_criterio)
        if entrada is None or not entrada.habilitado:
            continue

        ctx_avaliacao = ContextoAvaliacao(
            exec_id=exec_id,
            politica=ctx_governanca.politica,
            criterio=criterio,
            parametros=dict(criterio.parametros),
            apoios={
                "ids_duplicados": ctx_governanca.apoios.ids_duplicados,
                "ids_canonicos": ctx_governanca.apoios.ids_canonicos,
            },
            colunas_disponiveis=colunas_disponiveis,
        )
        resultado = entrada.avaliador(obra, ctx_avaliacao)
        if resultado.aplicou and resultado.acao != AcaoAvaliacao.IGNORAR:
            return resultado
    return None


def _registro_de_preservado(
    preservado: RegistroDecisaoPrevia,
    titulo_atual: str,
) -> RegistroDecisaoPrevia:
    """Mantém decisão humana/sugestão preservando rastreabilidade de origem."""
    return RegistroDecisaoPrevia(
        id_ref=preservado.id_ref,
        titulo=titulo_atual or preservado.titulo,
        status_triagem=preservado.status_triagem,
        codigo_criterio=preservado.codigo_criterio,
        motivo_triagem=preservado.motivo_triagem,
        observacao=preservado.observacao or f"Preservado ({preservado.origem.value}).",
        origem=preservado.origem,
    )


def _registro_de_resultado(
    obra: dict[str, str],
    resultado: ResultadoAvaliacao,
) -> RegistroDecisaoPrevia:
    """Converte ``ResultadoAvaliacao`` em linha canônica de pré-triagem."""
    if resultado.acao == AcaoAvaliacao.EXCLUIR:
        status = resultado.status_sugerido or StatusTriagem.EXCLUIDO
    elif resultado.acao == AcaoAvaliacao.APROVAR:
        status = resultado.status_sugerido or StatusTriagem.APROVADO
    else:
        status = StatusTriagem.EM_ANALISE

    return RegistroDecisaoPrevia(
        id_ref=obra["id_ref"],
        titulo=obra.get("titulo", ""),
        status_triagem=status,
        codigo_criterio=resultado.codigo_criterio,
        motivo_triagem=resultado.motivo_triagem,
        observacao=resultado.observacao,
        origem=OrigemDecisao.AUTOMATICA,
    )


def _registro_pendente(obra: dict[str, str]) -> RegistroDecisaoPrevia:
    """Cria registro pendente para revisão humana quando nenhuma regra aplica."""
    return RegistroDecisaoPrevia(
        id_ref=obra["id_ref"],
        titulo=obra.get("titulo", ""),
        status_triagem=StatusTriagem.PENDENTE,
        codigo_criterio="N/A",
        motivo_triagem="Sem regra automática aplicável; encaminhado para triagem.",
        observacao="Fila padrão Família 02.",
        origem=OrigemDecisao.SEM_ORIGEM,
    )


def triar_obras(
    df_obras: pd.DataFrame,
    ctx_governanca: ContextoGovernanca02,
    catalogo: CatalogoCriterios,
    *,
    exec_id: str | None = None,
) -> tuple[pd.DataFrame, dict[str, int]]:
    """Aplica critérios ativos da Família 02 ao DataFrame de obras canônicas.

    Args:
        df_obras: DataFrame da Família 01 (``01_identificacao_unica.csv``).
        ctx_governanca: Contexto resolvido de política, plano e apoios.
        catalogo: Catálogo contendo avaliadores nativos e/ou plugins.
        exec_id: Identificador de execução para rastreabilidade.

    Returns:
        Tupla ``(df_saida, contagens)`` com as 6 colunas canônicas e métricas.
    """
    exec_token = exec_id or uuid.uuid4().hex[:12]
    colunas_disponiveis = frozenset(str(c).strip().lower() for c in df_obras.columns)
    preservados = ctx_governanca.apoios.preservados_humanos
    plano = ctx_governanca.plano

    criterios_exclusao = plano.elegiveis_por_fase.get(FaseExecucao.EXCLUSAO, ())
    criterios_inclusao = plano.elegiveis_por_fase.get(FaseExecucao.INCLUSAO, ())

    contagens: dict[str, int] = {
        "total_obras": 0,
        "preservados_humanos": 0,
        "auto_excluidos": 0,
        "auto_aprovados": 0,
        "fila_humana": 0,
        "pendentes": 0,
    }
    registros_saida: list[dict[str, str]] = []

    for _, row in df_obras.iterrows():
        obra = _normalizar_obra(row)
        id_ref = obra["id_ref"]
        if not id_ref:
            continue

        contagens["total_obras"] += 1

        if id_ref in preservados:
            registro = _registro_de_preservado(preservados[id_ref], obra["titulo"])
            contagens["preservados_humanos"] += 1
            registros_saida.append(registro.to_dict())
            continue

        resultado = _avaliar_fase(
            obra,
            criterios_exclusao,
            catalogo,
            ctx_governanca,
            exec_token,
            colunas_disponiveis,
        )
        if resultado is None:
            resultado = _avaliar_fase(
                obra,
                criterios_inclusao,
                catalogo,
                ctx_governanca,
                exec_token,
                colunas_disponiveis,
            )

        if resultado is None:
            registro = _registro_pendente(obra)
            contagens["pendentes"] += 1
        else:
            registro = _registro_de_resultado(obra, resultado)
            if registro.status_triagem in (
                StatusTriagem.EXCLUIDO,
                StatusTriagem.DUPLICADO,
            ):
                contagens["auto_excluidos"] += 1
            elif registro.status_triagem == StatusTriagem.APROVADO:
                contagens["auto_aprovados"] += 1
            else:
                contagens["fila_humana"] += 1

        registros_saida.append(registro.to_dict())

    df_saida = pd.DataFrame(registros_saida, columns=COLUNAS_02)
    return df_saida, contagens


def _gerar_relatorio_md(
    ctx_governanca: ContextoGovernanca02,
    contagens: dict[str, int],
    caminho_entrada: Path,
    caminho_saida: Path,
) -> str:
    """Monta relatório Markdown de auditoria da triagem por critérios."""
    politica = ctx_governanca.politica
    apoios = ctx_governanca.apoios
    linhas = [
        "# Relatório de Triagem por Critérios — Família 02",
        "",
        f"- **Revisão:** `{politica.id_revisao}`",
        f"- **Entrada:** `{caminho_entrada}`",
        f"- **Saída:** `{caminho_saida}`",
        f"- **Total avaliado:** {contagens.get('total_obras', 0)}",
        f"- **Preservados (humano/sugestão):** {contagens.get('preservados_humanos', 0)}",
        f"- **Auto-excluídos / duplicados:** {contagens.get('auto_excluidos', 0)}",
        f"- **Auto-aprovados:** {contagens.get('auto_aprovados', 0)}",
        f"- **Encaminhados à fila humana:** {contagens.get('fila_humana', 0)}",
        f"- **Pendentes:** {contagens.get('pendentes', 0)}",
        f"- **Órfãs removidas do log:** {len(apoios.orfas_removidas_log)}",
        "",
    ]
    if apoios.alertas:
        linhas.append("## Alertas de Governança")
        linhas.extend(f"- {alerta}" for alerta in apoios.alertas)
        linhas.append("")
    return "\n".join(linhas)


def executar(
    config: ConfigGlobal | None = None,
    dry_run: bool = False,
    *,
    entrada: str | Path | None = None,
    saida: str | Path | None = None,
    pasta_dados: Path | None = None,
    id_revisao: str | None = None,
    relatorio_md: str | Path | None = None,
    criar_backup: bool = True,
    catalogo: CatalogoCriterios | None = None,
) -> ResultadoEtapa:
    """Executa a triagem por critérios da Família 02 seguindo ``EtapaPipeline``."""
    cfg = config or CONFIG
    logger = obter_logger("triar_obras_criterios", familia="02")
    registrar_separador_etapa(logger, "Família 02 — Triagem por Critérios", dry_run=dry_run)

    resultado = ResultadoEtapa(
        etapa="triar_obras_criterios",
        familia="02",
        codigo_retorno=CodigoRetorno.SUCESSO,
        mensagem="Triagem por critérios concluída.",
        dry_run=dry_run,
    )

    dados_dir = _resolver_caminho(pasta_dados, PASTA_DADOS)
    entrada_padrao = resolver_recurso_datapackage(
        "identificacao_unica",
        fallback=ARQUIVO_IDENTIFICACAO_UNICA_PADRAO,
    )
    caminho_entrada = _resolver_caminho(entrada, entrada_padrao)
    caminho_saida = _resolver_caminho(
        saida, dados_dir / "02_triagem_decisao_previa.csv"
    )
    caminho_relatorio = _resolver_caminho(relatorio_md, RELATORIO_PADRAO)

    if not caminho_entrada.exists():
        resultado.registrar_erro(f"Base canônica não encontrada: {caminho_entrada}")
        resultado.mensagem = "Falha: base de entrada ausente."
        return resultado

    catalogo_ativo = catalogo or criar_catalogo_padrao()
    if catalogo is None:
        registrar_regras_padrao(catalogo_ativo)

    id_rev = id_revisao or cfg.get_str("ID_REVISAO_ATIVO", "") or None
    caminho_log_dedup = dados_dir / "01_deduplicacao_log.csv"
    if not caminho_log_dedup.exists():
        caminho_log_dedup = PASTA_LOGS / "01_deduplicacao_log.csv"

    try:
        ctx_governanca = resolver_governanca_familia_02(
            catalogo_ativo,
            pasta_dados=dados_dir,
            id_revisao_explicito=id_rev,
            caminho_log_dedup=caminho_log_dedup,
        )
    except (FileNotFoundError, ErroGovernanca) as exc:
        resultado.registrar_erro(f"Falha de governança: {exc}")
        resultado.mensagem = "Falha na resolução do protocolo da Família 02."
        return resultado

    df_obras = pd.read_csv(caminho_entrada, encoding="utf-8-sig", dtype=str).fillna("")
    df_saida, contagens = triar_obras(df_obras, ctx_governanca, catalogo_ativo)

    for chave, valor in contagens.items():
        resultado.registrar_metrica(chave, valor)
    for alerta in ctx_governanca.apoios.alertas:
        resultado.registrar_alerta(alerta)

    if dry_run:
        resultado.mensagem = (
            f"Dry-run concluído ({contagens['total_obras']} obra(s) avaliada(s))."
        )
        return resultado

    salvar_csv_atomico(df_saida, caminho_saida, criar_backup=criar_backup)
    resultado.registrar_artefato(caminho_saida)

    conteudo_relatorio = _gerar_relatorio_md(
        ctx_governanca, contagens, caminho_entrada, caminho_saida
    )
    salvar_texto_atomico(conteudo_relatorio, caminho_relatorio)
    resultado.registrar_artefato(caminho_relatorio)

    logger.info(
        "Triagem concluída: total=%d auto_excluidos=%d auto_aprovados=%d fila=%d",
        contagens["total_obras"],
        contagens["auto_excluidos"],
        contagens["auto_aprovados"],
        contagens["fila_humana"],
    )
    return resultado


def _construir_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Executa a triagem por critérios da Família 02."
    )
    parser.add_argument("--entrada", type=str, default=None)
    parser.add_argument("--saida", type=str, default=None)
    parser.add_argument("--pasta-dados", type=str, default=None)
    parser.add_argument("--id-revisao", type=str, default=None)
    parser.add_argument("--relatorio-md", type=str, default=None)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--json", action="store_true")
    return parser


def main() -> None:
    """Ponto de entrada CLI seguindo o contrato padrão do pipeline."""
    args = _construir_parser().parse_args()
    executar_cli_etapa(
        lambda cfg, dry: executar(
            cfg,
            dry,
            entrada=args.entrada,
            saida=args.saida,
            pasta_dados=Path(args.pasta_dados) if args.pasta_dados else None,
            id_revisao=args.id_revisao,
            relatorio_md=args.relatorio_md,
        ),
        etapa="triar_obras_criterios",
        familia="02",
        dry_run=args.dry_run,
        emitir_json=args.json,
        config=CONFIG,
    )


if __name__ == "__main__":
    main()