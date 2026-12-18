# Relatório Analítico — Família 01 (Identificação PRISMA e Qualidade de Metadados)

## 1. Síntese PRISMA (Etapa de Identificação)
- **Registros recuperados nas bases de dados (`01_identificacao_bruta.csv`):** 234
- **Registros duplicados removidos:** 2 (0.85%)
- **Registros únicos elegíveis para triagem (`01_identificacao_completa.csv`):** 232

### 1.1 Recuperação, Deduplicação e Alcance por Base de Busca
- **Obras indexadas simultaneamente em múltiplas bases:** 0 (0.0% do corpus único)

| id_base        | nome_base      |   registros_brutos |   duplicatas_removidas |   registros_unicos_primarios |   participacao_primaria_pct |   alcance_total_unicos |   alcance_corpus_pct |   taxa_duplicacao_pct |
|:---------------|:---------------|-------------------:|-----------------------:|-----------------------------:|----------------------------:|-----------------------:|---------------------:|----------------------:|
| Google Scholar | Google Scholar |                228 |                      2 |                          226 |                       97.41 |                    226 |                97.41 |                  0.88 |
| SciELO         | SciELO         |                  6 |                      0 |                            6 |                        2.59 |                      6 |                 2.59 |                  0    |

* **Notas informativas e dicionário de campos:**
  * Base de maior volume bruto: **Google Scholar** (228/234 brutos; 97.41% de participação primária).
  * Total de duplicatas inferidas por diferença entre bases: 2; sobreposição inter-bases: 0 obra(s) (0.0%).
  * **Campos da tabela:** `id_base`: Identificador da base ou fonte de busca conforme `00_base_busca.csv` / `datapackage.json`.; `nome_base`: Nome legível da base de busca enriquecido a partir do catálogo da Família 00.; `registros_brutos`: Total de linhas recuperadas na identificação bruta (`01_identificacao_bruta.csv`) antes da deduplicação.; `duplicatas_removidas`: Diferença não negativa entre registros brutos e únicos primários atribuídos ao grupo.; `registros_unicos_primarios`: Obras únicas atribuídas primariamente (primeiro token) ao grupo na base consolidada.; `participacao_primaria_pct`: Percentual de `registros_unicos_primarios` em relação ao total do corpus único.; `alcance_total_unicos`: Total de obras únicas em que o grupo aparece (considerando coocorrência multivalorada).; `alcance_corpus_pct`: Percentual de `alcance_total_unicos` em relação ao total do corpus único.; `taxa_duplicacao_pct`: Proporção percentual de duplicatas removidas em relação aos registros brutos do grupo.

### 1.2 Rendimento e Alcance por String de Busca
- **Obras recuperadas por múltiplas strings simultaneamente:** 0 (0.0% do corpus único)

| id_string   | descricao_string   |   registros_brutos |   duplicatas_removidas |   registros_unicos_primarios |   precisao_primaria_pct |   participacao_primaria_pct |   alcance_total_unicos |   alcance_corpus_pct |
|:------------|:-------------------|-------------------:|-----------------------:|-----------------------------:|------------------------:|----------------------------:|-----------------------:|---------------------:|
| String 4c   | String 4c          |                125 |                      1 |                          124 |                   99.2  |                       53.45 |                    124 |                53.45 |
| String 4a   | String 4a          |                 81 |                      1 |                           80 |                   98.77 |                       34.48 |                     80 |                34.48 |
| String 4b   | String 4b          |                 22 |                      0 |                           22 |                  100    |                        9.48 |                     22 |                 9.48 |
| String 2    | String 2           |                  5 |                      0 |                            5 |                  100    |                        2.16 |                      5 |                 2.16 |
| String 3    | String 3           |                  1 |                      0 |                            1 |                  100    |                        0.43 |                      1 |                 0.43 |

* **Notas informativas e dicionário de campos:**
  * **Campos da tabela:** `id_string`: Identificador da expressão booleana/string de busca conforme `00_string_busca.csv`.; `descricao_string`: Descrição ou eixo temático associado à string de busca no catálogo da Família 00.; `registros_brutos`: Total de linhas recuperadas na identificação bruta (`01_identificacao_bruta.csv`) antes da deduplicação.; `duplicatas_removidas`: Diferença não negativa entre registros brutos e únicos primários atribuídos ao grupo.; `registros_unicos_primarios`: Obras únicas atribuídas primariamente (primeiro token) ao grupo na base consolidada.; `precisao_primaria_pct`: Razão percentual entre registros únicos primários e registros brutos recuperados pela string.; `participacao_primaria_pct`: Percentual de `registros_unicos_primarios` em relação ao total do corpus único.; `alcance_total_unicos`: Total de obras únicas em que o grupo aparece (considerando coocorrência multivalorada).; `alcance_corpus_pct`: Percentual de `alcance_total_unicos` em relação ao total do corpus único.

### 1.3 Strings com Obras Identificadas por Base de Busca

| id_base        | nome_base      | id_string   | descricao_string   |   registros_brutos |   registros_unicos_primarios |   participacao_primaria_pct |   alcance_total_unicos |   alcance_corpus_pct |
|:---------------|:---------------|:------------|:-------------------|-------------------:|-----------------------------:|----------------------------:|-----------------------:|---------------------:|
| Google Scholar | Google Scholar | String 4c   | String 4c          |                125 |                          124 |                       53.45 |                    124 |                53.45 |
| Google Scholar | Google Scholar | String 4a   | String 4a          |                 81 |                           80 |                       34.48 |                     80 |                34.48 |
| Google Scholar | Google Scholar | String 4b   | String 4b          |                 22 |                           22 |                        9.48 |                     22 |                 9.48 |
| SciELO         | SciELO         | String 2    | String 2           |                  5 |                            5 |                        2.16 |                      5 |                 2.16 |
| SciELO         | SciELO         | String 3    | String 3           |                  1 |                            1 |                        0.43 |                      1 |                 0.43 |

* **Notas informativas e dicionário de campos:**
  * **Campos da tabela:** `id_base`: Identificador da base ou fonte de busca conforme `00_base_busca.csv` / `datapackage.json`.; `nome_base`: Nome legível da base de busca enriquecido a partir do catálogo da Família 00.; `id_string`: Identificador da expressão booleana/string de busca conforme `00_string_busca.csv`.; `descricao_string`: Descrição ou eixo temático associado à string de busca no catálogo da Família 00.; `registros_brutos`: Total de linhas recuperadas na identificação bruta (`01_identificacao_bruta.csv`) antes da deduplicação.; `registros_unicos_primarios`: Obras únicas atribuídas primariamente (primeiro token) ao grupo na base consolidada.; `participacao_primaria_pct`: Percentual de `registros_unicos_primarios` em relação ao total do corpus único.; `alcance_total_unicos`: Total de obras únicas em que o grupo aparece (considerando coocorrência multivalorada).; `alcance_corpus_pct`: Percentual de `alcance_total_unicos` em relação ao total do corpus único.

### 1.4 Critérios de Remoção de Duplicatas (`01_deduplicacao_log.csv`)

| criterio_deduplicacao   |   ocorrencias |   participacao_pct |
|:------------------------|--------------:|-------------------:|
| TITULO_ANO_AUTOR        |             1 |                 50 |
| DOI_EXATO               |             1 |                 50 |

* **Notas informativas e dicionário de campos:**
  * **Campos da tabela:** `criterio_deduplicacao`: Regra de correspondência registrada em `01_deduplicacao_log.csv` (ex.: `DOI_EXATO`, `TITULO_ANO_AUTOR`).; `ocorrencias`: Quantidade de pares duplicados removidos sob o critério ou termo indicado.; `participacao_pct`: Percentual de participação do item em relação ao total avaliado na tabela.

## 2. Auditoria de Completude e Acessibilidade (Pré vs. Pós-Enriquecimento)
| campo              |   completude_bruta_pct |   completude_completa_pct |   ganho_pp |
|:-------------------|-----------------------:|--------------------------:|-----------:|
| doi_ou_url         |                  42.31 |                     42.24 |      -0.07 |
| titulo             |                 100    |                    100    |       0    |
| autores            |                 100    |                    100    |       0    |
| ano                |                  97.44 |                     97.41 |      -0.02 |
| veiculo_publicacao |                 100    |                    100    |       0    |
| resumo             |                   0    |                     41.81 |      41.81 |
| palavras_chave     |                   0    |                     42.67 |      42.67 |

### 2.2 Resolução de DOIs e Acessibilidade HTTP

| indicador                           |   registros |   participacao_pct |
|:------------------------------------|------------:|-------------------:|
| Registros com DOI válido/preenchido |          95 |              40.95 |
| Registros com URL preenchida        |          98 |              42.24 |

* **Notas informativas e dicionário de campos:**
  * **Campos da tabela:** `indicador`: Métrica específica de identificação digital (DOI/URL) ou resposta HTTP auditada.; `registros`: Quantidade de registros enquadrados na categoria ou indicador.; `participacao_pct`: Percentual de participação do item em relação ao total avaliado na tabela.

### 2.2.1 Disponibilidade de DOI e URL por String de Busca (Base Completa)

| id_string   | descricao_string   |   alcance_total_unicos |   com_doi |   cobertura_doi_pct |   com_url |   cobertura_url_pct |   com_doi_ou_url |   cobertura_doi_ou_url_pct |
|:------------|:-------------------|-----------------------:|----------:|--------------------:|----------:|--------------------:|-----------------:|---------------------------:|
| String 4c   | String 4c          |                    124 |        46 |                37.1 |        48 |               38.71 |               48 |                      38.71 |
| String 4a   | String 4a          |                     80 |        36 |                45   |        36 |               45    |               36 |                      45    |
| String 4b   | String 4b          |                     22 |        11 |                50   |        12 |               54.55 |               12 |                      54.55 |
| String 2    | String 2           |                      5 |         2 |                40   |         2 |               40    |                2 |                      40    |
| String 3    | String 3           |                      1 |         0 |                 0   |         0 |                0    |                0 |                       0    |

* **Notas informativas e dicionário de campos:**
  * **Campos da tabela:** `id_string`: Identificador da expressão booleana/string de busca conforme `00_string_busca.csv`.; `descricao_string`: Descrição ou eixo temático associado à string de busca no catálogo da Família 00.; `alcance_total_unicos`: Total de obras únicas em que o grupo aparece (considerando coocorrência multivalorada).; `com_doi`: Quantidade de obras únicas com identificador DOI válido no escopo do grupo.; `cobertura_doi_pct`: Percentual de `com_doi` sobre `alcance_total_unicos` do grupo.; `com_url`: Quantidade de obras únicas com URL HTTP/HTTPS preenchida no escopo do grupo.; `cobertura_url_pct`: Percentual de `com_url` sobre `alcance_total_unicos` do grupo.; `com_doi_ou_url`: Quantidade de obras únicas com ao menos um identificador digital (DOI ou URL).; `cobertura_doi_ou_url_pct`: Percentual de `com_doi_ou_url` sobre `alcance_total_unicos` do grupo.

### 2.2.2 Disponibilidade de DOI e URL por Base de Busca (Base Completa)

| id_base        | nome_base      |   alcance_total_unicos |   com_doi |   cobertura_doi_pct |   com_url |   cobertura_url_pct |   com_doi_ou_url |   cobertura_doi_ou_url_pct |
|:---------------|:---------------|-----------------------:|----------:|--------------------:|----------:|--------------------:|-----------------:|---------------------------:|
| Google Scholar | Google Scholar |                    226 |        93 |               41.15 |        96 |               42.48 |               96 |                      42.48 |
| SciELO         | SciELO         |                      6 |         2 |               33.33 |         2 |               33.33 |                2 |                      33.33 |

* **Notas informativas e dicionário de campos:**
  * **Campos da tabela:** `id_base`: Identificador da base ou fonte de busca conforme `00_base_busca.csv` / `datapackage.json`.; `nome_base`: Nome legível da base de busca enriquecido a partir do catálogo da Família 00.; `alcance_total_unicos`: Total de obras únicas em que o grupo aparece (considerando coocorrência multivalorada).; `com_doi`: Quantidade de obras únicas com identificador DOI válido no escopo do grupo.; `cobertura_doi_pct`: Percentual de `com_doi` sobre `alcance_total_unicos` do grupo.; `com_url`: Quantidade de obras únicas com URL HTTP/HTTPS preenchida no escopo do grupo.; `cobertura_url_pct`: Percentual de `com_url` sobre `alcance_total_unicos` do grupo.; `com_doi_ou_url`: Quantidade de obras únicas com ao menos um identificador digital (DOI ou URL).; `cobertura_doi_ou_url_pct`: Percentual de `com_doi_ou_url` sobre `alcance_total_unicos` do grupo.

### 2.3 Diagnóstico de Qualidade e Integridade dos Metadados (Base Completa)
- **Obras com metadados essenciais 100% íntegros:** 88 (37.93% do corpus)
- **Obras com pelo menos uma pendência ou anomalia:** 144

| indicador_qualidade                                   | dimensao        | severidade   |   registros_afetados |   participacao_corpus_pct |
|:------------------------------------------------------|:----------------|:-------------|---------------------:|--------------------------:|
| DOI ausente                                           | Rastreabilidade | Baixa        |                  137 |                     59.05 |
| Resumo (abstract) ausente                             | Completude      | Média        |                  135 |                     58.19 |
| Sem identificador digital (DOI e URL ausentes)        | Rastreabilidade | Alta         |                  134 |                     57.76 |
| Palavras-chave ausentes                               | Completude      | Baixa        |                  133 |                     57.33 |
| Veículo genérico (nome da base) ou não informado      | Consistência    | Média        |                   20 |                      8.62 |
| Ano de publicação ausente ou inválido                 | Completude      | Alta         |                    6 |                      2.59 |
| Autoria ausente ou genérica (ex.: anonymous / et al.) | Completude      | Média        |                    0 |                      0    |
| Registros com títulos idênticos/duplicados residuais  | Unicidade       | Alta         |                    0 |                      0    |
| Título ausente ou vazio                               | Completude      | Alta         |                    0 |                      0    |
| Título excessivamente curto (< 15 caracteres)         | Consistência    | Média        |                    0 |                      0    |

* **Notas informativas e dicionário de campos:**
  * **Campos da tabela:** `indicador_qualidade`: Regra de auditoria semântica ou estrutural aplicada à base completa.; `dimensao`: Dimensão DAMA/FAIR avaliada (Completude, Unicidade, Consistência ou Rastreabilidade).; `severidade`: Classificação de criticidade da pendência (Alta, Média ou Baixa).; `registros_afetados`: Total de registros da base completa que acionaram o indicador de qualidade.; `participacao_corpus_pct`: Percentual do item em relação ao total de registros da base completa.

## 3. Perfil Bibliométrico Descritivo do Corpus Identificado

### 3.1 Distribuição Anual das Obras (Base Completa)
- **Obras com ano de publicação válido:** 226 (sem ano informado/fora do intervalo: 6)
- **Intervalo temporal identificado:** 2009 a 2026
- **Ano de maior produção (pico):** 2025 (32 obras)

|   ano |   publicacoes |   participacao_validos_pct |   acumulado_pct | variacao_anual_pct   |
|------:|--------------:|---------------------------:|----------------:|:---------------------|
|  2009 |             3 |                       1.33 |            1.33 | -                    |
|  2010 |             1 |                       0.44 |            1.77 | -66.7%               |
|  2011 |             1 |                       0.44 |            2.21 | +0.0%                |
|  2012 |             4 |                       1.77 |            3.98 | +300.0%              |
|  2013 |             5 |                       2.21 |            6.19 | +25.0%               |
|  2014 |             2 |                       0.88 |            7.07 | -60.0%               |
|  2015 |             4 |                       1.77 |            8.84 | +100.0%              |
|  2016 |            12 |                       5.31 |           14.15 | +200.0%              |
|  2017 |            12 |                       5.31 |           19.46 | +0.0%                |
|  2018 |             5 |                       2.21 |           21.67 | -58.3%               |
|  2019 |            15 |                       6.64 |           28.31 | +200.0%              |
|  2020 |            22 |                       9.73 |           38.04 | +46.7%               |
|  2021 |            17 |                       7.52 |           45.56 | -22.7%               |
|  2022 |            15 |                       6.64 |           52.2  | -11.8%               |
|  2023 |            28 |                      12.39 |           64.59 | +86.7%               |
|  2024 |            23 |                      10.18 |           74.77 | -17.9%               |
|  2025 |            32 |                      14.16 |           88.93 | +39.1%               |
|  2026 |            25 |                      11.06 |           99.99 | -21.9%               |

### 3.1.1 Anos de Publicação por String de Busca

|   ano | id_string   | descricao_string   |   registros_brutos |   registros_unicos_primarios |   participacao_primaria_pct |   alcance_total_unicos |   alcance_corpus_pct |
|------:|:------------|:-------------------|-------------------:|-----------------------------:|----------------------------:|-----------------------:|---------------------:|
|  2009 | String 4a   | String 4a          |                  1 |                            1 |                        0.43 |                      1 |                 0.43 |
|  2009 | String 4c   | String 4c          |                  2 |                            2 |                        0.86 |                      2 |                 0.86 |
|  2010 | String 4b   | String 4b          |                  1 |                            1 |                        0.43 |                      1 |                 0.43 |
|  2011 | String 4a   | String 4a          |                  1 |                            1 |                        0.43 |                      1 |                 0.43 |
|  2012 | String 4a   | String 4a          |                  1 |                            1 |                        0.43 |                      1 |                 0.43 |
|  2012 | String 4c   | String 4c          |                  3 |                            3 |                        1.29 |                      3 |                 1.29 |
|  2013 | String 4a   | String 4a          |                  4 |                            4 |                        1.72 |                      4 |                 1.72 |
|  2013 | String 4c   | String 4c          |                  1 |                            1 |                        0.43 |                      1 |                 0.43 |
|  2014 | String 4b   | String 4b          |                  1 |                            1 |                        0.43 |                      1 |                 0.43 |
|  2014 | String 4c   | String 4c          |                  1 |                            1 |                        0.43 |                      1 |                 0.43 |
|  2015 | String 4a   | String 4a          |                  2 |                            2 |                        0.86 |                      2 |                 0.86 |
|  2015 | String 4c   | String 4c          |                  2 |                            2 |                        0.86 |                      2 |                 0.86 |
|  2016 | String 4a   | String 4a          |                  1 |                            1 |                        0.43 |                      1 |                 0.43 |
|  2016 | String 4c   | String 4c          |                 11 |                           11 |                        4.74 |                     11 |                 4.74 |
|  2017 | String 4a   | String 4a          |                  4 |                            4 |                        1.72 |                      4 |                 1.72 |
|  2017 | String 4c   | String 4c          |                  8 |                            8 |                        3.45 |                      8 |                 3.45 |
|  2018 | String 4a   | String 4a          |                  2 |                            2 |                        0.86 |                      2 |                 0.86 |
|  2018 | String 4c   | String 4c          |                  3 |                            3 |                        1.29 |                      3 |                 1.29 |
|  2019 | String 4a   | String 4a          |                  3 |                            3 |                        1.29 |                      3 |                 1.29 |
|  2019 | String 4c   | String 4c          |                 12 |                           12 |                        5.17 |                     12 |                 5.17 |
|  2020 | String 4a   | String 4a          |                  4 |                            4 |                        1.72 |                      4 |                 1.72 |
|  2020 | String 4b   | String 4b          |                  2 |                            2 |                        0.86 |                      2 |                 0.86 |
|  2020 | String 4c   | String 4c          |                 16 |                           16 |                        6.9  |                     16 |                 6.9  |
|  2021 | String 4a   | String 4a          |                  8 |                            7 |                        3.02 |                      7 |                 3.02 |
|  2021 | String 4b   | String 4b          |                  1 |                            1 |                        0.43 |                      1 |                 0.43 |
|  2021 | String 4c   | String 4c          |                  9 |                            9 |                        3.88 |                      9 |                 3.88 |
|  2022 | String 4a   | String 4a          |                  3 |                            3 |                        1.29 |                      3 |                 1.29 |
|  2022 | String 4c   | String 4c          |                 12 |                           12 |                        5.17 |                     12 |                 5.17 |
|  2023 | String 4a   | String 4a          |                  9 |                            9 |                        3.88 |                      9 |                 3.88 |
|  2023 | String 4b   | String 4b          |                  3 |                            3 |                        1.29 |                      3 |                 1.29 |
|  2023 | String 4c   | String 4c          |                 17 |                           16 |                        6.9  |                     16 |                 6.9  |
|  2024 | String 4a   | String 4a          |                  8 |                            8 |                        3.45 |                      8 |                 3.45 |
|  2024 | String 4b   | String 4b          |                  5 |                            5 |                        2.16 |                      5 |                 2.16 |
|  2024 | String 4c   | String 4c          |                 10 |                           10 |                        4.31 |                     10 |                 4.31 |
|  2025 | String 2    | String 2           |                  3 |                            3 |                        1.29 |                      3 |                 1.29 |
|  2025 | String 4a   | String 4a          |                 16 |                           16 |                        6.9  |                     16 |                 6.9  |
|  2025 | String 4b   | String 4b          |                  4 |                            4 |                        1.72 |                      4 |                 1.72 |
|  2025 | String 4c   | String 4c          |                  9 |                            9 |                        3.88 |                      9 |                 3.88 |
|  2026 | String 2    | String 2           |                  2 |                            2 |                        0.86 |                      2 |                 0.86 |
|  2026 | String 3    | String 3           |                  1 |                            1 |                        0.43 |                      1 |                 0.43 |
|  2026 | String 4a   | String 4a          |                 14 |                           14 |                        6.03 |                     14 |                 6.03 |
|  2026 | String 4b   | String 4b          |                  5 |                            5 |                        2.16 |                      5 |                 2.16 |
|  2026 | String 4c   | String 4c          |                  3 |                            3 |                        1.29 |                      3 |                 1.29 |

* **Notas informativas e dicionário de campos:**
  * **Campos da tabela:** `ano`: Ano de publicação em quatro dígitos (YYYY) dentro da janela temporal válida.; `id_string`: Identificador da expressão booleana/string de busca conforme `00_string_busca.csv`.; `descricao_string`: Descrição ou eixo temático associado à string de busca no catálogo da Família 00.; `registros_brutos`: Total de linhas recuperadas na identificação bruta (`01_identificacao_bruta.csv`) antes da deduplicação.; `registros_unicos_primarios`: Obras únicas atribuídas primariamente (primeiro token) ao grupo na base consolidada.; `participacao_primaria_pct`: Percentual de `registros_unicos_primarios` em relação ao total do corpus único.; `alcance_total_unicos`: Total de obras únicas em que o grupo aparece (considerando coocorrência multivalorada).; `alcance_corpus_pct`: Percentual de `alcance_total_unicos` em relação ao total do corpus único.

### 3.1.2 Anos de Publicação por Base de Busca

|   ano | id_base        | nome_base      |   registros_brutos |   registros_unicos_primarios |   participacao_primaria_pct |   alcance_total_unicos |   alcance_corpus_pct |
|------:|:---------------|:---------------|-------------------:|-----------------------------:|----------------------------:|-----------------------:|---------------------:|
|  2009 | Google Scholar | Google Scholar |                  3 |                            3 |                        1.29 |                      3 |                 1.29 |
|  2010 | Google Scholar | Google Scholar |                  1 |                            1 |                        0.43 |                      1 |                 0.43 |
|  2011 | Google Scholar | Google Scholar |                  1 |                            1 |                        0.43 |                      1 |                 0.43 |
|  2012 | Google Scholar | Google Scholar |                  4 |                            4 |                        1.72 |                      4 |                 1.72 |
|  2013 | Google Scholar | Google Scholar |                  5 |                            5 |                        2.16 |                      5 |                 2.16 |
|  2014 | Google Scholar | Google Scholar |                  2 |                            2 |                        0.86 |                      2 |                 0.86 |
|  2015 | Google Scholar | Google Scholar |                  4 |                            4 |                        1.72 |                      4 |                 1.72 |
|  2016 | Google Scholar | Google Scholar |                 12 |                           12 |                        5.17 |                     12 |                 5.17 |
|  2017 | Google Scholar | Google Scholar |                 12 |                           12 |                        5.17 |                     12 |                 5.17 |
|  2018 | Google Scholar | Google Scholar |                  5 |                            5 |                        2.16 |                      5 |                 2.16 |
|  2019 | Google Scholar | Google Scholar |                 15 |                           15 |                        6.47 |                     15 |                 6.47 |
|  2020 | Google Scholar | Google Scholar |                 22 |                           22 |                        9.48 |                     22 |                 9.48 |
|  2021 | Google Scholar | Google Scholar |                 18 |                           17 |                        7.33 |                     17 |                 7.33 |
|  2022 | Google Scholar | Google Scholar |                 15 |                           15 |                        6.47 |                     15 |                 6.47 |
|  2023 | Google Scholar | Google Scholar |                 29 |                           28 |                       12.07 |                     28 |                12.07 |
|  2024 | Google Scholar | Google Scholar |                 23 |                           23 |                        9.91 |                     23 |                 9.91 |
|  2025 | Google Scholar | Google Scholar |                 29 |                           29 |                       12.5  |                     29 |                12.5  |
|  2025 | SciELO         | SciELO         |                  3 |                            3 |                        1.29 |                      3 |                 1.29 |
|  2026 | Google Scholar | Google Scholar |                 22 |                           22 |                        9.48 |                     22 |                 9.48 |
|  2026 | SciELO         | SciELO         |                  3 |                            3 |                        1.29 |                      3 |                 1.29 |

* **Notas informativas e dicionário de campos:**
  * **Campos da tabela:** `ano`: Ano de publicação em quatro dígitos (YYYY) dentro da janela temporal válida.; `id_base`: Identificador da base ou fonte de busca conforme `00_base_busca.csv` / `datapackage.json`.; `nome_base`: Nome legível da base de busca enriquecido a partir do catálogo da Família 00.; `registros_brutos`: Total de linhas recuperadas na identificação bruta (`01_identificacao_bruta.csv`) antes da deduplicação.; `registros_unicos_primarios`: Obras únicas atribuídas primariamente (primeiro token) ao grupo na base consolidada.; `participacao_primaria_pct`: Percentual de `registros_unicos_primarios` em relação ao total do corpus único.; `alcance_total_unicos`: Total de obras únicas em que o grupo aparece (considerando coocorrência multivalorada).; `alcance_corpus_pct`: Percentual de `alcance_total_unicos` em relação ao total do corpus único.

### 3.2.1 Distribuição Estimada por Idioma do Título (Base Completa)
- **Registros sem metadado oficial de idioma:** 232
- **Registros classificados via heurística léxica do título:** 218 (93.97% das lacunas)

| idioma_estimado   |   registros_totais |   participacao_corpus_pct |   via_metadado_oficial |   inferido_pelo_titulo |
|:------------------|-------------------:|--------------------------:|-----------------------:|-----------------------:|
| Português         |                191 |                     82.33 |                      0 |                    191 |
| Inglês            |                 27 |                     11.64 |                      0 |                     27 |
| Não identificado  |                 14 |                      6.03 |                      0 |                     14 |

* **Notas informativas e dicionário de campos:**
  * **Campos da tabela:** `idioma_estimado`: Idioma consolidado a partir do metadado oficial ou de heurística léxica sobre o título.; `registros_totais`: Total de obras atribuídas ao idioma na base completa.; `participacao_corpus_pct`: Percentual do item em relação ao total de registros da base completa.; `via_metadado_oficial`: Quantidade de registros cujo idioma veio preenchido na coluna de origem.; `inferido_pelo_titulo`: Quantidade de registros sem metadado oficial classificados por stopwords/heurística do título.

### 3.3.1 Tipologia Documental Estimada por Veículo de Publicação (Base Completa)
- **Registros classificados por inferência léxica do veículo:** 232 (100.0% do corpus)

| tipologia_documental          |   obras |   participacao_corpus_pct |   veiculos_distintos |
|:------------------------------|--------:|--------------------------:|---------------------:|
| Periódico Científico          |     113 |                     48.71 |                   98 |
| Outros / Não classificado     |     100 |                     43.1  |                   76 |
| Conferência / Anais de Evento |      18 |                      7.76 |                   17 |
| Livro / Série Editorial       |       1 |                      0.43 |                    1 |

* **Notas informativas e dicionário de campos:**
  * **Campos da tabela:** `tipologia_documental`: Categoria documental estimada (periódico, evento, repositório, livro ou não classificado).; `obras`: Quantidade de obras vinculadas à categoria ou ao autor.; `participacao_corpus_pct`: Percentual do item em relação ao total de registros da base completa.; `veiculos_distintos`: Quantidade de veículos de publicação distintos dentro da tipologia.

### 3.4 Principais Veículos de Publicação e Padrões de Concentração
- **Registros com veículo identificado:** 232 (sem informação: 0)
- **Total de veículos distintos:** 192
- **Veículos com apenas 1 registro (dispersão):** 178 (92.71% dos veículos)

| veiculo_publicacao                                                                              |   registros |   participacao_validos_pct |   acumulado_validos_pct |   participacao_corpus_pct | periodo_publicacao   |
|:------------------------------------------------------------------------------------------------|------------:|---------------------------:|------------------------:|--------------------------:|:---------------------|
| Google Scholar                                                                                  |          20 |                       8.62 |                    8.62 |                      8.62 | 2015–2026            |
| Cadernos do Aplicação                                                                           |           5 |                       2.16 |                   10.78 |                      2.16 | 2012–2025            |
| Currículo sem Fronteiras                                                                        |           4 |                       1.72 |                   12.5  |                      1.72 | 2009–2025            |
| Revista Espaço do Currículo                                                                     |           4 |                       1.72 |                   14.22 |                      1.72 | 2019–2025            |
| Brazilian Journal of Development                                                                |           3 |                       1.29 |                   15.51 |                      1.29 | 2019–2020            |
| Revista Interinstitucional Artes de Educar                                                      |           2 |                       0.86 |                   16.37 |                      0.86 | 2023–2026            |
| Fronteiras: Revista de História                                                                 |           2 |                       0.86 |                   17.23 |                      0.86 | 2020                 |
| Research, Society and Development                                                               |           2 |                       0.86 |                   18.09 |                      0.86 | 2021–2022            |
| Revista África e Africanidades                                                                  |           2 |                       0.86 |                   18.95 |                      0.86 | 2021                 |
| Simbiótica. Revista Eletrônica                                                                  |           2 |                       0.86 |                   19.81 |                      0.86 | 2013–2015            |
| Anais eletrônicos da IV Semana de História do Pontal / III Encontro de Ensino de História (UFU) |           2 |                       0.86 |                   20.67 |                      0.86 | 2016                 |
| Revistaft                                                                                       |           2 |                       0.86 |                   21.53 |                      0.86 | 2025                 |
| Práticas em Contabilidade e Gestão                                                              |           2 |                       0.86 |                   22.39 |                      0.86 | 2025                 |
| IOSR Journal of Humanities and Social Science (IOSR-JHSS)                                       |           2 |                       0.86 |                   23.25 |                      0.86 | 2021–2025            |
| Revista Brasileira de Educação Médica                                                           |           1 |                       0.43 |                   23.68 |                      0.43 | 2026                 |

* **Como interpretar os padrões gerados por essa tabela**
  * **Concentração (`acumulado_validos_pct`):** Mostra rapidamente se os 5 ou 10 primeiros veículos concentram uma parcela relevante do corpus.
  * **Taxa de dispersão (`taxa_dispersao_pct`):** Indica a proporção de veículos que aparecem uma única vez.

### 3.4.1 Veículos de Publicação por String de Busca (Base Completa)

| veiculo_publicacao                                                                              | id_string   | descricao_string   |   registros_unicos_primarios |   participacao_primaria_pct |   alcance_total_unicos |   alcance_corpus_pct |
|:------------------------------------------------------------------------------------------------|:------------|:-------------------|-----------------------------:|----------------------------:|-----------------------:|---------------------:|
| Google Scholar                                                                                  | String 4c   | String 4c          |                           10 |                        4.31 |                     10 |                 4.31 |
| Google Scholar                                                                                  | String 4a   | String 4a          |                            8 |                        3.45 |                      8 |                 3.45 |
| Google Scholar                                                                                  | String 4b   | String 4b          |                            2 |                        0.86 |                      2 |                 0.86 |
| Cadernos do Aplicação                                                                           | String 4c   | String 4c          |                            5 |                        2.16 |                      5 |                 2.16 |
| Currículo sem Fronteiras                                                                        | String 4c   | String 4c          |                            4 |                        1.72 |                      4 |                 1.72 |
| Revista Espaço do Currículo                                                                     | String 4c   | String 4c          |                            4 |                        1.72 |                      4 |                 1.72 |
| Brazilian Journal of Development                                                                | String 4c   | String 4c          |                            3 |                        1.29 |                      3 |                 1.29 |
| Anais eletrônicos da IV Semana de História do Pontal / III Encontro de Ensino de História (UFU) | String 4c   | String 4c          |                            2 |                        0.86 |                      2 |                 0.86 |
| Fronteiras: Revista de História                                                                 | String 4c   | String 4c          |                            2 |                        0.86 |                      2 |                 0.86 |
| IOSR Journal of Humanities and Social Science (IOSR-JHSS)                                       | String 4a   | String 4a          |                            2 |                        0.86 |                      2 |                 0.86 |
| Práticas em Contabilidade e Gestão                                                              | String 4a   | String 4a          |                            2 |                        0.86 |                      2 |                 0.86 |
| Research, Society and Development                                                               | String 4c   | String 4c          |                            2 |                        0.86 |                      2 |                 0.86 |
| Revista Interinstitucional Artes de Educar                                                      | String 2    | String 2           |                            1 |                        0.43 |                      1 |                 0.43 |
| Revista Interinstitucional Artes de Educar                                                      | String 4c   | String 4c          |                            1 |                        0.43 |                      1 |                 0.43 |
| Revista África e Africanidades                                                                  | String 4c   | String 4c          |                            2 |                        0.86 |                      2 |                 0.86 |
| Revistaft                                                                                       | String 4a   | String 4a          |                            2 |                        0.86 |                      2 |                 0.86 |
| Simbiótica. Revista Eletrônica                                                                  | String 4c   | String 4c          |                            2 |                        0.86 |                      2 |                 0.86 |
| Revista Brasileira de Educação Médica                                                           | String 2    | String 2           |                            1 |                        0.43 |                      1 |                 0.43 |

* **Notas informativas e dicionário de campos:**
  * **Campos da tabela:** `veiculo_publicacao`: Nome normalizado do periódico, conferência, repositório ou fonte informada.; `id_string`: Identificador da expressão booleana/string de busca conforme `00_string_busca.csv`.; `descricao_string`: Descrição ou eixo temático associado à string de busca no catálogo da Família 00.; `registros_unicos_primarios`: Obras únicas atribuídas primariamente (primeiro token) ao grupo na base consolidada.; `participacao_primaria_pct`: Percentual de `registros_unicos_primarios` em relação ao total do corpus único.; `alcance_total_unicos`: Total de obras únicas em que o grupo aparece (considerando coocorrência multivalorada).; `alcance_corpus_pct`: Percentual de `alcance_total_unicos` em relação ao total do corpus único.

### 3.4.2 Veículos de Publicação por Base de Busca (Base Completa)

| veiculo_publicacao                                                                              | id_base        | nome_base      |   registros_unicos_primarios |   participacao_primaria_pct |   alcance_total_unicos |   alcance_corpus_pct |
|:------------------------------------------------------------------------------------------------|:---------------|:---------------|-----------------------------:|----------------------------:|-----------------------:|---------------------:|
| Google Scholar                                                                                  | Google Scholar | Google Scholar |                           20 |                        8.62 |                     20 |                 8.62 |
| Cadernos do Aplicação                                                                           | Google Scholar | Google Scholar |                            5 |                        2.16 |                      5 |                 2.16 |
| Currículo sem Fronteiras                                                                        | Google Scholar | Google Scholar |                            4 |                        1.72 |                      4 |                 1.72 |
| Revista Espaço do Currículo                                                                     | Google Scholar | Google Scholar |                            4 |                        1.72 |                      4 |                 1.72 |
| Brazilian Journal of Development                                                                | Google Scholar | Google Scholar |                            3 |                        1.29 |                      3 |                 1.29 |
| Anais eletrônicos da IV Semana de História do Pontal / III Encontro de Ensino de História (UFU) | Google Scholar | Google Scholar |                            2 |                        0.86 |                      2 |                 0.86 |
| Fronteiras: Revista de História                                                                 | Google Scholar | Google Scholar |                            2 |                        0.86 |                      2 |                 0.86 |
| IOSR Journal of Humanities and Social Science (IOSR-JHSS)                                       | Google Scholar | Google Scholar |                            2 |                        0.86 |                      2 |                 0.86 |
| Práticas em Contabilidade e Gestão                                                              | Google Scholar | Google Scholar |                            2 |                        0.86 |                      2 |                 0.86 |
| Research, Society and Development                                                               | Google Scholar | Google Scholar |                            2 |                        0.86 |                      2 |                 0.86 |
| Revista Interinstitucional Artes de Educar                                                      | Google Scholar | Google Scholar |                            1 |                        0.43 |                      1 |                 0.43 |
| Revista Interinstitucional Artes de Educar                                                      | SciELO         | SciELO         |                            1 |                        0.43 |                      1 |                 0.43 |
| Revista África e Africanidades                                                                  | Google Scholar | Google Scholar |                            2 |                        0.86 |                      2 |                 0.86 |
| Revistaft                                                                                       | Google Scholar | Google Scholar |                            2 |                        0.86 |                      2 |                 0.86 |
| Simbiótica. Revista Eletrônica                                                                  | Google Scholar | Google Scholar |                            2 |                        0.86 |                      2 |                 0.86 |
| Revista Brasileira de Educação Médica                                                           | SciELO         | SciELO         |                            1 |                        0.43 |                      1 |                 0.43 |

* **Notas informativas e dicionário de campos:**
  * **Campos da tabela:** `veiculo_publicacao`: Nome normalizado do periódico, conferência, repositório ou fonte informada.; `id_base`: Identificador da base ou fonte de busca conforme `00_base_busca.csv` / `datapackage.json`.; `nome_base`: Nome legível da base de busca enriquecido a partir do catálogo da Família 00.; `registros_unicos_primarios`: Obras únicas atribuídas primariamente (primeiro token) ao grupo na base consolidada.; `participacao_primaria_pct`: Percentual de `registros_unicos_primarios` em relação ao total do corpus único.; `alcance_total_unicos`: Total de obras únicas em que o grupo aparece (considerando coocorrência multivalorada).; `alcance_corpus_pct`: Percentual de `alcance_total_unicos` em relação ao total do corpus único.

### 3.5 Autores Mais Recorrentes (Base Completa)
- **Obras com autoria identificada:** 232 (sem autor informado: 0)
- **Total de autores distintos:** 678 (média de 3.0 autores/obra)
- **Autores com múltiplas obras (≥ 2 obras):** 14
- **Autores com apenas 1 obra (índice de transitoriedade):** 664 (97.94% dos autores)

| autor                            |   obras |   participacao_corpus_pct |   participacao_obras_validas_pct | periodo_atuacao   |
|:---------------------------------|--------:|--------------------------:|---------------------------------:|:------------------|
| Santos                           |       4 |                      1.72 |                             1.72 | 2018–2025         |
| Maldonado, Daniel Teixeira       |       3 |                      1.29 |                             1.29 | 2022–2025         |
| Oliveira                         |       3 |                      1.29 |                             1.29 | 2016–2021         |
| Paiva, Adriano Toledo            |       2 |                      0.86 |                             0.86 | 2018–2020         |
| Amorim, Aparecida                |       2 |                      0.86 |                             0.86 | 2018–2020         |
| Coelho, Wilma de Nazaré Baía     |       2 |                      0.86 |                             0.86 | 2023–2024         |
| Barbosa, Izabel Espindola        |       2 |                      0.86 |                             0.86 | 2016–2023         |
| Rodrigues, Vinicius Alves        |       2 |                      0.86 |                             0.86 | 2023–2026         |
| Anastacio, Marco Antonio Sanches |       2 |                      0.86 |                             0.86 | 2023–2026         |
| Silva                            |       2 |                      0.86 |                             0.86 | 2016–2019         |
| Quartiero, Eliana                |       2 |                      0.86 |                             0.86 | 2016              |
| Regiani, Álvaro Ribeiro          |       2 |                      0.86 |                             0.86 | 2016–2020         |
| Tavares                          |       2 |                      0.86 |                             0.86 | 2021–2025         |
| Toledo, Luciano Augusto          |       2 |                      0.86 |                             0.86 | 2025              |
| Schlemmer, Eliane                |       1 |                      0.43 |                             0.43 | 2026              |

### 3.5.1 Autores com Múltiplas Obras no Conjunto de Dados Completo

| autor                            |   obras |   participacao_corpus_pct | periodo_atuacao   | obras_identificadas                                                                                                                                                                                                                                                                                                   |
|:---------------------------------|--------:|--------------------------:|:------------------|:----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| Santos                           |       4 |                      1.72 | 2018–2025         | Os direitos difusos para o ensino das relações étnico-raciais: um... (2023) | “Nossa voz, nossa vez”: as relações étnico-raciais no estágio sup... (2025) | III Congresso Ibero-Americano de Humanidades, Ciências e Educação... (2018) | (Des)pensar as colonialidades para a form(ação) docente: Língua m... (2021) |
| Maldonado, Daniel Teixeira       |       3 |                      1.29 | 2022–2025         | Interseccionalidade e justiça curricular: reflexões iniciais de u... (2024) | Por uma epistemologia crítico-libertadora da Educação Física escolar (2022) | As danças nas aulas de Educação Física Escolar: tematização e pro... (2025)                                                                               |
| Oliveira                         |       3 |                      1.29 | 2016–2021         | Por que estamos falando sobre nossos cabelos? Representações soci... (2017) | Anais do XIII Seminário Nacional O Uno e o Diverso na Educação Es... (2016) | O Projeto Político Pedagógico no Ensino Superior oportuniza discu... (2021)                                                                               |
| Paiva, Adriano Toledo            |       2 |                      0.86 | 2018–2020         | Grupos de pesquisas em educação e relações étnico-raciais no Bras... (2020) | Educação e Relações Étnico-raciais: Uma análise sobre os Grupos d... (2018)                                                                                                                                                             |
| Amorim, Aparecida                |       2 |                      0.86 | 2018–2020         | Grupos de pesquisas em educação e relações étnico-raciais no Bras... (2020) | Educação e Relações Étnico-raciais: Uma análise sobre os Grupos d... (2018)                                                                                                                                                             |
| Coelho, Wilma de Nazaré Baía     |       2 |                      0.86 | 2023–2024         | A ERER na educação básica: o trato com a diversidade cultural em ... (2023) | As singularidades regionais no ensino de história nos currículos ... (2024)                                                                                                                                                             |
| Barbosa, Izabel Espindola        |       2 |                      0.86 | 2016–2023         | AFRICANIDADES: Novos caminhos, primeiros passos (2016) | Perspectivas autoformativas para a docência orientada: uma anális... (2023)                                                                                                                                                                                  |
| Rodrigues, Vinicius Alves        |       2 |                      0.86 | 2023–2026         | Inteligência Artificial na educação: potencialidades, desafios e ... (2023) | Análise das percepções de estudantes do Ensino Médio Técnico sobr... (2026)                                                                                                                                                             |
| Anastacio, Marco Antonio Sanches |       2 |                      0.86 | 2023–2026         | Inteligência Artificial na educação: potencialidades, desafios e ... (2023) | Análise das percepções de estudantes do Ensino Médio Técnico sobr... (2026)                                                                                                                                                             |
| Silva                            |       2 |                      0.86 | 2016–2019         | Intelectuais, ditadura e modernização em Santa Catarina (2019) | Ensino de História no Ensino Médio: desenvolvendo a arte de ensinar (2016)                                                                                                                                                                           |
| Quartiero, Eliana                |       2 |                      0.86 | 2016              | Estudos descoloniais: Epistemologias do sul e educação | Diferenças e desigualdades em um projeto de educação a distância (2016)                                                                                                                                                                                      |
| Regiani, Álvaro Ribeiro          |       2 |                      0.86 | 2016–2020         | Olhares de gênero e interseccionalidade no ensino de História. Re... (2020) | “Pelo Malo”: Reflexões sobre diversidade e representatividade nas... (2016)                                                                                                                                                             |
| Tavares                          |       2 |                      0.86 | 2021–2025         | Trabalhar e obedecer para merecer: as representações de feminilid... (2021) | Direitos Humanos, Equidade Racial e Formação Policial: Experiênci... (2025)                                                                                                                                                             |
| Toledo, Luciano Augusto          |       2 |                      0.86 | 2025              | A aplicação da Inteligência Artificial pelo mercado financeiro br... (2025) | Inteligência Artificial e personalização de experiências de consu... (2025)                                                                                                                                                             |

* **Notas informativas e dicionário de campos:**
  * **Campos da tabela:** `autor`: Nome padronizado do autor extraído do campo `autores`.; `obras`: Quantidade de obras vinculadas à categoria ou ao autor.; `participacao_corpus_pct`: Percentual do item em relação ao total de registros da base completa.; `periodo_atuacao`: Faixa temporal (`YYYY–YYYY`) ou ano único de produção do autor no corpus.; `obras_identificadas`: Lista resumida das obras associadas ao autor (título truncado e ano).

### 3.5.2 Perfil de Coautoria e Tamanho das Equipes (Base Completa)
- **Média de autores por obra:** 3.0
- **Mediana de autores por obra:** 2.0
- **Número máximo de autores em uma obra:** 14

| configuracao_autoria                   |   obras |   participacao_obras_validas_pct |   participacao_corpus_pct |
|:---------------------------------------|--------:|---------------------------------:|--------------------------:|
| Autoria única (1 autor)                |      17 |                             7.33 |                      7.33 |
| Coautoria pequena (2 a 3 autores)      |     167 |                            71.98 |                     71.98 |
| Coautoria ampliada (4 ou mais autores) |      48 |                            20.69 |                     20.69 |

* **Notas informativas e dicionário de campos:**
  * **Campos da tabela:** `configuracao_autoria`: Faixa de tamanho da equipe autoral (autoria única, pequena ou ampliada).; `obras`: Quantidade de obras vinculadas à categoria ou ao autor.; `participacao_obras_validas_pct`: Percentual em relação ao total de obras com metadado válido na dimensão.; `participacao_corpus_pct`: Percentual do item em relação ao total de registros da base completa.

### 3.6 Top 20 Palavras-Chave / Descritores
| termo                                |   frequencia |
|:-------------------------------------|-------------:|
| teacher professional development     |           12 |
| algorithmic bias                     |           11 |
| artificial intelligence in education |           10 |
| ai ethics                            |            7 |
| artificial intelligence              |            7 |
| law 10.639/2003                      |            7 |
| racism                               |            5 |
| brazil                               |            5 |
| anti-racist education                |            5 |
| ethnic-racial relations education    |            5 |
| generative ai                        |            4 |
| personalized learning                |            4 |
| critical pedagogy                    |            4 |
| social inequality                    |            4 |
| affirmative action                   |            4 |
| physical education                   |            4 |
| student privacy                      |            3 |
| digital divide                       |            3 |
| virtual learning environments        |            3 |
| educational equity                   |            3 |

* **Notas informativas e dicionário de campos:**
  * Termo líder: teacher professional development (12 ocorrências).
  * **Campos da tabela:** `termo`: Descritor ou palavra-chave normalizada extraída de `palavras_chave`.; `frequencia`: Número de ocorrências do descritor nos registros do corpus.

### 3.7 Frequência de Palavras nos Títulos (Base Completa)
| palavra_titulo   |   ocorrencias_totais |   obras_presentes |   cobertura_obras_validas_pct |   cobertura_corpus_pct |
|:-----------------|---------------------:|------------------:|------------------------------:|-----------------------:|
| educacao         |                   62 |                57 |                         24.57 |                  24.57 |
| artificial       |                   40 |                40 |                         17.24 |                  17.24 |
| inteligencia     |                   39 |                39 |                         16.81 |                  16.81 |
| ensino           |                   33 |                30 |                         12.93 |                  12.93 |
| historia         |                   18 |                18 |                          7.76 |                   7.76 |
| formacao         |                   18 |                18 |                          7.76 |                   7.76 |
| desafios         |                   14 |                14 |                          6.03 |                   6.03 |
| docente          |                   12 |                12 |                          5.17 |                   5.17 |
| brasil           |                   11 |                10 |                          4.31 |                   4.31 |
| escolar          |                   11 |                11 |                          4.74 |                   4.74 |
| relacoes         |                   10 |                10 |                          4.31 |                   4.31 |
| professores      |                   10 |                10 |                          4.31 |                   4.31 |
| medio            |                    9 |                 9 |                          3.88 |                   3.88 |
| era              |                    8 |                 8 |                          3.45 |                   3.45 |
| learning         |                    8 |                 6 |                          2.59 |                   2.59 |
| etnico-raciais   |                    8 |                 8 |                          3.45 |                   3.45 |
| direito          |                    8 |                 7 |                          3.02 |                   3.02 |
| uso              |                    7 |                 7 |                          3.02 |                   3.02 |
| estudantes       |                    7 |                 7 |                          3.02 |                   3.02 |
| racial           |                    7 |                 7 |                          3.02 |                   3.02 |

* **Notas informativas e dicionário de campos:**
  * Resumo de títulos: 62 ocorrências totais, presentes em 57 obras (24.57% do corpus).
  * **Campos da tabela:** `palavra_titulo`: Token lexical relevante extraído do título após remoção de stopwords.; `ocorrencias_totais`: Total de vezes que o termo aparece somando todas as ocorrências no corpus.; `obras_presentes`: Quantidade de obras distintas que contêm o termo ao menos uma vez.; `cobertura_obras_validas_pct`: Percentual de `obras_presentes` sobre o total de obras com texto válido.

### 3.8 Frequência de Palavras nos Resumos (Base Completa)
| palavra_resumo   |   ocorrencias_totais |   obras_presentes |   cobertura_obras_validas_pct |   cobertura_corpus_pct |
|:-----------------|---------------------:|------------------:|------------------------------:|-----------------------:|
| educacao         |                   97 |                39 |                         40.21 |                  16.81 |
| ensino           |                   60 |                25 |                         25.77 |                  10.78 |
| formacao         |                   50 |                20 |                         20.62 |                   8.62 |
| artificial       |                   30 |                20 |                         20.62 |                   8.62 |
| social           |                   27 |                12 |                         12.37 |                   5.17 |
| relacoes         |                   26 |                15 |                         15.46 |                   6.47 |
| praticas         |                   25 |                17 |                         17.53 |                   7.33 |
| historia         |                   24 |                10 |                         10.31 |                   4.31 |
| docente          |                   23 |                12 |                         12.37 |                   5.17 |
| estudantes       |                   23 |                14 |                         14.43 |                   6.03 |
| inteligencia     |                   22 |                16 |                         16.49 |                   6.9  |
| dados            |                   21 |                17 |                         17.53 |                   7.33 |
| professores      |                   21 |                11 |                         11.34 |                   4.74 |
| uso              |                   20 |                14 |                         14.43 |                   6.03 |
| alem             |                   19 |                16 |                         16.49 |                   6.9  |
| experiencias     |                   19 |                13 |                         13.4  |                   5.6  |
| campo            |                   19 |                14 |                         14.43 |                   6.03 |
| meio             |                   19 |                16 |                         16.49 |                   6.9  |
| necessidade      |                   18 |                16 |                         16.49 |                   6.9  |
| sociais          |                   18 |                15 |                         15.46 |                   6.47 |

* **Notas informativas e dicionário de campos:**
  * Resumo de resumos: 97 ocorrências totais, presentes em 39 obras (16.81% do corpus).
  * **Campos da tabela:** `palavra_resumo`: Token lexical relevante extraído do resumo após remoção de stopwords.; `ocorrencias_totais`: Total de vezes que o termo aparece somando todas as ocorrências no corpus.; `obras_presentes`: Quantidade de obras distintas que contêm o termo ao menos uma vez.; `cobertura_obras_validas_pct`: Percentual de `obras_presentes` sobre o total de obras com texto válido.

## 4. Artefatos Gerados
- `dados/resumo_01_prisma_bases.csv`
- `dados/resumo_01_rendimento_strings.csv`
- `dados/resumo_01_completude.csv`
- `dados/resumo_01_veiculos_publicacao.csv`
- `dados/resumo_01_distribuicao_anual.csv`
- `dados/resumo_01_autores_recorrentes.csv`
- `dados/resumo_01_autores_multiplas_obras.csv`
- `dados/resumo_01_strings_por_base.csv`
- `dados/resumo_01_palavras_titulos.csv`
- `dados/resumo_01_palavras_resumos.csv`
- `dados/resumo_01_anos_por_string.csv`
- `dados/resumo_01_anos_por_base.csv`
- `dados/resumo_01_veiculos_por_string.csv`
- `dados/resumo_01_veiculos_por_base.csv`
- `dados/resumo_01_doi_url_por_string.csv`
- `dados/resumo_01_doi_url_por_base.csv`
- `dados/resumo_01_idioma_estimado_titulos.csv`
- `dados/resumo_01_perfil_coautoria.csv`
- `dados/resumo_01_diagnostico_qualidade_metadados.csv`
- `dados/resumo_01_tipologia_por_veiculo.csv`
- `figuras/01_anos_por_base.png`
- `figuras/01_anos_por_string.png`
- `figuras/01_completude_enriquecimento.png`
- `figuras/01_diagnostico_qualidade_metadados.png`
- `figuras/01_doi_url_por_base.png`
- `figuras/01_doi_url_por_string.png`
- `figuras/01_evolucao_temporal.png`
- `figuras/01_idioma_estimado_titulos.png`
- `figuras/01_perfil_coautoria.png`
- `figuras/01_prisma_identificacao_bases.png`
- `figuras/01_rendimento_strings.png`
- `figuras/01_resolucao_links_doi.png`
- `figuras/01_strings_por_base.png`
- `figuras/01_tipologia_por_veiculo.png`
- `figuras/01_top_autores_recorrentes.png`
- `figuras/01_top_palavras_chave.png`
- `figuras/01_top_palavras_resumos.png`
- `figuras/01_top_palavras_titulos.png`
- `figuras/01_top_veiculos_publicacao.png`
- `figuras/01_veiculos_por_base.png`
- `figuras/01_veiculos_por_string.png`
