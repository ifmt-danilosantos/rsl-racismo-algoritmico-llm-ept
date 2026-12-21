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
    - ``protocolo``: Resolução de protocolo ativo, validação de cardinalidade
      e filtragem de strings ativas.
"""

from __future__ import annotations

from .cache_negativo import CacheNegativo, gerar_assinatura_registro
from .config_global import ConfigGlobal
from .constantes import (
    ARQUIVO_BLACKLIST_ENRIQUECIMENTO,
    ARQUIVO_CONFIG_GLOBAL,
    ARQUIVO_DEDUP_LOG_PADRAO,
    ARQUIVO_IDENTIFICACAO_BRUTA_PADRAO,
    ARQUIVO_IDENTIFICACAO_COMPLETA_PADRAO,
    ARQUIVO_IDENTIFICACAO_ENRIQUECIDA_PADRAO,
    ARQUIVO_IDENTIFICACAO_UNICA_PADRAO,
    ARQUIVO_TRIAGEM_DECISAO_PADRAO,
    BACKUP_PRE_ESCRITA_MAX_VERSOES,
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
    EXTENSAO_MINIMA_RESUMO_AUDITORIA,
    EXTENSAO_MINIMA_RESUMO_VALIDO,
    LIMIAR_COMPATIBILIDADE_RESUMO,
    LIMIAR_SIMILARIDADE_AUDITORIA,
    LIMIAR_SIMILARIDADE_DEDUP_ESTRITO,
    LIMIAR_SIMILARIDADE_DEDUP_TITULO_AUTOR,
    LIMIAR_SIMILARIDADE_ENRIQUECIMENTO,
    LIMIAR_SIMILARIDADE_TITULO_AUTOR,
    LIMIAR_SIMILARIDADE_TITULO_ESTRITO,
    MAX_WORKERS_VERIFICACAO_LINKS,
    PADROES_MARCADORES_SERIADOS,
    PADROES_RESUMOS_GENERICOS,
    PASTA_DADOS,
    PASTA_FIGURAS,
    PASTA_LOGS,
    PASTA_PROTOCOLO,
    PASTA_REPORT,
    SENTINELAS_NULAS,
    STOPWORDS_EN,
    STOPWORDS_PT_ES,
    STOPWORDS_TRILINGUES,
    TIMEOUT_REQUISICAO_HTTP_SEGUNDOS,
    VEICULOS_GENERICOS,
    VEICULOS_INSUFICIENTES,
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
from .protocolo import (
    ProtocoloAtivo,
    ProtocoloError,
    resolver_protocolo_ativo,
)

__all__: list[str] = [
    "ARQUIVO_BLACKLIST_ENRIQUECIMENTO",
    "ARQUIVO_CONFIG_GLOBAL",
    "ARQUIVO_DEDUP_LOG_PADRAO",
    "ARQUIVO_IDENTIFICACAO_BRUTA_PADRAO",
    "ARQUIVO_IDENTIFICACAO_COMPLETA_PADRAO",
    "ARQUIVO_IDENTIFICACAO_ENRIQUECIDA_PADRAO",
    "ARQUIVO_IDENTIFICACAO_UNICA_PADRAO",
    "ARQUIVO_MANIFESTO_PADRAO",
    "ARQUIVO_PIPELINE_LOG",
    "ARQUIVO_TRIAGEM_DECISAO_PADRAO",
    "BACKUP_PRE_ESCRITA_MAX_VERSOES",
    "BATCH_SALVAMENTO_ENRIQUECIMENTO",
    "CACHE_NEGATIVO_ATIVO",
    "COLUNAS_IDENTIFICACAO_BRUTA",
    "COLUNAS_IDENTIFICACAO_COMPLETA",
    "COLUNAS_IDENTIFICACAO_ENRIQUECIDA",
    "COLUNAS_IDENTIFICACAO_UNICA",
    "CONFIG",
    "CacheNegativo",
    "ClienteHTTPResiliente",
    "CodigoRetorno",
    "ConfigGlobal",
    "DATAPACKAGE_PATH",
    "DIFERENCA_MAXIMA_ANOS_DUPLICATA",
    "DIRETORIO_RAIZ",
    "EXTENSAO_MINIMA_RESUMO_AUDITORIA",
    "EXTENSAO_MINIMA_RESUMO_VALIDO",
    "EtapaPipeline",
    "FuncaoEtapa",
    "LIMIAR_COMPATIBILIDADE_RESUMO",
    "LIMIAR_SIMILARIDADE_AUDITORIA",
    "LIMIAR_SIMILARIDADE_DEDUP_ESTRITO",
    "LIMIAR_SIMILARIDADE_DEDUP_TITULO_AUTOR",
    "LIMIAR_SIMILARIDADE_ENRIQUECIMENTO",
    "LIMIAR_SIMILARIDADE_TITULO_AUTOR",
    "LIMIAR_SIMILARIDADE_TITULO_ESTRITO",
    "MAX_WORKERS_VERIFICACAO_LINKS",
    "ManifestoExecucao",
    "PADRAO_DOI_CRU",
    "PADROES_MARCADORES_SERIADOS",
    "PADROES_RESUMOS_GENERICOS",
    "PASTA_DADOS",
    "PASTA_FIGURAS",
    "PASTA_LOGS",
    "PASTA_PROTOCOLO",
    "PASTA_REPORT",
    "ProtocoloAtivo",
    "ProtocoloError",
    "ResultadoEtapa",
    "SENTINELAS_NULAS",
    "STOPWORDS_EN",
    "STOPWORDS_PT_ES",
    "STOPWORDS_TRILINGUES",
    "TIMEOUT_REQUISICAO_HTTP_SEGUNDOS",
    "VEICULOS_GENERICOS",
    "VEICULOS_INSUFICIENTES",
    "_e_nulo",
    "_normalizar_stopword",
    "_salvar_versao_historico_relatorio",
    "calcular_sha256_arquivo",
    "calcular_similaridade_titulos",
    "carregar_datapackage",
    "chave_prefixo_titulo",
    "coletar_ambiente_execucao",
    "coletar_inventario_arquivos",
    "configurar_modo_json",
    "executar_cli_etapa",
    "extrair_doi_puro",
    "extrair_marcadores_seriados",
    "extrair_radicais_lexicais",
    "extrair_sobrenomes",
    "gerar_assinatura_registro",
    "inicializar_logging",
    "invocar_etapa_segura",
    "limpar_texto_bibliografico",
    "normalizar_ano",
    "normalizar_doi_ou_url",
    "normalizar_titulo_para_match",
    "normalizar_valor_por_enum",
    "obter_esquema_datapackage",
    "obter_logger",
    "obter_restricoes_recurso",
    "obter_stopwords_trilingues",
    "reconstruir_abstract_openalex",
    "registrar_separador_etapa",
    "remover_acentos",
    "reparar_mojibake",
    "resolver_protocolo_ativo",
    "resolver_recurso_datapackage",
    "salvar_csv_atomico",
    "salvar_texto_atomico",
    "similaridade_titulos",
    "validar_match_bibliografico",
]
