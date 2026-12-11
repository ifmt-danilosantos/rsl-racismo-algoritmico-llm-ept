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

### 1.2 Rendimento e Alcance por String de Busca
- **Obras recuperadas por múltiplas strings simultaneamente:** 0 (0.0% do corpus único)

| id_string   | descricao_string   |   registros_brutos |   duplicatas_removidas |   registros_unicos_primarios |   precisao_primaria_pct |   participacao_primaria_pct |   alcance_total_unicos |   alcance_corpus_pct |
|:------------|:-------------------|-------------------:|-----------------------:|-----------------------------:|------------------------:|----------------------------:|-----------------------:|---------------------:|
| String 4c   | String 4c          |                125 |                      1 |                          124 |                   99.2  |                       53.45 |                    124 |                53.45 |
| String 4a   | String 4a          |                 81 |                      1 |                           80 |                   98.77 |                       34.48 |                     80 |                34.48 |
| String 4b   | String 4b          |                 22 |                      0 |                           22 |                  100    |                        9.48 |                     22 |                 9.48 |
| String 2    | String 2           |                  5 |                      0 |                            5 |                  100    |                        2.16 |                      5 |                 2.16 |
| String 3    | String 3           |                  1 |                      0 |                            1 |                  100    |                        0.43 |                      1 |                 0.43 |

### 1.3 Strings com Obras Identificadas por Base de Busca
| id_base        | nome_base      | id_string   | descricao_string   |   registros_brutos |   registros_unicos_primarios |   participacao_primaria_pct |   alcance_total_unicos |   alcance_corpus_pct |
|:---------------|:---------------|:------------|:-------------------|-------------------:|-----------------------------:|----------------------------:|-----------------------:|---------------------:|
| Google Scholar | Google Scholar | String 4c   | String 4c          |                125 |                          124 |                       53.45 |                    124 |                53.45 |
| Google Scholar | Google Scholar | String 4a   | String 4a          |                 81 |                           80 |                       34.48 |                     80 |                34.48 |
| Google Scholar | Google Scholar | String 4b   | String 4b          |                 22 |                           22 |                        9.48 |                     22 |                 9.48 |
| SciELO         | SciELO         | String 2    | String 2           |                  5 |                            5 |                        2.16 |                      5 |                 2.16 |
| SciELO         | SciELO         | String 3    | String 3           |                  1 |                            1 |                        0.43 |                      1 |                 0.43 |

## 2. Auditoria de Completude e Acessibilidade (Pré vs. Pós-Enriquecimento)
| campo          |   completude_bruta_pct |   completude_completa_pct |   ganho_pp |
|:---------------|-----------------------:|--------------------------:|-----------:|
| titulo         |                 100    |                    100    |       0    |
| autores        |                 100    |                    100    |       0    |
| ano            |                  97.44 |                     99.14 |       1.7  |
| resumo         |                   0    |                     72.84 |      72.84 |
| palavras_chave |                   0    |                     77.16 |      77.16 |

### 2.3 Diagnóstico de Qualidade e Integridade dos Metadados (Base Completa)
- **Obras com metadados essenciais 100% íntegros:** 169 (72.84% do corpus)
- **Obras com pelo menos uma pendência ou anomalia:** 63

| indicador_qualidade                                   | dimensao     | severidade   |   registros_afetados |   participacao_corpus_pct |
|:------------------------------------------------------|:-------------|:-------------|---------------------:|--------------------------:|
| Resumo (abstract) ausente                             | Completude   | Média        |                   63 |                     27.16 |
| Palavras-chave ausentes                               | Completude   | Baixa        |                   53 |                     22.84 |
| Ano de publicação ausente ou inválido                 | Completude   | Alta         |                    2 |                      0.86 |
| Autoria ausente ou genérica (ex.: anonymous / et al.) | Completude   | Média        |                    0 |                      0    |
| Registros com títulos idênticos/duplicados residuais  | Unicidade    | Alta         |                    0 |                      0    |
| Título ausente ou vazio                               | Completude   | Alta         |                    0 |                      0    |
| Título excessivamente curto (< 15 caracteres)         | Consistência | Média        |                    0 |                      0    |

## 3. Perfil Bibliométrico Descritivo do Corpus Identificado

### 3.1 Distribuição Anual das Obras (Base Completa)
- **Obras com ano de publicação válido:** 230 (sem ano informado/fora do intervalo: 2)
- **Intervalo temporal identificado:** 2009 a 2026
- **Ano de maior produção (pico):** 2025 (32 obras)

|   ano |   publicacoes |   participacao_validos_pct |   acumulado_pct | variacao_anual_pct   |
|------:|--------------:|---------------------------:|----------------:|:---------------------|
|  2009 |             4 |                       1.74 |            1.74 | -                    |
|  2010 |             1 |                       0.43 |            2.17 | -75.0%               |
|  2011 |             1 |                       0.43 |            2.6  | +0.0%                |
|  2012 |             4 |                       1.74 |            4.34 | +300.0%              |
|  2013 |             5 |                       2.17 |            6.51 | +25.0%               |
|  2014 |             2 |                       0.87 |            7.38 | -60.0%               |
|  2015 |             5 |                       2.17 |            9.55 | +150.0%              |
|  2016 |            12 |                       5.22 |           14.77 | +140.0%              |
|  2017 |            12 |                       5.22 |           19.99 | +0.0%                |
|  2018 |             5 |                       2.17 |           22.16 | -58.3%               |
|  2019 |            15 |                       6.52 |           28.68 | +200.0%              |
|  2020 |            22 |                       9.57 |           38.25 | +46.7%               |
|  2021 |            18 |                       7.83 |           46.08 | -18.2%               |
|  2022 |            15 |                       6.52 |           52.6  | -16.7%               |
|  2023 |            29 |                      12.61 |           65.21 | +93.3%               |
|  2024 |            23 |                      10    |           75.21 | -20.7%               |
|  2025 |            32 |                      13.91 |           89.12 | +39.1%               |
|  2026 |            25 |                      10.87 |           99.99 | -21.9%               |

### 3.1.1 Anos de Publicação por String de Busca
|   ano | id_string   | descricao_string   |   registros_brutos |   registros_unicos_primarios |   participacao_primaria_pct |   alcance_total_unicos |   alcance_corpus_pct |
|------:|:------------|:-------------------|-------------------:|-----------------------------:|----------------------------:|-----------------------:|---------------------:|
|  2009 | String 4a   | String 4a          |                  1 |                            1 |                        0.43 |                      1 |                 0.43 |
|  2009 | String 4c   | String 4c          |                  2 |                            3 |                        1.29 |                      3 |                 1.29 |
|  2010 | String 4b   | String 4b          |                  1 |                            1 |                        0.43 |                      1 |                 0.43 |
|  2011 | String 4a   | String 4a          |                  1 |                            1 |                        0.43 |                      1 |                 0.43 |
|  2012 | String 4a   | String 4a          |                  1 |                            1 |                        0.43 |                      1 |                 0.43 |
|  2012 | String 4c   | String 4c          |                  3 |                            3 |                        1.29 |                      3 |                 1.29 |
|  2013 | String 4a   | String 4a          |                  4 |                            4 |                        1.72 |                      4 |                 1.72 |
|  2013 | String 4c   | String 4c          |                  1 |                            1 |                        0.43 |                      1 |                 0.43 |
|  2014 | String 4b   | String 4b          |                  1 |                            1 |                        0.43 |                      1 |                 0.43 |
|  2014 | String 4c   | String 4c          |                  1 |                            1 |                        0.43 |                      1 |                 0.43 |
|  2015 | String 4a   | String 4a          |                  2 |                            2 |                        0.86 |                      2 |                 0.86 |
|  2015 | String 4c   | String 4c          |                  2 |                            3 |                        1.29 |                      3 |                 1.29 |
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
|  2021 | String 4c   | String 4c          |                  9 |                           10 |                        4.31 |                     10 |                 4.31 |
|  2022 | String 4a   | String 4a          |                  3 |                            3 |                        1.29 |                      3 |                 1.29 |
|  2022 | String 4c   | String 4c          |                 12 |                           12 |                        5.17 |                     12 |                 5.17 |
|  2023 | String 4a   | String 4a          |                  9 |                            9 |                        3.88 |                      9 |                 3.88 |
|  2023 | String 4b   | String 4b          |                  3 |                            3 |                        1.29 |                      3 |                 1.29 |
|  2023 | String 4c   | String 4c          |                 17 |                           17 |                        7.33 |                     17 |                 7.33 |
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

### 3.1.2 Anos de Publicação por Base de Busca
|   ano | id_base        | nome_base      |   registros_brutos |   registros_unicos_primarios |   participacao_primaria_pct |   alcance_total_unicos |   alcance_corpus_pct |
|------:|:---------------|:---------------|-------------------:|-----------------------------:|----------------------------:|-----------------------:|---------------------:|
|  2009 | Google Scholar | Google Scholar |                  3 |                            4 |                        1.72 |                      4 |                 1.72 |
|  2010 | Google Scholar | Google Scholar |                  1 |                            1 |                        0.43 |                      1 |                 0.43 |
|  2011 | Google Scholar | Google Scholar |                  1 |                            1 |                        0.43 |                      1 |                 0.43 |
|  2012 | Google Scholar | Google Scholar |                  4 |                            4 |                        1.72 |                      4 |                 1.72 |
|  2013 | Google Scholar | Google Scholar |                  5 |                            5 |                        2.16 |                      5 |                 2.16 |
|  2014 | Google Scholar | Google Scholar |                  2 |                            2 |                        0.86 |                      2 |                 0.86 |
|  2015 | Google Scholar | Google Scholar |                  4 |                            5 |                        2.16 |                      5 |                 2.16 |
|  2016 | Google Scholar | Google Scholar |                 12 |                           12 |                        5.17 |                     12 |                 5.17 |
|  2017 | Google Scholar | Google Scholar |                 12 |                           12 |                        5.17 |                     12 |                 5.17 |
|  2018 | Google Scholar | Google Scholar |                  5 |                            5 |                        2.16 |                      5 |                 2.16 |
|  2019 | Google Scholar | Google Scholar |                 15 |                           15 |                        6.47 |                     15 |                 6.47 |
|  2020 | Google Scholar | Google Scholar |                 22 |                           22 |                        9.48 |                     22 |                 9.48 |
|  2021 | Google Scholar | Google Scholar |                 18 |                           18 |                        7.76 |                     18 |                 7.76 |
|  2022 | Google Scholar | Google Scholar |                 15 |                           15 |                        6.47 |                     15 |                 6.47 |
|  2023 | Google Scholar | Google Scholar |                 29 |                           29 |                       12.5  |                     29 |                12.5  |
|  2024 | Google Scholar | Google Scholar |                 23 |                           23 |                        9.91 |                     23 |                 9.91 |
|  2025 | Google Scholar | Google Scholar |                 29 |                           29 |                       12.5  |                     29 |                12.5  |
|  2025 | SciELO         | SciELO         |                  3 |                            3 |                        1.29 |                      3 |                 1.29 |
|  2026 | Google Scholar | Google Scholar |                 22 |                           22 |                        9.48 |                     22 |                 9.48 |
|  2026 | SciELO         | SciELO         |                  3 |                            3 |                        1.29 |                      3 |                 1.29 |

### 3.2.1 Distribuição Estimada por Idioma do Título (Base Completa)
- **Registros sem metadado oficial de idioma:** 232
- **Registros classificados via heurística léxica do título:** 226 (97.41% das lacunas)

| idioma_estimado   |   registros_totais |   participacao_corpus_pct |   via_metadado_oficial |   inferido_pelo_titulo |
|:------------------|-------------------:|--------------------------:|-----------------------:|-----------------------:|
| Português         |                186 |                     80.17 |                      0 |                    186 |
| Inglês            |                 28 |                     12.07 |                      0 |                     28 |
| Espanhol          |                 12 |                      5.17 |                      0 |                     12 |
| Não identificado  |                  6 |                      2.59 |                      0 |                      6 |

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

### 3.5.2 Perfil de Coautoria e Tamanho das Equipes (Base Completa)
- **Média de autores por obra:** 3.0
- **Mediana de autores por obra:** 2.0
- **Número máximo de autores em uma obra:** 14

| configuracao_autoria                   |   obras |   participacao_obras_validas_pct |   participacao_corpus_pct |
|:---------------------------------------|--------:|---------------------------------:|--------------------------:|
| Autoria única (1 autor)                |      17 |                             7.33 |                      7.33 |
| Coautoria pequena (2 a 3 autores)      |     167 |                            71.98 |                     71.98 |
| Coautoria ampliada (4 ou mais autores) |      48 |                            20.69 |                     20.69 |

### 3.6 Top 20 Palavras-Chave / Descritores
| termo                                |   frequencia |
|:-------------------------------------|-------------:|
| teacher professional development     |           12 |
| algorithmic bias                     |           11 |
| artificial intelligence in education |           11 |
| artificial intelligence              |            9 |
| racism                               |            8 |
| educação                             |            8 |
| inteligência artificial              |            8 |
| personalized learning                |            6 |
| law 10.639/2003                      |            6 |
| student privacy                      |            5 |
| brazil                               |            5 |
| affirmative action                   |            5 |
| currículo                            |            5 |
| ensino superior                      |            5 |
| ai ethics                            |            4 |
| afro-brazilian history and culture   |            4 |
| anti-racist education                |            4 |
| public policy                        |            4 |
| ensino médio                         |            4 |
| history education                    |            4 |

### 3.7 Frequência de Palavras nos Títulos (Base Completa)
| palavra_titulo   |   ocorrencias_totais |   obras_presentes |   cobertura_obras_validas_pct |   cobertura_corpus_pct |
|:-----------------|---------------------:|------------------:|------------------------------:|-----------------------:|
| educação         |                   62 |                57 |                         24.57 |                  24.57 |
| artificial       |                   40 |                40 |                         17.24 |                  17.24 |
| inteligência     |                   36 |                36 |                         15.52 |                  15.52 |
| ensino           |                   33 |                30 |                         12.93 |                  12.93 |
| história         |                   18 |                18 |                          7.76 |                   7.76 |
| formação         |                   18 |                18 |                          7.76 |                   7.76 |
| desafios         |                   13 |                13 |                          5.6  |                   5.6  |
| reflexões        |                   13 |                13 |                          5.6  |                   5.6  |
| docente          |                   12 |                12 |                          5.17 |                   5.17 |
| brasil           |                   11 |                10 |                          4.31 |                   4.31 |
| escolar          |                   11 |                11 |                          4.74 |                   4.74 |
| relações         |                   10 |                10 |                          4.31 |                   4.31 |
| professores      |                   10 |                10 |                          4.31 |                   4.31 |
| médio            |                    9 |                 9 |                          3.88 |                   3.88 |
| era              |                    8 |                 8 |                          3.45 |                   3.45 |
| learning         |                    8 |                 6 |                          2.59 |                   2.59 |
| étnico-raciais   |                    8 |                 8 |                          3.45 |                   3.45 |
| direito          |                    8 |                 7 |                          3.02 |                   3.02 |
| estudantes       |                    7 |                 7 |                          3.02 |                   3.02 |
| racial           |                    7 |                 7 |                          3.02 |                   3.02 |

### 3.8 Frequência de Palavras nos Resumos (Base Completa)
| palavra_resumo   |   ocorrencias_totais |   obras_presentes |   cobertura_obras_validas_pct |   cobertura_corpus_pct |
|:-----------------|---------------------:|------------------:|------------------------------:|-----------------------:|
| educação         |                  163 |                70 |                         41.42 |                  30.17 |
| ensino           |                  109 |                51 |                         30.18 |                  21.98 |
| formação         |                   76 |                34 |                         20.12 |                  14.66 |
| não              |                   59 |                43 |                         25.44 |                  18.53 |
| artificial       |                   54 |                33 |                         19.53 |                  14.22 |
| este             |                   54 |                47 |                         27.81 |                  20.26 |
| social           |                   52 |                25 |                         14.79 |                  10.78 |
| partir           |                   51 |                36 |                         21.3  |                  15.52 |
| história         |                   46 |                20 |                         11.83 |                   8.62 |
| tem              |                   42 |                31 |                         18.34 |                  13.36 |
| práticas         |                   41 |                27 |                         15.98 |                  11.64 |
| estudantes       |                   41 |                24 |                         14.2  |                  10.34 |
| campo            |                   39 |                26 |                         15.38 |                  11.21 |
| dados            |                   37 |                28 |                         16.57 |                  12.07 |
| relações         |                   37 |                24 |                         14.2  |                  10.34 |
| docente          |                   36 |                20 |                         11.83 |                   8.62 |
| inteligência     |                   35 |                23 |                         13.61 |                   9.91 |
| professores      |                   35 |                19 |                         11.24 |                   8.19 |
| lei              |                   34 |                15 |                          8.88 |                   6.47 |
| cultura          |                   33 |                24 |                         14.2  |                  10.34 |

## 4. Artefatos Gerados
- `dados/resumo_01_prisma_bases.csv`
- `dados/resumo_01_rendimento_strings.csv`
- `dados/resumo_01_veiculos_publicacao.csv`
- `dados/resumo_01_distribuicao_anual.csv`
- `dados/resumo_01_autores_recorrentes.csv`
- `dados/resumo_01_strings_por_base.csv`
- `dados/resumo_01_autores_multiplas_obras.csv`
- `figuras/01_strings_por_base.png`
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
- `figuras/01_tipologia_por_veiculo.png`
- `figuras/01_diagnostico_qualidade_metadados.png`
- `figuras/01_perfil_coautoria.png`
- `figuras/01_idioma_estimado_titulos.png`
- `figuras/01_doi_url_por_base.png`
- `figuras/01_doi_url_por_string.png`
- `figuras/01_veiculos_por_base.png`
- `figuras/01_veiculos_por_string.png`
- `figuras/01_anos_por_base.png`
- `figuras/01_anos_por_string.png`
- `figuras/01_top_palavras_resumos.png`
- `figuras/01_top_palavras_titulos.png`
- `figuras/01_prisma_identificacao_bases.png`
- `figuras/01_rendimento_strings.png`
- `figuras/01_evolucao_temporal.png`
- `figuras/01_completude_enriquecimento.png`
- `figuras/01_acesso_aberto.png`
- `figuras/01_resolucao_links_doi.png`
- `figuras/01_top_veiculos_publicacao.png`
- `figuras/01_top_autores_recorrentes.png`
- `figuras/01_top_palavras_chave.png`