# Documentação Técnica: `buscar_apis_abertas.py`

## 1. Visão Geral e Papel no Pipeline

O script `scripts/utilitarios/buscar_apis_abertas.py` é um utilitário CLI de identificação bibliográfica automatizada (fase *Identification* do protocolo PRISMA) para Revisões Sistemáticas da Literatura (RSL). Ele consulta as APIs REST paginadas por cursor do **OpenAlex** (`https://api.openalex.org/works`) e da **Crossref** (`https://api.crossref.org/works`), higieniza os metadados recuperados, aplica deduplicação preventiva na entrada contra `dados/01_identificacao_bruta.csv` (resolvido via `datapackage.json` quando disponível) e registra cada execução em `logs/historico_buscas_prisma.json`.

No mapa de scripts em `scripts/`, o módulo integra o conjunto de utilitários em `utilitarios/` (`buscar_apis_abertas.py`, `importar_bibliografia.py`, `mesclar_planilhas_busca.py` e `gerar_relatorio_busca.py`) que alimentam a Família 01 (`01_identificacao_bruta.csv`), posteriormente processada pelas etapas padronizadas do pipeline (`normalizar_csv.py`, `deduplicar_identificacao.py` / `deduplicar_corpus.py`, `enriquecer_metadados.py`, `extrair_resumos_palavras_chave.py`, `auditar_falsos_positivos.py`, `verificar_links.py` e `validar_dados.py`).

> **Nota de arquitetura:** Diferente das etapas com contrato `EtapaPipeline` (`executar(config, dry_run) -> ResultadoEtapa` e `executar_cli_etapa`) em `scripts/base/`, `buscar_apis_abertas.py` opera como utilitário CLI independente (`main()`), utilizando `argparse`, `pandas` e `requests` diretamente.

## 2. Mapeamento de Campos e Normalização

O script alinha os campos retornados pelas APIs ao esquema `COLUNAS_01` (`id_ref`, `data_coleta`, `base_busca`, `string_busca`, `titulo`, `autores`, `ano`, `veiculo_publicacao`, `doi_ou_url`, `resumo`, `origem_dados`):

| Coluna em `01_identificacao_bruta.csv` | OpenAlex API (`consultar_openalex`) | Crossref API (`consultar_crossref`) | Regra de Formatação / Fallback |
| :--- | :--- | :--- | :--- |
| `id_ref` | Gerado em `main()` | Gerado em `main()` | Sequencial `REFxxx` (3 dígitos, ex.: `REF001`) a partir de `obter_proximo_indice()`, verificando `id_estudo` se existir e, caso contrário, `id_ref`. |
| `data_coleta` | Gerado em `main()` | Gerado em `main()` | Carimbo de data/hora em UTC no formato ISO-8601 (`%Y-%m-%dT%H:%M:%SZ`). |
| `base_busca` | `"OpenAlex API"` | `"Crossref API"` | Identifica a origem direta da consulta. |
| `string_busca` | `--string` | `--string` | Expressão ou termos informados via CLI (`.strip()`). |
| `titulo` | `title` ou `display_name` | `title[0]` | Limpo via `limpar_texto()`. Registros sem título são ignorados. |
| `autores` | `authorships[].author.display_name` | `author[].given + family` | Nomes limpos unidos por `"; "`. Padrão quando vazio: `"N/A"`. |
| `ano` | `publication_year` | `published-print`, `published-online` ou `issued` (`date-parts[0][0]`) | Convertido para string; vazio `""` se ausente na resposta da API. |
| `veiculo_publicacao` | `primary_location.source.display_name` | `container-title[0]` | Limpo via `limpar_texto()`. Padrão quando ausente: `"N/A"`. |
| `doi_ou_url` | `doi` ou `primary_location.landing_page_url` ou `id` | `https://doi.org/{DOI}` ou `URL` | Prioriza DOI quando presente; fallback para URL/ID ou `"N/A"`. |
| `resumo` | `abstract_inverted_index` | `abstract` | OpenAlex é reconstruído por `reconstruir_resumo_openalex()` e limpo com `limpar_texto()`; Crossref passa direto por `limpar_texto()`. |
| `origem_dados` | `"Online"` | `"Online"` | Marca registros coletados via API como `"Online"`. |

### 2.1. Funções Auxiliares de Tratamento e Deduplicação

* `resolver_caminho_saida()`: lê `datapackage.json` (`DATAPACKAGE_PATH`) procurando o recurso `"01_identificacao_bruta"` e retorna `DIRETORIO_RAIZ / res["path"]`; em caso de ausência, erro de leitura/JSON ou chave ausente, retorna `ARQUIVO_SAIDA_PADRAO` (`dados/01_identificacao_bruta.csv`).

* `limpar_texto(texto)`: remove tags HTML/XML (`<[^>]+>`), substitui `[\r\n\t]+` e `\s{2,}` por espaço simples e aplica `.strip()`.

* `reconstruir_resumo_openalex(inverted_index)`: ordena as posições inteiras de cada termo no dicionário invertido do OpenAlex, junta com espaços e aplica `limpar_texto()`.

* `normalizar_chave_dedup(titulo, doi_ou_url="")`: remove prefixos `https?://(dx\.)?doi\.org/` em minúsculas; se o resultado começar com `"10."` e contiver `"/"`, retorna `f"doi:{doi_limpo}"`. Caso contrário, aplica decomposição `NFKD`, remove marcas diacríticas (`unicodedata.combining`), mantém apenas `[a-z0-9]` em minúsculas e retorna `f"tit:{chave}"`.

* `obter_proximo_indice(df)`: extrai números via `\d+` da coluna `id_estudo` (se presente) ou `id_ref` e retorna `(max(numeros) + 1)` ou `1` se não houver registros/números.

## 3. Consulta às APIs, Rate Limiting e Deduplicação Preventiva

### 3.1. Paginação e Parâmetros de Consulta

* **OpenAlex (`consultar_openalex`):** consulta `https://api.openalex.org/works` com `per-page=200` e `cursor="*"` (avançando por `meta.next_cursor`), filtrando `publication_year:{ano_inicio}-{ano_fim}`. Quando `apenas_titulo_resumo=True` (padrão), adiciona `title_and_abstract.search:{query}` ao filtro; quando `--busca-ampla` é passado (`apenas_titulo_resumo=False`), envia `search={query}`.

* **Crossref (`consultar_crossref`):** consulta `https://api.crossref.org/works` com `rows=200`, `cursor="*"` (avançando por `message.next-cursor`) e `filter=from-pub-date:{ano_inicio}-01-01,until-pub-date:{ano_fim}-12-31`. Antes de preencher `query.bibliographic`, remove palavras isoladas `AND`, `OR` e `NOT` (`\b(AND|OR|NOT)\b`), além de parênteses e aspas (`[()"]`), colapsando espaços múltiplos.

* **Cabeçalho `User-Agent` e pausas:** define `HEADERS` com `"User-Agent": f"RSL-PRISMA-OpenScience/2.0 ({CONTATO_UA})"`, onde `CONTATO_UA` é preenchido automaticamente quando a variável de ambiente `EMAIL_CONTATO` está definida (`mailto:<email>; `). Entre páginas subsequentes (`next_cursor`), aguarda `0.2` segundos (`time.sleep(0.2)`). Ambas as funções usam `timeout=30` e chamam `resp.raise_for_status()`.

### 3.2. Deduplicação na Entrada e Registro de Auditoria

Ao carregar `dados/01_identificacao_bruta.csv` (ou criar um DataFrame vazio com `COLUNAS_01` e garantir a presença de todas as colunas de `COLUNAS_01` caso haja colunas faltantes), o script popula `chaves_existentes` com `normalizar_chave_dedup("", row["doi_ou_url"])` e `normalizar_chave_dedup(row["titulo"], "")` das linhas já presentes.

Durante a iteração sobre os itens coletados, um registro é descartado (`ignorados += 1`) se a chave `doi:...` já estiver em `chaves_existentes` ou se a chave `tit:...` já estiver em `chaves_existentes`. Cada novo registro aceito adiciona suas chaves a `chaves_existentes` antes do próximo item, evitando duplicatas internas entre OpenAlex e Crossref na mesma execução.

Quando `--dry-run` **não** está ativo:
1. Se `novas_linhas` não estiver vazia, concatena `df_atual[COLUNAS_01]` com `pd.DataFrame(novas_linhas)` e grava em `arquivo_saida` (`df_final.to_csv(..., index=False, encoding="utf-8")`).
2. Anexa um objeto ao array JSON em `logs/historico_buscas_prisma.json` (`LOG_BUSCAS_PATH`) via `registrar_log_prisma()`, contendo `data_coleta`, `string_busca`, `recorte_temporal`, `fontes`, `novos_inseridos`, `duplicados_ignorados` e `arquivo_destino` (caminho relativo a `DIRETORIO_RAIZ`).

## 4. Parâmetros de Linha de Comando (CLI)

| Argumento | Obrigatório | Tipo / Opções | Padrão | Descrição |
| :--- | :---: | :--- | :--- | :--- |
| `--string` | Sim | `str` | — | Termos ou expressão booleana de busca. |
| `--fonte` | Não | `openalex`, `crossref`, `ambas` | `ambas` | Base(s) científica(s) consultada(s). |
| `--ano-inicio` | Não | `int` | `2016` | Ano inicial do recorte de publicação (inclusivo). |
| `--ano-fim` | Não | `int` | `2026` | Ano final do recorte de publicação (inclusivo). |
| `--limite` | Não | `int` | `None` | Limite máximo de registros por API; se omitido, percorre todas as páginas. |
| `--busca-ampla` | Não | `bool` (`action="store_true"`) | `False` | No OpenAlex, usa `search` amplo em vez de `title_and_abstract.search`. |
| `--dry-run` | Não | `bool` (`action="store_true"`) | `False` | Executa a consulta e imprime o resumo sem gravar CSV nem atualizar o log JSON. |

## 5. Exemplos de Uso

```bash
# Busca em OpenAlex e Crossref no recorte padrão (2016-2026)
python scripts/utilitarios/buscar_apis_abertas.py \
  --string '("algorithmic racism" OR "racismo algorítmico") AND ("large language models" OR "LLM")'

# Busca apenas no OpenAlex com janela temporal e limite por fonte
python scripts/utilitarios/buscar_apis_abertas.py \
  --string '"racismo algorítmico" OR "viés algorítmico"' \
  --fonte openalex \
  --ano-inicio 2020 \
  --ano-fim 2026 \
  --limite 100

# Busca apenas na Crossref
python scripts/utilitarios/buscar_apis_abertas.py \
  --string '"artificial intelligence" AND "racial bias" AND "education"' \
  --fonte crossref \
  --limite 80

# Simulação sem escrita em disco
python scripts/utilitarios/buscar_apis_abertas.py \
  --string '"racismo algorítmico" AND "educação profissional"' \
  --limite 20 \
  --dry-run
```