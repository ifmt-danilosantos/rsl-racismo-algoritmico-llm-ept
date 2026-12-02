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

# Substitua pelo seu e-mail para acesso prioritário (Polite Pool) nas APIs
EMAIL_CONTATO = "danilo.santos@ifmt.edu.br"
HEADERS = {
    "User-Agent": (
        f"RSL-PRISMA-Enricher/1.0 (mailto:{EMAIL_CONTATO};"
        " https://github.com)"
    )
}

LIMIAR_SIMILARIDADE = 0.88


def normalizar(texto: str) -> str:
    if not texto or pd.isna(texto):
        return ""
    nfkd = unicodedata.normalize("NFKD", str(texto).lower())
    sem_acento = "".join([c for c in nfkd if not unicodedata.combining(c)])
    return re.sub(r"[^a-z0-9\s]", "", sem_acento).strip()


def calcular_similaridade(t1: str, t2: str) -> float:
    s1, s2 = normalizar(t1), normalizar(t2)
    if not s1 or not s2:
        return 0.0
    return SequenceMatcher(None, s1, s2).ratio()


def consultar_openalex(titulo: str) -> dict | None:
    url = "https://openalex.org"
    params = {
        "search": titulo,
        "per-page": 3,
        "mailto": EMAIL_CONTATO,
    }
    try:
        resp = requests.get(url, params=params, headers=HEADERS, timeout=15)
        if resp.status_code != 200:
            return None
        resultados = resp.json().get("results", [])
        for item in resultados:
            titulo_api = item.get("title") or ""
            sim = calcular_similaridade(titulo, titulo_api)
            if sim >= LIMIAR_SIMILARIDADE:
                local = item.get("primary_location") or {}
                fonte = local.get("source") or {}
                veiculo = fonte.get("display_name") or ""
                doi = item.get("doi") or local.get("landing_page_url") or ""
                ano = item.get("publication_year")
                return {
                    "fonte_api": "OpenAlex",
                    "similaridade": sim,
                    "veiculo": veiculo,
                    "doi_ou_url": doi,
                    "ano": ano,
                }
    except requests.RequestException:
        pass
    return None


def consultar_crossref(titulo: str) -> dict | None:
    url = "https://crossref.org"
    params = {
        "query.title": titulo,
        "rows": 3,
        "mailto": EMAIL_CONTATO,
    }
    try:
        resp = requests.get(url, params=params, headers=HEADERS, timeout=15)
        if resp.status_code != 200:
            return None
        itens = resp.json().get("message", {}).get("items", [])
        for item in itens:
            titulos_api = item.get("title") or []
            if not titulos_api:
                continue
            titulo_api = titulos_api[0]
            sim = calcular_similaridade(titulo, titulo_api)
            if sim >= LIMIAR_SIMILARIDADE:
                containers = item.get("container-title") or []
                veiculo = containers[0] if containers else ""
                doi_raw = item.get("DOI") or ""
                doi = f"https://doi.org{doi_raw}" if doi_raw else ""

                ano = None
                issued = item.get("issued", {}).get("date-parts", [])
                if issued and issued[0]:
                    ano = issued[0][0]

                return {
                    "fonte_api": "Crossref",
                    "similaridade": sim,
                    "veiculo": veiculo,
                    "doi_ou_url": doi,
                    "ano": ano,
                }
    except requests.RequestException:
        pass
    return None


def main():
    if not os.path.exists(ARQUIVO_ENTRADA):
        raise FileNotFoundError(f"Arquivo não encontrado: {ARQUIVO_ENTRADA}")

    df = pd.read_csv(ARQUIVO_ENTRADA, dtype=str)
    df_out = df.copy()

    alteracoes = []
    total_consultados = 0

    print("Iniciando auditoria e enriquecimento via OpenAlex e Crossref...\n")

    for idx, row in df_out.iterrows():
        id_ref = row["id_ref"]
        titulo = str(row["titulo"]).strip()
        veiculo_atual = (
            str(row["veiculo_publicacao"]).strip()
            if pd.notna(row["veiculo_publicacao"])
            else ""
        )
        link_atual = (
            str(row["doi_ou_url"]).strip() if pd.notna(row["doi_ou_url"]) else ""
        )
        ano_atual = str(row["ano"]).strip() if pd.notna(row["ano"]) else ""

        precisa_veiculo = veiculo_atual.lower() in {"", "google scholar", "scielo"}
        precisa_link = link_atual == ""
        precisa_ano = ano_atual == ""

        # Pula registros já completos e registros com título corrompido
        if not (precisa_veiculo or precisa_link or precisa_ano):
            continue
        if "codificação corrompida" in titulo.lower():
            continue

        total_consultados += 1
        print(f"[{id_ref}] Buscando: {titulo[:65]}...")

        # Tenta OpenAlex primeiro (melhor cobertura nacional), depois Crossref
        match = consultar_openalex(titulo)
        if not match or (precisa_veiculo and not match.get("veiculo")):
            match_cr = consultar_crossref(titulo)
            if match_cr:
                if not match:
                    match = match_cr
                else:
                    # Combina informações caso uma API tenha o veículo e outra o DOI
                    if not match.get("veiculo") and match_cr.get("veiculo"):
                        match["veiculo"] = match_cr["veiculo"]
                        match["fonte_api"] = "OpenAlex + Crossref"
                    if not match.get("doi_ou_url") and match_cr.get("doi_ou_url"):
                        match["doi_ou_url"] = match_cr["doi_ou_url"]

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
                df_out.at[idx, "ano"] = f"{float(match['ano']):.1f}"
                campos_atualizados.append(f"Ano: `{match['ano']}`")

            if campos_atualizados:
                alteracoes.append({
                    "id_ref": id_ref,
                    "status": row["status_triagem"],
                    "fonte": match["fonte_api"],
                    "sim": f"{match['similaridade']*100:.1f}%",
                    "detalhes": " ; ".join(campos_atualizados),
                })
                print(f"   -> Atualizado ({match['fonte_api']}): {campos_atualizados}")

        time.sleep(0.25)  # Pausa cortês entre requisições

    # Salva CSV enriquecido
    df_out.to_csv(ARQUIVO_SAIDA, index=False, encoding="utf-8")

    # Gera relatório de auditoria em Markdown
    os.makedirs(os.path.dirname(ARQUIVO_LOG), exist_ok=True)
    with open(ARQUIVO_LOG, "w", encoding="utf-8") as f:
        f.write("# Log de Enriquecimento Automático de Metadados\n\n")
        f.write(
            f"- **Registros incompletos consultados:** {total_consultados}\n"
        )
        f.write(
            f"- **Registros enriquecidos com sucesso:** {len(alteracoes)}\n"
        )
        f.write(f"- **Arquivo gerado:** `{ARQUIVO_SAIDA}`\n\n")
        f.write(
            "| ID | Status Triagem | Fonte API | Similaridade | Campos"
            " Atualizados |\n"
        )
        f.write("| --- | --- | --- | --- | --- |\n")
        for item in alteracoes:
            f.write(
                f"| {item['id_ref']} | {item['status']} | {item['fonte']} |"
                f" {item['sim']} | {item['detalhes']} |\n"
            )

    print(
        "\nConcluído!"
        f" {len(alteracoes)}/{total_consultados} registros enriquecidos."
    )
    print(f"Revise o log em: {ARQUIVO_LOG}")


if __name__ == "__main__":
    main()
