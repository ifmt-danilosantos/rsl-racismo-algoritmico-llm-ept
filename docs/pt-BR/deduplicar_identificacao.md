# Documentação Técnica: `deduplicar_identificacao.py`

## 1. Visão Geral e Papel na Arquitetura

O script `scripts/deduplicar_identificacao.py` é o **motor primário de deduplicação e consolidação canônica** da Etapa 01 (Identificação) do pipeline RSL/PRISMA.

Após a coleta bruta nas diferentes bases acadêmicas (`dados/01_identificacao_bruta.csv` / `01a`), o mesmo estudo frequentemente aparece múltiplas vezes — tanto entre bases distintas (`INTER_BASES`, ex.: SciELO e OpenAlex) quanto dentro da mesma base por variações de busca (`INTRA_BASE`). Este script identifica agrupamentos equivalentes, elege um registro canônico de maior qualidade informacional, herda metadados complementares das duplicatas descartadas e gera:

1. `dados/01_identificacao_unica.csv` (`01b`): base consolidada de registros únicos com rastreabilidade das bases e IDs agrupados.
2. `dados/01_deduplicacao_log.csv` (`01_log`): trilha auditável par-a-par com a regra de correspondência, similaridade e classificação intra/inter-bases.
3. `logs/relatorio_deduplicacao_prisma.md`: resumo quantitativo pronto para alimentar o topo do fluxograma PRISMA 2020.

## 2. Regras de Negócio e Lógica de Deduplicação

### 2.1. Blocagem Indexada e Agrupamento Transitivo (`UnionFind`)

Para evitar comparações quadráticas $O(n^2)$ cegas em bases extensas e garantir transitividade ($A = B$ e $B = C \implies \{A, B, C\}$ no mesmo *cluster*):

* **Índices de Candidatos:** Os registros são indexados previamente por **DOI canônico puro** (`extrair_doi_puro`) e por **prefixo normalizado de 18 caracteres** do título após remoção de artigos iniciais (`o`, `a`, `os`, `as`, `um`, `uma`, `the`, `an`, `el`, `la`, `los`, `las` via `_chave_prefixo_titulo`), impedindo que diferenças de artigo inicial quebrem o agrupamento.
* **Union-Find com Compressão de Caminho:** Todos os pares candidatos validados por `verificar_duplicata()` são unidos em componentes conexos determinísticos.

### 2.2. Regras de Correspondência em Cascata (`verificar_duplicata`)

1. **`DOI_EXATO` (Prioridade Máxima):**
   * Quando ambos os registros possuem DOI válido (`extrair_doi_puro`), DOIs idênticos confirmam a duplicata (`score = 1.0`). Se ambos possuem DOIs válidos porém distintos, o pareamento é imediatamente descartado (`False`), mesmo que os títulos sejam semelhantes.
2. **Salvaguardas Pré-Lexicais (Bloqueio de Falsos Positivos):**
   * **Marcadores Seriados (`extrair_marcadores_seriados`):** Bloqueia o pareamento caso os títulos possuam indicadores divergentes de parte, volume, edição, capítulo, tomo ou ano embutido (ex.: *"Parte 1"* vs. *"Parte 2"*).
   * **Coerência Temporal ($\pm 1$ ano):** Se ambos os registros informam ano de 4 dígitos (`normalizar_ano`), diferenças superiores a `1` ano invalidam a duplicata.
3. **`TITULO_ANO_AUTOR` (Similaridade $\ge 90\%$ + Autoria):**
   * Quando ambos os registros informam autores (`extrair_sobrenomes`), exige pelo menos **1 sobrenome normalizado em comum** ($\ge 3$ caracteres) aliado à similaridade lexical de título $\ge 0.90$ (`SequenceMatcher`).
4. **`TITULO_ESTRITO` (Similaridade $\ge 96\%$ sem Autoria):**
   * Quando falta informação de autoria em pelo menos um dos registros, exige similaridade lexical quase idêntica ($\ge 0.96$) para evitar falsos positivos.

### 2.3. Eleição do Registro Canônico e Herança de Metadados (`pontuar_completude`)

Dentro de cada *cluster* com $\ge 2$ registros, o representante oficial (`id_ref_canonico`) é eleito pelo maior escore de completude informacional:

* **+4 pontos:** Possui DOI válido (`10.xxxx/...`); **+1 ponto:** Possui URL genérica;
* **+3 pontos:** Possui resumo substantivo ($\ge 80$ caracteres);
* **+2 pontos:** Possui autores preenchidos;
* **+1 ponto:** Possui veículo de publicação preenchido;
* **+1 ponto:** Possui ano válido de 4 dígitos;
* **Critério de Desempate:** Em caso de empate exato na pontuação, preserva o registro coletado primeiro no CSV (`-idx`).

Após eleger o canônico, o script executa a **herança incremental de metadados**: qualquer campo vazio no canônico (`autores`, `ano`, `veiculo_publicacao`, `doi_ou_url`, `resumo`) é preenchido automaticamente a partir das duplicatas do mesmo *cluster*, preservando o máximo de informação antes da etapa de enriquecimento via APIs.

## 3. Rastreabilidade PRISMA e Persistência Atômica

* **Colunas de Rastreabilidade Adicionadas (`01_identificacao_unica.csv`):**
  * `bases_encontradas`: lista ordenada das bases onde a obra foi localizada (ex.: `SciELO; OpenAlex`).
  * `ids_duplicados_agrupados`: lista dos `id_ref` absorvidos pelo registro canônico (vazio para registros singulares).
* **Classificação de Redundância (`01_deduplicacao_log.csv`):** Cada registro removido é classificado como `INTRA_BASE` (duplicado dentro da mesma base) ou `INTER_BASES` (sobreposição entre bases distintas), permitindo reportar com precisão os números do fluxograma PRISMA 2020.
* **Persistência Atômica (`os.replace` via `.tmp`):** Tanto os CSVs (`01_identificacao_unica.csv` e `01_deduplicacao_log.csv`) quanto o relatório Markdown (`logs/relatorio_deduplicacao_prisma.md`) são gravados em arquivos temporários `.tmp` antes da substituição atômica.

## 4. Exemplos de Uso via CLI

```bash
# Executa deduplicação padrão resolvendo caminhos via datapackage.json
python scripts/deduplicar_identificacao.py

# Especifica arquivos alternativos de entrada e saída
python scripts/deduplicar_identificacao.py --entrada dados/01_identificacao_bruta.csv --saida dados/01_identificacao_unica.csv
```