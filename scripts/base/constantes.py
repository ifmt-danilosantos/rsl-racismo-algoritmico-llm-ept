"""Constantes de caminhos canônicos e esquemas de colunas da RSL (PRISMA).

Define a estrutura de diretórios do repositório, os caminhos padrão dos
artefatos CSV e JSON das famílias ``00`` a ``02`` e as tuplas ordenadas de
colunas utilizadas como *fallback* quando ``datapackage.json`` não está
disponível.

Attributes:
    DIRETORIO_RAIZ (Path): Raiz do repositório resolvido a partir de
        ``scripts/base/constantes.py``.
    DATAPACKAGE_PATH (Path): Caminho para o descritor FAIR
        ``datapackage.json``.
    PASTA_DADOS (Path): Diretório ``dados/`` contendo os arquivos CSV.
    PASTA_LOGS (Path): Diretório ``logs/`` para relatórios de auditoria.
    PASTA_PROTOCOLO (Path): Diretório ``protocolo/`` com parâmetros do
        protocolo da revisão.
    ARQUIVO_IDENTIFICACAO_BRUTA_PADRAO (Path): Caminho padrão de
        ``dados/01_identificacao_bruta.csv``.
    ARQUIVO_IDENTIFICACAO_UNICA_PADRAO (Path): Caminho padrão de
        ``dados/01_identificacao_unica.csv``.
    ARQUIVO_IDENTIFICACAO_ENRIQUECIDA_PADRAO (Path): Caminho padrão de
        ``dados/01_identificacao_bruta_enriquecido.csv``.
    ARQUIVO_IDENTIFICACAO_COMPLETA_PADRAO (Path): Caminho padrão de
        ``dados/01_identificacao_completa.csv``.
    ARQUIVO_TRIAGEM_DECISAO_PADRAO (Path): Caminho padrão de
        ``dados/02_triagem_decisao.csv``.
    ARQUIVO_BLACKLIST_ENRIQUECIMENTO (Path): Caminho padrão de
        ``protocolo/blacklist_enriquecimento.json``.
    COLUNAS_IDENTIFICACAO_BRUTA (tuple[str, ...]): Esquema padrão de colunas
        da tabela ``01_identificacao_bruta.csv``.
    COLUNAS_IDENTIFICACAO_UNICA (tuple[str, ...]): Esquema padrão de colunas
        da tabela ``01_identificacao_unica.csv``.
    COLUNAS_IDENTIFICACAO_ENRIQUECIDA (tuple[str, ...]): Esquema padrão de
        colunas da tabela ``01_identificacao_bruta_enriquecido.csv``.
    COLUNAS_IDENTIFICACAO_COMPLETA (tuple[str, ...]): Esquema padrão de
        colunas da tabela ``01_identificacao_completa.csv``.
"""

from __future__ import annotations

from pathlib import Path

from .config_global import ConfigGlobal

DIRETORIO_RAIZ: Path = Path(__file__).resolve().parent.parent.parent
DATAPACKAGE_PATH: Path = DIRETORIO_RAIZ / "datapackage.json"
PASTA_DADOS: Path = DIRETORIO_RAIZ / "dados"
PASTA_LOGS: Path = DIRETORIO_RAIZ / "logs"
PASTA_PROTOCOLO: Path = DIRETORIO_RAIZ / "protocolo"

# Tabela de configuração global da Família 00
ARQUIVO_CONFIG_GLOBAL: Path = PASTA_DADOS / "00_config_global.csv"
CONFIG: ConfigGlobal = ConfigGlobal.obter_instancia(ARQUIVO_CONFIG_GLOBAL)

# Caminhos padrão dos datasets
ARQUIVO_IDENTIFICACAO_BRUTA_PADRAO: Path = (
    PASTA_DADOS / "01_identificacao_bruta.csv"
)
ARQUIVO_IDENTIFICACAO_UNICA_PADRAO: Path = (
    PASTA_DADOS / "01_identificacao_unica.csv"
)
ARQUIVO_IDENTIFICACAO_ENRIQUECIDA_PADRAO: Path = (
    PASTA_DADOS / "01_identificacao_bruta_enriquecido.csv"
)
ARQUIVO_IDENTIFICACAO_COMPLETA_PADRAO: Path = (
    PASTA_DADOS / "01_identificacao_completa.csv"
)
ARQUIVO_TRIAGEM_DECISAO_PADRAO: Path = PASTA_DADOS / "02_triagem_decisao.csv"
ARQUIVO_BLACKLIST_ENRIQUECIMENTO: Path = (
    PASTA_PROTOCOLO / "blacklist_enriquecimento.json"
)

# Parâmetros metodológicos e operacionais carregados via cache de 00_config_global.csv
LIMIAR_SIMILARIDADE_TITULO_AUTOR: float = CONFIG.get_float(
    "LIMIAR_SIMILARIDADE_TITULO_AUTOR", 0.90
)
LIMIAR_SIMILARIDADE_TITULO_ESTRITO: float = CONFIG.get_float(
    "LIMIAR_SIMILARIDADE_TITULO_ESTRITO", 0.96
)
DIFERENCA_MAXIMA_ANOS_DUPLICATA: int = CONFIG.get_int(
    "DIFERENCA_MAXIMA_ANOS_DUPLICATA", 1
)
BATCH_SALVAMENTO_ENRIQUECIMENTO: int = CONFIG.get_int(
    "BATCH_SALVAMENTO_ENRIQUECIMENTO", 20
)
TIMEOUT_REQUISICAO_HTTP_SEGUNDOS: int = CONFIG.get_int(
    "TIMEOUT_REQUISICAO_HTTP_SEGUNDOS", 15
)
MAX_WORKERS_VERIFICACAO_LINKS: int = CONFIG.get_int(
    "MAX_WORKERS_VERIFICACAO_LINKS", 8
)
CACHE_NEGATIVO_ATIVO: bool = CONFIG.get_bool("CACHE_NEGATIVO_ATIVO", True)

# Esquemas padrão de colunas (fallback caso datapackage.json não esteja acessível)
_COLUNAS_BRUTA_DEFAULT: tuple[str, ...] = (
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

COLUNAS_IDENTIFICACAO_BRUTA: tuple[str, ...] = CONFIG.get_tuple(
    "COLUNAS_IDENTIFICACAO_BRUTA", _COLUNAS_BRUTA_DEFAULT
)
COLUNAS_IDENTIFICACAO_UNICA: tuple[str, ...] = (
    *COLUNAS_IDENTIFICACAO_BRUTA,
    "bases_encontradas",
    "ids_duplicados_agrupados",
)
COLUNAS_IDENTIFICACAO_ENRIQUECIDA: tuple[str, ...] = (
    *COLUNAS_IDENTIFICACAO_BRUTA,
)
COLUNAS_IDENTIFICACAO_COMPLETA: tuple[str, ...] = (
    *COLUNAS_IDENTIFICACAO_BRUTA,
    "palavras_chave",
)
PASTA_HISTORICO_DADOS: Path = PASTA_DADOS / ".historico"

BACKUP_PRE_ESCRITA_ATIVO: bool = CONFIG.get_bool(
    "BACKUP_PRE_ESCRITA_ATIVO", True
)
BACKUP_PRE_ESCRITA_MAX_VERSOES: int = CONFIG.get_int(
    "BACKUP_PRE_ESCRITA_MAX_VERSOES", 5
)
_ARQUIVOS_BACKUP_DEFAULT: tuple[str, ...] = (
    "01_identificacao_bruta.csv",
    "01_identificacao_unica.csv",
    "01_identificacao_bruta_enriquecido.csv",
    "01_identificacao_completa.csv",
    "02_triagem_decisao.csv",
    "03_elegibilidade_eixos_tematicos.csv",
    "04_corpus_final_extracao.csv",
)
BACKUP_PRE_ESCRITA_ARQUIVOS: tuple[str, ...] = CONFIG.get_tuple(
    "BACKUP_PRE_ESCRITA_ARQUIVOS", _ARQUIVOS_BACKUP_DEFAULT
)
CACHE_NEGATIVO_TTL_DIAS: int = CONFIG.get_int(
    "CACHE_NEGATIVO_TTL_DIAS", 30
)
# Padrões regex e stopwords trilíngues para matching bibliográfico e detecção de idioma
PADROES_MARCADORES_SERIADOS: tuple[str, ...] = (
    r"\b(?:parte|part|pt|vol|volume|v|etapa|fase|capitulo|cap|ed|edicao|tomo|t)\s*([ivxlcdm]+|\d+)\b",
    r"\b([ivxlcdm]{1,5}|\d{1,2})\s*(?:parte|etapa|fase|edicao)\b",
    r"\b(20\d{2})\b",
)

STOPWORDS_EN: frozenset[str] = frozenset(
    {
        "the", "and", "of", "to", "in", "for", "with", "on", "as", "by",
        "at", "from", "an", "be", "is", "are", "was", "were", "that", "this",
        "which", "or", "not", "can", "into", "between", "through", "using",
        "based", "study", "analysis", "approach", "system", "systems",
    }
)

STOPWORDS_PT_ES: frozenset[str] = frozenset(
    {
        "de", "da", "do", "das", "dos", "em", "na", "no", "nas", "nos",
        "para", "por", "com", "sem", "sob", "sobre", "entre", "ate", "como",
        "que", "uma", "uns", "umas", "aos", "pelos", "pelas", "los", "las",
        "del", "con", "sin", "sobre", "entre", "hacia", "desde", "para",
        "analise", "estudo", "sistema", "sistemas", "abordagem", "educacao",
    }
)

STOPWORDS_TRILINGUES: frozenset[str] = STOPWORDS_EN | STOPWORDS_PT_ES

ARQUIVO_DEDUP_LOG_PADRAO: Path = PASTA_LOGS / "01_deduplicacao_log.csv"
