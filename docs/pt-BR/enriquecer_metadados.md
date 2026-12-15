# Documentação Técnica: `enriquecer_metadados.py`

## 1. Visão Geral

O script `enriquecer_metadados.py` é uma etapa executável do pipeline da Revisão Sistemática da Literatura (protocolo PRISMA), focada na Família 01. Sua função principal é preencher metadados bibliográficos ausentes ou insuficientes — especificamente `veiculo_publicacao`, `doi_ou_url` e `ano` — por meio de consultas em cascata a bases acadêmicas abertas, aplicando validação cruzada rigorosa para evitar colisões.

* **Finalidade principal:** Completar lacunas de metadados de identificação bibliográfica de forma automatizada, incremental e auditável, reduzindo o trabalho manual sem comprometer a precisão dos registros.
* **Contexto do projeto:** Integra o repositório `scripts/` da RSL (`rsl-racismo-algoritmico-llm-ept`), atuando em conjunto com os módulos de infraestrutura em `base/` (`EtapaPipeline`, `ResultadoEtapa`, `CodigoRetorno`, `ConfigGlobal`, `ClienteHTTPResiliente`, `CacheNegativo`, `obter_logger`, `resolver_recurso_datapackage`, `obter_esquema_datapackage`, `salvar_csv_atomico`, `salvar_texto_atomico` e utilitários de normalização/matching).
* **Linguagem / Ambiente:** Python (execução via CLI com suporte a `--dry-run`, `--json`, `--entrada`, `--forcar-reconsulta` e `--sem-backup`, além de invocação programática via `executar(config, dry_run, ...)`).

## 2. Pré-requisitos e Dependências

* **Versão do Python:** Python 3.x (com tipagem moderna via `from __future__ import annotations`).
* **Bibliotecas externas:** `pandas` e `requests`, além da biblioteca padrão (`argparse`, `dataclasses`, `datetime`, `difflib`, `json`, `logging`, `os`, `pathlib`, `re`, `sys`, `urllib.parse`) e do pacote interno `base`.
* **Variáveis de ambiente / Configurações:**
  * `dados/00_config_global.csv` (`ConfigGlobal` / `CONFIG`): governa parâmetros como `ENRIQUECER_LIMIAR_SIMILARIDADE`, `ENRIQUECER_LIMIAR_SEM_AUTOR`, `ENRIQUECER_TOLERANCIA_ANOS`, `ENRIQUECER_TIMEOUT_HTTP`, `ENRIQUECER_MAX_RESULTADOS`, `EMAIL_CONTATO` e `CORE_API_KEY`.
  * `EMAIL_CONTATO` (opcional): e-mail incluído no `User-Agent` e no parâmetro `mailto` para acesso ao *polite pool* da OpenAlex e da Crossref.
  * `CORE_API_KEY` (opcional): token Bearer para habilitar consultas à API v3 do CORE (`https://api.core.ac.uk/v3/search/works`).
  * `datapackage.json`: utilizado para resolver caminhos de recursos e obter o esquema de colunas de `01_identificacao_bruta_enriquecido`.

## 3. Entradas e Saídas

### 3.1. Entradas

* **Arquivos de dados e controle:**
  * Entrada principal: `dados/01_identificacao_unica.csv` quando existente, com fallback para `dados/01_identificacao_bruta.csv` (ou caminho alternativo informado em `--entrada`).
  * Base enriquecida anterior (opcional): `dados/01_identificacao_bruta_enriquecido.csv`, para reaproveitar enriquecimentos prévios antes de consultar APIs.
  * Base de triagem (opcional): `dados/02_triagem_decisao.csv`, usada para mapear `status_triagem` por `id_ref` no relatório.
  * Lista de bloqueio (opcional): `protocolo/blacklist_enriquecimento.json`, contendo `ids_bloqueados` a serem ignorados.
  * Cache negativo persistente: gerenciado pela classe `CacheNegativo` por assinatura SHA-256 do registro.
* **Campos/Colunas esperadas:** `id_ref`, `titulo`, `autores`, `veiculo_publicacao`, `doi_ou_url`, `ano` (e demais colunas definidas no esquema de `01_identificacao_bruta_enriquecido`).

### 3.2. Saídas

* **Destino dos dados enriquecidos:** `dados/01_identificacao_bruta_enriquecido.csv`, salvo de forma atômica via `salvar_csv_atomico` (com salvamento periódico a cada `BATCH_SALVAMENTO_ENRIQUECIMENTO` registros consultados; omitido em `--dry-run`).
* **Relatório de auditoria:** `logs/relatorio_enriquecimento.md`, salvo via `salvar_texto_atomico`, contendo resumo da rodada, tabela de registros enriquecidos automaticamente e tabela de registros não determinados com link de busca rápida no Google Scholar (omitido em `--dry-run`).
* **Log da execução:** registrado pelo logger unificado (`obter_logger("enriquecer_metadados", familia="01")`), incluindo `logs/pipeline.log` e saída JSON quando `--json` é utilizado.

## 4. Regras de Enriquecimento e Funcionamento

1. **Identificação de lacunas e preservação:**
   * A base é carregada por `carregar_base_enriquecimento`, herdando valores válidos já existentes em `01_identificacao_bruta_enriquecido.csv` para `veiculo_publicacao`, `doi_ou_url`, `ano` e `resumo` quando ausentes ou inválidos na base de entrada.
   * Um registro é candidato à consulta quando pelo menos um dos campos `veiculo_publicacao` (avaliado por `_eh_veiculo_valido`), `doi_ou_url` ou `ano` (avaliados por `_eh_valor_valido`) está faltando ou insuficiente.
   * Registros presentes na blacklist, com `"codificação corrompida"` no título, com título de tamanho `< 10` caracteres ou válidos no cache negativo (salvo com `--forcar-reconsulta`) são ignorados.
2. **Ordem da cascata de consultas (`consultar_apis_cascata`):**
   * **1. Crossref por DOI (`consultar_por_doi`):** executada quando `doi_ou_url` contém um DOI extraível via `extrair_doi_puro`.
   * **2. OpenAlex (`consultar_openalex`):** busca por `titulo + sobrenome_autor`, depois apenas `titulo` e, se houver subtítulo separável por `:`, `-` ou `–` (com título principal `>= 20` caracteres), por `titulo_curto`.
   * **3. Crossref por título/autor (`consultar_crossref`):** tenta `query.title` com `query.author`, sem autor e com `titulo_curto`.
   * **4. Semantic Scholar (`consultar_semantic_scholar`):** consulta `graph/v1/paper/search` para anais, DOI, `openAccessPdf` ou URL.
   * **5. CORE (`consultar_core`):** consulta `v3/search/works` quando `CORE_API_KEY` está definida, buscando por título e autor e, em seguida, apenas por título.
   * A cascata interrompe consultas adicionais assim que as lacunas solicitadas deixam de faltar após `mesclar_match`.
3. **Validação cruzada e critérios de aceite (`calcular_similaridade` e `validar_match_bibliografico`):**
   * Exige título retornado não vazio e correspondência exata dos marcadores seriados (`extrair_marcadores_seriados`: partes, volumes, edições e anos).
   * Verifica diferença entre anos normalizados dentro da `tolerancia_anos` (padrão `1`).
   * Quando há sobrenomes em ambos os lados (`extrair_sobrenomes`), exige interseção não vazia e aplica `limiar_similaridade` (padrão `0.80`); sem cruzamento de autores, exige `max(limiar_similaridade, limiar_sem_autor)` (padrão `0.92`).
   * A similaridade combina `SequenceMatcher` sobre o texto normalizado com contenção lexical (`>= 0.85` em títulos com `>= 4` palavras de mais de 2 letras e mesmos marcadores seriados).

## 5. Como Executar

```bash
python scripts/enriquecer_metadados.py
```

* **Argumentos / Flags:**
  * `--entrada <caminho>`: define um arquivo CSV de entrada alternativo.
  * `--forcar-reconsulta`: ignora o cache negativo prévio e reconsulta registros incompletos.
  * `--sem-backup`: evita a criação de cópia de segurança (`.bak`) ao salvar o CSV enriquecido.
  * `--dry-run`: executa o fluxo em memória sem gravar CSV, cache negativo ou relatório Markdown.
  * `--json`: emite o resultado estruturado da etapa em formato JSON via `executar_cli_etapa`.
* **Exemplo de execução e resultado esperado:**
  * Ao rodar `python scripts/enriquecer_metadados.py --dry-run`, o script simula a consulta dos registros incompletos sem alterar arquivos em disco e retorna um `ResultadoEtapa` com métricas (`registros_totais`, `registros_consultados`, `registros_enriquecidos`, `registros_pendentes_manual`, `ignorados_cache_negativo`, `ignorados_blacklist`).
  * Quando existem registros que permanecem com metadados incompletos após a cascata, o status retornado é `CodigoRetorno.ALERTA_NAO_BLOQUEANTE` (código `2`) com alerta apontando para `logs/relatorio_enriquecimento.md`.

## 6. Estrutura do Código e Principais Funções

* **`ParametrosEnriquecimento`:** dataclass imutável que centraliza limiares de similaridade, tolerância de anos, timeout, limite de resultados, `email_contato` e `core_api_key`, com o método de classe `a_partir_config(config)`.
* **Funções de validação e normalização:** `_eh_valor_valido`, `_eh_veiculo_valido`, `carregar_config_execucao`, `normalizar`, `_norm_basico`, `extrair_marcadores_seriados`, `extrair_primeiro_sobrenome`, `extrair_titulo_principal`, `limpar_celula_md`, `carregar_blacklist`, `carregar_mapa_triagem`, `calcular_similaridade` e `validar_match_bibliografico`.
* **Funções de consulta e fusão:** `consultar_por_doi`, `consultar_openalex`, `consultar_crossref`, `consultar_semantic_scholar`, `consultar_core`, `mesclar_match` e `consultar_apis_cascata`.
* **Persistência, relatório e orquestração da etapa:** `carregar_base_enriquecimento`, `gerar_relatorio_enriquecimento`, `executar(...)` e `main()`.

## 7. Logs, Erros e Observabilidade

* **Níveis e formato de log:** Utiliza `obter_logger("enriquecer_metadados", familia="01")` e `registrar_separador_etapa`, registrando mensagens em `logs/pipeline.log` e console (ou modo JSON quando `--json` está ativo).
* **Cenários de erro comuns e tratamento:**
  * Ausência do arquivo de entrada ou falha ao carregá-lo registra erro em `ResultadoEtapa` via `resultado.registrar_erro(...)` e encerra a etapa sem gravar saídas.
  * Falhas de rede (`requests.RequestException`) durante consultas às APIs são capturadas com registro em `debug` e `ClienteHTTPResiliente` aplica controle de vazão, *backoff* e penalização adaptativa por host.
  * Registros sem novos metadados são registrados no `CacheNegativo` (fora do `dry_run`) com motivo `"sem_novos_metadados"`, enquanto alterações bem-sucedidas limpam a entrada do cache negativo.
  * O bloco `finally` garante `cache_neg.salvar()` quando `dry_run=False`.

## 8. Histórico de Alterações

| Versão | Data | Autor | Descrição |
| :--- | :--- | :--- | :--- |
| `0.1` | `2026-12-14` | Assistente | Documentação técnica inicial gerada a partir de `enriquecer_metadados.py` e do contexto do projeto. |