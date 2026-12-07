# Utilitário de Busca em APIs Abertas (`buscar_apis_abertas.py`)

**Localização:** `scripts/utilitarios/buscar_apis_abertas.py`

**Destino dos Dados:** `dados/01_identificacao_bruta.csv`

## 1. Finalidade

O script `buscar_apis_abertas.py` executa consultas bibliográficas diretamente via linha de comando nas APIs abertas do OpenAlex e da Crossref, aplicando recorte temporal e anexando os registros recuperados no esquema padrão da tabela `dados/01_identificacao_bruta.csv`.

Ele acelera a fase de identificação da Revisão Sistemática da Literatura (RSL) ao automatizar a coleta em bases abertas de cobertura internacional, garantindo a rastreabilidade da string de busca (`string_busca`), a continuidade da numeração sequencial (`REFxxx`) e a prevenção de duplicatas já na entrada.

## 2. Fontes Consultadas e Mapeamento de Campos

O utilitário normaliza os metadados retornados pelos endpoints JSON de cada API ([https://api.openalex.org/works](https://api.openalex.org/works) e [https://api.crossref.org/works](https://api.crossref.org/works)) para o layout unificado da família 01 (dados brutos e derivados durante o processamento):

| Coluna Destino (01_identificacao_bruta.csv) | Origem OpenAlex API | Origem Crossref API | Regra de Fallback / Padronização
| :--- | :---: | --- | --- |
| `id_ref` | Gerado automaticamente | Gerado automaticamente | Continua a sequência a partir do maior `REFxxx` existente (ex.: `REF042`). |
| `base_busca` | *OpenAlex API* | *Crossref API* | Identifica automaticamente qual API retornou o registro. |
| `string_busca` | Parâmetro CLI `--string` | Parâmetro CLI `--string` | Termos ou expressão exata utilizada na consulta. |
| `titulo` | `title` ou `display_name` | `title[0]` | Registros sem título são descartados. Tags HTML e quebras de linha são removidas. |
| `autores` | `authorships[].author.display_name` | `author[].given + family` | Múltiplos autores são unidos por ;  (ponto e vírgula). Padrão: N/A. |
| `ano` | `publication_year` | "`published-print`, `published-online` ou `issued`" | Ano com 4 dígitos. Padrão quando ausente: `XXXX` |
| `veiculo_publicacao` | `primary_location.source.display_name`  | `container-title[0]` | Padrão quando ausente: N/A. |
| `doi_ou_url` | `doi` (prioritário) ou `landing_page_url` | [https://doi.org/](https://doi.org/){DOI} ou URL | Prioriza o link canônico do DOI quando disponível. Padrão: N/A|


## 3. Parâmetros de Linha de Comando (CLI)

| Argumento | Obrigatório | Valores / Padrão | Descrição
| :--- | --- | --- | --- |
|`--string` | Sim | Texto | Termos ou expressão booleana da consulta bibliográfica.|
|`--fonte` | Não | *openalex*, *crossref* ou ambas (padrão: ambas) | Define em quais APIs abertas a consulta será executada.|
|`--ano-inicio` | Não | Inteiro (padrão: 2016) | Ano inicial (inclusive) do recorte temporal da busca.|
|`--ano-fim` | Não | Inteiro (padrão: 2026) | Ano final (inclusive) do recorte temporal da busca.|
|`--limite` | Não | "Inteiro, até 200 (padrão: 50)" | Número máximo de registros solicitados por API em cada execução.|

## 4. Exemplos de Uso

Busca simultânea no *OpenAlex* e na *Crossref* (com recorte temporal padrão)

```
python scripts/utilitarios/buscar_apis_abertas.py \
  --string '"algorithmic racism" AND "vocational education"'
```

Busca exclusiva no *OpenAlex* com janela temporal e limite personalizados

```
python scripts/utilitarios/buscar_apis_abertas.py \
  --string '"racismo algorítmico" OR "viés algorítmico"' \
  --fonte openalex \
  --ano-inicio 2018 \
  --ano-fim 2026 \
  --limite 100
```

Busca exclusiva na *Crossref*

```
python scripts/utilitarios/buscar_apis_abertas.py \
  --string '"artificial intelligence" AND "racial bias" AND "education"' \
  --fonte crossref \
  --limite 80
```

Teste rápido antes de rodar em produção
python scripts/coleta/buscar_apis_abertas.py \
  --string '("algorithmic racism" OR "racismo algorítmico") AND ("large language models" OR "LLM")' \
  --limite 20 \
  --dry-run```
```

## 5. Comportamento, Boas Práticas e Integração com o Pipeline

**1. Dependências:** Utiliza pandas e requests (já presentes no `requirements.txt` do repositório).

**2. Deduplicação Preventiva na Entrada:** Antes de gravar em `dados/01_identificacao_bruta.csv`, o script normaliza os títulos (NFKD, caixa baixa, sem acentos ou pontuação) e descarta automaticamente resultados que já existam na tabela ou que tenham sido retornados em duplicidade entre OpenAlex e Crossref.

**3. Política de Uso das APIs (*Polite Pool*):** O cabeçalho *User-Agent* identifica o projeto (RSL-PRISMA-OpenScience/2.0) e aplica uma pausa de 0.5s entre consultas consecutivas para respeitar os limites de taxa (*rate limits*). Recomenda-se atualizar o e-mail de contato no HEADERS do script com o e-mail institucional do pesquisador responsável.

**4. Encadeamento com o Pipeline:** Após executar a coleta, rode o pipeline automatizado (ou envie o *commit* para o GitHub Actions). Os registros recém-anexados passarão pela normalização (`normalizar_csv.py`), verificação de disponibilidade de links, preenchimento complementar de metadados, extração de resumos/palavras-chave e serão inicializados automaticamente com `status_triagem = Pendente` em `dados/02_triagem_decisao.csv`.
