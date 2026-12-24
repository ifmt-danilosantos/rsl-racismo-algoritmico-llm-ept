# Relatório de Auditoria de Falsos Positivos (Título × Resumo)

- **Data/Hora da Execução:** `2026-12-24 03:30:28 UTC`
- **Bases Auditadas:** `dados/01_identificacao_completa.csv` × `dados/02_triagem_decisao.csv`
- **Total de obras na base:** `232`
- **Obras com resumo avaliado:** `97`
- **Limiar de compatibilidade aplicado:** `25%`
- **Registros sinalizados no total:** `7`
- **Novos candidatos recomendados para blacklist:** `4`

## 1. Registros Sinalizados (Ordenados por Criticidade)

| ID | Status | Blacklist? | Compat. | Diagnóstico | Título Original | Início do Resumo Recuperado | Termos Ausentes | Link / DOI |
| :--- | :---: | :---: | :---: | :--- | :--- | :--- | :--- | :--- |
| `REF027` | Excluído | **Não** | 0% | Resumo genérico de coletânea/dossiê/e-book/expediente | Relações Étnicas, Educação e Cidadania – Apresentação | Apresentação do Dossiê - "Relações Étnicas, Educação e Cidadania". | - | [Link](https://doi.org/10.22481/odeere.v9i3.15708) |
| `REF214` | Excluído | **Não** | 20% | Baixa correspondência temática entre título e resumo | A Inteligência Artificial e suas Aplicações na Gestão Empresarial | A obra *Administração & Gestão: Um Olhar para o Futuro Organizacional - Vol. 14* apresenta uma abordagem voltada às discussões contemporâneas no campo da administração e da gestão,... | inteligencia, artificial, aplicacoes, empresarial | [Link](https://doi.org/10.47573/aya.6228.3.61.9) |
| `REF196` | Excluído | **Não** | 21% | Baixa correspondência temática entre título e resumo | «Lo que nos dejaron nuestros padres, nuestros abuelos»: retórica y praxis procesal alrededor de los usos y costumbres in... | El presente trabajo tiene como objetivo explorar las múltiples significaciones que revistió el concepto «usos y costumbres» indígenas en el contexto de reorganización cultural y po... | dejaron, nuestros, padres, abuelos, retorica, praxis | [Link](https://doi.org/10.3989/revindias.2021.008) |
| `REF230` | Excluído | **Não** | 23% | Baixa correspondência temática entre título e resumo | A tecnodiversidade nos movimentos sociais populares: articulando inovação social na resistência à extração e controle ca... | Val eria Kabzas Cecchini Pol lyana Ferrari INTRODUÇÃO No Brasil, propagado como celeiro do mundo, um décimo da população passa fome, mais da metade sofre de algum grau de inseguran... | movimentos, sociais, articulando, inovacao, social, resistencia | [Link](https://doi.org/10.7476/9786552210234.0014) |
| `REF026` | Excluído | **Não** | 14% | Possível obra bilíngue (título e resumo em idiomas distintos — conferir antes de bloquear) | Educação antirracista para o ensino de artes: estudo de caso em uma instituição de educação profissional e tecnológica | This article presents a successful practice proposed for arts teaching. The objective was to work on the valorization of black identity in a perspective of anti-racist formation. A... | antirracista, ensino, artes, instituicao, profissional, tecnologica | [Link](https://doi.org/10.35265/2236-6717-237-12779) |
| `REF126` | Excluído | **Não** | 20% | Possível obra bilíngue (título e resumo em idiomas distintos — conferir antes de bloquear) | Operadores do direito no atendimento às pessoas trans | This theoretical article proposes an interdisciplinary dialogue between Social Psychology and Law, articulated with demographic data and personal and collective experiences, and re... | operadores, direito, atendimento, pessoas | [Link](https://doi.org/10.12957/dep.2016.25377) |
| `REF152` | Excluído | **Não** | 20% | Possível obra bilíngue (título e resumo em idiomas distintos — conferir antes de bloquear) | O algoritmo como arquivista: curadoria algorítmica, apagamentos estruturais e a luta pela memória coletiva no século XXI | Algorithmic curation of collective memory has become a critical phenomenon in the digital age, reshaping the production, preservation, and erasure of historical narratives. Platfor... | arquivista, curadoria, apagamentos, estruturais, luta, coletiva | [Link](https://doi.org/10.59306/memorare.v12e12025e27026) |

## 2. Bloco JSON Pronto para `protocolo/blacklist_enriquecimento.json`

Após revisar a tabela acima, copie apenas os IDs confirmados como falsos positivos e cole dentro da chave `"ids_bloqueados"` em `protocolo/blacklist_enriquecimento.json` (obras prováveis bilíngues foram omitidas automaticamente deste bloco):

```json
{
  "REF027": "Resumo genérico de coletânea/dossiê/e-book/expediente (Compatibilidade: 0%). Resumo recuperado inicia com: 'Apresentação do Dossiê - \"Relações Étnicas, Educação e Cidadania\"....'",
  "REF214": "Baixa correspondência temática entre título e resumo (Compatibilidade: 20%). Resumo recuperado inicia com: 'A obra *Administração & Gestão: Um Olhar para o Futuro Organizacional - Vol. 14* apresenta...'",
  "REF196": "Baixa correspondência temática entre título e resumo (Compatibilidade: 21%). Resumo recuperado inicia com: 'El presente trabajo tiene como objetivo explorar las múltiples significaciones que revisti...'",
  "REF230": "Baixa correspondência temática entre título e resumo (Compatibilidade: 23%). Resumo recuperado inicia com: 'Val eria Kabzas Cecchini Pol lyana Ferrari INTRODUÇÃO No Brasil, propagado como celeiro do...'"
}
```
