# Changelog

Todas as alterações relevantes na estrutura dos dados, no protocolo de busca, nos critérios de elegibilidade e no pipeline automatizado desta Revisão Sistemática da Literatura (PRISMA) serão documentadas neste arquivo.

O formato segue o padrão [Keep a Changelog](https://keepachangelog.com/pt-BR/1.0.0/) e o versionamento adota o [Versionamento Semântico](https://semver.org/lang/pt-BR/).

## [Não lançado] - Planejado para v2.0.0 (Artigo Científico)

### Adicionado
- **Deduplicação pré-triagem (`scripts/deduplicar_identificacao.py`):** clustering transitivo via *Union-Find* com indexação por DOI e prefixo normalizado de título, bloqueio de obras seriadas/volumes, tolerância de $\pm 1$ ano, interseção de sobrenomes, eleição canônica por completude, herança de metadados e geração de `dados/01_identificacao_unica.csv`, `dados/01_deduplicacao_log.csv` e `logs/relatorio_deduplicacao_prisma.md`.
- **Enriquecimento bibliográfico e extração de resumos (`scripts/enriquecer_metadados.py` e `scripts/extrair_resumos_palavras_chave.py`):** consulta incremental em cascata (Crossref, OpenAlex, Semantic Scholar e CORE) e extração HTML leve em repositórios acadêmicos (OJS, SciELO, DSpace), respeitando a priorização de triagem (`Aprovado` $\to$ `Pendente` $\to$ `Excluído`).
- **Cache negativo determinístico (`scripts/cache_negativo.py`):** persistência de histórico de consultas sem retorno em `logs/.cache_consultas_sem_retorno.json` via assinatura SHA-256 dos metadados, isolamento por etapa, suporte opcional a expiração por TTL e escrita atômica.
- **Auditoria de falsos positivos (`scripts/auditar_falsos_positivos.py`):** validação lexical por radicais trilíngues (PT/EN/ES) entre título e resumo, salvaguarda bilíngue para títulos em português com resumos em inglês/espanhol, filtro de padrões editoriais genéricos e exportação de `logs/falsos_positivos_blacklist.json`.
- **Auditoria de duplicatas pós-enriquecimento (`scripts/deduplicar_corpus.py`):** verificação em 3 níveis (DOI exato, URL canônica e similaridade lexical $\ge 88\%$ com salvaguardas de série, ano e autoria) isolando conflitos críticos em que ambos os registros constam como `"Aprovado"` em `logs/relatorio_duplicatas.md`.
- **Documentação técnica (`docs/`):** criação das especificações técnicas e regras de negócio em Markdown para os módulos do pipeline (`enriquecer_metadados.md`, `extrair_resumos_palavras_chave.md`, `auditar_falsos_positivos.md`, `cache_negativo.md`, `deduplicar_corpus.md`, `deduplicar_identificacao.md` e `prisma-pipeline.md`).

### Alterado
- **Pipeline de CI/CD (`.github/workflows/prisma-pipeline.yaml`):** reestruturação para 15 etapas encadeadas iniciando pela deduplicação bruta (`deduplicar_identificacao.py`), portões de validação de entrada e saída (`validar_dados.py`), validação FAIR via Frictionless (`datapackage.json` $\to$ `logs/relatorio_frictionless.json`), suporte manual a `--forcar-reconsulta` via `workflow_dispatch` e publicação consolidada dos logs no `$GITHUB_STEP_SUMMARY`.
- **Persistência atômica e normalização centralizada:** padronização de higienização de strings e DOIs via `normalizacao_campos.py` e gravação segura de CSVs, JSONs e relatórios Markdown utilizando arquivos temporários `.tmp` substituídos via `os.replace()`.
- **Controle de versionamento (`.gitignore`):** inclusão de regras para ignorar arquivos temporários de escrita atômica (`*.tmp`) e rastrear os artefatos de auditoria em `logs/*.json`, `logs/.cache_consultas_sem_retorno.json` e `docs/*.md`.

### Em revisão
- Revisão qualitativa e auditoria rigorosa dos critérios de elegibilidade sobre o corpus selecionado para submissão do artigo científico.
- Atualização das matrizes `dados/02_triagem_decisao.csv` e `dados/03_corpus_final_extracao.csv` preservando os identificadores originais (`REF-001` a `REF-234`).

## [1.0.0] - 2026-12-01

### Adicionado
- Publicação inicial do conjunto de dados completo vinculado ao Trabalho de Conclusão de Curso (TCC).
- `dados/01_identificacao_bruta.csv`: 234 registros recuperados nas bases Google Scholar (228), SciELO (6) e Portal de Periódicos da CAPES (0).
- `dados/02_triagem_eixos_tematicos.csv`: 88 obras aprovadas na triagem inicial e categorizadas em três eixos temáticos.
- `dados/03_corpus_final_extracao.csv`: 20 estudos consolidados no corpus final com extração analítica em quatro dimensões operacionais.
- Documentação do protocolo, dicionário de variáveis (`README.md`), licença (`LICENSE`) e metadados de citação (`CITATION.cff` e `.zenodo.json`).
