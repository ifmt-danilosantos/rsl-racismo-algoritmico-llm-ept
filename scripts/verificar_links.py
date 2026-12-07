import json
import re
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote
import pandas as pd
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

# Caminhos dos arquivos relativos à raiz do repositório
DIRETORIO_RAIZ = Path(__file__).resolve().parent.parent
DATAPACKAGE_PATH = DIRETORIO_RAIZ / "datapackage.json"
ARQUIVO_BRUTO_PADRAO = DIRETORIO_RAIZ / "dados" / "01_identificacao_bruta.csv"
ARQUIVO_TRIAGEM_PADRAO = DIRETORIO_RAIZ / "dados" / "02_triagem_decisao.csv"
PASTA_LOGS = DIRETORIO_RAIZ / "logs"
RELATORIO_LOG_MD = PASTA_LOGS / "relatorio_links.md"

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "pt-BR,pt;q=0.9,en-US;q=0.8,en;q=0.7",
}

TIMEOUT_SEGUNDOS = 12
MAX_WORKERS = 8  # Equilíbrio entre velocidade e prevenção de rate-limit (HTTP 429)


def resolver_caminhos_datapackage() -> tuple[Path, Path]:
    """Lê os caminhos de 01_identificacao_bruta e 02_triagem_decisao do datapackage.json."""
    arq_bruto = ARQUIVO_BRUTO_PADRAO
    arq_triagem = ARQUIVO_TRIAGEM_PADRAO

    if DATAPACKAGE_PATH.exists():
        try:
            dp = json.loads(DATAPACKAGE_PATH.read_text(encoding="utf-8"))
            for res in dp.get("resources", []):
                nome = res.get("name", "")
                caminho = res.get("path", "")
                if nome == "01_identificacao_bruta" and caminho:
                    arq_bruto = DIRETORIO_RAIZ / caminho
                elif nome == "02_triagem_decisao" and caminho:
                    arq_triagem = DIRETORIO_RAIZ / caminho
        except Exception:
            pass

    return arq_bruto, arq_triagem


def criar_sessao_http() -> requests.Session:
    """Cria sessão HTTP com política de retentativas para falhas transitórias."""
    sessao = requests.Session()
    retry = Retry(
        total=2,
        backoff_factor=1.0,
        status_forcelist=[429, 502, 503, 504],
        allowed_methods=["HEAD", "GET"],
    )
    adapter = HTTPAdapter(max_retries=retry, pool_connections=MAX_WORKERS, pool_maxsize=MAX_WORKERS)
    sessao.mount("http://", adapter)
    sessao.mount("https://", adapter)
    sessao.headers.update(HEADERS)
    return sessao


def verificar_doi_crossref(sessao: requests.Session, url: str) -> bool:
    """Confirma via API da Crossref se um DOI bloqueado por anti-bot (403) existe oficialmente."""
    match = re.search(r"doi\.org/(10\.\d{4,9}/.+)$", url, flags=re.IGNORECASE)
    if not match:
        return False
    doi = match.group(1)
    api_url = f"https://api.crossref.org/works/{quote(doi, safe='')}"
    try:
        resp = sessao.head(api_url, timeout=8)
        return resp.status_code == 200
    except Exception:
        return False


def testar_url(sessao: requests.Session, registro: dict) -> dict:
    """Testa a disponibilidade de um DOI ou URL individual."""
    id_ref = registro.get("id_ref", "")
    titulo = registro.get("titulo", "")
    status_triagem = registro.get("status_triagem", "N/A") or "N/A"
    origem_dados = registro.get("origem_dados", "N/A") or "N/A"
    url = str(registro.get("doi_ou_url", "")).strip()

    resultado = {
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
        resp = sessao.head(url, allow_redirects=True, timeout=TIMEOUT_SEGUNDOS)
        if resp.status_code in (403, 404, 405, 500):
            resp = sessao.get(
                url,
                allow_redirects=True,
                timeout=TIMEOUT_SEGUNDOS,
                stream=True,
            )
            resp.close()

        resultado["codigo_http"] = str(resp.status_code)

        if 200 <= resp.status_code < 400:
            resultado["situacao"] = "OK"
        elif resp.status_code == 403:
            if "doi.org/" in url.lower() and verificar_doi_crossref(sessao, url):
                resultado["situacao"] = "OK (DOI validado via Crossref; portal bloqueia bot 403)"
            else:
                resultado["situacao"] = "BLOQUEIO ANTI-BOT (403 - verificar manualmente)"
        elif resp.status_code == 404:
            resultado["situacao"] = "QUEBRADO (404 Not Found)"
        else:
            resultado["situacao"] = f"ERRO HTTP ({resp.status_code})"

    except requests.exceptions.Timeout:
        if "doi.org/" in url.lower() and verificar_doi_crossref(sessao, url):
            resultado["situacao"] = "OK (DOI validado via Crossref; portal lento)"
        else:
            resultado["situacao"] = "TIMEOUT (demorou demais para responder)"
    except requests.exceptions.SSLError:
        resultado["situacao"] = "ERRO DE CERTIFICADO SSL"
    except requests.exceptions.ConnectionError:
        resultado["situacao"] = "ERRO DE CONEXÃO / DOMÍNIO INEXISTENTE"
    except Exception as erro:
        resultado["situacao"] = f"ERRO INESPERADO ({type(erro).__name__})"

    return resultado


def gerar_relatorio_markdown(df_res: pd.DataFrame) -> None:
    """Salva o relatório estruturado de verificação de links em logs/relatorio_links.md."""
    PASTA_LOGS.mkdir(parents=True, exist_ok=True)
    agora = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")

    total = len(df_res)
    ok_mask = df_res["situacao"].str.startswith("OK")
    total_ok = int(ok_mask.sum())
    problemas = df_res[~ok_mask].copy()

    status_geral = "✅ TODOS OS LINKS ACESSÍVEIS" if problemas.empty else f"⚠️ {len(problemas)} LINK(S) PARA REVISÃO"

    linhas = [
        "# Relatório de Auditoria de Links e DOIs",
        "",
        f"- **Data/Hora da Execução:** `{agora}`",
        "- **Arquivos Auditados:** `dados/01_identificacao_bruta.csv` + `dados/02_triagem_decisao.csv`",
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
        # Ordena colocando 'Aprovado' no topo por prioridade
        problemas["prioridade"] = problemas["status_triagem"].apply(lambda s: 0 if s == "Aprovado" else 1)
        problemas = problemas.sort_values(by=["prioridade", "id_ref"])

        linhas.extend([
            "## 2. Registros com Pendências de Acesso",
            "",
            "| ID | Origem | Triagem | Situação | HTTP | URL |",
            "| :--- | :---: | :---: | :--- | :---: | :--- |",
        ])
        for _, row in problemas.iterrows():
            url_fmt = row["url"] if row["url"] else "—"
            linhas.append(
                f"| `{row['id_ref']}` | {row['origem_dados']} | {row['status_triagem']} | "
                f"{row['situacao']} | `{row['codigo_http']}` | {url_fmt} |"
            )
        linhas.append("")
    else:
        linhas.extend([
            "## 2. Registros com Pendências de Acesso",
            "",
            "Nenhum link quebrado ou ausente detectado. Todos os identificadores estão acessíveis.",
            "",
        ])

    RELATORIO_LOG_MD.write_text("\n".join(linhas), encoding="utf-8")
    print(f"[LOG] Relatório Markdown salvo em '{RELATORIO_LOG_MD}'.")


def main():
    arq_bruto, arq_triagem = resolver_caminhos_datapackage()

    if not arq_bruto.exists():
        print(f"[ERRO] Arquivo não encontrado: {arq_bruto}")
        return

    print(f"Lendo registros de: {arq_bruto.name}...")
    df = pd.read_csv(arq_bruto, sep=",", encoding="utf-8", dtype=str).fillna("")
    df["id_ref"] = df["id_ref"].str.strip()

    # Enriquece com status_triagem de 02_triagem_decisao.csv para priorização no relatório
    if arq_triagem.exists():
        df_triagem = pd.read_csv(arq_triagem, sep=",", encoding="utf-8", dtype=str).fillna("")
        if {"id_ref", "status_triagem"}.issubset(df_triagem.columns):
            df_triagem["id_ref"] = df_triagem["id_ref"].str.strip()
            df = df.merge(df_triagem[["id_ref", "status_triagem"]], on="id_ref", how="left")
            df["status_triagem"] = df["status_triagem"].fillna("N/A")

    registros = df.to_dict(orient="records")
    total = len(registros)
    print(f"Verificando {total} links com pool de {MAX_WORKERS} workers...\n")

    sessao = criar_sessao_http()
    resultados = []
    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as executor:
        futuros = {executor.submit(testar_url, sessao, reg): reg for reg in registros}
        for i, futuro in enumerate(as_completed(futuros), start=1):
            res = futuro.result()
            resultados.append(res)
            if i % 25 == 0 or i == total:
                print(f"Progresso: {i}/{total} links verificados...")

    df_res = pd.DataFrame(resultados).sort_values(by="id_ref")
    gerar_relatorio_markdown(df_res)

    ok_count = int(df_res["situacao"].str.startswith("OK").sum())
    print(f"\n=== Auditoria de links concluída: {ok_count}/{total} válidos ===")


if __name__ == "__main__":
    main()
