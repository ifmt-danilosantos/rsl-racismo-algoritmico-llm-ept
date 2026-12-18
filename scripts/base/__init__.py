"""Pacote compartilhado da arquitetura modular da Revisão Sistemática (RSL).

Centraliza constantes de caminhos e esquemas de colunas, utilitários de E/S
atômica e resolução de contratos Frictionless Data (``datapackage.json``),
normalização textual/bibliográfica, matching de títulos e autoria, cache
negativo persistente, manifesto de execução, cliente HTTP resiliente,
protocolo de etapas e logging unificado para os pipelines das famílias ``00``
a ``04``.

Submódulos expostos:
    - ``cache_negativo``: Persistência de consultas sem resultado e geração de
      assinaturas determinísticas de registros.
    - ``config_global``: Carregamento e acesso tipado a ``00_config_global.csv``.
    - ``constantes``: Caminhos canônicos do repositório, esquemas, limiares,
      *stopwords* e sentinelas.
    - ``io_datapackage``: Resolução de recursos/esquemas FAIR, restrições de
      enumeração e escrita atômica.
    - ``matching_bibliografico``: Normalização lexical, extração de sobrenomes,
      marcadores seriados e validação de correspondência bibliográfica.
    - ``normalizacao_campos``: Higienização de texto, anos, DOIs, URLs,
      *mojibake* e *abstracts* da OpenAlex.
    - ``manifesto_execucao``: Rastreabilidade de execução, hashes SHA-256 e
      inventário de artefatos.
    - ``http_client``: Cliente HTTP resiliente com retentativas e controle de
      taxa.
    - ``etapa_protocolo``: Contrato ``EtapaPipeline``, códigos de retorno,
      execução segura e CLI padronizada.
    - ``logger``: Configuração e obtenção de loggers estruturados da pipeline.
"""

from __future__ import annotations

from .cache_negativo import CacheNegativo, gerar_assinatura_registro
from .config_global import ConfigGlobal
from .constantes import (
    ARQUIVO_BLACKLIST_ENRIQUECIMENTO,
    ARQUIVO_CONFIG_GLOBAL,
    ARQUIVO_IDENTIFICACAO_BRUTA_PADRAO,
    ARQUIVO_IDENTIFICACAO_COMPLETA_PADRAO,
    ARQUIVO_IDENTIFICACAO_ENRIQUECIDA_PADRAO,
    ARQUIVO_IDENTIFICACAO_UNICA_PADRAO,
    ARQUIVO_TRIAGEM_DECISAO_PADRAO,
    BATCH_SALVAMENTO_ENRIQUECIMENTO,
    CACHE_NEGATIVO_ATIVO,
    COLUNAS_IDENTIFICACAO_BRUTA,
    COLUNAS_IDENTIFICACAO_COMPLETA,
    COLUNAS_IDENTIFICACAO_ENRIQUECIDA,
    COLUNAS_IDENTIFICACAO_UNICA,
    CONFIG,
    DATAPACKAGE_PATH,
    DIFERENCA_MAXIMA_ANOS_DUPLICATA,
    DIRETORIO_RAIZ,
    LIMIAR_SIMILARIDADE_TITULO_AUTOR,
    LIMIAR_SIMILARIDADE_TITULO_ESTRITO,
    MAX_WORKERS_VERIFICACAO_LINKS,
    PASTA_DADOS,
    PASTA_LOGS,
    PASTA_PROTOCOLO,
    PASTA_FIGURAS,
    PASTA_REPORT,
    TIMEOUT_REQUISICAO_HTTP_SEGUNDOS,
    ARQUIVO_DEDUP_LOG_PADRAO,
    SENTINELAS_NULAS,
    VEICULOS_GENERICOS,
    VEICULOS_INSUFICIENTES,
    LIMIAR_SIMILARIDADE_ENRIQUECIMENTO,
    LIMIAR_SIMILARIDADE_DEDUP_TITULO_AUTOR,
    LIMIAR_SIMILARIDADE_DEDUP_ESTRITO,
    LIMIAR_SIMILARIDADE_AUDITORIA,
    LIMIAR_COMPATIBILIDADE_RESUMO,
    EXTENSAO_MINIMA_RESUMO_VALIDO,
    EXTENSAO_MINIMA_RESUMO_AUDITORIA,
    PADROES_MARCADORES_SERIADOS,
    PADROES_RESUMOS_GENERICOS,
    STOPWORDS_TRILINGUES,
    STOPWORDS_EN,
    STOPWORDS_PT_ES,
    BACKUP_PRE_ESCRITA_MAX_VERSOES,
    _normalizar_stopword,
    obter_stopwords_trilingues,
)
from .io_datapackage import (
    obter_esquema_datapackage,
    resolver_recurso_datapackage,
    salvar_csv_atomico,
    salvar_texto_atomico,
    obter_restricoes_recurso,
    normalizar_valor_por_enum,
    carregar_datapackage,
    _salvar_versao_historico_relatorio
)
from .matching_bibliografico import (
    calcular_similaridade_titulos,
    detectar_idioma_predominante,
    extrair_marcadores_seriados,
    extrair_radicais_lexicais,
    extrair_sobrenomes,
    normalizar_titulo_para_match,
    normalizar_url_canonica,
    remover_acentos,
    similaridade_titulos,
    validar_match_bibliografico,
    chave_prefixo_titulo,
     _e_nulo,
)
from .normalizacao_campos import (
    PADRAO_DOI_CRU,
    PADRAO_MOJIBAKE,
    extrair_doi_puro,
    limpar_texto_bibliografico,
    normalizar_ano,
    normalizar_doi_ou_url,
    reconstruir_abstract_openalex,
    reparar_mojibake,
)
from .manifesto_execucao import (
    ARQUIVO_MANIFESTO_PADRAO,
    ManifestoExecucao,
    calcular_sha256_arquivo,
    coletar_ambiente_execucao,
    coletar_inventario_arquivos,
)
from .http_client import ClienteHTTPResiliente
from .etapa_protocolo import (
    CodigoRetorno,
    EtapaPipeline,
    FuncaoEtapa,
    ResultadoEtapa,
    executar_cli_etapa,
    invocar_etapa_segura,
)
from .logger import (
    ARQUIVO_PIPELINE_LOG,
    configurar_modo_json,
    inicializar_logging,
    obter_logger,
    registrar_separador_etapa,
)

__all__: list[str] = [
    "ARQUIVO_BLACKLIST_ENRIQUECIMENTO",
    "ARQUIVO_CONFIG_GLOBAL",
    "ARQUIVO_IDENTIFICACAO_BRUTA_PADRAO",
    "ARQUIVO_IDENTIFICACAO_COMPLETA_PADRAO",
    "ARQUIVO_IDENTIFICACAO_ENRIQUECIDA_PADRAO",
    "ARQUIVO_IDENTIFICACAO_UNICA_PADRAO",
    "ARQUIVO_TRIAGEM_DECISAO_PADRAO",
    "BATCH_SALVAMENTO_ENRIQUECIMENTO",
    "CACHE_NEGATIVO_ATIVO",
    "COLUNAS_IDENTIFICACAO_BRUTA",
    "COLUNAS_IDENTIFICACAO_COMPLETA",
    "COLUNAS_IDENTIFICACAO_ENRIQUECIDA",
    "COLUNAS_IDENTIFICACAO_UNICA",
    "CONFIG",
    "CacheNegativo",
    "ConfigGlobal",
    "DATAPACKAGE_PATH",
    "DIFERENCA_MAXIMA_ANOS_DUPLICATA",
    "DIRETORIO_RAIZ",
    "LIMIAR_SIMILARIDADE_TITULO_AUTOR",
    "LIMIAR_SIMILARIDADE_TITULO_ESTRITO",
    "MAX_WORKERS_VERIFICACAO_LINKS",
    "PADRAO_DOI_CRU",
    "PASTA_DADOS",
    "PASTA_LOGS",
    "PASTA_PROTOCOLO",
    "PASTA_FIGURAS",
    "PASTA_REPORT",
    "BACKUP_PRE_ESCRITA_MAX_VERSOES",
    "TIMEOUT_REQUISICAO_HTTP_SEGUNDOS",
    "calcular_similaridade_titulos",
    "extrair_doi_puro",
    "extrair_sobrenomes",
    "gerar_assinatura_registro",
    "limpar_texto_bibliografico",
    "normalizar_ano",
    "normalizar_doi_ou_url",
    "obter_esquema_datapackage",
    "remover_acentos",
    "resolver_recurso_datapackage",
    "salvar_csv_atomico",
    "salvar_texto_atomico",
    "ARQUIVO_MANIFESTO_PADRAO",
    "ManifestoExecucao",
    "calcular_sha256_arquivo",
    "coletar_ambiente_execucao",
    "coletar_inventario_arquivos",
    "ClienteHTTPResiliente",
    "CodigoRetorno",
    "EtapaPipeline",
    "FuncaoEtapa",
    "ResultadoEtapa",
    "executar_cli_etapa",
    "invocar_etapa_segura",
    "ARQUIVO_PIPELINE_LOG",
    "configurar_modo_json",
    "inicializar_logging",
    "obter_logger",
    "registrar_separador_etapa",
    "obter_restricoes_recurso",
    "normalizar_valor_por_enum",
    "ARQUIVO_DEDUP_LOG_PADRAO",
    "SENTINELAS_NULAS",
    "VEICULOS_GENERICOS",
    "VEICULOS_INSUFICIENTES",
    "LIMIAR_SIMILARIDADE_ENRIQUECIMENTO",
    "LIMIAR_SIMILARIDADE_DEDUP_TITULO_AUTOR",
    "LIMIAR_SIMILARIDADE_DEDUP_ESTRITO",
    "LIMIAR_SIMILARIDADE_AUDITORIA",
    "LIMIAR_COMPATIBILIDADE_RESUMO",
    "EXTENSAO_MINIMA_RESUMO_VALIDO",
    "EXTENSAO_MINIMA_RESUMO_AUDITORIA",
    "normalizar_titulo_para_match",
    "similaridade_titulos",
    "validar_match_bibliografico",
    "reconstruir_abstract_openalex",
    "chave_prefixo_titulo",
    " _e_nulo",
    "STOPWORDS_TRILINGUES",
    "STOPWORDS_EN",
    "STOPWORDS_PT_ES",
    "carregar_datapackage",
    "obter_stopwords_trilingues",
]
