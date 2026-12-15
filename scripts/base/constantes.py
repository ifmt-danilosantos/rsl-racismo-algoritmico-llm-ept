"""Constantes de caminhos canônicos e esquemas de colunas da RSL (PRISMA).

Define a estrutura de diretórios do repositório, os caminhos padrão dos
artefatos CSV e JSON das famílias ``00`` a ``02`` e as tuplas ordenadas de
colunas utilizadas como *fallback* quando ``datapackage.json`` não está
disponível, além de limiares, *stopwords* e sentinelas de normalização.

Attributes:
    DIRETORIO_RAIZ (Path): Raiz do repositório resolvido a partir de
        ``scripts/base/constantes.py``.
    DATAPACKAGE_PATH (Path): Caminho para o descritor FAIR
        ``datapackage.json``.
    PASTA_DADOS (Path): Diretório ``dados/`` contendo os arquivos CSV.
    PASTA_LOGS (Path): Diretório ``logs/`` para relatórios de auditoria.
    PASTA_PROTOCOLO (Path): Diretório ``protocolo/`` com parâmetros do
        protocolo da revisão.
    PASTA_FIGURAS (Path): Diretório ``figuras/`` para gráficos gerados.
    PASTA_REPORT (Path): Diretório ``report/`` para artefatos de relatório.
    ARQUIVO_CONFIG_GLOBAL (Path): Caminho de ``dados/00_config_global.csv``.
    CONFIG (ConfigGlobal): Instância em cache da configuração global.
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
    PASTA_HISTORICO_DADOS (Path): Diretório ``dados/.historico/`` para
        snapshots de backup pré-escrita.
    ARQUIVO_DEDUP_LOG_PADRAO (Path): Caminho padrão de
        ``logs/01_deduplicacao_log.csv``.
    STOPWORDS_PT_ES (frozenset[str]): Stopwords em português e espanhol.
    STOPWORDS_EN (frozenset[str]): Stopwords em inglês.
    STOPWORDS_TRILINGUES (frozenset[str]): União normalizada de stopwords em
        português, espanhol e inglês.
    SENTINELAS_NULAS (list[str]): Marcadores textuais tratados como ausência
        de dado.
    VEICULOS_GENERICOS (list[str]): Bases ou rótulos genéricos de veículo.
    VEICULOS_INSUFICIENTES (frozenset[str]): Conjunto normalizado de veículos
        genéricos e sentinelas nulas.
"""

from __future__ import annotations

from pathlib import Path

from .config_global import ConfigGlobal

# Diretórios principais e arquivos de referência do repositório
DIRETORIO_RAIZ: Path = Path(__file__).resolve().parent.parent.parent
DATAPACKAGE_PATH: Path = DIRETORIO_RAIZ / "datapackage.json"
PASTA_DADOS: Path = DIRETORIO_RAIZ / "dados"
PASTA_LOGS: Path = DIRETORIO_RAIZ / CONFIG.get_str("PASTA_LOGS", "logs")
PASTA_PROTOCOLO: Path = DIRETORIO_RAIZ / "protocolo"
PASTA_FIGURAS: Path = DIRETORIO_RAIZ / "figuras"
PASTA_REPORT: Path = DIRETORIO_RAIZ / "report"

ERPC_ARQUIVO_LOG: Path = PASTA_LOGS / CONFIG.get_str(
    "ERPC_ARQUIVO_LOG", "relatorio_extracao_resumo.md"
)

# Tabela de configuração global da Família 00
ARQUIVO_CONFIG_GLOBAL: Path = PASTA_DADOS / "00_config_global.csv"
CONFIG: ConfigGlobal = ConfigGlobal.obter_instancia(ARQUIVO_CONFIG_GLOBAL)

# Caminhos padrão dos datasets e listas de controle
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
# Limiares padrão de qualidade e correspondência bibliográfica
LIMIAR_SIMILARIDADE_ENRIQUECIMENTO: float = CONFIG.get_float(
    "LIMIAR_SIMILARIDADE_ENRIQUECIMENTO", 0.80
)
LIMIAR_SIMILARIDADE_DEDUP_TITULO_AUTOR: float = CONFIG.get_float(
    "LIMIAR_SIMILARIDADE_DEDUP_TITULO_AUTOR", 0.90
)
LIMIAR_SIMILARIDADE_DEDUP_ESTRITO: float = CONFIG.get_float(
    "LIMIAR_SIMILARIDADE_DEDUP_ESTRITO", 0.96
)
LIMIAR_SIMILARIDADE_AUDITORIA: float = CONFIG.get_float(
    "LIMIAR_SIMILARIDADE_AUDITORIA", 0.88
)
LIMIAR_COMPATIBILIDADE_RESUMO: float = CONFIG.get_float(
    "LIMIAR_COMPATIBILIDADE_RESUMO", 0.25
)
EXTENSAO_MINIMA_RESUMO_VALIDO: int = CONFIG.get_int(
    "EXTENSAO_MINIMA_RESUMO_VALIDO", 80
)
EXTENSAO_MINIMA_RESUMO_AUDITORIA: int = CONFIG.get_int(
    "EXTENSAO_MINIMA_RESUMO_AUDITORIA", 100
)
DIFERENCA_MAXIMA_ANOS_DUPLICATA: int = CONFIG.get_int(
    "DIFERENCA_MAXIMA_ANOS_DUPLICATA", 1
)
# Parâmetros operacionais de lote, rede, concorrência e cache negativo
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

# Configuração de backup pré-escrita e retenção do cache negativo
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

# Padrões de resumos genéricos (expedientes, coletâneas, dossiês, e-books)
PADROES_RESUMOS_GENERICOS: tuple[str, ...] = (
    r"biografia dos organizadores",
    r"e-book .* re[uú]ne um conjunto",
    r"esta colet[aâ]nea",
    r"apresenta[cç][aã]o do dossi[eê]",
    r"apresenta[cç][aã]o da revista",
    r"conhe[cç]a o vol\.",
    r"ficha catalogr[aá]fica",
    r"diretrizes para autores",
    r"expediente editorial",
    r"table of contents",
    r"editorial team",
)

# Stopwords trilíngues (PT, EN, ES) para comparação lexical e detecção de idioma
STOPWORDS_PT_ES: frozenset[str] = frozenset(
    {
        "a", "o", "as", "os", "um", "uma", "uns", "umas", "de", "do", "da",
        "dos", "das", "em", "no", "na", "nos", "nas", "por", "pelo", "pela",
        "pelos", "pelas", "para", "com", "sem", "sob", "sobre", "entre", "ate",
        "apos", "desde", "que", "qual", "quais", "quem", "onde", "como",
        "quando", "porque", "se", "mas", "ou", "e", "nem", "tambem", "nao",
        "sim", "mais", "menos", "muito", "pouco", "todo", "toda", "todos",
        "todas", "outro", "outra", "outros", "outras", "mesmo", "mesma",
        "esse", "essa", "este", "esta", "isso", "isto", "aquilo", "seu",
        "sua", "seus", "suas", "nosso", "nossa", "ser", "estar", "ter",
        "haver", "fazer", "ir", "vir", "poder", "dever", "artigo", "estudo",
        "pesquisa", "analise", "abordagem", "perspectiva", "reflexoes",
        "contribuicoes", "olhar", "caso", "el", "la", "los", "las", "un",
        "una", "unos", "unas", "del", "al", "lo", "le", "les", "su", "sus",
        "mi", "mis", "tu", "tus", "nuestro", "nuestra", "y", "pero", "sino",
        "aunque", "donde", "quien", "cual", "cuyos", "segun", "sin", "tras",
        "durante", "mediante", "estudio", "analisis",
    }
)

STOPWORDS_EN: frozenset[str] = frozenset(
    {
        "the", "and", "of", "to", "in", "is", "you", "that", "it", "he",
        "was", "for", "on", "are", "as", "with", "his", "they", "i", "at",
        "be", "this", "have", "from", "or", "one", "had", "by", "word", "but",
        "not", "what", "all", "were", "we", "when", "your", "can", "said",
        "there", "use", "an", "each", "which", "she", "do", "how", "their",
        "if", "will", "up", "other", "about", "out", "many", "then", "them",
        "these", "so", "some", "her", "would", "make", "like", "him", "into",
        "time", "has", "look", "two", "more", "write", "go", "see", "number",
        "no", "way", "could", "people", "my", "than", "first", "been", "call",
        "who", "its", "now", "find", "long", "down", "day", "did", "get",
        "come", "made", "may", "part", "study", "analysis", "research",
        "paper", "article",
    }
)

STOPWORDS_TRILINGUES: frozenset[str] = (
    frozenset(item.strip().lower() for item in STOPWORDS_PT_ES)
    | frozenset(item.strip().lower() for item in STOPWORDS_EN)
)

ARQUIVO_DEDUP_LOG_PADRAO: Path = PASTA_LOGS / "01_deduplicacao_log.csv"


# Sentinelas de ausência de dados e veículos genéricos
_SENTINELAS_NULAS: frozenset[str] = frozenset(
    {
        "",
        "-",
        "--",
        "n/a",
        "na",
        "nan",
        "none",
        "null",
        "nil",
        "sem resumo",
        "sem titulo",
        "sem título",
        "nao informado",
        "não informado",
        "nao disponivel",
        "não disponível",
        "unknown",
    }
)

_VEICULOS_GENERICOS: frozenset[str] = frozenset(
    {
        "google scholar",
        "scielo",
        "capes",
        "periodicos capes",
        "periódicos capes",
        "bdtd",
        "oasisbr",
        "nao informado",
        "não informado",
        "n/a",
        "-",
    }
)

SENTINELAS_NULAS: list[str] = CONFIG.get_list(
    "SENTINELAS_NULAS", list(_SENTINELAS_NULAS)
)

VEICULOS_GENERICOS: list[str] = CONFIG.get_list(
    "VEICULOS_GENERICOS", list(_VEICULOS_GENERICOS)
)

VEICULOS_INSUFICIENTES: frozenset[str] = (
    frozenset(item.strip().lower() for item in VEICULOS_GENERICOS)
    | frozenset(item.strip().lower() for item in SENTINELAS_NULAS)
    | frozenset({"não informado", "nao informado"})
)
