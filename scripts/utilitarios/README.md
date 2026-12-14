# Utilitários do Pipeline RSL (Protocolo PRISMA)

Este diretório reúne os módulos auxiliares responsáveis pela **coleta**, **importação**, **consolidação** e **auditoria metodológica** da etapa de identificação de registros em Revisões Sistemáticas da Literatura (RSL).

Os scripts operam sobre a base primária `dados/01_identificacao_bruta.csv` (resolvendo o recurso `01_identificacao_bruta` via `datapackage.json` quando aplicável), registram logs de execução em `logs/historico_buscas_prisma.json` (nos módulos de API e `.bib`/`.ris`) e geram o resumo em `report/resumo_estrategia_busca.md`.

---

## Visão Geral dos Módulos

| Arquivo | Tipo | Responsabilidade Principal |
| :--- | :--- | :--- |
| `buscar_apis_abertas.py` | CLI | Realiza buscas bibliográficas paginadas (via cursor) nas APIs REST do **OpenAlex** e da **Crossref**, reconstruindo resumos e deduplicando registros por DOI ou título. |
| `importar_bibliografia.py` | CLI | Importa arquivos exportados manualmente nos formatos **BibTeX (`.bib`)** e **RIS (`.ris`)**, padronizando DOIs/URLs, deduplicando por DOI ou título e registrando log PRISMA. |
| `mesclar_planilhas_busca.py` | CLI | Consolida planilhas **`.csv`**, **`.xlsx`** ou **`.xls`** com detecção automática de colunas em português/inglês (com sobrescrita manual via CLI) e deduplicação por título. |
| `gerar_relatorio_busca.py` | CLI | Audita `01_identificacao_bruta.csv` (cruzando opcionalmente com `02_triagem_decisao.csv`) e gera o relatório Markdown `report/resumo_estrategia_busca.md`. |

---

## Guia de Uso (Linha de Comando)

> **Nota:** Execute os comandos a partir da raiz do repositório para manter a resolução dos caminhos relativos (`dados/`, `logs/`, `report/` e `datapackage.json`).

### 1. Busca Automatizada em APIs Abertas (`buscar_apis_abertas.py`)

Consulta OpenAlex e/ou Crossref dentro de um recorte temporal e grava os metadados higienizados em `dados/01_identificacao_bruta.csv` e no histórico `logs/historico_buscas_prisma.json`.

* **Variável de ambiente opcional:** `EMAIL_CONTATO` (adicionada ao `User-Agent` como `mailto:...` para acesso ao *Polite Pool* das APIs).

```bash
# Busca em ambas as bases restringindo a título e resumo (padrão)
python scripts/utilitarios/buscar_apis_abertas.py \
  --string '("machine learning" AND "agriculture")' \
  --fonte ambas \
  --ano-inicio 2020 \
  --ano-fim 2026

# Simulação (dry-run) com limite de 100 registros no OpenAlex
python scripts/utilitarios/buscar_apis_abertas.py \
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
* `--busca-ampla`: No OpenAlex, expande a busca em vez de restringir a título e resumo.  
* `--dry-run`: Executa a consulta e exibe estatísticas sem alterar arquivos em disco.

### **2\. Importação de Arquivos `.bib` e `.ris` (`importar_bibliografia.py`)**

Processa exportações de bases e gerenciadores (como Portal de Periódicos CAPES, SciELO, BDTD, Zotero e Mendeley), testando as codificações `utf-8-sig`, `utf-8`, `latin-1` e `cp1252`.

Bash

```
python scripts/utilitarios/importar_bibliografia.py \
  --arquivo entradas/exportacao_scielo.ris \
  --base "SciELO" \
  --string '("agricultura digital" AND "aprendizado de maquina")'
```

**Principais argumentos:**

* `--arquivo` *(obrigatório)*: Caminho para o arquivo `.bib` ou `.ris`.  
* `--base` *(obrigatório)*: Nome padronizado da base de origem.  
* `--string` *(obrigatório)*: String booleana exata utilizada na pesquisa.  
* `--permitir-duplicatas`: Permite importar registros mesmo que o DOI ou título já exista na base bruta.  
* `--dry-run`: Simula a importação sem alterar CSV ou log.

### **3\. Mesclagem de Planilhas Heterogêneas (`mesclar_planilhas_busca.py`)**

Integra planilhas `.csv`, `.xlsx` ou `.xls` com mapeamento automático de colunas em português e inglês (como título, autores, ano, veículo, DOI e URL) e sobrescrita opcional por flag.

Bash

```
# Detecção automática de colunas
python scripts/utilitarios/mesclar_planilhas_busca.py \
  --arquivo entradas/resultados_scopus.csv \
  --base "Scopus" \
  --string '("precision agriculture" AND "deep learning")'

# Sobrescrevendo manualmente colunas específicas
python scripts/utilitarios/mesclar_planilhas_busca.py \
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
* `--col-titulo`, `--col-autores`, `--col-ano`, `--col-veiculo`, `--col-doi`, `--col-url`: Sobrescrevem o mapeamento automático de colunas (apenas `--col-titulo` é obrigatório caso não seja detectado automaticamente).  
* `--permitir-duplicatas`: Permite anexar registros mesmo que o título normalizado já exista.

### **4\. Relatório Consolidado da Estratégia de Busca (`gerar_relatorio_busca.py`)**

Gera `report/resumo_estrategia_busca.md` com totais por base e por base/string, contagem de registros sem ano (`""`, `"XXXX"`, `"N/A"`, `"s.d."`) ou sem DOI/URL (`""`, `"N/A"`) e, quando `dados/02_triagem_decisao.csv` existir com `id_ref` e `status_triagem`, breakdown por status (`Aprovado`, `Duplicado`, `Excluído`, `Pendente`).

Bash

```
python scripts/utilitarios/gerar_relatorio_busca.py
```

