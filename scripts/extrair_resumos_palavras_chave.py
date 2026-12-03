from difflib import SequenceMatcher
import os
import re
import time
import urllib.parse
from bs4 import BeautifulSoup
import pandas as pd
import requests
import json

# Caminhos dos arquivos
ARQUIVO_ENTRADA = os.path.join("dados", "01_identificacao_bruta_enriquecido.csv")
ARQUIVO_SAIDA = os.path.join("dados", "01_identificacao_completa.csv")
ARQUIVO_BLACKLIST = os.path.join("protocolo", "blacklist_enriquecimento.json")

EMAIL_CONTATO = os.getenv("EMAIL_CONTATO", "").strip()

# Cabeçalho educado para as APIs (Polite Pool do OpenAlex e CrossRef)
HEADERS = {
    "User-Agent": (
        f"RSL-EPT-Bot/1.0 (https://github.com; mailto:{EMAIL_CONTATO})"
    )
}

# Cabeçalho simulando navegador comum para repositórios institucionais (OJS, DSpace, SciELO)
HEADERS_WEB = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "pt-BR,pt;q=0.9,en-US;q=0.8,en;q=0.7",
}


def limpar_texto(texto: str) -> str:
    """Remove tags HTML, quebras de linha e espaços extras para não quebrar o CSV."""
    if not texto or not isinstance(texto, str):
        return ""
    texto = re.sub(r"<[^>]+>", " ", texto)
    texto = re.sub(r"\s+", " ", texto).strip()
    return texto


def extrair_doi(doi_ou_url: str) -> str:
    """Extrai o padrão 10.xxxx/... de URLs ou strings de DOI."""
    if not isinstance(doi_ou_url, str):
        return ""
    match = re.search(r"(10\.\d{4,9}/[-._;()/:A-Za-z0-9]+)", doi_ou_url)
    return match.group(1) if match else ""


def similaridade_titulos(t1: str, t2: str) -> float:
    """Verifica se o título retornado pela busca corresponde ao original."""
    s1 = re.sub(r"[^\w\s]", "", t1.lower()).strip()
    s2 = re.sub(r"[^\w\s]", "", t2.lower()).strip()
    if not s1 or not s2:
        return 0.0
    return SequenceMatcher(None, s1, s2).ratio()


def carregar_blacklist() -> dict[str, str]:
    """Carrega os IDs bloqueados para evitar falsos positivos recorrentes."""
    if not os.path.exists(ARQUIVO_BLACKLIST):
        return {}
    with open(ARQUIVO_BLACKLIST, "r", encoding="utf-8") as f:
        dados = json.load(f)
    return dados.get("ids_bloqueados", {})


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


def extrair_keywords_openalex(obra: dict) -> str:
    """Extrai keywords da obra ou faz fallback para conceitos principais."""
    keywords = [
        kw.get("display_name")
        for kw in obra.get("keywords", [])
        if kw.get("display_name")
    ]
    if not keywords:
        keywords = [
            c.get("display_name")
            for c in obra.get("concepts", [])[:5]
            if c.get("display_name")
        ]
    return "; ".join(keywords)


def consultar_openalex_por_doi(doi: str) -> tuple[str, str]:
    """Busca resumo e palavras-chave na OpenAlex via DOI."""
    url = f"https://openalex.org{doi}"
    try:
        resp = requests.get(url, headers=HEADERS, timeout=15)
        if resp.status_code == 200:
            data = resp.json()
            resumo = reconstruir_abstract_openalex(
                data.get("abstract_inverted_index")
            )
            return resumo, extrair_keywords_openalex(data)
    except Exception:
        pass
    return "", ""


def consultar_crossref_por_doi(doi: str) -> tuple[str, str]:
    """Busca resumo e assuntos na CrossRef via DOI."""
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
    """Busca fallback na OpenAlex pelo título da obra com validação de similaridade."""
    if not isinstance(titulo, str) or len(titulo.strip()) < 10:
        return "", ""
    titulo_limpo = re.sub(r"[^\w\s]", " ", titulo).strip()
    url = "https://api.openalex.org/works/"
    params = {"search": titulo_limpo, "per-page": 3}
    try:
        resp = requests.get(url, params=params, headers=HEADERS, timeout=15)
        if resp.status_code == 200:
            for obra in resp.json().get("results", []):
                titulo_api = obra.get("title") or ""
                if similaridade_titulos(titulo, titulo_api) >= 0.75:
                    resumo = reconstruir_abstract_openalex(
                        obra.get("abstract_inverted_index")
                    )
                    return resumo, extrair_keywords_openalex(obra)
    except Exception:
        pass
    return "", ""


def fazer_scraping_metadados(url: str) -> tuple[str, str]:
    """Faz scraping leve em páginas HTML (OJS, SciELO, DSpace) buscando meta tags e blocos padrão."""
    if not isinstance(url, str) or not url.startswith("http"):
        return "", ""

    if url.lower().endswith(".pdf") or "/download/" in url.lower():
        return "", ""

    try:
        resp = requests.get(
            url, headers=HEADERS_WEB, timeout=15, allow_redirects=True
        )
        content_type = resp.headers.get("Content-Type", "").lower()

        if resp.status_code != 200 or "text/html" not in content_type:
            return "", ""

        soup = BeautifulSoup(resp.text, "html.parser")
        resumo = ""
        keywords = []

        # 1. Busca Resumo em meta tags acadêmicas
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
                if len(candidato) > 120:
                    resumo = candidato
                    break

        # 2. Fallback no corpo HTML de sistemas OJS e DSpace
        if not resumo:
            seletores_html = [
                "section.item.abstract",
                "div#articleAbstract div",
                "div.simple-item-view-description",
            ]
            for seletor in seletores_html:
                bloco = soup.select_one(seletor)
                if bloco:
                    texto_bloco = limpar_texto(bloco.get_text())
                    texto_bloco = re.sub(
                        r"^(Resumo|Abstract|Resumen)\s*:?\s*",
                        "",
                        texto_bloco,
                        flags=re.IGNORECASE,
                    )
                    if len(texto_bloco) > 120:
                        resumo = texto_bloco
                        break

        # 3. Busca Palavras-chave nas meta tags acadêmicas
        tags_kw = soup.find_all(
            "meta",
            attrs={
                "name": re.compile(
                    r"^(citation_keywords|DC\.Subject|keywords)$", re.IGNORECASE
                )
            },
        )
        for tag in tags_kw:
            conteudo = tag.get("content", "")
            if conteudo:
                partes = [
                    limpar_texto(p)
                    for p in re.split(r"[;,]", conteudo)
                    if limpar_texto(p)
                ]
                keywords.extend(partes)

        # 4. Fallback de palavras-chave no corpo HTML do OJS 3.x
        if not keywords:
            bloco_kw = soup.select_one("section.item.keywords span.value")
            if bloco_kw:
                partes = [
                    limpar_texto(p)
                    for p in re.split(r"[;,]", bloco_kw.get_text())
                    if limpar_texto(p)
                ]
                keywords.extend(partes)

        keywords_unicas = list(dict.fromkeys(keywords))
        return resumo, "; ".join(keywords_unicas)

    except Exception:
        return "", ""


def main():
    if not os.path.exists(ARQUIVO_ENTRADA):
        print(f"Erro: Arquivo {ARQUIVO_ENTRADA} não encontrado.")
        return

    df = pd.read_csv(ARQUIVO_ENTRADA, dtype=str).fillna("")

    cache = {}
    if os.path.exists(ARQUIVO_SAIDA):
        df_existente = pd.read_csv(ARQUIVO_SAIDA, dtype=str).fillna("")
        for _, row in df_existente.iterrows():
            if row.get("resumo") and row.get("resumo") != "N/A":
                cache[row["id_ref"]] = (
                    row.get("resumo", ""),
                    row.get("palavras_chave", ""),
                )

    resumos = []
    palavras_chave_lista = []
    total = len(df)
    blacklist = carregar_blacklist()

    print(f"Iniciando extração de metadados para {total} registros...\n")

    for idx, row in df.iterrows():
        id_ref = row["id_ref"]
        titulo = row["titulo"]
        url_original = row["doi_ou_url"].strip()
        doi = extrair_doi(url_original)

        if id_ref in blacklist:
            resumos.append("N/A")
            palavras_chave_lista.append("N/A")
            print(f"[{idx + 1}/{total}] {id_ref} -> Ignorado (Blacklist)")
            continue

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

        # 3. Fallback via Scraping leve (inclusive seguindo redirecionamento de doi.org)
        if (not resumo or not kw) and url_original.startswith("http"):
            resumo_web, kw_web = fazer_scraping_metadados(url_original)
            if not resumo and resumo_web:
                resumo = resumo_web
                fonte = "Scraping HTML"
            if not kw and kw_web:
                kw = kw_web

        resumos.append(resumo if resumo else "N/A")
        palavras_chave_lista.append(kw if kw else "N/A")
        status = f"OK [{fonte}]" if resumo else "Não encontrado"
        print(f"[{idx + 1}/{total}] {id_ref} -> {status}")

        time.sleep(0.4)
        
    df["resumo"] = resumos
    df["palavras_chave"] = palavras_chave_lista
    df.to_csv(ARQUIVO_SAIDA, index=False, encoding="utf-8")
    encontrados = sum(1 for r in resumos if r != "N/A")
    print(f"\nConcluído! {encontrados}/{total} resumos recuperados.")
    print(f"Arquivo salvo em: {ARQUIVO_SAIDA}")

if __name__ == "__main__":
    main()
