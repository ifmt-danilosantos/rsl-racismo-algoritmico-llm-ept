"""Módulo de busca bibliográfica automatizada em APIs científicas abertas.

Este script realiza consultas paginadas (via cursor) nas APIs REST do OpenAlex
e da Crossref para alimentar a etapa de identificação bruta de Revisões
Sistemáticas da Literatura (RSL) no protocolo PRISMA. Inclui higienização
de metadados, reconstrução de resumos indexados, deduplicação incremental
por DOI ou título normalizado e registro de logs estruturados para auditoria.

Exemplo de uso via linha de comando:
    $ python utilitarios/buscar_apis_abertas.py \\
        --string '("machine learning" AND "agriculture")' \\
        --fonte ambas \\
        --ano-inicio 2020 \\
        --ano-fim 2026
"""

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import time
from typing import Any
import unicodedata

import pandas as pd
import requests

DIRETORIO_RAIZ: Path = Path(__file__).resolve().parents[2]
DATAPACKAGE_PATH: Path = DIRETORIO_RAIZ / "datapackage.json"
ARQUIVO_SAIDA_PADRAO: Path = DIRETORIO_RAIZ / "dados" / "01_identificacao_bruta.csv"
LOG_BUSCAS_PATH: Path = DIRETORIO_RAIZ / "logs" / "historico_buscas_prisma.json"

EMAIL_CONTATO: str = os.getenv("EMAIL_CONTATO", "").strip()
CONTATO_UA: str = f"mailto:{EMAIL_CONTATO}; " if EMAIL_CONTATO else ""

COLUNAS_01: list[str] = [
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

HEADERS: dict[str, str] = {
    "User-Agent": f"RSL-PRISMA-OpenScience/2.0 ({CONTATO_UA})"
}


def resolver_caminho_saida() -> Path:
    """Resolve o caminho do arquivo CSV de identificação bruta.

    Lê o manifesto `datapackage.json` na raiz do projeto para localizar o
    recurso nomeado ``01_identificacao_bruta``. Caso o manifesto não exista,
    esteja corrompido ou não contenha o recurso, retorna o caminho padrão.

    Returns:
        Path: Caminho absoluto para o arquivo CSV de saída.
    """
    if DATAPACKAGE_PATH.exists():
        try:
            dp = json.loads(DATAPACKAGE_PATH.read_text(encoding="utf-8"))
            for res in dp.get("resources", []):
                if res.get("name") == "01_identificacao_bruta":
                    return DIRETORIO_RAIZ / res["path"]
        except (OSError, json.JSONDecodeError, KeyError):
            pass
    return ARQUIVO_SAIDA_PADRAO


def limpar_texto(texto: str | None) -> str:
    """Remove marcações HTML/XML e normaliza espaços em branco de uma string.

    Args:
        texto: Texto bruto extraído dos metadados da API (pode ser None ou vazio).

    Returns:
        str: Texto higienizado em linha única, sem tags ou espaços redundantes.
    """
    if not texto:
        return ""
    limpo = re.sub(r"<[^>]+>", " ", str(texto))
    limpo = re.sub(r"[\r\n\t]+", " ", limpo)
    limpo = re.sub(r"\s{2,}", " ", limpo)
    return limpo.strip()


def reconstruir_resumo_openalex(inverted_index: dict[str, list[int]] | None) -> str:
    """Reconstrói o texto corrido do resumo a partir do índice invertido do OpenAlex.

    A API do OpenAlex fornece resumos no formato ``{palavra: [posicoes]}`` por
    questões de direitos autorais. Esta função remonta a sequência original
    ordenando os tokens pelos seus índices numéricos.

    Args:
        inverted_index: Dicionário mapeando termos às suas posições no texto.

    Returns:
        str: Resumo reconstruído e limpo, ou string vazia se indisponível.
    """
    if not inverted_index or not isinstance(inverted_index, dict):
        return ""
    posicoes: dict[int, str] = {}
    for palavra, idxs in inverted_index.items():
        for pos in idxs:
            posicoes[pos] = palavra
    if not posicoes:
        return ""
    texto = " ".join(posicoes[i] for i in sorted(posicoes.keys()))
    return limpar_texto(texto)


def normalizar_chave_dedup(titulo: str, doi_ou_url: str = "") -> str:
    """Gera uma chave canônica para deduplicação de registros bibliográficos.

    Prioriza o identificador DOI (removendo prefixos de resolver HTTP/HTTPS).
    Quando o DOI não é válido ou está ausente, gera uma chave alfanumérica
    baseada no título normalizado (minúsculas, sem acentuação ou pontuação).

    Args:
        titulo: Título da publicação científica.
        doi_ou_url: Identificador DOI ou URL de acesso da publicação.

    Returns:
        str: Chave prefixada com ``doi:`` ou ``tit:`` para comparação exata.
    """
    doi_limpo = re.sub(
        r"^https?://(dx\.)?doi\.org/", "", str(doi_ou_url).strip().lower()
    )
    if doi_limpo.startswith("10.") and "/" in doi_limpo:
        return f"doi:{doi_limpo}"

    nfkd = unicodedata.normalize("NFKD", str(titulo).lower())
    sem_acento = "".join(c for c in nfkd if not unicodedata.combining(c))
    return f"tit:{re.sub(r'[^a-z0-9]', '', sem_acento)}"


def obter_proximo_indice(df: pd.DataFrame) -> int:
    """Calcula o próximo número sequencial para geração de identificadores ``REFxxx``.

    Args:
        df: DataFrame contendo os registros previamente coletados.

    Returns:
        int: Próximo inteiro disponível (inicia em 1 se o DataFrame estiver vazio).
    """
    coluna_id = "id_estudo" if "id_estudo" in df.columns else "id_ref"
    if df.empty or coluna_id not in df.columns:
        return 1
    numeros = [
        int(m[0])
        for val in df[coluna_id]
        if (m := re.findall(r"\d+", str(val)))
    ]
    return (max(numeros) + 1) if numeros else 1


def consultar_openalex(
    query: str,
    ano_inicio: int,
    ano_fim: int,
    limite: int | None = None,
    apenas_titulo_resumo: bool = True,
) -> tuple[list[dict[str, str]], int]:
    """Consulta a API do OpenAlex utilizando paginação baseada em cursor.

    Args:
        query: Expressão ou termos de busca.
        ano_inicio: Ano inicial do recorte temporal (inclusivo).
        ano_fim: Ano final do recorte temporal (inclusivo).
        limite: Quantidade máxima de registros a recuperar. Se ``None``, coleta
            todas as páginas disponíveis.
        apenas_titulo_resumo: Se ``True``, restringe a busca aos campos de
            título e resumo; se ``False``, realiza busca ampla em metadados/texto.

    Returns:
        tuple[list[dict[str, str]], int]: Tupla contendo a lista de registros
        normalizados no esquema do projeto e o total de resultados reportado
        pela API para a consulta.

    Raises:
        requests.HTTPError: Se a API retornar status HTTP de erro (4xx ou 5xx).
        requests.RequestException: Em caso de falha de rede ou timeout.
    """
    url = "https://api.openalex.org/works"
    filtros = [f"publication_year:{ano_inicio}-{ano_fim}"]
    params: dict[str, Any] = {
        "per-page": 200,
        "cursor": "*",
    }

    if apenas_titulo_resumo:
        filtros.append(f"title_and_abstract.search:{query}")
    else:
        params["search"] = query

    params["filter"] = ",".join(filtros)

    resultados: list[dict[str, str]] = []
    total_api = 0

    while True:
        resp = requests.get(url, params=params, headers=HEADERS, timeout=30)
        resp.raise_for_status()
        dados = resp.json()

        if total_api == 0:
            total_api = int(dados.get("meta", {}).get("count", 0))

        itens = dados.get("results", [])
        if not itens:
            break

        for item in itens:
            titulo = limpar_texto(item.get("title") or item.get("display_name") or "")
            if not titulo:
                continue

            autores_lista = [
                limpar_texto(a.get("author", {}).get("display_name", ""))
                for a in item.get("authorships", [])
                if a.get("author", {}).get("display_name")
            ]
            autores = "; ".join(autores_lista) if autores_lista else "N/A"
            ano = str(item.get("publication_year") or "")

            primary_loc = item.get("primary_location") or {}
            source = primary_loc.get("source") or {}
            veiculo = limpar_texto(source.get("display_name") or "N/A")

            doi = item.get("doi") or ""
            landing = primary_loc.get("landing_page_url") or item.get("id") or "N/A"
            link = doi if doi else landing

            resumo = reconstruir_resumo_openalex(item.get("abstract_inverted_index"))

            resultados.append({
                "base_busca": "OpenAlex API",
                "titulo": titulo,
                "autores": autores,
                "ano": ano,
                "veiculo_publicacao": veiculo,
                "doi_ou_url": link,
                "resumo": resumo,
            })

            if limite and len(resultados) >= limite:
                return resultados, total_api

        proximo_cursor = dados.get("meta", {}).get("next_cursor")
        if not proximo_cursor:
            break

        params["cursor"] = proximo_cursor
        time.sleep(0.2)

    return resultados, total_api


def consultar_crossref(
    query: str,
    ano_inicio: int,
    ano_fim: int,
    limite: int | None = None,
) -> tuple[list[dict[str, str]], int]:
    """Consulta a API da Crossref utilizando paginação baseada em cursor.

    Sanitiza operadores booleanos explícitos (``AND``, ``OR``, ``NOT``) e
    parênteses da string de busca, pois o endpoint bibliográfico da Crossref
    interpreta esses tokens como termos literais de ruído.

    Args:
        query: Expressão ou termos de busca.
        ano_inicio: Ano inicial do recorte temporal (inclusivo).
        ano_fim: Ano final do recorte temporal (inclusivo).
        limite: Quantidade máxima de registros a recuperar. Se ``None``, coleta
            todas as páginas disponíveis.

    Returns:
        tuple[list[dict[str, str]], int]: Tupla contendo a lista de registros
        normalizados no esquema do projeto e o total de resultados reportado
        pela API.

    Raises:
        requests.HTTPError: Se a API retornar status HTTP de erro (4xx ou 5xx).
        requests.RequestException: Em caso de falha de rede ou timeout.
    """
    url = "https://api.crossref.org/works"
    query_limpa = re.sub(r"\b(AND|OR|NOT)\b", " ", query)
    query_limpa = re.sub(r'[()"]', " ", query_limpa)
    query_limpa = re.sub(r"\s{2,}", " ", query_limpa).strip()

    params: dict[str, Any] = {
        "query.bibliographic": query_limpa,
        "filter": f"from-pub-date:{ano_inicio}-01-01,until-pub-date:{ano_fim}-12-31",
        "rows": 200,
        "cursor": "*",
    }

    resultados: list[dict[str, str]] = []
    total_api = 0

    while True:
        resp = requests.get(url, params=params, headers=HEADERS, timeout=30)
        resp.raise_for_status()
        dados = resp.json()
        mensagem = dados.get("message", {})

        if total_api == 0:
            total_api = int(mensagem.get("total-results", 0))

        itens = mensagem.get("items", [])
        if not itens:
            break

        for item in itens:
            titulos = item.get("title") or []
            titulo = limpar_texto(titulos[0]) if titulos else ""
            if not titulo:
                continue

            autores_lista = []
            for au in item.get("author", []):
                nome = f"{au.get('given', '')} {au.get('family', '')}".strip()
                if nome:
                    autores_lista.append(limpar_texto(nome))
            autores = "; ".join(autores_lista) if autores_lista else "N/A"

            date_parts = (
                item.get("published-print", {}).get("date-parts")
                or item.get("published-online", {}).get("date-parts")
                or item.get("issued", {}).get("date-parts")
                or [[]]
            )
            ano = str(date_parts[0][0]) if date_parts and date_parts[0] else ""

            container = item.get("container-title") or []
            veiculo = limpar_texto(container[0]) if container else "N/A"

            doi = item.get("DOI", "")
            link = f"https://doi.org/{doi}" if doi else (item.get("URL") or "N/A")
            resumo = limpar_texto(item.get("abstract") or "")

            resultados.append({
                "base_busca": "Crossref API",
                "titulo": titulo,
                "autores": autores,
                "ano": ano,
                "veiculo_publicacao": veiculo,
                "doi_ou_url": link,
                "resumo": resumo,
            })

            if limite and len(resultados) >= limite:
                return resultados, total_api

        proximo_cursor = mensagem.get("next-cursor")
        if not proximo_cursor:
            break

        params["cursor"] = proximo_cursor
        time.sleep(0.2)

    return resultados, total_api


def registrar_log_prisma(registro: dict[str, Any]) -> None:
    """Anexa os metadados da execução ao histórico JSON de auditoria PRISMA.

    Cria o diretório de logs caso não exista e preserva os registros anteriores
    no arquivo JSON configurado em ``LOG_BUSCAS_PATH``.

    Args:
        registro: Dicionário contendo data da coleta, string utilizada, recorte
            temporal, estatísticas por fonte e contagem de deduplicação.
    """
    LOG_BUSCAS_PATH.parent.mkdir(parents=True, exist_ok=True)
    historico: list[dict[str, Any]] = []
    if LOG_BUSCAS_PATH.exists():
        try:
            historico = json.loads(LOG_BUSCAS_PATH.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            historico = []
    historico.append(registro)
    LOG_BUSCAS_PATH.write_text(
        json.dumps(historico, ensure_ascii=False, indent=2), encoding="utf-8"
    )


def main() -> None:
    """Ponto de entrada CLI para execução das buscas, deduplicação e persistência."""
    parser = argparse.ArgumentParser(
        description=(
            "Executa busca bibliográfica paginada em OpenAlex/Crossref e "
            "alimenta 01_identificacao_bruta.csv."
        )
    )
    parser.add_argument(
        "--string", required=True, help="Termos ou string booleana de busca."
    )
    parser.add_argument(
        "--fonte",
        choices=["openalex", "crossref", "ambas"],
        default="ambas",
        help="Base(s) científica(s) a consultar (padrão: ambas).",
    )
    parser.add_argument(
        "--ano-inicio",
        type=int,
        default=2016,
        help="Ano inicial do filtro de publicação (padrão: 2016).",
    )
    parser.add_argument(
        "--ano-fim",
        type=int,
        default=2026,
        help="Ano final do filtro de publicação (padrão: 2026).",
    )
    parser.add_argument(
        "--limite",
        type=int,
        default=None,
        help="Limite máximo por API (omita para coleta exaustiva de todas as páginas).",
    )
    parser.add_argument(
        "--busca-ampla",
        action="store_true",
        help="No OpenAlex, busca em texto completo/metadados gerais em vez de apenas título e resumo.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Executa a consulta e exibe estatísticas sem gravar alterações nos arquivos.",
    )
    args = parser.parse_args()

    arquivo_saida = resolver_caminho_saida()
    timestamp_coleta = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    coletados: list[dict[str, str]] = []
    totais_por_fonte: dict[str, dict[str, int]] = {}

    if args.fonte in {"openalex", "ambas"}:
        print(f"Consultando OpenAlex ({args.ano_inicio}-{args.ano_fim})...")
        itens_oa, total_oa = consultar_openalex(
            args.string,
            args.ano_inicio,
            args.ano_fim,
            limite=args.limite,
            apenas_titulo_resumo=not args.busca_ampla,
        )
        coletados.extend(itens_oa)
        totais_por_fonte["OpenAlex API"] = {
            "total_disponivel_na_base": total_oa,
            "total_baixado": len(itens_oa),
        }

    if args.fonte in {"crossref", "ambas"}:
        print(f"Consultando Crossref ({args.ano_inicio}-{args.ano_fim})...")
        itens_cr, total_cr = consultar_crossref(
            args.string,
            args.ano_inicio,
            args.ano_fim,
            limite=args.limite,
        )
        coletados.extend(itens_cr)
        totais_por_fonte["Crossref API"] = {
            "total_disponivel_na_base": total_cr,
            "total_baixado": len(itens_cr),
        }

    if arquivo_saida.exists():
        df_atual = pd.read_csv(arquivo_saida, dtype=str).fillna("")
    else:
        arquivo_saida.parent.mkdir(parents=True, exist_ok=True)
        df_atual = pd.DataFrame(columns=COLUNAS_01)

    # Garante presença de todas as colunas v2.0.0 mesmo em arquivos legados
    for col in COLUNAS_01:
        if col not in df_atual.columns:
            df_atual[col] = ""

    chaves_existentes: set[str] = set()
    for _, row in df_atual.iterrows():
        if row.get("doi_ou_url"):
            chaves_existentes.add(normalizar_chave_dedup("", row["doi_ou_url"]))
        if row.get("titulo"):
            chaves_existentes.add(normalizar_chave_dedup(row["titulo"], ""))

    prox_id = obter_proximo_indice(df_atual)
    novas_linhas: list[dict[str, str]] = []
    ignorados = 0

    for item in coletados:
        chave_doi = normalizar_chave_dedup("", item["doi_ou_url"])
        chave_tit = normalizar_chave_dedup(item["titulo"], "")

        if (chave_doi.startswith("doi:") and chave_doi in chaves_existentes) or (
            chave_tit in chaves_existentes
        ):
            ignorados += 1
            continue

        novas_linhas.append({
            "id_ref": f"REF{prox_id:03d}",
            "data_coleta": timestamp_coleta,
            "base_busca": item["base_busca"],
            "string_busca": args.string.strip(),
            "titulo": item["titulo"],
            "autores": item["autores"],
            "ano": item["ano"],
            "veiculo_publicacao": item["veiculo_publicacao"],
            "doi_ou_url": item["doi_ou_url"],
            "resumo": item["resumo"],
            "origem_dados": "Online",
        })
        if chave_doi.startswith("doi:"):
            chaves_existentes.add(chave_doi)
        chaves_existentes.add(chave_tit)
        prox_id += 1

    if not args.dry_run:
        if novas_linhas:
            df_final = pd.concat(
                [df_atual[COLUNAS_01], pd.DataFrame(novas_linhas)],
                ignore_index=True,
            )
            df_final.to_csv(arquivo_saida, index=False, encoding="utf-8")

        registrar_log_prisma({
            "data_coleta": timestamp_coleta,
            "string_busca": args.string.strip(),
            "recorte_temporal": f"{args.ano_inicio}-{args.ano_fim}",
            "fontes": totais_por_fonte,
            "novos_inseridos": len(novas_linhas),
            "duplicados_ignorados": ignorados,
            "arquivo_destino": str(arquivo_saida.relative_to(DIRETORIO_RAIZ)),
        })

    modo = " [DRY-RUN]" if args.dry_run else ""
    print(f"\n[BUSCA API{modo}] Concluída!")
    for fonte, stats in totais_por_fonte.items():
        print(
            f"  - {fonte}: {stats['total_baixado']} baixados de "
            f"{stats['total_disponivel_na_base']} disponíveis na base"
        )
    print(f"  - Novos registros únicos: {len(novas_linhas)}")
    print(f"  - Duplicados ignorados (DOI/Título): {ignorados}")


if __name__ == "__main__":
    main()
