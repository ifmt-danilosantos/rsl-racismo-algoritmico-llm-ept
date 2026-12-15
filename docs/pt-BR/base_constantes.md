# Documentação Técnica — `base/constantes.py`

## 1. Visão Geral e Propósito

O módulo `base/constantes.py` centraliza as constantes de diretórios, caminhos canônicos de arquivos, parâmetros operacionais e metodológicos carregados via `ConfigGlobal`, esquemas de colunas de *fallback*, padrões regex, *stopwords* e sentinelas usadas na arquitetura modular da Revisão Sistemática da Literatura (**RSL / PRISMA**).

Suas principais funções no pacote `base/` são:

* Definir caminhos absolutos ancorados na raiz do repositório (`DIRETORIO_RAIZ`, `DATAPACKAGE_PATH`, `PASTA_DADOS`, `PASTA_LOGS`, `PASTA_PROTOCOLO`, `PASTA_FIGURAS`, `PASTA_REPORT`, `PASTA_HISTORICO_DADOS`) e arquivos padrão da Família `00` a `02` e de auditoria/controle.

* Instanciar `CONFIG` (`ConfigGlobal.obter_instancia(ARQUIVO_CONFIG_GLOBAL)`) e ler limiares de similaridade, extensões mínimas de resumo, tolerância de anos, tamanhos de lote, *timeouts*, concorrência, *backup* pré-escrita e *cache* negativo com *fallbacks* explícitos.

* Fornecer tuplas ordenadas de colunas (`COLUNAS_IDENTIFICACAO_BRUTA`, `COLUNAS_IDENTIFICACAO_UNICA`, `COLUNAS_IDENTIFICACAO_ENRIQUECIDA`, `COLUNAS_IDENTIFICACAO_COMPLETA`) e listas de arquivos de *backup* (`BACKUP_PRE_ESCRITA_ARQUIVOS`) como *fallback* quando `datapackage.json` não é utilizado ou não está acessível.

* Reunir expressões regulares para marcadores seriados (`PADROES_MARCADORES_SERIADOS`) e resumos genéricos (`PADROES_RESUMOS_GENERICOS`), conjuntos de *stopwords* (`STOPWORDS_PT_ES`, `STOPWORDS_EN`, `STOPWORDS_TRILINGUES`) e listas/conjuntos de ausência e veículos genéricos (`SENTINELAS_NULAS`, `VEICULOS_GENERICOS`, `VEICULOS_INSUFICIENTES`).

## 2. Diretórios, Caminhos e Configuração Global

* `DIRETORIO_RAIZ: Path`: `Path(__file__).resolve().parent.parent.parent`, apontando para a raiz do repositório a partir de `scripts/base/constantes.py`.

* Diretórios principais derivados de `DIRETORIO_RAIZ`:
  * `DATAPACKAGE_PATH`: `DIRETORIO_RAIZ / "datapackage.json"`
  * `PASTA_DADOS`: `DIRETORIO_RAIZ / "dados"`
  * `PASTA_LOGS`: `DIRETORIO_RAIZ / "logs"`
  * `PASTA_PROTOCOLO`: `DIRETORIO_RAIZ / "protocolo"`
  * `PASTA_FIGURAS`: `DIRETORIO_RAIZ / "figuras"`
  * `PASTA_REPORT`: `DIRETORIO_RAIZ / "report"`
  * `PASTA_HISTORICO_DADOS`: `PASTA_DADOS / ".historico"`

* Configuração e arquivos padrão:
  * `ARQUIVO_CONFIG_GLOBAL`: `PASTA_DADOS / "00_config_global.csv"` e `CONFIG: ConfigGlobal = ConfigGlobal.obter_instancia(ARQUIVO_CONFIG_GLOBAL)`.
  * `ARQUIVO_IDENTIFICACAO_BRUTA_PADRAO`: `PASTA_DADOS / "01_identificacao_bruta.csv"`
  * `ARQUIVO_IDENTIFICACAO_UNICA_PADRAO`: `PASTA_DADOS / "01_identificacao_unica.csv"`
  * `ARQUIVO_IDENTIFICACAO_ENRIQUECIDA_PADRAO`: `PASTA_DADOS / "01_identificacao_bruta_enriquecido.csv"`
  * `ARQUIVO_IDENTIFICACAO_COMPLETA_PADRAO`: `PASTA_DADOS / "01_identificacao_completa.csv"`
  * `ARQUIVO_TRIAGEM_DECISAO_PADRAO`: `PASTA_DADOS / "02_triagem_decisao.csv"`
  * `ARQUIVO_BLACKLIST_ENRIQUECIMENTO`: `PASTA_PROTOCOLO / "blacklist_enriquecimento.json"`
  * `ARQUIVO_DEDUP_LOG_PADRAO`: `PASTA_LOGS / "01_deduplicacao_log.csv"`

## 3. Parâmetros, Esquemas e Regras Lexicais

* Limiares e critérios lidos de `CONFIG`:
  * Similaridade: `LIMIAR_SIMILARIDADE_TITULO_AUTOR` (`0.90`), `LIMIAR_SIMILARIDADE_TITULO_ESTRITO` (`0.96`), `LIMIAR_SIMILARIDADE_ENRIQUECIMENTO` (`0.80`), `LIMIAR_SIMILARIDADE_DEDUP_TITULO_AUTOR` (`0.90`), `LIMIAR_SIMILARIDADE_DEDUP_ESTRITO` (`0.96`), `LIMIAR_SIMILARIDADE_AUDITORIA` (`0.88`).
  * Resumo, compatibilidade e anos: `LIMIAR_COMPATIBILIDADE_RESUMO` (`0.25`), `EXTENSAO_MINIMA_RESUMO_VALIDO` (`80`), `EXTENSAO_MINIMA_RESUMO_AUDITORIA` (`100`), `DIFERENCA_MAXIMA_ANOS_DUPLICATA` (`1`).
  * Execução, rede, *backup* e *cache* negativo: `BATCH_SALVAMENTO_ENRIQUECIMENTO` (`20`), `TIMEOUT_REQUISICAO_HTTP_SEGUNDOS` (`15`), `MAX_WORKERS_VERIFICACAO_LINKS` (`8`), `CACHE_NEGATIVO_ATIVO` (`True`), `BACKUP_PRE_ESCRITA_ATIVO` (`True`), `BACKUP_PRE_ESCRITA_MAX_VERSOES` (`5`), `CACHE_NEGATIVO_TTL_DIAS` (`30`).

* Esquemas de colunas e *backup*:
  * `_COLUNAS_BRUTA_DEFAULT`: `("id_ref", "data_coleta", "base_busca", "string_busca", "titulo", "autores", "ano", "veiculo_publicacao", "doi_ou_url", "resumo", "origem_dados")`.
  * `COLUNAS_IDENTIFICACAO_BRUTA`: lê `COLUNAS_IDENTIFICACAO_BRUTA` com *fallback* em `_COLUNAS_BRUTA_DEFAULT`.
  * `COLUNAS_IDENTIFICACAO_UNICA`: `(*COLUNAS_IDENTIFICACAO_BRUTA, "bases_encontradas", "ids_duplicados_agrupados")`.
  * `COLUNAS_IDENTIFICACAO_ENRIQUECIDA`: `(*COLUNAS_IDENTIFICACAO_BRUTA,)`.
  * `COLUNAS_IDENTIFICACAO_COMPLETA`: `(*COLUNAS_IDENTIFICACAO_BRUTA, "palavras_chave")`.
  * `BACKUP_PRE_ESCRITA_ARQUIVOS`: lê `BACKUP_PRE_ESCRITA_ARQUIVOS` com *fallback* em `_ARQUIVOS_BACKUP_DEFAULT` (datasets `01_*` a `04_*`).

* Padrões, *stopwords* e sentinelas:
  * `PADROES_MARCADORES_SERIADOS`: expressões regulares para indicadores de parte/volume/etapa/fase/capítulo/edição/tomo, numerais ordinais/cardinais/romanos seguidos de marcador e anos no padrão `20\d{2}`.
  * `PADROES_RESUMOS_GENERICOS`: expressões regulares para identificar resumos genéricos (expedientes, coletâneas, dossiês, fichas catalográficas, sumários/expedientes em inglês e português).
  * `STOPWORDS_PT_ES`, `STOPWORDS_EN` e `STOPWORDS_TRILINGUES`: conjuntos normalizados em minúsculas com *stopwords* e termos genéricos em português, espanhol e inglês (`STOPWORDS_TRILINGUES` é a união de `STOPWORDS_PT_ES` e `STOPWORDS_EN`).
  * `SENTINELAS_NULAS` e `VEICULOS_GENERICOS`: listas configuráveis via `CONFIG.get_list(...)` a partir de `_SENTINELAS_NULAS` e `_VEICULOS_GENERICOS`.
  * `VEICULOS_INSUFICIENTES`: `frozenset` que une `VEICULOS_GENERICOS` normalizados, `SENTINELAS_NULAS` normalizados e `{"não informado", "nao informado"}`.

## 4. Integração no Projeto

Com base em `CONTEXTO.local_28.md` e no código do módulo:

* Importa `ConfigGlobal` de `.config_global` e é importado por `base/__init__.py`, `base/cache_negativo.py`, `base/etapa_protocolo.py`, `base/http_client.py`, `base/io_datapackage.py`, `base/manifesto_execucao.py` e `base/matching_bibliografico.py`.

* Também é consumido diretamente por scripts de etapa e análise, como `analisar_identificacao.py`, `auditar_falsos_positivos.py`, `deduplicar_corpus.py`, `deduplicar_identificacao.py`, `enriquecer_metadados.py`, `exec/executar_pipeline_01.py`, `extrair_resumos_palavras_chave.py`, `normalizar_csv.py`, `validar_dados.py` e `verificar_links.py`.