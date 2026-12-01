from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
import pandas as pd
import requests

# Caminhos dos arquivos relativos à raiz do repositório
DIRETORIO_RAIZ = Path(__file__).resolve().parent.parent
ARQUIVO_BRUTO = DIRETORIO_RAIZ / "dados" / "01_identificacao_bruta.csv"
RELATORIO_SAIDA = DIRETORIO_RAIZ / "relatorio_links_quebrados.csv"

# Cabeçalhos para simular um navegador real e evitar bloqueios de portais acadêmicos
HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
}

TIMEOUT_SEGUNDOS = 12
MAX_WORKERS = 10  # Número de verificações simultâneas


def testar_url(registro: dict) -> dict:
    """Testa a disponibilidade de um DOI ou URL individual."""
    id_ref = registro.get("id_ref", "")
    titulo = registro.get("titulo", "")
    status_triagem = registro.get("status_triagem", "")
    url = str(registro.get("doi_ou_url", "")).strip()

    resultado = {
        "id_ref": id_ref,
        "status_triagem": status_triagem,
        "titulo": titulo[:60] + ("..." if len(titulo) > 60 else ""),
        "url": url,
        "situacao": "",
        "codigo_http": "",
    }

    # 1. Verifica se está vazio ou inválido
    if not url or url.upper() == "N/A" or url.lower() == "nan":
        resultado["situacao"] = "VAZIO / SEM LINK"
        return resultado

    if not url.startswith(("http://", "https://")):
        resultado["situacao"] = "FORMATO INVÁLIDO (falta http/https)"
        return resultado

    # 2. Tenta acessar a URL
    try:
        # Tenta HEAD primeiro por ser mais rápido
        resp = requests.head(
            url, headers=HEADERS, allow_redirects=True, timeout=TIMEOUT_SEGUNDOS
        )
        # Alguns portais acadêmicos bloqueiam HEAD (405 ou 403), então tentamos GET
        if resp.status_code in (403, 404, 405, 500):
            resp = requests.get(
                url,
                headers=HEADERS,
                allow_redirects=True,
                timeout=TIMEOUT_SEGUNDOS,
                stream=True,
            )
            resp.close()

        resultado["codigo_http"] = str(resp.status_code)

        if 200 <= resp.status_code < 400:
            resultado["situacao"] = "OK"
        elif resp.status_code == 403:
            resultado["situacao"] = "BLOQUEIO ANTI-BOT (403 - verificar manualmente)"
        elif resp.status_code == 404:
            resultado["situacao"] = "QUEBRADO (404 Not Found)"
        else:
            resultado["situacao"] = f"ERRO HTTP ({resp.status_code})"

    except requests.exceptions.Timeout:
        resultado["situacao"] = "TIMEOUT (demorou demais para responder)"
    except requests.exceptions.SSLError:
        resultado["situacao"] = "ERRO DE CERTIFICADO SSL"
    except requests.exceptions.ConnectionError:
        resultado["situacao"] = "ERRO DE CONEXÃO / DOMÍNIO INEXISTENTE"
    except Exception as erro:
        resultado["situacao"] = f"ERRO INESPERADO ({type(erro).__name__})"

    return resultado


def main():
    if not ARQUIVO_BRUTO.exists():
        print(f"[ERRO] Arquivo não encontrado: {ARQUIVO_BRUTO}")
        return

    print(f"Lendo registros de: {ARQUIVO_BRUTO.name}...")
    df = pd.read_csv(ARQUIVO_BRUTO, encoding="utf-8", dtype=str).fillna("")

    # DICA: Se quiser testar APENAS os aprovados na triagem, descomente a linha abaixo:
    # df = df[df["status_triagem"] == "Aprovado"]

    registros = df.to_dict(orient="records")
    total = len(registros)
    print(f"Verificando {total} links (isso pode levar alguns segundos)...\n")

    resultados = []
    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as executor:
        futuros = {executor.submit(testar_url, reg): reg for reg in registros}
        for i, futuro in enumerate(as_completed(futuros), start=1):
            res = futuro.result()
            resultados.append(res)
            if i % 25 == 0 or i == total:
                print(f"Progresso: {i}/{total} links verificados...")

    df_res = pd.DataFrame(resultados).sort_values(by="id_ref")
    problemas = df_res[df_res["situacao"] != "OK"]

    print("\n" + "=" * 60)
    print(f"RESUMO DA AUDITORIA DE LINKS ({total} analisados)")
    print("=" * 60)
    print(f"Links válidos (OK): {total - len(problemas)}")
    print(f"Registros que precisam de revisão: {len(problemas)}\n")

    if not problemas.empty:
        print("Lista de registros com pendências:")
        for _, row in problemas.iterrows():
            print(
                f"- [{row['id_ref']}] ({row['status_triagem']}) -> {row['situacao']} | URL: {row['url']}"
            )

        problemas.to_csv(RELATORIO_SAIDA, index=False, encoding="utf-8")
        print(f"\nRelatório detalhado salvo em: {RELATORIO_SAIDA.name}")
    else:
        print("Parabéns! Todos os links estão válidos e acessíveis.")


if __name__ == "__main__":
    main()

