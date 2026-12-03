import os
import re
import time
import urllib.parse
import pandas as pd
import requests

# Caminhos dos arquivos
ARQUIVO_ENTRADA = os.path.join("dados", "01_identificacao_bruta_enriquecido.csv")
ARQUIVO_SAIDA = os.path.join("dados", "01_identificacao_completa.csv")

EMAIL_CONTATO = os.getenv("EMAIL_CONTATO", "").strip()

# Cabeçalho educado para as APIs (Polite Pool do OpenAlex e CrossRef)
HEADERS = {
    "User-Agent": f"RSL-EPT-Bot/1.0 (https://github.com; mailto:{EMAIL_CONTATO}"
}

# Cabeçalho simulando navegador comum para evitar bloqueios simples em repositórios institucionais (OJS, DSpace, CORE)
HEADERS_WEB = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "pt-BR,pt;q=0.9,en-US;q=0.8,en;q=0.7"
}


def limpar_texto(texto: str) -> str:
    """Remove tags HTML, quebras de linha e espaços extras para não quebrar o CSV."""
    if not texto or not isinstance(texto, str):
        return ""
    texto = re.sub(r"<[^>]+>", " ", texto)  # Remove tags JATS/HTML comuns no CrossRef
    texto = re.sub(r"\s+", " ", texto).strip()
    return texto


def extrair_doi(doi_ou_url: str) -> str:
    """Extrai o padrão 10.xxxx/... de URLs ou strings de DOI."""
    if not isinstance(doi_ou_url, str):
        return ""
    match = re.search(r"(10\.\d{4,9}/[-._;()/:A-Za-z0-9]+)", doi_ou_url)
    return match.group(1) if match else ""


def reconstruir_abstract_openalex(inverted_index: dict) -> str:
    """Reconstrói o resumo a partir do abstract_inverted_index da OpenAlex."""
    if not inverted_index or not isinstance(inverted_index, dict):
        return ""
    palavras_pos = []
    for palavra, posicoes in inverted_index.items():
        for pos in posicoes:
            palavras_pos.append((pos, palavra))
    palavras_pos.sort(key=lambda x: x[0])
    return limpar_texto(" ".join(p[1] for p in palavras_pos))


def consultar_openalex_por_doi(doi: str) -> tuple[str, str]:
    """Busca resumo e palavras-chave na OpenAlex via DOI."""
    url = f"https://api.openalex.org/works/{urllib.parse.quote(doi)}"
    try:
        resp = requests.get(url, headers=HEADERS, timeout=15)
        if resp.status_code == 200:
            data = resp.json()
            resumo = reconstruir_abstract_openalex(data.get("abstract_inverted_index"))
            
            # Extrai keywords ou tópicos principais
            keywords = [kw.get("display_name") for kw in data.get("keywords", []) if kw.get("display_name")]
            if not keywords:
                keywords = [c.get("display_name") for c in data.get("concepts", [])[:5] if c.get("display_name")]
            
            return resumo, "; ".join(keywords)
    except Exception:
        pass
    return "", ""


def consultar_crossref_por_doi(doi: str) -> tuple[str, str]:
    """Busca resumo e assuntos na CrossRef via DOI (fallback para revistas brasileiras)."""
    url = f"https://api.crossref.org/works/{urllib.parse.quote(doi)}"
    try:
        resp = requests.get(url, headers=HEADERS, timeout=15)
        if resp.status_code == 200:
            msg = resp.json().get("message", {})
            resumo = limpar_texto(msg.get("abstract", ""))
            assuntos = msg.get("subject", [])
            return resumo, "; ".join(assuntos)
    except Exception:
        pass
    return "", ""


def consultar_openalex_por_titulo(titulo: str) -> tuple[str, str]:
    """Busca fallback na OpenAlex pelo título da obra."""
    if not isinstance(titulo, str) or len(titulo.strip()) < 10:
        return "", ""
    titulo_limpo = re.sub(r"[^\w\s]", " ", titulo).strip()
    url = f"https://api.openalex.org/works/{urllib.parse.quote(titulo_limpo)}&per-page=1"
    try:
        resp = requests.get(url, headers=HEADERS, timeout=15)
        if resp.status_code == 200:
            results = resp.json().get("results", [])
            if results:
                obra = results[0]
                resumo = reconstruir_abstract_openalex(obra.get("abstract_inverted_index"))
                keywords = [kw.get("display_name") for kw in obra.get("keywords", []) if kw.get("display_name")]
                return resumo, "; ".join(keywords)
    except Exception:
        pass
    return "", ""


def fazer_scraping_metadados(url: str) -> tuple[str, str]:
    """
    Faz scraping leve em páginas HTML (OJS, DSpace, CORE) buscando meta tags
    acadêmicas padrão (Highwire Press e Dublin Core).
    """
    if not isinstance(url, str) or not url.startswith("http"):
        return "", ""
    
    # Ignora links diretos para PDF para não baixar arquivos binários pesados
    if url.lower().endswith(".pdf") or "/download/" in url.lower():
        return "", ""

    try:
        resp = requests.get(url, headers=HEADERS_WEB, timeout=15, allow_redirects=True)
        content_type = resp.headers.get("Content-Type", "").lower()
        
        if resp.status_code != 200 or "text/html" not in content_type:
            return "", ""

        soup = BeautifulSoup(resp.text, "html.parser")
        resumo = ""
        keywords = []

        # 1. Busca Resumo em meta tags acadêmicas (ordem de prioridade)
        meta_tags_resumo = [
            {"name": "citation_abstract"},
            {"name": "DC.Description"},
            {"name": "dc.description"},
            {"name": "DCTERMS.abstract"},
            {"property": "og:description"},
            {"name": "description"},
        ]

        for attrs in meta_tags_resumo:
            tag = soup.find("meta", attrs=attrs)
            if tag and tag.get("content"):
                candidato = limpar_texto(tag["content"])
                # Evita descrições genéricas curtas de sites (ex: "Repositório Institucional da UFC")
                if len(candidato) > 120:
                    resumo = candidato
                    break

        # 2. Fallback no corpo HTML específico de sistemas OJS (revistas brasileiras) e DSpace
        if not resumo:
            seletores_html = [
                "section.item.abstract",          # OJS 3.x
                "div#articleAbstract div",        # OJS 2.x
                "div.simple-item-view-description" # DSpace
            ]
            for seletor in seletores_html:
                bloco = soup.select_one(seletor)
                if bloco:
                    texto_bloco = limpar_texto(bloco.get_text())
                    texto_bloco = re.sub(r"^(Resumo|Abstract|Resumen)\s*:?\s*", "", texto_bloco, flags=re.IGNORECASE)
                    if len(texto_bloco) > 120:
                        resumo = texto_bloco
                        break

        # 3. Busca Palavras-chave nas meta tags acadêmicas
        tags_kw = soup.find_all("meta", attrs={"name": re.compile(r"^(citation_keywords|DC\.Subject|keywords)$", re.IGNORECASE)})
        for tag in tags_kw:
            conteudo = tag.get("content", "")
            if conteudo:
                # Divide por ponto e vírgula ou vírgula
                partes = [limpar_texto(p) for p in re.split(r"[;,]", conteudo) if limpar_texto(p)]
                keywords.extend(partes)

        # Remove duplicatas mantendo a ordem
        keywords_unicas = list(dict.fromkeys(keywords))

        return resumo, "; ".join(keywords_unicas)

    except Exception:
        return "", ""
        

def main():
    if not os.path.exists(ARQUIVO_ENTRADA):
        print(f"Erro: Arquivo {ARQUIVO_ENTRADA} não encontrado.")
        return

    df = pd.read_csv(ARQUIVO_ENTRADA, dtype=str).fillna("")

    # Carrega progresso anterior se o arquivo de saída já existir
    cache = {}
    if os.path.exists(ARQUIVO_SAIDA):
        df_existente = pd.read_csv(ARQUIVO_SAIDA, dtype=str).fillna("")
        for _, row in df_existente.iterrows():
            if row.get("resumo") and row.get("resumo") != "N/A":
                cache[row["id_ref"]] = (row.get("resumo", ""), row.get("palavras_chave", ""))

    resumos = []
    palavras_chave_lista = []
    total = len(df)

    print(f"Iniciando extração de metadados para {total} registros...\n")

    for idx, row in df.iterrows():
        id_ref = row["id_ref"]
        titulo = row["titulo"]
        url_original = row["doi_ou_url"].strip()
        doi = extrair_doi(url_original)

        # Reaproveita cache válido se já preenchido anteriormente
        if id_ref in cache:
            resumo, kw = cache[id_ref]
            resumos.append(resumo)
            palavras_chave_lista.append(kw)
            continue

        resumo, kw = "", ""
        fonte = "N/A"

        # 1. Tenta via DOI (OpenAlex + CrossRef)
        if doi:
            resumo, kw = consultar_openalex_por_doi(doi)
            if resumo:
                fonte = "OpenAlex (DOI)"
            else:
                resumo_cr, kw_cr = consultar_crossref_por_doi(doi)
                if resumo_cr:
                    resumo = resumo_cr
                    fonte = "CrossRef (DOI)"
                kw = kw or kw_cr

        # 2. Fallback pelo título na OpenAlex
        if not resumo and "corrompida" not in titulo.lower():
            resumo_t, kw_t = consultar_openalex_por_titulo(titulo)
            if resumo_t:
                resumo = resumo_t
                fonte = "OpenAlex (Título)"
            kw = kw or kw_t

        # 3. Fallback via Scraping leve na URL original (para links sem DOI como CORE, DSpace/UFC, OJS)
        if not resumo and url_original.startswith("http") and "doi.org" not in url_original:
            resumo_web, kw_web = fazer_scraping_metadados(url_original)
            if resumo_web:
                resumo = resumo_web
                fonte = "Scraping HTML"
            kw = kw or kw_web

        resumos.append(resumo if resumo else "N/A")
        palavras_chave_lista.append(kw if kw else "N/A")

        status = f"OK [{fonte}]" if resumo else "Não encontrado"
        print(f"[{idx + 1}/{total}] {id_ref} -> {status}")
        # Pausa educada entre requisições
        time.sleep(0.4)

    df["resumo"] = resumos
    df["palavras_chave"] = palavras_chave_lista
    df.to_csv(ARQUIVO_SAIDA, index=False, encoding="utf-8")
    encontrados = sum(1 for r in resumos if r != "N/A")
    print(f"\nConcluído! {encontrados}/{total} resumos recuperados.")
    print(f"Arquivo salvo em: {ARQUIVO_SAIDA}")


if __name__ == "__main__":
    main()

