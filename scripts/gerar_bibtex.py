"""Gera arquivo de referências BibTeX a partir do corpus final da RSL (PRISMA).

Este módulo consolida os metadados bibliográficos dos estudos incluídos na
Revisão Sistemática da Literatura, cruzando o corpus final de extração com a
base de identificação bruta para enriquecer os registros estruturados e
exportar um arquivo ``.bib`` pronto para uso em documentos LaTeX.

As regras aplicadas na geração das entradas BibTeX incluem:
    1. Cruzamento relacional via ``id_ref`` entre
       ``03_corpus_final_extracao.csv`` e ``01_identificacao_bruta.csv``.
    2. Fallback heurístico a partir da string ``citacao_abnt`` quando os
       campos estruturados de autoria, título ou ano estiverem ausentes.
    3. Construção determinística de chaves de citação no padrão
       ``<sobrenome><ano>_<id_ref>`` em caracteres ASCII minúsculos.
    4. Classificação automática do tipo de publicação (``@article``,
       ``@inproceedings`` ou ``@misc``) com mapeamento adequado do veículo
       (``journal``, ``booktitle`` ou ``howpublished``).
    5. Escapamento de caracteres reservados do LaTeX (``&``, ``%``, ``_``) e
       preservação do ``id_ref`` e do eixo temático no campo ``note``.

Entradas:
    - ``dados/03_corpus_final_extracao.csv``: Corpus final com ``id_ref``,
      ``citacao_abnt`` e ``eixo_principal``.
    - ``dados/01_identificacao_bruta.csv`` (opcional): Metadados estruturados
      (``titulo``, ``autores``, ``ano``, ``veiculo_publicacao``,
      ``doi_ou_url``).

Saídas:
    - ``report/corpus_final.bib``: Arquivo BibTeX formatado em UTF-8.
"""

from pathlib import Path
import re
import unicodedata

import pandas as pd

TERMOS_EVENTOS: tuple[str, ...] = (
    "anais",
    "congresso",
    "simpósio",
    "simposio",
    "workshop",
    "proceedings",
)

TERMOS_LITERATURA_CINZENTA: tuple[str, ...] = (
    "dissertação",
    "dissertacao",
    "tese",
    "monografia",
    "repositório",
    "repositorio",
)

COLUNAS_METADADOS_ID: tuple[str, ...] = (
    "id_ref",
    "titulo",
    "autores",
    "ano",
    "veiculo_publicacao",
    "doi_ou_url",
    "base_busca",
)


def carregar_csv_seguro(caminho: str | Path) -> pd.DataFrame:
    """Carrega arquivo CSV em UTF-8 com detecção automática de separador.

    Args:
        caminho: Caminho para o arquivo CSV (separado por ``,`` ou ``;``).

    Returns:
        DataFrame carregado com codificação UTF-8.
    """
    return pd.read_csv(caminho, sep=None, engine="python", encoding="utf-8")


def normalizar_chave_bibtex(texto: str | None) -> str:
    """Remove acentos e caracteres especiais para compor a chave BibTeX.

    Args:
        texto: Fragmento textual (como sobrenome) a ser higienizado.

    Returns:
        String alfanumérica ASCII em letras minúsculas.
    """
    nfkd = unicodedata.normalize("NFKD", str(texto or ""))
    sem_acento = "".join(c for c in nfkd if not unicodedata.combining(c))
    apenas_letras = re.sub(r"[^a-zA-Z0-9]", "", sem_acento)
    return apenas_letras.lower()


def escapar_bibtex(texto: str | None) -> str:
    """Escapa caracteres reservados do LaTeX/BibTeX e remove quebras de linha.

    Args:
        texto: Conteúdo textual bruto do campo bibliográfico.

    Returns:
        Texto higienizado com ``&``, ``%`` e ``_`` devidamente escapados, ou
        string vazia quando nulo.
    """
    if texto is None or pd.isna(texto):
        return ""
    s = str(texto).strip().replace("", " ")
    s = s.replace("&", "\\&").replace("%", "\\%").replace("_", "\\_")
    return s


def extrair_metadados_abnt(citacao: str | None) -> tuple[str, str, str]:
    """Extrai autores, título e ano aproximados de uma referência ABNT.

    Utilizado como mecanismo de contingência quando o registro do corpus
    final não possui correspondência estruturada em
    ``01_identificacao_bruta.csv``.

    Args:
        citacao: String da referência bibliográfica formatada segundo a ABNT.

    Returns:
        Tupla ``(autores, titulo, ano)`` estimada a partir da pontuação da
        citação (assume ``"2024"`` como ano padrão se não localizado).
    """
    texto = str(citacao or "").strip()
    match_ano = re.search(r" (20[0-2][0-9]|19[0-9]{2}) ", texto)
    ano = match_ano.group(1) if match_ano else "2024"

    partes = texto.split(". ")
    autores = partes[0].strip() if len(partes) > 0 else "Autor Desconhecido"
    titulo = partes[1].strip() if len(partes) > 1 else texto
    return autores, titulo, ano


def gerar_bibtex(
    diretorio_dados: str | Path = "dados",
    arquivo_saida: str | Path = "report/corpus_final.bib",
) -> None:
    """Gera o arquivo BibTeX consolidado a partir dos CSVs da RSL.

    Realiza a junção à esquerda entre ``03_corpus_final_extracao.csv`` e
    ``01_identificacao_bruta.csv``, infere o tipo de entrada BibTeX mais
    adequado para cada referência e grava o arquivo ``.bib`` resultante.

    Args:
        diretorio_dados: Diretório contendo os arquivos CSV de entrada.
        arquivo_saida: Caminho de destino para o arquivo ``.bib`` gerado.
    """
    pasta_dados = Path(diretorio_dados)
    caminho_saida = Path(arquivo_saida)
    caminho_corpus = pasta_dados / "03_corpus_final_extracao.csv"
    caminho_id = pasta_dados / "01_identificacao_bruta.csv"

    df_cor = carregar_csv_seguro(caminho_corpus)

    # Cruza com 01_identificacao_bruta.csv pelo id_ref para obter metadados estruturados
    if caminho_id.exists():
        df_id = carregar_csv_seguro(caminho_id)
        colunas_meta = [
            c for c in COLUNAS_METADADOS_ID if c in df_id.columns
        ]
        df_merged = pd.merge(
            df_cor,
            df_id[colunas_meta],
            on="id_ref",
            how="left",
            suffixes=("", "_id"),
        )
    else:
        df_merged = df_cor.copy()

    entradas: list[str] = [
        "% ==========================================================================",
        "% Corpus Final - Revisão Sistemática da Literatura (Protocolo PRISMA)",
        "% Repositório: https://github.com/ifmt-danilosantos/rsl-racismo-algoritmico-llm-ept",
        "% Arquivo gerado automaticamente a partir de dados/03_corpus_final_extracao.csv",
        "% ==========================================================================",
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
        if pd.isna(autores) or str(autores).strip() in {"", "nan", "None"}:
            autores_ext, titulo_ext, ano_ext = extrair_metadados_abnt(
                citacao_abnt
            )
            autores = autores_ext
            if pd.isna(titulo) or str(titulo).strip() in {"", "nan", "None"}:
                titulo = titulo_ext
            if pd.isna(ano) or str(ano).strip() in {
                "",
                "nan",
                "None",
                "XXXX",
            }:
                ano = ano_ext

        primeiro_sobrenome = (
            normalizar_chave_bibtex(str(autores).split(",")[0].split()[0])
            if str(autores).strip()
            else "ref"
        )
        ano_limpo = re.sub(r"[^0-9]", "", str(ano)) or "2024"
        chave = f"{primeiro_sobrenome}{ano_limpo}_{id_ref.lower().replace('-', '')}"

        # Define tipo de entrada BibTeX
        veiculo_str = str(veiculo).lower() if not pd.isna(veiculo) else ""
        if any(termo in veiculo_str for termo in TERMOS_EVENTOS):
            tipo_bib = "inproceedings"
            campo_veiculo = "booktitle"
        elif any(termo in veiculo_str for termo in TERMOS_LITERATURA_CINZENTA):
            tipo_bib = "misc"
            campo_veiculo = "howpublished"
        else:
            tipo_bib = "article"
            campo_veiculo = "journal"

        linhas_entrada = [
            f"@{tipo_bib}{{{chave},",
            f"  author       = {{{escapar_bibtex(autores)}}},",
            f"  title        = {{{{{escapar_bibtex(titulo)}}}}},",
            f"  year         = {{{ano_limpo}}},",
        ]

        if not pd.isna(veiculo) and str(veiculo).strip() not in {
            "",
            "nan",
            "None",
        }:
            linhas_entrada.append(
                f"  {campo_veiculo:<12} = {{{escapar_bibtex(veiculo)}}},"
            )

        if doi_url and doi_url not in {"nan", "None", ""}:
            if doi_url.startswith("10.") or "doi.org/" in doi_url:
                doi_limpo = doi_url.split("doi.org/")[-1]
                linhas_entrada.append(f"  doi          = {{{doi_limpo}}},")
            if doi_url.startswith("http"):
                linhas_entrada.append(f"  url          = {{{doi_url}}},")

        nota_parts = [f"ID-RSL: {id_ref}"]
        if not pd.isna(eixo) and str(eixo).strip() not in {"", "nan", "None"}:
            nota_parts.append(f"Eixo: {escapar_bibtex(eixo)}")
        linhas_entrada.append(f"  note         = {{{' | '.join(nota_parts)}}}")
        linhas_entrada.append("}")

        entradas.append("".join(linhas_entrada))

    caminho_saida.parent.mkdir(parents=True, exist_ok=True)
    caminho_saida.write_text("".join(entradas), encoding="utf-8")

    print(
        f"[SUCESSO] Arquivo BibTeX gerado com {len(df_merged)} referências "
        f"em '{caminho_saida}'."
    )


if __name__ == "__main__":
    gerar_bibtex()
