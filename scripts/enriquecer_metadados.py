from difflib import SequenceMatcher
import os
import re
import time
import unicodedata
import pandas as pd
import requests

# Caminhos do repositório
ARQUIVO_ENTRADA = os.path.join("dados", "01_identificacao_bruta.csv")
ARQUIVO_SAIDA = os.path.join("dados", "01_identificacao_bruta_enriquecido.csv")
ARQUIVO_LOG = os.path.join("report", "log_enriquecimento_metadados.md")

EMAIL_CONTATO = "danilo.santos@ifmt.edu.br"
HEADERS = {
    "User-Agent": (
        f"RSL-PRISMA-Enricher/1.2 (mailto:{EMAIL_CONTATO};"
        " https://github.com)"
    )
}

LIMIAR_SIMILARIDADE = 0.60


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


def extrair_doi(link: str) -> str | None:
    if not link or pd.isna(link):
        return None
    match = re.search(r"(10\.\d{4,9}/[-._;()/:A-Za-z0-9]+)", str(link))
    return match.group(1) if match else None


def limpar_celula_md(texto: str) -> str:
    """Evita que pipes '|' ou quebras de linha quebrem a tabela Markdown."""
    if not texto or pd.isna(texto) or str(texto).strip() in {"", "nan", "None"}:
        return "Vazio"
    return str(texto).replace("|", "\\|").replace("\n", " ").strip()


def calcular_similaridade(t1: str, t2: str) -> float:
    s1, s2 = normalizar(t1), normalizar(t2)
    if not s1 or not s2:
        return 0.0

    ratio = SequenceMatcher(None, s1, s2).ratio()

    # Trata títulos truncados ou sem subtítulo (após ':' ou '-')
    menor, maior = (s1, s2) if len(s1) < len(s2) else (s2, s1)
    if len(menor) >= 25 and maior.startswith(menor):
        return max(ratio, 0.90)

    return ratio


def consultar_por_doi(doi: str) -> dict | None:
    """Consulta diretamente o DOI no Crossref para obter metadados exatos."""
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
    query = f"{titulo} {sobrenome_autor}".strip() if sobrenome_autor else titulo
    params = {
        "search": query,
        "per-page": 5,
        "mailto": EMAIL_CONTATO,
    }
    try:
        resp = requests.get(url, params=params, headers=HEADERS, timeout=15)
        if resp.status_code != 200:
            return None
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
                    "fonte_api": "OpenAlex",
                    "similaridade": sim,
                    "veiculo": veiculo,
                    "doi_ou_url": doi,
                    "ano": ano,
                }
        return melhor_match
    except requests.RequestException:
        return None


def consultar_crossref(titulo: str, sobrenome_autor: str = "") -> dict | None:
    url = "https://api.crossref.org/works"
    params = {
        "query.title": titulo,
        "rows": 5,
        "mailto": EMAIL_CONTATO,
    }
    if sobrenome_autor:
        params["query.author"] = sobrenome_autor

    try:
        resp = requests.get(url, params=params, headers=HEADERS, timeout=15)
        if resp.status_code != 200:
            return None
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
                    "fonte_api": "Crossref",
                    "similaridade": sim,
                    "veiculo": veiculo,
                    "doi_ou_url": doi,
                    "ano": ano,
                }
        return melhor_match
    except requests.RequestException:
        return None


def main():
    if not os.path.exists(ARQUIVO_ENTRADA):
        raise FileNotFoundError(f"Arquivo não encontrado: {ARQUIVO_ENTRADA}")

    df = pd.read_csv(ARQUIVO_ENTRADA, dtype=str)
    df_out = df.copy()

    alteracoes = []
    nao_encontrados = []
    total_consultados = 0

    print("Iniciando auditoria e enriquecimento via DOI, OpenAlex e Crossref...\n")

    for idx, row in df_out.iterrows():
        id_ref = row["id_ref"]
        titulo = str(row["titulo"]).strip()
        autores = str(row.get("autores", "")).strip()
        sobrenome = extrair_primeiro_sobrenome(autores)

        veiculo_atual = (
            str(row["veiculo_publicacao"]).strip()
            if pd.notna(row["veiculo_publicacao"])
            else ""
        )
        link_atual = (
            str(row["doi_ou_url"]).strip() if pd.notna(row["doi_ou_url"]) else ""
        )
        ano_atual = str(row["ano"]).strip() if pd.notna(row["ano"]) else ""

        precisa_veiculo = veiculo_atual.lower() in {
            "", "google scholar", "scielo", "capes", "não informado", "nan"
        }
        precisa_link = link_atual in {"", "nan", "None"}
        precisa_ano = ano_atual in {"", "XXXX", "nan", "None"}

        # Pula registros já completos e registros com título corrompido
        if not (precisa_veiculo or precisa_link or precisa_ano):
            continue
        if "codificação corrompida" in titulo.lower() or len(titulo) < 10:
            continue

        total_consultados += 1
        print(f"[{id_ref}] Buscando: {titulo[:65]}...")

        match = None
        apis_consultadas = []

        # Estratégia 1: Se já existe um DOI no link, busca exata pelo DOI
        doi_existente = extrair_doi(link_atual)
        if doi_existente:
            apis_consultadas.append("Crossref (DOI)")
            match = consultar_por_doi(doi_existente)

        # Estratégia 2: Busca por Título + Autor no OpenAlex
        if not match or (precisa_veiculo and not match.get("veiculo")):
            apis_consultadas.append("OpenAlex")
            match_oa = consultar_openalex(titulo, sobrenome)
            if match_oa:
                if not match:
                    match = match_oa
                elif not match.get("veiculo") and match_oa.get("veiculo"):
                    match["veiculo"] = match_oa["veiculo"]
                    match["fonte_api"] += " + OpenAlex"

        # Estratégia 3: Busca por Título + Autor no Crossref
        if not match or (precisa_veiculo and not match.get("veiculo")):
            apis_consultadas.append("Crossref")
            match_cr = consultar_crossref(titulo, sobrenome)
            if match_cr:
                if not match:
                    match = match_cr
                else:
                    if not match.get("veiculo") and match_cr.get("veiculo"):
                        match["veiculo"] = match_cr["veiculo"]
                        match["fonte_api"] += " + Crossref"
                    if not match.get("doi_ou_url") and match_cr.get("doi_ou_url"):
                        match["doi_ou_url"] = match_cr["doi_ou_url"]

        enriquecido = False
        if match:
            campos_atualizados = []

            if precisa_veiculo and match.get("veiculo"):
                df_out.at[idx, "veiculo_publicacao"] = match["veiculo"]
                campos_atualizados.append(
                    f"Veículo: `{veiculo_atual or 'Vazio'}` → `{match['veiculo']}`"
                )

            if precisa_link and match.get("doi_ou_url"):
                df_out.at[idx, "doi_ou_url"] = match["doi_ou_url"]
                campos_atualizados.append(f"Link: `{match['doi_ou_url']}`")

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
            nao_encontrados.append({
                "id_ref": id_ref,
                "autores": limpar_celula_md(autores),
                "veiculo_publicacao": limpar_celula_md(veiculo_atual),
                "apis_consultadas": ", ".join(apis_consultadas),
            })
        time.sleep(0.2)
    
    # Salva CSV enriquecido apenas se houver alterações
    if alteracoes:
        df_out.to_csv(ARQUIVO_SAIDA, index=False, encoding="utf-8")
        print(f"\nArquivo enriquecido salvo em: {ARQUIVO_SAIDA}")
    else:
        print("\nNenhuma alteração encontrada. O arquivo enriquecido não foi gerado.")
    
    # Gera relatório de auditoria em Markdown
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
            f.write("| id_ref | autores | veiculo_publicacao | fonte_api_consultada |\n")
            f.write("| --- | --- | --- | --- |\n")
        for item in nao_encontrados:
            f.write(
                f"| {item['id_ref']} | {item['autores']} | {item['veiculo_publicacao']} |"
                f" {item['apis_consultadas']} |\n"
            )
            
    print(f"Concluído! {len(alteracoes)}/{total_consultados} registros enriquecidos.")
    print(f"Revise o log em: {ARQUIVO_LOG}")

if __name__ == "__main__":
    main()
