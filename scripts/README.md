# Scripts do Pipeline da Revisão Sistemática da Literatura (PRISMA)

Esta pasta reúne os módulos Python responsáveis pela orquestração, migração relacional, higienização, deduplicação, enriquecimento bibliográfico, sincronização, auditoria técnica, visualização gráfica e exportação acadêmica da Revisão Sistemática da Literatura (RSL), alinhados ao contrato FAIR (`datapackage.json`) e à arquitetura tabular `00`–`04`.

---

## Fluxo Validado da Família `01` (Identificação PRISMA)

O fluxo operacional consistente e alinhado à arquitetura atual (`00`–`04`) para o processamento completo da etapa de **Identificação (Família `01`)** segue a sequência abaixo:

```bash
# 1. Portão de entrada e saneamento inicial
python scripts/validar_dados.py --familia 01
python scripts/normalizar_csv.py

# 2. Deduplicação intra e inter-bases (pré-triagem)
python scripts/deduplicar_identificacao.py

# 3. Enriquecimento multi-fonte e verificação de acessibilidade
python scripts/enriquecer_metadados.py
python scripts/verificar_links.py
python scripts/extrair_resumos_palavras_chave.py

# 4. Auditoria pós-enriquecimento e diagnóstico bibliométrico
python scripts/auditar_falsos_positivos.py
python scripts/deduplicar_corpus.py
python scripts/analisar_identificacao.py
```

---

## Visão Geral dos Scripts (20 módulos)

| Script | Status / Escopo | Papel no Pipeline | Entradas Principais | Saídas Principais |
| :--- | :---: | :--- | :--- | :--- |
| `validar_dados_3.py` | **Estável (Família 01)** | **Auditoria e Quality Gate** | `datapackage.json`, `dados/00_*.csv` a `04_*.csv` | `logs/relatorio_validacao.md` (exit code `0` ou `1`) |
| `normalizar_csv_3.py` | **Estável (Família 01)** | **Padronização Estrutural** | `datapackage.json`, `dados/00_*.csv` a `04_*.csv` | CSVs sobrescritos atomicamente em `UTF-8`, `logs/relatorio_normalizacao.md` |
| `deduplicar_identificacao.py` | **Estável (Família 01)** | **Deduplicação Pré-Triagem** | `dados/01_identificacao_bruta.csv`, `datapackage.json` | `dados/01_identificacao_unica.csv`, `01_deduplicacao_log.csv`, `logs/relatorio_deduplicacao_prisma.md` |
| `enriquecer_metadados.py` | **Estável (Família 01)** | **Enriquecimento Bibliográfico** | `dados/01_identificacao_unica.csv`, `protocolo/blacklist_enriquecimento.json` | `dados/01_identificacao_bruta_enriquecido.csv`, `logs/relatorio_enriquecimento.md` |
| `verificar_links_3.py` | **Estável (Família 01)** | **Auditoria HTTP / DOI** | `dados/01_identificacao_*.csv`, `dados/02_triagem_decisao.csv` | `logs/relatorio_links.md` |
| `extrair_resumos_palavras_chave_3.py` | **Estável (Família 01)** | **Enriquecimento Textual** | `dados/01_identificacao_bruta_enriquecido.csv`, `protocolo/blacklist_enriquecimento.json` | `dados/01_identificacao_completa.csv`, `logs/relatorio_resumos.md` |
| `auditar_falsos_positivos.py` | **Estável (Família 01)** | **Auditoria Semântica (Título × Resumo)** | `dados/01_identificacao_completa.csv`, `02_triagem_decisao.csv`, `blacklist_enriquecimento.json` | `logs/relatorio_falsos_positivos.md` |
| `deduplicar_corpus.py` | **Estável (Família 01)** | **Auditoria de Duplicatas Pós-Enriq.** | `dados/01_identificacao_completa.csv`, `dados/02_triagem_decisao.csv` | `logs/relatorio_duplicatas.md` |
| `analisar_identificacao_3.py` | **Estável (Família 01)** | **Análise PRISMA e Bibliometria** | `dados/00_*.csv`, `dados/01_identificacao_bruta.csv`, `dados/01_identificacao_completa.csv` | `report/analise_familia_01.md`, `dados/resumo_01_*.csv` (20), `figuras/01_*.png` (22) |
| `normalizacao_campos_3.py` | **Biblioteca Base** | **Higienização Pura de Strings** | Strings brutas (títulos, resumos, DOIs, anos) | Metadados canonicalizados (`https://doi.org/...`, `YYYY`) |
| `executar_pipeline_3.py` | **Orquestrador** | **Execução Encadeada (7 Etapas)** | Scripts auxiliares do pipeline | Execução cronometrada com interrupção em erro |
| `migrar_estrutura_dados_3.py` | **Migração** | **Migração Relacional (`00`–`04`)** | `dados/01_identificacao_bruta.csv`, `02_*`, `03_*` | `dados/backup_pre_migracao/`, `00_*.csv`, `02_triagem_decisao.csv` |
| `sincronizar_metadados_derivados_3.py` | **Sincronização** | **Propagação Relacional (`00`–`04`)** | `dados/01_identificacao_completa.csv`, `dados/00_criterios_inclusao_exclusao.csv` | `dados/02_*.csv`, `03_*.csv`, `04_*.csv`, `logs/relatorio_sincronizacao.md` |
| `analise_palavras_chave.py` | **Análise Complementar** | **Nuvens de Palavras-Chave** | `dados/01_identificacao_completa.csv` | `figuras/fig6_*.png`, `figuras/fig7_*.png`, `report/relatorio_palavras_chave.md` |
| `gerar_relatorio_analise_dados_brutos_3.py` | *Em revisão* | **Análise Exploratória Bruta (28 seções)** | `dados/01_identificacao_bruta.csv` | `report/relatorio_identificacao_bruta.md` |
| `analise_bibliometrica_bruta.py` | *Em revisão* | **Análise Bibliométrica Bruta (4 Eixos)** | `dados/01_identificacao_bruta.csv`, `dados/03_corpus_final_extracao.csv` | `report/analise_bibliometrica_bruta.md` |
| `gerar_relatorio_resumo_3.py` | *Em revisão* | **Relatório Consolidado PRISMA** | `dados/01_*.csv`, `02_*.csv`, `03_*.csv` | `report/relatorio_metricas.md` |
| `gerar_graficos_3.py` | *Em revisão* | **Visualização Científica (300 DPI)** | `dados/01_*.csv`, `02_*.csv`, `03_*.csv` | `figuras/fig1_*.png` a `fig5_*.png` (5 figuras) |
| `gerar_bibtex_3.py` | *Em revisão* | **Exportação de Referências LaTeX** | `dados/03_corpus_final_extracao.csv`, `dados/01_identificacao_bruta.csv` | `report/corpus_final.bib` |
| `exportar_matriz_sintese_3.py` | *Em revisão* | **Exportação da Matriz de Síntese** | `dados/03_corpus_final_extracao.csv` | `report/matriz_sintese.md`, `.tex`, `.docx` |

> **Nota sobre compatibilidade:** Os módulos marcados como *Em revisão* ainda referenciam a nomenclatura anterior das tabelas de elegibilidade e extração (`02_triagem_eixos_tematicos.csv` e `03_corpus_final_extracao.csv`) ou colunas legadas de triagem na base bruta, devendo ser atualizados para as Famílias `03` e `04` em ciclos futuros.

---

## Detalhamento por Grupo Funcional

### 1. Fluxo Consistente da Família `01` (Identificação)

#### `validar_dados_3.py`
Portão de qualidade (*quality gate*) e auditoria pós-enriquecimento que verifica esquemas contra `datapackage.json`, unicidade de chaves primárias, integridade referencial, partição da deduplicação e ausência de resíduos textuais.
```bash
python scripts/validar_dados.py
python scripts/validar_dados.py --familia 01 --pos-enriquecimento
```

#### `normalizar_csv_3.py`
Padroniza todas as tabelas CSV (`00` a `04`) com leitura resiliente (`UTF-8`, `UTF-8-SIG`, `Latin-1`, `CP1252`), remoção de HTML/JATS e *mojibake*, alinhamento com `datapackage.json`, formatação canônica de chaves (`REFXXX`, `CIXX`, `CEXX`), anos (`YYYY`/`XXXX`), DOIs e gravação atômica.
```bash
python scripts/normalizar_csv.py
```

#### `deduplicar_identificacao.py`
Deduplica registros intra-base e inter-bases antes da triagem utilizando blocagem por DOI e prefixo de título, correspondência em três níveis (`DOI_EXATO`, `TITULO_ANO_AUTOR` com similaridade $\ge 0,90$, `TITULO_ESTRITO` com similaridade $\ge 0,96$) e agrupamento transitivo via `UnionFind`, elegendo o registro canônico por completude e herdando campos vazios.
```bash
python scripts/deduplicar_identificacao.py
python scripts/deduplicar_identificacao.py --entrada dados/01_identificacao_bruta.csv --saida dados/01_identificacao_unica.csv
```

#### `enriquecer_metadados.py`
Preenche incrementalmente lacunas de `veiculo_publicacao`, `doi_ou_url` e `ano` por meio de cascata de APIs (Crossref por DOI, OpenAlex, Crossref por título/autor, Semantic Scholar e CORE v3), com validação cruzada de marcadores seriados/ano/sobrenomes, salvamento atômico a cada 20 registros e cache negativo.
```bash
python scripts/enriquecer_metadados.py
python scripts/enriquecer_metadados.py --entrada dados/01_identificacao_unica.csv --forcar-reconsulta
```
* **Variáveis de ambiente opcionais:** `EMAIL_CONTATO` (*polite pool* da OpenAlex/Crossref) e `CORE_API_KEY` (token Bearer para API v3 do CORE).

#### `verificar_links_3.py`
Audita concorrentemente (`ThreadPoolExecutor`, 12 *workers*, timeout global de 180s) a disponibilidade HTTP de URLs e DOIs, detectando *soft-404* e validando DOIs ativos via Crossref/OpenAlex.
```bash
python scripts/verificar_links.py
python scripts/verificar_links.py --apenas-aprovados
```

#### `extrair_resumos_palavras_chave_3.py`
Recupera incrementalmente resumos (*abstracts*) e palavras-chave faltantes via cascata multi-fonte (OpenAlex, CrossRef e *scraping* HTML leve em OJS/SciELO/DSpace), respeitando `blacklist_enriquecimento.json` e o `CacheNegativo`.
```bash
python scripts/extrair_resumos_palavras_chave.py
python scripts/extrair_resumos_palavras_chave.py --entrada dados/01_identificacao_unica.csv --forcar-reconsulta
```

#### `auditar_falsos_positivos.py`
Avalia a coerência lexical por radicais trilíngues (PT/EN/ES) entre títulos e resumos recuperados, detectando textos genéricos de dossiês/expedientes, distinguindo obras bilíngues e gerando um bloco JSON pronto para `protocolo/blacklist_enriquecimento.json`.
```bash
python scripts/auditar_falsos_positivos.py
python scripts/auditar_falsos_positivos.py --limiar 0.25
```

#### `deduplicar_corpus.py`
Audita duplicatas remanescentes após o enriquecimento em `01_identificacao_completa.csv` cruzando DOI exato, URL canônica e similaridade lexical de título (padrão `0.88`), destacando conflitos críticos em que ambos os pares constam como `"Aprovado"` em `02_triagem_decisao.csv`.
```bash
python scripts/deduplicar_corpus.py
python scripts/deduplicar_corpus.py --limiar 0.90
```

#### `analisar_identificacao_3.py`
Gera o diagnóstico completo da Família `01` (Identificação), produzindo 20 tabelas estatísticas em CSV (`dados/resumo_01_*.csv`), 22 gráficos em 300 DPI (`figuras/01_*.png`) e o relatório técnico `report/analise_familia_01.md`.
```bash
python scripts/analisar_identificacao.py
```

---

### 2. Infraestrutura, Orquestração e Sincronização (`00`–`04`)

#### `normalizacao_campos_3.py`
Biblioteca interna importada pelos demais scripts (`reparar_mojibake`, `limpar_texto_bibliografico`, `extrair_doi_puro`, `normalizar_doi_ou_url`, `normalizar_ano`). Não possui CLI própria.

#### `executar_pipeline_3.py`
Ponto de entrada único que encadeia e cronometra as 7 etapas do pipeline (`normalizar_csv`, `deduplicar_identificacao`, `enriquecer_metadados`, `extrair_resumos_palavras_chave`, pós-saneamento, `sincronizar_metadados_derivados` e `validar_dados --pos-enriquecimento`), interrompendo imediatamente em caso de erro.
* `--forcar-reconsulta`: Ignora o cache negativo nas etapas de API.
* `--pular-apis`: Executa apenas as etapas locais sem chamadas externas.
* `--pular-deduplicacao`: Omite a etapa de deduplicação intra/inter-bases.

#### `migrar_estrutura_dados_3.py`
Executa a migração única e idempotente da arquitetura tabular plana para o modelo relacional normalizado (`00`–`04`), gerando backup automático em `dados/backup_pre_migracao/`, criando `00_criterios_inclusao_exclusao.csv` e `02_triagem_decisao.csv`, deslocando as tabelas temáticas/extração (`02 -> 03`, `03 -> 04`) e limpando colunas redundantes da Família `01`.
```bash
python scripts/migrar_estrutura_dados.py
```

#### `sincronizar_metadados_derivados_3.py`
Propaga novos registros da base mestre (`01_identificacao_completa.csv`) para `02_triagem_decisao.csv` com status `"Pendente"`, atualiza rótulos de critérios (`00_criterios_inclusao_exclusao.csv`) e sincroniza metadados bibliográficos nas tabelas `03` e `04`.
```bash
python scripts/sincronizar_metadados_derivados.py
python scripts/sincronizar_metadados_derivados.py --remover-avaliados
```

---

### 3. Análises Complementares e Módulos em Revisão (Famílias `03` e `04`)

#### `analise_palavras_chave.py`
Higieniza descritores de `01_identificacao_completa.csv` (removendo ruídos do OJS/Crossref e fichas catalográficas), contabiliza frequências normalizadas e gera as nuvens de palavras em 300 DPI (`figuras/fig6_nuvem_palavras_chave_geral.png` e `figuras/fig7_nuvem_palavras_chave_aprovados.png`) junto com `report/relatorio_palavras_chave.md`.

#### `gerar_relatorio_analise_dados_brutos_3.py` *(Em revisão)*
Gera o relatório exploratório detalhado em 28 seções (`report/relatorio_identificacao_bruta.md`) sobre `01_identificacao_bruta.csv` (com fallback remoto no GitHub).

#### `analise_bibliometrica_bruta.py` *(Em revisão)*
Consolida 4 eixos bibliométricos e metodológicos sobre `01_identificacao_bruta.csv` cruzado com o corpus final em `report/analise_bibliometrica_bruta.md`.

#### `gerar_relatorio_resumo_3.py` *(Em revisão)*
Consolida as métricas quantitativas das etapas de identificação, triagem temática e extração final em `report/relatorio_metricas.md`.

#### `gerar_graficos_3.py` *(Em revisão)*
Produz 5 gráficos analíticos em 300 DPI (`figuras/fig1_distribuicao_bases_strings.png` a `fig5_dimensoes_analiticas_corpus.png`) com `matplotlib`.

#### `gerar_bibtex_3.py` *(Em revisão)*
Gera o arquivo de referências `report/corpus_final.bib` em UTF-8 cruzando o corpus final e `01_identificacao_bruta.csv`.

#### `exportar_matriz_sintese_3.py` *(Em revisão)*
Exporta a matriz de síntese analítica do corpus final agrupada por eixo temático e 4 dimensões operacionais em Markdown (`report/matriz_sintese.md`), LaTeX (`report/matriz_sintese.tex`) e Word em paisagem (`report/matriz_sintese.docx`).