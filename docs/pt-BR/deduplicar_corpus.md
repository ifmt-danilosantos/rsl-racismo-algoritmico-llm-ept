# Documentação Técnica: `deduplicar_corpus.py`

## 1. Visão Geral e Papel na Arquitetura

O script `scripts/deduplicar_corpus.py` é o **auditor pós-enriquecimento de duplicatas latentes e conflitos de triagem** do pipeline RSL/PRISMA.

Embora a deduplicação primária ocorra logo após a coleta bruta (`deduplicar_identificacao.py`), o enriquecimento automatizado de metadados (`enriquecer_metadados.py` e `extrair_resumos_palavras_chave.py`) frequentemente revela **DOIs oficiais, URLs permanentes ou títulos completos** que estavam ausentes ou truncados na exportação original. Esse refinamento pode evidenciar que dois registros tratados como distintos correspondem, na verdade, à mesma obra.

O `deduplicar_corpus.py` audita `dados/01_identificacao_completa.csv` (`01c`) cruzado com `dados/02_triagem_decisao.csv` (`02`), emitindo um relatório estruturado em `logs/relatorio_duplicatas.md` sem mutar os CSVs de dados.

## 2. Regras de Negócio e Critérios de Detecção em 3 Camadas

Para evitar contagem duplicada de um mesmo par entre critérios distintos, o script mantém um conjunto de chaves canônicas ordenadas (`pares_vistos = {tuple(sorted([id1, id2]))}`) e aplica **3 camadas sequenciais de detecção**:

### 2.1. Camada 1: DOI Canônico Idêntico (`extrair_doi_puro`)

* Extrai o identificador `10.xxxx/...` normalizado em minúsculas via `extrair_doi_puro()` (de `normalizacao_campos.py`), ignorando variações de prefixo (`https://doi.org/`, `http://dx.doi.org/`, `doi:`).

* Qualquer agrupamento com $\ge 2$ registros compartilhando o mesmo DOI é registrado com `score = 1.0` (`DOI idêntico`).

### 2.2. Camada 2: URL Canônica Idêntica (`normalizar_url`)

* Remove esquema (`http://` ou `https://`), prefixo `www.` e barras finais (`/`).

* **Regra Anti-Falso Positivo de Portal:** URLs raiz sem caminho específico (ex.: `https://scielo.br` ou `https://scholar.google.com`) são descartadas (`"/" not in u`), impedindo que registros distintos com links genéricos de agregadores sejam agrupados indevidamente.

### 2.3. Camada 3: Similaridade Lexical de Título com Salvaguardas (`SequenceMatcher`)

Para pares não capturados por DOI ou URL (ex.: versão *preprint* sem DOI vs. versão publicada em periódico):

1. **Filtro de Comprimento e Integridade:** Títulos higienizados (`limpar_texto_bibliografico`) com menos de `12` caracteres ou marcados como `"codificação corrompida"` são ignorados.

2. **Invariância de Marcadores Seriados (`extrair_marcadores_seriados`):** Bloqueia o pareamento caso os títulos possuam indicadores divergentes de parte, volume, edição, capítulo, tomo ou ano embutido (ex.: *"Parte I"* vs. *"Parte II"*), evitando falsos alertas em obras seriadas.

3. **Limiar de Similaridade:** Exige razão de semelhança $\ge 88\%$ (`LIMIAR_SIMILARIDADE_TITULO_PADRAO = 0.88`, configurável via `--limiar`).

4. **Coerência Temporal (**$\pm 1$ **ano):** Se ambos os registros possuem ano de 4 dígitos válido (`normalizar_ano`), descarta pares com diferença superior a `1` ano.

5. **Interseção de Autoria (`extrair_sobrenomes`):** Quando ambos os registros informam autores, exige pelo menos **1 sobrenome normalizado em comum** ($\ge 3$ caracteres), bloqueando colisões entre estudos homônimos de autores diferentes.

## 3. Isolamento de Conflitos Críticos no Protocolo PRISMA

Ao cruzar cada par detectado com o status atual em `dados/02_triagem_decisao.csv`, o script separa os achados em dois níveis de criticidade no relatório `logs/relatorio_duplicatas.md`:

* **Seção 1 — Conflitos Críticos no Corpus Aprovado:** Destaca exclusivamente os pares em que **ambos** os registros possuem `status_triagem == "Aprovado"`. Esses casos exigem intervenção imediata do pesquisador (excluindo um dos registros por duplicidade na Etapa 02) para não distorcer a contagem de estudos elegíveis e a síntese final do fluxograma PRISMA.

* **Seção 2 — Todos os Pares Sinalizados na Identificação:** Lista a totalidade dos pares detectados (incluindo aqueles em que um dos itens já está `"Excluído"` ou `"Pendente"`), garantindo rastreabilidade completa da auditoria.

## 4. Persistência Atômica e Exemplos de Uso via CLI

O relatório `logs/relatorio_duplicatas.md` é gravado atomicamente via arquivo temporário `.md.tmp` seguido de `os.replace()`.

```
# Executa auditoria padrão em dados/01_identificacao_completa.csv
python scripts/deduplicar_corpus.py

# Ajusta o limiar de similaridade de título para 90%
python scripts/deduplicar_corpus.py --limiar 0.90

# Audita um dataset específico
python scripts/deduplicar_corpus.py --entrada dados/01_identificacao_bruta_enriquecido.csv

```