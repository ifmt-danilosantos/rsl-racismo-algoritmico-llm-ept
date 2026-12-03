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
    "User-Agent": f"RSL-EPT-Bot/1.0 (https://github.com; {EMAIL_CONTATO}"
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
            if row.get("resumo") or row.get("palavras_chave"):
                cache[row["id_ref"]] = (row.get("resumo", ""), row.get("palavras_chave", ""))

    resumos = []
    palavras_chave_lista = []
    total = len(df)

    print(f"Iniciando extração de metadados para {total} registros...\n")

    for idx, row in df.iterrows():
        id_ref = row["id_ref"]
        titulo = row["titulo"]
        doi = extrair_doi(row["doi_ou_url"])

        # Reaproveita cache se já preenchido anteriormente
        if id_ref in cache and cache[id_ref][0]:
            resumo, kw = cache[id_ref]
            resumos.append(resumo)
            palavras_chave_lista.append(kw)
            continue

        resumo, kw = "", ""

        # 1. Tenta via DOI (OpenAlex + CrossRef)
        if doi:
            resumo, kw = consultar_openalex_por_doi(doi)
            if not resumo:
                resumo_cr, kw_cr = consultar_crossref_por_doi(doi)
                resumo = resumo or resumo_cr
                kw = kw or kw_cr

        # 2. Fallback pelo título na OpenAlex (útil para registros do Google Scholar sem DOI)
        if not resumo and "corrompida" not in titulo.lower():
            resumo_t, kw_t = consultar_openalex_por_titulo(titulo)
            resumo = resumo or resumo_t
            kw = kw or kw_t

        resumos.append(resumo if resumo else "N/A")
        palavras_chave_lista.append(kw if kw else "N/A")

        status = "OK" if resumo else "Não encontrado"
        print(f"[{idx + 1}/{total}] {id_ref} | DOI: {doi or 'Sem DOI'} -> {status}")

        # Respeita o limite de requisições das APIs
        time.sleep(0.3)

    df["resumo"] = resumos
    df["palavras_chave"] = palavras_chave_lista

    df.to_csv(ARQUIVO_SAIDA, index=False, encoding="utf-8")
    encontrados = sum(1 for r in resumos if r != "N/A")
    print(f"\nConcluído! {encontrados}/{total} resumos recuperados.")
    print(f"Arquivo salvo em: {ARQUIVO_SAIDA}")


if __name__ == "__main__":
    main()

