# Scripts do Pipeline da Revisão Sistemática da Literatura (PRISMA)

Esta pasta reúne os 20 módulos Python responsáveis pela orquestração, migração relacional, higienização, deduplicação, enriquecimento bibliográfico, sincronização, auditoria técnica, visualização gráfica e exportação acadêmica da Revisão Sistemática da Literatura (RSL), alinhados ao contrato FAIR (`datapackage.json`) e à arquitetura tabular `00`–`04`.

---

## Execução Rápida (Orquestrador Principal)

Para executar todo o fluxo de processamento de ponta a ponta (da normalização bruta à validação final), utilize o orquestrador `executar_pipeline_3.py`:

```bash
# Execução completa das 7 etapas (inclui consultas às APIs externas)
python scripts/executar_pipeline_3.py

# Execução apenas local (sem requisições HTTP)
python scripts/executar_pipeline_3.py --pular-apis

# Reconsulta forçada ignorando o cache negativo
python scripts/executar_pipeline_3.py --forcar-reconsulta
```

---

## Visão Geral dos Scripts (20 módulos)

| Script | Categoria / Papel no Pipeline | Entradas Principais | Saídas Principais |
| :--- | :--- | :--- | :--- |
| `executar_pipeline_3.py` | **Orquestração Central** (7 Etapas PRISMA) | Scripts auxiliares do pipeline | Execução encadeada e cronometrada com interrupção em erro |
| `migrar_estrutura_dados_3.py` | **Migração Relacional** (Única / Idempotente) | `dados/01_identificacao_bruta.csv`, `02_*`, `03_*` | `dados/backup_pre_migracao/`, `00_*.csv`, `02_triagem_decisao.csv` |
| `normalizacao_campos_3.py` | **Biblioteca Utilitária** (Higienização Pura) | Strings brutas (títulos, resumos, DOIs, anos) | Metadados canonicalizados (`https://doi.org/...`, `YYYY`) |
| `normalizar_csv_3.py` | **Padronização Estrutural** (Famílias `00`–`04`) | `datapackage.json`, `dados/00_*.csv` a `04_*.csv` | CSVs sobrescritos atomicamente em `UTF-8`, `logs/relatorio_normalizacao.md` |
| `deduplicar_identificacao_3.py` | **Deduplicação PRISMA** (Pré-Triagem) | `dados/01_identificacao_bruta.csv`, `datapackage.json` | `dados/01_identificacao_unica.csv`, `01_deduplicacao_log.csv`, `logs/relatorio_deduplicacao_prisma.md` |
| `enriquecer_metadados_3.py` | **Enriquecimento Bibliográfico** (Veículo, DOI, Ano) | `dados/01_identificacao_unica.csv`, `protocolo/blacklist_enriquecimento.json` | `dados/01_identificacao_bruta_enriquecido.csv`, `logs/relatorio_enriquecimento.md` |
| `extrair_resumos_palavras_chave_3.py` | **Enriquecimento Textual** (Resumos e Palavras-Chave) | `dados/01_identificacao_bruta_enriquecido.csv`, `protocolo/blacklist_enriquecimento.json` | `dados/01_identificacao_completa.csv`, `logs/relatorio_resumos.md` |
| `sincronizar_metadados_derivados_3.py` | **Sincronização Relacional** (Famílias `00`–`04`) | `dados/01_identificacao_completa.csv`, `dados/00_criterios_inclusao_exclusao.csv` | `dados/02_*.csv`, `03_*.csv`, `04_*.csv`, `logs/relatorio_sincronizacao.md` |
| `validar_dados_3.py` | **Auditoria e Quality Gate** (Famílias `00`–`04`) | `datapackage.json`, `dados/00_*.csv` a `04_*.csv` | `logs/relatorio_validacao.md` (exit code `0` ou `1`) |
| `deduplicar_corpus_3.py` | **Auditoria de Duplicatas** (Pós-Enriquecimento) | `dados/01_identificacao_completa.csv`, `dados/02_triagem_decisao.csv` | `logs/relatorio_duplicatas.md` |
| `auditar_falsos_positivos.py` | **Auditoria Semântica** (Título × Resumo) | `dados/01_identificacao_completa.csv`, `02_triagem_decisao.csv`, `blacklist_enriquecimento.json` | `logs/relatorio_falsos_positivos.md` |
| `verificar_links_3.py` | **Auditoria de Acessibilidade HTTP / DOI** | `dados/01_identificacao_*.csv`, `dados/02_triagem_decisao.csv` | `logs/relatorio_links.md` |
| `analisar_identificacao_3.py` | **Análise PRISMA e Bibliometria** (Família `01`) | `dados/00_*.csv`, `dados/01_identificacao_bruta.csv`, `dados/01_identificacao_completa.csv` | `report/analise_familia_01.md`, `dados/resumo_01_*.csv` (20), `figuras/01_*.png` (22) |
| `analise_bibliometrica_bruta.py` | **Análise Bibliométrica da Base Bruta** (4 Eixos) | `dados/01_identificacao_bruta.csv`, `dados/03_corpus_final_extracao.csv` | `report/analise_bibliometrica_bruta.md` |
| `gerar_relatorio_analise_dados_brutos_3.py` | **Análise Exploratória da Base Bruta** (28 seções) | `dados/01_identificacao_bruta.csv` (ou fallback GitHub) | `report/relatorio_identificacao_bruta.md` |
| `analise_palavras_chave.py` | **Bibliometria e Nuvens de Palavras-Chave** | `dados/01_identificacao_completa.csv` | `figuras/fig6_*.png`, `figuras/fig7_*.png`, `report/relatorio_palavras_chave.md` |
| `gerar_relatorio_resumo_3.py` | **Relatório Consolidado de Fluxo PRISMA** | `dados/01_*.csv`, `02_*.csv`, `03_*.csv` | `report/relatorio_metricas.md` |
| `gerar_graficos_3.py` | **Visualização Científica** (300 DPI) | `dados/01_*.csv`, `02_*.csv`, `03_*.csv` | `figuras/fig1_*.png` a `fig5_*.png` (5 figuras) |
| `gerar_bibtex_3.py` | **Exportação de Referências LaTeX** | `dados/03_corpus_final_extracao.csv`, `dados/01_identificacao_bruta.csv` | `report/corpus_final.bib` |
| `exportar_matriz_sintese_3.py` | **Exportação da Matriz de Síntese** | `dados/03_corpus_final_extracao.csv` | `report/matriz_sintese.md`, `.tex`, `.docx` |

---

## Detalhamento por Grupo Funcional

### A. Orquestração, Migração e Higienização de Dados

#### 1. `executar_pipeline_3.py`
Ponto de entrada único que encadeia e cronometra as 7 etapas do pipeline (`normalizar_csv`, `deduplicar_identificacao`, `enriquecer_metadados`, `extrair_resumos_palavras_chave`, pós-saneamento, `sincronizar_metadados_derivados` e `validar_dados --pos-enriquecimento`), interrompendo imediatamente em caso de erro.
* `--forcar-reconsulta`: Ignora o cache negativo nas etapas de API.
* `--pular-apis`: Executa apenas as etapas locais sem chamadas externas.
* `--pular-deduplicacao`: Omite a etapa de deduplicação intra/inter-bases.

#### 2. `migrar_estrutura_dados_3.py`
Executa a migração única e idempotente da arquitetura tabular plana para o modelo relacional normalizado (`00`–`04`), gerando backup automático em `dados/backup_pre_migracao/`, criando `00_criterios_inclusao_exclusao.csv` e `02_triagem_decisao.csv`, deslocando as tabelas temáticas/extração (`02 -> 03`, `03 -> 04`) e limpando colunas redundantes da Família `01`.
```bash
python scripts/migrar_estrutura_dados_3.py
```

#### 3. `normalizacao_campos_3.py`
Biblioteca interna importada pelos demais scripts (`reparar_mojibake`, `limpar_texto_bibliografico`, `extrair_doi_puro`, `normalizar_doi_ou_url`, `normalizar_ano`). Não possui CLI própria.

#### 4. `normalizar_csv_3.py`
Padroniza todas as tabelas CSV (`00` a `04`) com leitura resiliente (`UTF-8`, `UTF-8-SIG`, `Latin-1`, `CP1252`), remoção de HTML/JATS e *mojibake*, alinhamento com `datapackage.json`, formatação canônica de chaves (`REFXXX`, `CIXX`, `CEXX`), anos (`YYYY`/`XXXX`), DOIs e gravação atômica.
```bash
python scripts/normalizar_csv_3.py
```

---

### B. Deduplicação, Enriquecimento e Sincronização

#### 5. `deduplicar_identificacao_3.py`
Deduplica registros intra-base e inter-bases antes da triagem utilizando blocagem por DOI e prefixo de título, correspondência em três níveis (`DOI_EXATO`, `TITULO_ANO_AUTOR` com similaridade $\ge 0,90$, `TITULO_ESTRITO` com similaridade $\ge 0,96$) e agrupamento transitivo via `UnionFind`, elegendo o registro canônico por completude e herdando campos vazios.
```bash
python scripts/deduplicar_identificacao_3.py
python scripts/deduplicar_identificacao_3.py --entrada dados/01_identificacao_bruta.csv --saida dados/01_identificacao_unica.csv
```

#### 6. `enriquecer_metadados_3.py`
Preenche incrementalmente lacunas de `veiculo_publicacao`, `doi_ou_url` e `ano` por meio de cascata de APIs (Crossref por DOI, OpenAlex, Crossref por título/autor, Semantic Scholar e CORE v3), com validação cruzada de marcadores seriados/ano/sobrenomes, salvamento atômico a cada 20 registros e cache negativo.
```bash
python scripts/enriquecer_metadados_3.py
python scripts/enriquecer_metadados_3.py --entrada dados/01_identificacao_unica.csv --forcar-reconsulta
```
* **Variáveis de ambiente opcionais:** `EMAIL_CONTATO` (*polite pool* da OpenAlex/Crossref) e `CORE_API_KEY` (token Bearer para API v3 do CORE).

#### 7. `extrair_resumos_palavras_chave_3.py`
Recupera incrementalmente resumos (*abstracts*) e palavras-chave faltantes via cascata multi-fonte (OpenAlex, CrossRef e *scraping* HTML leve em OJS/SciELO/DSpace), respeitando `blacklist_enriquecimento.json` e o `CacheNegativo`.
```bash
python scripts/extrair_resumos_palavras_chave_3.py
python scripts/extrair_resumos_palavras_chave_3.py --entrada dados/01_identificacao_unica.csv --forcar-reconsulta
```

#### 8. `sincronizar_metadados_derivados_3.py`
Propaga novos registros da base mestre (`01_identificacao_completa.csv`) para `02_triagem_decisao.csv` com status `"Pendente"`, atualiza rótulos de critérios (`00_criterios_inclusao_exclusao.csv`) e sincroniza metadados bibliográficos nas tabelas `03` e `04`.
```bash
python scripts/sincronizar_metadados_derivados_3.py
python scripts/sincronizar_metadados_derivados_3.py --remover-avaliados
```

---

### C. Auditoria e Controle de Qualidade (Quality Gates)

#### 9. `validar_dados_3.py`
Portão de qualidade (*quality gate*) e auditoria pós-enriquecimento que verifica esquemas contra `datapackage.json`, unicidade de chaves primárias, integridade referencial, partição da deduplicação e ausência de resíduos textuais.
```bash
python scripts/validar_dados_3.py
python scripts/validar_dados_3.py --familia 01 --pos-enriquecimento
```

#### 10. `deduplicar_corpus_3.py`
Audita duplicatas remanescentes após o enriquecimento em `01_identificacao_completa.csv` cruzando DOI exato, URL canônica e similaridade lexical de título (padrão `0.88`), destacando conflitos críticos em que ambos os pares constam como `"Aprovado"` em `02_triagem_decisao.csv`.
```bash
python scripts/deduplicar_corpus_3.py
python scripts/deduplicar_corpus_3.py --limiar 0.90
```

#### 11. `auditar_falsos_positivos.py`
Avalia a coerência lexical por radicais trilíngues (PT/EN/ES) entre títulos e resumos recuperados, detectando textos genéricos de dossiês/expedientes, distinguindo obras bilíngues e gerando um bloco JSON pronto para `protocolo/blacklist_enriquecimento.json`.
```bash
python scripts/auditar_falsos_positivos.py
python scripts/auditar_falsos_positivos.py --limiar 0.25
```

#### 12. `verificar_links_3.py`
Audita concorrentemente (`ThreadPoolExecutor`, 12 *workers*, timeout global de 180s) a disponibilidade HTTP de URLs e DOIs, detectando *soft-404* e validando DOIs ativos via Crossref/OpenAlex.
```bash
python scripts/verificar_links_3.py
python scripts/verificar_links_3.py --apenas-aprovados
```

---

### D. Relatórios Analíticos, Visualizações e Exportação Acadêmica

#### 13. `analisar_identificacao_3.py`
Gera o diagnóstico completo da Família `01` (Identificação), produzindo 20 tabelas estatísticas em CSV (`dados/resumo_01_*.csv`), 22 gráficos em 300 DPI (`figuras/01_*.png`) e o relatório técnico `report/analise_familia_01.md`.
```bash
python scripts/analisar_identificacao_3.py
```

#### 14. `analise_bibliometrica_bruta.py`
Consolida 4 eixos bibliométricos e metodológicos sobre `01_identificacao_bruta.csv` cruzado com `03_corpus_final_extracao.csv` (taxa de precisão e conversão por string, perfil de ruído/exclusão, Top 15 veículos pela Lei de Bradford e curva temporal 2016–2026 com autores recorrentes) em `report/analise_bibliometrica_bruta.md`.
```bash
python scripts/analise_bibliometrica_bruta.py
```

#### 15. `gerar_relatorio_analise_dados_brutos_3.py`
Gera o relatório exploratório detalhado em 28 seções (`report/relatorio_identificacao_bruta.md`) sobre `01_identificacao_bruta.csv` (com fallback remoto no GitHub), cobrindo distribuição por base/string/ano, frequência lexical, coautoria, Lei de Bradford, tipologia documental, idioma estimado e precisão das strings.
```bash
python scripts/gerar_relatorio_analise_dados_brutos_3.py
```

#### 16. `analise_palavras_chave.py`
Higieniza descritores de `01_identificacao_completa.csv` (removendo ruídos do OJS/Crossref e fichas catalográficas), contabiliza frequências normalizadas e gera as nuvens de palavras em 300 DPI (`figuras/fig6_nuvem_palavras_chave_geral.png` e `figuras/fig7_nuvem_palavras_chave_aprovados.png`) junto com `report/relatorio_palavras_chave.md`.
```bash
python scripts/analise_palavras_chave.py
```

#### 17. `gerar_relatorio_resumo_3.py`
Consolida as métricas quantitativas das etapas de identificação, triagem temática e extração final em `report/relatorio_metricas.md`.
```bash
python scripts/gerar_relatorio_resumo_3.py
```

#### 18. `gerar_graficos_3.py`
Produz 5 gráficos analíticos em 300 DPI (`figuras/fig1_distribuicao_bases_strings.png` a `fig5_dimensoes_analiticas_corpus.png`) com `matplotlib`, cobrindo bases/strings, motivos de exclusão, eixos temáticos, evolução temporal (2016–2026) e dimensões operacionais.
```bash
python scripts/gerar_graficos_3.py
```

#### 19. `gerar_bibtex_3.py`
Gera o arquivo de referências `report/corpus_final.bib` em UTF-8 cruzando `03_corpus_final_extracao.csv` e `01_identificacao_bruta.csv` (com fallback heurístico via `citacao_abnt`), classificação automática (`@article`, `@inproceedings`, `@misc`) e escapamento LaTeX.
```bash
python scripts/gerar_bibtex_3.py
```

#### 20. `exportar_matriz_sintese_3.py`
Exporta a matriz de síntese analítica do corpus final agrupada por eixo temático e 4 dimensões operacionais em Markdown (`report/matriz_sintese.md`), LaTeX (`report/matriz_sintese.tex`) e Word em paisagem (`report/matriz_sintese.docx`, opcional via `python-docx`).
```bash
python scripts/exportar_matriz_sintese_3.py
```