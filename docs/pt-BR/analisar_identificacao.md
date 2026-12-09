# Documentação Técnica e Regras de Negócio — `analisar_identificacao.py`

## 1. Visão Geral e Arquitetura do Pipeline

O script `analisar_identificacao.py` é o motor analítico responsável pela auditoria PRISMA (etapa de Identificação), diagnóstico de integridade semântica de metadados e caracterização bibliométrica descritiva do corpus da **Família 01** da Revisão Sistemática da Literatura (RSL).

### 1.1 Estrutura de Diretórios e Resolução de Caminhos (`resolver_caminhos`)
O pipeline opera de forma relativa à raiz do projeto (`ROOT = Path(__file__).resolve().parent.parent`) e implementa uma estratégia resiliente de descoberta de arquivos:
1. **Leitura via Frictionless Data Package (`datapackage.json`):** Se presente na raiz, o script varre o array `resources` e mapeia dinamicamente os caminhos pelos identificadores de recurso (`base_busca`, `string_busca`, `identificacao_bruta` excluindo `enriquecido`, e `identificacao_completa`).
2. **Fallback Padrão:** Caso o manifesto JSON não exista ou omita algum recurso, assume a árvore convencional:
   * `dados/00_base_busca.csv` (Tabela dimensão das bases de dados)
   * `dados/00_string_busca.csv` (Tabela dimensão das strings de busca)
   * `dados/01_identificacao_bruta.csv` (Registros brutos pré-deduplicação)
   * `dados/01_identificacao_completa.csv` (Corpus único pós-deduplicação e pós-enriquecimento)
   * `logs/01_deduplicacao_log.csv` (Opcional — trilha de auditoria da deduplicação)

### 1.2 Ingestão e Normalização Inicial (`carregar_dados` e `detectar_coluna`)
* Todos os CSVs obrigatórios são carregados estritamente com `dtype=str` e `.fillna("")` para impedir coerções silenciosas (ex.: anos virando `float` com `.0`, DOIs numéricos perdendo zeros à esquerda ou células vazias virando `NaN`).
* **Flexibilidade de Esquema (`detectar_coluna`):** O script não depende de nomes rígidos de colunas; recebe uma lista ordenada de candidatas (ex.: `["periodico", "veiculo", "journal", "fonte_publicacao", "evento", "publisher", "revista"]`) e seleciona a primeira ocorrência existente no `DataFrame`.

---

## 2. Regras de Negócio e Lógica Analítica por Módulo

### 2.1 Métricas PRISMA: Atribuição Primária vs. Alcance Total
Em uma RSL, após a deduplicação, uma única obra pode ter sido recuperada por múltiplas bases ou múltiplas strings de busca (células multivaloradas separadas por `;`, `|` ou `,`). Para evitar dupla contagem sem perder a rastreabilidade de cobertura, o script aplica **duas métricas complementares** em todas as análises de bases e strings:

1. **Atribuição Primária (`registros_unicos_primarios`):**
   * Considera apenas o **primeiro identificador** listado na célula multivalorada (`re.split(r"[;|,]", str(v))[0].strip()`).
   * Garante propriedade aditiva estrita:
     ```math
         \sum \text{registros\_unicos\_primarios} = N_{\text{completa}}$ (100% do corpus único).
     ```
   * **Duplicatas Removidas por Base/String:**
     ```math
         \max(0, \text{registros\_brutos} - \text{registros\_unicos\_primarios})
     ```
   * **Taxa de Duplicação da Base:** $\left(\frac{\text{duplicatas\_removidas}}{\text{registros\_brutos}}\right) \times 100$.
   * **Precisão Primária da String:** $\left(\frac{\text{registros\_unicos\_primarios}}{\text{registros\_brutos}}\right) \times 100$.

2. **Alcance Total / Coocorrência (`alcance_total_unicos`):**
   * Tokeniza a célula por `[;|,]`, deduplica tokens na mesma linha (`dict.fromkeys(tokens)`) e incrementa $+1$ para **cada** base ou string presente.
   * Mede a capacidade real de recuperação de cada fonte/string sobre o universo único. A soma dos alcances supera $100\%$ sempre que houver interseção entre fontes.
   * **Indicadores de Sobreposição:** Contabiliza quantas obras possuem `len(unicos_linha) > 1` tanto para bases (`obras_multi_base`) quanto para strings (`obras_multi_string`).

---

### 2.2 Auditoria de Completude, Acessibilidade e Resolução Digital
* **Comparativo Pré vs. Pós-Enriquecimento (`calcular_completude`):**
  * Avalia 10 campos canônicos (`doi`, `titulo`, `autores`, `ano`, `periodico`, `tipo_documento`, `idioma`, `resumo`, `palavras_chave`, `url`).
  * Calcula o percentual de preenchimento não vazio (`str.strip().ne("")`) em `01_identificacao_bruta.csv` e `01_identificacao_completa.csv`, computando o ganho líquido em pontos percentuais ($\Delta \text{pp} = \text{Completude}_{\text{completa}} - \text{Completude}_{\text{bruta}}$).
* **Acesso Aberto vs. Paywall (`analisar_acesso_aberto`):**
  * Normaliza valores heterogêneos para três classes:
    * `Acesso Aberto` (ou `Acesso Aberto (<via>)` quando especificado `gold`, `green`, `hybrid`, `bronze`, `diamond`);
    * `Restrito / Paywall` (`false`, `nao`, `não`, `no`, `0`, `closed`, `paywall`, `restrito`, `fechado`);
    * `Não identificado`.
* **Auditoria de DOI e URL (`analisar_resolucao_links_doi`, `analisar_doi_url_por_base`, `analisar_doi_url_por_string`):**
  * Mede isoladamente a cobertura de `DOI` preenchido, `URL` preenchida, status HTTP (se disponível) e a **cobertura combinada (`com_doi_ou_url`)** segmentada por base e por string de busca.

---

### 2.3 Diagnóstico de Qualidade e Integridade Semântica dos Metadados (`analisar_diagnostico_qualidade_metadados`)
Diferente da completude simples (que apenas verifica se a célula não está vazia), este módulo audita **anomalias semânticas, ruídos de extração e duplicidades residuais** na base completa (`01_identificacao_completa.csv`), classificando cada indicador por **Dimensão** e **Severidade** (`Alta`, `Média`, `Baixa`):

| Indicador de Qualidade | Dimensão | Severidade | Regra de Detecção Técnica |
| :--- | :--- | :--- | :--- |
| **Título ausente ou vazio** | Completude | Alta | Célula vazia após `strip()`. |
| **Registros com títulos idênticos/duplicados residuais** | Unicidade | Alta | Normaliza títulos não vazios (`lower()`, remoção de pontuação `[^\w\s]`, colapso de espaços) e marca todos os registros com ocorrência $\ge 2$ (`duplicated(keep=False)`). |
| **Ano de publicação ausente ou inválido** | Completude | Alta | Coerção via `pd.to_numeric(..., errors="coerce")` resultando em `NaN` ou fora da janela válida $[2000, 2026]$. |
| **Sem identificador digital (DOI e URL ausentes)** | Rastreabilidade | Alta | Ausência simultânea de `doi` e `url` (`(~tem_doi) & (~tem_url)`). |
| **Título excessivamente curto (< 15 caracteres)** | Consistência | Média | Títulos não vazios com `len() < 15` (indício de truncamento ou ruído de parser). |
| **Veículo genérico (nome da base) ou não informado** | Consistência | Média | Célula vazia ou igual (após normalização) a uma lista de 27 nomes de bases/placeholders conhecidos (`ieee xplore`, `acm`, `scopus`, `arxiv`, `não informado`, `n/a`, `-`, etc.) combinada dinamicamente com todos os IDs e nomes carregados de `00_base_busca.csv`. |
| **Autoria ausente ou genérica** | Completude | Média | Célula vazia ou pertencente a `{"et al", "et al.", "anon", "anonymous", "não informado", "nao informado", "n/a"}`. |
| **Resumo (abstract) ausente** | Completude | Média | Célula de resumo vazia (impacto direto na etapa de triagem). |
| **DOI ausente** | Rastreabilidade | Baixa | Ausência específica de DOI (mesmo que haja URL). |
| **Palavras-chave ausentes** | Completude | Baixa | Célula de descritores vazia. |

* **Índice de Integridade Plena (`obras_metadados_integros`):** Contabiliza quantas obras satisfazem **simultaneamente** todas as condições essenciais: título válido, ano $\in [2000, 2026]$, autoria não genérica, veículo válido (não genérico), resumo preenchido e presença de pelo menos um identificador digital (`DOI` ou `URL`).

---

### 2.4 Dinâmica Temporal e Cruzamentos (`analisar_distribuicao_anual`, `analisar_anos_por_base`, `analisar_anos_por_string`)
* **Filtro de Janela Temporal:** Considera válidos apenas anos inteiros no intervalo $[2000, 2026]$. Registros nulos ou fora dessa faixa são segregados na métrica `sem_ano`.
* **Indicadores Temporais:** Calcula participação percentual sobre os válidos, percentual acumulado (`cumsum`) e variação percentual ano a ano (`pct_change()`), identificando automaticamente o ano de pico produtivo (`ano_pico`).
* **Matrizes Cruzadas:** Constrói o cruzamento `(Ano × Base)` e `(Ano × String)` reconciliando contagens brutas (de `01_identificacao_bruta.csv`) com atribuição primária e alcance total (de `01_identificacao_completa.csv`).

---

### 2.5 Detecção Híbrida de Idioma pelo Título (`analisar_idioma_estimado_titulos`)
Para suprir lacunas frequentes no metadado `idioma`/`language` exportado por bases como Google Scholar, arXiv ou IEEE:
1. **Prioridade 1 (Metadado Oficial):** Se a coluna de idioma estiver preenchida (ignorando `nan`, `none`, `null`, `não informado`, `-`), normaliza códigos ISO/nomes (`en`/`eng`/`english` $\rightarrow$ `Inglês`; `pt`/`por` $\rightarrow$ `Português`; `es`/`spa` $\rightarrow$ `Espanhol`; além de Francês e Alemão).
2. **Prioridade 2 (Heurística Léxica e Ortográfica sobre o Título):** Quando o metadado oficial está ausente, tokeniza o título (`[a-zà-úñç]+`) e calcula uma pontuação ponderada para **Inglês**, **Português** e **Espanhol**:
   * $+2$ pontos para cada *stopword* funcional exclusiva do idioma encontrada no título (`the, of, and, using, based...` vs. `de, da, do, para, com, estudo...` vs. `el, la, los, las, del, enfoque...`);
   * $+4$ pontos para caracteres ortográficos exclusivos (`[ãõç]` $\rightarrow$ Português; `[ñ¿¡]` $\rightarrow$ Espanhol);
   * $+1$ ponto compartilhado entre Português e Espanhol para acentos agudos/circunflexos/graves (`[áéíóúâêôà]`);
   * $+1$ ponto de bônus para Inglês quando não há nenhum caractere acentuado e o título já atingiu $\ge 2$ pontos léxicos.
   * **Critério de Desempate e Confiança:** Exige pontuação mínima $\ge 2$ e ausência de empate exato entre os idiomas líderes; caso contrário, classifica como `Não identificado`.

---

### 2.6 Veículos de Publicação e Tipologia Documental Estimada
* **Normalização e Concentração (`analisar_veiculos_publicacao`):**
  * Normaliza variações tipográficas (`lower()` + colapso de espaços) mantendo como rótulo oficial a grafia mais frequente no corpus (`value_counts().index[0]`).
  * Calcula a **concentração acumulada** (`acumulado_validos_pct`) nos Top 15 veículos e a **taxa de dispersão** ($\frac{\text{veículos com 1 único artigo}}{\text{total de veículos distintos}} \times 100$), além da faixa de anos de publicação de cada veículo.
* **Tipologia Documental Estimada por Veículo (`analisar_tipologia_por_veiculo`):**
  * Classifica cada obra em 6 categorias (`Periódico Científico`, `Conferência / Anais de Evento`, `Repositório / Preprint`, `Livro / Série Editorial`, `Tese / Dissertação`, ou `Outros / Não classificado`):
    1. Primeiro verifica se `tipo_documento` oficial já traz classificação explícita e normaliza o termo;
    2. Caso contrário (registrando a obra no contador `classificadas_via_heuristica`), aplica correspondência de padrões léxicos sobre o nome do veículo:
       * *Preprints:* `arxiv`, `biorxiv`, `medrxiv`, `ssrn`, `preprint`, `zenodo`, `osf`;
       * *Conferências:* `proceedings`, `conference`, `workshop`, `symposium`, `congress`, `anais`, `congresso`, `simpósio`, `encontro`, `colóquio`, e siglas consagradas (`icml`, `neurips`, `iclr`, `acl`, `emnlp`, `cvpr`, `aaai`, `ijcai`, `sigir`, `chi`);
       * *Livros/Séries:* `lecture notes`, `book`, `springer series`, `advances in`, `handbook`;
       * *Periódicos:* `journal`, `transactions`, `magazine`, `letters`, `review`, `revista`, `cadernos`, `boletim`, `acta`, `annals`, `communications`, `access`, `sensors`, `plos`, `nature`, `science`, `frontiers`, `applied sciences`.

---

### 2.7 Análise de Autoria, Transitoriedade e Coautoria
* **Parser de Nomes de Autores (`analisar_autores_recorrentes` e `analisar_perfil_coautoria`):**
  * Se a string contiver `;`, divide estritamente por `;` (preservando formatos `Sobrenome, Nome`).
  * Caso contrário, divide por ` and ` ou por vírgula seguida de lookahead de nome próprio composto (`r"\s+and\s+|,\s*(?=[A-ZÀ-Ú][a-zà-ú]+\s+[A-ZÀ-Ú])"`).
  * Descarta ruídos (`len < 3`, `et al.`, `anon`, `anonymous`) e deduplica autores dentro da mesma obra para evitar inflação artificial de coautoria.
* **Métricas de Produtividade e Lotka/Transitoriedade:**
  * **Índice de Transitoriedade:** Percentual de autores distintos que publicaram exatamente 1 obra no corpus.
  * **Autores com Múltiplas Obras ($\ge 2$):** Gera catálogo detalhado com período de atuação e lista concatenada dos títulos/IDs das obras identificadas.
* **Perfil de Equipes (`analisar_perfil_coautoria`):**
  * Calcula média, mediana e máximo de autores por obra válida e estratifica as obras em três faixas estruturais:
    * `Autoria única (1 autor)`
    * `Coautoria pequena (2 a 3 autores)`
    * `Coautoria ampliada (4 ou mais autores)`

---

### 2.8 Mineração Léxica de Títulos, Resumos e Palavras-Chave
* **Palavras-Chave (`extrair_top_palavras_chave`):** Separa descritores por `[;|,]`, normaliza espaços/caixa e filtra termos com `len > 2`.
* **Frequência em Títulos e Resumos (`analisar_frequencia_palavras_titulos` e `analisar_frequencia_palavras_resumos`):**
  * Tokeniza palavras alfanuméricas e termos compostos hifenizados (`[a-zà-ú0-9]+(?:-[a-zà-ú0-9]+)*`) com comprimento $\ge 3$ caracteres, descartando números puros.
  * Aplica listas multilíngues (Inglês, Português e Espanhol) de *stopwords* gramaticais (`STOPWORDS_TITULOS`) e termos retóricos/estruturais de *abstracts* (`STOPWORDS_RESUMOS`, como *paper, results, proposed, methodology, artigo, resultados, objetivo*).
  * Computa tanto a **frequência absoluta de ocorrências** (`ocorrencias_totais`) quanto a **frequência documental** (`obras_presentes` e `cobertura_corpus_pct`), evitando que a repetição de uma palavra dentro de um único resumo distorça a relevância temática no corpus.

---

## 3. Catálogo de Artefatos Gerados

### 3.1 Relatório Consolidado
* `report/analise_familia_01.md` — Documento Markdown estruturado em 4 seções principais e 22 subseções analíticas com tabelas formatadas e notas interpretativas.

### 3.2 Tabelas Analíticas Exportadas (`dados/`)
1. `resumo_01_prisma_bases.csv` — Recuperação bruta, deduplicação, atribuição primária e alcance por base.
2. `resumo_01_rendimento_strings.csv` — Rendimento, precisão primária e alcance por string de busca.
3. `resumo_01_strings_por_base.csv` — Matriz relacional cruzada `Base × String`.
4. `resumo_01_doi_url_por_string.csv` — Cobertura de DOI e URL por string de busca.
5. `resumo_01_doi_url_por_base.csv` — Cobertura de DOI e URL por base de busca.
6. `resumo_01_diagnostico_qualidade_metadados.csv` — Painel de anomalias semânticas e integridade dos metadados.
7. `resumo_01_distribuicao_anual.csv` — Série temporal anual com participação e variação YoY.
8. `resumo_01_anos_por_string.csv` — Matriz cruzada `Ano × String`.
9. `resumo_01_anos_por_base.csv` — Matriz cruzada `Ano × Base`.
10. `resumo_01_idioma_estimado_titulos.csv` — Distribuição de idiomas (metadado oficial + heurística de título).
11. `resumo_01_tipologia_por_veiculo.csv` — Tipologia documental estimada por veículo de publicação.
12. `resumo_01_veiculos_publicacao.csv` — Ranking Top 15 veículos com concentração acumulada e dispersão.
13. `resumo_01_veiculos_por_string.csv` — Matriz cruzada `Top 15 Veículos × String`.
14. `resumo_01_veiculos_por_base.csv` — Matriz cruzada `Top 15 Veículos × Base`.
15. `resumo_01_autores_recorrentes.csv` — Ranking Top 15 autores mais produtivos.
16. `resumo_01_autores_multiplas_obras.csv` — Catálogo completo de autores com $\ge 2$ obras e suas publicações.
17. `resumo_01_perfil_coautoria.csv` — Distribuição do tamanho das equipes de autoria.
18. `resumo_01_palavras_titulos.csv` — Top 20 termos mais frequentes nos títulos.
19. `resumo_01_palavras_resumos.csv` — Top 20 termos mais frequentes nos resumos.

### 3.3 Visualizações Científicas (`figuras/`, 300 DPI)
1. `01_prisma_identificacao_bases.png` — Barras horizontais comparando brutos vs. únicos por base.
2. `01_rendimento_strings.png` — Barras horizontais comparando brutos vs. únicos por string.
3. `01_strings_por_base.png` — Mapa de calor (*heatmap*) `Base × String`.
4. `01_completude_enriquecimento.png` — Barras agrupadas de completude pré vs. pós-enriquecimento.
5. `01_acesso_aberto.png` — Barras horizontais de disponibilidade (Acesso Aberto vs. Paywall).
6. `01_resolucao_links_doi.png` — Auditoria de identificadores digitais e status HTTP.
7. `01_doi_url_por_string.png` — Cobertura percentual de DOI e URL por string.
8. `01_doi_url_por_base.png` — Cobertura percentual de DOI e URL por base.
9. `01_diagnostico_qualidade_metadados.png` — Ranking de anomalias de qualidade codificado por severidade.
10. `01_evolucao_temporal.png` — Histograma anual de publicações.
11. `01_anos_por_string.png` — Mapa de calor `Ano × String`.
12. `01_anos_por_base.png` — Mapa de calor `Ano × Base`.
13. `01_idioma_estimado_titulos.png` — Barras empilhadas (Metadado Oficial vs. Inferido pelo Título).
14. `01_tipologia_por_veiculo.png` — Barras horizontais da tipologia documental estimada.
15. `01_top_veiculos_publicacao.png` — Ranking Top 15 veículos de publicação.
16. `01_veiculos_por_string.png` — Mapa de calor `Top 15 Veículos × String`.
17. `01_veiculos_por_base.png` — Mapa de calor `Top 15 Veículos × Base`.
18. `01_top_autores_recorrentes.png` — Ranking Top 15 autores recorrentes.
19. `01_perfil_coautoria.png` — Distribuição das configurações de equipe (1, 2–3, $\ge 4$ autores).
20. `01_top_palavras_chave.png` — Ranking Top 15 descritores/palavras-chave.
21. `01_top_palavras_titulos.png` — Ranking Top 15 termos nos títulos (frequência documental).
22. `01_top_palavras_resumos.png` — Ranking Top 15 termos nos resumos (frequência documental).
