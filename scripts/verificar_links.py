#!/usr/bin/env python3
"""Audita a acessibilidade HTTP e a validade de DOIs/URLs da RSL.

Verifica concorrentemente os links e identificadores DOI dos registros da
Família 01 (com cruzamento opcional de *status* de triagem), recorrendo a
contingência nas APIs Crossref e OpenAlex diante de bloqueios *anti-bot*,
erros 404 ou *timeouts*, e consolidando os resultados em relatório
Markdown.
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
from base import (  # noqa: E402
    ARQUIVO_IDENTIFICACAO_BRUTA_PADRAO,
    ARQUIVO_IDENTIFICACAO_COMPLETA_PADRAO,
    ARQUIVO_IDENTIFICACAO_ENRIQUECIDA_PADRAO,
    ARQUIVO_IDENTIFICACAO_UNICA_PADRAO,
    ARQUIVO_TRIAGEM_DECISAO_PADRAO,
    CONFIG,
    DIRETORIO_RAIZ,
    MAX_WORKERS_VERIFICACAO_LINKS,
    PASTA_LOGS,
    SENTINELAS_NULAS,
    TIMEOUT_REQUISICAO_HTTP_SEGUNDOS,
    ClienteHTTPResiliente,
    CodigoRetorno,
    ConfigGlobal,
    ResultadoEtapa,
    executar_cli_etapa,
    extrair_doi_puro,
    limpar_texto_bibliografico,
    normalizar_url_canonica,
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
_STATUS_FALLBACK_GET: frozenset[int] = frozenset({403, 404, 405, 418, 429, 500})
_STATUS_BLOQUEIO_BOT: frozenset[int] = frozenset({403, 418, 429})
_SENTINELAS_AUSENCIA: frozenset[str] = frozenset(
    item.strip().lower() for item in SENTINELAS_NULAS
) | {"", "n/a", "nan", "none"}
_PADRAO_HOME_OJS = re.compile(
    r"/index\.php/[^/]+(?:/index)?$", flags=re.IGNORECASE
)


@dataclass(frozen=True)
class ParametrosVerificacaoLinks:
    """Parâmetros governáveis para auditoria concorrente de links e DOIs.

    Attributes:
        timeout_verificacao: Tempo limite em segundos para cada sondagem HTTP.
        timeout_api_doi: Tempo limite em segundos para consultas de validação de DOI.
        timeout_global: Tempo máximo total da execução concorrente em segundos.
        max_workers: Quantidade máxima de *threads* trabalhadoras na verificação.
    """

    timeout_verificacao: int = TIMEOUT_VERIFICACAO
    timeout_api_doi: int = TIMEOUT_API_DOI
    timeout_global: int = TIMEOUT_GLOBAL_EXECUCAO
    max_workers: int = MAX_WORKERS

    @classmethod
    def a_partir_config(cls, config: ConfigGlobal) -> ParametrosVerificacaoLinks:
        """Carrega parâmetros de ``ConfigGlobal`` com fallbacks seguros.

        Args:
            config: Instância de configuração global do pipeline.

        Returns:
            Instância imutável de ``ParametrosVerificacaoLinks``.
        """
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
            max_workers=max(1, config.get_int("LINKS_MAX_WORKERS", MAX_WORKERS)),
        )


def _resolver_caminho_opcional(
    valor: str | Path,
    diretorio_raiz: Path | None = None,
) -> Path:
    """Converte string ou Path em caminho absoluto ancorado em ``diretorio_raiz``.

    Args:
        valor: Caminho relativo ou absoluto a ser resolvido.
        diretorio_raiz: Diretório base alternativo para caminhos relativos.

    Returns:
        Objeto ``Path`` absoluto resolvido.
    """
    # Resolve em tempo de execução para respeitar monkeypatches de DIRETORIO_RAIZ.
    raiz = diretorio_raiz or DIRETORIO_RAIZ
    caminho = Path(valor)
    return caminho if caminho.is_absolute() else raiz / caminho


def _resolver_arquivo_triagem(
    caminho_triagem_customizado: str | Path | None = None,
) -> Path:
    """Resolve o caminho do CSV de triagem via override ou ``datapackage.json``.

    Args:
        caminho_triagem_customizado: Caminho opcional informado pelo chamador.

    Returns:
        Objeto ``Path`` do arquivo de triagem.
    """
    if caminho_triagem_customizado:
        return _resolver_caminho_opcional(caminho_triagem_customizado)
    return resolver_recurso_datapackage(
        "02_triagem_decisao", ARQUIVO_TRIAGEM_DECISAO_PADRAO
    )


def _selecionar_arquivo_familia_01(
    caminho_customizado: str | Path | None = None,
) -> Path:
    """Seleciona o artefato mais atualizado disponível da Família 01.

    Args:
        caminho_customizado: Caminho explícito que sobrepõe a busca padrão.

    Returns:
        Objeto ``Path`` do CSV selecionado da Família 01.
    """
    if caminho_customizado:
        return _resolver_caminho_opcional(caminho_customizado)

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
    return next((c for c in candidatos_01 if c.exists()), candidatos_01[-1])


def resolver_arquivos_alvo(
    caminho_customizado: str | Path | None = None,
    caminho_triagem_customizado: str | Path | None = None,
) -> tuple[Path, Path]:
    """Seleciona o artefato mais atualizado da Família 01 e a tabela de triagem.

    Args:
        caminho_customizado: Caminho opcional de CSV da Família 01.
        caminho_triagem_customizado: Caminho opcional de CSV da triagem.

    Returns:
        Tupla ``(caminho_familia_01, caminho_triagem)``.
    """
    return (
        _selecionar_arquivo_familia_01(caminho_customizado),
        _resolver_arquivo_triagem(caminho_triagem_customizado),
    )


def verificar_doi_apis(
    http: ClienteHTTPResiliente,
    doi_puro: str,
    timeout_api: int = TIMEOUT_API_DOI,
) -> str | None:
    """Confirma via Crossref ou OpenAlex se um DOI está registrado e ativo.

    Args:
        http: Cliente HTTP resiliente injetado.
        doi_puro: Identificador DOI sem prefixo de URL.
        timeout_api: Tempo limite por consulta de API em segundos.

    Returns:
        Nome da API que confirmou o DOI (``"Crossref"`` ou ``"OpenAlex"``)
        ou ``None`` se não confirmado.
    """
    doi_limpo = extrair_doi_puro(doi_puro)
    if not doi_limpo:
        return None

    doi_codificado = quote(doi_limpo, safe="")
    endpoints = (
        ("Crossref", f"https://api.crossref.org/works/{doi_codificado}"),
        (
            "OpenAlex",
            f"https://api.openalex.org/works/https://doi.org/{doi_codificado}",
        ),
    )
    for fonte, url_api in endpoints:
        try:
            resp = http.head(url_api, timeout=timeout_api)
        except (requests.RequestException, OSError):
            continue
        if getattr(resp, "status_code", None) == 200:
            return fonte

    return None


def _eh_valor_ausente(valor: str) -> bool:
    """Verifica se uma string representa ausência ou sentinela nula.

    Args:
        valor: Conteúdo textual de um campo ou link.

    Returns:
        ``True`` se o valor for vazio ou sentinela de ausência; caso contrário, ``False``.
    """
    return valor.strip().lower() in _SENTINELAS_AUSENCIA


def _normalizar_url_alvo(url_bruta: str) -> str:
    """Canonicaliza URLs HTTP(S) usando ``base.normalizar_url_canonica``.

    Args:
        url_bruta: URL ou identificador bruto informado no registro.

    Returns:
        URL normalizada com esquema HTTP/HTTPS ou string aparada original.
    """
    url_canonica = normalizar_url_canonica(url_bruta)
    if url_canonica.startswith(("http://", "https://")):
        return url_canonica
    return url_bruta.strip()


def _criar_item_resultado(
    registro: dict[str, Any],
    situacao: str = "",
    codigo_http: str = "—",
) -> dict[str, str]:
    """Constrói dicionário padronizado de saída para um registro auditado.

    Args:
        registro: Dicionário com metadados do registro bibliográfico.
        situacao: Rótulo descritivo da situação de acesso.
        codigo_http: Código de status HTTP observado ou ``"—"``.

    Returns:
        Dicionário com campos formatados para consolidação e relatório.
    """
    titulo = limpar_texto_bibliografico(str(registro.get("titulo", "")))
    return {
        "id_ref": str(registro.get("id_ref", "")).strip(),
        "origem_dados": str(registro.get("origem_dados", "N/A")) or "N/A",
        "status_triagem": str(registro.get("status_triagem", "N/A")) or "N/A",
        "titulo": titulo[:65] + ("..." if len(titulo) > 65 else ""),
        "url": str(registro.get("doi_ou_url", "")).strip(),
        "situacao": situacao,
        "codigo_http": codigo_http,
    }


def _avaliar_doi_contingencia(
    http: ClienteHTTPResiliente,
    doi_puro: str,
    timeout_api: int,
    situacao_sem_api: str,
    contexto_sucesso: str,
) -> str:
    """Resolve situação final usando consulta de contingência de DOI quando aplicável.

    Args:
        http: Cliente HTTP resiliente utilizado na consulta às APIs.
        doi_puro: Identificador DOI puro para validação de contingência.
        timeout_api: Tempo limite por consulta de API em segundos.
        situacao_sem_api: Rótulo retornado quando nenhuma API confirma o DOI.
        contexto_sucesso: Descrição complementar quando o DOI é validado pela API.

    Returns:
        Situação final formatada para o registro.
    """
    fonte_api = verificar_doi_apis(http, doi_puro, timeout_api)
    if fonte_api:
        return f"OK (DOI {contexto_sucesso} na {fonte_api})"
    return situacao_sem_api


def _classificar_resposta_http(
    http: ClienteHTTPResiliente,
    status_code: int,
    url_final: str,
    doi_puro: str,
    timeout_api: int,
) -> str:
    """Traduz código HTTP e URL final em rótulo de auditoria.

    Args:
        http: Cliente HTTP resiliente para eventual contingência via DOI.
        status_code: Código de status HTTP retornado na sondagem.
        url_final: URL final após o acompanhamento de redirecionamentos.
        doi_puro: DOI puro associado ao registro, se houver.
        timeout_api: Tempo limite em segundos para validação de DOI via API.

    Returns:
        Rótulo padronizado de classificação do link.
    """
    if 200 <= status_code < 400:
        if _PADRAO_HOME_OJS.search(url_final):
            return "ALERTA SOFT-404 (redirecionou para home do periódico)"
        return "OK"

    if status_code in _STATUS_BLOQUEIO_BOT:
        return _avaliar_doi_contingencia(
            http,
            doi_puro,
            timeout_api,
            situacao_sem_api=(
                f"BLOQUEIO ANTI-BOT ({status_code} - verificar manualmente)"
            ),
            contexto_sucesso=(
                f"validado; portal bloqueia bot {status_code}"
            ),
        )

    if status_code == 404:
        return _avaliar_doi_contingencia(
            http,
            doi_puro,
            timeout_api,
            situacao_sem_api="QUEBRADO (404 Not Found)",
            contexto_sucesso="ativo; landing page retornou 404",
        )

    return f"ERRO HTTP ({status_code})"


def _executar_sondagem_http(
    http: ClienteHTTPResiliente,
    url: str,
    timeout_verificacao: int,
) -> tuple[int, str]:
    """Executa HEAD com fallback GET em códigos restritivos e fecha streams.

    Args:
        http: Cliente HTTP resiliente usado na sondagem.
        url: URL alvo já normalizada.
        timeout_verificacao: Tempo limite da requisição em segundos.

    Returns:
        Tupla ``(status_code, url_final)``.
    """
    resp_head = http.head(
        url,
        headers=HEADERS_NAVEGADOR,
        allow_redirects=True,
        timeout=timeout_verificacao,
    )
    status_code = int(resp_head.status_code)
    url_final = normalizar_url_canonica(getattr(resp_head, "url", "") or "")

    if status_code not in _STATUS_FALLBACK_GET:
        return status_code, url_final

    resp_get = http.requisitar(
        "GET",
        url,
        headers=HEADERS_NAVEGADOR,
        allow_redirects=True,
        timeout=timeout_verificacao,
        stream=True,
    )
    try:
        return int(resp_get.status_code), normalizar_url_canonica(
            getattr(resp_get, "url", "") or ""
        )
    finally:
        # Protege mocks de resposta que não expõem o atributo bruto `raw`.
        if hasattr(resp_get, "close") and callable(resp_get.close):
            resp_get.close()


def testar_url(
    registro: dict[str, Any],
    params: ParametrosVerificacaoLinks = ParametrosVerificacaoLinks(),
    logger: logging.Logger | None = None,
    http_client: ClienteHTTPResiliente | None = None,
) -> dict[str, str]:
    """Avalia a acessibilidade HTTP ou validade via API de um registro.

    Args:
        registro: Dicionário com metadados do registro bibliográfico.
        params: Parâmetros de timeouts e concorrência.
        logger: Logger opcional da etapa.
        http_client: Cliente HTTP resiliente opcional.

    Returns:
        Dicionário padronizado com situação e código HTTP ou ``"—"``.
    """
    log = logger or obter_logger("verificar_links", familia="01")
    http = http_client or ClienteHTTPResiliente.obter_instancia()
    resultado = _criar_item_resultado(registro)
    id_ref = resultado["id_ref"]
    url_bruta = resultado["url"]
    doi_puro = extrair_doi_puro(url_bruta)

    if _eh_valor_ausente(url_bruta):
        resultado["situacao"] = "VAZIO / SEM LINK"
        log.debug("[%s] Sem URL/DOI registrado.", id_ref)
        return resultado

    url_alvo = _normalizar_url_alvo(url_bruta)
    if not url_alvo.startswith(("http://", "https://")):
        resultado["situacao"] = "FORMATO INVÁLIDO (falta http/https)"
        log.debug("[%s] Formato de URL inválido: '%s'", id_ref, url_bruta)
        return resultado

    try:
        status_code, url_final = _executar_sondagem_http(
            http, url_alvo, params.timeout_verificacao
        )
        resultado["codigo_http"] = str(status_code)
        resultado["situacao"] = _classificar_resposta_http(
            http,
            status_code=status_code,
            url_final=url_final,
            doi_puro=doi_puro,
            timeout_api=params.timeout_api_doi,
        )
    except requests.exceptions.TooManyRedirects:
        resultado["situacao"] = "ERRO DE REDIRECIONAMENTO (loop HTTP)"
    except requests.exceptions.Timeout:
        resultado["situacao"] = _avaliar_doi_contingencia(
            http,
            doi_puro,
            params.timeout_api_doi,
            situacao_sem_api="TIMEOUT (demorou demais para responder)",
            contexto_sucesso="validado; portal lento",
        )
    except requests.exceptions.SSLError:
        resultado["situacao"] = "ERRO DE CERTIFICADO SSL"
    except requests.exceptions.ConnectionError:
        resultado["situacao"] = "ERRO DE CONEXÃO / DOMÍNIO INEXISTENTE"
    except (requests.RequestException, OSError, ValueError) as erro:
        resultado["situacao"] = f"ERRO DE REDE ({type(erro).__name__})"

    log.debug(
        "[%s] HTTP %s | %s (%s)",
        id_ref,
        resultado["codigo_http"],
        resultado["situacao"],
        url_alvo,
    )
    return resultado


def carregar_registros_alvo(
    arq_01: Path, arq_triagem: Path, apenas_aprovados: bool = False
) -> list[dict[str, Any]]:
    """Carrega registros da Família 01, anexa status de triagem e aplica filtros.

    Args:
        arq_01: Caminho do CSV da Família 01.
        arq_triagem: Caminho do CSV de triagem (`02_triagem_decisao.csv`).
        apenas_aprovados: Quando ``True``, restringe aos registros aprovados.

    Returns:
        Lista de dicionários representando os registros a auditar.
    """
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
    """Executa ``testar_url`` em paralelo respeitando o timeout global.

    Args:
        registros: Lista de registros bibliográficos a verificar.
        params: Configurações de concorrência e timeout.
        logger: Logger opcional da etapa.
        http_client: Cliente HTTP resiliente injetado.

    Returns:
        Tupla ``(dataframe_resultados, quantidade_timeouts_globais)``.
    """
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


def _formatar_caminho_relatorio(
    caminho: Path,
    diretorio_raiz: Path | None = None,
) -> str:
    """Formata um caminho relativo à raiz do projeto quando possível.

    Args:
        caminho: Caminho de arquivo a ser formatado.
        diretorio_raiz: Diretório raiz alternativo para cálculo relativo.

    Returns:
        Caminho relativo em formato POSIX ou caminho absoluto caso fora da raiz.
    """
    raiz = diretorio_raiz or DIRETORIO_RAIZ
    try:
        return caminho.relative_to(raiz).as_posix()
    except ValueError:
        return caminho.as_posix()


def gerar_relatorio_markdown(
    df_res: pd.DataFrame,
    nome_arquivo_auditado: str,
    caminho_log: Path = RELATORIO_LOG_MD,
    nome_arquivo_triagem: str = "dados/02_triagem_decisao.csv",
) -> None:
    """Grava o relatório estruturado de verificação em ``logs/relatorio_links.md``.

    Args:
        df_res: DataFrame consolidado com os resultados da verificação.
        nome_arquivo_auditado: Rótulo do arquivo de origem auditado.
        caminho_log: Caminho de destino do arquivo Markdown.
        nome_arquivo_triagem: Rótulo do arquivo de triagem cruzado.
    """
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
    """Executa a auditoria concorrente de links/DOIs seguindo ``EtapaPipeline``.

    Args:
        config: Configuração global da execução.
        dry_run: Quando ``True``, simula sem persistir relatório em disco.
        arquivo: Caminho opcional do CSV de entrada da Família 01.
        arquivo_triagem: Caminho opcional do CSV de triagem.
        caminho_relatorio: Caminho do relatório Markdown de saída.
        apenas_aprovados: Filtra apenas registros aprovados na triagem.
        http_client: Cliente HTTP resiliente opcional.

    Returns:
        Objeto ``ResultadoEtapa`` com métricas, alertas/erros e artefatos.
    """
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
    except (
        OSError,
        pd.errors.EmptyDataError,
        pd.errors.ParserError,
        UnicodeDecodeError,
    ) as exc:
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
        help=(
            "Caminho alternativo para o CSV da Família 01 "
            "(padrão: o mais enriquecido disponível)."
        ),
    )
    parser.add_argument(
        "--apenas-aprovados",
        action="store_true",
        help=(
            "Verifica somente os registros marcados como 'Aprovado' "
            "em 02_triagem_decisao.csv."
        ),
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help=(
            "Executa as verificações HTTP em memória sem gravar "
            "logs/relatorio_links.md."
        ),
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