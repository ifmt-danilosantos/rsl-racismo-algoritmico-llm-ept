[![Static Badge](https://img.shields.io/badge/Idioma-Portugu%C3%AAs-green?color=green)](README.md) [![Static Badge](https://img.shields.io/badge/Language-English-blue?color=blue)](docs/README.en.md) [![Static Badge](https://img.shields.io/badge/Idioma-Espa%C3%B1ol-orange?color=orange)](docs/README.es.md) 


# Revisão Sistemática da Literatura (PRISMA): Racismo Algorítmico, LLMs e Educação Antirracista na EPT
[![DOI](https://zenodo.org/badge/github/1478573246.svg)](https://doi.org/10.5281/zenodo.24720714)


[![Auditoria CSV](https://github.com/ifmt-danilosantos/rsl-racismo-algoritmico-llm-ept/actions/workflows/validar-dados.yml/badge.svg)](https://github.com/ifmt-danilosantos/rsl-racismo-algoritmico-llm-ept/actions/workflows/validar-dados.yml) [![Análise Bibliométrica ](https://github.com/ifmt-danilosantos/rsl-racismo-algoritmico-llm-ept/actions/workflows/gerar-analise-bibliometrica.yml/badge.svg)](https://github.com/ifmt-danilosantos/rsl-racismo-algoritmico-llm-ept/actions/workflows/gerar-analise-bibliometrica.yml) [![Relatório dos Dados Brutos ](https://github.com/ifmt-danilosantos/rsl-racismo-algoritmico-llm-ept/actions/workflows//gerar-relatorio-identificacao.yml/badge.svg)](https://github.com/ifmt-danilosantos/rsl-racismo-algoritmico-llm-ept/actions/workflows/gerar-relatorio-identificacao.yml)

[![Gerar BibTex&nbsp;](https://github.com/ifmt-danilosantos/rsl-racismo-algoritmico-llm-ept/actions/workflows/gerar-bibtex.yml/badge.svg)](https://github.com/ifmt-danilosantos/rsl-racismo-algoritmico-llm-ept/actions/workflows/gerar-bibtex.yml) [![Gerar Gráficos&nbsp;](https://github.com/ifmt-danilosantos/rsl-racismo-algoritmico-llm-ept/actions/workflows/gerar-graficos.yml/badge.svg)](https://github.com/ifmt-danilosantos/rsl-racismo-algoritmico-llm-ept/actions/workflows/gerar-graficos.yml) [![Matriz de Síntese&nbsp;](https://github.com/ifmt-danilosantos/rsl-racismo-algoritmico-llm-ept/actions/workflows/exportar-matriz-sintese.yml/badge.svg)](https://github.com/ifmt-danilosantos/rsl-racismo-algoritmico-llm-ept/actions/workflows/exportar-matriz-sintese.yml) 

Este repositório contém os metadados bibliográficos, registros de triagem e matrizes analíticas resultantes da Revisão Sistemática da Literatura (RSL) conduzida no âmbito do estudo sobre gestão pedagógica, avaliação crítica de conteúdos gerados por Grandes Modelos de Linguagem (LLMs), mitigação de vieses raciais e políticas afirmativas na Educação Profissional e Tecnológica (EPT).

Os dados estão estruturados em conformidade com as práticas de **Ciência Aberta** (*Open Science*) e seguem o protocolo **PRISMA** (*Preferred Reporting Items for Systematic Reviews and Meta-Analyses*), permitindo a auditoria e reprodutibilidade de todas as etapas da pesquisa.

---

## Publicação Associada
Preprint - AÇÕES AFIRMATIVAS E CULTURA DIGITAL: revisão sistemática sobre racismo algorítmico e inteligência artificial na Educação Profissional e Tecnológica

---

## Estrutura do Repositório

```text
├── .github/                                           # Configurações de governança e CI/CD no GitHub
│   ├── ISSUE_TEMPLATE/
│   │   ├── reportar_erro.md
│   │   └── sugerir_estudo.md
│   └── workflows/
│       ├── auditar-falsos-positivos.yml
│       ├── enriquecer-metadados.yml
│       ├── exportar-matriz-sintese.yml
│       ├── extrair-resumos.yml
│       ├── gerar-analise-bibliometrica.yml
│       ├── gerar-analise-palavras-chave.yml
│       ├── gerar-bibtex.yml
│       ├── gerar-graficos.yml
│       ├── gerar-relatorio-identificacao.yml
│       ├── prisma-pipeline.yaml                       # Pipeline principal integrado (15 etapas PRISMA + FAIR)
│       └── validar-dados.yml
├── .zenodo.json                                       # Metadados de indexação automática no Zenodo
├── CHANGELOG.md                                       # Histórico semântico de versões do repositório
├── CITATION.cff                                       # Metadados padronizados de citação acadêmica
├── DATA-LICENSE.md                                    # Licença de uso (CC-BY-4.0) para os dados, figuras e protocolo
├── LICENSE                                            # Licença de uso (MIT) para os scripts de automação
├── README.md                                          # Documentação principal do protocolo, pipeline e dicionário de dados
├── datapackage.json                                   # Esquema tabular e metadados FAIR (Frictionless Data v2.0)
├── requirements.txt                                   # Dependências Python para execução dos scripts
├── dados/                                             # Ciclo de vida estruturado 00–04 do protocolo PRISMA
│   ├── importacao_pendente/                           # Área auxiliar de staging para importação de buscas
│   ├── 00_criterios_inclusao_exclusao.csv             # [Primário] Critérios formais de inclusão e exclusão (CI/CE)
│   ├── 01_identificacao_bruta.csv                     # [Primário] Metadados originais recuperados nas bases de dados
│   ├── 01_identificacao_unica.csv                     # [Gerado] Registros canônicos únicos pós-deduplicação PRISMA
│   ├── 01_deduplicacao_log.csv                        # [Gerado] Log auditável par a par das duplicatas removidas
│   ├── 01_identificacao_bruta_enriquecido.csv         # [Gerado] Base enriquecida com anos, veículos e DOIs via APIs
│   ├── 01_identificacao_completa.csv                  # [Gerado] Base consolidada com resumos e palavras-chave extraídos
│   ├── 02_triagem_decisao.csv                         # [Primário/Sincronizado] Decisões de triagem (Título e Resumo)
│   ├── 03_elegibilidade_eixos_tematicos.csv           # [Primário/Sincronizado] Elegibilidade qualitativa e eixos temáticos
│   └── 04_corpus_final_extracao.csv                   # [Primário/Sincronizado] Matriz de extração analítica do corpus final
├── docs/                                              # Documentação multilíngue e especificações técnicas
│   ├── README.en.md                                   # Documentação principal em inglês
│   ├── README.es.md                                   # Documentação principal em espanhol
│   ├── auditar_falsos_positivos.md                    # Especificação técnica: auditoria lexical Título × Resumo
│   ├── cache_negativo.md                              # Especificação técnica: cache determinístico SHA-256 e TTL
│   ├── deduplicar_corpus.md                           # Especificação técnica: auditoria de duplicatas pós-enriquecimento
│   ├── deduplicar_identificacao.md                    # Especificação técnica: deduplicação pré-triagem (Union-Find)
│   ├── enriquecer_metadados.md                        # Especificação técnica: cascata multi-API bibliográfica
│   ├── extrair_resumos_palavras_chave.md              # Especificação técnica: extração incremental de abstracts/keywords
│   ├── prisma-pipeline.md                             # Especificação técnica: workflow CI/CD no GitHub Actions
│   └── pt-BR/                                         # Guias dos scripts utilitários em português
│       ├── README.md                                  # Índice da documentação dos utilitários
│       ├── buscar_apis_abertas.md                     # Guia do utilitário buscar_apis_abertas.py
│       ├── gerar_relatorio_busca.md                   # Guia do utilitário gerar_relatorio_busca.py
│       ├── importar_bibliografia.md                   # Guia do utilitário importar_bibliografia.py
│       └── mesclar_planilhas_busca.md                 # Guia do utilitário mesclar_planilhas_busca.py
├── figuras/                                           # Figuras analíticas em alta resolução (300 DPI) geradas via script
├── logs/                                              # Relatórios diagnósticos, caches, manifestos e logs de auditoria
│   ├── .cache_consultas_sem_retorno.json              # Cache negativo persistente (SHA-256) para evitar reconsultas
│   ├── falsos_positivos_blacklist.json                # Lista de bloqueio contra correspondências errôneas
│   ├── manifesto_execucao.json                        # Manifesto de execução e linhagem FAIR (SHA-256 e ambiente)
│   ├── relatorio_deduplicacao_prisma.md               # Balanço de deduplicação intra-base e inter-bases (PRISMA)
│   ├── relatorio_validacao.md                         # Auditoria de codificação UTF-8 e integridade referencial
│   ├── relatorio_normalizacao.md                      # Diagnóstico de padronização de caracteres e DOIs
│   ├── relatorio_links.md                             # Verificação de disponibilidade HTTP e resolução Crossref
│   ├── relatorio_enriquecimento.md                    # Balanço de metadados recuperados por API (Crossref, OpenAlex, S2, CORE)
│   ├── relatorio_resumos.md                           # Cobertura de abstracts e palavras-chave extraídos
│   ├── relatorio_falsos_positivos.md                  # Auditoria lexical Título × Resumo e diagnóstico bilíngue
│   ├── relatorio_duplicatas.md                        # Auditoria de conflitos de duplicatas pós-enriquecimento
│   ├── relatorio_sincronizacao.md                     # Histórico de propagação de metadados para tabelas derivadas
│   └── relatorio_frictionless.json                    # Relatório estruturado de conformidade FAIR (Frictionless)
├── protocolo/                                         # Instrumentos metodológicos da Revisão Sistemática
│   ├── blacklist_enriquecimento.json                  # Lista curada manual de IDs bloqueados contra falsos positivos
│   ├── checklist_prisma_2020.md                       # Preenchimento dos 27 itens da diretriz PRISMA 2020
│   ├── strings_busca.md                               # Protocolo de Busca e Estratégia de Recuperação (PRISMA)
│   └── v1.0.0 - fluxograma_prisma                     # Fluxograma da execução do protocolo
├── report/                                            # Relatórios analíticos, sínteses temáticas e exportações bibliométricas
└── scripts/                                           # Scripts modulares de processamento, auditoria, orquestração e testes
    ├── base/                                          # Infraestrutura compartilhada do pipeline (protocolo, I/O, HTTP, cache, log)
    ├── exec/                                          # Orquestradores de execução por família/etapa
    ├── tests/                                         # Suíte de testes automatizados (pytest) e subpasta .old/ de legado
    ├── utilitarios/                                   # Ferramentas auxiliares para coleta, importação e consolidação
    ├── deduplicar_identificacao.py                    # Deduplicação pré-triagem via Union-Find com log PRISMA auditável
    ├── validar_dados.py                               # Portão de entrada/saída: codificação, esquemas e integridade referencial
    ├── normalizar_csv.py                              # Higienização UTF-8, espaços, formatos e DOIs
    ├── verificar_links.py                             # Auditoria de disponibilidade de links com fallback Crossref
    ├── enriquecer_metadados.py                        # Recuperação incremental de anos, veículos e DOIs via APIs acadêmicas
    ├── extrair_resumos_palavras_chave.py              # Coleta incremental de abstracts e keywords (APIs + scraping OJS/SciELO)
    ├── auditar_falsos_positivos.py                    # Validação cruzada Título × Resumo para bloquear correspondências errôneas
    ├── deduplicar_corpus.py                           # Auditoria de duplicatas ocultas e conflitos no corpus enriquecido
    ├── sincronizar_metadados_derivados.py             # Propaga metadados enriquecidos para as tabelas derivadas sem alterar análises
    ├── migrar_estrutura_dados.py                      # Migra estrutura tabular para o modelo relacional normalizado
    ├── analisar_identificacao.py                      # Análise PRISMA, auditoria de qualidade e perfil bibliométrico da Família 01
    ├── gerar_graficos.py                              # Gera as figuras PRISMA em 300 DPI na pasta figuras/
    ├── gerar_bibtex.py                                # Exporta referências BibTeX a partir do corpus final
    ├── analise_bibliometrica_bruta.py                 # Gera relatório de análise bibliométrica dos dados brutos
    ├── analise_palavras_chave.py                      # Mapeia frequência e coocorrência de palavras-chave
    ├── exportar_matriz_sintese.py                     # Agrupa estudos por eixo temático e exporta síntese em report/
    ├── gerar_relatorio_analise_dados_brutos.py        # Relatório descritivo de 01_identificacao_bruta.csv
    └── gerar_relatorio_resumo.py                      # Estatísticas descritivas consolidadas do protocolo PRISMA
```

---

## Arquitetura do Pipeline Automatizado (CI/CD & FAIR)

Para permitir contribuições colaborativas sem perda de trabalho acumulado ou inconsistência entre tabelas, o repositório separa dados primários de artefatos derivados reproduzíveis:

**Edição pela comunidade:** Novos registros devem ser inseridos exclusivamente em `dados/01_identificacao_bruta.csv`d (e as decisões qualitativas em `ddados/02_triagem_decisao.csv`, `dados/03_elegibilidade_eixos_tematicos.csv` e `dados/04_corpus_final_extracao.csv`).

**Infraestrutura modular (scripts/base/):** As etapas compartilham o contrato EtapaPipeline (executar, ResultadoEtapa e CodigoRetorno), leitura de configurações em `dados/00_config_global.csv` (`ConfigGlobal`), resolução de recursos via `datapackage.json`, escrita atômica com snapshots em `dados/.historico/`, cliente HTTP resiliente (`ClienteHTTPResiliente`), cache negativo com TTL (`CacheNegativo`), logging unificado e manifesto de execução (`ManifestoExecucao`).

**Geração automática, incremental e atômica:** Os arquivos `01_identificacao_unica.csv`, `01_deduplicacao_log.csv`, `01_identificacao_bruta_enriquecido.csv` e `01_identificacao_completa.csv` são gerados automaticamente pelo workflow `.github/workflows/prisma-pipeline.yaml`, utilizando persistência atômica e cache negativo (`logs/.cache_consultas_sem_retorno.json`) para consultar APIs apenas para registros novos ou com metadados alterados.

---

## Sequência de Execução do Pipeline de Dados
| Etapa | Script / Ferramenta | Função no Pipeline | Log / Artefato Gerado |
| :--- | :--- | :--- | :--- |
| 1 | deduplicar_identificacao.py   | Agrupa duplicatas intra-base e inter-bases (Union-Find) e elege o registro canônico   | dados/01_identificacao_unica.csv, dados/01_deduplicacao_log.csv, logs/relatorio_deduplicacao_prisma.md |
| 2 | validar_dados.py  | Portão de entrada: valida UTF-8, colunas, chaves primárias e estrangeiras | logs/relatorio_validacao.md |
| 3 | normalizar_csv.py | Padroniza codificação, espaços, formatação e estrutura de DOIs    | logs/relatorio_normalizacao.md |
| 4 | verificar_links.py    | Testa acessibilidade HTTP das URLs com fallback de resolução via Crossref | logs/relatorio_links.md |
| 5 | enriquecer_metadados.py   | Preenche anos (XXXX), veículos e DOIs via Crossref, OpenAlex, Semantic Scholar e CORE | dados/01_identificacao_bruta_enriquecido.csv, logs/relatorio_enriquecimento.md |
| 6 | extrair_resumos_palavras_chave.py | Extrai abstracts e palavras-chave via OpenAlex, Crossref e meta tags (OJS/SciELO/DSpace)  | dados/01_identificacao_completa.csv, logs/relatorio_resumos.md |
| 7 | auditar_falsos_positivos.py   | Compara radicais trilíngues (PT/EN/ES) entre título e resumo com salvaguarda bilíngue | logs/relatorio_falsos_positivos.md, logs/falsos_positivos_blacklist.json | 
| 8 | deduplicar_corpus.py  | Audita duplicatas ocultas pós-enriquecimento e conflitos ativos entre registros aprovados |logs/relatorio_duplicatas.md |
| 9 | sincronizar_metadados_derivados.py    | Propaga ano, veiculo_publicacao e doi_ou_url corrigidos para tabelas derivadas    | logs/relatorio_sincronizacao.md |
| 10    | validar_dados.py --pos-enriquecimento | Portão de saída: revalida sincronismo completo após enriquecimento    | logs/relatorio_validacao.md |
| 11    | frictionless validate datapackage.json    | Valida conformidade estrutural e relacional FAIR contra o contrato datapackage.json   | logs/relatorio_frictionless.json |
| 12    | gerar_graficos.py | Gera as figuras analíticas do protocolo PRISMA em 300 DPI | figuras/*.png |
| 13    | gerar_bibtex.py   | Exporta referências bibliográficas padronizadas em BibTeX | corpus_final.bib |

---

## Síntese do Protocolo Metodológico

* **Período de busca:** Novembro de 2026.
* **Data da primeira publicação dos dados (v1.0.0):** 01/12/2026.
* **Recorte temporal das obras:** 2016 a 2026.
* **Idiomas:** Português, Inglês e Espanhol.
* **Bases de dados:** Portal de Periódicos da CAPES (via CAFe), SciELO e Google Scholar.
* **Fluxo quantitativo (PRISMA):**
        1. **Identificação:** registros recuperados nas bases de dados e deduplicados antes da triagem (`01_identificacao_bruta.csv` $\to$ `01_identificacao_unica.csv`).
        2. **Triagem:** avaliação de título e resumo vinculada formalmente aos critérios CI/CE (`02_triagem_decisao.csv`).
        3. **Elegibilidade:** classificação temática, filtro interseccional e avaliação de resolutividade operacional (`03_elegibilidade_eixos_tematicos.csv`).
        4. **Inclusão:** estudos consolidados no corpus final para leitura integral e extração analítica (`04_corpus_final_extracao.csv`).

---

## **Dicionário de Variáveis (Ciclo 00–04)**

Todos os arquivos .csv utilizam codificação **UTF-8** e separador **vírgula (,)**, estando formalmente descritos em datapackage.json.

### **0\. dados/00\_criterios\_inclusao\_exclusao.csv**

| Coluna | Descrição | Valores / Formato |
| :---- | :---- | :---- |
| codigo\_criterio | Identificador único do critério | CI01..CI99, CE01..CE99 |
| tipo | Natureza do critério | Inclusão ou Exclusão |
| rotulo | Rótulo padronizado para relatórios | Texto |
| descricao | Definição operacional do critério | Texto |
| etapa\_aplicacao | Etapa do fluxo PRISMA em que se aplica | Triagem ou Elegibilidade |

### **1a. dados/01\_identificacao\_bruta.csv**

| Coluna | Descrição | Valores / Formato |
| :---- | :---- | :---- |
| id\_ref | Código identificador único da obra | REF001 em diante |
| data\_coleta | Timestamp UTC da execução da busca | ISO-8601 (YYYY-MM-DDTHH:MM:SSZ) |
| base\_busca | Base de dados de origem | Google Scholar, SciELO, CAPES, etc. |
| string\_busca | Expressão booleana utilizada | String 1, String 2, etc. |
| titulo | Título completo da publicação | Texto |
| autores | Sobrenome e prenome dos autores | Texto (separado por ponto e vírgula) |
| ano | Ano de publicação | 2016 a 2026 ou XXXX |
| veiculo\_publicacao | Nome do periódico científico, evento ou repositório | Texto |
| doi\_ou\_url | Identificador digital (DOI) ou link de acesso | URL / DOI |
| resumo | Resumo recuperado diretamente na origem | Texto |
| origem\_dados | Método de incorporação à base bruta | Manual, Online ou Arquivo Fonte |

### **1b. dados/01\_identificacao\_unica.csv & dados/01\_deduplicacao\_log.csv**

Gerados por deduplicar\_identificacao.py a partir de 01\_identificacao\_bruta.csv. 01\_identificacao\_unica.csv mantém todas as colunas da base bruta acrescidas de:

* bases\_encontradas: lista separada por ponto e vírgula de todas as bases onde a obra foi localizada.  
* ids\_duplicados\_agrupados: lista dos id\_ref duplicados mesclados ao registro canônico.

### **1c. dados/01\_identificacao\_bruta\_enriquecido.csv & dados/01\_identificacao\_completa.csv**

Camadas derivadas geradas por enriquecer\_metadados.py e extrair\_resumos\_palavras\_chave.py, preservando proveniência e rastreabilidade de deduplicação, acrescidas em 01\_identificacao\_completa.csv de:

* resumo: resumo consolidado (originário ou recuperado via OpenAlex, Crossref e meta tags HTML).  
* palavras\_chave: descritores dos autores ou conceitos indexados (separados por ponto e vírgula).

### **2\. dados/02\_triagem\_decisao.csv**

| Coluna | Descrição | Valores / Formato |
| :---- | :---- | :---- |
| id\_ref | Chave estrangeira vinculada a 01\_identificacao\_unica.csv | REFXXX |
| titulo | Título da obra | Texto |
| status\_triagem | Decisão na triagem de título e resumo | Aprovado, Excluído, Duplicado, Pendente |
| codigo\_criterio | Código vinculado à tabela 00\_criterios\_inclusao\_exclusao.csv | CIXX ou CEXX |
| motivo\_triagem | Justificativa sintetizada da decisão | Texto |
| observacao | Notas adicionais de auditoria | Texto |

### **3\. dados/03\_elegibilidade\_eixos\_tematicos.csv**

| Coluna | Descrição | Valores / Formato |
| :---- | :---- | :---- |
| id\_ref | Chave estrangeira vinculada a 02\_triagem\_decisao.csv | REFXXX |
| titulo | Título completo da publicação | Texto |
| autores | Autores da obra | Texto |
| ano | Ano de publicação | 2016 a 2026 |
| eixo\_tematico | Categorização temática preliminar | Eixo 1, Eixo 2 ou Eixo 3 |
| aprovado\_interseccional | Articula pelo menos dois eixos da pesquisa? | Sim ou Não |
| aprovado\_resolutividade | Apresenta critérios operacionais, mediação docente ou evidências aplicadas à EPT? | Sim ou Não |
| motivo\_exclusao\_qualitativa | Motivo de não inclusão no corpus final | Texto |

### **4\. dados/04\_corpus\_final\_extracao.csv**

| Coluna | Descrição | Valores / Formato |
| :---- | :---- | :---- |
| id\_ref | Chave estrangeira vinculada a 03\_elegibilidade\_eixos\_tematicos.csv | REFXXX |
| titulo | Título completo da publicação | Texto |
| autores | Autores da obra | Texto |
| ano | Ano de publicação | 2016 a 2026 |
| veiculo\_publicacao | Periódico científico ou evento | Texto |
| doi\_ou\_url | Identificador digital (DOI) ou URL canônica | URL / DOI |

## 

## **Visualização dos Dados (PRISMA)**

Os gráficos abaixo são gerados e atualizados automaticamente a partir dos arquivos .csv da pasta dados/ via GitHub Actions:

### **1\. Recuperação por Expressão de Busca e Base de Dados**

### **2\. Motivos de Exclusão na Triagem Inicial**

### **3\. Distribuição Temática e Filtro Interseccional**

### **4\. Evolução Temporal do Corpus Final (2016–2026)**

### **5\. Cobertura das Dimensões Analíticas no Corpus Final**

---

## Como Reproduzir Localmente

Para auditar os conjuntos de dados, regenerar os gráficos ou exportar as referências bibliográficas em formato BibTeX na sua máquina, siga os passos abaixo:

### Pré-requisitos
* **Python 3.12** ou superior instalado.
* **Git** para clonagem do repositório.
* (Opcional) Variáveis de ambiente EMAIL_CONTATO (para acesso ao Polite Pool das APIs Crossref e OpenAlex) e CORE_API_KEY (para consultas na base CORE).

### Passo a Passo

**1. Clone o repositório e acesse a pasta do projeto:**
   ```bash
   git clone https://github.com/ifmt-danilosantos/rsl-racismo-algoritmico-llm-ept.git
   cd rsl-racismo-algoritmico-llm-ept
   ```

**2. Crie e ative um ambiente virtual (recomendado):**
   ```bash
   # No Linux/macOS:
   python3 -m venv venv
   source venv/bin/activate

   # No Windows:
   python -m venv venv
   venv\Scripts\activate
   ```

**3. Instale as dependências:**
   ```bash
   pip install -r requirements.txt
   ```

**4. Execute o pipeline completo de auditoria, enriquecimento e artefatos:**
    ```bash
    # Etapa 1 a 4: Deduplicação PRISMA, validação inicial, normalização e auditoria de links
    python scripts/deduplicar_identificacao.py
    python scripts/validar_dados.py
    python scripts/normalizar_csv.py
    python scripts/verificar_links.py
    
    # Etapa 5 a 6: Enriquecimento de metadados e extração de resumos/palavras-chave
    python scripts/enriquecer_metadados.py
    python scripts/extrair_resumos_palavras_chave.py
    
    # Etapa 7 a 11: Auditoria de falsos positivos, deduplicação pós-enriquecimento, sincronização e validação FAIR
    python scripts/auditar_falsos_positivos.py
    python scripts/deduplicar_corpus.py
    python scripts/sincronizar_metadados_derivados.py
    python scripts/validar_dados.py --pos-enriquecimento
    frictionless validate datapackage.json
    
    # Etapa 12 a 13: Artefatos finais — Figuras (300 DPI) e arquivo BibTeX
    python scripts/gerar_graficos.py
    python scripts/gerar_bibtex.py
    ```

Os relatórios detalhados de cada etapa serão gravados na pasta `logs/`.

**5. Execute a suíte de testes automatizados:**

    ```bash
    python -m pytest scripts/test
    ```

Testes legados baseados em `unittest` foram isolados em `scripts/tests/.old/`.
   
---

## Como Citar este Conjunto de Dados

Caso utilize estes dados ou a estrutura de categorização em sua pesquisa, cite o trabalho original:

> SANTOS, Danilo R.; ALBUQUERQUE, D. **Revisão Sistemática da Literatura (PRISMA): Racismo Algorítmico, LLMs e Educação Antirracista na EPT**. Zenodo, 2026. DOI: 10.5281/zenodo.24720714. Disponível em: https://doi.org/10.5281/zenodo.24720714.

---

## Licença

Este repositório adota licenciamento duplo em conformidade com as práticas de Ciência Aberta:
- **Conjuntos de dados (`dados/`), figuras (`figuras/`) e protocolo (`protocolo/`):** licenciados sob [Creative Commons Attribution 4.0 International (CC-BY-4.0)](LICENSE-DATA).
- **Código-fonte e scripts de automação (`scripts/`):** licenciados sob [MIT License](LICENSE).
