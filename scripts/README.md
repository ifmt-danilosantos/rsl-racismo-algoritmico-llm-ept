# Scripts do Pipeline da Revisão Sistemática da Literatura (PRISMA)

Esta pasta reúne os **36 módulos Python** responsáveis pela infraestrutura compartilhada (`base/`), orquestração (`exec/` e `executar_pipeline.py`), migração relacional, higienização, deduplicação, enriquecimento bibliográfico, sincronização, auditoria técnica, visualização gráfica e exportação acadêmica da Revisão Sistemática da Literatura (RSL), alinhados ao contrato FAIR (`datapackage.json`) e à arquitetura tabular `00`–`04`.



## Organização da Pasta \`scripts/\`

* **`base/` (11 arquivos):** infraestrutura compartilhada do pipeline — `constantes.py`, `config_global.py`, `etapa_protocolo.py` (`EtapaPipeline`, `ResultadoEtapa`, `CodigoRetorno`), `io_datapackage.py` (leitura de `datapackage.json`, *snapshots* em `dados/.historico/` e escrita atômica), `http_client.py` (`ClienteHTTPResiliente`), `cache_negativo.py` (`CacheNegativo` com TTL), `logger.py`, `manifesto_execucao.py` (`ManifestoExecucao`), `matching_bibliografico.py`, `normalizacao_campos.py` e `__init__.py`.  
* **`exec/` (2 arquivos):** orquestradores modulares da arquitetura atual — `executar_pipeline_01.py` (pipeline da Família `01` com manifesto de execução e relatório em `logs/relatorio_pipeline_01.md`) e `executar_pipeline.py.py` (orquestrador por família `01`–`04`/`todas` ou etapa isolada).  
* **`utilitarios/` (4 arquivos):** scripts CLI/auxiliares de coleta e importação — `buscar_apis_abertas.py`, `importar_bibliografia.py` (`.bib` e `.ris`), `mesclar_planilhas_busca.py` (`.csv`, `.xlsx` e `.xls`) e `gerar_relatorio_busca.py`.  
* **Raiz de `scripts/` (19 arquivos):** etapas executáveis do pipeline (`executar` + `main`), módulos utilitários/analíticos e o orquestrador sequencial legado `executar_pipeline.py`.  
* **`tests/`:** suíte de testes automatizados (`pytest`), incluindo a subpasta `.old/` para testes legados.

---

## Fluxo Validado da Família `01` (Identificação PRISMA)

Você pode executar as etapas individualmente ou usar o orquestrador da Família `01` (`scripts/exec/executar_pipeline_01.py`):

```bash  
# Execução via orquestrador da Família 01  
python scripts/exec/executar_pipeline_01.py

# Ou execução etapa a etapa na raiz de scripts/  
python scripts/validar_dados.py --familia 01  
python scripts/normalizar_csv.py  
python scripts/deduplicar_identificacao.py  
python scripts/enriquecer_metadados.py  
python scripts/verificar_links.py  
python scripts/extrair_resumos_palavras_chave.py  
python scripts/auditar_falsos_positivos.py  
python scripts/deduplicar_corpus.py  
python scripts/sincronizar_metadados_derivados.py  
python scripts/validar_dados.py --familia 01 --pos-enriquecimento  
python scripts/analisar_identificacao.py
```

## Visão Geral dos Scripts na Raiz de `scripts/` (19 módulos)

| Script | Papel | Entradas Principais | Saídas Principais |
| :---- | :---- | :---- | :---- |
| validar\_dados.py | Etapa do pipeline (executar \+ main) — Auditoria estrutural, referencial e FAIR | datapackage.json, dados/00\_\*.csv a 04\_\*.csv | logs/relatorio\_validacao.md, ResultadoEtapa (CodigoRetorno) |
| normalizar\_csv.py | Etapa do pipeline (executar \+ main) — Higienização e padronização 00–04 | datapackage.json, dados/00\_\*.csv a 04\_\*.csv | CSVs atualizados atomicamente em UTF-8, logs/relatorio\_normalizacao.md |
| deduplicar\_identificacao.py | Etapa do pipeline (executar \+ main) — Deduplicação pré-triagem (UnionFind) | dados/01\_identificacao\_bruta.csv, datapackage.json | dados/01\_identificacao\_unica.csv, dados/01\_deduplicacao\_log.csv, logs/relatorio\_deduplicacao\_prisma.md |
| enriquecer\_metadados.py | Etapa do pipeline (executar \+ main) — Enriquecimento via cascata de APIs | dados/01\_identificacao\_unica.csv, protocolo/blacklist\_enriquecimento.json | dados/01\_identificacao\_bruta\_enriquecido.csv, logs/relatorio\_enriquecimento.md |
| verificar\_links.py | Etapa do pipeline (executar \+ main) — Auditoria concorrente de URLs e DOIs | dados/01\_identificacao\_\*.csv, dados/02\_triagem\_decisao.csv | logs/relatorio\_links.md |
| extrair\_resumos\_palavras\_chave.py | Etapa do pipeline (executar \+ main) — Extração incremental de resumos e keywords | dados/01\_identificacao\_bruta\_enriquecido.csv, protocolo/blacklist\_enriquecimento.json | dados/01\_identificacao\_completa.csv, logs/relatorio\_resumos.md |
| auditar\_falsos\_positivos.py | Etapa do pipeline (executar \+ main) — Coerência lexical Título × Resumo | dados/01\_identificacao\_completa.csv, dados/02\_triagem\_decisao.csv, protocolo/blacklist\_enriquecimento.json | logs/relatorio\_falsos\_positivos.md |
| deduplicar\_corpus.py | Etapa do pipeline (executar \+ main) — Auditoria de duplicatas pós-enriquecimento | dados/01\_identificacao\_bruta.csv / 01\_identificacao\_unica.csv, datapackage.json | dados/01\_identificacao\_unica.csv, logs/relatorio\_deduplicacao\_prisma.md |
| analisar\_identificacao.py | Etapa do pipeline (executar \+ main) — Análise PRISMA, qualidade e bibliometria da Família 01 | Artefatos da Família 01 resolvidos via datapackage.json | report/analise\_familia\_01.md, figuras em figuras/ |
| sincronizar\_metadados\_derivados.py | Script utilitário / CLI — Sincronização entre tabelas 00–04 | dados/01\_identificacao\_completa.csv, dados/00\_criterios\_inclusao\_exclusao.csv, tabelas 02–04 | Tabelas derivadas sincronizadas, logs/relatorio\_sincronizacao.md |
| migrar\_estrutura\_dados.py | Módulo utilitário / funções — Migração para o modelo relacional 00–04 | dados/01\_identificacao\_bruta.csv e bases anteriores | Backup em dados/backup\_pre\_migracao/, tabelas normalizadas 00–04 |
| executar\_pipeline.py | Orquestrador de pipeline — Execução sequencial via subprocessos | Scripts do pipeline na pasta scripts/ | Execução cronometrada das etapas configuradas |
| analise\_palavras\_chave.py | Módulo utilitário / funções — Frequência e nuvens de palavras-chave | dados/01\_identificacao\_completa.csv | figuras/fig6\_nuvem\_palavras\_chave\_geral.png, figuras/fig7\_nuvem\_palavras\_chave\_aprovados.png, report/relatorio\_palavras\_chave.md |
| analise\_bibliometrica\_bruta.py | Módulo utilitário / funções — Análises bibliométricas da base bruta | dados/01\_identificacao\_bruta.csv, dados/03\_corpus\_final\_extracao.csv | report/analise\_bibliometrica\_bruta.md |
| gerar\_relatorio\_analise\_dados\_brutos.py | Módulo utilitário / funções — Relatório analítico completo da identificação bruta | dados/01\_identificacao\_bruta.csv (com fallback remoto) | report/relatorio\_identificacao\_bruta.md |
| gerar\_relatorio\_resumo.py | Módulo utilitário / funções — Relatório consolidado de métricas PRISMA | dados/01\_identificacao\_bruta.csv, dados/02\_triagem\_eixos\_tematicos.csv, dados/03\_corpus\_final\_extracao.csv | report/relatorio\_metricas.md |
| gerar\_graficos.py | Módulo utilitário / funções — Gráficos analíticos e bibliométricos em 300 DPI | CSVs em dados/ | Figuras em figuras/ (fig1\_\*.png a fig5\_\*.png) |
| gerar\_bibtex.py | Módulo utilitário / funções — Exportação de referências em BibTeX | dados/03\_corpus\_final\_extracao.csv, dados/01\_identificacao\_bruta.csv | report/corpus\_final.bib |
| exportar\_matriz\_sintese.py | Módulo utilitário / funções — Matriz de síntese por eixo temático | dados/03\_corpus\_final\_extracao.csv | Arquivos de síntese em report/ (Markdown, LaTeX e .docx) |

## **Detalhamento das Principais Etapas e Orquestradores**

### **`validar_dados.py`**

Portão de qualidade (*quality gate*) e auditoria pós-enriquecimento que verifica aderência a `datapackage.json`, unicidade de chaves primárias, integridade referencial entre famílias `00`–`04`, consistência da deduplicação e qualidade textual.

Bash

```
python scripts/validar_dados.py
python scripts/validar_dados.py --familia 01 --pos-enriquecimento
```

### **`normalizar_csv.py`**

Padroniza os arquivos CSV das famílias `00`–`04` com leitura resiliente de codificação e separador, higienização de *mojibake* e tags HTML/JATS, alinhamento ao esquema de `datapackage.json`, padronização de chaves (`REFXXX`, `CFGXXX`, `CIXX`/`CEXX`), anos (`YYYY`/`XXXX`), DOIs e gravação atômica.

Bash

```
python scripts/normalizar_csv.py
```

### **`deduplicar_identificacao.py` e `deduplicar_corpus.py`**

* `deduplicar_identificacao.py`: agrupa duplicatas intra-base e inter-bases antes da triagem com blocagem por DOI e prefixo de título, agrupamento transitivo via `UnionFind`, eleição do registro canônico por completude, herança de campos faltantes e geração do log em `dados/01_deduplicacao_log.csv` e `logs/relatorio_deduplicacao_prisma.md`.  
* `deduplicar_corpus.py`: executa o agrupamento e a consolidação de registros duplicados/candidatos com geração de relatório em `logs/relatorio_deduplicacao_prisma.md`.

Bash

```
python scripts/deduplicar_identificacao.py
python scripts/deduplicar_corpus.py
```

### **`enriquecer_metadados.py`**

Preenche incrementalmente metadados faltantes (`ano`, `veiculo_publicacao`, `doi_ou_url`) em cascata via Crossref (por DOI e por título/autor), OpenAlex, Semantic Scholar e CORE, com validação bibliográfica (`validar_match_bibliografico`), salvamento em lote (`BATCH_SALVAMENTO_ENRIQUECIMENTO`) e `CacheNegativo`.

Bash

```
python scripts/enriquecer_metadados.py
python scripts/enriquecer_metadados.py --entrada dados/01_identificacao_unica.csv --forcar-reconsulta
```

*   
  **Variáveis de ambiente opcionais:** `EMAIL_CONTATO` (identificação no *polite pool* das APIs) e `CORE_API_KEY` (chave para consultas na API do CORE).

### **`verificar_links.py`**

Audita concorrentemente (`MAX_WORKERS_VERIFICACAO_LINKS` workers, com *timeout* por requisição e *timeout* global) a acessibilidade HTTP de URLs e DOIs via `ClienteHTTPResiliente`, com fallback de resolução via Crossref/OpenAlex e relatório em `logs/relatorio_links.md`.

Bash

```
python scripts/verificar_links.py
python scripts/verificar_links.py --apenas-aprovados
```

### **`extrair_resumos_palavras_chave.py`**

Recupera incrementalmente resumos (*abstracts*) e palavras-chave via OpenAlex, Crossref e extração HTML de páginas acadêmicas, respeitando `protocolo/blacklist_enriquecimento.json`, o cache da saída existente e o `CacheNegativo`.

Bash

```
python scripts/extrair_resumos_palavras_chave.py
python scripts/extrair_resumos_palavras_chave.py --entrada dados/01_identificacao_bruta_enriquecido.csv --forcar-reconsulta
```

### **`auditar_falsos_positivos.py`**

Avalia a compatibilidade lexical entre títulos e resumos recuperados usando radicais lexicais trilíngues (PT/EN/ES), identificando obras com baixa compatibilidade, distinguindo possíveis casos bilíngues e gerando `logs/relatorio_falsos_positivos.md`.

Bash

```
python scripts/auditar_falsos_positivos.py
python scripts/auditar_falsos_positivos.py --limiar 0.25
```

### **`analisar_identificacao.py`**

Executa a análise PRISMA, auditoria de qualidade dos metadados e perfil bibliométrico da Família `01` (bases, strings, coautoria, cobertura DOI/URL, evolução anual, veículos, idiomas, palavras-chave e frequência lexical), gerando o relatório em `report/analise_familia_01.md` e as figuras em `figuras/`.

Bash

```
python scripts/analisar_identificacao.py
```

### **`exec/executar_pipeline_01.py`, `exec/executar_pipeline.py.py` e `executar_pipeline.py`**

* `exec/executar_pipeline_01.py`: orquestrador da Família `01` compatível com `EtapaPipeline`, registrando métricas, alertas, relatório consolidado (`logs/relatorio_pipeline_01.md`) e linhagem no manifesto de execução (`logs/manifesto_execucao.json`).  
* `exec/executar_pipeline.py.py`: orquestrador por família (`01`–`04` ou `todas`) ou etapa isolada.  
* `executar_pipeline.py`: orquestrador sequencial por subprocesso para execução encadeada das etapas.

### **`migrar_estrutura_dados.py` e `sincronizar_metadados_derivados.py`**

* `migrar_estrutura_dados.py`: migra a estrutura tabular anterior para o modelo relacional `00`–`04` com backup prévio em `dados/backup_pre_migracao/`.  
* `sincronizar_metadados_derivados.py`: propaga metadados e chaves relacionais entre as famílias `00`–`04` e registra o log em `logs/relatorio_sincronizacao.md`.

## **Utilitários em `scripts/utilitarios/` e Análises Complementares**

* `utilitarios/buscar_apis_abertas.py`: consulta automatizada nas APIs abertas (OpenAlex e Crossref), deduplicação inicial, atribuição de `REFxxx` e registro em `logs/historico_buscas_prisma.json`.  
* `utilitarios/importar_bibliografia.py`: importa arquivos locais nos formatos `.bib` e `.ris` para a base de identificação bruta.  
* `utilitarios/mesclar_planilhas_busca.py`: consolida planilhas `.csv`, `.xlsx` e `.xls` mapeando colunas para o esquema da Família `01`.  
* `utilitarios/gerar_relatorio_busca.py`: audita os dados brutos e gera relatório metodológico da busca em `report/resumo_estrategia_busca.md`.  
* `analise_palavras_chave.py`: contabiliza descritores em `dados/01_identificacao_completa.csv`, gera nuvens de palavras (`figuras/fig6_nuvem_palavras_chave_geral.png` e `figuras/fig7_nuvem_palavras_chave_aprovados.png`) e salva `report/relatorio_palavras_chave.md`.  
* `analise_bibliometrica_bruta.py`, `gerar_relatorio_analise_dados_brutos.py`, `gerar_relatorio_resumo.py`, `gerar_graficos.py`, `gerar_bibtex.py` e `exportar_matriz_sintese.py`: módulos de análise descritiva, visualização gráfica, exportação BibTeX e exportação da matriz de síntese.

