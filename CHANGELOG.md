
# Changelog

Todas as alterações relevantes na estrutura dos dados, no protocolo de busca e nos critérios de elegibilidade desta Revisão Sistemática da Literatura (PRISMA) serão documentadas neste arquivo.

O formato segue o padrão [Keep a Changelog](https://keepachangelog.com/pt-BR/1.0.0/) e o versionamento adota o [Versionamento Semântico](https://semver.org/lang/pt-BR/).

## [Não lançado] - Planejado para v2.0.0 (Artigo Científico)
### Em revisão
- Revisão qualitativa e auditoria rigorosa dos critérios de elegibilidade sobre o corpus selecionado para submissão do artigo científico.
- Atualização das matrizes `02_triagem_eixos_tematicos.csv` e `03_corpus_final_extracao.csv` preservando os identificadores originais (`REF-001` a `REF-234`).

## [1.0.0] - 2026-12-01
### Adicionado
- Publicação inicial do conjunto de dados completo vinculado ao Trabalho de Conclusão de Curso (TCC).
- `dados/01_identificacao_bruta.csv`: 234 registros recuperados nas bases Google Scholar (228), SciELO (6) e Portal de Periódicos da CAPES (0).
- `dados/02_triagem_eixos_tematicos.csv`: 88 obras aprovadas na triagem inicial e categorizadas em três eixos temáticos.
- `dados/03_corpus_final_extracao.csv`: 20 estudos consolidados no corpus final com extração analítica em quatro dimensões operacionais.
- Documentação do protocolo, dicionário de variáveis (`README.md`), licença (`LICENSE`) e metadados de citação (`CITATION.cff` e `.zenodo.json`).
