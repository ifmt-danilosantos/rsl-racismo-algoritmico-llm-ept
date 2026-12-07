import argparse
from pathlib import Path
import re
import unicodedata
import pandas as pd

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


def limpar_texto(texto: str) -> str:
    if not texto:
        return ""
    limpo = re.sub(r"[{}]", "", str(texto))
    limpo = re.sub(r"[\r\n\t]+", " ", limpo)
    limpo = re.sub(r"\s{2,}", " ", limpo)
    return limpo.strip()


def normalizar_chave_dedup(titulo: str) -> str:
    nfkd = unicodedata.normalize("NFKD", str(titulo).lower())
    sem_acento = "".join(c for c in nfkd if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]", "", sem_acento)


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
    """Parser leve para entradas BibTeX (@article, @inproceedings, @book, etc.)."""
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
        autores = "; ".join(a.strip() for a in re.split(r"\s+and\s+", autores_raw, flags=re.IGNORECASE) if a.strip())

        ano_match = re.search(r"\d{4}", campos.get("year", ""))
        ano = ano_match.group(0) if ano_match else "XXXX"

        veiculo = (
            campos.get("journal")
            or campos.get("booktitle")
            or campos.get("publisher")
            or campos.get("school")
            or "N/A"
        )
        link = padronizar_doi_url(campos.get("doi", ""), campos.get("url", ""))

        registros.append({
            "titulo": titulo,
            "autores": autores or "N/A",
            "ano": ano,
            "veiculo_publicacao": veiculo,
            "doi_ou_url": link,
        })

    return registros


def parse_ris(conteudo: str) -> list[dict]:
    """Parser leve para arquivos no padrão RIS (CAPES, Web of Science, Zotero)."""
    registros = []
    atual: dict[str, list[str]] = {}

    for linha in conteudo.splitlines():
        linha = linha.rstrip()
        if re.match(r"^ER\s*-", linha):
            if atual:
                titulo = limpar_texto(" ".join(atual.get("TI", []) or atual.get("T1", [])))
                if titulo:
                    autores = "; ".join(limpar_texto(a) for a in (atual.get("AU", []) or atual.get("A1", [])) if a.strip())
                    ano_raw = " ".join(atual.get("PY", []) or atual.get("Y1", []) or atual.get("DA", []))
                    ano_match = re.search(r"\d{4}", ano_raw)
                    ano = ano_match.group(0) if ano_match else "XXXX"
                    veiculo = limpar_texto(" ".join(atual.get("T2", []) or atual.get("JO", []) or atual.get("JF", []) or atual.get("PB", [])))
                    doi = " ".join(atual.get("DO", []))
                    url = " ".join(atual.get("UR", []) or atual.get("L1", []))

                    registros.append({
                        "titulo": titulo,
                        "autores": autores or "N/A",
                        "ano": ano,
                        "veiculo_publicacao": veiculo or "N/A",
                        "doi_ou_url": padronizar_doi_url(doi, url),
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
    numeros = []
    for val in df["id_ref"]:
        m = re.findall(r"\d+", str(val))
        if m:
            numeros.append(int(m[0]))
    return (max(numeros) + 1) if numeros else 1


def main():
    parser = argparse.ArgumentParser(
        description="Importa arquivos .bib ou .ris para dados/01_identificacao_bruta.csv."
    )
    parser.add_argument("--arquivo", required=True, help="Caminho para o arquivo .bib ou .ris exportado da base.")
    parser.add_argument("--base", required=True, help="Nome padronizado da base de busca (ex.: 'Portal CAPES', 'SciELO').")
    parser.add_argument("--string", required=True, help="String booleana exata utilizada na busca.")
    parser.add_argument(
        "--permitir-duplicatas",
        action="store_true",
        help="Permite importar registros mesmo que o título já exista na base bruta.",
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

    if ARQUIVO_SAIDA.exists():
        df_atual = pd.read_csv(ARQUIVO_SAIDA, dtype=str).fillna("")
    else:
        ARQUIVO_SAIDA.parent.mkdir(parents=True, exist_ok=True)
        df_atual = pd.DataFrame(columns=COLUNAS_01)

    chaves_existentes = {normalizar_chave_dedup(t) for t in df_atual.get("titulo", []) if t}
    prox_id = obter_proximo_indice(df_atual)

    novas_linhas = []
    ignorados = 0

    for item in extraidos:
        chave_tit = normalizar_chave_dedup(item["titulo"])
        if not args.permitir_duplicatas and chave_tit in chaves_existentes:
            ignorados += 1
            continue

        novas_linhas.append({
            "id_ref": f"REF{prox_id:03d}",
            "base_busca": args.base.strip(),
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

    print(f"[IMPORTAÇÃO] Arquivo: {caminho_entrada.name} | Base: {args.base}")
    print(f"  - Registros lidos no arquivo: {len(extraidos)}")
    print(f"  - Novos registros anexados em 01_identificacao_bruta.csv: {len(novas_linhas)}")
    print(f"  - Ignorados (título já presente na base): {ignorados}")


if __name__ == "__main__":
    main()
