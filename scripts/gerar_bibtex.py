import os
import re
import unicodedata
import pandas as pd


def carregar_csv_seguro(caminho):
    """Carrega CSV em UTF-8 detectando automaticamente separador (',' ou ';')."""
    return pd.read_csv(caminho, sep=None, engine="python", encoding="utf-8")


def normalizar_chave_bibtex(texto):
    """Remove acentos e caracteres especiais para compor a chave BibTeX."""
    nfkd = unicodedata.normalize("NFKD", str(texto))
    sem_acento = "".join(c for c in nfkd if not unicodedata.combining(c))
    apenas_letras = re.sub(r"[^a-zA-Z0-9]", "", sem_acento)
    return apenas_letras.lower()


def escapar_bibtex(texto):
    """Escapa caracteres reservados do LaTeX/BibTeX e remove quebras de linha."""
    if pd.isna(texto):
        return ""
    s = str(texto).strip().replace("\n", " ")
    s = s.replace("&", "\\&").replace("%", "\\%").replace("_", "\\_")
    return s


def extrair_metadados_abnt(citacao):
    """
    Extrai autores, título e ano aproximados de uma referência ABNT
    caso a linha não possua metadados correspondentes em 01_identificacao_bruta.csv.
    """
    texto = str(citacao).strip()
    match_ano = re.search(r"\b(20[0-2][0-9]|19[0-9]{2})\b", texto)
    ano = match_ano.group(1) if match_ano else "2024"

    partes = texto.split(". ")
    autores = partes[0].strip() if len(partes) > 0 else "Autor Desconhecido"
    titulo = partes[1].strip() if len(partes) > 1 else texto
    return autores, titulo, ano


def gerar_bibtex(diretorio_dados="dados", arquivo_saida="report/corpus_final.bib"):
    caminho_corpus = os.path.join(diretorio_dados, "03_corpus_final_extracao.csv")
    caminho_id = os.path.join(diretorio_dados, "01_identificacao_bruta.csv")

    df_cor = carregar_csv_seguro(caminho_corpus)

    # Cruza com 01_identificacao_bruta.csv pelo id_ref para obter metadados estruturados
    if os.path.exists(caminho_id):
        df_id = carregar_csv_seguro(caminho_id)
        colunas_meta = [c for c in ["id_ref", "titulo", "autores", "ano", "veiculo_publicacao", "doi_ou_url", "base_busca"] if c in df_id.columns]
        df_merged = pd.merge(df_cor, df_id[colunas_meta], on="id_ref", how="left", suffixes=("", "_id"))
    else:
        df_merged = df_cor.copy()

    entradas = [
        "% ==========================================================================",
        "% Corpus Final - Revisão Sistemática da Literatura (Protocolo PRISMA)",
        "% Repositório: https://github.com/ifmt-danilosantos/rsl-racismo-algoritmico-llm-ept",
        "% Arquivo gerado automaticamente a partir de dados/03_corpus_final_extracao.csv",
        "% ==========================================================================\n"
    ]

    for _, row in df_merged.iterrows():
        id_ref = str(row.get("id_ref", "")).strip()
        citacao_abnt = str(row.get("citacao_abnt", "")).strip()

        autores = row.get("autores", "")
        titulo = row.get("titulo", "")
        ano = row.get("ano", "")
        veiculo = row.get("veiculo_publicacao", "")
        doi_url = str(row.get("doi_ou_url", "")).strip()
        eixo = row.get("eixo_principal", "")

        # Fallback para extração via string ABNT se os campos estruturados estiverem vazios
        if pd.isna(autores) or str(autores).strip() in ["", "nan", "None"]:
            autores_ext, titulo_ext, ano_ext = extrair_metadados_abnt(citacao_abnt)
            autores = autores_ext
            if pd.isna(titulo) or str(titulo).strip() in ["", "nan", "None"]:
                titulo = titulo_ext
            if pd.isna(ano) or str(ano).strip() in ["", "nan", "None", "XXXX"]:
                ano = ano_ext

        primeiro_sobrenome = normalizar_chave_bibtex(str(autores).split(",")[0].split()[0]) if str(autores).strip() else "ref"
        ano_limpo = re.sub(r"[^0-9]", "", str(ano)) or "2024"
        chave = f"{primeiro_sobrenome}{ano_limpo}_{id_ref.lower().replace('-', '')}"

        # Define tipo de entrada BibTeX
        veiculo_str = str(veiculo).lower() if not pd.isna(veiculo) else ""
        if any(termo in veiculo_str for termo in ["anais", "congresso", "simpósio", "simposio", "workshop", "proceedings"]):
            tipo_bib = "inproceedings"
            campo_veiculo = "booktitle"
        elif any(termo in veiculo_str for termo in ["dissertação", "dissertacao", "tese", "monografia", "repositório", "repositorio"]):
            tipo_bib = "misc"
            campo_veiculo = "howpublished"
        else:
            tipo_bib = "article"
            campo_veiculo = "journal"

        linhas_entrada = [
            f"@{tipo_bib}{{{chave},",
            f"  author       = {{{escapar_bibtex(autores)}}},",
            f"  title        = {{{{{escapar_bibtex(titulo)}}}}},",
            f"  year         = {{{ano_limpo}}},"
        ]

        if not pd.isna(veiculo) and str(veiculo).strip() not in ["", "nan", "None"]:
            linhas_entrada.append(f"  {campo_veiculo:<12} = {{{escapar_bibtex(veiculo)}}},")

        if doi_url and doi_url not in ["nan", "None", ""]:
            if doi_url.startswith("10.") or "doi.org/" in doi_url:
                doi_limpo = doi_url.split("doi.org/")[-1]
                linhas_entrada.append(f"  doi          = {{{doi_limpo}}},")
            if doi_url.startswith("http"):
                linhas_entrada.append(f"  url          = {{{doi_url}}},")

        nota_parts = [f"ID-RSL: {id_ref}"]
        if not pd.isna(eixo) and str(eixo).strip() not in ["", "nan", "None"]:
            nota_parts.append(f"Eixo: {escapar_bibtex(eixo)}")
        linhas_entrada.append(f"  note         = {{{' | '.join(nota_parts)}}}")
        linhas_entrada.append("}\n")

        entradas.append("\n".join(linhas_entrada))

    os.makedirs(os.path.dirname(arquivo_saida), exist_ok=True)
    with open(arquivo_saida, "w", encoding="utf-8") as f:
        f.write("\n".join(entradas))

    print(f"[SUCESSO] Arquivo BibTeX gerado com {len(df_merged)} referências em '{arquivo_saida}'.")


if __name__ == "__main__":
    gerar_bibtex()
