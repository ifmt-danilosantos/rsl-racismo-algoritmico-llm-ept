#!/usr/bin/env python3
"""Orquestrador da pipeline validada da Família 01 da RSL (protocolo PRISMA).

Executa de forma sequencial, rastreável e auditável as etapas oficiais de
normalização, deduplicação, enriquecimento, extração de resumos, verificação
de links, auditoria e análise exploratória da Família 01, protegidas por
portões de validação (*quality gates*) antes e depois do processamento.

Consome diretamente o contrato padrão ``EtapaPipeline`` (``executar(config,
dry_run) -> ResultadoEtapa``) de cada módulo e o sistema unificado de logging
(``obter_logger``), preservando métricas estruturadas, artefatos gerados e a
semântica uniforme de códigos de retorno:
    - ``0`` (`SUCESSO`): Execução concluída sem erros ou pendências.
    - ``1`` (`ERRO`): Falha bloqueante em etapa crítica ou erro de I/O.
    - ``2`` (`ALERTA_NAO_BLOQUEANTE`): Concluído com pendências/avisos
      documentados nos relatórios de auditoria.

Fluxo padrão de execução:
    1. ``validar_dados.py`` (`familia="01"`) — Portão de entrada
    2. ``normalizar_csv.py`` (`familia="01"`) — Padronização estrutural e UTF-8
    3. ``deduplicar_identificacao.py`` — Deduplicação intra e inter-bases
    4. ``enriquecer_metadados.py`` — Enriquecimento via OpenAlex/Crossref/etc.
    5. ``extrair_resumos_palavras_chave.py`` — Extração de abstracts e keywords
    6. ``verificar_links.py`` — Auditoria HTTP/DOI concorrente
    7. ``auditar_falsos_positivos.py`` — Auditoria semântica e de colisões
    8. ``deduplicar_corpus.py`` — Verificação residual de duplicatas
    9. ``analisar_identificacao.py`` — Geração de métricas e gráficos PRISMA
    10. ``validar_dados.py`` (`familia="01"`, `pos_enriquecimento=True`) — Portão final

Saídas:
    - Artefatos gerados por cada etapa em ``dados/`` e ``logs/`` (omitidos em ``--dry-run``).
    - ``logs/relatorio_pipeline_01.md``: Resumo executivo dos tempos, códigos
      de retorno, métricas e alertas de cada etapa (omitido em ``--dry-run``).
    - ``logs/manifesto_execucao.json``: Manifesto de linhagem com hashes
      SHA-256 de entrada/saída, ambiente Python e snapshot de configuração.
    - ``logs/pipeline.log``: Registro contínuo da orquestração via logger padrão.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass, field
from datetime import datetime, timezone
import importlib
import logging
from pathlib import Path
import sys
import time
from typing import Any


SCRIPTS_DIR = Path(__file__).resolve().parent.parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))
    
from base import (
    ARQUIVO_CONFIG_GLOBAL,
    ARQUIVO_DEDUP_LOG_PADRAO,
    ARQUIVO_IDENTIFICACAO_BRUTA_PADRAO,
    ARQUIVO_IDENTIFICACAO_COMPLETA_PADRAO,
    ARQUIVO_IDENTIFICACAO_ENRIQUECIDA_PADRAO,
    ARQUIVO_IDENTIFICACAO_UNICA_PADRAO,
    ARQUIVO_MANIFESTO_PADRAO,
    CONFIG,
    PASTA_DADOS,
    PASTA_LOGS,
    CodigoRetorno,
    ConfigGlobal,
    ManifestoExecucao,
    ResultadoEtapa,
    executar_cli_etapa,
    obter_logger,
    registrar_separador_etapa,
    resolver_recurso_datapackage,
    salvar_texto_atomico,
    _salvar_versao_historico_relatorio,
)

RELATORIO_ORQUESTRADOR: Path = PASTA_LOGS / "relatorio_pipeline_01.md"


@dataclass(frozen=True)
class EspecificacaoEtapa01:
    """Define a especificação declarativa de uma etapa da Família 01.

    Attributes:
        chave: Identificador curto da etapa usado na CLI e nas métricas.
        nome: Rótulo descritivo numerado exibido nos logs e relatórios.
        modulo: Nome do módulo Python importável que expõe ``executar``.
        kwargs: Argumentos nomeados extras repassados a ``executar``.
        aceita_forcar_reconsulta: Indica se repassa ``forcar_reconsulta=True``.
        requer_rede: Indica se a etapa depende de acesso externo via rede.
        critica: Indica se falhas bloqueantes interrompem o pipeline.
    """

    chave: str
    nome: str
    modulo: str
    kwargs: dict[str, Any] = field(default_factory=dict)
    aceita_forcar_reconsulta: bool = False
    requer_rede: bool = False
    critica: bool = True

    @property
    def script(self) -> str:
        """Retorna o nome do arquivo ``.py`` correspondente ao módulo.

        Returns:
            Nome do arquivo de script no formato ``<modulo>.py``.
        """
        return f"{self.modulo}.py"


ETAPAS_FAMILIA_01: tuple[EspecificacaoEtapa01, ...] = (
    EspecificacaoEtapa01(
        chave="validar_entrada",
        nome="1. Portão de Validação Inicial",
        modulo="validar_dados",
        kwargs={"familia": "01"},
        critica=True,
    ),
    EspecificacaoEtapa01(
        chave="normalizar",
        nome="2. Normalização Estrutural CSV",
        modulo="normalizar_csv",
        kwargs={"familia": "01"},
        critica=True,
    ),
    EspecificacaoEtapa01(
        chave="deduplicar_id",
        nome="3. Deduplicação da Identificação",
        modulo="deduplicar_identificacao",
        critica=True,
    ),
    EspecificacaoEtapa01(
        chave="enriquecer",
        nome="4. Enriquecimento de Metadados via APIs",
        modulo="enriquecer_metadados",
        aceita_forcar_reconsulta=True,
        requer_rede=True,
        critica=True,
    ),
    EspecificacaoEtapa01(
        chave="extrair_resumos",
        nome="5. Extração de Resumos e Palavras-Chave",
        modulo="extrair_resumos_palavras_chave",
        aceita_forcar_reconsulta=True,
        requer_rede=True,
        critica=True,
    ),
    EspecificacaoEtapa01(
        chave="verificar_links",
        nome="6. Auditoria Concorrente de Links e DOIs",
        modulo="verificar_links",
        requer_rede=True,
        critica=False,
    ),
    EspecificacaoEtapa01(
        chave="auditar_fp",
        nome="7. Auditoria de Falsos Positivos",
        modulo="auditar_falsos_positivos",
        critica=False,
    ),
    EspecificacaoEtapa01(
        chave="deduplicar_corpus",
        nome="8. Deduplicação Residual do Corpus",
        modulo="deduplicar_corpus",
        critica=True,
    ),
    EspecificacaoEtapa01(
        chave="analisar",
        nome="9. Análise Quantitativa da Identificação",
        modulo="analisar_identificacao",
        critica=False,
    ),
    EspecificacaoEtapa01(
        chave="validar_final",
        nome="10. Portão de Validação Pós-Enriquecimento",
        modulo="validar_dados",
        kwargs={"familia": "01", "pos_enriquecimento": True},
        critica=True,
    ),
)


def _formatar_chamada(
    spec: EspecificacaoEtapa01,
    kwargs_efetivos: dict[str, Any],
    dry_run: bool,
) -> str:
    """Formata a assinatura equivalente da invocação para auditoria.

    Args:
        spec: Especificação da etapa executada.
        kwargs_efetivos: Argumentos nomeados aplicados na chamada.
        dry_run: Indica se a execução ocorre em modo simulado.

    Returns:
        Representação textual da chamada ``<modulo>.executar(...)``.
    """
    partes = [f"dry_run={dry_run}"]
    for k, v in kwargs_efetivos.items():
        partes.append(f"{k}={v!r}")
    return f"{spec.modulo}.executar({', '.join(partes)})"


def invocar_etapa_modulo(
    spec: EspecificacaoEtapa01,
    config: ConfigGlobal,
    dry_run: bool = False,
    forcar_reconsulta: bool = False,
    logger: logging.Logger | None = None,
) -> tuple[ResultadoEtapa, float, str]:
    """Importa o módulo da etapa e executa ``executar(config, dry_run)``.

    Args:
        spec: Especificação declarativa da etapa a executar.
        config: Configuração global do pipeline.
        dry_run: Se ``True``, executa sem persistir alterações finais.
        forcar_reconsulta: Se ``True``, repassa ``forcar_reconsulta=True``
            quando suportado pela etapa.
        logger: Logger opcional para registros de execução.

    Returns:
        Tupla ``(resultado_etapa, duracao_segundos, assinatura_formatada)``.
    """
    log = logger or obter_logger("executar_pipeline_01", familia="01")
    kwargs_efetivos = dict(spec.kwargs)
    if forcar_reconsulta and spec.aceita_forcar_reconsulta:
        kwargs_efetivos["forcar_reconsulta"] = True

    assinatura = _formatar_chamada(spec, kwargs_efetivos, dry_run)
    log.debug("Invocando etapa '%s' via: %s", spec.chave, assinatura)
    inicio = time.perf_counter()

    try:
        mod = importlib.import_module(spec.modulo)
        fn_executar = getattr(mod, "executar", None)
        if not callable(fn_executar):
            res_erro = ResultadoEtapa(
                etapa=spec.modulo,
                familia="01",
                dry_run=dry_run,
            )
            msg = (
                f"Módulo `{spec.modulo}` não expõe a função padrão "
                "`executar(config, dry_run)`."
            )
            res_erro.registrar_erro(msg)
            res_erro.mensagem = (
                f"Contrato EtapaPipeline ausente em `{spec.script}`."
            )
            log.error("%s", msg)
            return res_erro, time.perf_counter() - inicio, assinatura

        res = fn_executar(config=config, dry_run=dry_run, **kwargs_efetivos)
        if not isinstance(res, ResultadoEtapa):
            res_erro = ResultadoEtapa(
                etapa=spec.modulo,
                familia="01",
                dry_run=dry_run,
            )
            msg = (
                f"`{spec.modulo}.executar()` retornou `{type(res).__name__}` "
                "em vez de `ResultadoEtapa`."
            )
            res_erro.registrar_erro(msg)
            res_erro.mensagem = (
                "Tipo de retorno inválido no contrato EtapaPipeline."
            )
            log.error("%s", msg)
            return res_erro, time.perf_counter() - inicio, assinatura

        return res, time.perf_counter() - inicio, assinatura

    except Exception as exc:
        res_exc = ResultadoEtapa(
            etapa=spec.modulo,
            familia="01",
            dry_run=dry_run,
        )
        msg = f"Exceção não tratada em `{spec.script}`: {type(exc).__name__}: {exc}"
        res_exc.registrar_erro(msg)
        res_exc.mensagem = f"Falha interna ao executar `{spec.script}`."
        log.exception("Exceção não tratada durante '%s'.", spec.script)
        return res_exc, time.perf_counter() - inicio, assinatura


def gerar_relatorio_orquestracao(
    linhas_etapas: list[dict[str, str]],
    detalhes_alertas: list[str],
    tempo_total_s: float,
    status_geral: str,
    execucao_id: str | None = None,
    caminho_relatorio: Path = RELATORIO_ORQUESTRADOR,
) -> None:
    """Grava relatório consolidado da execução em ``logs/relatorio_pipeline_01.md``.

    Args:
        linhas_etapas: Registros formatados de cada etapa para a tabela resumo.
        detalhes_alertas: Lista de avisos não-bloqueantes acumulados.
        tempo_total_s: Tempo total decorrido da orquestração em segundos.
        status_geral: Situação final consolidada da execução.
        execucao_id: Identificador opcional da execução no manifesto.
        caminho_relatorio: Caminho do arquivo Markdown de saída.
    """
    agora = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    linhas = [
        "# Relatório de Execução da Pipeline — Família 01 (RSL PRISMA)",
        "",
        f"- **Data/Hora da Execução:** `{agora}`",
    ]
    if execucao_id:
        linhas.append(f"- **ID da Execução (Manifesto):** `{execucao_id}`")
    linhas.extend(
        [
            f"- **Status Geral:** **{status_geral}**",
            f"- **Tempo Total:** `{tempo_total_s:.2f}s`",
            "",
            "## 1. Resumo das Etapas Executadas",
            "",
            "| Etapa | Script | Status | Cód. | Duração | Síntese / Métricas |",
            "| :--- | :--- | :---: | :---: | :---: | :--- |",
        ]
    )

    for r in linhas_etapas:
        resumo_limpo = r["resumo"].replace("|", "\\|")
        linhas.append(
            f"| {r['nome']} | `{r['script']}` | {r['status']} | "
            f"`{r['codigo']}` | `{r['duracao']}` | {resumo_limpo} |"
        )

    if detalhes_alertas:
        linhas.extend(
            [
                "",
                "## 2. Alertas e Pendências Registrados (Código 2)",
                "",
            ]
        )
        for alerta in detalhes_alertas:
            linhas.append(f"- {alerta}")

    conteudo = "\n".join(linhas) + "\n"
    salvar_texto_atomico(conteudo, caminho_relatorio)
    _salvar_versao_historico_relatorio(
        conteudo=conteudo,
        caminho_relatorio=caminho_relatorio,
        execucao_id=execucao_id,
    )


def executar(
    config: ConfigGlobal = CONFIG,
    dry_run: bool = False,
    *,
    inicio_etapa: str | None = None,
    pular: list[str] | tuple[str, ...] | None = None,
    offline: bool = False,
    forcar_reconsulta: bool = False,
    silencioso: bool = False,
    caminho_relatorio_override: Path | None = None,
    caminho_manifesto_override: Path | None = None,
    diretorio_raiz_override: Path | None = None,
) -> ResultadoEtapa:
    """Executa a pipeline da Família 01 implementando ``EtapaPipeline``.

    Args:
        config: Configuração global do pipeline.
        dry_run: Se ``True``, executa em modo simulado sem gravar relatório,
            manifesto ou artefatos finais.
        inicio_etapa: Chave da etapa inicial a partir da qual o fluxo roda.
        pular: Sequência de chaves de etapas a serem ignoradas.
        offline: Se ``True``, ignora etapas marcadas com ``requer_rede=True``.
        forcar_reconsulta: Se ``True``, repassa ``forcar_reconsulta=True``
            às etapas compatíveis.
        silencioso: Se ``True``, eleva o nível de log no console para ``ERROR``.
        caminho_relatorio_override: Caminho alternativo para o relatório Markdown.
        caminho_manifesto_override: Caminho alternativo para o manifesto JSON.
        diretorio_raiz_override: Diretório raiz alternativo para resolver
            recursos, dados, logs e ``datapackage.json``.

    Returns:
        Instância de ``ResultadoEtapa`` com código de retorno, métricas,
        alertas, erros e artefatos consolidados da Família 01.
    """
    nivel_console = logging.ERROR if silencioso else logging.INFO
    logger = obter_logger(
        "executar_pipeline_01",
        familia="01",
        nivel_console=nivel_console,
    )

    resultado_global = ResultadoEtapa(
        etapa="executar_pipeline_01",
        familia="01",
        dry_run=dry_run,
    )

    dp_override = (
        (diretorio_raiz_override / "datapackage.json")
        if diretorio_raiz_override is not None
        else None
    )
    pasta_dados_efetiva = (
        (diretorio_raiz_override / "dados")
        if diretorio_raiz_override is not None
        else PASTA_DADOS
    )
    arq_config_efetivo = (
        (pasta_dados_efetiva / ARQUIVO_CONFIG_GLOBAL.name)
        if diretorio_raiz_override is not None
        else ARQUIVO_CONFIG_GLOBAL
    )
    arq_dedup_log_efetivo = (
        (diretorio_raiz_override / "logs" / ARQUIVO_DEDUP_LOG_PADRAO.name)
        if diretorio_raiz_override is not None
        else ARQUIVO_DEDUP_LOG_PADRAO
    )

    arq_ident_bruta = resolver_recurso_datapackage(
        "01_identificacao_bruta",
        pasta_dados_efetiva / ARQUIVO_IDENTIFICACAO_BRUTA_PADRAO.name,
        datapackage_path=dp_override,
        diretorio_raiz=diretorio_raiz_override,
    )

    arq_relatorio = caminho_relatorio_override or RELATORIO_ORQUESTRADOR
    arq_manifesto = caminho_manifesto_override or ARQUIVO_MANIFESTO_PADRAO

    chaves_disponiveis = [e.chave for e in ETAPAS_FAMILIA_01]
    chave_inicial = inicio_etapa or chaves_disponiveis[0]
    if chave_inicial not in chaves_disponiveis:
        msg_invalida = (
            f"Chave de início inválida: `{chave_inicial}`. "
            f"Opções válidas: {', '.join(chaves_disponiveis)}."
        )
        resultado_global.registrar_erro(msg_invalida)
        resultado_global.mensagem = (
            "Orquestração abortada: etapa inicial inválida."
        )
        logger.error("%s", msg_invalida)
        return resultado_global

    idx_inicio = chaves_disponiveis.index(chave_inicial)
    etapas_selecionadas = ETAPAS_FAMILIA_01[idx_inicio:]
    etapas_puladas = set(pular or ())

    registrar_separador_etapa(
        logger,
        "Orquestração da Pipeline — Família 01 (RSL PRISMA)",
        dry_run=dry_run,
    )
    logger.info(
        "Parâmetros de execução: inicio_etapa='%s', etapas_selecionadas=%d, "
        "pular=%s, offline=%s, forcar_reconsulta=%s",
        chave_inicial,
        len(etapas_selecionadas),
        sorted(etapas_puladas) if etapas_puladas else "[]",
        offline,
        forcar_reconsulta,
    )

    manifesto: ManifestoExecucao | None = None
    if not dry_run:
        manifesto = ManifestoExecucao(
            familia="01",
            orquestrador="scripts/executar_pipeline_01.py",
            argumentos_cli={
                "inicio_etapa": chave_inicial,
                "pular": sorted(etapas_puladas),
                "offline": offline,
                "forcar_reconsulta": forcar_reconsulta,
                "dry_run": dry_run,
            },
            caminho_manifesto=arq_manifesto,
        )
        manifesto.registrar_entradas(
            [
                arq_config_efetivo,
                pasta_dados_efetiva / "00_base_busca.csv",
                pasta_dados_efetiva / "00_string_busca.csv",
                pasta_dados_efetiva / "00_criterios_inclusao_exclusao.csv",
                arq_ident_bruta,
            ]
        )
        logger.debug(
            "Manifesto de execução inicializado: id='%s'.",
            manifesto.execucao_id,
        )

    linhas_relatorio: list[dict[str, str]] = []
    artefatos_acumulados: list[Path] = []
    etapas_concluidas = 0
    etapas_com_alerta = 0
    etapas_puladas_qtd = 0
    falha_bloqueante = False

    inicio_global = time.perf_counter()

    for spec in etapas_selecionadas:
        if spec.chave in etapas_puladas or (offline and spec.requer_rede):
            motivo = (
                "Pulado (--offline)"
                if (offline and spec.requer_rede)
                else "Pulado (--pular)"
            )
            etapas_puladas_qtd += 1
            logger.info("[SKIP] %s (%s) -> %s", spec.nome, spec.script, motivo)

            linhas_relatorio.append(
                {
                    "nome": spec.nome,
                    "script": spec.script,
                    "status": f"⏭️ {motivo}",
                    "codigo": "0",
                    "duracao": "0.00s",
                    "resumo": motivo,
                }
            )
            if manifesto is not None:
                manifesto.registrar_etapa(
                    chave=spec.chave,
                    nome=spec.nome,
                    status="PULADA",
                    codigo_retorno=0,
                    duracao_segundos=0.0,
                )
            continue

        registrar_separador_etapa(
            logger,
            f"{spec.nome} ({spec.script})",
            dry_run=dry_run,
        )

        res_etapa, duracao, _ = invocar_etapa_modulo(
            spec=spec,
            config=config,
            dry_run=dry_run,
            forcar_reconsulta=forcar_reconsulta,
            logger=logger,
        )
        cod = int(res_etapa.codigo_retorno)

        for k_met, v_met in res_etapa.metricas.items():
            resultado_global.registrar_metrica(f"{spec.chave}.{k_met}", v_met)

        for aviso in res_etapa.avisos:
            resultado_global.registrar_alerta(f"[{spec.chave}] {aviso}")

        artefatos_vistos = {p.resolve() for p in artefatos_acumulados}
        for art in res_etapa.artefatos:
            p_art = Path(art)
            if p_art.resolve() not in artefatos_vistos:
                artefatos_acumulados.append(p_art)
                artefatos_vistos.add(p_art.resolve())

        if cod == int(CodigoRetorno.SUCESSO):
            etapas_concluidas += 1
            status_item = "🔍 Dry-Run OK" if dry_run else "✅ OK"
            status_manifesto = "DRY_RUN" if dry_run else "CONCLUIDA"
            logger.info(
                "Etapa '%s' concluída (%s) em %.2fs | %s",
                spec.chave,
                status_manifesto,
                duracao,
                res_etapa.mensagem or "OK",
            )
        elif cod == int(CodigoRetorno.ALERTA_NAO_BLOQUEANTE):
            etapas_concluidas += 1
            etapas_com_alerta += 1
            status_item = "⚠️ Alerta (Cód. 2)"
            status_manifesto = "CONCLUIDA_COM_ALERTA"
            logger.warning(
                "Etapa '%s' concluída com alerta (código 2) em %.2fs | %s",
                spec.chave,
                duracao,
                res_etapa.mensagem or "Pendências registradas.",
            )
        elif spec.critica:
            status_item = "❌ Falha Crítica"
            status_manifesto = "FALHA_CRITICA"
            for erro in res_etapa.erros or [res_etapa.mensagem]:
                resultado_global.registrar_erro(f"[{spec.chave}] {erro}")
            logger.error(
                "Etapa crítica '%s' falhou (código %d) em %.2fs | %s",
                spec.chave,
                cod,
                duracao,
                res_etapa.mensagem or "Erro bloqueante.",
            )
        else:
            etapas_com_alerta += 1
            status_item = "⚠️ Falha Não-Crítica"
            status_manifesto = "FALHA_NAO_CRITICA"
            for erro in res_etapa.erros or [res_etapa.mensagem]:
                resultado_global.registrar_alerta(
                    f"[{spec.chave}] Etapa não-crítica falhou: {erro}"
                )
            logger.warning(
                "Etapa não-crítica '%s' falhou (código %d) em %.2fs; prosseguindo | %s",
                spec.chave,
                cod,
                duracao,
                res_etapa.mensagem or "Falha isolada.",
            )

        linhas_relatorio.append(
            {
                "nome": spec.nome,
                "script": spec.script,
                "status": status_item,
                "codigo": str(cod),
                "duracao": f"{duracao:.2f}s",
                "resumo": res_etapa.mensagem or "—",
            }
        )

        if manifesto is not None:
            manifesto.registrar_etapa(
                chave=spec.chave,
                nome=spec.nome,
                status=status_manifesto,
                codigo_retorno=cod,
                duracao_segundos=duracao,
            )

        if cod == int(CodigoRetorno.ERRO) and spec.critica:
            falha_bloqueante = True
            logger.error(
                "Pipeline da Família 01 abortada na etapa crítica '%s' para preservar integridade dos dados.",
                spec.nome,
            )
            break

    tempo_total = time.perf_counter() - inicio_global

    if falha_bloqueante:
        resultado_global.codigo_retorno = CodigoRetorno.ERRO
        status_geral = "REPROVADO (ERRO BLOQUEANTE)"
        status_manifesto_geral = "REPROVADO"
    elif resultado_global.avisos:
        resultado_global.codigo_retorno = CodigoRetorno.ALERTA_NAO_BLOQUEANTE
        status_geral = (
            "SIMULAÇÃO COM ALERTAS (DRY-RUN)"
            if dry_run
            else "CONCLUÍDO COM ALERTAS (CÓD. 2)"
        )
        status_manifesto_geral = "SUCESSO_COM_ALERTAS"
    else:
        resultado_global.codigo_retorno = CodigoRetorno.SUCESSO
        status_geral = (
            "SIMULAÇÃO (DRY-RUN)" if dry_run else "CONCLUÍDO COM SUCESSO"
        )
        status_manifesto_geral = "SUCESSO"

    if not dry_run:
        execucao_id = manifesto.execucao_id if manifesto is not None else None
        gerar_relatorio_orquestracao(
            linhas_etapas=linhas_relatorio,
            detalhes_alertas=resultado_global.avisos,
            tempo_total_s=tempo_total,
            status_geral=status_geral,
            execucao_id=execucao_id,
            caminho_relatorio=arq_relatorio,
        )
        resultado_global.registrar_artefato(arq_relatorio)
        logger.info(
            "Relatório de orquestração gravado em '%s'.",
            arq_relatorio,
        )

        for art in artefatos_acumulados:
            resultado_global.registrar_artefato(art)

        if manifesto is not None:
            saidas_padrao = [
                resolver_recurso_datapackage(
                    "01_identificacao_unica",
                    pasta_dados_efetiva / ARQUIVO_IDENTIFICACAO_UNICA_PADRAO.name,
                    datapackage_path=dp_override,
                    diretorio_raiz=diretorio_raiz_override,
                ),
                arq_dedup_log_efetivo,
                resolver_recurso_datapackage(
                    "01_identificacao_bruta_enriquecido",
                    pasta_dados_efetiva / ARQUIVO_IDENTIFICACAO_ENRIQUECIDA_PADRAO.name,
                    datapackage_path=dp_override,
                    diretorio_raiz=diretorio_raiz_override,
                ),
                resolver_recurso_datapackage(
                    "01_identificacao_completa",
                    pasta_dados_efetiva / ARQUIVO_IDENTIFICACAO_COMPLETA_PADRAO.name,
                    datapackage_path=dp_override,
                    diretorio_raiz=diretorio_raiz_override,
                ),
                arq_relatorio,
            ]
            saidas_manifesto: list[Path] = []
            saidas_vistas: set[Path] = set()
            for p_saida in [*saidas_padrao, *artefatos_acumulados]:
                p_res = p_saida.resolve()
                if p_res not in saidas_vistas:
                    saidas_manifesto.append(p_saida)
                    saidas_vistas.add(p_res)

            manifesto.registrar_saidas(saidas_manifesto)
            manifesto.finalizar_e_salvar(status_geral=status_manifesto_geral)
            resultado_global.registrar_artefato(arq_manifesto)
            logger.info(
                "Manifesto de execução salvo em '%s' (id='%s', status='%s').",
                arq_manifesto,
                manifesto.execucao_id,
                status_manifesto_geral,
            )

    resultado_global.registrar_metrica(
        "etapas_selecionadas", len(etapas_selecionadas)
    )
    resultado_global.registrar_metrica("etapas_concluidas", etapas_concluidas)
    resultado_global.registrar_metrica("etapas_com_alerta", etapas_com_alerta)
    resultado_global.registrar_metrica("etapas_puladas", etapas_puladas_qtd)
    resultado_global.registrar_metrica(
        "tempo_total_segundos", round(tempo_total, 3)
    )

    modo = "Simulação (dry-run)" if dry_run else "Pipeline Família 01"
    resultado_global.mensagem = (
        f"{modo}: {status_geral} em {tempo_total:.2f}s "
        f"({etapas_concluidas} concluída(s), {etapas_com_alerta} com alerta, {etapas_puladas_qtd} pulada(s))."
    )

    if falha_bloqueante:
        logger.error("%s", resultado_global.mensagem)
    elif resultado_global.avisos:
        logger.warning("%s", resultado_global.mensagem)
    else:
        logger.info("%s", resultado_global.mensagem)

    return resultado_global


def main() -> None:
    """Ponto de entrada CLI seguindo o contrato padrão do pipeline."""
    chaves_disponiveis = [e.chave for e in ETAPAS_FAMILIA_01]

    parser = argparse.ArgumentParser(
        description="Orquestrador da pipeline validada da Família 01 da RSL."
    )
    parser.add_argument(
        "--inicio-etapa",
        choices=chaves_disponiveis,
        default=chaves_disponiveis[0],
        help="Inicia a execução a partir da etapa especificada.",
    )
    parser.add_argument(
        "--pular",
        nargs="*",
        choices=chaves_disponiveis,
        default=[],
        help="Lista de chaves de etapas a serem ignoradas.",
    )
    parser.add_argument(
        "--offline",
        action="store_true",
        help="Pula automaticamente etapas que realizam consultas HTTP externas.",
    )
    parser.add_argument(
        "--forcar-reconsulta",
        action="store_true",
        help="Repassa --forcar-reconsulta para etapas de enriquecimento e extração.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Executa todas as etapas em modo simulado (sem gravar CSVs, relatórios ou manifesto).",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Emite o resultado consolidado da pipeline em formato JSON.",
    )
    args = parser.parse_args()

    executar_cli_etapa(
        lambda config, dry_run: executar(
            config=config,
            dry_run=dry_run,
            inicio_etapa=args.inicio_etapa,
            pular=args.pular,
            offline=args.offline,
            forcar_reconsulta=args.forcar_reconsulta,
            silencioso=args.json,
        ),
        etapa="executar_pipeline_01",
        familia="01",
        dry_run=args.dry_run,
        emitir_json=args.json,
    )


if __name__ == "__main__":
    main()
