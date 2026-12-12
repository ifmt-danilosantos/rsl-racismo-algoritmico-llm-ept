#!/usr/bin/env python3
"""Audita a acessibilidade HTTP e a validade de DOIs/URLs da RSL.

Este módulo verifica de forma concorrente a disponibilidade dos links e
identificadores DOI registrados nas tabelas da Família 01 da Revisão
Sistemática da Literatura (protocolo PRISMA), cruzando-os com o status de
triagem para priorizar pendências em obras aprovadas.

As verificações executadas incluem:
    - Seleção automática do artefato mais atualizado e deduplicado da
      Família 01 (ou arquivo customizado via ``--arquivo``) e junção com
      ``02_triagem_decisao.csv``.
    - Execução paralela via ``ThreadPoolExecutor`` com sessões HTTP isoladas
      por *thread*, *retry* leve e limite global de tempo para evitar
      travamentos em servidores lentos.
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
      de URLs/DOIs com pendências de acesso.
"""

from __future__ import annotations

import argparse
from concurrent.futures import (
    ThreadPoolExecutor,
    TimeoutError as FuturesTimeoutError,
    as_completed,
)
from datetime import datetime, timezone
from pathlib import Path
import re
import sys
import threading
from typing import Any
from urllib.parse import quote

import pandas as pd
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

sys.path.insert(0, str(Path(__file__).resolve().parent))
from base import (
    ARQUIVO_IDENTIFICACAO_BRUTA_PADRAO,
    ARQUIVO_IDENTIFICACAO_COMPLETA_PADRAO,
    ARQUIVO_IDENTIFICACAO_ENRIQUECIDA_PADRAO,
    ARQUIVO_IDENTIFICACAO_UNICA_PADRAO,
    ARQUIVO_TRIAGEM_DECISAO_PADRAO,
    DIRETORIO_RAIZ,
    PASTA_LOGS,
    extrair_doi_puro,
    resolver_recurso_datapackage,
    salvar_texto_atomico,
)

RELATORIO_LOG_MD: Path = PASTA_LOGS / "relatorio_links.md"

HEADERS: dict[str, str] = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "pt-BR,pt;q=0.9,en-US;q=0.8,en;q=0.7",
}

TIMEOUT_CONEXAO_LEITURA: tuple[int, int] = (4, 6)
TIMEOUT_GLOBAL_EXECUCAO: int = 180
MAX_WORKERS: int = 12
_THREAD_LOCAL: threading.local = threading.local()


def resolver_arquivos_alvo(
    caminho_customizado: str | None = None,
) -> tuple[Path, Path]:
    """Seleciona o artefato mais atualizado da Família 01 e a tabela de triagem.

    Args:
        caminho_customizado: Caminho opcional (absoluto ou relativo à raiz do
            repositório) para substituir a seleção automática da Família 01.

    Returns:
        Tupla ``(caminho_familia_01, caminho_triagem)``.
    """
    arq_triagem = resolver_recurso_datapackage(
        "02_triagem_decisao", ARQUIVO_TRIAGEM_DECISAO_PADRAO
    )

    if caminho_customizado:
        p = Path(caminho_customizado)
        return (p if p.is_absolute() else DIRETORIO_RAIZ / p), arq_triagem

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


def obter_sessao_thread() -> requests.Session:
    """Cria ou recupera uma ``requests.Session`` isolada para a *thread* atual.

    Configura limite de redirecionamentos, cabeçalhos padrão de navegador e
    política de *retry* rápida ignorando ``Retry-After`` para evitar bloqueios
    prolongados durante a verificação em lote.

    Returns:
        Instância configurada de ``requests.Session`` vinculada à *thread*.
    """
    sessao: requests.Session | None = getattr(_THREAD_LOCAL, "sessao", None)
    if sessao is None:
        sessao = requests.Session()
        sessao.max_redirects = 5
        retry = Retry(
            total=1,
            backoff_factor=0.3,
            status_forcelist=[502, 503, 504],
            allowed_methods=["HEAD", "GET"],
            respect_retry_after_header=False,
        )
        adapter = HTTPAdapter(
            max_retries=retry, pool_connections=4, pool_maxsize=4
        )
        sessao.mount("http://", adapter)
        sessao.mount("https://", adapter)
        sessao.headers.update(HEADERS)
        _THREAD_LOCAL.sessao = sessao
    return sessao


def verificar_doi_apis(sessao: requests.Session, doi_puro: str) -> str | None:
    """Confirma via Crossref ou OpenAlex se um DOI está registrado e ativo.

    Args:
        sessao: Sessão HTTP da *thread* utilizada para consultar as APIs.
        doi_puro: Identificador DOI canônico sem prefixo URL.

    Returns:
        ``"Crossref"`` ou ``"OpenAlex"`` caso alguma das APIs retorne HTTP
        200 para o DOI; ``None`` caso contrário.
    """
    if not doi_puro:
        return None

    try:
        api_crossref = f"https://api.crossref.org/works/{quote(doi_puro, safe='')}"
        resp = sessao.head(api_crossref, timeout=(3, 5))
        if resp.status_code == 200:
            return "Crossref"
    except Exception:
        pass

    try:
        api_openalex = f"https://api.openalex.org/works/https://doi.org/{quote(doi_puro, safe='')}"
        resp = sessao.head(api_openalex, timeout=(3, 5))
        if resp.status_code == 200:
            return "OpenAlex"
    except Exception:
        pass

    return None


def testar_url(registro: dict[str, Any]) -> dict[str, str]:
    """Avalia a acessibilidade HTTP ou validade via API de um registro.

    Executa requisição ``HEAD`` (com *fallback* para ``GET`` em códigos
    restritivos), detecta redirecionamentos *soft-404* e consulta as APIs da
    Crossref e OpenAlex sempre que houver bloqueio anti-bot, erro 404 ou
    timeout em registros com DOI válido.

    Args:
        registro: Dicionário contendo os campos do registro bibliográfico
            (``id_ref``, ``titulo``, ``doi_ou_url``, ``origem_dados`` e
            ``status_triagem``).

    Returns:
        Dicionário padronizado com metadados resumidos, ``situacao``
        diagnóstica e ``codigo_http`` obtido.
    """
    sessao = obter_sessao_thread()
    id_ref = str(registro.get("id_ref", ""))
    titulo = str(registro.get("titulo", ""))
    status_triagem = str(registro.get("status_triagem", "N/A")) or "N/A"
    origem_dados = str(registro.get("origem_dados", "N/A")) or "N/A"
    url = str(registro.get("doi_ou_url", "")).strip()
    doi_puro = extrair_doi_puro(url)

    resultado: dict[str, str] = {
        "id_ref": id_ref,
        "origem_dados": origem_dados,
        "status_triagem": status_triagem,
        "titulo": titulo[:65] + ("..." if len(titulo) > 65 else ""),
        "url": url,
        "situacao": "",
        "codigo_http": "—",
    }

    if not url or url.upper() == "N/A" or url.lower() == "nan":
        resultado["situacao"] = "VAZIO / SEM LINK"
        return resultado

    if not url.startswith(("http://", "https://")):
        resultado["situacao"] = "FORMATO INVÁLIDO (falta http/https)"
        return resultado

    try:
        resp = sessao.head(
            url, allow_redirects=True, timeout=TIMEOUT_CONEXAO_LEITURA
        )
        if resp.status_code in (403, 404, 405, 418, 429, 500):
            with sessao.get(
                url,
                allow_redirects=True,
                timeout=TIMEOUT_CONEXAO_LEITURA,
                stream=True,
            ) as resp_get:
                resp = resp_get

        resultado["codigo_http"] = str(resp.status_code)

        if 200 <= resp.status_code < 400:
            url_final = (resp.url or "").rstrip("/")
            if re.search(
                r"/index\.php/[^/]+(?:/index)?$", url_final, flags=re.IGNORECASE
            ):
                resultado["situacao"] = (
                    "ALERTA SOFT-404 (redirecionou para home do periódico)"
                )
            else:
                resultado["situacao"] = "OK"
        elif resp.status_code in (403, 418, 429):
            fonte_api = verificar_doi_apis(sessao, doi_puro)
            if fonte_api:
                resultado["situacao"] = (
                    f"OK (DOI validado via {fonte_api}; portal bloqueia bot {resp.status_code})"
                )
            else:
                resultado["situacao"] = (
                    f"BLOQUEIO ANTI-BOT ({resp.status_code} - verificar manualmente)"
                )
        elif resp.status_code == 404:
            fonte_api = verificar_doi_apis(sessao, doi_puro)
            if fonte_api:
                resultado["situacao"] = (
                    f"OK (DOI ativo na {fonte_api}; landing page retornou 404)"
                )
            else:
                resultado["situacao"] = "QUEBRADO (404 Not Found)"
        else:
            resultado["situacao"] = f"ERRO HTTP ({resp.status_code})"

    except requests.exceptions.TooManyRedirects:
        resultado["situacao"] = "ERRO DE REDIRECIONAMENTO (loop HTTP)"
    except requests.exceptions.Timeout:
        fonte_api = verificar_doi_apis(sessao, doi_puro)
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

    return resultado


def carregar_registros_alvo(
    arq_01: Path, arq_triagem: Path, apenas_aprovados: bool = False
) -> list[dict[str, Any]]:
    """Carrega registros da Família 01, anexa status de triagem e aplica filtros."""
    df = pd.read_csv(
        arq_01, sep=",", encoding="utf-8", dtype=str, keep_default_na=False
    ).fillna("")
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
        print(
            f"Filtro ativo (--apenas-aprovados): {len(df)} registros selecionados."
        )

    return df.to_dict(orient="records")


def executar_verificacao_concorrente(
    registros: list[dict[str, Any]],
) -> pd.DataFrame:
    """Executa ``testar_url`` em paralelo respeitando o timeout global."""
    total = len(registros)
    print(f"Verificando {total} links com pool de {MAX_WORKERS} workers...")

    resultados: list[dict[str, str]] = []
    concluidos_ids: set[str] = set()
    executor = ThreadPoolExecutor(max_workers=MAX_WORKERS)
    futuros = {executor.submit(testar_url, reg): reg for reg in registros}

    try:
        for i, futuro in enumerate(
            as_completed(futuros, timeout=TIMEOUT_GLOBAL_EXECUCAO), start=1
        ):
            res = futuro.result()
            resultados.append(res)
            concluidos_ids.add(res["id_ref"])
            if i % 25 == 0 or i == total:
                print(f"Progresso: {i}/{total} links verificados...")
    except FuturesTimeoutError:
        pendentes = [
            reg for reg in registros if reg.get("id_ref") not in concluidos_ids
        ]
        print(
            f"[AVISO] Limite global de {TIMEOUT_GLOBAL_EXECUCAO}s atingido. "
            f"Encerrando {len(pendentes)} link(s) preso(s)..."
        )
        for reg in pendentes:
            titulo = str(reg.get("titulo", ""))
            resultados.append(
                {
                    "id_ref": str(reg.get("id_ref", "")),
                    "origem_dados": str(reg.get("origem_dados", "N/A"))
                    or "N/A",
                    "status_triagem": str(reg.get("status_triagem", "N/A"))
                    or "N/A",
                    "titulo": titulo[:65]
                    + ("..." if len(titulo) > 65 else ""),
                    "url": str(reg.get("doi_ou_url", "")).strip(),
                    "situacao": "TIMEOUT GLOBAL (servidor não respondeu)",
                    "codigo_http": "—",
                }
            )
    finally:
        executor.shutdown(wait=False, cancel_futures=True)

    return pd.DataFrame(resultados).sort_values(by="id_ref")


def gerar_relatorio_markdown(
    df_res: pd.DataFrame, nome_arquivo_auditado: str
) -> None:
    """Grava o relatório estruturado de verificação em ``logs/relatorio_links.md``."""
    agora = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")

    total = len(df_res)
    ok_mask = df_res["situacao"].str.startswith("OK")
    total_ok = int(ok_mask.sum())
    problemas = df_res[~ok_mask].copy()

    status_geral = (
        "✅ TODOS OS LINKS ACESSÍVEIS"
        if problemas.empty
        else f"⚠️ {len(problemas)} LINK(S) PARA REVISÃO"
    )

    linhas = [
        "# Relatório de Auditoria de Links e DOIs",
        "",
        f"- **Data/Hora da Execução:** `{agora}`",
        f"- **Arquivos Auditados:** `dados/{nome_arquivo_auditado}` + `dados/02_triagem_decisao.csv`",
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

    salvar_texto_atomico("\n".join(linhas) + "\n", RELATORIO_LOG_MD)
    print(f"[LOG] Relatório Markdown salvo em '{RELATORIO_LOG_MD}'.")


def main() -> None:
    """Orquestra a auditoria concorrente de links/DOIs e gera o relatório."""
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
    args = parser.parse_args()

    arq_01, arq_triagem = resolver_arquivos_alvo(args.arquivo)
    if not arq_01.exists():
        print(f"[ERRO] Arquivo não encontrado: {arq_01}")
        return

    print(f"Lendo registros de: {arq_01.name}...")
    registros = carregar_registros_alvo(
        arq_01=arq_01,
        arq_triagem=arq_triagem,
        apenas_aprovados=args.apenas_aprovados,
    )

    if not registros:
        print("Nenhum registro encontrado para verificação.")
        return

    df_res = executar_verificacao_concorrente(registros)
    gerar_relatorio_markdown(df_res, arq_01.name)

    ok_count = int(df_res["situacao"].str.startswith("OK").sum())
    print(
        f"=== Auditoria de links concluída: {ok_count}/{len(registros)} válidos ==="
    )


if __name__ == "__main__":
    main()
