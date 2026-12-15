# Documentação Técnica: `extrair_resumos_palavras_chave.py`

## 1. Visão Geral

O script `extrair_resumos_palavras_chave.py` é uma etapa executável do pipeline da Revisão Sistemática da Literatura (protocolo PRISMA) na Família 01, atuando como motor incremental de recuperação de resumos (`resumo`) e descritores temáticos (`palavras_chave`).

* **Finalidade principal:** Preencher campos faltantes de `resumo` e `palavras_chave` a partir de bases acadêmicas abertas (OpenAlex e Crossref) e extração HTML em páginas científicas, mantendo consistência de dados, reaproveitamento de caches e rastreabilidade por meio de relatório em Markdown.

* **Contexto do projeto:** Integra o repositório `scripts/` do projeto RSL (`rsl-racismo-algoritmico-llm-ept`, 36 arquivos Python / 23.234 linhas no mapa `CONTEXTO.local_14.md`), em conjunto com os módulos de infraestrutura compartilhada em `base/` (`EtapaPipeline`, `ResultadoEtapa`, `CodigoRetorno`, `ConfigGlobal`, `ClienteHTTPResiliente`, `CacheNegativo`, `obter_logger`, `registrar_separador_etapa`, `resolver_recurso_datapackage`, `obter_esquema_datapackage`, `salvar_csv_atomico`, `salvar_texto_atomico`, `limpar_texto_bibliografico`, `reconstruir_abstract_openalex`, `extrair_doi_puro`, `normalizar_doi_ou_url`, `normalizar_titulo_para_match`, `extrair_sobrenomes`, `calcular_similaridade_titulos`, `validar_match_bibliografico` e `gerar_assinatura_registro`).

* **Linguagem / Ambiente:** Python (execução via CLI padronizada por `executar_cli_etapa` com suporte a `--entrada`, `--forcar-reconsulta`, `--sem-backup`, `--dry-run` e `--json`, além de invocação programática via `executar(...)`).

## 2. Pré-requisitos e Dependências

* **Versão do Python:** Python 3.x (com `from __future__ import annotations`).

* **Bibliotecas externas e internas:**

  * Pacote interno `base` (módulos `cache_negativo`, `config_global`, `constantes`, `etapa_protocolo`, `http_client`, `io_datapackage`, `logger`, `matching_bibliografico`, `normalizacao_campos`).

  * Bibliotecas de terceiros: `pandas`, `requests` e `beautifulsoup4` (`BeautifulSoup`).

* **Variáveis de ambiente / Configurações:**

  * `dados/00_config_global.csv` (`ConfigGlobal` / `CONFIG`) e `datapackage.json`: governam caminhos, esquema de `01_identificacao_completa` e chaves de configuração como `RESUMOS_LIMIAR_SIMILARIDADE` (`0.80`), `RESUMOS_LIMIAR_SEM_AUTOR` (`0.92`), `RESUMOS_TOLERANCIA_ANOS` (`1`), `RESUMOS_TIMEOUT_API` (`min(8, TIMEOUT_REQUISICAO_HTTP_SEGUNDOS)`), `RESUMOS_TIMEOUT_WEB` (`min(10, TIMEOUT_REQUISICAO_HTTP_SEGUNDOS)`), `RESUMOS_MAX_HTML_BYTES` (`1_500_000`), `RESUMOS_MIN_CHARS_RESUMO` (`120`) e `EMAIL_CONTATO`.

  * `EMAIL_CONTATO` (opcional): e-mail enviado no parâmetro `mailto` para consultas às APIs da OpenAlex e da Crossref.

## 3. Entradas e Saídas

### 3.1. Entradas

* **Arquivos de dados e controle:**

  * Entrada principal resolvida via `carregar_config_execucao`: prioriza `01_identificacao_bruta_enriquecido` (`dados/01_identificacao_bruta_enriquecido.csv`), com fallback sequencial para `01_identificacao_unica` (`dados/01_identificacao_unica.csv`) e `01_identificacao_bruta` (`dados/01_identificacao_bruta.csv`), ou caminho informado em `--entrada`.

  * Cache positivo local: `dados/01_identificacao_completa.csv` (carregado por `carregar_cache_existente` por `id_ref` quando já contém `resumo` ou `palavras_chave`).

  * Planilha de triagem (opcional): `dados/02_triagem_decisao.csv` (lida por `carregar_mapa_triagem` para associar `id_ref` a `status_triagem` no relatório).

  * Lista de bloqueio (opcional): `protocolo/blacklist_enriquecimento.json` (lida por `carregar_blacklist` para ignorar `ids_bloqueados`).

  * Cache negativo persistente: gerenciado por `CacheNegativo(etapa="extrair_resumos", ...)` por assinatura SHA-256 (`gerar_assinatura_registro`).

* **Campos/Colunas esperadas:** `id_ref`, `titulo`, `autores`, `ano`, `doi_ou_url`, `resumo`, `palavras_chave` (e colunas previstas no esquema de `01_identificacao_completa`).

### 3.2. Saídas

* **Destino dos dados consolidados:** `dados/01_identificacao_completa.csv`, alinhado às colunas de `colunas_saida` e gravado atomicamente via `salvar_csv_atomico` (suprimido em `--dry-run`).

* **Relatório de auditoria:** `logs/relatorio_resumos.md`, gravado atomicamente via `salvar_texto_atomico` por `gerar_relatorio_resumos`, apresentando cobertura de resumos, distribuição por origem/método e tabela de registros sem resumo recuperado (suprimido em `--dry-run`).

* **Log e métricas da etapa:** emitidos via logger `extrair_resumos_palavras_chave` (`familia="01"`) e retornados em `ResultadoEtapa` (`registros_totais`, `registros_com_resumo`, `registros_com_palavras_chave`, `registros_sem_resumo`, `aprovados_sem_resumo`, `consultas_rede`, `ignorados_cache_negativo`).

## 4. Regras de Extração e Funcionamento

1. **Preservação, cache e filtros iniciais (`_processar_registro`):**

   * Higieniza `resumo` e `palavras_chave` da base de entrada e do cache existente em `01_identificacao_completa.csv` via `limpar_texto_bibliografico`.

   * Se `id_ref` estiver na blacklist, contabiliza em `"Ignorado (Blacklist)"` e ignora.

   * Se ambos os campos já estiverem preenchidos, contabiliza como `"Preservado de 01_identificacao_bruta_enriquecido.csv"` ou `"Cache existente (01_identificacao_completa.csv)"` sem consultar a rede.

   * Gera a assinatura do registro com `titulo`, `ano`, `doi_ou_url`, `resumo_atual` e `kw_atual`; se `cache_neg.deve_pular(id_ref, assinatura)` retornar `True` (quando não há `--forcar-reconsulta`), contabiliza em `"Ignorado (Cache Negativo)"`.

2. **Cascata de recuperação (`recuperar_metadados_cascata`):**

   * **OpenAlex por DOI (`consultar_openalex_por_doi`):** consulta `https://api.openalex.org/works/https://doi.org/{doi}`, reconstrói o resumo com `reconstruir_abstract_openalex` e extrai palavras-chave/conceitos com `extrair_keywords_openalex`.

   * **Crossref por DOI (`consultar_crossref_por_doi`):** se ainda faltar resumo ou palavras-chave e houver DOI, consulta `https://api.crossref.org/works/{doi}`, higieniza `abstract` e agrega `subject` separados por `; `.

   * **OpenAlex por título (`consultar_openalex_por_titulo`):** se ainda faltar algum campo e `"corrompida"` não constar em `titulo.lower()` (com `len(titulo.strip()) >= 10`), busca em `https://api.openalex.org/works` (`per-page=5`), calcula similaridade com `calcular_similaridade_titulos` e exige aprovação em `validar_match_bibliografico` (`limiar_similaridade`, `limiar_sem_autor`, `tolerancia_anos`).

   * **Scraping HTML (`fazer_scraping_metadados`):** se ainda faltar resumo ou palavras-chave e `url_original` iniciar com `"http"` (sem terminar em `.pdf` ou conter `"/download/"`), lê até `max_html_bytes` em blocos via `_ler_html_limitado`, ajusta codificação `iso-8859-1` para `utf-8` quando necessário e extrai resumo via `_extrair_resumo_html` (`> min_chars_resumo`) e palavras-chave via `_extrair_palavras_chave_html`.

   * Apenas campos vazios são preenchidos por `_aplicar_candidato`, registrando a origem do resumo obtido.

3. **Atualização de caches, alertas e encerramento:**

   * Fora do `dry_run`, se novos campos forem recuperados, limpa o registro no cache negativo (`cache_neg.limpar_registro(id_ref)`); caso contrário, registra falha (`cache_neg.registrar_falha(..., motivo="sem_resumo_ou_kw_nas_fontes")`) e salva periodicamente a cada `BATCH_SALVAMENTO_ENRIQUECIMENTO` consultas, garantindo `cache_neg.salvar()` no bloco `finally`.

   * Se restarem registros sem resumo ao final, registra alerta e define `resultado.codigo_retorno = CodigoRetorno.ALERTA_NAO_BLOQUEANTE`.

## 5. Como Executar

```
python scripts/extrair_resumos_palavras_chave.py

```

* **Argumentos / Flags:**

  * `--entrada <caminho>`: define um arquivo CSV de entrada alternativo.

  * `--forcar-reconsulta`: ignora o cache negativo e reconsulta todos os registros sem resumo/palavras-chave.

  * `--sem-backup`: não gera snapshots pré-escrita em `dados/.historico/`.

  * `--dry-run`: executa as consultas em memória sem gravar CSV, cache ou relatório.

  * `--json`: emite o resultado estruturado da etapa em formato JSON.

* **Exemplo de execução e resultado esperado:**

  * Executar `python scripts/extrair_resumos_palavras_chave.py --dry-run` realiza a avaliação e as consultas em memória sem gravar `dados/01_identificacao_completa.csv`, `logs/relatorio_resumos.md` ou atualizações persistentes do cache negativo, exibindo o resumo da execução.

  * Em execução normal sem `--dry-run`, atualiza `dados/01_identificacao_completa.csv` e `logs/relatorio_resumos.md`, retornando código `0` (`SUCESSO`) quando todos os registros têm resumo ou `2` (`ALERTA_NAO_BLOQUEANTE`) quando há pendências de resumo.

## 6. Estrutura do Código e Principais Funções

* **`ParametrosExtracaoResumos`:** dataclass imutável (`frozen=True`) com `a_partir_config(config)` para carregar limiares, tolerância de anos, timeouts, limite de bytes HTML, tamanho mínimo de resumo e e-mail de contato.

* **Resolução, cache e auxiliares:** `_resolver_caminho_opcional`, `carregar_config_execucao`, `extrair_marcadores_seriados`, `carregar_blacklist`, `carregar_mapa_triagem`, `carregar_cache_existente`, `_formatar_caminho_relativo` e `_registrar_sem_resumo`.

* **Consultas, extração HTML e cascata:** `extrair_keywords_openalex`, `consultar_openalex_por_doi`, `consultar_crossref_por_doi`, `consultar_openalex_por_titulo`, `_ler_html_limitado`, `_extrair_resumo_html`, `_extrair_palavras_chave_html`, `_fechar_resposta_segura`, `fazer_scraping_metadados`, `_aplicar_candidato` e `recuperar_metadados_cascata`.

* **Processamento, relatório e orquestração:** `_processar_registro`, `gerar_relatorio_resumos`, `executar(...)` e `main()`.

## 7. Logs, Erros e Observabilidade

* **Níveis e formato de log:** Utiliza `obter_logger("extrair_resumos_palavras_chave", familia="01")` e `registrar_separador_etapa` do sistema unificado de logging (`base/logger.py`), com suporte a modo JSON (`--json`).

* **Cenários de erro comuns e tratamento:**

  * Arquivo de entrada inexistente ou ilegível (`OSError`, `pd.errors.EmptyDataError`, `pd.errors.ParserError`) registra erro bloqueante em `ResultadoEtapa` (`resultado.registrar_erro`) e encerra antes da gravação.

  * Falhas em chamadas HTTP/JSON/HTML (`requests.RequestException`, `ValueError`, `TypeError`, `UnicodeDecodeError`) são capturadas em nível `debug` sem interromper o processamento dos demais registros, apoiando-se em `ClienteHTTPResiliente` e na persistência garantida do `CacheNegativo` no `finally`.

## 8. Histórico de Alterações

| Versão | Data | Autor | Descrição | 
| ----- | ----- | ----- | ----- | 
| `0.1` | `2026-12-14` | Assistente | Documentação técnica inicial gerada a partir de `extrair_resumos_palavras_chave.py`. | 
| `0.2` | `2026-12-14` | Assistente | Atualização alinhada ao código atual de `extrair_resumos_palavras_chave.py`, ao mapa `CONTEXTO.local_14.md` e à documentação anterior. | 
