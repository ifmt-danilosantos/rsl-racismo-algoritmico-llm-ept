#!/usr/bin/env python3
"""Audita a acessibilidade HTTP e a validade de DOIs/URLs da RSL.

Este módulo verifica de forma concorrente a disponibilidade dos links e
identificadores DOI registrados nas tabelas da Família 01 da Revisão
Sistemática da Literatura (protocolo PRISMA), cruzando-os com o status de
triagem para priorizar pendências em obras aprovadas.

Implementa o contrato padrão ``EtapaPipeline`` (``executar(config, dry_run) ->
ResultadoEtapa``) e o sistema unificado de logging (``obter_logger``),
emitindo métricas estruturadas, alertas não-bloqueantes (código 2), erros
bloqueantes (código 1) e suporte completo a execução simulada (``--dry-run``)
e saída JSON (``--json``).

As verificações executadas incluem:
    - Seleção automática do artefato mais atualizado e deduplicado da
      Família 01 (ou arquivo customizado via ``--arquivo``) e junção com
      ``02_triagem_decisao.csv``.
    - Execução paralela via ``ThreadPoolExecutor`` utilizando o cliente HTTP
      resiliente compartilhado (``ClienteHTTPResiliente``), com rate limiting
      adaptativo por domínio, backoff exponencial e limite global de tempo.
    - Detecção de redirecionamentos *soft-404* (páginas iniciais de
      periódicos OJS), bloqueios anti-bot (HTTP 403/418/429), erros SSL,
      timeouts e falhas de DNS/conexão.
    - Validação de contingência via APIs REST da Crossref e OpenAlex para
      confirmar DOIs ativos quando a *landing page* da editora bloqueia
      requisições automatizadas ou retorna 404.
    - Emissão de relatório auditável em ``logs/relatorio_links.md`` com
      priorização de links quebrados em registros aprovados na triagem.

Entradas:
    - ``dados/01_identificacao_bruta_enriquecido.csv`` (ou fallback para
      ``01_identificacao_unica.csv``, ``01_identificacao_completa.csv`` ou
      ``01_identificacao_bruta.csv``).
    - ``dados/02_triagem_decisao.csv`` (opcional): Status de triagem para
      filtragem (``--apenas-aprovados``) e ordenação de prioridades.

Saídas:
    - ``logs/relatorio_links.md``: Relatório quantitativo e lista detalhada
      de URLs/DOIs com pendências de acesso (omitido em ``--dry-run``).
    - ``logs/pipeline.log``: Registro contínuo da execução via logger padrão.
"""

from __future__ import annotations

import argparse
from concurrent.futures import (
    ThreadPoolExecutor,
    TimeoutError as FuturesTimeoutError,
    as_completed,
)
from dataclasses import dataclass
from datetime import datetime, timezone
import logging
from pathlib import Path
import re
import sys
from typing import Any
from urllib.parse import quote

import pandas as pd
import requests

sys.path.insert(0, str(Path(__file__).resolve().parent))
from base import (
    ARQUIVO_IDENTIFICACAO_BRUTA_PADRAO,
    ARQUIVO_IDENTIFICACAO_COMPLETA_PADRAO,
    ARQUIVO_IDENTIFICACAO_ENRIQUECIDA_PADRAO,
    ARQUIVO_IDENTIFICACAO_UNICA_PADRAO,
    ARQUIVO_TRIAGEM_DECISAO_PADRAO,
    CONFIG,
    DIRETORIO_RAIZ,
    MAX_WORKERS_VERIFICACAO_LINKS,
    PASTA_LOGS,
    TIMEOUT_REQUISICAO_HTTP_SEGUNDOS,
    ClienteHTTPResiliente,
    CodigoRetorno,
    ConfigGlobal,
    ResultadoEtapa,
    executar_cli_etapa,
    extrair_doi_puro,
    obter_logger,
    registrar_separador_etapa,
    resolver_recurso_datapackage,
    salvar_texto_atomico,
)

RELATORIO_LOG_MD: Path = PASTA_LOGS / "relatorio_links.md"

HEADERS_NAVEGADOR: dict[str, str] = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "pt-BR,pt;q=0.9,en-US;q=0.8,en;q=0.7",
}

TIMEOUT_VERIFICACAO: int = min(8, TIMEOUT_REQUISICAO_HTTP_SEGUNDOS)
TIMEOUT_API_DOI: int = min(6, TIMEOUT_REQUISICAO_HTTP_SEGUNDOS)
TIMEOUT_GLOBAL_EXECUCAO: int = 180
MAX_WORKERS: int = MAX_WORKERS_VERIFICACAO_LINKS
INTERVALO_LOG_PROGRESSO: int = 25


@dataclass(frozen=True)
class ParametrosVerificacaoLinks:
    """Parâmetros governáveis para auditoria concorrente de links e DOIs."""

    timeout_verificacao: int = TIMEOUT_VERIFICACAO
    timeout_api_doi: int = TIMEOUT_API_DOI
    timeout_global: int = TIMEOUT_GLOBAL_EXECUCAO
    max_workers: int = MAX_WORKERS

    @classmethod
    def a_partir_config(cls, config: ConfigGlobal) -> ParametrosVerificacaoLinks:
        """Carrega parâmetros de ``ConfigGlobal`` com fallbacks seguros."""
        return cls(
            timeout_verificacao=config.get_int(
                "LINKS_TIMEOUT_VERIFICACAO", TIMEOUT_VERIFICACAO
            ),
            timeout_api_doi=config.get_int(
                "LINKS_TIMEOUT_API_DOI", TIMEOUT_API_DOI
            ),
            timeout_global=config.get_int(
                "LINKS_TIMEOUT_GLOBAL", TIMEOUT_GLOBAL_EXECUCAO
            ),
            max_workers=max(
                1, config.get_int("LINKS_MAX_WORKERS", MAX_WORKERS)
            ),
        )


def _resolver_caminho_opcional(valor: str | Path) -> Path:
    """Converte string ou Path em caminho absoluto ancorado em ``DIRETORIO_RAIZ``."""
    p = Path(valor)
    return p if p.is_absolute() else DIRETORIO_RAIZ / p


def resolver_arquivos_alvo(
    caminho_customizado: str | Path | None = None,
    caminho_triagem_customizado: str | Path | None = None,
) -> tuple[Path, Path]:
    """Seleciona o artefato mais atualizado da Família 01 e a tabela de triagem."""
    if caminho_triagem_customizado:
        arq_triagem = _resolver_caminho_opcional(caminho_triagem_customizado)
    else:
        arq_triagem = resolver_recurso_datapackage(
            "02_triagem_decisao", ARQUIVO_TRIAGEM_DECISAO_PADRAO
        )

    if caminho_customizado:
        return _resolver_caminho_opcional(caminho_customizado), arq_triagem

    candidatos_01 = (
        resolver_recurso_datapackage(
            "01_identificacao_bruta_enriquecido",
            ARQUIVO_IDENTIFICACAO_ENRIQUECIDA_PADRAO,
        ),
        resolver_recurso_datapackage(
            "01_identificacao_unica", ARQUIVO_IDENTIFICACAO_UNICA_PADRAO
        ),
        resolver_recurso_datapackage(
            "01_identificacao_completa", ARQUIVO_IDENTIFICACAO_COMPLETA_PADRAO
        ),
        resolver_recurso_datapackage(
            "01_identificacao_bruta", ARQUIVO_IDENTIFICACAO_BRUTA_PADRAO
        ),
    )
    arq_01 = next((c for c in candidatos_01 if c.exists()), candidatos_01[-1])
    return arq_01, arq_triagem


def verificar_doi_apis(
    http: ClienteHTTPResiliente,
    doi_puro: str,
    timeout_api: int = TIMEOUT_API_DOI,
) -> str | None:
    """Confirma via Crossref ou OpenAlex se um DOI está registrado e ativo."""
    if not doi_puro:
        return None

    try:
        api_crossref = f"https://api.crossref.org/works/{quote(doi_puro, safe='')}"
        resp = http.head(api_crossref, timeout=timeout_api)
        if resp.status_code == 200:
            return "Crossref"
    except Exception:
        pass

    try:
        api_openalex = f"https://api.openalex.org/works/https://doi.org/{quote(doi_puro, safe='')}"
        resp = http.head(api_openalex, timeout=timeout_api)
        if resp.status_code == 200:
            return "OpenAlex"
    except Exception:
        pass

    return None


def _criar_item_resultado(
    registro: dict[str, Any],
    situacao: str = "",
    codigo_http: str = "—",
) -> dict[str, str]:
    """Constrói dicionário padronizado de saída para um registro auditado."""
    titulo = str(registro.get("titulo", ""))
    return {
        "id_ref": str(registro.get("id_ref", "")),
        "origem_dados": str(registro.get("origem_dados", "N/A")) or "N/A",
        "status_triagem": str(registro.get("status_triagem", "N/A")) or "N/A",
        "titulo": titulo[:65] + ("..." if len(titulo) > 65 else ""),
        "url": str(registro.get("doi_ou_url", "")).strip(),
        "situacao": situacao,
        "codigo_http": codigo_http,
    }


def testar_url(
    registro: dict[str, Any],
    params: ParametrosVerificacaoLinks = ParametrosVerificacaoLinks(),
    logger: logging.Logger | None = None,
    http_client: ClienteHTTPResiliente | None = None,
) -> dict[str, str]:
    """Avalia a acessibilidade HTTP ou validade via API de um registro."""
    log = logger or obter_logger("verificar_links", familia="01")
    http = http_client or ClienteHTTPResiliente.obter_instancia()
    resultado = _criar_item_resultado(registro)
    id_ref = resultado["id_ref"]
    url = resultado["url"]
    doi_puro = extrair_doi_puro(url)

    if not url or url.upper() == "N/A" or url.lower() == "nan":
        resultado["situacao"] = "VAZIO / SEM LINK"
        log.debug("[%s] Sem URL/DOI registrado.", id_ref)
        return resultado

    if not url.startswith(("http://", "https://")):
        resultado["situacao"] = "FORMATO INVÁLIDO (falta http/https)"
        log.debug("[%s] Formato de URL inválido: '%s'", id_ref, url)
        return resultado

    try:
        resp_head = http.head(
            url,
            headers=HEADERS_NAVEGADOR,
            allow_redirects=True,
            timeout=params.timeout_verificacao,
        )
        status_code = resp_head.status_code
        url_final = (resp_head.url or "").rstrip("/")

        if status_code in (403, 404, 405, 418, 429, 500):
            with http.requisitar(
                "GET",
                url,
                headers=HEADERS_NAVEGADOR,
                allow_redirects=True,
                timeout=params.timeout_verificacao,
                stream=True,
            ) as resp_get:
                status_code = resp_get.status_code
                url_final = (resp_get.url or "").rstrip("/")

        resultado["codigo_http"] = str(status_code)

        if 200 <= status_code < 400:
            if re.search(
                r"/index\.php/[^/]+(?:/index)?$", url_final, flags=re.IGNORECASE
            ):
                resultado["situacao"] = (
                    "ALERTA SOFT-404 (redirecionou para home do periódico)"
                )
            else:
                resultado["situacao"] = "OK"
        elif status_code in (403, 418, 429):
            fonte_api = verificar_doi_apis(
                http, doi_puro, params.timeout_api_doi
            )
            if fonte_api:
                resultado["situacao"] = (
                    f"OK (DOI validado via {fonte_api}; portal bloqueia bot {status_code})"
                )
            else:
                resultado["situacao"] = (
                    f"BLOQUEIO ANTI-BOT ({status_code} - verificar manualmente)"
                )
        elif status_code == 404:
            fonte_api = verificar_doi_apis(
                http, doi_puro, params.timeout_api_doi
            )
            if fonte_api:
                resultado["situacao"] = (
                    f"OK (DOI ativo na {fonte_api}; landing page retornou 404)"
                )
            else:
                resultado["situacao"] = "QUEBRADO (404 Not Found)"
        else:
            resultado["situacao"] = f"ERRO HTTP ({status_code})"

    except requests.exceptions.TooManyRedirects:
        resultado["situacao"] = "ERRO DE REDIRECIONAMENTO (loop HTTP)"
    except requests.exceptions.Timeout:
        fonte_api = verificar_doi_apis(http, doi_puro, params.timeout_api_doi)
        if fonte_api:
            resultado["situacao"] = (
                f"OK (DOI validado via {fonte_api}; portal lento)"
            )
        else:
            resultado["situacao"] = "TIMEOUT (demorou demais para responder)"
    except requests.exceptions.SSLError:
        resultado["situacao"] = "ERRO DE CERTIFICADO SSL"
    except requests.exceptions.ConnectionError:
        resultado["situacao"] = "ERRO DE CONEXÃO / DOMÍNIO INEXISTENTE"
    except Exception as erro:
        resultado["situacao"] = f"ERRO INESPERADO ({type(erro).__name__})"

    log.debug(
        "[%s] HTTP %s | %s (%s)",
        id_ref,
        resultado["codigo_http"],
        resultado["situacao"],
        url,
    )
    return resultado


def carregar_registros_alvo(
    arq_01: Path, arq_triagem: Path, apenas_aprovados: bool = False
) -> list[dict[str, Any]]:
    """Carrega registros da Família 01, anexa status de triagem e aplica filtros."""
    df = pd.read_csv(
        arq_01, sep=",", encoding="utf-8", dtype=str, keep_default_na=False
    ).fillna("")
    if "id_ref" in df.columns:
        df["id_ref"] = df["id_ref"].str.strip()

    if arq_triagem.exists():
        df_triagem = pd.read_csv(
            arq_triagem,
            sep=",",
            encoding="utf-8",
            dtype=str,
            keep_default_na=False,
        ).fillna("")
        if {"id_ref", "status_triagem"}.issubset(df_triagem.columns):
            df_triagem["id_ref"] = df_triagem["id_ref"].str.strip()
            df = df.merge(
                df_triagem[["id_ref", "status_triagem"]],
                on="id_ref",
                how="left",
            )
            df["status_triagem"] = df["status_triagem"].fillna("N/A")

    if apenas_aprovados and "status_triagem" in df.columns:
        df = df[df["status_triagem"].str.strip() == "Aprovado"].copy()

    return df.to_dict(orient="records")


def executar_verificacao_concorrente(
    registros: list[dict[str, Any]],
    params: ParametrosVerificacaoLinks = ParametrosVerificacaoLinks(),
    logger: logging.Logger | None = None,
    http_client: ClienteHTTPResiliente | None = None,
) -> tuple[pd.DataFrame, int]:
    """Executa ``testar_url`` em paralelo respeitando o timeout global."""
    log = logger or obter_logger("verificar_links", familia="01")
    resultados: list[dict[str, str]] = []
    concluidos_ids: set[str] = set()
    timeouts_globais = 0
    total = len(registros)

    log.info(
        "Iniciando verificação concorrente de %d link(s) (%d workers, timeout global %ds)...",
        total,
        params.max_workers,
        params.timeout_global,
    )

    executor = ThreadPoolExecutor(max_workers=params.max_workers)
    futuros = {
        executor.submit(testar_url, reg, params, log, http_client): reg
        for reg in registros
    }

    try:
        for i, futuro in enumerate(
            as_completed(futuros, timeout=params.timeout_global), start=1
        ):
            res = futuro.result()
            resultados.append(res)
            concluidos_ids.add(res["id_ref"])
            if i % INTERVALO_LOG_PROGRESSO == 0 or i == total:
                log.info(
                    "Progresso: %d/%d links verificados (%.1f%%)...",
                    i,
                    total,
                    (i / total) * 100.0,
                )
    except FuturesTimeoutError:
        pendentes = [
            reg for reg in registros if reg.get("id_ref") not in concluidos_ids
        ]
        timeouts_globais = len(pendentes)
        for reg in pendentes:
            resultados.append(
                _criar_item_resultado(
                    reg,
                    situacao="TIMEOUT GLOBAL (servidor não respondeu)",
                    codigo_http="—",
                )
            )
    finally:
        executor.shutdown(wait=False, cancel_futures=True)

    df_res = pd.DataFrame(resultados)
    if not df_res.empty and "id_ref" in df_res.columns:
        df_res = df_res.sort_values(by="id_ref").reset_index(drop=True)
    return df_res, timeouts_globais


def _formatar_caminho_relatorio(caminho: Path) -> str:
    """Formata um caminho relativo à raiz do projeto quando possível."""
    try:
        return caminho.relative_to(DIRETORIO_RAIZ).as_posix()
    except ValueError:
        return caminho.as_posix()


def gerar_relatorio_markdown(
    df_res: pd.DataFrame,
    nome_arquivo_auditado: str,
    caminho_log: Path = RELATORIO_LOG_MD,
    nome_arquivo_triagem: str = "dados/02_triagem_decisao.csv",
) -> None:
    """Grava o relatório estruturado de verificação em ``logs/relatorio_links.md``."""
    agora = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")

    total = len(df_res)
    ok_mask = (
        df_res["situacao"].str.startswith("OK")
        if not df_res.empty
        else pd.Series(dtype=bool)
    )
    total_ok = int(ok_mask.sum()) if not df_res.empty else 0
    problemas = df_res[~ok_mask].copy() if not df_res.empty else pd.DataFrame()

    status_geral = (
        "✅ TODOS OS LINKS ACESSÍVEIS"
        if problemas.empty
        else f"⚠️ {len(problemas)} LINK(S) PARA REVISÃO"
    )

    linhas = [
        "# Relatório de Auditoria de Links e DOIs",
        "",
        f"- **Data/Hora da Execução:** `{agora}`",
        f"- **Arquivos Auditados:** `{nome_arquivo_auditado}` + `{nome_arquivo_triagem}`",
        f"- **Status Geral:** **{status_geral}**",
        "",
        "## 1. Resumo Quantitativo",
        "",
        "| Indicador | Quantidade |",
        "| :--- | :---: |",
        f"| Total de registros analisados | {total} |",
        f"| Links válidos / ativos (`OK`) | {total_ok} |",
        f"| Links com pendência ou falha | {len(problemas)} |",
        "",
    ]

    if not problemas.empty:
        problemas["prioridade"] = problemas["status_triagem"].apply(
            lambda s: 0 if s == "Aprovado" else 1
        )
        problemas = problemas.sort_values(by=["prioridade", "id_ref"])

        linhas.extend(
            [
                "## 2. Registros com Pendências de Acesso",
                "",
                "| ID | Origem | Triagem | Situação | HTTP | URL |",
                "| :--- | :---: | :---: | :--- | :---: | :--- |",
            ]
        )
        for _, row in problemas.iterrows():
            url_fmt = row["url"].replace("|", "\\|") if row["url"] else "—"
            linhas.append(
                f"| `{row['id_ref']}` | {row['origem_dados']} | {row['status_triagem']} | "
                f"{row['situacao']} | `{row['codigo_http']}` | {url_fmt} |"
            )
        linhas.append("")
    else:
        linhas.extend(
            [
                "## 2. Registros com Pendências de Acesso",
                "",
                "Nenhum link quebrado ou ausente detectado. Todos os identificadores estão acessíveis.",
                "",
            ]
        )

    salvar_texto_atomico("\n".join(linhas) + "\n", caminho_log)


def executar(
    config: ConfigGlobal = CONFIG,
    dry_run: bool = False,
    *,
    arquivo: str | Path | None = None,
    arquivo_triagem: str | Path | None = None,
    caminho_relatorio: Path = RELATORIO_LOG_MD,
    apenas_aprovados: bool = False,
    http_client: ClienteHTTPResiliente | None = None,
) -> ResultadoEtapa:
    """Executa a auditoria concorrente de links/DOIs seguindo ``EtapaPipeline``."""
    logger = obter_logger("verificar_links", familia="01")
    resultado = ResultadoEtapa(
        etapa="verificar_links",
        familia="01",
        dry_run=dry_run,
    )

    params = ParametrosVerificacaoLinks.a_partir_config(config)
    arq_01, arq_triagem = resolver_arquivos_alvo(arquivo, arquivo_triagem)

    registrar_separador_etapa(
        logger,
        "Auditoria Concorrente de Links e DOIs",
        dry_run=dry_run,
    )
    logger.debug(
        "Parâmetros ativos: arquivo='%s', apenas_aprovados=%s, workers=%d, "
        "timeout_http=%ds, timeout_api=%ds, timeout_global=%ds",
        arq_01.name,
        apenas_aprovados,
        params.max_workers,
        params.timeout_verificacao,
        params.timeout_api_doi,
        params.timeout_global,
    )

    if not arq_01.exists():
        msg_erro = (
            f"Arquivo da Família 01 não encontrado para auditoria de links: `{arq_01}`."
        )
        resultado.registrar_erro(msg_erro)
        resultado.mensagem = (
            "Auditoria de links abortada: dataset de origem ausente."
        )
        logger.error("%s", msg_erro)
        return resultado

    try:
        registros = carregar_registros_alvo(
            arq_01=arq_01,
            arq_triagem=arq_triagem,
            apenas_aprovados=apenas_aprovados,
        )
    except Exception as exc:
        msg_erro = (
            f"Falha ao ler `{arq_01.name}` para verificação de links: {exc}"
        )
        resultado.registrar_erro(msg_erro)
        resultado.mensagem = (
            "Auditoria de links abortada por erro de leitura na base."
        )
        logger.error("%s", msg_erro)
        return resultado

    if not registros:
        msg_vazio = (
            f"Nenhum registro selecionado em `{arq_01.name}` para verificação de links."
        )
        resultado.registrar_alerta(msg_vazio)
        resultado.registrar_metrica("links_analisados", 0)
        resultado.registrar_metrica("links_validos", 0)
        resultado.registrar_metrica("links_com_pendencia", 0)
        resultado.codigo_retorno = CodigoRetorno.ALERTA_NAO_BLOQUEANTE
        resultado.mensagem = (
            "Auditoria concluída: nenhum registro elegível para verificação."
        )
        logger.warning("%s", msg_vazio)
        return resultado

    df_res, timeouts_globais = executar_verificacao_concorrente(
        registros, params, logger=logger, http_client=http_client
    )

    if not dry_run:
        gerar_relatorio_markdown(
            df_res,
            _formatar_caminho_relatorio(arq_01),
            caminho_relatorio,
            nome_arquivo_triagem=_formatar_caminho_relatorio(arq_triagem),
        )
        resultado.registrar_artefato(caminho_relatorio)
        logger.info("Relatório de links salvo em: %s", caminho_relatorio)

    ok_mask = df_res["situacao"].str.startswith("OK")
    total_ok = int(ok_mask.sum())
    problemas = df_res[~ok_mask]
    total_problemas = len(problemas)
    sem_link = int((df_res["situacao"] == "VAZIO / SEM LINK").sum())
    quebrados_404 = int(
        (df_res["situacao"] == "QUEBRADO (404 Not Found)").sum()
    )
    aprovados_com_pendencia = int(
        (problemas["status_triagem"] == "Aprovado").sum()
    )

    resultado.registrar_metrica("links_analisados", len(registros))
    resultado.registrar_metrica("links_validos", total_ok)
    resultado.registrar_metrica("links_com_pendencia", total_problemas)
    resultado.registrar_metrica("registros_sem_link", sem_link)
    resultado.registrar_metrica("links_quebrados_404", quebrados_404)
    resultado.registrar_metrica(
        "aprovados_com_pendencia_link", aprovados_com_pendencia
    )
    resultado.registrar_metrica("timeouts_globais", timeouts_globais)

    if timeouts_globais > 0:
        msg_timeout = (
            f"Limite global de {params.timeout_global}s atingido; "
            f"{timeouts_globais} link(s) ficaram pendentes por lentidão do servidor."
        )
        resultado.registrar_alerta(msg_timeout)
        logger.warning("%s", msg_timeout)

    if total_problemas > 0:
        msg_pendencia = (
            f"{total_problemas} link(s) apresentaram pendência ou falha de acesso "
            f"({aprovados_com_pendencia} em registros aprovados na triagem)."
        )
        resultado.registrar_alerta(msg_pendencia)
        resultado.codigo_retorno = CodigoRetorno.ALERTA_NAO_BLOQUEANTE
        logger.warning("%s", msg_pendencia)

    modo = "Simulação (dry-run)" if dry_run else "Auditoria de links"
    resultado.mensagem = (
        f"{modo} concluída ({arq_01.name}): {total_ok}/{len(registros)} válidos "
        f"({total_problemas} pendência(s), {aprovados_com_pendencia} em aprovados)."
    )
    logger.info("%s", resultado.mensagem)
    return resultado


def main() -> None:
    """Ponto de entrada CLI seguindo o contrato padrão do pipeline."""
    parser = argparse.ArgumentParser(
        description="Auditor HTTP/DOI dos registros bibliográficos da RSL."
    )
    parser.add_argument(
        "--arquivo",
        type=str,
        default=None,
        help="Caminho alternativo para o CSV da Família 01 (padrão: o mais enriquecido disponível).",
    )
    parser.add_argument(
        "--apenas-aprovados",
        action="store_true",
        help="Verifica somente os registros marcados como 'Aprovado' em 02_triagem_decisao.csv.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Executa as verificações HTTP em memória sem gravar logs/relatorio_links.md.",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Emite o resultado estruturado da auditoria em formato JSON.",
    )
    args = parser.parse_args()

    executar_cli_etapa(
        lambda config, dry_run: executar(
            config=config,
            dry_run=dry_run,
            arquivo=args.arquivo,
            apenas_aprovados=args.apenas_aprovados,
        ),
        etapa="verificar_links",
        familia="01",
        dry_run=args.dry_run,
        emitir_json=args.json,
    )


if __name__ == "__main__":
    main()