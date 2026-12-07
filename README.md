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
├── .github/workflows/                                 # Automação CI/CD e pipelines PRISMA no GitHub Actions
├── .zenodo.json                                       # Metadados de indexação automática no Zenodo
├── CHANGELOG.md                                       # Histórico de versões do repositório
├── CITATION.cff                                       # Metadados padronizados de citação acadêmica
├── DATA-LICENSE.md                                    # Licença de uso (CC-BY-4.0) para os dados, figuras e protocolo
├── LICENSE                                            # Licença de uso (MIT) para os scripts de automação
├── README.md                                          # Documentação do protocolo, pipeline, dicionário de variáveis e uso
├── datapackage.json                                   # Dicionário de dados estruturado (Frictionless Data)
├── requirements.txt                                   # Dependências Python para execução dos scripts
├── dados/
|   ├── importacao_pendente/                           # Pasta auxiliar para o processo das buscas por referências
|   ├── 00_criterios_inclusao_exclusao.csv             # Arquivo com os critérios de inclusão e exclusão para a revisão
│   ├── 01_identificacao_bruta.csv                     # [Primário] Conjunto inicial recuperado nas bases de dados (n = 234)
│   ├── 01_identificacao_bruta_enriquecido.csv         # [Gerado] Conjunto após recuperação automatizada de DOIs, anos e veículos
│   ├── 01_identificacao_completa.csv                  # [Gerado] Base consolidada com resumos e palavras-chave extraídos
│   ├── 02_triagem_eixos_tematicos.csv                 # [Primário/Sincronizado] Obras aprovadas na triagem e classificadas por eixos (n = 88)
│   └── 03_corpus_final_extracao.csv                   # [Primário/Sincronizado] Matriz de síntese e dimensões analíticas do corpus final (n = 20)
├── docs/                                              # Documentação multilíngue do projeto (EN / ES)
|   ├── README.en.md                                   # Documentação principal em inglês
│   ├── README.es.md                                   # Documentação principal em espanhol
│   └── pt-BR/                                         # Documentação em português
│        ├── README.md                                 # Indice da documentação em portuguÊs
│        ├── buscar_apis_abertas.md                    # Documentação para o script utilitário buscar_apis_abertas.py
│        ├── gerar_relatorio_busca.md                  # Documentação para o script utilitário gerar_relatorio_busca.py
│        ├── importar_bibliografia.md                  # Documentação para o script utilitário mesclar_planilhas_busca.py
│        └── mesclar_planilhas_busca.md
├── figuras/                                           # Figuras analíticas em alta resolução (300 DPI) geradas via script
├── logs/                                              # Relatórios diagnósticos e logs de execução do pipeline de dados
│   ├── relatorio_validacao.md                         # Auditoria de codificação UTF-8 e integridade referencial
│   ├── relatorio_normalizacao.md                      # Diagnóstico de padronização de caracteres e DOIs
│   ├── relatorio_links.md                             # Verificação de disponibilidade HTTP e resolução Crossref
│   ├── relatorio_enriquecimento.md                    # Balanço de metadados recuperados por API (Crossref, OpenAlex, S2, CORE)
│   ├── relatorio_resumos.md                           # Cobertura de abstracts e palavras-chave extraídos
│   ├── relatorio_falsos_positivos.md                  # Auditoria lexical Título × Resumo e sugestões para blacklist
│   ├── relatorio_duplicatas.md                        # Detecção de registros duplicados (DOI, URL e similaridade de título)
│   └── relatorio_sincronizacao.md                     # Histórico de propagação de metadados para as tabelas 02 e 03
├── protocolo/
│   ├── blacklist_enriquecimento.json                  # Lista curada de IDs bloqueados contra falsos positivos de API
│   ├── checklist_prisma_2020.md                       # Preenchimento dos 27 itens da diretriz PRISMA 2020
│   ├── strings_busca.md                               # Protocolo de Busca e Estratégia de Recuperação (PRISMA)
│   └── v1.0.0 - fluxograma_prisma                     # Fluxograma da execução do protocolo
├── report/                                            # Relatórios analíticos, sínteses temáticas e exportações bibliométricas
└── scripts/
|    ├── validar_dados.py                               # Portão de entrada/saída: codificação, esquemas e integridade referencial
|    ├── normalizar_csv.py                              # Higienização UTF-8, espaços, formatos e DOIs
|    ├── verificar_links.py                             # Auditoria de disponibilidade de links com fallback Crossref
|    ├── enriquecer_metadados.py                        # Recuperação incremental de anos, veículos e DOIs via APIs acadêmicas
|    ├── extrair_resumos_palavras_chave.py              # Coleta incremental de abstracts e keywords (APIs + scraping OJS/SciELO)
|    ├── auditar_falsos_positivos.py                    # Validação cruzada Título × Resumo para bloquear correspondências errôneas
|    ├── deduplicar_corpus.py                           # Identificação de duplicatas por DOI, URL e similaridade de título
|    ├── sincronizar_metadados_derivados.py             # Propaga metadados enriquecidos para as tabelas 02 e 03 sem alterar análises
|    ├── gerar_graficos.py                              # Gera as figuras PRISMA em 300 DPI na pasta figuras/
|    ├── gerar_bibtex.py                                # Exporta referências BibTeX a partir de 03_corpus_final_extracao.csv
|    ├── analise_bibliometrica_bruta.py                 # Gera relatório de análise bibliométrica dos dados brutos
|    ├── analise_palavras_chave.py                      # Mapeia frequência e coocorrência de palavras-chave
|    ├── exportar_matriz_sintese.py                     # Agrupa estudos por eixo_principal e exporta síntese em report/
|    ├── gerar_relatorio_analise_dados_brutos.py        # Relatório descritivo de 01_identificacao_bruta.csv
|    └── gerar_relatorio_resumo.py                      # Estatísticas descritivas consolidadas do protocolo PRISMA
│    └── utilitarios/
│        ├── buscar_apis_abertas.py                     # Utilitário para buscar por obras em bases com apis públicas
│        ├── gerar_relatorio_busca.py                   # Utilitário para gerar um relatório com os dados da busca realizaada
│        ├── importar_bibliografia.py                   # Utilitário para importar para a tabela de dados brutos a partir de arquivos de referência
│        └── mesclar_planilhas_busca.py                 # Utilitários para consolidar diferentes planilhas de busca
└── .github/                                            # Pasta com as configurações para o git
        ├── ISSUE_TEMPLATE/
        │   ├── reportar_erro.md
        │   └── sugerir_estudo.md
        └── workflows/
            ├── auditar-falsos-positivos.yml
            ├── enriquecer-metadados.yml
            ├── exportar-matriz-sintese.yml
            ├── extrair-resumos.yml
            ├── gerar-analise-bibliometrica.yml
            ├── gerar-analise-palavras-chave.yml
            ├── gerar-bibtex.yml
            ├── gerar-graficos.yml
            ├── gerar-relatorio-identificacao.yml
            ├── prisma-pipeline.yaml
            └── validar-dados.yml
```

---

## Arquitetura do Pipeline Automatizado (CI/CD & FAIR)
Para contribuir com novos registros sem precisar manipular múltiplos arquivos derivados ou perder o trabalho acumulado, o repositório separa dados primários de artefatos reproduzíveis:

* **Edição pela comunidade:** Novos registros devem ser inseridos exclusivamente em dados/01_identificacao_bruta.csv (e, quando aplicável, nas colunas qualitativas de 02_triagem_eixos_tematicos.csv e 03_corpus_final_extracao.csv).
* **Geração automática e incremental:** Os arquivos 01_identificacao_bruta_enriquecido.csv e 01_identificacao_completa.csv são gerados e atualizados automaticamente pelo workflow .github/workflows/validar-dados.yml, reaproveitando o cache já consolidado e consultando APIs apenas para registros novos ou incompletos.

---

## Sequência de Execução do Pipeline de Dados
| Etapa | Script | Função no Pipeline | Log / Artefato Gerado |
| :--- | :--- | :--- | :--- |
| 1 | `validar_dados.py` | Portão de entrada: valida UTF-8, colunas, chaves primárias e estrangeiras | `logs/relatorio_validacao.md` |
| 2 | `normalizar_csv.py` | Padroniza codificação, espaços, formatação e estrutura de DOIs | `logs/relatorio_normalizacao.md` |
| 3 | `verificar_links.py` | Testa acessibilidade HTTP das URLs com fallback de resolução via Crossref | `logs/relatorio_links.md` |
| 4 | `enriquecer_metadados.py` | Preenche anos (XXXX), veículos e DOIs via Crossref, OpenAlex, Semantic Scholar e CORE | `dados/01_identificacao_bruta_enriquecido.csv`, `logs/relatorio_enriquecimento.md` |
| 5 | `extrair_resumos_palavras_chave.py` | Extrai abstracts e palavras-chave via OpenAlex, Crossref e meta tags (OJS/SciELO/DSpace) | `dados/01_identificacao_completa.csv`, `logs/relatorio_resumos.md` |
| 6 | `auditar_falsos_positivos.py` | Compara radicais trilíngues (PT/EN/ES) entre título e resumo para detectar erros de API | `logs/relatorio_falsos_positivos.md` |
| 7 | `deduplicar\_corpus.py` | Audita duplicatas ocultas por DOI, URL canônica ou similaridade de título (≥88%) | `logs/relatorio_duplicatas.md` |
| 8 | `sincronizar_metadados_derivados.py` | Propaga ano, veiculo_publicacao e doi_ou_url corrigidos para 02 e 03 | `logs/relatorio_sincronizacao.md` |
| 9 | `validar_dados.py --pos-enriquecimento` | Portão de saída: revalida sincronismo completo antes de gerar figuras e BibTeX | `logs/relatorio_validacao.md` |

---

## Síntese do Protocolo Metodológico

* **Período de busca:** Novembro de 2026.
* **Data da primeira publicação dos dados:** 01/12/2026
* **Data da versão corrente dos dados publicados:** 01/12/2026 
* **Recorte temporal das obras:** 2016 a 2026.
* **Idiomas:** Português e Inglês.
* **Bases de dados:** Portal de Periódicos da CAPES (via CAFe), SciELO e Google Scholar.
* **Fluxo quantitativo (PRISMA):**
  1. **Identificação:** $n = 234$ registros recuperados (Google Scholar: $228$; SciELO: $6$; Portal CAPES: $0$).
  2. **Triagem:** $n = 146$ registros excluídos; $n = 88$ obras aprovadas para classificação temática.
  3. **Elegibilidade:** $n = 68$ registros excluídos após análise interseccional ($n = 38$ pré-selecionados) e filtro de resolutividade operacional.
  4. **Inclusão:** $n = 20$ estudos consolidados no corpus final para leitura integral e extração analítica.

---

## Dicionário de Variáveis

Todos os arquivos `.csv` utilizam codificação **UTF-8** e separador **vírgula (`,`)** para garantir compatibilidade direta com Microsoft Excel, LibreOffice Calc, Python (`pandas`) e R.

### 1. `dados/01_identificacao_bruta.csv` ($n = 234$)
| Coluna | Descrição | Valores / Formato |
| :--- | :--- | :--- |
| `id_ref` | Código identificador único da obra | `REF001` a `REF234` |
| `base_busca` | Base de dados de origem | `Google Scholar`, `SciELO`, `CAPES` |
| `string_busca` | Expressão booleana utilizada | `String 1`, `String 2`, `String 3`, `String 4a`, `String 4b`, `String 4c` |
| `titulo` | Título completo da publicação | Texto |
| `autores` | Sobrenome e prenome dos autores | Texto (separado por ponto e vírgula) |
| `ano` | Ano de publicação | `2016` a `2026` ou `XXXX` |
| `veiculo_publicacao` | Nome do periódico científico ou evento | Texto |
| `doi_ou_url` | Identificador digital (DOI) ou link de acesso | URL / Texto |
| `status_triagem` | Resultado da leitura de título, resumo e metadados | `Aprovado` ou `Excluído` |
| `motivo_exclusao` | Justificativa padronizada em caso de exclusão | `Fora do escopo`, `Sem recorte étnico-racial/viés`, `Fora do recorte temporal`, `Tipo de documento inválido`, `Duplicado/Erro de arquivo`, `N/A` |

### 1a. `dados/01_identificacao_bruta_enriquecido.csv` ($n = 234$)
Derivado de `01_identificacao_bruta.csv` os dados são tratados por (`enriquecer_metadados.py`) preenchendo veiculo_publicacao` e `doi_ou_url`.

### 1b. `dados/01_identificacao_completa.csv` ($n = 234$)

Derivado de `01_identificacao_bruta_enriquecido.csv` após as etapas automatizadas de enriquecimento de metadados (`enriquecer_metadados.py`) e extração textual (`extrair_resumos_palavras_chave.py`). Mantém todas as colunas originais acrescidas de:

| Coluna | Descrição | Valores / Formato |
| :--- | :--- | :--- |
| `resumo` | Resumo (Abstract/Resumen) recuperado via OpenAlex, Crossref ou meta tags HTML | Texto ou `N/A` |
| `palavras_chave` | Palavras-chave informadas pelos autores ou conceitos indexados | Texto (separado por ponto e vírgula) ou `N/A` |


### 2. `dados/02_triagem_eixos_tematicos.csv` ($n = 88$)
| Coluna | Descrição | Valores / Formato |
| :--- | :--- | :--- |
| `id_ref` | Chave estrangeira vinculada à tabela 01 | `REFXXX` |
| `titulo` | Título completo da publicação | Texto |
| `autores` | Autores da obra | Texto |
| `ano` | Ano de publicação | `2016` a `2026` |
| `eixo_tematico` | Categorização temática preliminar | `Eixo 1 - Racismo Algorítmico / LLMs` ($n=26$); `Eixo 2 - Políticas Afirmativas na EPT` ($n=46$); `Eixo 3 - Avaliação de Materiais / Ética de IA` ($n=16$) |
| `aprovado_interseccional` | Articula pelo menos dois eixos da pesquisa? ($n = 38$) | `Sim` ou `Não` |
| `aprovado_resolutividade` | Apresenta critérios operacionais, mediação docente ou evidências aplicadas à EPT? ($n = 20$) | `Sim` ou `Não` |
| `motivo_exclusao_qualitativa` | Motivo de não inclusão no corpus final | Texto ou `N/A` |

### 3. `dados/03_corpus_final_extracao.csv` ($n = 20$)
| Coluna | Descrição | Valores / Formato |
| :--- | :--- | :--- |
| `id_ref` | Chave estrangeira vinculada às tabelas 01 e 02 | `REFXXX` |
| `citacao_abnt` | Referência completa formatada | Texto |
| `eixo_principal` | Eixo predominante do estudo | `Eixo 1`, `Eixo 2` ou `Eixo 3` |
| `natureza_estudo` | Abordagem metodológica da obra | `Teórico-conceitual`, `Empírico`, `Documental`, `Revisão` |
| `dim_1_representatividade` | Contribuições para Representatividade e Protagonismo Étnico-Racial | Texto |
| `dim_2_descolonizacao` | Contribuições para Descolonização Epistêmica e Curricular | Texto |
| `dim_3_vieses_alucinacoes` | Contribuições para Detecção de Vieses, Apagamentos e "Alucinações" | Texto |
| `dim_4_mediacao_docente` | Contribuições para Mediação Docente, Autoria e Transparência | Texto |
| `sintese_achados` | Principais resultados e implicações para a gestão pedagógica na EPT | Texto |

---

## Visualização dos Dados (PRISMA)

Os gráficos abaixo são gerados e atualizados automaticamente a partir dos arquivos `.csv` da pasta `dados/` via GitHub Actions:

### 1. Recuperação por Expressão de Busca e Base de Dados ($n = 234$)
![Distribuição por Base e String](figuras/fig1_distribuicao_bases_strings.png)

### 2. Motivos de Exclusão na Triagem Inicial ($n = 146$)
![Motivos de Exclusão](figuras/fig2_motivos_exclusao_triagem.png)

### 3. Distribuição Temática e Filtro Interseccional ($n = 88$)
![Eixos Temáticos e Interseccionalidade](figuras/fig3_eixos_tematicos_interseccionalidade.png)

### 4. Evolução Temporal do Corpus Final (2016–2026)
![Evolução Temporal](figuras/fig4_evolucao_temporal_corpus.png)

### 5. Cobertura das Dimensões Analíticas no Corpus Final ($n = 20$)
![Dimensões Analíticas](figuras/fig5_dimensoes_analiticas_corpus.png)

---

## Como Reproduzir Localmente

Para auditar os conjuntos de dados, regenerar os gráficos ou exportar as referências bibliográficas em formato BibTeX na sua máquina, siga os passos abaixo:

### Pré-requisitos
* **Python 3.10** ou superior instalado.
* **Git** para clonagem do repositório.
* (Opcional) Variáveis de ambiente EMAIL_CONTATO (para acesso ao Polite Pool das APIs Crossref e OpenAlex) e CORE_API_KEY (para consultas na base CORE).

### Passo a Passo

1. **Clone o repositório e acesse a pasta do projeto:**
   ```bash
   git clone https://github.com/ifmt-danilosantos/rsl-racismo-algoritmico-llm-ept.git
   cd rsl-racismo-algoritmico-llm-ept
   ```

2. **Crie e ative um ambiente virtual (recomendado):**
   ```bash
   # No Linux/macOS:
   python3 -m venv venv
   source venv/bin/activate

   # No Windows:
   python -m venv venv
   venv\Scripts\activate
   ```

3. **Instale as dependências:**
   ```bash
   pip install -r requirements.txt
   ```

4. **Execute o pipeline completo de auditoria, enriquecimento e artefatos:**
   ```bash
   # Etapa 1 a 3: Validação inicial, normalização e auditoria de links
   python scripts/validar_dados.py
   python scripts/normalizar_csv.py
   python scripts/verificar_links.py
    
   # Etapa 4 a 5: Enriquecimento de metadados e extração de resumos/palavras-chave
   python scripts/enriquecer_metadados.py
   python scripts/extrair_resumos_palavras_chave.py
    
   # Etapa 6 a 9: Auditoria de falsos positivos, deduplicação, sincronização e revalidação
   python scripts/auditar_falsos_positivos.py
   python scripts/deduplicar_corpus.py
   python scripts/sincronizar_metadados_derivados.py
   python scripts/validar_dados.py --pos-enriquecimento
    
   # Artefatos finais: Figuras (300 DPI) e arquivo BibTeX
   python scripts/gerar_graficos.py
   python scripts/gerar_bibtex.py
   ```
   Os relatórios detalhados de cada etapa serão gravados na pasta logs/.
   
---

## Como Citar este Conjunto de Dados

Caso utilize estes dados ou a estrutura de categorização em sua pesquisa, cite o trabalho original:

> SANTOS, Danilo R.; ALBUQUERQUE, D. **Revisão Sistemática da Literatura (PRISMA): Racismo Algorítmico, LLMs e Educação Antirracista na EPT**. Zenodo, 2026. DOI: 10.5281/zenodo.24720714. Disponível em: https://doi.org/10.5281/zenodo.24720714.

---

## Licença

Este repositório adota licenciamento duplo em conformidade com as práticas de Ciência Aberta:
- **Conjuntos de dados (`dados/`), figuras (`figuras/`) e protocolo (`protocolo/`):** licenciados sob [Creative Commons Attribution 4.0 International (CC-BY-4.0)](LICENSE-DATA).
- **Código-fonte e scripts de automação (`scripts/`):** licenciados sob [MIT License](LICENSE).
