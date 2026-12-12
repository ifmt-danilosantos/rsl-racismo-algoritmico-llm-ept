# Utilitários do Pipeline RSL (Protocolo PRISMA)

Este diretório reúne os módulos auxiliares responsáveis pela **coleta**, **importação**, **consolidação**, **otimização de requisições** e **auditoria metodológica** da etapa de identificação de registros em Revisões Sistemáticas da Literatura (RSL).

Todos os scripts operam de forma integrada com o esquema tabular definido em `datapackage.json` e alimentam ou auditam a base primária `dados/01_identificacao_bruta.csv`.

---

## Visão Geral dos Módulos

| Arquivo | Tipo | Responsabilidade Principal |
| :--- | :--- | :--- |
| `buscar_apis_abertas.py` | CLI | Realiza buscas bibliográficas paginadas (via cursor) nas APIs REST do **OpenAlex** e da **Crossref**, reconstruindo resumos e deduplicando registros por DOI/título. |
| `importar_bibliografia.py` | CLI | Importa arquivos exportados manualmente nos formatos **BibTeX (`.bib`)** e **RIS (`.ris`)**, padronizando DOIs e anexando registros únicos à base bruta. |
| `mesclar_planilhas_busca.py` | CLI | Consolida planilhas **`.csv`**, **`.xlsx`** ou **`.xls`** com detecção heurística automática de cabeçalhos em português e inglês. |
| `gerar_relatorio_busca.py` | CLI | Audita `01_identificacao_bruta.csv` (cruzando opcionalmente com `02_triagem_decisao.csv`) e gera o relatório Markdown `report/resumo_estrategia_busca.md`. |
| `cache_negativo.py` | Biblioteca | Módulo interno utilizado por scripts de enriquecimento para armazenar hashes SHA-256 de consultas sem retorno, evitando requisições redundantes às APIs. |

---

## Guia de Uso (Linha de Comando)

> **Nota:** Execute os comandos a partir da raiz do repositório para manter a resolução relativa dos diretórios `dados/`, `logs/` e `report/`.

### 1. Busca Automatizada em APIs Abertas (`buscar_apis_abertas.py`)

Consulta OpenAlex e/ou Crossref dentro de um recorte temporal e grava os metadados higienizados em `dados/01_identificacao_bruta.csv` e no log `logs/historico_buscas_prisma.json`.

* **Variável de ambiente opcional:** `EMAIL_CONTATO` (incluída no cabeçalho `User-Agent` para acesso ao *Polite Pool* das APIs, garantindo maior estabilidade e limite de taxa).

```bash
# Busca em ambas as bases restringindo a título e resumo (padrão)
python utilitarios/buscar_apis_abertas.py \
  --string '("machine learning" AND "agriculture")' \
  --fonte ambas \
  --ano-inicio 2020 \
  --ano-fim 2026

# Simulação (dry-run) com limite de 100 registros no OpenAlex
python utilitarios/buscar_apis_abertas.py \
  --string '"precision farming"' \
  --fonte openalex \
  --limite 100 \
  --dry-run
```

**Principais argumentos:**
* `--string` *(obrigatório)*: Expressão ou termos booleanos de busca.
* `--fonte`: `openalex`, `crossref` ou `ambas` (padrão: `ambas`).
* `--ano-inicio` / `--ano-fim`: Limites do intervalo de publicação (padrão: `2016` a `2026`).
* `--limite`: Limite máximo de registros coletados por API (omita para coleta exaustiva).
* `--busca-ampla`: No OpenAlex, expande a busca para texto completo/metadados além de título e resumo.
* `--dry-run`: Executa a consulta e exibe estatísticas sem alterar arquivos em disco.

---

### 2. Importação de Arquivos `.bib` e `.ris` (`importar_bibliografia.py`)

Processa exportações obtidas de portais como **Portal de Periódicos CAPES**, **SciELO**, **BDTD**, **Zotero** ou **Mendeley**, detectando automaticamente a codificação (`utf-8-sig`, `utf-8`, `latin-1`, `cp1252`).

```bash
python utilitarios/importar_bibliografia.py \
  --arquivo entradas/exportacao_scielo.ris \
  --base "SciELO" \
  --string '("agricultura digital" AND "aprendizado de maquina")'
```

**Principais argumentos:**
* `--arquivo` *(obrigatório)*: Caminho para o arquivo `.bib` ou `.ris`.
* `--base` *(obrigatório)*: Nome padronizado da base de origem.
* `--string` *(obrigatório)*: String booleana exata utilizada na pesquisa.
* `--permitir-duplicatas`: Desativa o filtro de deduplicação por DOI/título.
* `--dry-run`: Simula a leitura e exibe o balanço sem gravar no CSV.

---

### 3. Mesclagem de Planilhas Heterogêneas (`mesclar_planilhas_busca.py`)

Integra planilhas exportadas de repositórios como **Scopus**, **Web of Science**, **Oasisbr** ou **Google Scholar (Publish or Perish)**, mapeando automaticamente sinônimos de colunas (ex.: `Title`, `Document Title`, `Título`, `Authors`, `Autores`, `Source title`).

```bash
# Detecção automática de colunas
python utilitarios/mesclar_planilhas_busca.py \
  --arquivo entradas/resultados_scopus.csv \
  --base "Scopus" \
  --string '("precision agriculture" AND "deep learning")'

# Sobrescrevendo manualmente o nome de uma coluna específica
python utilitarios/mesclar_planilhas_busca.py \
  --arquivo entradas/planilha_customizada.xlsx \
  --base "BDTD" \
  --string '"sensoriamento remoto"' \
  --col-titulo "Titulo_Tese" \
  --col-ano "Ano_Defesa"
```

**Principais argumentos:**
* `--arquivo` *(obrigatório)*: Caminho para `.csv`, `.xlsx` ou `.xls`.
* `--base` *(obrigatório)*: Nome da base científica.
* `--string` *(obrigatório)*: String de busca aplicada.
* `--col-titulo`, `--col-autores`, `--col-ano`, `--col-veiculo`, `--col-doi`, `--col-url`: Permitem forçar o mapeamento exato de colunas caso o cabeçalho não seja reconhecido automaticamente.
* `--permitir-duplicatas`: Permite anexar registros com títulos já existentes.

---

### 4. Relatório Consolidado da Estratégia de Busca (`gerar_relatorio_busca.py`)

Gera tabelas metodológicas prontas para redação científica e preenchimento do fluxograma **PRISMA 2020** em `report/resumo_estrategia_busca.md`, incluindo distribuição por base, strings aplicadas, registros sem ano (`XXXX`) ou sem DOI (`N/A`) e taxa de aprovação na triagem (quando `02_triagem_decisao.csv` estiver presente).

```bash
python utilitarios/gerar_relatorio_busca.py
```

---

### 5. Cache Negativo de Consultas (`cache_negativo.py`)

Módulo programático importado pelos scripts de enriquecimento de metadados. Mantém o arquivo `logs/.cache_consultas_sem_retorno.json` com escrita atômica e suporte a expiração por tempo (*TTL*):

```python
from utilitarios.cache_negativo import CacheNegativo, gerar_assinatura_registro

cache = CacheNegativo(etapa="enriquecimento_metadados", ttl_dias=30)
assinatura = gerar_assinatura_registro({"titulo": titulo, "doi": doi})

if not cache.deve_pular(id_ref, assinatura):
    # Executa consulta à API externa...
    cache.registrar_falha(id_ref, assinatura, motivo="sem_retorno_api")

cache.salvar()
```