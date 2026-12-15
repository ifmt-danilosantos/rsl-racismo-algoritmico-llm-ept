# Documentação Técnica — `analisar_identificacao.py`

**Módulo:** `scripts/exec/fam01/analisar_identificacao.py`  
**Família:** Família 01 — Identificação e Qualidade de Metadados  
**Classe Principal:** `AnalisadorIdentificacao` (herda de `EtapaPipeline` em `scripts/exec/base/etapa_pipeline.py`)  
**Objetivo:** Executar a auditoria de identificação, completude, qualidade de metadados, estrutura bibliométrica e perfil temático inicial do corpus após a etapa de deduplicação/limpeza, gerando tabelas analíticas, relatórios em Markdown, gráficos em PNG e o manifesto de pacote de dados (`datapackage.json`).

---

## 1. Visão Geral e Posicionamento no Pipeline

O módulo `analisar_identificacao.py` opera como uma etapa analítica da **Família 01**, consumindo datasets processados (prioritariamente `corpus_deduplicado` e/ou `corpus_limpo` e registros de log de deduplicação, conforme configurado em `ConfigGlobal`) e produzindo artefatos tabulares, textuais e visuais estruturados.

Ele segue o ciclo de vida padrão de `EtapaPipeline`:
1. **`__init__(self, config: ConfigGlobal, logger: logging.Logger | None = None)`**: Inicializa diretórios de entrada/saída, configurações, o `GerenciadorArquivos` (utilitários de `base/`) e registra as definições de gráficos disponíveis.
2. **`executar(self) -> ResultadoEtapa`**: Carrega os datasets de entrada, executa a bateria de análises e gerações de gráficos, grava os artefatos no diretório de saída da etapa, atualiza `datapackage.json` e retorna um `ResultadoEtapa` com status, contagens e caminhos gerados.

---

## 2. Principais Blocos de Análise e Regras de Negócio

Abaixo estão documentados os principais métodos e comportamentos implementados em `AnalisadorIdentificacao`:

### 2.1. Resolução de Colunas e Normalização de Dados
O módulo utiliza resolução flexível de colunas (como `detectar_coluna` e helpers internos) para lidar com variações de nomenclatura entre bases (ex.: Scopus, Web of Science, PubMed, OpenAlex) e normalizações anteriores do pipeline:
- **Identificadores e links:** `doi`, `doi_ou_url`, `url`, `eid`, `pmid`, `ut`, `openalex_id`.
- **Conteúdo e autoria:** `titulo`, `autores`, `ano`, `periodico`, `veiculo_publicacao`, `tipo_documento`, `idioma`, `resumo`, `palavras_chave`, `base_origem` / `fonte` / `database`.
- **Valores ausentes e sentinela:** Trata `NaN`, strings vazias e valores sentinela definidos em `SENTINELAS_NULAS` (ex.: `""`, `"nan"`, `"none"`, `"null"`, `"n/a"`, `"na"`, `"desconhecido"`, `"unknown"`, etc.) de forma consistente ao avaliar completude e qualidade.

### 2.2. Completude de Campos (`calcular_completude`)
Avalia a presença e o preenchimento válido de um conjunto de **12 campos candidatos** definidos na tupla `campos_candidatos`:
1. `doi`
2. `doi_ou_url`
3. `titulo`
4. `autores`
5. `ano`
6. `periodico`
7. `veiculo_publicacao`
8. `tipo_documento`
9. `idioma`
10. `resumo`
11. `palavras_chave`
12. `url`

Para cada campo presente no DataFrame analisado, calcula:
- Quantidade e percentual de registros preenchidos (`preenchidos`, `pct_preenchido`).
- Quantidade e percentual de registros ausentes ou sentinela (`ausentes`, `pct_ausente`).
- Quando aplicável, estratificações por base de origem ou ano de publicação.

### 2.3. Diagnóstico de Veículo Genérico e Qualidade de Metadados
Audita a especificidade do veículo de publicação/periódico e a consistência dos campos bibliográficos:
- Identifica veículos genéricos ou placeholders combinando `VEICULOS_GENERICOS`, `SENTINELAS_NULAS` e um conjunto literal de 21 termos/bases genéricas (como `"proceedings"`, `"conference"`, `"book"`, `"unknown"`, `"unspecified"`, `"various"`, entre outros termos normalizados).
- Verifica problemas comuns de qualidade, como:
  - Presença/formato de DOI (ex.: prefixo `10.` e ausência de ruído de URL quando esperado campo puro `doi`).
  - Registros sem título, sem ano ou com ano fora de faixa plausível.
  - Registros com veículo genérico ou periódico ausente.
  - Sobreposição e consistência entre `periodico` e `veiculo_publicacao`.

### 2.4. Fluxo PRISMA e Auditoria de Deduplicação
Consolida contagens do fluxo de identificação/triagem a partir dos datasets carregados e dos registros de log de deduplicação (quando disponíveis no diretório de entrada ou configuração):
- Quantifica registros brutos/iniciais, removidos por duplicidade (exatas, por DOI, por título/ano ou similaridade, conforme registrado no log), registros mantidos e registros finais no corpus analisado.
- Produz tabelas e diagramas/gráficos de apoio ao fluxo PRISMA e à auditoria da deduplicação.

### 2.5. Idioma dos Títulos e Resumos
Para a estimativa de idioma dos títulos, o módulo delega a inferência principal a `detectar_idioma_predominante` (utilitário compartilhado em `base/`), agregando as contagens e proporções de idiomas identificados no corpus (e permitindo cruzamento com o campo `idioma` quando presente).

### 2.6. Produção Anual, Autoria, Fontes/Bases e Palavras-Chave
Gera estatísticas descritivas e rankings para caracterizar o corpus:
- **Série temporal (`ano`):** Volume anual de publicações, acumulado e taxas/variações ao longo do período coberto.
- **Fontes e bases de origem:** Distribuição de registros por base/fonte e por veículos/periódicos mais frequentes.
- **Autoria:** Distribuição de quantidade de autores por documento, frequência de autores e indicadores de concentração/produtividade.
- **Palavras-chave e termos:** Extração e ranqueamento dos termos mais frequentes (ex.: via `extrair_top_palavras_chave` e rotinas de normalização de separadores como `;`, `,`, `|`).

---

## 3. Artefatos Gerados e `datapackage.json`

Durante a execução de `executar()`, os resultados são salvos no diretório de saída da etapa em formatos padronizados pelo `GerenciadorArquivos` (escrita atômica):
- **Tabelas:** Arquivos `.csv` (e/ou `.parquet` conforme configuração/helper) contendo métricas de completude, diagnósticos de qualidade, séries temporais, rankings de veículos/autores/palavras-chave e contagens PRISMA.
- **Relatórios:** Resumo executivo em Markdown (`.md`) consolidando os principais achados e alertas de qualidade dos metadados.
- **Gráficos:** Conjuntos de visualizações em `.png` (cerca de 22 gráficos cobrindo PRISMA, completude, qualidade de metadados, evolução anual, bases/veículos, autoria e palavras-chave).
- **Manifesto:** Atualização/geração de `datapackage.json` descrevendo os recursos gerados no diretório da etapa para rastreabilidade e consumo pelas etapas subsequentes.

---

## 4. Integração, Configuração e Observações Operacionais

- **Configuração (`ConfigGlobal`):** Controla caminhos de entrada/saída, nomes/caminhos de arquivos esperados, parâmetros gráficos e flags de execução.
- **Desempenho e memória:** Como `executar()` processa cerca de 20 análises e 22 gráficos em sequência em memória sobre os DataFrames carregados, corpora muito grandes podem exigir atenção a tempo de execução e pico de memória.
- **Reutilização no repositório:** Algumas funções auxiliares de detecção de coluna, extração de palavras-chave e auditoria de deduplicação possuem correspondentes em outros módulos/scripts do projeto; manter a consistência entre essas funções facilita futuras refatorações e testes unitários.