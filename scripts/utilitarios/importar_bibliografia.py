import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import unicodedata
import pandas as pd

DIRETORIO_RAIZ = Path(__file__).resolve().parents[2]
DATAPACKAGE_PATH = DIRETORIO_RAIZ / "datapackage.json"
ARQUIVO_SAIDA_PADRAO = DIRETORIO_RAIZ / "dados" / "01_identificacao_bruta.csv"
LOG_BUSCAS_PATH = DIRETORIO_RAIZ / "logs" / "historico_buscas_prisma.json"

COLUNAS_01 = [
    "id_ref",
    "data_coleta",
    "base_busca",
    "string_busca",
    "titulo",
    "autores",
    "ano",
    "veiculo_publicacao",
    "doi_ou_url",
    "resumo",
    "origem_dados",
]


def resolver_caminho_saida() -> Path:
    """Lê o caminho do recurso 01_identificacao_bruta diretamente do datapackage.json."""
    if DATAPACKAGE_PATH.exists():
        try:
            dp = json.loads(DATAPACKAGE_PATH.read_text(encoding="utf-8"))
            for res in dp.get("resources", []):
                if res.get("name") == "01_identificacao_bruta":
                    return DIRETORIO_RAIZ / res["path"]
        except Exception:
            pass
    return ARQUIVO_SAIDA_PADRAO


def limpar_texto(texto: str) -> str:
    if not texto:
        return ""
    limpo = re.sub(r"<[^>]+>", " ", str(texto))
    limpo = re.sub(r"[{}]", "", limpo)
    limpo = re.sub(r"[\r\n\t]+", " ", limpo)
    limpo = re.sub(r"\s{2,}", " ", limpo)
    return limpo.strip()


def normalizar_chave_dedup(titulo: str, doi_ou_url: str = "") -> str:
    """Gera chave de deduplicação priorizando DOI normalizado, com fallback para título."""
    doi_limpo = re.sub(r"^https?://(dx\.)?doi\.org/", "", str(doi_ou_url).strip().lower())
    if doi_limpo.startswith("10.") and "/" in doi_limpo:
        return f"doi:{doi_limpo}"

    nfkd = unicodedata.normalize("NFKD", str(titulo).lower())
    sem_acento = "".join(c for c in nfkd if not unicodedata.combining(c))
    return f"tit:{re.sub(r'[^a-z0-9]', '', sem_acento)}"


def padronizar_doi_url(doi: str, url: str) -> str:
    doi_limpo = re.sub(r"^doi:\s*", "", str(doi).strip(), flags=re.IGNORECASE).replace(" ", "")
    if re.match(r"^10\.\d{4,9}/[-._;()/:A-Za-z0-9]+$", doi_limpo):
        return f"https://doi.org/{doi_limpo}"
    if doi_limpo.lower().startswith("http"):
        return re.sub(r"^https?://(dx\.)?doi\.org/", "https://doi.org/", doi_limpo, flags=re.IGNORECASE)
    url_limpa = str(url).strip()
    if url_limpa.lower().startswith("http"):
        return url_limpa
    return "N/A"


def ler_arquivo_texto(caminho: Path) -> str:
    for enc in ("utf-8-sig", "utf-8", "latin-1", "cp1252"):
        try:
            return caminho.read_text(encoding=enc)
        except UnicodeDecodeError:
            continue
    raise ValueError(f"Não foi possível decodificar o arquivo: {caminho}")


def parse_bibtex(conteudo: str) -> list[dict]:
    """Parser para entradas BibTeX (@article, @inproceedings, @mastersthesis, etc.)."""
    registros = []
    entradas = re.split(r"(?=@\w+\s*\{)", conteudo)

    for entrada in entradas:
        entrada = entrada.strip()
        if not entrada.startswith("@"):
            continue

        campos: dict[str, str] = {}
        for match in re.finditer(
            r"(\w+)\s*=\s*(?:\{((?:[^{}]|\{[^{}]*\})*)\}|\"([^\"]*)\"|(\d{4}))",
            entrada,
            flags=re.DOTALL,
        ):
            chave = match.group(1).lower().strip()
            valor = match.group(2) or match.group(3) or match.group(4) or ""
            campos[chave] = limpar_texto(valor)

        titulo = campos.get("title", "")
        if not titulo:
            continue

        autores_raw = campos.get("author") or campos.get("editor") or "N/A"
        autores = "; ".join(
            a.strip() for a in re.split(r"\s+and\s+", autores_raw, flags=re.IGNORECASE) if a.strip()
        )

        ano_match = re.search(r"\d{4}", campos.get("year", ""))
        ano = ano_match.group(0) if ano_match else "XXXX"

        veiculo = (
            campos.get("journal")
            or campos.get("booktitle")
            or campos.get("school")
            or campos.get("publisher")
            or "N/A"
        )
        link = padronizar_doi_url(campos.get("doi", ""), campos.get("url", ""))
        resumo = campos.get("abstract", "")

        registros.append({
            "titulo": titulo,
            "autores": autores or "N/A",
            "ano": ano,
            "veiculo_publicacao": veiculo,
            "doi_ou_url": link,
            "resumo": resumo,
        })

    return registros


def parse_ris(conteudo: str) -> list[dict]:
    """Parser para arquivos no padrão RIS (Portal CAPES, SciELO, BDTD, Zotero)."""
    registros = []
    atual: dict[str, list[str]] = {}

    for linha in conteudo.splitlines():
        linha = linha.rstrip()
        if re.match(r"^ER\s*-", linha):
            if atual:
                titulo = limpar_texto(" ".join(atual.get("TI", []) or atual.get("T1", [])))
                if titulo:
                    autores = "; ".join(
                        limpar_texto(a) for a in (atual.get("AU", []) or atual.get("A1", [])) if a.strip()
                    )
                    ano_raw = " ".join(atual.get("PY", []) or atual.get("Y1", []) or atual.get("DA", []))
                    ano_match = re.search(r"\d{4}", ano_raw)
                    ano = ano_match.group(0) if ano_match else "XXXX"
                    veiculo = limpar_texto(
                        " ".join(
                            atual.get("T2", [])
                            or atual.get("JO", [])
                            or atual.get("JF", [])
                            or atual.get("PB", [])
                        )
                    )
                    doi = " ".join(atual.get("DO", []))
                    url = " ".join(atual.get("UR", []) or atual.get("L1", []))
                    resumo = limpar_texto(" ".join(atual.get("AB", []) or atual.get("N2", [])))

                    registros.append({
                        "titulo": titulo,
                        "autores": autores or "N/A",
                        "ano": ano,
                        "veiculo_publicacao": veiculo or "N/A",
                        "doi_ou_url": padronizar_doi_url(doi, url),
                        "resumo": resumo,
                    })
            atual = {}
            continue

        match = re.match(r"^([A-Z0-9]{2})\s*-\s*(.*)$", linha)
        if match:
            tag, val = match.group(1), match.group(2).strip()
            atual.setdefault(tag, []).append(val)

    return registros


def obter_proximo_indice(df: pd.DataFrame) -> int:
    if df.empty or "id_ref" not in df.columns:
        return 1
    numeros = [int(m[0]) for val in df["id_ref"] if (m := re.findall(r"\d+", str(val)))]
    return (max(numeros) + 1) if numeros else 1


def registrar_log_prisma(registro: dict) -> None:
    LOG_BUSCAS_PATH.parent.mkdir(parents=True, exist_ok=True)
    historico = []
    if LOG_BUSCAS_PATH.exists():
        try:
            historico = json.loads(LOG_BUSCAS_PATH.read_text(encoding="utf-8"))
        except Exception:
            historico = []
    historico.append(registro)
    LOG_BUSCAS_PATH.write_text(
        json.dumps(historico, ensure_ascii=False, indent=2), encoding="utf-8"
    )


def main():
    parser = argparse.ArgumentParser(
        description="Importa arquivos .bib ou .ris para dados/01_identificacao_bruta.csv."
    )
    parser.add_argument("--arquivo", required=True, help="Caminho para o arquivo .bib ou .ris exportado da base.")
    parser.add_argument("--base", required=True, help="Nome padronizado da base de busca (ex.: 'Portal CAPES', 'SciELO', 'BDTD').")
    parser.add_argument("--string", required=True, help="String booleana exata utilizada na busca.")
    parser.add_argument(
        "--permitir-duplicatas",
        action="store_true",
        help="Permite importar registros mesmo que o DOI/título já exista na base bruta.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Simula a importação sem alterar os arquivos do repositório.",
    )
    args = parser.parse_args()

    caminho_entrada = Path(args.arquivo)
    if not caminho_entrada.exists():
        raise FileNotFoundError(f"Arquivo de entrada não encontrado: {caminho_entrada}")

    conteudo = ler_arquivo_texto(caminho_entrada)
    ext = caminho_entrada.suffix.lower()

    if ext == ".bib":
        extraidos = parse_bibtex(conteudo)
    elif ext == ".ris":
        extraidos = parse_ris(conteudo)
    else:
        raise ValueError(f"Formato não suportado ({ext}). Utilize arquivos .bib ou .ris.")

    if not extraidos:
        print("Nenhum registro válido encontrado no arquivo informado.")
        return

    arquivo_saida = resolver_caminho_saida()
    timestamp_coleta = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    if arquivo_saida.exists():
        df_atual = pd.read_csv(arquivo_saida, dtype=str).fillna("")
    else:
        arquivo_saida.parent.mkdir(parents=True, exist_ok=True)
        df_atual = pd.DataFrame(columns=COLUNAS_01)

    for col in COLUNAS_01:
        if col not in df_atual.columns:
            df_atual[col] = ""

    chaves_existentes = set()
    for _, row in df_atual.iterrows():
        if row.get("doi_ou_url"):
            chaves_existentes.add(normalizar_chave_dedup("", row["doi_ou_url"]))
        if row.get("titulo"):
            chaves_existentes.add(normalizar_chave_dedup(row["titulo"], ""))

    prox_id = obter_proximo_indice(df_atual)
    novas_linhas = []
    ignorados = 0

    for item in extraidos:
        chave_doi = normalizar_chave_dedup("", item["doi_ou_url"])
        chave_tit = normalizar_chave_dedup(item["titulo"], "")

        if not args.permitir_duplicatas and (
            (chave_doi.startswith("doi:") and chave_doi in chaves_existentes)
            or (chave_tit in chaves_existentes)
        ):
            ignorados += 1
            continue

        novas_linhas.append({
            "id_ref": f"REF{prox_id:03d}",
            "data_coleta": timestamp_coleta,
            "base_busca": args.base.strip(),
            "string_busca": args.string.strip(),
            "titulo": item["titulo"],
            "autores": item["autores"],
            "ano": item["ano"],
            "veiculo_publicacao": item["veiculo_publicacao"],
            "doi_ou_url": item["doi_ou_url"],
            "resumo": item["resumo"],
            "origem_dados": "Arquivo Fonte",
        })
        if chave_doi.startswith("doi:"):
            chaves_existentes.add(chave_doi)
        chaves_existentes.add(chave_tit)
        prox_id += 1

    if not args.dry_run:
        if novas_linhas:
            df_final = pd.concat([df_atual[COLUNAS_01], pd.DataFrame(novas_linhas)], ignore_index=True)
            df_final.to_csv(arquivo_saida, index=False, encoding="utf-8")

        registrar_log_prisma({
            "data_coleta": timestamp_coleta,
            "metodo": f"Importação ({ext})",
            "arquivo_origem": caminho_entrada.name,
            "base_busca": args.base.strip(),
            "string_busca": args.string.strip(),
            "total_lido_no_arquivo": len(extraidos),
            "novos_inseridos": len(novas_linhas),
            "duplicados_ignorados": ignorados,
            "arquivo_destino": str(arquivo_saida.relative_to(DIRETORIO_RAIZ)),
        })

    modo = " [DRY-RUN]" if args.dry_run else ""
    print(f"[IMPORTAÇÃO{modo}] Arquivo: {caminho_entrada.name} | Base: {args.base}")
    print(f"  - Registros lidos no arquivo: {len(extraidos)}")
    print(f"  - Novos registros anexados em 01_identificacao_bruta.csv: {len(novas_linhas)}")
    print(f"  - Ignorados (DOI/título já presente na base): {ignorados}")


if __name__ == "__main__":
    main()
