# Relatório de Auditoria de Falsos Positivos (Título × Resumo)

Auditoria automatizada executada sobre `dados/01_identificacao_completa.csv` para identificar resumos ou DOIs recuperados que possam pertencer a outra obra.

## 1. Resumo da Auditoria

- **Total de obras na base:** 234
- **Obras com resumo avaliado:** 146
- **Limiar de compatibilidade aplicado:** 25%
- **Registros sinalizados no total:** 10
- **Novos candidatos (fora da blacklist):** 9

## 2. Registros Sinalizados (Ordenados por Criticidade)

| ID | Status | Blacklist? | Compat. | Diagnóstico | Título Original | Início do Resumo Recuperado | Termos Ausentes | Link / DOI |
| :--- | :---: | :---: | :---: | :--- | :--- | :--- | :--- | :--- |
| REF027 | Excluído | **Não** | 0% | Resumo genérico de coletânea/dossiê/e-book | Relações Étnicas, Educação e Cidadania – Apresentação | Apresentação do Dossiê - "Relações Étnicas, Educação e Cidadania". | - | [Link](https://doi.org/10.22481/odeere.v9i3.15708) |
| REF040 | Excluído | **Não** | 0% | Resumo genérico de coletânea/dossiê/e-book | Antirracismo, ações afirmativas e pré-vestibulares populares | Apresentação da Revista O Social em Questão - 2021.2. | - | [Link](https://doi.org/10.17771/pucrio.osq.52236) |
| REF072 | Excluído | Sim | 0% | Resumo genérico de coletânea/dossiê/e-book | Discussões acadêmicas sobre o ensino da história e cultura afro-brasileira | O e-book Educação: Reflexões sobre Abordagens, Desafios e Inovações para a Aprendizagem Significativa reúne um conjunto expressivo de produções acadêmicas que dialogam com os múlti... | - | [Link](https://doi.org/10.36926/editorainovar-978-65-5388-315-4_016) |
| REF050 | Excluído | **Não** | 12% | Baixa correspondência temática entre título e resumo | Caderno Olhares Docentes: Reisados, congadas, maracatus, jongos e capoeiras | A Educação Infantil no campo enfrenta inúmeros desafios devido as desigualdades históricas perpassadas, como o acesso limitado e a marginalização de suas demandas por parte do pode... | caderno, olhares, reisados, congadas, maracatus, jongos | [Link](https://doi.org/10.55905/revconv.18n.5-421) |
| REF026 | Excluído | **Não** | 14% | Baixa correspondência temática entre título e resumo | Educação antirracista para o ensino de artes: estudo de caso em uma instituição de educação profissional e tecnológica | This article presents a successful practice proposed for arts teaching. The objective was to work on the valorization of black identity in a perspective of anti-racist formation. A... | antirracista, ensino, artes, instituicao, profissional, tecnologica | [Link](http://dx.doi.org/10.35265/2236-6717-237-12779) |
| REF095 | Excluído | **Não** | 20% | Baixa correspondência temática entre título e resumo | Ensino de História no Ensino Médio: desenvolvendo a arte de ensinar | Este estudo tem por objetivo descrever as principais estratégias de ensino adequadas à didática do ensino superior. Mediante a pesquisa bibliográfica apura-se a presença de catorze... | historia, medio, desenvolvendo, arte | [Link](https://doi.org/10.15448/2179-8435.2018.2.31275) |
| REF152 | Excluído | **Não** | 20% | Baixa correspondência temática entre título e resumo | O algoritmo como arquivista: curadoria algorítmica, apagamentos estruturais e a luta pela memória coletiva no século XXI | Algorithmic curation of collective memory has become a critical phenomenon in the digital age, reshaping the production, preservation, and erasure of historical narratives. Platfor... | arquivista, curadoria, apagamentos, estruturais, luta, coletiva | [Link](https://doi.org/10.59306/memorare.v12e12025e27026) |
| REF214 | Excluído | **Não** | 20% | Baixa correspondência temática entre título e resumo | A Inteligência Artificial e suas Aplicações na Gestão Empresarial | Administração e gestão organizacional em perspectiva, com reflexões sobre o futuro das organizações. Conheça o Vol. 14 e saiba mais. | inteligencia, artificial, aplicacoes, empresarial | [Link](https://doi.org/10.47573/aya.6228.3.61.9) |
| REF226 | Excluído | **Não** | 20% | Baixa correspondência temática entre título e resumo | Os impactos da Inteligência Artificial na educação: na perspectiva docente | Publicado em 17 de junho de 2024. A obra: “Educação em transformação: desafios emergentes 4” é resultado de esforços de pesquisadores brasileiros e estrangeiros no entendimento dos... | impactos, inteligencia, artificial, docente | [Link](https://doi.org/10.22533/at.ed.61524140611) |
| REF196 | Excluído | **Não** | 21% | Baixa correspondência temática entre título e resumo | «Lo que nos dejaron nuestros padres, nuestros abuelos»: retórica y praxis procesal alrededor de los usos y costumbres in... | El presente trabajo tiene como objetivo explorar las múltiples significaciones que revistió el concepto «usos y costumbres» indígenas en el contexto de reorganización cultural y po... | dejaron, nuestros, padres, abuelos, retorica, praxis | [Link](https://doi.org/10.3989/revindias.2021.008) |

## 3. Bloco JSON Pronto para `protocolo/blacklist_enriquecimento.json`

Após revisar a tabela acima, copie apenas os IDs confirmados como falsos positivos e cole dentro da chave `"ids_bloqueados"` em `protocolo/blacklist_enriquecimento.json`:

```json
{
  "REF027": "Resumo genérico de coletânea/dossiê/e-book (Compatibilidade: 0%). Resumo recuperado inicia com: 'Apresentação do Dossiê - \"Relações Étnicas, Educação e Cidadania\"....'",
  "REF040": "Resumo genérico de coletânea/dossiê/e-book (Compatibilidade: 0%). Resumo recuperado inicia com: 'Apresentação da Revista O Social em Questão - 2021.2....'",
  "REF050": "Baixa correspondência temática entre título e resumo (Compatibilidade: 12%). Resumo recuperado inicia com: 'A Educação Infantil no campo enfrenta inúmeros desafios devido as desigualdades históricas...'",
  "REF026": "Baixa correspondência temática entre título e resumo (Compatibilidade: 14%). Resumo recuperado inicia com: 'This article presents a successful practice proposed for arts teaching. The objective was ...'",
  "REF095": "Baixa correspondência temática entre título e resumo (Compatibilidade: 20%). Resumo recuperado inicia com: 'Este estudo tem por objetivo descrever as principais estratégias de ensino adequadas à did...'",
  "REF152": "Baixa correspondência temática entre título e resumo (Compatibilidade: 20%). Resumo recuperado inicia com: 'Algorithmic curation of collective memory has become a critical phenomenon in the digital ...'",
  "REF214": "Baixa correspondência temática entre título e resumo (Compatibilidade: 20%). Resumo recuperado inicia com: 'Administração e gestão organizacional em perspectiva, com reflexões sobre o futuro das org...'",
  "REF226": "Baixa correspondência temática entre título e resumo (Compatibilidade: 20%). Resumo recuperado inicia com: 'Publicado em 17 de junho de 2024. A obra: “Educação em transformação: desafios emergentes ...'",
  "REF196": "Baixa correspondência temática entre título e resumo (Compatibilidade: 21%). Resumo recuperado inicia com: 'El presente trabajo tiene como objetivo explorar las múltiples significaciones que revisti...'"
}
```
