"""Módulo de consolidação de planilhas bibliográficas (.csv, .xlsx e .xls).

Lê planilhas exportadas manualmente de repositórios científicos e agregadores
(como BDTD, Oasisbr, Google Scholar via Publish or Perish, Scopus ou Web of
Science), detecta automaticamente nomes heterogêneos de colunas em português
ou inglês (com suporte a sobrescrita manual via CLI), padroniza identificadores
DOI/URL e anexa registros únicos ao arquivo ``dados/01_identificacao_bruta.csv``.

Exemplo de uso via linha de comando:
    $ python utilitarios/mesclar_planilhas_busca.py \\
        --arquivo resultados_scopus.csv \\
        --base "Scopus" \\
        --string '("precision agriculture" AND "machine learning")'
"""

import argparse
from pathlib import Path
import re
from typing import Any
import unicodedata

import pandas as pd

DIRETORIO_RAIZ: Path = Path(__file__).resolve().parents[2]
ARQUIVO_SAIDA: Path = DIRETORIO_RAIZ / "dados" / "01_identificacao_bruta.csv"

COLUNAS_01: list[str] = [
    "id_ref",
    "base_busca",
    "string_busca",
    "titulo",
    "autores",
    "ano",
    "veiculo_publicacao",
    "doi_ou_url",
]

# Mapeamento de sinônimos comuns de exportações de planilhas acadêmicas (normalizados)
SINONIMOS_COLUNAS: dict[str, list[str]] = {
    "titulo": [
        "titulo",
        "title",
        "documenttitle",
        "articletitle",
        "ti",
        "obra",
        "nome",
    ],
    "autores": [
        "autores",
        "autor",
        "authors",
        "author",
        "au",
        "creators",
        "criadores",
    ],
    "ano": [
        "ano",
        "year",
        "publicationyear",
        "py",
        "data",
        "date",
        "anopublicacao",
    ],
    "veiculo_publicacao": [
        "veiculopublicacao",
        "veiculo",
        "source",
        "sourcetitle",
        "journal",
        "periodico",
        "revista",
        "evento",
        "booktitle",
        "publisher",
        "instituicao",
        "programa",
    ],
    "doi": ["doi", "do", "digitalobjectidentifier"],
    "url": [
        "url",
        "articleurl",
        "link",
        "uri",
        "endereco",
        "sourceurl",
        "fulltexturl",
    ],
}


def normalizar_chave_coluna(nome: str) -> str:
    """Normaliza o cabeçalho de uma coluna para comparação heurística.

    Converte para minúsculas, remove diacríticos (acentos) via decomposição
    Unicode NFKD e descarta caracteres não alfanuméricos.

    Args:
        nome: Nome bruto da coluna na planilha de origem.

    Returns:
        str: Chave alfanumérica normalizada (ex.: ``"Document Title"`` ->
        ``"documenttitle"``).
    """
    nfkd = unicodedata.normalize("NFKD", str(nome).lower())
    sem_acento = "".join(c for c in nfkd if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]", "", sem_acento)


def limpar_texto(valor: Any) -> str:
    """Higieniza o valor de uma célula da planilha em linha única.

    Trata valores ausentes do pandas (``NaN``/``None``) retornando string vazia
    e normaliza quebras de linha, tabulações e espaços múltiplos.

    Args:
        valor: Valor bruto lido de uma célula do DataFrame.

    Returns:
        str: Texto limpo sem quebras de linha ou espaços redundantes.
    """
    if pd.isna(valor):
        return ""
    texto = re.sub(r"[\r\n\t]+", " ", str(valor))
    texto = re.sub(r"\s{2,}", " ", texto)
    return texto.strip()


def normalizar_chave_dedup(titulo: str) -> str:
    """Gera uma chave alfanumérica normalizada do título para deduplicação.

    Args:
        titulo: Título da publicação científica.

    Returns:
        str: Título em minúsculas, sem acentuação, espaços ou pontuação.
    """
    nfkd = unicodedata.normalize("NFKD", str(titulo).lower())
    sem_acento = "".join(c for c in nfkd if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]", "", sem_acento)


def padronizar_doi_url(doi: str, url: str) -> str:
    """Normaliza identificadores DOI ou URLs de acesso em formato canônico.

    Prioriza o DOI (convertendo prefixos ``doi:`` ou códigos ``10.xxxx/...``
    para ``https://doi.org/...``). Caso o DOI esteja ausente ou inválido,
    utiliza a URL HTTP/HTTPS fornecida ou retorna ``"N/A"``.

    Args:
        doi: Valor extraído da coluna de DOI.
        url: Valor extraído da coluna de URL/link.

    Returns:
        str: Link HTTPS padronizado ou ``"N/A"`` se nenhum identificador válido
        estiver disponível.
    """
    doi_limpo = re.sub(
        r"^doi:\s*", "", str(doi).strip(), flags=re.IGNORECASE
    ).replace(" ", "")
    if re.match(r"^10\.\d{4,9}/[-._;()/:A-Za-z0-9]+$", doi_limpo):
        return f"https://doi.org/{doi_limpo}"
    if doi_limpo.lower().startswith("http"):
        return re.sub(
            r"^https?://(dx\.)?doi\.org/",
            "https://doi.org/",
            doi_limpo,
            flags=re.IGNORECASE,
        )

    url_limpa = str(url).strip()
    if url_limpa.lower().startswith("http"):
        return re.sub(
            r"^https?://(dx\.)?doi\.org/",
            "https://doi.org/",
            url_limpa,
            flags=re.IGNORECASE,
        )
    return "N/A"


def ler_planilha_robusta(caminho: Path) -> pd.DataFrame:
    """Lê planilhas Excel ou CSV com detecção automática de delimitador e encoding.

    Para arquivos ``.csv``, utiliza o motor Python do pandas com detecção
    automática de separador (``sep=None``) e tenta múltiplas codificações
    (``utf-8-sig``, ``utf-8``, ``latin-1``, ``cp1252``).

    Args:
        caminho: Caminho para o arquivo ``.csv``, ``.xlsx`` ou ``.xls``.

    Returns:
        pd.DataFrame: DataFrame com todas as colunas tipadas como string e
        valores nulos preenchidos com ``""``.

    Raises:
        ValueError: Se a extensão do arquivo não for suportada ou se nenhuma
            codificação conseguir decodificar o CSV.
    """
    ext = caminho.suffix.lower()
    if ext in {".xlsx", ".xls"}:
        return pd.read_excel(caminho, dtype=str).fillna("")
    if ext == ".csv":
        for enc in ("utf-8-sig", "utf-8", "latin-1", "cp1252"):
            try:
                return pd.read_csv(
                    caminho,
                    sep=None,
                    engine="python",
                    encoding=enc,
                    dtype=str,
                ).fillna("")
            except UnicodeDecodeError:
                continue
        raise ValueError(f"Não foi possível decodificar o CSV: {caminho}")
    raise ValueError(
        f"Formato não suportado ({ext}). Use .csv, .xlsx ou .xls."
    )


def mapear_colunas(df: pd.DataFrame, overrides: dict[str, str]) -> dict[str, str]:
    """Mapeia os campos canônicos do projeto às colunas reais da planilha.

    Aplica primeiro os mapeamentos explícitos passados em ``overrides`` e, para
    os demais campos, busca correspondência usando ``SINONIMOS_COLUNAS``.

    Args:
        df: DataFrame carregado da planilha de origem.
        overrides: Dicionário com nomes exatos de colunas informados via CLI.

    Returns:
        dict[str, str]: Dicionário mapeando cada campo destino detectado ao
        nome exato da coluna no DataFrame de origem.

    Raises:
        ValueError: Se uma coluna informada manualmente não existir no
            DataFrame ou se a coluna obrigatória ``titulo`` não for encontrada.
    """
    indice_normalizado = {normalizar_chave_coluna(c): c for c in df.columns}
    mapeamento: dict[str, str] = {}

    for campo_destino, candidatos in SINONIMOS_COLUNAS.items():
        if overrides.get(campo_destino):
            col_manual = overrides[campo_destino]
            if col_manual not in df.columns:
                raise ValueError(
                    f"Coluna informada '{col_manual}' não existe na planilha. "
                    f"Colunas disponíveis: {list(df.columns)}"
                )
            mapeamento[campo_destino] = col_manual
            continue

        for cand in candidatos:
            if cand in indice_normalizado:
                mapeamento[campo_destino] = indice_normalizado[cand]
                break

    if "titulo" not in mapeamento:
        raise ValueError(
            "Não foi possível detectar automaticamente a coluna de título. "
            f"Use --col-titulo. Colunas encontradas: {list(df.columns)}"
        )
    return mapeamento


def obter_proximo_indice(df: pd.DataFrame) -> int:
    """Calcula o próximo número sequencial para geração de identificadores ``REFxxx``.

    Args:
        df: DataFrame contendo os registros previamente armazenados.

    Returns:
        int: Próximo inteiro disponível (inicia em 1 se o DataFrame estiver vazio).
    """
    if df.empty or "id_ref" not in df.columns:
        return 1
    numeros = [
        int(m[0])
        for val in df["id_ref"]
        if (m := re.findall(r"\d+", str(val)))
    ]
    return (max(numeros) + 1) if numeros else 1


def main() -> None:
    """Ponto de entrada CLI para leitura, mapeamento, deduplicação e mesclagem."""
    parser = argparse.ArgumentParser(
        description=(
            "Mescla planilhas CSV/Excel de busca acadêmica em "
            "dados/01_identificacao_bruta.csv."
        )
    )
    parser.add_argument(
        "--arquivo",
        required=True,
        help="Caminho da planilha (.csv, .xlsx ou .xls).",
    )
    parser.add_argument(
        "--base",
        required=True,
        help="Nome da base de busca (ex.: 'BDTD', 'Google Scholar').",
    )
    parser.add_argument(
        "--string",
        required=True,
        help="String booleana exata utilizada na consulta.",
    )
    parser.add_argument(
        "--col-titulo",
        default="",
        help="Nome exato da coluna de título (opcional).",
    )
    parser.add_argument(
        "--col-autores",
        default="",
        help="Nome exato da coluna de autores (opcional).",
    )
    parser.add_argument(
        "--col-ano",
        default="",
        help="Nome exato da coluna de ano (opcional).",
    )
    parser.add_argument(
        "--col-veiculo",
        default="",
        help="Nome exato da coluna de veículo/fonte (opcional).",
    )
    parser.add_argument(
        "--col-doi",
        default="",
        help="Nome exato da coluna de DOI (opcional).",
    )
    parser.add_argument(
        "--col-url",
        default="",
        help="Nome exato da coluna de URL (opcional).",
    )
    parser.add_argument(
        "--permitir-duplicatas",
        action="store_true",
        help="Permite anexar registros mesmo que o título já exista na base bruta.",
    )
    args = parser.parse_args()

    caminho_entrada = Path(args.arquivo)
    if not caminho_entrada.exists():
        raise FileNotFoundError(f"Planilha não encontrada: {caminho_entrada}")

    df_origem = ler_planilha_robusta(caminho_entrada)
    overrides = {
        "titulo": args.col_titulo,
        "autores": args.col_autores,
        "ano": args.col_ano,
        "veiculo_publicacao": args.col_veiculo,
        "doi": args.col_doi,
        "url": args.col_url,
    }
    mapa = mapear_colunas(df_origem, overrides)

    if ARQUIVO_SAIDA.exists():
        df_atual = pd.read_csv(ARQUIVO_SAIDA, dtype=str).fillna("")
    else:
        ARQUIVO_SAIDA.parent.mkdir(parents=True, exist_ok=True)
        df_atual = pd.DataFrame(columns=COLUNAS_01)

    chaves_existentes: set[str] = {
        normalizar_chave_dedup(t) for t in df_atual.get("titulo", []) if t
    }
    prox_id = obter_proximo_indice(df_atual)

    novas_linhas: list[dict[str, str]] = []
    ignorados_dup = 0
    ignorados_vazios = 0

    for _, row in df_origem.iterrows():
        titulo = limpar_texto(row.get(mapa["titulo"], ""))
        if not titulo:
            ignorados_vazios += 1
            continue

        chave_tit = normalizar_chave_dedup(titulo)
        if not args.permitir_duplicatas and chave_tit in chaves_existentes:
            ignorados_dup += 1
            continue

        autores_raw = limpar_texto(row.get(mapa.get("autores", ""), ""))
        autores = autores_raw if autores_raw else "N/A"

        ano_raw = limpar_texto(row.get(mapa.get("ano", ""), ""))
        ano_match = re.search(r"\d{4}", ano_raw)
        ano = ano_match.group(0) if ano_match else "XXXX"

        veiculo = (
            limpar_texto(row.get(mapa.get("veiculo_publicacao", ""), ""))
            or "N/A"
        )
        doi_val = limpar_texto(row.get(mapa.get("doi", ""), ""))
        url_val = limpar_texto(row.get(mapa.get("url", ""), ""))
        link = padronizar_doi_url(doi_val, url_val)

        novas_linhas.append({
            "id_ref": f"REF{prox_id:03d}",
            "base_busca": args.base.strip(),
            "string_busca": args.string.strip(),
            "titulo": titulo,
            "autores": autores,
            "ano": ano,
            "veiculo_publicacao": veiculo,
            "doi_ou_url": link,
        })
        chaves_existentes.add(chave_tit)
        prox_id += 1

    if novas_linhas:
        df_final = pd.concat(
            [df_atual, pd.DataFrame(novas_linhas)], ignore_index=True
        )
        df_final.to_csv(ARQUIVO_SAIDA, index=False, encoding="utf-8")

    print(f"[MESCLAGEM] Planilha: {caminho_entrada.name} | Base: {args.base}")
    print(f"  - Mapeamento detectado: {mapa}")
    print(
        f"  - Novos registros anexados em 01_identificacao_bruta.csv: {len(novas_linhas)}"
    )
    print(f"  - Ignorados (título já existente): {ignorados_dup}")
    print(f"  - Ignorados (linhas sem título): {ignorados_vazios}")


if __name__ == "__main__":
    main()
