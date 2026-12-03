from difflib import SequenceMatcher
import os
import re
import time
import unicodedata
import pandas as pd
import requests
from urllib.parse import quote_plus
import json

# Caminhos do repositório
ARQUIVO_ENTRADA = os.path.join("dados", "01_identificacao_bruta.csv")
ARQUIVO_SAIDA = os.path.join("dados", "01_identificacao_bruta_enriquecido.csv")
ARQUIVO_LOG = os.path.join("report", "log_enriquecimento_metadados.md")
ARQUIVO_BLACKLIST = os.path.join("protocolo", "blacklist_enriquecimento.json")

EMAIL_CONTATO = os.getenv("EMAIL_CONTATO", "").strip()
HEADERS = {
    "User-Agent": (
        f"RSL-PRISMA-Enricher/1.3 (mailto:{EMAIL_CONTATO};"
        " https://github.com)"
    )
}

LIMIAR_SIMILARIDADE = 0.80

CORE_API_KEY = os.getenv("CORE_API_KEY", "").strip()


def normalizar(texto: str) -> str:
    if not texto or pd.isna(texto):
        return ""
    nfkd = unicodedata.normalize("NFKD", str(texto).lower())
    sem_acento = "".join([c for c in nfkd if not unicodedata.combining(c)])
    return re.sub(r"[^a-z0-9\s]", "", sem_acento).strip()


def extrair_primeiro_sobrenome(autores: str) -> str:
    if not autores or pd.isna(autores):
        return ""
    primeiro_autor = str(autores).split(";")[0].strip()
    if "," in primeiro_autor:
        sobrenome = primeiro_autor.split(",")[0].strip()
    else:
        partes = primeiro_autor.split()
        sobrenome = partes[-1] if partes else ""
    return normalizar(sobrenome)


def extrair_titulo_principal(titulo: str) -> str:
    """Remove subtítulos após ':' ou ' - ' para buscas mais flexíveis."""
    partes = re.split(r":|\s-\s|\s–\s", titulo, maxsplit=1)
    principal = partes[0].strip()
    return principal if len(principal) >= 20 else titulo


def extrair_doi(link: str) -> str | None:
    if not link or pd.isna(link):
        return None
    match = re.search(r"(10\.\d{4,9}/[-._;()/:A-Za-z0-9]+)", str(link))
    return match.group(1) if match else None


def limpar_celula_md(texto: str) -> str:
    if not texto or pd.isna(texto) or str(texto).strip() in {"", "nan", "None"}:
        return "Vazio"
    return str(texto).replace("|", "\\|").replace("\n", " ").strip()


def carregar_blacklist() -> dict[str, str]:
    """Carrega os IDs bloqueados para evitar falsos positivos recorrentes."""
    if not os.path.exists(ARQUIVO_BLACKLIST):
        return {}
    with open(ARQUIVO_BLACKLIST, "r", encoding="utf-8") as f:
        dados = json.load(f)
    return dados.get("ids_bloqueados", {})
    

def calcular_similaridade(t1: str, t2: str) -> float:
    s1, s2 = normalizar(t1), normalizar(t2)
    if not s1 or not s2:
        return 0.0

    ratio = SequenceMatcher(None, s1, s2).ratio()

    # Trata títulos truncados ou sem subtítulo
    menor, maior = (s1, s2) if len(s1) < len(s2) else (s2, s1)
    if len(menor) >= 25 and maior.startswith(menor):
        ratio = max(ratio, 0.90)

    # Trata títulos bilíngues retornados pela API (ex: "Título PT / Title EN")
    palavras_1 = {p for p in s1.split() if len(p) > 2}
    palavras_2 = {p for p in s2.split() if len(p) > 2}
    if len(palavras_1) >= 4 and len(palavras_2) >= 4:
        intersecao = len(palavras_1.intersection(palavras_2))
        containment = intersecao / min(len(palavras_1), len(palavras_2))
        if containment >= 0.85:
            ratio = max(ratio, containment * 0.92)

    return ratio


def consultar_por_doi(doi: str) -> dict | None:
    url = f"https://api.crossref.org/works/{doi}"
    try:
        resp = requests.get(url, headers=HEADERS, timeout=15)
        if resp.status_code != 200:
            return None
        item = resp.json().get("message", {})
        containers = item.get("container-title") or []
        veiculo = containers[0] if containers else ""

        ano = None
        issued = item.get("issued", {}).get("date-parts", [])
        if issued and issued[0]:
            ano = issued[0][0]

        return {
            "fonte_api": "Crossref (DOI Direto)",
            "similaridade": 1.0,
            "veiculo": veiculo,
            "doi_ou_url": f"https://doi.org/{doi}",
            "ano": ano,
        }
    except requests.RequestException:
        return None


def consultar_openalex(titulo: str, sobrenome_autor: str = "") -> dict | None:
    url = "https://api.openalex.org/works"
    # Monta lista de tentativas em cascata (com autor -> só título -> título principal)
    queries = []
    if sobrenome_autor:
        queries.append((f"{titulo} {sobrenome_autor}".strip(), "OpenAlex"))
    queries.append((titulo, "OpenAlex (sem autor)"))

    titulo_curto = extrair_titulo_principal(titulo)
    if titulo_curto != titulo:
        queries.append((titulo_curto, "OpenAlex (título curto)"))

    for query, label_fonte in queries:
        params = {
            "search": query,
            "per-page": 5,
            "mailto": EMAIL_CONTATO,
        }
        try:
            resp = requests.get(url, params=params, headers=HEADERS, timeout=15)
            if resp.status_code != 200:
                continue
            resultados = resp.json().get("results", [])
            melhor_match = None
            maior_sim = 0.0

            for item in resultados:
                titulo_api = item.get("title") or ""
                sim = calcular_similaridade(titulo, titulo_api)
                if sim >= LIMIAR_SIMILARIDADE and sim > maior_sim:
                    local = item.get("primary_location") or {}
                    fonte = local.get("source") or {}
                    veiculo = fonte.get("display_name") or ""
                    doi = item.get("doi") or local.get("landing_page_url") or ""
                    ano = item.get("publication_year")

                    maior_sim = sim
                    melhor_match = {
                        "fonte_api": label_fonte,
                        "similaridade": sim,
                        "veiculo": veiculo,
                        "doi_ou_url": doi,
                        "ano": ano,
                    }
            if melhor_match:
                return melhor_match
        except requests.RequestException:
            continue

    return None


def consultar_crossref(titulo: str, sobrenome_autor: str = "") -> dict | None:
    url = "https://api.crossref.org/works"
    tentativas = []
    if sobrenome_autor:
        tentativas.append((titulo, sobrenome_autor, "Crossref"))
    tentativas.append((titulo, "", "Crossref (sem autor)"))

    titulo_curto = extrair_titulo_principal(titulo)
    if titulo_curto != titulo:
        tentativas.append((titulo_curto, "", "Crossref (título curto)"))

    for q_titulo, q_autor, label_fonte in tentativas:
        params = {
            "query.title": q_titulo,
            "rows": 5,
            "mailto": EMAIL_CONTATO,
        }
        if q_autor:
            params["query.author"] = q_autor

        try:
            resp = requests.get(url, params=params, headers=HEADERS, timeout=15)
            if resp.status_code != 200:
                continue
            itens = resp.json().get("message", {}).get("items", [])
            melhor_match = None
            maior_sim = 0.0

            for item in itens:
                titulos_api = item.get("title") or []
                if not titulos_api:
                    continue
                titulo_api = titulos_api[0]
                sim = calcular_similaridade(titulo, titulo_api)
                if sim >= LIMIAR_SIMILARIDADE and sim > maior_sim:
                    containers = item.get("container-title") or []
                    veiculo = containers[0] if containers else ""
                    doi_raw = item.get("DOI") or ""
                    doi = f"https://doi.org/{doi_raw}" if doi_raw else ""

                    ano = None
                    issued = item.get("issued", {}).get("date-parts", [])
                    if issued and issued[0]:
                        ano = issued[0][0]

                    maior_sim = sim
                    melhor_match = {
                        "fonte_api": label_fonte,
                        "similaridade": sim,
                        "veiculo": veiculo,
                        "doi_ou_url": doi,
                        "ano": ano,
                    }
            if melhor_match:
                return melhor_match
        except requests.RequestException:
            continue

    return None


def consultar_semantic_scholar(titulo: str) -> dict | None:
    """Consulta a API pública do Semantic Scholar (útil para anais e PDFs sem DOI)."""
    url = "https://api.semanticscholar.org/graph/v1/paper/search"
    params = {
        "query": titulo,
        "limit": 5,
        "fields": "title,year,venue,externalIds,url,openAccessPdf",
    }
    try:
        # Respeita o rate limit público de 1 req/segundo do Semantic Scholar
        time.sleep(1.1)
        resp = requests.get(url, params=params, headers=HEADERS, timeout=15)
        if resp.status_code != 200:
            return None

        resultados = resp.json().get("data", [])
        melhor_match = None
        maior_sim = 0.0

        for item in resultados:
            titulo_api = item.get("title") or ""
            sim = calcular_similaridade(titulo, titulo_api)
            if sim >= LIMIAR_SIMILARIDADE and sim > maior_sim:
                veiculo = item.get("venue") or ""
                ext_ids = item.get("externalIds") or {}
                doi_raw = ext_ids.get("DOI")
                pdf_info = item.get("openAccessPdf") or {}

                if doi_raw:
                    link = f"https://doi.org/{doi_raw}"
                elif pdf_info.get("url"):
                    link = pdf_info["url"]
                else:
                    link = item.get("url") or ""

                ano = item.get("year")

                maior_sim = sim
                melhor_match = {
                    "fonte_api": "Semantic Scholar",
                    "similaridade": sim,
                    "veiculo": veiculo,
                    "doi_ou_url": link,
                    "ano": ano,
                }
        return melhor_match
    except requests.RequestException:
        return None


def consultar_core(titulo: str, sobrenome_autor: str = "") -> dict | None:
    """Consulta a API v3 do CORE (repositórios institucionais, teses e anais)."""
    if not CORE_API_KEY:
        return None

    url = "https://api.core.ac.uk/v3/search/works"
    headers_core = {
        **HEADERS,
        "Authorization": f"Bearer {CORE_API_KEY}",
    }

    # Busca primeiro com título e autor; depois apenas pelo título
    queries = []
    if sobrenome_autor:
        queries.append((f'title:"{titulo}" AND authors:"{sobrenome_autor}"', "CORE"))
    queries.append((f'title:"{titulo}"', "CORE (sem autor)"))

    for q_str, label_fonte in queries:
        params = {
            "q": q_str,
            "limit": 5,
        }
        try:
            # Pausa leve para respeitar o rate limit do plano gratuito
            time.sleep(0.6)
            resp = requests.get(url, params=params, headers=headers_core, timeout=15)
            if resp.status_code != 200:
                continue

            resultados = resp.json().get("results", [])
            melhor_match = None
            maior_sim = 0.0

            for item in resultados:
                titulo_api = item.get("title") or ""
                sim = calcular_similaridade(titulo, titulo_api)
                if sim >= LIMIAR_SIMILARIDADE and sim > maior_sim:
                    # Tenta extrair o nome do repositório ou revista
                    journals = item.get("journals") or []
                    repos = item.get("dataProviders") or []
                    if journals and journals[0].get("title"):
                        veiculo = journals[0]["title"]
                    elif repos and repos[0].get("name"):
                        veiculo = repos[0]["name"]
                    else:
                        veiculo = item.get("publisher") or ""

                    # Prioriza DOI, depois URL de download (PDF), depois link do repositório
                    doi_raw = item.get("doi") or ""
                    links_arr = item.get("links") or []
                    url_repo = next(
                        (l.get("url") for l in links_arr if l.get("type") == "display"),
                        ""
                    )

                    if doi_raw:
                        link = doi_raw if doi_raw.startswith("http") else f"https://doi.org/{doi_raw}"
                    elif item.get("downloadUrl"):
                        link = item["downloadUrl"]
                    else:
                        link = url_repo

                    ano = item.get("yearPublished")

                    maior_sim = sim
                    melhor_match = {
                        "fonte_api": label_fonte,
                        "similaridade": sim,
                        "veiculo": veiculo,
                        "doi_ou_url": link,
                        "ano": ano,
                    }
            if melhor_match:
                return melhor_match
        except requests.RequestException:
            continue

    return None


def mesclar_match(atual: dict | None, novo: dict | None) -> dict | None:
    """Combina metadados complementares entre diferentes APIs."""
    if not novo:
        return atual
    if not atual:
        return novo

    fontes = atual["fonte_api"]
    if not atual.get("veiculo") and novo.get("veiculo"):
        atual["veiculo"] = novo["veiculo"]
    if novo["fonte_api"] not in fontes:
        fontes += f" + {novo['fonte_api']}"
    if not atual.get("doi_ou_url") and novo.get("doi_ou_url"):
        atual["doi_ou_url"] = novo["doi_ou_url"]
    if novo["fonte_api"] not in fontes:
        fontes += f" + {novo['fonte_api']}"
    if not atual.get("ano") and novo.get("ano"):
        atual["ano"] = novo["ano"]
    atual["fonte_api"] = fontes
    return atual


def main():
    if not os.path.exists(ARQUIVO_ENTRADA):
        raise FileNotFoundError(f"Arquivo não encontrado: {ARQUIVO_ENTRADA}")
    df = pd.read_csv(ARQUIVO_ENTRADA, dtype=str)
    df_out = df.copy()
    alteracoes = []
    nao_encontrados = []
    total_consultados = 0
    blacklist = carregar_blacklist()
    print("Iniciando auditoria via DOI, OpenAlex, Crossref e Semantic Scholar...\n")
    for idx, row in df_out.iterrows():
        id_ref = row["id_ref"]

        if id_ref in blacklist:
            print(f"[{id_ref}] Ignorado (Blacklist): {blacklist[id_ref]}")
            continue

        titulo = str(row["titulo"]).strip()
        autores = str(row.get("autores", "")).strip()
        sobrenome = extrair_primeiro_sobrenome(autores)
        veiculo_atual = ( str(row["veiculo_publicacao"]).strip() if pd.notna(row["veiculo_publicacao"]) else "")
        link_atual = (str(row["doi_ou_url"]).strip() if pd.notna(row["doi_ou_url"]) else "" )
        ano_atual = str(row["ano"]).strip() if pd.notna(row["ano"]) else ""
        precisa_veiculo = veiculo_atual.lower() in {"", "google scholar", "scielo", "capes", "não informado", "nan"}
        precisa_link = link_atual in {"", "nan", "None"}
        precisa_ano = ano_atual in {"", "XXXX", "nan", "None"}
        if not (precisa_veiculo or precisa_link or precisa_ano):
            continue
        if "codificação corrompida" in titulo.lower() or len(titulo) < 10:
            continue
        total_consultados += 1
        print(f"[{id_ref}] Buscando: {titulo[:65]}...")
        match = None
        apis_consultadas = []

        # 1. Busca exata por DOI existente
        doi_existente = extrair_doi(link_atual)
        if doi_existente:
            apis_consultadas.append("Crossref (DOI)")
            match = mesclar_match(match, consultar_por_doi(doi_existente))

        # 2. OpenAlex (com fallback sem autor e título curto)
        if not match or (precisa_veiculo and not match.get("veiculo")) or (precisa_link and not match.get("doi_ou_url")):
            apis_consultadas.append("OpenAlex")
            match = mesclar_match(match, consultar_openalex(titulo, sobrenome))
    
        # 3. Crossref (com fallback sem autor e título curto)
        if not match or (precisa_veiculo and not match.get("veiculo")) or (precisa_link and not match.get("doi_ou_url")):
            apis_consultadas.append("Crossref")
            match = mesclar_match(match, consultar_crossref(titulo, sobrenome))
    
        # 4. Semantic Scholar (acionado apenas se ainda faltar informação)
        if not match or (precisa_veiculo and not match.get("veiculo")) or (precisa_link and not match.get("doi_ou_url")):
            apis_consultadas.append("Semantic Scholar")
            match = mesclar_match(match, consultar_semantic_scholar(titulo))
    
        # 5. CORE API (repositórios institucionais e literatura cinzenta)
        if CORE_API_KEY and (not match or (precisa_veiculo and not match.get("veiculo")) or (precisa_link and not match.get("doi_ou_url"))):
            apis_consultadas.append("CORE")
            match = mesclar_match(match, consultar_core(titulo, sobrenome))

        
        enriquecido = False
        if match:
            campos_atualizados = []
            if precisa_veiculo and match.get("veiculo"):
                df_out.at[idx, "veiculo_publicacao"] = match["veiculo"]
                campos_atualizados.append(f"Veículo: {veiculo_atual or 'Vazio'} → {match['veiculo']}")
            if precisa_link and match.get("doi_ou_url"):
                df_out.at[idx, "doi_ou_url"] = match["doi_ou_url"]
                campos_atualizados.append(f"Link: {match['doi_ou_url']}")
            if precisa_ano and match.get("ano"):
                ano_int = str(int(float(match["ano"])))
                df_out.at[idx, "ano"] = ano_int
                campos_atualizados.append(f"Ano: {ano_int}")
            if campos_atualizados:
                enriquecido = True
                alteracoes.append({
                    "id_ref": id_ref,
                    "status": row["status_triagem"],
                    "fonte": match["fonte_api"],
                    "sim": f"{match['similaridade']*100:.1f}%",
                    "detalhes": " ; ".join(campos_atualizados),
                })
            print(f"   -> Atualizado ({match['fonte_api']}): {campos_atualizados}")
        if not enriquecido:
            query_scholar = quote_plus(f'"{titulo}" {sobrenome}'.strip())
            url_scholar = f"https://scholar.google.com/scholar?q={query_scholar}"

            nao_encontrados.append({
                "id_ref": id_ref,
                "titulo": limpar_celula_md(titulo),
                "autores": limpar_celula_md(autores),
                "veiculo_publicacao": limpar_celula_md(veiculo_atual),
                "apis_consultadas": ", ".join(apis_consultadas),
                "link_busca": f"[Buscar no Scholar]({url_scholar})",
            })
        time.sleep(0.2)

    if alteracoes:
        df_out.to_csv(ARQUIVO_SAIDA, index=False, encoding="utf-8")
        print(f"\nArquivo enriquecido salvo em: {ARQUIVO_SAIDA}")
    else:
        print("\nNenhuma alteração encontrada. O arquivo enriquecido não foi gerado.")

    os.makedirs(os.path.dirname(ARQUIVO_LOG), exist_ok=True)
    with open(ARQUIVO_LOG, "w", encoding="utf-8") as f:
        f.write("# Log de Enriquecimento Automático de Metadados\n\n")
        f.write(f"- Limiar de similaridade utilizado: {LIMIAR_SIMILARIDADE*100:.0f}%\n")
        f.write(f"- Registros incompletos consultados: {total_consultados}\n")
        f.write(f"- Registros enriquecidos com sucesso: {len(alteracoes)}\n")
        f.write(f"- Registros pendentes (consulta manual): {len(nao_encontrados)}\n")
        f.write(f"- Arquivo gerado: {ARQUIVO_SAIDA if alteracoes else 'Nenhum (sem alterações)'}\n\n")
        f.write("## 1. Registros Enriquecidos Automaticamente\n\n")
        f.write("| ID | Status Triagem | Fonte API | Similaridade | Campos Atualizados |\n")
        f.write("| --- | --- | --- | --- | --- |\n")
        for item in alteracoes:
            f.write(
                f"| {item['id_ref']} | {item['status']} | {item['fonte']} |"
                f" {item['sim']} | {item['detalhes']} |\n"
            )
        f.write("\n## 2. Registros Não Determinados (Base para Consulta Manual)\n\n")
        f.write("| id_ref | titulo | autores | veiculo_publicacao | fonte_api_consultada | busca_rapida |\n")
        f.write("| --- | --- | --- | --- | --- | --- |\n")
        for item in nao_encontrados:
            f.write(
                f"| {item['id_ref']} | {item['titulo']} | {item['autores']} |"
                f" {item['veiculo_publicacao']} | {item['apis_consultadas']} | {item['link_busca']}  |\n"
            )
    
    print(f"Concluído! {len(alteracoes)}/{total_consultados} registros enriquecidos.")
    print(f"Revise o log em: {ARQUIVO_LOG}")

if __name__ == "__main__":
    main()
