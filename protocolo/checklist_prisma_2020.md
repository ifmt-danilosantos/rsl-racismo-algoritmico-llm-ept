# Checklist PRISMA 2020

Este documento apresenta o preenchimento dos 27 itens da diretriz **PRISMA 2020** (*Preferred Reporting Items for Systematic Reviews and Meta-Analyses*), conforme Page et al. (2021), indicando a localização exata em que cada requisito metodológico é reportado no artigo e nos arquivos deste repositório.

> **Referência do protocolo:** PAGE, M. J. et al. The PRISMA 2020 statement: an updated guideline for reporting systematic reviews. *BMJ*, v. 372, n. 71, 2021. DOI: https://doi.org/10.1136/bmj.n71.

---

## Tabela de Verificação (27 Itens)

| Seção / Tópico | Item | Descrição do Item (PRISMA 2020) | Status | Localização no Artigo / Repositório |
| :--- | :---: | :--- | :---: | :--- |
| **TÍTULO** | | | | |
| Título | 1 | Identificar o relatório como uma revisão sistemática. | Atendido | Título do artigo (*"...revisão sistemática sobre racismo algorítmico..."*) |
| **RESUMO** | | | | |
| Resumo | 2 | Consultar a lista de verificação de resumos do PRISMA 2020 (objetivos, elegibilidade, fontes, métodos de síntese, resultados e conclusões). | Atendido | Seção **Resumo** e **Abstract** |
| **INTRODUÇÃO** | | | | |
| Justificativa | 3 | Descrever a justificativa da revisão no contexto do conhecimento existente. | Atendido | Seção **1 Introdução** (lacuna entre educação antirracista na EPT e vieses algorítmicos) e **Seção 2** |
| Objetivos | 4 | Fornecer uma declaração explícita dos objetivos ou questões abordadas pela revisão. | Atendido | Seção **1 Introdução** (pergunta norteadora e objetivo geral) |
| **MÉTODOS** | | | | |
| Critérios de elegibilidade | 5 | Especificar os critérios de inclusão e exclusão da revisão e como os estudos foram agrupados para as sínteses. | Atendido | Subseção **3.2** e arquivo `protocolo/strings_busca.md` (Seção 5) |
| Fontes de informação | 6 | Especificar todas as bases de dados, registros, sites, organizações, listas de referências e outras fontes pesquisadas, com a data da última busca. | Atendido | Subseção **3.1** (CAPES/CAFe, SciELO e Google Scholar; busca em novembro de 2026) |
| Estratégia de busca | 7 | Apresentar as estratégias de busca completas para todas as bases de dados, registros e sites, incluindo quaisquer filtros e limites utilizados. | Atendido | Subseção **3.1 (Quadro 1)** e `protocolo/strings_busca.md` |
| Processo de seleção | 8 | Especificar os métodos utilizados para decidir se um estudo atendeu aos critérios de inclusão da revisão (triagem de títulos/resumos e leitura integral). | Atendido | Subseção **3.3** (etapas 2 a 4 do fluxo PRISMA) |
| Processo de coleta de dados | 9 | Especificar os métodos utilizados para coletar dados dos relatos e as ferramentas empregadas. | Atendido | Subseções **3.2** e **3.3**; estrutura descrita em `datapackage.json` |
| Itens de dados | 10a | Listar e definir todos os desfechos para os quais os dados foram buscados. | Atendido | Subseção **3.3** (quatro dimensões operacionais do *checklist* avaliativo) |
| Itens de dados | 10b | Listar e definir todas as outras variáveis para as quais os dados foram buscados (características dos estudos, eixos temáticos, fontes). | Atendido | Dicionário de Variáveis no `README.md` e `datapackage.json` |
| Avaliação do risco de viés dos estudos | 11 | Especificar os métodos utilizados para avaliar o risco de viés ou rigor metodológico nos estudos incluídos. | Atendido | Subseção **3.2** (exigência de revisão por pares) e **3.3** (filtro de resolutividade operacional) |
| Medidas de efeito | 12 | Especificar para cada desfecho as medidas de efeito utilizadas na síntese ou apresentação dos resultados. | N/A | Revisão qualitativa e exploratório-descritiva (sem metanálise estatística) |
| Métodos de síntese | 13a | Descrever os processos utilizados para decidir quais estudos eram elegíveis para cada síntese (agrupamento por eixos temáticos). | Atendido | Subseção **3.3** (categorização nos três eixos temáticos e filtro interseccional) |
| Métodos de síntese | 13b | Descrever quaisquer métodos necessários para preparar os dados para apresentação ou síntese. | Atendido | Subseção **3.2** (padronização de códigos `REF-001` a `REF-234` em arquivos `.csv`) e `scripts/` |
| Métodos de síntese | 13c | Descrever quaisquer métodos utilizados para tabular ou exibir visualmente os resultados de estudos individuais e sínteses. | Atendido | Subseção **3.3**, **Seção 4** e `scripts/gerar_graficos.py` |
| Métodos de síntese | 13d | Descrever quaisquer métodos utilizados para sintetizar os resultados e fornecer justificativa para a escolha (análise de conteúdo temática). | Atendido | Subseção **3.3** (análise de conteúdo categorial cruzada nas 4 dimensões) |
| Métodos de síntese | 13e | Descrever quaisquer métodos utilizados para explorar possíveis causas de heterogeneidade entre os resultados dos estudos. | Parcial | Subseção **3.3** e **Seção 4** (distinção por eixo temático e natureza do estudo) |
| Métodos de síntese | 13f | Descrever quaisquer análises de sensibilidade conduzidas para avaliar a robustez dos resultados sintetizados. | N/A | Aplicável apenas a sínteses quantitativas/metanálises |
| Avaliação de viés de relato | 14 | Descrever quaisquer métodos utilizados para avaliar o risco de viés devido à falta de resultados em uma síntese. | Atendido | Subseção **3.1** (combinação de 3 bases, idiomas PT/EN e desmembramento das *strings* 4a–4c) |
| Avaliação da certeza da evidência | 15 | Descrever quaisquer métodos utilizados para avaliar a certeza (ou confiança) no corpo de evidências. | Parcial | Subseção **3.3** (triangulação entre literatura empírica, documental e normativa) |
| **RESULTADOS** | | | | |
| Seleção dos estudos | 16a | Descrever os resultados do processo de busca e seleção, desde o número de registros identificados até o número de estudos incluídos, idealmente usando um fluxograma. | Atendido | Subseção **3.3** ($234 \rightarrow 88 \rightarrow 38 \rightarrow 20$), `protocolo/fluxograma_prisma.png` e `dados/` |
| Seleção dos estudos | 16b | Citar estudos que pareciam atender aos critérios de inclusão, mas foram excluídos, e explicar por que foram excluídos. | Atendido | Registrado individualmente na coluna `motivo_exclusao_qualitativa` em `dados/02_triagem_eixos_tematicos.csv` |
| Características dos estudos | 17 | Citar cada estudo incluído e apresentar suas características. | Atendido | Seção **4 Resultados e Discussão** e matriz `dados/03_corpus_final_extracao.csv` |
| Risco de viés nos estudos | 18 | Apresentar avaliações de risco de viés para cada estudo incluído. | Atendido | Classificação metodológica (`natureza_estudo`) em `dados/03_corpus_final_extracao.csv` |
| Resultados de estudos individuais | 19 | Para todos os desfechos, apresentar para cada estudo incluído uma síntese estruturada dos resultados. | Atendido | Seção **4 Resultados e Discussão** e coluna `sintese_achados` em `dados/03_corpus_final_extracao.csv` |
| Resultados das sínteses | 20a–20d | Apresentar as características e os resultados das sínteses qualitativas por eixo e dimensão analítica. | Atendido | Seção **4 Resultados e Discussão** e gráficos em `figuras/` |
| Vieses de relato | 21 | Apresentar avaliações de risco de viés devido à falta de resultados. | Atendido | Seção **4** (discussão sobre a ausência de estudos simultâneos nos três eixos e resultado nulo na CAPES) |
| Certeza da evidência | 22 | Apresentar avaliações da certeza (ou confiança) no corpo de evidências para cada desfecho avaliado. | Atendido | Seção **4 Resultados e Discussão** |
| **DISCUSSÃO** | | | | |
| Discussão | 23a | Fornecer uma interpretação geral dos resultados no contexto de outras evidências. | Atendido | Seção **4 Resultados e Discussão** |
| Discussão | 23b | Discutir quaisquer limitações das evidências incluídas na revisão. | Atendido | Seção **4** e **Seção 5 Considerações Finais** |
| Discussão | 23c | Discutir quaisquer limitações dos processos de revisão utilizados. | Atendido | Subseção **3.1** (ruído informacional no Google Scholar e recorte linguístico) e **Seção 5** |
| Discussão | 23d | Discutir as implicações dos resultados para a prática, políticas e pesquisas futuras. | Atendido | Seção **4** e **Seção 5** (diretrizes para PPCs, PDIs, formação docente e NEABIs na EPT) |
| **OUTRAS INFORMAÇÕES** | | | | |
| Registro e protocolo | 24a–24c | Fornecer informações de registro da revisão, indicar onde o protocolo pode ser acessado e descrever quaisquer alterações feitas. | Atendido | Subseção **3.2**, `protocolo/strings_busca.md`, `CHANGELOG.md` e Zenodo (`DOI: 10.5281/zenodo.24720714`) |
| Apoio | 25 | Descrever fontes de apoio financeiro ou não financeiro para a revisão e o papel dos financiadores. | Atendido | Nota de transparência metodológica (Subseção **3.3** — declaração de uso de ferramenta de apoio) |
| Conflitos de interesse | 26 | Declarar quaisquer conflitos de interesse dos autores da revisão. | Atendido | Seção de declarações finais do artigo |
| Disponibilidade de dados, código e outros materiais | 27 | Informar quais itens estão disponíveis publicamente e onde podem ser encontrados (dados extraídos, scripts analíticos, formulários). | Atendido | Subseção **3.2**, `README.md`, `dados/`, `scripts/` e repositório Zenodo/GitHub |
