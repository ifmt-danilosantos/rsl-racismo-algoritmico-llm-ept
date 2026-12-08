# Documentação Técnica: `validar_dados.py`

## 1. Visão Geral e Papel na Arquitetura RSL/PRISMA

O script `scripts/validar_dados.py` atua como o **portão de auditoria, qualidade de dados e integridade referencial** do pipeline de Revisão Sistemática da Literatura (RSL) baseado no protocolo **PRISMA 2020** e nos padrões **Frictionless Data / FAIR**.

Ele é responsável por garantir que nenhuma anomalia estrutural, perda de rastreabilidade durante a deduplicação, erro de codificação ou quebra relacional entre as famílias de dados (`00` a `04`) passe despercebida antes ou depois da execução das etapas automatizadas.

### Modos de Operação

O validador opera em dois regimes distintos, controlados pela flag de linha de comando `--pos-enriquecimento`:

| Modo de Execução | Comando | Comportamento frente a Artefatos Derivados (`01_unica`, `01b`, `01c`, `02`) |
| :--- | :--- | :--- |
| **Portão de Entrada** (Padrão) | `python scripts/validar_dados.py` | Tolera a ausência inicial dos artefatos derivados e de novos registros ainda não propagados para `02_triagem_decisao.csv`, emitindo `[AVISO]` não bloqueante. |
| **Pós-Enriquecimento** (Estrito) | `python scripts/validar_dados.py --pos-enriquecimento` | Exige que todos os artefatos derivados existam, estejam 100% sincronizados com a base canônica e que nenhum registro fique pendente de sincronização, convertendo divergências em `[ERRO]` bloqueante (`sys.exit(1)`). |

---

## 2. Inventário de Datasets Auditados

O script inspeciona duas categorias de arquivos CSV (codificação `UTF-8`, delimitador `,`) localizados em `dados/`:

1. **Tabelas Protocolares Obrigatórias (Arquitetura `00`–`04`):**
   * `00_criterios_inclusao_exclusao.csv` (`00a`): Critérios formais de inclusão e exclusão (`codigo_criterio`).
   * `00_base_busca.csv` (`00b`): Catálogo mestre das bases de dados, portais e agregadores consultados (`base_busca`).
   * `00_string_busca.csv` (`00c`): Registro auditável das expressões booleanas executadas (`string_busca`).
   * `01_identificacao_bruta.csv` (`01a`): Registro histórico e imutável de todos os achados coletados nas bases de dados.
   * `02_triagem_decisao.csv`: Decisões de triagem por título e resumo.
   * `03_elegibilidade_eixos_tematicos.csv`: Avaliação de texto completo e classificação temática.
   * `04_corpus_final_extracao.csv`: Síntese e extração de dados dos estudos incluídos.
2. **Artefatos Derivados da Família `01`:**
   * `01_identificacao_unica.csv`: Base canônica contendo apenas registros únicos após deduplicação intra e inter-bases.
   * `01_deduplicacao_log.csv`: Log auditável que mapeia cada registro duplicado (`id_ref_duplicado`) ao seu registro canônico sobrevivente (`id_ref_canonico`).
   * `01_identificacao_bruta_enriquecido.csv` (`01b`): Metadados bibliográficos enriquecidos via APIs acadêmicas.
   * `01_identificacao_completa.csv` (`01c`): Base consolidada com resumos e palavras-chave extraídos.

---

## 3. Regras de Negócio e Lógica de Validação

A execução segue uma sequência determinística de **11 etapas de auditoria**:

### 3.1. Conformidade FAIR (`datapackage.json`)
* Verifica se `datapackage.json` existe na raiz do projeto e possui JSON válido.
* Compara a lista ordenada de campos (`schema.fields`) de cada recurso declarado com o cabeçalho real do respectivo arquivo `.csv`. Qualquer coluna faltante ou excedente gera erro bloqueante.
* Sinaliza como `[AVISO]` qualquer arquivo `.csv` existente em `dados/` que ainda não esteja catalogado no `datapackage.json`.

### 3.2. Validação da Família `00` (Configuração e Escopo)
Antes de inspecionar os dados empíricos, o validador verifica a integridade interna das três tabelas de referência:
* **`00_criterios_inclusao_exclusao.csv`:** Unicidade e não nulidade de `codigo_criterio`.
* **`00_base_busca.csv`:** Unicidade e não nulidade de `base_busca`, além de restringir os campos booleanos `acesso_restrito` e `ativa` exclusivamente aos valores `"Sim"` ou `"Não"`.
* **`00_string_busca.csv`:** Unicidade e não nulidade de `string_busca`, obrigatoriedade de `expressao_booleana` preenchida, domínio fechado de `idioma` (`"Português"`, `"Inglês"`, `"Espanhol"` ou `"Multilíngue"`) e restrição de `ativa` a `"Sim"` ou `"Não"`.

### 3.3. Regras de Domínio e Chaves Estrangeiras em `01_identificacao_bruta.csv`
Para cada linha da coleta bruta, valida:
* **Chave Primária (`id_ref`):** Deve obedecer estritamente ao padrão `^REF[0-9]{3,}$` (ex.: `REF001`, `REF1042`).
* **Campos Obrigatórios:** `base_busca` e `titulo` não podem ser vazios.
* **Integridade Referencial (`01` $\rightarrow$ `00`):**
  * Todo valor de `base_busca` deve existir cadastrado como chave primária em `00_base_busca.csv`.
  * Todo valor não vazio de `string_busca` deve existir cadastrado como chave primária em `00_string_busca.csv` (células vazias oriundas de buscas manuais são aceitas).
* **Formato de Ano (`ano`):** Quando preenchido, deve conter exatamente 4 dígitos (`YYYY`) ou o marcador explícito de ausência `XXXX`.
* **Origem da Aquisição (`origem_dados`):** Aceita exclusivamente os valores `Manual`, `Online` ou `Arquivo Fonte` (*case-insensitive*), contabilizando a distribuição de cada origem para o relatório final.

### 3.4. Integridade de Chaves Primárias (`id_ref`)
* Garante unicidade e não nulidade de `id_ref` em todas as tabelas das famílias `01` a `04` (`identificacao`, `unica`, `enriquecido`, `completa`, `triagem`, `elegibilidade` e `corpus`).

### 3.5. Partição PRISMA e Rastreabilidade de Deduplicação
Para assegurar que o fluxograma PRISMA contabilize com exatidão os registros identificados, as duplicatas removidas antes da triagem e os estudos rastreados, o validador impõe quatro regras matemáticas de partição entre conjuntos:

1. **Pareamento Obrigatório:** `01_identificacao_unica.csv` e `01_deduplicacao_log.csv` devem existir sempre em par. A ausência de apenas um deles indica quebra na trilha de auditoria e gera `[ERRO]`.
2. **Disjunção de Papéis:** Um mesmo `id_ref` nunca pode figurar simultaneamente como `id_ref_duplicado` e `id_ref_canonico` no log de deduplicação:
   $$IDs_{\text{duplicados}} \cap IDs_{\text{canônicos}} = \emptyset$$
3. **Fechamento Exato da Coleta Bruta (Partição):** A união dos registros únicos preservados com os registros duplicados descartados deve reconstituir exatamente o conjunto total da coleta bruta (`01_identificacao_bruta.csv`), sem perdas nem criações de IDs:
   $$IDs_{\text{única}} \cup IDs_{\text{duplicados}} = IDs_{\text{bruta}}$$
4. **Bloqueio de Vazamento:** Nenhum `id_ref_duplicado` pode existir em `01_identificacao_unica.csv` ou avançar para `02_triagem_decisao.csv`.

*(Nota: Caso os arquivos de deduplicação ainda não tenham sido gerados no modo Portão de Entrada, o universo canônico assume temporariamente `01_identificacao_bruta.csv`.)*

### 3.6. Integridade Referencial entre Famílias (`00` $\rightarrow$ `01` $\rightarrow$ `02` $\rightarrow$ `03` $\rightarrow$ `04`)
* **Sincronismo `01_única` $\leftrightarrow$ `01b` e `01c`:** Os conjuntos de `id_ref` de `01_identificacao_bruta_enriquecido.csv` e `01_identificacao_completa.csv` devem corresponder exatamente aos IDs da base canônica (`01_identificacao_unica.csv`), evitando consultas desperdiçadas a registros duplicados.
* **Propagação `01_única` $\rightarrow$ `02_triagem_decisao.csv`:**
  * Não permite registros órfãos em `02` (IDs ausentes da base canônica).
  * No modo `--pos-enriquecimento`, exige cobertura total ($IDs_{02} = IDs_{\text{única}}$).
* **Validação de Critérios (`00a` $\rightarrow$ `02`):** Todo registro em `02_triagem_decisao.csv` cujo `status_triagem` seja diferente de `"Pendente"` deve referenciar um `codigo_criterio` válido cadastrado em `00_criterios_inclusao_exclusao.csv`.
* **Transição Triagem $\rightarrow$ Elegibilidade (`02` $\rightarrow$ `03`):** O conjunto de registros marcados como `"Aprovado"` em `02_triagem_decisao.csv` deve ser idêntico ao conjunto de registros presentes em `03_elegibilidade_eixos_tematicos.csv`.
* **Transição Elegibilidade $\rightarrow$ Corpus Final (`03` $\rightarrow$ `04`):** Todo registro em `04_corpus_final_extracao.csv` deve obrigatoriamente constar em `03_elegibilidade_eixos_tematicos.csv` ($IDs_{04} \subseteq IDs_{03}$).

### 3.7. Higiene Textual, Canonicalização de DOIs e Completude (`03` e `04`)
* **Detecção de *Mojibake*:** Expressão regular estrita (`(?:Ã[§£¡©ª­³´º¼]|â€[œ”™–—]|\ufffd)`) inspeciona títulos, autores, resumos e palavras-chave para alertar sobre falhas silenciosas de decodificação UTF-8/Latin-1.
* **Tags HTML/JATS Residuais:** Verifica se marcações XML/HTML (`<jats:p>`, `<i>`, `<span>`, etc.) oriundas de APIs (como Crossref ou SciELO) permaneceram nos campos textuais de `01b` ou `01c`.
* **Canonicalização de DOIs:** Em `01b` e `01c`, verifica se registros contendo DOI estão normalizados no formato canônico `https://doi.org/10.xxxx/...`, emitindo aviso caso encontre prefixos não padronizados (`10.xxxx/...`, `doi:`, `http://dx.doi.org/`).
* **Completude de Classificação e Extração:** Emite avisos caso registros já avançados para `03_elegibilidade_eixos_tematicos.csv` ou `04_corpus_final_extracao.csv` possuam colunas obrigatórias vazias (como `decisao_elegibilidade`, `status_elegibilidade`, `eixo_tematico` ou campos analíticos de `04_corpus_final_extracao.csv`).

---

## 4. Saídas Geradas e Códigos de Retorno

* **Relatório Markdown (`logs/relatorio_validacao.md`):** Gravado de forma atômica (via arquivo temporário `.tmp` seguido de `os.replace`) a cada execução com timestamp UTC, status geral (`APROVADO` ou `REPROVADO`), inventário de linhas/colunas, tabela consolidada do fluxo PRISMA (incluindo os totais `0a`, `0b` e `0c` da Família `00`), distribuição por origem de dados e listagem categorizada de erros e avisos.
* **Exit Codes:**
  * `0`: Auditoria aprovada (zero erros bloqueantes; avisos podem estar presentes).
  * `1`: Auditoria reprovada (um ou mais erros críticos detectados, interrompendo imediatamente a execução de orquestradores como `executar_pipeline.py`).
```[cite: 2, 3]
