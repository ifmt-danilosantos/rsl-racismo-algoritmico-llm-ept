from datetime import datetime, timezone
from difflib import SequenceMatcher
import html
import json
import os
from pathlib import Path
import re
import time
import urllib.parse
from bs4 import BeautifulSoup
import pandas as pd
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

# Caminhos dos arquivos
DIRETORIO_RAIZ = Path(__file__).resolve().parent.parent
ARQUIVO_ENTRADA = DIRETORIO_RAIZ / "dados" / "01_identificacao_bruta_enriquecido.csv"
ARQUIVO_SAIDA = DIRETORIO_RAIZ / "dados" / "01_identificacao_completa.csv"
ARQUIVO_BLACKLIST = DIRETORIO_RAIZ / "protocolo" / "blacklist_enriquecimento.json"
ARQUIVO_LOG = DIRETORIO_RAIZ / "logs" / "relatorio_resumos.md"

EMAIL_CONTATO = os.getenv("EMAIL_CONTATO", "").strip()
CONTATO_UA = f"mailto:{EMAIL_CONTATO}; " if EMAIL_CONTATO else ""

# Cabeçalho educado para as APIs (Polite Pool do OpenAlex e CrossRef)
HEADERS = {
    "User-Agent": f"RSL-PRISMA-Abstracts/1.2 ({CONTATO_UA}https://github.com)"
}

# Cabeçalho simulando navegador comum para repositórios institucionais (OJS, DSpace, SciELO)
HEADERS_WEB = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "pt-BR,pt;q=0.9,en-US;q=0.8,en;q=0.7",
}


def criar_sessao_http() -> requests.Session:
    """Cria sessão HTTP resiliente a falhas temporárias e rate-limit (429)."""
    sessao = requests.Session()
    retry = Retry(
        total=2,
        backoff_factor=1.2,
        status_forcelist=[429, 500, 502, 503, 504],
        allowed_methods=["GET"],
    )
    adapter = HTTPAdapter(max_retries=retry)
    sessao.mount("http://", adapter)
    sessao.mount("https://", adapter)
    return sessao


def limpar_texto(texto: str) -> str:
    """Remove tags HTML/JATS, decodifica entidades e normaliza espaços."""
    if not texto or not isinstance(texto, str):
        return ""
    texto = html.unescape(texto)
    texto = re.sub(r"<[^>]+>", " ", texto)
    texto = re.sub(r"[\r\n\t]+", " ", texto)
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
    if not ARQUIVO_BLACKLIST.exists():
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
        limpar_texto(kw.get("display_name", ""))
        for kw in obra.get("keywords", [])
        if kw.get("display_name")
    ]
    if not keywords:
        keywords = [
            limpar_texto(c.get("display_name", ""))
            for c in obra.get("concepts", [])[:5]
            if c.get("display_name")
        ]
    return "; ".join(dict.fromkeys(k for k in keywords if k))


def consultar_openalex_por_doi(sessao: requests.Session, doi: str) -> tuple[str, str]:
    """Busca resumo e palavras-chave na API oficial da OpenAlex via DOI."""
    url = f"https://api.openalex.org/works/https://doi.org/{urllib.parse.quote(doi, safe='/')}"
    params = {"mailto": EMAIL_CONTATO} if EMAIL_CONTATO else {}
    try:
        resp = sessao.get(url, params=params, headers=HEADERS, timeout=15)
        if resp.status_code == 200:
            data = resp.json()
            resumo = reconstruir_abstract_openalex(data.get("abstract_inverted_index"))
            return resumo, extrair_keywords_openalex(data)
    except Exception:
        pass
    return "", ""


def consultar_crossref_por_doi(sessao: requests.Session, doi: str) -> tuple[str, str]:
    """Busca resumo e assuntos na CrossRef via DOI."""
    url = f"https://api.crossref.org/works/{urllib.parse.quote(doi, safe='')}"
    params = {"mailto": EMAIL_CONTATO} if EMAIL_CONTATO else {}
    try:
        resp = sessao.get(url, params=params, headers=HEADERS, timeout=15)
        if resp.status_code == 200:
            msg = resp.json().get("message", {})
            resumo = limpar_texto(msg.get("abstract", ""))
            assuntos = [limpar_texto(s) for s in msg.get("subject", []) if limpar_texto(s)]
            return resumo, "; ".join(dict.fromkeys(assuntos))
    except Exception:
        pass
    return "", ""


def consultar_openalex_por_titulo(sessao: requests.Session, titulo: str) -> tuple[str, str]:
    """Busca fallback na OpenAlex pelo título da obra com validação de similaridade."""
    if not isinstance(titulo, str) or len(titulo.strip()) < 10:
        return "", ""
    titulo_limpo = re.sub(r"[^\w\s]", " ", titulo).strip()
    url = "https://api.openalex.org/works"
    params = {"search": titulo_limpo, "per-page": 3}
    if EMAIL_CONTATO:
        params["mailto"] = EMAIL_CONTATO
    try:
        resp = sessao.get(url, params=params, headers=HEADERS, timeout=15)
        if resp.status_code == 200:
            for obra in resp.json().get("results", []):
                titulo_api = obra.get("title") or ""
                if similaridade_titulos(titulo, titulo_api) >= 0.78:
                    resumo = reconstruir_abstract_openalex(obra.get("abstract_inverted_index"))
                    return resumo, extrair_keywords_openalex(obra)
    except Exception:
        pass
    return "", ""


def fazer_scraping_metadados(sessao: requests.Session, url: str) -> tuple[str, str]:
    """Faz scraping leve em páginas HTML (OJS, SciELO, DSpace) buscando meta tags e blocos padrão."""
    if not isinstance(url, str) or not url.startswith("http"):
        return "", ""

    if url.lower().endswith(".pdf") or "/download/" in url.lower():
        return "", ""

    try:
        resp = sessao.get(url, headers=HEADERS_WEB, timeout=15, allow_redirects=True)
        content_type = resp.headers.get("Content-Type", "").lower()

        if resp.status_code != 200 or "text/html" not in content_type:
            return "", ""

        if resp.encoding and resp.encoding.lower() == "iso-8859-1":
            resp.encoding = resp.apparent_encoding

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
                    texto_bloco = limpar_texto(bloco.get_text(" "))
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
                    for p in re.split(r"[;,]", bloco_kw.get_text(" "))
                    if limpar_texto(p)
                ]
                keywords.extend(partes)

        keywords_unicas = list(dict.fromkeys(keywords))
        return resumo, "; ".join(keywords_unicas)

    except Exception:
        return "", ""


def gerar_relatorio_resumos(
    total: int,
    contagem_fontes: dict[str, int],
    sem_resumo: list[dict]
) -> None:
    """Grava o log estruturado de extração de resumos e palavras-chave em logs/."""
    ARQUIVO_LOG.parent.mkdir(parents=True, exist_ok=True)
    agora = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    com_resumo = total - len(sem_resumo)

    linhas = [
        "# Relatório de Extração de Resumos e Palavras-Chave",
        "",
        f"- **Data/Hora da Execução:** `{agora}`",
        f"- **Arquivo Gerado:** `dados/01_identificacao_completa.csv`",
        f"- **Cobertura de Resumos:** `{com_resumo}/{total}` ({(com_resumo/total*100) if total else 0:.1f}%)",
        "",
        "## 1. Distribuição por Origem da Recuperação",
        "",
        "| Origem / Método | Registros |",
        "| :--- | :---: |",
    ]

    for origem, qtd in contagem_fontes.items():
        linhas.append(f"| {origem} | {qtd} |")

    linhas.extend([
        "",
        "## 2. Registros Sem Resumo Recuperado",
        "",
    ])

    if sem_resumo:
        linhas.extend([
            "| ID | Triagem | Título | Link / DOI |",
            "| :--- | :---: | :--- | :--- |",
        ])
        for item in sem_resumo:
            titulo_limpo = item["titulo"].replace("|", "\\|")
            link_limpo = item["link"] if item["link"] else "—"
            linhas.append(
                f"| `{item['id_ref']}` | {item['status']} | {titulo_limpo[:75]} | {link_limpo} |"
            )
        linhas.append("")
    else:
        linhas.append("Todos os registros possuem resumo preenchido.\n")

    ARQUIVO_LOG.write_text("\n".join(linhas), encoding="utf-8")
    print(f"[LOG] Relatório salvo em: {ARQUIVO_LOG}")


def main():
    if not ARQUIVO_ENTRADA.exists():
        raise FileNotFoundError(f"Arquivo não encontrado: {ARQUIVO_ENTRADA}")

    df = pd.read_csv(ARQUIVO_ENTRADA, dtype=str).fillna("")
    sessao = criar_sessao_http()

    cache = {}
    if ARQUIVO_SAIDA.exists():
        df_existente = pd.read_csv(ARQUIVO_SAIDA, dtype=str).fillna("")
        for _, row in df_existente.iterrows():
            r_exist = row.get("resumo", "").strip()
            k_exist = row.get("palavras_chave", "").strip()
            if (r_exist and r_exist != "N/A") or (k_exist and k_exist != "N/A"):
                cache[row["id_ref"]] = (
                    r_exist if r_exist != "N/A" else "",
                    k_exist if k_exist != "N/A" else "",
                )

    resumos = []
    palavras_chave_lista = []
    total = len(df)
    blacklist = carregar_blacklist()
    contagem_fontes = {
        "Cache existente (`01_identificacao_completa.csv`)": 0,
        "OpenAlex (DOI)": 0,
        "CrossRef (DOI)": 0,
        "OpenAlex (Título)": 0,
        "Scraping HTML (OJS/SciELO/DSpace)": 0,
        "Ignorado (Blacklist)": 0,
        "Não encontrado": 0,
    }
    sem_resumo = []

    print(f"Iniciando extração de resumos e palavras-chave para {total} registros...\n")

    for idx, row in df.iterrows():
        id_ref = row["id_ref"]
        titulo = row["titulo"]
        url_original = row["doi_ou_url"].strip()
        doi = extrair_doi(url_original)

        if id_ref in blacklist:
            resumos.append("N/A")
            palavras_chave_lista.append("N/A")
            contagem_fontes["Ignorado (Blacklist)"] += 1
            print(f"[{idx + 1}/{total}] {id_ref} -> Ignorado (Blacklist)")
            continue

        resumo_cache, kw_cache = cache.get(id_ref, ("", ""))
        if resumo_cache and kw_cache:
            resumos.append(resumo_cache)
            palavras_chave_lista.append(kw_cache)
            contagem_fontes["Cache existente (`01_identificacao_completa.csv`)"] += 1
            continue

        resumo, kw = resumo_cache, kw_cache
        fonte = "Cache existente (`01_identificacao_completa.csv`)" if resumo else "Não encontrado"

        # 1. Tenta via DOI (OpenAlex + CrossRef)
        if doi and (not resumo or not kw):
            resumo_oa, kw_oa = consultar_openalex_por_doi(sessao, doi)
            if not resumo and resumo_oa:
                resumo = resumo_oa
                fonte = "OpenAlex (DOI)"
            if not kw and kw_oa:
                kw = kw_oa

            if not resumo or not kw:
                resumo_cr, kw_cr = consultar_crossref_por_doi(sessao, doi)
                if not resumo and resumo_cr:
                    resumo = resumo_cr
                    fonte = "CrossRef (DOI)"
                if not kw and kw_cr:
                    kw = kw_cr

        # 2. Fallback pelo título na OpenAlex
        if (not resumo or not kw) and "corrompida" not in titulo.lower():
            resumo_t, kw_t = consultar_openalex_por_titulo(sessao, titulo)
            if not resumo and resumo_t:
                resumo = resumo_t
                fonte = "OpenAlex (Título)"
            if not kw and kw_t:
                kw = kw_t

        # 3. Fallback via Scraping leve
        if (not resumo or not kw) and url_original.startswith("http"):
            resumo_web, kw_web = fazer_scraping_metadados(sessao, url_original)
            if not resumo and resumo_web:
                resumo = resumo_web
                fonte = "Scraping HTML (OJS/SciELO/DSpace)"
            if not kw and kw_web:
                kw = kw_web

        resumos.append(resumo if resumo else "N/A")
        palavras_chave_lista.append(kw if kw else "N/A")

        if resumo:
            contagem_fontes[fonte] = contagem_fontes.get(fonte, 0) + 1
            print(f"[{idx + 1}/{total}] {id_ref} -> OK [{fonte}]")
        else:
            contagem_fontes["Não encontrado"] += 1
            sem_resumo.append({
                "id_ref": id_ref,
                "status": row.get("status_triagem", ""),
                "titulo": titulo,
                "link": url_original,
            })
            print(f"[{idx + 1}/{total}] {id_ref} -> Não encontrado")

        time.sleep(0.35)

    df["resumo"] = resumos
    df["palavras_chave"] = palavras_chave_lista
    df.to_csv(ARQUIVO_SAIDA, index=False, encoding="utf-8")

    gerar_relatorio_resumos(total, contagem_fontes, sem_resumo)
    encontrados = sum(1 for r in resumos if r != "N/A")
    print(f"\nConcluído! {encontrados}/{total} resumos recuperados em '{ARQUIVO_SAIDA}'.")


if __name__ == "__main__":
    main()
