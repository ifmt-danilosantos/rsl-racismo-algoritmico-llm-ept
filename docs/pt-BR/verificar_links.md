# Documentação Técnica — `verificar_links.py`

## 1. Visão Geral e Papel na Arquitetura RSL/PRISMA

O módulo `scripts/verificar_links.py` (`927` linhas) é a etapa executável do pipeline responsável por auditar a acessibilidade HTTP e a validade de identificadores persistentes (`doi_ou_url` e DOIs extraídos) nos registros bibliográficos da Família `01` da Revisão Sistemática da Literatura (RSL).

Ele implementa o contrato padrão `EtapaPipeline` (`executar(config, dry_run) -> ResultadoEtapa`) e o ponto de entrada CLI padronizado (`executar_cli_etapa`), podendo ser executado diretamente via linha de comando ou integrado à orquestração da Família `01`.

Seu propósito é identificar indisponibilidades, redirecionamentos indevidos (*soft-404*), erros de rede ou ausência de links antes do avanço para leitura na íntegra (`03_elegibilidade_eixos_tematicos.csv`) e extração de dados (`04_corpus_final_extracao.csv`).

## 2. Seleção de Arquivos e Filtros (`resolver_arquivos_alvo` e `carregar_registros_alvo`)

### 2.1. Resolução de Caminhos e Prioridade de Artefatos da Família `01`

* **Arquivo de triagem (`_resolver_arquivo_triagem`):** Usa o caminho informado em `arquivo_triagem` (ancorado em `DIRETORIO_RAIZ` quando relativo) ou resolve o recurso `02_triagem_decisao` via `resolver_recurso_datapackage`, com fallback para `ARQUIVO_TRIAGEM_DECISAO_PADRAO`.
* **Arquivo da Família `01` (`_selecionar_arquivo_familia_01`):** Quando `arquivo` não é informado explicitamente, avalia os candidatos nesta ordem exata e escolhe o primeiro existente (`next(..., candidatos_01[-1])`):
  1. `01_identificacao_bruta_enriquecido` (`ARQUIVO_IDENTIFICACAO_ENRIQUECIDA_PADRAO`)
  2. `01_identificacao_unica` (`ARQUIVO_IDENTIFICACAO_UNICA_PADRAO`)
  3. `01_identificacao_completa` (`ARQUIVO_IDENTIFICACAO_COMPLETA_PADRAO`)
  4. `01_identificacao_bruta` (`ARQUIVO_IDENTIFICACAO_BRUTA_PADRAO`)

### 2.2. Cruzamento com Triagem e Filtro `--apenas-aprovados`

`carregar_registros_alvo(arq_01, arq_triagem, apenas_aprovados=False)` lê o CSV da Família `01` em UTF-8 (`dtype=str`, `keep_default_na=False`), normaliza `id_ref` e, se `arq_triagem` existir e contiver `id_ref` e `status_triagem`, realiza um *left merge* preenchendo ausências com `"N/A"`. Quando `apenas_aprovados=True`, filtra os registros cujo `status_triagem.str.strip() == "Aprovado"`.

## 3. Configuração, Concorrência e Sondagem HTTP/DOI

### 3.1. Parâmetros Governáveis (`ParametrosVerificacaoLinks`)

Carregados via `ParametrosVerificacaoLinks.a_partir_config(config)` a partir de `ConfigGlobal`:

| Atributo | Chave em `ConfigGlobal` | Padrão no Módulo | Descrição |
| :--- | :--- | :--- | :--- |
| `timeout_verificacao` | `LINKS_TIMEOUT_VERIFICACAO` | `min(8, TIMEOUT_REQUISICAO_HTTP_SEGUNDOS)` | Timeout por sondagem HTTP (`HEAD` / `GET`), em segundos. |
| `timeout_api_doi` | `LINKS_TIMEOUT_API_DOI` | `min(6, TIMEOUT_REQUISICAO_HTTP_SEGUNDOS)` | Timeout por consulta de validação de DOI nas APIs, em segundos. |
| `timeout_global` | `LINKS_TIMEOUT_GLOBAL` | `180` | Tempo máximo total da execução paralela, em segundos. |
| `max_workers` | `LINKS_MAX_WORKERS` | `max(1, ...)` sobre `MAX_WORKERS_VERIFICACAO_LINKS` | Número de *threads* no `ThreadPoolExecutor`. |

### 3.2. Execução Concorrente e Cliente HTTP Resiliente

* `executar_verificacao_concorrente(...)` submete as tarefas de `testar_url(...)` a um `ThreadPoolExecutor(max_workers=params.max_workers)`, registra progresso a cada `INTERVALO_LOG_PROGRESSO` (`25`) itens concluídos e, caso ocorra `FuturesTimeoutError` ao exceder `params.timeout_global`, marca os registros ainda não concluídos como `TIMEOUT GLOBAL (servidor não respondeu)` com `codigo_http = "—"` e encerra o executor com `shutdown(wait=False, cancel_futures=True)`.
* A rede é delegada ao `ClienteHTTPResiliente` (instância injetada em `http_client` ou obtida via `ClienteHTTPResiliente.obter_instancia()`), que centraliza *rate limiting* adaptativo por host, retentativas e cabeçalhos.

### 3.3. Pré-Validação, Sondagem `HEAD` $\rightarrow$ `GET` e Classificação de Respostas

1. **Ausência ou formato inválido (`testar_url`):**
   * Se `doi_ou_url` estiver em `_SENTINELAS_AUSENCIA` (`SENTINELAS_NULAS` em minúsculas acrescidas de `""`, `"n/a"`, `"nan"`, `"none"`), retorna `VAZIO / SEM LINK` (`codigo_http = "—"`).
   * Normaliza via `_normalizar_url_alvo` (`normalizar_url_canonica`). Se o resultado não começar com `http://` ou `https://`, retorna `FORMATO INVÁLIDO (falta http/https)`.
2. **Sondagem (`_executar_sondagem_http`):**
   * Envia `http.head(url, headers=HEADERS_NAVEGADOR, allow_redirects=True, timeout=timeout_verificacao)`.
   * Se o `status_code` estiver em `_STATUS_FALLBACK_GET` (`{403, 404, 405, 418, 429, 500}`), executa `http.requisitar("GET", url, headers=HEADERS_NAVEGADOR, allow_redirects=True, timeout=timeout_verificacao, stream=True)` e garante o fechamento da resposta no bloco `finally`.
3. **Classificação (`_classificar_resposta_http`):**
   * **`200 <= status_code < 400`:** Se `_PADRAO_HOME_OJS` (`r"/index\.php/[^/]+(?:/index)?$"`) corresponder a `url_final`, retorna `ALERTA SOFT-404 (redirecionou para home do periódico)`; caso contrário, retorna `OK`.
   * **`status_code` em `_STATUS_BLOQUEIO_BOT` (`{403, 418, 429}`):** Consulta contingência de DOI (`_avaliar_doi_contingencia`). Se confirmado via API, retorna `OK (DOI validado; portal bloqueia bot <status_code> na <Fonte>)`; senão, `BLOQUEIO ANTI-BOT (<status_code> - verificar manualmente)`.
   * **`status_code == 404`:** Consulta contingência de DOI. Se confirmado, retorna `OK (DOI ativo; landing page retornou 404 na <Fonte>)`; senão, `QUEBRADO (404 Not Found)`.
   * **Outros códigos HTTP:** Retorna `ERRO HTTP (<status_code>)`.
4. **Exceções de rede em `testar_url`:**
   * `TooManyRedirects` $\rightarrow$ `ERRO DE REDIRECIONAMENTO (loop HTTP)`
   * `Timeout` $\rightarrow$ aciona `_avaliar_doi_contingencia` com `contexto_sucesso="validado; portal lento"` ou `situacao_sem_api="TIMEOUT (demorou demais para responder)"`
   * `SSLError` $\rightarrow$ `ERRO DE CERTIFICADO SSL`
   * `ConnectionError` $\rightarrow$ `ERRO DE CONEXÃO / DOMÍNIO INEXISTENTE`
   * `(requests.RequestException, OSError, ValueError)` $\rightarrow$ `ERRO DE REDE (<NomeDaClasseExcecao>)`

### 3.4. Validação Cruzada de DOIs (`verificar_doi_apis`)

Quando há um DOI válido extraído por `extrair_doi_puro(doi_puro)`, `verificar_doi_apis` codifica o identificador (`urllib.parse.quote(doi_limpo, safe="")`) e consulta via `http.head(..., timeout=timeout_api)` na ordem:

1. `https://api.crossref.org/works/{doi_codificado}` $\rightarrow$ retorna `"Crossref"` em `status_code == 200`.
2. `https://api.openalex.org/works/https://doi.org/{doi_codificado}` $\rightarrow$ retorna `"OpenAlex"` em `status_code == 200`.

Se nenhuma das fontes retornar `200` (ou em falha de requisição), retorna `None`.

## 4. Métricas, Códigos de Retorno e Relatório Markdown

### 4.1. Relatório `logs/relatorio_links.md` (`gerar_relatorio_markdown`)

Salvo atomicamente via `salvar_texto_atomico` (quando `dry_run=False`), contendo timestamp em UTC, arquivos auditados, status geral, tabela de resumo quantitativo e a seção **2. Registros com Pendências de Acesso** para registros cuja `situacao` não começa com `"OK"`. Na tabela de pendências, registros com `status_triagem == "Aprovado"` recebem prioridade `0` (topo) e os demais prioridade `1`, ordenados em seguida por `id_ref`.

### 4.2. Métricas e `CodigoRetorno` em `executar(...)`

* **Arquivo inexistente ou erro de leitura:** Registra erro (`CodigoRetorno.ERRO` / `1`) e retorna imediatamente.
* **Lista de registros vazia:** Registra alerta (`CodigoRetorno.ALERTA_NAO_BLOQUEANTE` / `2`), zera `links_analisados`, `links_validos` e `links_com_pendencia` e retorna.
* **Execução concluída:** Registra em `resultado.metricas` as chaves `links_analisados`, `links_validos`, `links_com_pendencia`, `registros_sem_link`, `links_quebrados_404`, `aprovados_com_pendencia_link` e `timeouts_globais`.
  * Se `timeouts_globais > 0` ou `total_problemas > 0`, registra alerta(s) e define `codigo_retorno = CodigoRetorno.ALERTA_NAO_BLOQUEANTE` (`2`).
  * Caso contrário, mantém `CodigoRetorno.SUCESSO` (`0`). Em `dry_run=True`, o relatório não é gravado nem registrado em `artefatos_gerados`.

## 5. Interface de Linha de Comando (CLI)

| Flag | Tipo | Padrão | Descrição |
| :--- | :--- | :--- | :--- |
| `--arquivo` | `str` | `None` | Caminho alternativo para o CSV da Família `01` (se omitido, usa a ordem de prioridade da seção 2.1). |
| `--apenas-aprovados` | `bool` (`action="store_true"`) | `False` | Filtra apenas registros com `status_triagem == "Aprovado"` em `02_triagem_decisao.csv`. |
| `--dry-run` | `bool` (`action="store_true"`) | `False` | Executa a verificação sem gravar `logs/relatorio_links.md`. |
| `--json` | `bool` (`action="store_true"`) | `False` | Emite o resultado estruturado via `executar_cli_etapa`. |

```bash
# Audita o dataset mais recente/completo disponível da Família 01
python scripts/verificar_links.py

# Audita apenas os estudos aprovados na triagem
python scripts/verificar_links.py --apenas-aprovados

# Audita um arquivo específico em modo dry-run com saída JSON
python scripts/verificar_links.py --arquivo dados/01_identificacao_unica.csv --dry-run --json
```