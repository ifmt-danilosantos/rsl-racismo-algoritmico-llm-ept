import argparse
from pathlib import Path
import re
import time
import unicodedata
import pandas as pd
import requests

DIRETORIO_RAIZ = Path(__file__).resolve().parents[2]
ARQUIVO_SAIDA = DIRETORIO_RAIZ / "dados" / "01_identificacao_bruta.csv"

COLUNAS_01 = [
    "id_ref",
    "base_busca",
    "string_busca",
    "titulo",
    "autores",
    "ano",
    "veiculo_publicacao",
    "doi_ou_url",
]

HEADERS = {
    "User-Agent": "RSL-PRISMA-OpenScience/2.0 (mailto:pesquisa-rsl@example.org)"
}


def limpar_texto(texto: str) -> str:
    if not texto:
        return ""
    limpo = re.sub(r"<[^>]+>", " ", str(texto))
    limpo = re.sub(r"[\r\n\t]+", " ", limpo)
    limpo = re.sub(r"\s{2,}", " ", limpo)
    return limpo.strip()


def normalizar_chave_dedup(titulo: str) -> str:
    nfkd = unicodedata.normalize("NFKD", str(titulo).lower())
    sem_acento = "".join(c for c in nfkd if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]", "", sem_acento)


def obter_proximo_indice(df: pd.DataFrame) -> int:
    if df.empty or "id_ref" not in df.columns:
        return 1
    numeros = [int(m[0]) for val in df["id_ref"] if (m := re.findall(r"\d+", str(val)))]
    return (max(numeros) + 1) if numeros else 1


def consultar_openalex(query: str, ano_inicio: int, ano_fim: int, limite: int) -> list[dict]:
    """Consulta a API aberta do OpenAlex."""
    url = "https://api.openalex.org/works"
    params = {
        "search": query,
        "filter": f"publication_year:{ano_inicio}-{ano_fim}",
        "per-page": min(limite, 200),
    }
    resp = requests.get(url, params=params, headers=HEADERS, timeout=25)
    resp.raise_for_status()
    dados = resp.json()

    resultados = []
    for item in dados.get("results", [])[:limite]:
        titulo = limpar_texto(item.get("title") or item.get("display_name") or "")
        if not titulo:
            continue

        autores_lista = [
            limpar_texto(a.get("author", {}).get("display_name", ""))
            for a in item.get("authorships", [])
            if a.get("author", {}).get("display_name")
        ]
        autores = "; ".join(autores_lista) if autores_lista else "N/A"
        ano = str(item.get("publication_year") or "XXXX")

        primary_loc = item.get("primary_location") or {}
        source = primary_loc.get("source") or {}
        veiculo = limpar_texto(source.get("display_name") or "N/A")

        doi = item.get("doi") or ""
        landing = primary_loc.get("landing_page_url") or item.get("id") or "N/A"
        link = doi if doi else landing

        resultados.append({
            "base_busca": "OpenAlex API",
            "titulo": titulo,
            "autores": autores,
            "ano": ano,
            "veiculo_publicacao": veiculo,
            "doi_ou_url": link,
        })

    return resultados


def consultar_crossref(query: str, ano_inicio: int, ano_fim: int, limite: int) -> list[dict]:
    """Consulta a API aberta da Crossref."""
    url = "https://api.crossref.org/works"
    params = {
        "query.bibliographic": query,
        "filter": f"from-pub-date:{ano_inicio}-01-01,until-pub-date:{ano_fim}-12-31",
        "rows": min(limite, 200),
    }
    resp = requests.get(url, params=params, headers=HEADERS, timeout=25)
    resp.raise_for_status()
    dados = resp.json()

    resultados = []
    for item in dados.get("message", {}).get("items", [])[:limite]:
        titulos = item.get("title") or []
        titulo = limpar_texto(titulos[0]) if titulos else ""
        if not titulo:
            continue

        autores_lista = []
        for au in item.get("author", []):
            nome = f"{au.get('given', '')} {au.get('family', '')}".strip()
            if nome:
                autores_lista.append(limpar_texto(nome))
        autores = "; ".join(autores_lista) if autores_lista else "N/A"

        date_parts = (
            item.get("published-print", {}).get("date-parts")
            or item.get("published-online", {}).get("date-parts")
            or item.get("issued", {}).get("date-parts")
            or [[]]
        )
        ano = str(date_parts[0][0]) if date_parts and date_parts[0] else "XXXX"

        container = item.get("container-title") or []
        veiculo = limpar_texto(container[0]) if container else "N/A"

        doi = item.get("DOI", "")
        link = f"https://doi.org/{doi}" if doi else (item.get("URL") or "N/A")

        resultados.append({
            "base_busca": "Crossref API",
            "titulo": titulo,
            "autores": autores,
            "ano": ano,
            "veiculo_publicacao": veiculo,
            "doi_ou_url": link,
        })

    return resultados


def main():
    parser = argparse.ArgumentParser(
        description="Executa busca bibliográfica em OpenAlex e/ou Crossref e anexa em 01_identificacao_bruta.csv."
    )
    parser.add_argument("--string", required=True, help="Termos ou string de busca.")
    parser.add_argument("--fonte", choices=["openalex", "crossref", "ambas"], default="ambas")
    parser.add_argument("--ano-inicio", type=int, default=2016)
    parser.add_argument("--ano-fim", type=int, default=2026)
    parser.add_argument("--limite", type=int, default=50, help="Máximo de registros por API.")
    args = parser.parse_args()

    coletados = []
    if args.fonte in {"openalex", "ambas"}:
        print(f"Consultando OpenAlex ({args.ano_inicio}-{args.ano_fim})...")
        coletados.extend(consultar_openalex(args.string, args.ano_inicio, args.ano_fim, args.limite))
        time.sleep(0.5)

    if args.fonte in {"crossref", "ambas"}:
        print(f"Consultando Crossref ({args.ano_inicio}-{args.ano_fim})...")
        coletados.extend(consultar_crossref(args.string, args.ano_inicio, args.ano_fim, args.limite))

    if ARQUIVO_SAIDA.exists():
        df_atual = pd.read_csv(ARQUIVO_SAIDA, dtype=str).fillna("")
    else:
        ARQUIVO_SAIDA.parent.mkdir(parents=True, exist_ok=True)
        df_atual = pd.DataFrame(columns=COLUNAS_01)

    chaves_existentes = {normalizar_chave_dedup(t) for t in df_atual.get("titulo", []) if t}
    prox_id = obter_proximo_indice(df_atual)

    novas_linhas = []
    ignorados = 0

    for item in coletados:
        chave_tit = normalizar_chave_dedup(item["titulo"])
        if chave_tit in chaves_existentes:
            ignorados += 1
            continue

        novas_linhas.append({
            "id_ref": f"REF{prox_id:03d}",
            "base_busca": item["base_busca"],
            "string_busca": args.string.strip(),
            "titulo": item["titulo"],
            "autores": item["autores"],
            "ano": item["ano"],
            "veiculo_publicacao": item["veiculo_publicacao"],
            "doi_ou_url": item["doi_ou_url"],
        })
        chaves_existentes.add(chave_tit)
        prox_id += 1

    if novas_linhas:
        df_final = pd.concat([df_atual, pd.DataFrame(novas_linhas)], ignore_index=True)
        df_final.to_csv(ARQUIVO_SAIDA, index=False, encoding="utf-8")

    print(f"\n[BUSCA API] Concluída!")
    print(f"  - Total retornado pelas APIs: {len(coletados)}")
    print(f"  - Novos registros anexados em 01_identificacao_bruta.csv: {len(novas_linhas)}")
    print(f"  - Ignorados (já existentes): {ignorados}")


if __name__ == "__main__":
    main()
