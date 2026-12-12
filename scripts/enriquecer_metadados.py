"""Enriquece metadados bibliográficos faltantes do corpus da RSL via APIs.

Este módulo integra a etapa de identificação da Revisão Sistemática da
Literatura (protocolo PRISMA), preenchendo lacunas em ``veiculo_publicacao``,
``doi_ou_url`` e ``ano`` por meio de consultas em cascata a bases acadêmicas
abertas, aplicando validação cruzada rigorosa para evitar colisões.

A ordem de resolução de metadados aplicada a cada registro incompleto é:
    1. Consulta direta por DOI na API Crossref (quando já existe DOI válido).
    2. Busca por título, sobrenome e ano na API OpenAlex.
    3. Busca por título e autor na API Crossref.
    4. Busca por título na API pública Semantic Scholar (anais e PDFs abertos).
    5. Busca na API v3 do CORE (quando ``CORE_API_KEY`` está configurada).

Recursos operacionais incluídos:
    - Reaproveitamento incremental de metadados já enriquecidos em execuções
      anteriores (``01_identificacao_bruta_enriquecido.csv``).
    - Cache negativo persistente (``CacheNegativo``) por assinatura de registro
      para evitar reconsultas redundantes à rede.
    - Respeito à lista de exclusão (``protocolo/blacklist_enriquecimento.json``).
    - Salvamento atômico periódico a cada 20 registros consultados.

Entradas:
    - ``dados/01_identificacao_unica.csv`` (ou ``01_identificacao_bruta.csv`` /
      caminho via ``--entrada``)
    - ``dados/02_triagem_decisao.csv``
    - ``protocolo/blacklist_enriquecimento.json``

Saídas:
    - ``dados/01_identificacao_bruta_enriquecido.csv``
    - ``logs/relatorio_enriquecimento.md``

Variáveis de Ambiente:
    EMAIL_CONTATO (str, opcional): E-mail enviado no ``User-Agent`` e no
        parâmetro ``mailto`` para acesso ao *polite pool* da OpenAlex/Crossref.
    CORE_API_KEY (str, opcional): Token Bearer para consultas na API v3 do
        repositório CORE.
"""

import argparse
from datetime import datetime, timezone
from difflib import SequenceMatcher
import json
import os
from pathlib import Path
import re
import sys
import time
import unicodedata
from urllib.parse import quote_plus

import pandas as pd
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

# Garante que a pasta de utilitários seja encontrada independente de onde o script é chamado
DIRETORIO_RAIZ: Path = Path(__file__).resolve().parent.parent

# Localiza automaticamente qualquer subpasta que contenha os módulos utilitários
for modulo in ("cache_negativo.py", "normalizacao_campos.py"):
    for caminho_mod in DIRETORIO_RAIZ.rglob(modulo):
        pasta_mod = str(caminho_mod.parent)
        if pasta_mod not in sys.path:
            sys.path.insert(0, pasta_mod)

from cache_negativo import CacheNegativo, gerar_assinatura_registro
from normalizacao_campos import (
    extrair_doi_puro,
    limpar_texto_bibliografico,
    normalizar_ano,
    normalizar_doi_ou_url,
)

# Caminhos do repositório
DATAPACKAGE_PATH: Path = DIRETORIO_RAIZ / "datapackage.json"
PASTA_DADOS: Path = DIRETORIO_RAIZ / "dados"
ARQUIVO_UNICA_PADRAO: Path = PASTA_DADOS / "01_identificacao_unica.csv"
ARQUIVO_BRUTA_PADRAO: Path = PASTA_DADOS / "01_identificacao_bruta.csv"
ARQUIVO_SAIDA_PADRAO: Path = (
    PASTA_DADOS / "01_identificacao_bruta_enriquecido.csv"
)
ARQUIVO_TRIAGEM_PADRAO: Path = PASTA_DADOS / "02_triagem_decisao.csv"
ARQUIVO_LOG: Path = DIRETORIO_RAIZ / "logs" / "relatorio_enriquecimento.md"
ARQUIVO_BLACKLIST: Path = (
    DIRETORIO_RAIZ / "protocolo" / "blacklist_enriquecimento.json"
)

COLUNAS_ENRIQUECIDO_PADRAO: tuple[str, ...] = (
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
)

EMAIL_CONTATO: str = os.getenv("EMAIL_CONTATO", "").strip()
CORE_API_KEY: str = os.getenv("CORE_API_KEY", "").strip()

CONTATO_UA: str = f"mailto:{EMAIL_CONTATO}; " if EMAIL_CONTATO else ""
HEADERS: dict[str, str] = {
    "User-Agent": (
        f"RSL-PRISMA-Enricher/2.0 ({CONTATO_UA}"
        "https://github.com/ifmt-danilosantos/rsl-racismo-algoritmico-llm-ept)"
    )
}

LIMIAR_SIMILARIDADE: float = 0.80


def _eh_valor_valido(val: str | None) -> bool:
    """Verifica se uma célula contém dado bibliográfico útil.

    Args:
        val: Valor bruto extraído do DataFrame.

    Returns:
        ``True`` se não for vazio nem marcador nulo (``n/a``, ``nan``, etc.).
    """
    v = str(val or "").strip().lower()
    return v not in {"", "n/a", "nan", "none", "null", "xxxx"}


def carregar_config_datapackage(
    caminho_entrada_cli: str | None = None,
) -> tuple[Path, Path, Path, list[str]]:
    """Resolve caminhos de entrada/saída e schema de enriquecimento.

    Lê ``datapackage.json`` para localizar dinamicamente os recursos da etapa
    de identificação e triagem, além da lista ordenada de colunas esperada em
    ``01_identificacao_bruta_enriquecido``.

    Args:
        caminho_entrada_cli: Caminho opcional informado via CLI para sobrescrever
            o arquivo CSV de entrada.

    Returns:
        Tupla ``(arq_entrada, arq_saida, arq_triagem, colunas_saida)``.
    """
    arq_entrada = (
        ARQUIVO_UNICA_PADRAO
        if ARQUIVO_UNICA_PADRAO.exists()
        else ARQUIVO_BRUTA_PADRAO
    )
    arq_saida = ARQUIVO_SAIDA_PADRAO
    arq_triagem = ARQUIVO_TRIAGEM_PADRAO
    colunas_saida = list(COLUNAS_ENRIQUECIDO_PADRAO)

    if DATAPACKAGE_PATH.exists():
        try:
            dp = json.loads(DATAPACKAGE_PATH.read_text(encoding="utf-8"))
            for res in dp.get("resources", []):
                nome = res.get("name", "")
                caminho = res.get("path", "")
                if (
                    nome == "01_identificacao_unica"
                    and caminho
                    and (DIRETORIO_RAIZ / caminho).exists()
                ):
                    arq_entrada = DIRETORIO_RAIZ / caminho
                elif (
                    nome == "01_identificacao_bruta"
                    and caminho
                    and not arq_entrada.exists()
                ):
                    arq_entrada = DIRETORIO_RAIZ / caminho
                elif nome == "01_identificacao_bruta_enriquecido" and caminho:
                    arq_saida = DIRETORIO_RAIZ / caminho
                    campos = [
                        f.get("name", "").strip()
                        for f in res.get("schema", {}).get("fields", [])
                    ]
                    if campos:
                        colunas_saida = campos
                elif nome == "02_triagem_decisao" and caminho:
                    arq_triagem = DIRETORIO_RAIZ / caminho
        except Exception:
            pass

    if caminho_entrada_cli:
        p = Path(caminho_entrada_cli)
        arq_entrada = p if p.is_absolute() else DIRETORIO_RAIZ / p

    return arq_entrada, arq_saida, arq_triagem, colunas_saida


def criar_sessao_http() -> requests.Session:
    """Cria sessão HTTP resiliente sem bloqueios longos por ``Retry-After``.

    Configura retentativa única apenas para erros transitórios de servidor
    (500, 502, 503, 504), ignorando cabeçalhos ``Retry-After`` para evitar
    pausas prolongadas em lote.

    Returns:
        Instância configurada de ``requests.Session``.
    """
    sessao = requests.Session()
    retry = Retry(
        total=1,
        backoff_factor=0.5,
        status_forcelist=[500, 502, 503, 504],
        allowed_methods=["GET"],
        respect_retry_after_header=False,
    )
    adapter = HTTPAdapter(max_retries=retry)
    sessao.mount("http://", adapter)
    sessao.mount("https://", adapter)
    sessao.headers.update(HEADERS)
    return sessao


def normalizar(texto: str | None) -> str:
    """Normaliza texto removendo acentos, pontuação e caracteres especiais.

    Args:
        texto: Texto bruto de entrada.

    Returns:
        String alfanumérica ASCII em minúsculas.
    """
    if not texto or pd.isna(texto):
        return ""
    nfkd = unicodedata.normalize("NFKD", str(texto).lower())
    sem_acento = "".join([c for c in nfkd if not unicodedata.combining(c)])
    return re.sub(r"[^a-z0-9\s]", "", sem_acento).strip()


def _norm_basico(texto: str | None) -> str:
    """Normaliza texto substituindo pontuação por espaços para tokenização.

    Args:
        texto: Texto bruto de entrada.

    Returns:
        String em minúsculas com separação preservada entre palavras.
    """
    if not texto or pd.isna(texto):
        return ""
    nfkd = unicodedata.normalize("NFKD", str(texto).lower())
    sem_acento = "".join(c for c in nfkd if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9\s]", " ", sem_acento).strip()


def extrair_marcadores_seriados(titulo: str) -> set[str]:
    """Detecta indicadores de partes, volumes, edições ou anos no título.

    Utilizado como trava de segurança para impedir que obras seriadas
    distintas (ex.: 'Parte I' vs. 'Parte II') sejam associadas indevidamente.

    Args:
        titulo: Título da referência bibliográfica.

    Returns:
        Conjunto de marcadores seriais normalizados extraídos.
    """
    t = _norm_basico(titulo)
    padroes = [
        r" (?:parte|part|pt|vol|volume|v|etapa|fase|capitulo|cap|ed|edicao|tomo|t)\s*([ivxlcdm]+|\d+) ",
        r" ([ivxlcdm]{1,5}|\d{1,2})\s*(?:parte|etapa|fase|edicao) ",
        r" (20\d{2}) ",
    ]
    marcadores: set[str] = set()
    for padrao in padroes:
        for m in re.finditer(padrao, t):
            marcadores.add(m.group(0).strip())
    return marcadores


def extrair_sobrenomes(autores_str: str | None) -> set[str]:
    """Extrai o conjunto de sobrenomes normalizados de uma string de autores.

    Suporta formatos invertidos (``Sobrenome, Nome``) e diretos
    (``Nome Sobrenome``), separados por ``;`` ou ``and``.

    Args:
        autores_str: String de autores do registro.

    Returns:
        Conjunto de sobrenomes normalizados com ao menos 3 caracteres.
    """
    if not autores_str or pd.isna(autores_str):
        return set()
    sobrenomes: set[str] = set()
    lista = re.split(r";| and ", str(autores_str), flags=re.IGNORECASE)
    for autor in lista:
        autor = autor.strip()
        if not autor:
            continue
        if "," in autor:
            sobrenome = autor.split(",")[0].strip()
        else:
            partes = autor.split()
            sobrenome = partes[-1] if partes else ""
        norm = _norm_basico(sobrenome)
        if len(norm) >= 3:
            sobrenomes.add(norm)
    return sobrenomes


def extrair_primeiro_sobrenome(autores: str | None) -> str:
    """Extrai o sobrenome normalizado do primeiro autor listado.

    Args:
        autores: String de autores separados por ponto e vírgula.

    Returns:
        Primeiro sobrenome normalizado ou string vazia se ausente.
    """
    if not autores or pd.isna(autores):
        return ""
    primeiro_autor = str(autores).split(";")[0].strip()
    if "," in primeiro_autor:
        sobrenome = primeiro_autor.split(",")[0].strip()
    else:
        partes = primeiro_autor.split()
        sobrenome = partes[-1] if partes else ""
    return normalizar(sobrenome)


def extrair_titulo_principal(titulo: str) -> str:
    """Remove subtítulos após ``:`` ou travessão para ampliar a revocação.

    Args:
        titulo: Título completo da obra.

    Returns:
        Título principal caso tenha pelo menos 20 caracteres; caso contrário,
        mantém o título completo original.
    """
    partes = re.split(r":|\s-\s|\s–\s", titulo, maxsplit=1)
    principal = partes[0].strip()
    return principal if len(principal) >= 20 else titulo


def limpar_celula_md(texto: str | None) -> str:
    """Formata valor textual para exibição segura em tabelas Markdown.

    Args:
        texto: Conteúdo bruto da célula.

    Returns:
        Texto sem quebras de linha ou pipes não escapados, ou ``"Vazio"``.
    """
    if (
        not texto
        or pd.isna(texto)
        or str(texto).strip() in {"", "nan", "None"}
    ):
        return "Vazio"
    return str(texto).replace("|", "\\|").replace("", " ").strip()


def carregar_blacklist() -> dict[str, str]:
    """Carrega os identificadores bloqueados na blacklist de enriquecimento.

    Returns:
        Dicionário ``{id_ref: motivo}`` ou dicionário vazio se inexistente.
    """
    if not ARQUIVO_BLACKLIST.exists():
        return {}
    with open(ARQUIVO_BLACKLIST, "r", encoding="utf-8") as f:
        dados = json.load(f)
    return dados.get("ids_bloqueados", {})


def carregar_mapa_triagem(arq_triagem: Path) -> dict[str, str]:
    """Mapeia ``id_ref`` para ``status_triagem`` a partir do CSV de triagem.

    Args:
        arq_triagem: Caminho para o arquivo ``02_triagem_decisao.csv``.

    Returns:
        Dicionário ``{id_ref: status_triagem}`` para anotação nos relatórios.
    """
    if not arq_triagem.exists():
        return {}
    df_tri = pd.read_csv(
        arq_triagem, sep=",", encoding="utf-8", dtype=str
    ).fillna("")
    if {"id_ref", "status_triagem"}.issubset(df_tri.columns):
        df_tri["id_ref"] = df_tri["id_ref"].str.strip()
        return dict(zip(df_tri["id_ref"], df_tri["status_triagem"].str.strip()))
    return {}


def calcular_similaridade(t1: str, t2: str) -> float:
    """Calcula similaridade lexical entre dois títulos combinando difflib e contenção.

    Quando os marcadores seriados são compatíveis e ao menos 85% das palavras
    significativas do título menor estão contidas no maior, aplica bônus de
    contenção para acomodar subtítulos adicionados ou omitidos pelas bases.

    Args:
        t1: Primeiro título.
        t2: Segundo título.

    Returns:
        Índice de similaridade entre ``0.0`` e ``1.0``.
    """
    s1, s2 = normalizar(t1), normalizar(t2)
    if not s1 or not s2:
        return 0.0

    ratio = SequenceMatcher(None, s1, s2).ratio()

    if extrair_marcadores_seriados(t1) == extrair_marcadores_seriados(t2):
        palavras_1 = {p for p in s1.split() if len(p) > 2}
        palavras_2 = {p for p in s2.split() if len(p) > 2}
        if len(palavras_1) >= 4 and len(palavras_2) >= 4:
            intersecao = len(palavras_1.intersection(palavras_2))
            containment = intersecao / min(len(palavras_1), len(palavras_2))
            if containment >= 0.85:
                ratio = max(ratio, containment * 0.90)

    return ratio


def validar_match_bibliografico(
    titulo_local: str,
    titulo_api: str,
    sim_titulo: float,
    ano_local: str = "",
    ano_api: int | str | None = None,
    autores_local: str = "",
    autores_api: list[str] | str = "",
    limiar_base: float = LIMIAR_SIMILARIDADE,
) -> bool:
    """Valida se a obra retornada pela API corresponde ao registro local.

    Aplica filtros de integridade para bloquear falsos positivos causados por
    obras seriadas ('Parte I' vs. 'Parte II'), divergência de publicação
    superior a 1 ano ou títulos semelhantes de autores distintos.

    Args:
        titulo_local: Título registrado localmente na base da RSL.
        titulo_api: Título retornado pelo provedor externo.
        sim_titulo: Índice de similaridade textual entre ``0.0`` e ``1.0``.
        ano_local: Ano de publicação no registro local.
        ano_api: Ano de publicação informado pela API.
        autores_local: String de autores locais separados por ``;`` ou ``,``.
        autores_api: Lista ou string de autores retornados pela API.
        limiar_base: Similaridade mínima exigida quando há interseção de
            sobrenomes (elevada automaticamente para ``0.92`` sem autoria).

    Returns:
        ``True`` se todas as validações bibliográficas forem satisfeitas.
    """
    if not titulo_api:
        return False

    if extrair_marcadores_seriados(
        titulo_local
    ) != extrair_marcadores_seriados(titulo_api):
        return False

    ano_loc_str = re.sub(r"\D", "", str(ano_local or ""))
    ano_api_str = re.sub(r"\D", "", str(ano_api or ""))
    if len(ano_loc_str) == 4 and len(ano_api_str) == 4:
        if abs(int(ano_loc_str) - int(ano_api_str)) > 1:
            return False

    sobrenomes_loc = extrair_sobrenomes(autores_local)
    if isinstance(autores_api, list):
        autores_api_fmt = "; ".join(str(a) for a in autores_api if a)
    else:
        autores_api_fmt = str(autores_api or "")
    sobrenomes_api = extrair_sobrenomes(autores_api_fmt)

    if sobrenomes_loc and sobrenomes_api:
        if not sobrenomes_loc.intersection(sobrenomes_api):
            return False
        limiar_efetivo = limiar_base
    else:
        limiar_efetivo = max(limiar_base, 0.92)

    return sim_titulo >= limiar_efetivo


def consultar_por_doi(
    sessao: requests.Session, doi: str
) -> dict[str, object] | None:
    """Recupera metadados oficiais diretamente pelo DOI na API Crossref.

    Args:
        sessao: Sessão HTTP compartilhada.
        doi: Identificador DOI puro (sem prefixo ``https://doi.org/``).

    Returns:
        Dicionário padronizado com ``fonte_api``, ``similaridade``, ``veiculo``,
        ``doi_ou_url`` e ``ano``, ou ``None`` em caso de falha/não encontrado.
    """
    url = f"https://api.crossref.org/works/{doi}"
    try:
        resp = sessao.get(url, timeout=(4, 8))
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


def consultar_openalex(
    sessao: requests.Session,
    titulo: str,
    sobrenome_autor: str = "",
    ano_local: str = "",
    autores_local: str = "",
) -> dict[str, object] | None:
    """Consulta metadados bibliográficos na API OpenAlex em múltiplas etapas.

    Tenta inicialmente a busca combinando título e sobrenome do primeiro autor,
    recorrendo ao título completo isolado e ao título principal sem subtítulo
    caso não haja correspondência válida.

    Args:
        sessao: Sessão HTTP compartilhada.
        titulo: Título completo da obra.
        sobrenome_autor: Sobrenome normalizado do primeiro autor.
        ano_local: Ano de publicação registrado localmente.
        autores_local: String completa de autores locais.

    Returns:
        Dicionário com os metadados do melhor candidato validado ou ``None``.
    """
    url = "https://api.openalex.org/works"
    queries: list[tuple[str, str]] = []
    if sobrenome_autor:
        queries.append((f"{titulo} {sobrenome_autor}".strip(), "OpenAlex"))
    queries.append((titulo, "OpenAlex (sem autor)"))

    titulo_curto = extrair_titulo_principal(titulo)
    if titulo_curto != titulo:
        queries.append((titulo_curto, "OpenAlex (título curto)"))

    for query, label_fonte in queries:
        params: dict[str, str | int] = {"search": query, "per-page": 5}
        if EMAIL_CONTATO:
            params["mailto"] = EMAIL_CONTATO

        try:
            resp = sessao.get(url, params=params, timeout=(4, 8))
            if resp.status_code != 200:
                continue
            resultados = resp.json().get("results", [])
            melhor_match: dict[str, object] | None = None
            maior_sim = 0.0

            for item in resultados:
                titulo_api = item.get("title") or ""
                sim = calcular_similaridade(titulo, titulo_api)
                ano_api = item.get("publication_year")
                autores_api = [
                    a.get("author", {}).get("display_name", "")
                    for a in item.get("authorships", [])
                    if a.get("author", {}).get("display_name")
                ]

                if (
                    validar_match_bibliografico(
                        titulo_local=titulo,
                        titulo_api=titulo_api,
                        sim_titulo=sim,
                        ano_local=ano_local,
                        ano_api=ano_api,
                        autores_local=autores_local,
                        autores_api=autores_api,
                    )
                    and sim > maior_sim
                ):
                    local = item.get("primary_location") or {}
                    fonte = local.get("source") or {}
                    veiculo = fonte.get("display_name") or ""
                    doi = (
                        item.get("doi") or local.get("landing_page_url") or ""
                    )

                    maior_sim = sim
                    melhor_match = {
                        "fonte_api": label_fonte,
                        "similaridade": sim,
                        "veiculo": veiculo,
                        "doi_ou_url": doi,
                        "ano": ano_api,
                    }
            if melhor_match:
                return melhor_match
        except requests.RequestException:
            continue

    return None


def consultar_crossref(
    sessao: requests.Session,
    titulo: str,
    sobrenome_autor: str = "",
    ano_local: str = "",
    autores_local: str = "",
) -> dict[str, object] | None:
    """Consulta metadados bibliográficos na API Crossref por título e autor.

    Args:
        sessao: Sessão HTTP compartilhada.
        titulo: Título completo da obra.
        sobrenome_autor: Sobrenome normalizado do primeiro autor.
        ano_local: Ano de publicação registrado localmente.
        autores_local: String completa de autores locais.

    Returns:
        Dicionário com os metadados do melhor candidato validado ou ``None``.
    """
    url = "https://api.crossref.org/works"
    tentativas: list[tuple[str, str, str]] = []
    if sobrenome_autor:
        tentativas.append((titulo, sobrenome_autor, "Crossref"))
    tentativas.append((titulo, "", "Crossref (sem autor)"))

    titulo_curto = extrair_titulo_principal(titulo)
    if titulo_curto != titulo:
        tentativas.append((titulo_curto, "", "Crossref (título curto)"))

    for q_titulo, q_autor, label_fonte in tentativas:
        params: dict[str, str | int] = {"query.title": q_titulo, "rows": 5}
        if EMAIL_CONTATO:
            params["mailto"] = EMAIL_CONTATO
        if q_autor:
            params["query.author"] = q_autor

        try:
            resp = sessao.get(url, params=params, timeout=(4, 8))
            if resp.status_code != 200:
                continue
            itens = resp.json().get("message", {}).get("items", [])
            melhor_match: dict[str, object] | None = None
            maior_sim = 0.0

            for item in itens:
                titulos_api = item.get("title") or []
                if not titulos_api:
                    continue
                titulo_api = titulos_api[0]
                sim = calcular_similaridade(titulo, titulo_api)

                ano_api = None
                issued = item.get("issued", {}).get("date-parts", [])
                if issued and issued[0]:
                    ano_api = issued[0][0]

                autores_api = [
                    f"{a.get('family', '')}, {a.get('given', '')}".strip(", ")
                    for a in item.get("author", [])
                    if a.get("family")
                ]

                if (
                    validar_match_bibliografico(
                        titulo_local=titulo,
                        titulo_api=titulo_api,
                        sim_titulo=sim,
                        ano_local=ano_local,
                        ano_api=ano_api,
                        autores_local=autores_local,
                        autores_api=autores_api,
                    )
                    and sim > maior_sim
                ):
                    containers = item.get("container-title") or []
                    veiculo = containers[0] if containers else ""
                    doi_raw = item.get("DOI") or ""
                    doi = f"https://doi.org/{doi_raw}" if doi_raw else ""

                    maior_sim = sim
                    melhor_match = {
                        "fonte_api": label_fonte,
                        "similaridade": sim,
                        "veiculo": veiculo,
                        "doi_ou_url": doi,
                        "ano": ano_api,
                    }
            if melhor_match:
                return melhor_match
        except requests.RequestException:
            continue

    return None


def consultar_semantic_scholar(
    sessao: requests.Session,
    titulo: str,
    ano_local: str = "",
    autores_local: str = "",
) -> dict[str, object] | None:
    """Consulta a API pública do Semantic Scholar para anais e PDFs abertos.

    Inclui intervalo de 1,1 segundo entre requisições para respeitar o limite
    de taxa da API não autenticada.

    Args:
        sessao: Sessão HTTP compartilhada.
        titulo: Título completo da obra.
        ano_local: Ano de publicação registrado localmente.
        autores_local: String completa de autores locais.

    Returns:
        Dicionário com os metadados do melhor candidato validado ou ``None``.
    """
    url = "https://api.semanticscholar.org/graph/v1/paper/search"
    params: dict[str, str | int] = {
        "query": titulo,
        "limit": 5,
        "fields": "title,year,venue,authors,externalIds,url,openAccessPdf",
    }
    try:
        time.sleep(1.1)
        resp = sessao.get(url, params=params, timeout=(4, 8))
        if resp.status_code != 200:
            return None

        resultados = resp.json().get("data", [])
        melhor_match: dict[str, object] | None = None
        maior_sim = 0.0

        for item in resultados:
            titulo_api = item.get("title") or ""
            sim = calcular_similaridade(titulo, titulo_api)
            ano_api = item.get("year")
            autores_api = [
                a.get("name", "")
                for a in item.get("authors", [])
                if a.get("name")
            ]

            if (
                validar_match_bibliografico(
                    titulo_local=titulo,
                    titulo_api=titulo_api,
                    sim_titulo=sim,
                    ano_local=ano_local,
                    ano_api=ano_api,
                    autores_local=autores_local,
                    autores_api=autores_api,
                )
                and sim > maior_sim
            ):
                veiculo = item.get("venue") or ""
                ext_ids = item.get("externalIds") or {}
                doi_raw = ext_ids.get("DOI")
                pdf_info = item.get("openAccessPdf") or {}

                if doi_raw:
                    link = f"https://doi.org/{doi_raw}"
                elif pdf_info.get("url"):
                    link = pdf_info["url"]
                else:
                    link = item.get("url") or ""

                maior_sim = sim
                melhor_match = {
                    "fonte_api": "Semantic Scholar",
                    "similaridade": sim,
                    "veiculo": veiculo,
                    "doi_ou_url": link,
                    "ano": ano_api,
                }
        return melhor_match
    except requests.RequestException:
        return None


def consultar_core(
    sessao: requests.Session,
    titulo: str,
    sobrenome_autor: str = "",
    ano_local: str = "",
    autores_local: str = "",
) -> dict[str, object] | None:
    """Consulta a API v3 do CORE para repositórios institucionais e teses.

    Requer a variável de ambiente ``CORE_API_KEY`` definida; caso contrário,
    retorna ``None`` imediatamente sem realizar chamadas externas.

    Args:
        sessao: Sessão HTTP compartilhada.
        titulo: Título completo da obra.
        sobrenome_autor: Sobrenome normalizado do primeiro autor.
        ano_local: Ano de publicação registrado localmente.
        autores_local: String completa de autores locais.

    Returns:
        Dicionário com os metadados do melhor candidato validado ou ``None``.
    """
    if not CORE_API_KEY:
        return None

    url = "https://api.core.ac.uk/v3/search/works"
    headers_core = {"Authorization": f"Bearer {CORE_API_KEY}"}

    queries: list[tuple[str, str]] = []
    if sobrenome_autor:
        queries.append(
            (f'title:"{titulo}" AND authors:"{sobrenome_autor}"', "CORE")
        )
    queries.append((f'title:"{titulo}"', "CORE (sem autor)"))

    for q_str, label_fonte in queries:
        params: dict[str, str | int] = {"q": q_str, "limit": 5}
        try:
            time.sleep(0.6)
            resp = sessao.get(
                url, params=params, headers=headers_core, timeout=(4, 8)
            )
            if resp.status_code != 200:
                continue

            resultados = resp.json().get("results", [])
            melhor_match: dict[str, object] | None = None
            maior_sim = 0.0

            for item in resultados:
                titulo_api = item.get("title") or ""
                sim = calcular_similaridade(titulo, titulo_api)
                ano_api = item.get("yearPublished")
                autores_api = [
                    a.get("name", "") if isinstance(a, dict) else str(a)
                    for a in item.get("authors", [])
                ]

                if (
                    validar_match_bibliografico(
                        titulo_local=titulo,
                        titulo_api=titulo_api,
                        sim_titulo=sim,
                        ano_local=ano_local,
                        ano_api=ano_api,
                        autores_local=autores_local,
                        autores_api=autores_api,
                    )
                    and sim > maior_sim
                ):
                    journals = item.get("journals") or []
                    repos = item.get("dataProviders") or []
                    if journals and journals[0].get("title"):
                        veiculo = journals[0]["title"]
                    elif repos and repos[0].get("name"):
                        veiculo = repos[0]["name"]
                    else:
                        veiculo = item.get("publisher") or ""

                    doi_raw = item.get("doi") or ""
                    links_arr = item.get("links") or []
                    url_repo = next(
                        (
                            l.get("url")
                            for l in links_arr
                            if l.get("type") == "display"
                        ),
                        "",
                    )

                    if doi_raw:
                        link = (
                            doi_raw
                            if doi_raw.startswith("http")
                            else f"https://doi.org/{doi_raw}"
                        )
                    elif item.get("downloadUrl"):
                        link = item["downloadUrl"]
                    else:
                        link = url_repo

                    maior_sim = sim
                    melhor_match = {
                        "fonte_api": label_fonte,
                        "similaridade": sim,
                        "veiculo": veiculo,
                        "doi_ou_url": link,
                        "ano": ano_api,
                    }
            if melhor_match:
                return melhor_match
        except requests.RequestException:
            continue

    return None


def mesclar_match(
    atual: dict[str, object] | None, novo: dict[str, object] | None
) -> dict[str, object] | None:
    """Combina metadados complementares obtidos de diferentes provedores.

    Preenche campos ainda ausentes em ``atual`` (``veiculo``, ``doi_ou_url``
    e ``ano``) utilizando os valores recuperados em ``novo`` e concatena o
    rótulo da fonte consultada.

    Args:
        atual: Resultado acumulado até o momento (ou ``None``).
        novo: Novo candidato validado por outra API (ou ``None``).

    Returns:
        Dicionário mesclado com os campos mais completos disponíveis.
    """
    if not novo:
        return atual
    if not atual:
        return novo

    adicionou_algo = False
    if not atual.get("veiculo") and novo.get("veiculo"):
        atual["veiculo"] = novo["veiculo"]
        adicionou_algo = True
    if not atual.get("doi_ou_url") and novo.get("doi_ou_url"):
        atual["doi_ou_url"] = novo["doi_ou_url"]
        adicionou_algo = True
    if not atual.get("ano") and novo.get("ano"):
        atual["ano"] = novo["ano"]
        adicionou_algo = True

    fonte_nova = str(novo.get("fonte_api", ""))
    fonte_atual = str(atual.get("fonte_api", ""))
    if adicionou_algo and fonte_nova not in fonte_atual:
        atual["fonte_api"] = f"{fonte_atual} + {fonte_nova}"
    return atual


def carregar_base_enriquecimento(
    arq_entrada: Path, arq_saida: Path, colunas_saida: list[str]
) -> pd.DataFrame:
    """Carrega a base de entrada e preserva enriquecimentos anteriores.

    Projeta os registros de entrada no schema de saída e herda valores
    válidos de ``veiculo_publicacao``, ``doi_ou_url``, ``ano`` e ``resumo``
    caso ``arq_saida`` já exista de uma execução anterior.

    Args:
        arq_entrada: Caminho para o CSV de entrada (único ou bruto).
        arq_saida: Caminho para o CSV enriquecido acumulado.
        colunas_saida: Lista ordenada de colunas exigidas no arquivo de saída.

    Returns:
        DataFrame pronto para o ciclo de enriquecimento incremental.
    """
    df_bruto = pd.read_csv(
        arq_entrada, sep=",", encoding="utf-8", dtype=str
    ).fillna("")
    df_bruto["id_ref"] = df_bruto["id_ref"].str.strip()

    for col in colunas_saida:
        if col not in df_bruto.columns:
            df_bruto[col] = ""

    df_base = df_bruto[colunas_saida].copy()

    if not arq_saida.exists():
        return df_base

    df_enr = pd.read_csv(
        arq_saida, sep=",", encoding="utf-8", dtype=str
    ).fillna("")
    if "id_ref" not in df_enr.columns:
        return df_base

    df_enr["id_ref"] = df_enr["id_ref"].str.strip()
    df_base_idx = df_base.set_index("id_ref")
    df_enr_idx = df_enr[~df_enr["id_ref"].duplicated()].set_index("id_ref")

    for col in df_base_idx.columns:
        if col != "id_ref":
            df_base_idx[col] = df_base_idx[col].apply(
                lambda x: (
                    ""
                    if str(x).strip().lower()
                    in {"n/a", "nan", "none", "null"}
                    else str(x).strip()
                )
            )

    campos_enriqueciveis = (
        "veiculo_publicacao",
        "doi_ou_url",
        "ano",
        "resumo",
    )
    ids_comuns = df_base_idx.index.intersection(df_enr_idx.index)

    for col in campos_enriqueciveis:
        if col in df_base_idx.columns and col in df_enr_idx.columns:
            valores_enr = df_enr_idx.loc[ids_comuns, col]
            mask_valido = valores_enr.apply(_eh_valor_valido)
            ids_para_herdar = valores_enr[mask_valido].index
            for id_h in ids_para_herdar:
                if not _eh_valor_valido(df_base_idx.at[id_h, col]):
                    df_base_idx.at[id_h, col] = valores_enr.at[id_h].strip()

    return df_base_idx.reset_index()[colunas_saida]


def salvar_csv_atomico(df: pd.DataFrame, destino: Path) -> None:
    """Grava DataFrame em CSV UTF-8 de forma atômica via arquivo temporário.

    Args:
        df: DataFrame a ser persistido.
        destino: Caminho final do arquivo CSV.
    """
    destino.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = destino.with_suffix(f"{destino.suffix}.tmp")
    df.to_csv(tmp_path, index=False, encoding="utf-8")
    os.replace(tmp_path, destino)


def main() -> None:
    """Orquestra o enriquecimento de metadados via APIs e gera relatório."""
    parser = argparse.ArgumentParser(
        description="Enriquece metadados bibliográficos via APIs."
    )
    parser.add_argument(
        "--entrada",
        type=str,
        default=None,
        help=(
            "Caminho alternativo para o CSV de entrada "
            "(padrão: 01_identificacao_unica.csv se existir)."
        ),
    )
    parser.add_argument(
        "--forcar-reconsulta",
        action="store_true",
        help="Ignora o cache negativo e reconsulta todos os registros incompletos.",
    )
    args = parser.parse_args()

    cache_neg = CacheNegativo(
        etapa="enriquecer_metadados", ativo=not args.forcar_reconsulta
    )
    arq_entrada, arq_saida, arq_triagem, colunas_saida = (
        carregar_config_datapackage(args.entrada)
    )

    if not arq_entrada.exists():
        raise FileNotFoundError(f"Arquivo não encontrado: {arq_entrada}")

    print(f"Base de entrada selecionada: {arq_entrada.name}")
    df_out = carregar_base_enriquecimento(arq_entrada, arq_saida, colunas_saida)
    mapa_triagem = carregar_mapa_triagem(arq_triagem)
    sessao = criar_sessao_http()
    alteracoes: list[dict[str, str]] = []
    nao_encontrados: list[dict[str, str]] = []
    total_consultados = 0
    ignorados_cache = 0
    blacklist = carregar_blacklist()

    try:
        print(
            "Iniciando auditoria via DOI, OpenAlex, Crossref, "
            "Semantic Scholar e CORE..."
        )
        for idx, row in df_out.iterrows():
            if total_consultados % 20 == 0:
                salvar_csv_atomico(df_out[colunas_saida], arq_saida)
                cache_neg.salvar()

            id_ref = row["id_ref"]

            if id_ref in blacklist:
                print(f"[{id_ref}] Ignorado (Blacklist): {blacklist[id_ref]}")
                continue

            titulo = str(row["titulo"]).strip()
            autores = str(row.get("autores", "")).strip()
            sobrenome = extrair_primeiro_sobrenome(autores)
            veiculo_atual = str(row.get("veiculo_publicacao", "")).strip()
            link_atual = str(row.get("doi_ou_url", "")).strip()
            ano_atual = str(row.get("ano", "")).strip()

            precisa_veiculo = veiculo_atual.lower() in {
                "",
                "google scholar",
                "scielo",
                "capes",
                "não informado",
                "nan",
                "n/a",
            }
            precisa_link = link_atual.lower() in {"", "nan", "none", "n/a"}
            precisa_ano = ano_atual.lower() in {
                "",
                "xxxx",
                "nan",
                "none",
                "n/a",
            }

            if not (precisa_veiculo or precisa_link or precisa_ano):
                continue
            if "codificação corrompida" in titulo.lower() or len(titulo) < 10:
                continue

            assinatura = gerar_assinatura_registro(
                {
                    "titulo": titulo,
                    "autores": autores,
                    "ano": ano_atual,
                    "veiculo_publicacao": veiculo_atual,
                    "doi_ou_url": link_atual,
                }
            )

            if cache_neg.deve_pular(id_ref, assinatura):
                ignorados_cache += 1
                continue

            total_consultados += 1
            print(f"[{id_ref}] Buscando: {titulo[:65]}...")
            match: dict[str, object] | None = None
            apis_consultadas: list[str] = []

            def falta_algo(m: dict[str, object] | None) -> bool:
                """Verifica se ainda restam campos obrigatórios pendentes."""
                if not m:
                    return True
                return (
                    (precisa_veiculo and not m.get("veiculo"))
                    or (precisa_link and not m.get("doi_ou_url"))
                    or (precisa_ano and not m.get("ano"))
                )

            # 1. Busca exata por DOI existente
            doi_existente = extrair_doi_puro(link_atual)
            if doi_existente:
                apis_consultadas.append("Crossref (DOI)")
                match = mesclar_match(
                    match, consultar_por_doi(sessao, doi_existente)
                )

            # 2. OpenAlex
            if falta_algo(match):
                apis_consultadas.append("OpenAlex")
                match = mesclar_match(
                    match,
                    consultar_openalex(
                        sessao,
                        titulo,
                        sobrenome,
                        ano_local=ano_atual,
                        autores_local=autores,
                    ),
                )

            # 3. Crossref
            if falta_algo(match):
                apis_consultadas.append("Crossref")
                match = mesclar_match(
                    match,
                    consultar_crossref(
                        sessao,
                        titulo,
                        sobrenome,
                        ano_local=ano_atual,
                        autores_local=autores,
                    ),
                )

            # 4. Semantic Scholar
            if falta_algo(match):
                apis_consultadas.append("Semantic Scholar")
                match = mesclar_match(
                    match,
                    consultar_semantic_scholar(
                        sessao,
                        titulo,
                        ano_local=ano_atual,
                        autores_local=autores,
                    ),
                )

            # 5. CORE API
            if CORE_API_KEY and falta_algo(match):
                apis_consultadas.append("CORE")
                match = mesclar_match(
                    match,
                    consultar_core(
                        sessao,
                        titulo,
                        sobrenome,
                        ano_local=ano_atual,
                        autores_local=autores,
                    ),
                )

            enriquecido = False
            if match:
                campos_atualizados: list[str] = []
                if precisa_veiculo and match.get("veiculo"):
                    veiculo_limpo = limpar_texto_bibliografico(
                        str(match["veiculo"])
                    )
                    if veiculo_limpo:
                        df_out.at[idx, "veiculo_publicacao"] = veiculo_limpo
                        campos_atualizados.append(
                            f"Veículo: {veiculo_atual or 'Vazio'} → {veiculo_limpo}"
                        )
                if precisa_link and match.get("doi_ou_url"):
                    link_limpo = normalizar_doi_ou_url(
                        str(match["doi_ou_url"])
                    )
                    if link_limpo:
                        df_out.at[idx, "doi_ou_url"] = link_limpo
                        campos_atualizados.append(f"Link: {link_limpo}")
                if precisa_ano and match.get("ano"):
                    ano_limpo = normalizar_ano(str(match["ano"]))
                    if ano_limpo and ano_limpo != "XXXX":
                        df_out.at[idx, "ano"] = ano_limpo
                        campos_atualizados.append(f"Ano: {ano_limpo}")

                if campos_atualizados:
                    enriquecido = True
                    sim_val = float(match.get("similaridade", 0.0))
                    alteracoes.append(
                        {
                            "id_ref": id_ref,
                            "status": mapa_triagem.get(id_ref, "N/A"),
                            "fonte": str(match["fonte_api"]),
                            "sim": f"{sim_val*100:.1f}%",
                            "detalhes": " ; ".join(campos_atualizados),
                        }
                    )
                    print(
                        f"   -> Atualizado ({match['fonte_api']}): {campos_atualizados}"
                    )

            if enriquecido:
                cache_neg.limpar_registro(id_ref)
            else:
                cache_neg.registrar_falha(
                    id_ref, assinatura, motivo="sem_novos_metadados"
                )
                query_scholar = quote_plus(f'"{titulo}" {sobrenome}'.strip())
                url_scholar = (
                    f"https://scholar.google.com/scholar?q={query_scholar}"
                )
                nao_encontrados.append(
                    {
                        "id_ref": id_ref,
                        "titulo": limpar_celula_md(titulo),
                        "autores": limpar_celula_md(autores),
                        "veiculo_publicacao": limpar_celula_md(veiculo_atual),
                        "apis_consultadas": ", ".join(apis_consultadas),
                        "link_busca": f"[Buscar no Scholar]({url_scholar})",
                    }
                )
            time.sleep(0.2)
    finally:
        cache_neg.salvar()

    salvar_csv_atomico(df_out[colunas_saida], arq_saida)
    print(f"Base enriquecida sincronizada em: {arq_saida}")

    ARQUIVO_LOG.parent.mkdir(parents=True, exist_ok=True)
    agora = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")

    linhas_log = [
        "# Relatório de Enriquecimento Automático de Metadados",
        "",
        f"- **Data/Hora da Execução:** `{agora}`",
        f"- **Base de entrada:** `dados/{arq_entrada.name}`",
        f"- **Limiar de similaridade:** `{LIMIAR_SIMILARIDADE*100:.0f}%`",
        f"- **Registros incompletos consultados:** `{total_consultados}`",
        f"- **Registros pulados (Cache Negativo):** `{ignorados_cache}`",
        f"- **Registros enriquecidos nesta execução:** `{len(alteracoes)}`",
        f"- **Registros pendentes (consulta manual):** `{len(nao_encontrados)}`",
        "",
        "## 1. Registros Enriquecidos Automaticamente",
        "",
    ]

    if alteracoes:
        linhas_log.extend(
            [
                "| ID | Status Triagem | Fonte API | Similaridade | Campos Atualizados |",
                "| :--- | :---: | :--- | :---: | :--- |",
            ]
        )
        for item in alteracoes:
            linhas_log.append(
                f"| `{item['id_ref']}` | {item['status']} | {item['fonte']} | "
                f"{item['sim']} | {item['detalhes']} |"
            )
    else:
        linhas_log.append("Nenhum novo campo enriquecido nesta rodada.")

    linhas_log.extend(
        [
            "",
            "## 2. Registros Não Determinados (Base para Consulta Manual)",
            "",
        ]
    )

    if nao_encontrados:
        linhas_log.extend(
            [
                "| ID | Título | Autores | Veículo Atual | APIs Consultadas | Busca Rápida |",
                "| :--- | :--- | :--- | :--- | :--- | :---: |",
            ]
        )
        for item in nao_encontrados:
            linhas_log.append(
                f"| `{item['id_ref']}` | {item['titulo']} | {item['autores']} | "
                f"{item['veiculo_publicacao']} | {item['apis_consultadas']} | {item['link_busca']} |"
            )
    else:
        linhas_log.append(
            "Todos os registros consultados foram resolvidos automaticamente."
        )

    ARQUIVO_LOG.write_text("".join(linhas_log) + "", encoding="utf-8")

    print(
        f"Concluído! {len(alteracoes)}/{total_consultados} registros enriquecidos."
    )
    print(f"[LOG] Relatório salvo em: {ARQUIVO_LOG}")


if __name__ == "__main__":
    main()
