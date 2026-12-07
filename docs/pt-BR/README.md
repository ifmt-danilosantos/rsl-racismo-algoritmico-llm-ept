# Documentação Técnica — Protocolo RSL / PRISMA 2020 (pt-BR)

Bem-vindo à documentação técnica em português deste repositório de **Revisão Sistemática da Literatura (RSL)** estruturado sob o protocolo **PRISMA 2020** e os princípios **FAIR** de Ciência Aberta.

Esta pasta reúne os guias operacionais das ferramentas de coleta, normalização, auditoria e síntese que automatizam o ciclo de vida dos dados da pesquisa (`00` a `04`).

---

## 1. Utilitários de Coleta e Ingestão (`scripts/utilitarios/`)

Ferramentas auxiliares utilizadas pelo(a) pesquisador(a) para alimentar a tabela primária `dados/01_identificacao_bruta.csv` a partir de exportações de bases científicas ou consultas em APIs abertas, mantendo a numeração sequencial (`REFxxx`) e a rastreabilidade das strings de busca:

| Utilitário | Documentação | Finalidade Principal |
| :--- | :--- | :--- |
| `importar_bibliografia.py` | [importar_bibliografia.md](./importar_bibliografia.md) | Converte arquivos `.bib` (Google Scholar, Scopus, SciELO) e `.ris` (Portal CAPES, Web of Science, Zotero) para `01_identificacao_bruta.csv`. |
| `buscar_apis_abertas.py` | [buscar_apis_abertas.md](./buscar_apis_abertas.md) | Executa consultas booleanas diretamente nas APIs do **OpenAlex** e da **Crossref** com filtro temporal e anexa os resultados na base bruta. |
| `mesclar_planilhas_busca.py` | [mesclar_planilhas_busca.md](./mesclar_planilhas_busca.md) | Consolida planilhas `.csv`, `.xlsx` ou `.xls` (BDTD, Oasisbr, *Publish or Perish*) detectando sinônimos de colunas automaticamente. |
| `gerar_relatorio_busca.py` | [gerar_relatorio_busca.md](./gerar_relatorio_busca.md) | Gera o relatório metodológico (`logs/resumo_estrategia_busca.md`) com totais por base, strings aplicadas e rendimento na triagem. |

---

## 2. Arquitetura do Ciclo de Vida dos Dados (`dados/`)

Todos os conjuntos de dados seguem uma cadeia referencial auditável e validada tanto pelo pipeline Python quanto pela especificação **Frictionless Data Package** (`datapackage.json`):

| Arquivo | Camada Metodológica | Preenchimento |
| :--- | :--- | :--- |
| `00_criterios_inclusao_exclusao.csv` | **Protocolo:** Regras formais e códigos padronizados (`CIxx` / `CExx`) da pesquisa. | Manual (Fonte única de verdade) |
| `01_identificacao_bruta.csv` | **Identificação (Bruta):** Metadados bibliográficos originais coletados nas bases. | Manual / Utilitários de coleta |
| `01_identificacao_bruta_enriquecido.csv` | **Identificação (Enriquecida):** Lacunas de ano, veículo e DOI preenchidas via APIs. | Automatizado (Etapa 4) |
| `01_identificacao_completa.csv` | **Identificação (Completa):** Base consolidada acrescida de resumos e palavras-chave. | Automatizado (Etapa 5) |
| `02_triagem_decisao.csv` | **Triagem:** Julgamento de título/resumo (`Aprovado`, `Excluído`, `Duplicado`, `Pendente`) vinculado à tabela `00`. | Inicializado via script + Revisão humana |
| `03_elegibilidade_eixos_tematicos.csv` | **Elegibilidade:** Classificação temática, filtro interseccional e resolutividade. | Revisão humana + Sincronização |
| `04_corpus_final_extracao.csv` | **Inclusão (Síntese):** Matriz analítica final dos estudos incluídos na RSL. | Extração humana + Sincronização |

---

## 3. Pipeline Automatizado de Integridade e Enriquecimento (`scripts/`)

Executado localmente ou de forma contínua via GitHub Actions (`.github/workflows/validar-dados.yml`), registrando diagnósticos em `logs/`:

1. **`validar_dados.py` (Portão de Entrada):** Verifica codificação UTF-8, chaves primárias (`codigo_criterio`, `id_ref`) e integridade referencial (`00` $\rightarrow$ `02` e `01` $\rightarrow$ `02` $\rightarrow$ `03` $\rightarrow$ `04`).
2. **`normalizar_csv.py`:** Padroniza separadores, encoding UTF-8, identificadores (`REFxxx`), códigos de critério (`CIxx`/`CExx`) e links canônicos (`https://doi.org/...`).
3. **`verificar_links.py`:** Audita a disponibilidade HTTP de URLs e resolve DOIs via API da Crossref (`logs/relatorio_links.md`).
4. **`enriquecer_metadados.py`:** Recupera metadados faltantes de forma incremental via Crossref, OpenAlex, Semantic Scholar e CORE (`logs/relatorio_enriquecimento.md`).
5. **`extrair_resumos_palavras_chave.py`:** Extrai resumos e palavras-chave via APIs abertas e metadados HTML (`logs/relatorio_resumos.md`).
6. **`auditar_falsos_positivos.py`:** Verifica compatibilidade lexical trilíngue (PT/EN/ES) entre título e resumo (`logs/relatorio_falsos_positivos.md`).
7. **`deduplicar_corpus.py`:** Identifica obras duplicadas por DOI, URL ou similaridade de título ($\ge 88\%$) cruzando com `02_triagem_decisao.csv` (`logs/relatorio_duplicatas.md`).
8. **`sincronizar_metadados_derivados.py`:** Inicializa novos registros da `01` como `Pendente` na `02`, sincroniza rótulos da `00` e propaga metadados corrigidos para `03` e `04` (`logs/relatorio_sincronizacao.md`).
9. **`validar_dados.py --pos-enriquecimento`:** Revalida toda a cadeia relacional e o sincronismo de esquema com `datapackage.json`.
10. **Validação FAIR (`frictionless validate datapackage.json`):** Audita tipos, restrições e chaves segundo o padrão Frictionless Data (`logs/relatorio_frictionless.json`).

---

## 4. Como Replicar Este Protocolo em Outra Pesquisa

1. Edite `dados/00_criterios_inclusao_exclusao.csv` definindo os códigos e regras de inclusão/exclusão da sua revisão.
2. Limpe ou substitua os registros de `dados/01_identificacao_bruta.csv` utilizando os utilitários em `scripts/utilitarios/`.
3. Execute o pipeline para gerar `01_identificacao_completa.csv` e inicializar `02_triagem_decisao.csv`.
4. Realize a triagem na tabela `02`, avance os aprovados para `03_elegibilidade_eixos_tematicos.csv` e consolide o corpus final em `04_corpus_final_extracao.csv`.
