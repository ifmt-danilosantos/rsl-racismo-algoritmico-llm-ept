A sequência de criação e processamento dos arquivos da **Família 01** segue um fluxo linear de 4 etapas de transformação, partindo da coleta bruta até a base consolidada que alimenta a etapa de triagem (`Família 02`):

1. **Coleta e Registro Bruto (`01_identificacao_bruta.csv`)**  
   * **Como é criado:** Alimentado diretamente pelas buscas nas bases de dados científicas e APIs acadêmicas (ou via inserção manual/importação de arquivos fonte), registrando cada ocorrência com `id_ref` (`REFxxx`), `data_coleta`, `base_busca`, `string_busca`, metadados bibliográficos originais e `origem_dados`.  
   * **Papel:** Fonte primária imutável da identificação (sem julgamento humano de triagem), vinculada por chave estrangeira às tabelas `00_base_busca.csv` e `00_string_busca.csv`.  
2. **Deduplicação Pré-Triagem (`01_identificacao_unica.csv` e `01_deduplicacao_log.csv`)**  
   * **Script responsável:** `scripts/deduplicar_identificacao.py`  
   * **Entrada:** `dados/01_identificacao_bruta.csv`  
   * **Saídas geradas simultaneamente:**  
     * `01_identificacao_unica.csv`: agrupa registros equivalentes (via algoritmo *Union-Find* por DOI exato, título+ano+autor ou título estrito), mantendo apenas um registro canônico por obra e registrando a rastreabilidade em `bases_encontradas` e `ids_duplicados_agrupados`.  
     * `01_deduplicacao_log.csv`: registra par a par cada duplicata removida (`INTRA_BASE` ou `INTER_BASES`), a regra de correspondência aplicada e o respectivo `id_ref_canonico`, garantindo auditabilidade para o fluxograma PRISMA 2020\.  
3. **Enriquecimento de Metadados Bibliográficos (`01_identificacao_bruta_enriquecido.csv`)**  
   * **Script responsável:** `scripts/enriquecer_metadados.py` (com suporte de `cache_negativo.py` e `auditar_falsos_positivos.py`)  
   * **Entrada:** `dados/01_identificacao_unica.csv`  
   * **Saída gerada:** `01_identificacao_bruta_enriquecido.csv`, que preenche lacunas de `ano`, `veiculo_publicacao` e `doi_ou_url` canonicalizado (`[https://doi.org/10.xxxx/](https://doi.org/10.xxxx/)...`) via cascata multi-API, preservando os resumos já coletados e bloqueando falsos positivos.  
4. **Extração e Consolidação de Resumos e Palavras-Chave (`01_identificacao_completa.csv`)**  
   * **Script responsável:** `scripts/extrair_resumos_palavras_chave.py`  
   * **Entrada:** `dados/01_identificacao_bruta_enriquecido.csv`  
   * **Saída gerada:** `01_identificacao_completa.csv`, camada final da Família 01 que completa os resumos faltantes (`resumo`), higieniza tags HTML/JATS residuais e acrescenta a coluna `palavras_chave`, deixando os registros prontos para a avaliação na **Família 02** (`02_triagem_decisao.csv`) e para o relatório de duplicatas pós-enriquecimento (`deduplicar_corpus.py`).

### **Diagrama Resumido do Fluxo (Família 01\)**

01\_identificacao\_bruta.csv  
   │  
   ▼  \[deduplicar\_identificacao.py\]  
   ├──► 01\_deduplicacao\_log.csv        (auditoria PRISMA das duplicatas removidas)  
   └──► 01\_identificacao\_unica.csv     (registros canônicos únicos)  
           │  
           ▼  \[enriquecer\_metadados.py\]  
        01\_identificacao\_bruta\_enriquecido.csv  
           │  
           ▼  \[extrair\_resumos\_palavras\_chave.py\]  
        01\_identificacao\_completa.csv  ──► alimenta 02\_triagem\_decisao.csv (Família 02\)  
