# Documentação Técnica: `normalizar_csv.py`

## 1. Visão Geral e Papel na Arquitetura

O script `scripts/normalizar_csv.py` é o **motor de padronização tabular e conformidade estrutural** do pipeline RSL/PRISMA. Ele opera em dois momentos estratégicos da execução orquestrada (`executar_pipeline.py`):

1. **Pré-saneamento (Etapa 1):** Higieniza os arquivos brutos (`00` a `04`) antes da deduplicação e das chamadas às APIs externas, corrigindo codificações heterogêneas, separadores e chaves mal formatadas.
2. **Pós-saneamento (Etapa 5):** Garante que metadados inseridos automaticamente por APIs acadêmicas ou raspagem HTML em `01_identificacao_bruta_enriquecido.csv` (`01b`) e `01_identificacao_completa.csv` (`01c`) obedeçam estritamente às regras de negócio e ao esquema FAIR antes da sincronização relacional e da validação final.

## 2. Escopo de Arquivos Processados

O script percorre de forma determinística os datasets da arquitetura `00`–`04` localizados em `dados/`:

* `00_criterios_inclusao_exclusao.csv`
* `01_identificacao_bruta.csv` (`01a`)
* `01_identificacao_unica.csv` (base canônica pós-deduplicação)
* `01_identificacao_bruta_enriquecido.csv` (`01b`)
* `01_identificacao_completa.csv` (`01c`)
* `02_triagem_decisao.csv`
* `03_elegibilidade_eixos_tematicos.csv`
* `04_corpus_final_extracao.csv`

*(Arquivos opcionais ou derivados ainda não gerados em execuções iniciais são ignorados de forma segura e registrados como `⚠️ Ausente` no relatório de execução.)*

## 3. Regras de Negócio e Pipeline de Transformação

Para cada arquivo CSV existente, o script executa uma sequência ordenada de **9 etapas de saneamento**:

### 3.1. Leitura Resiliente de Codificação e Delimitador (`ler_csv_robusto`)

* **Regra:** Arquivos exportados de planilhas (Excel/LibreOffice) ou bases bibliográficas frequentemente chegam em `UTF-8 com BOM`, `Latin-1` ou `Windows-1252` e separados por ponto e vírgula (`;`).
* **Lógica:** Testa sequencialmente os codecs `["utf-8", "utf-8-sig", "latin-1", "cp1252"]` com detecção automática de delimitador (`sep=None, engine="python"`), convertendo todos os dados para `str` para evitar perda de zeros à esquerda ou coerção indesejada de tipos.

### 3.2. Higienização Textual Unificada (Integração com `normalizacao_campos.py`)

* **Regra:** Evita duplicação de regras de limpeza entre scripts da cadeia.
* **Lógica:** Aplica `limpar_texto_bibliografico()` em todos os nomes de colunas e em todas as células da tabela, realizando em uma única passada:
  * Reversão segura de *mojibake* (`Ã§`, `Ã£`, `â€œ`, etc.);
  * Decodificação de entidades HTML (`html.unescape`);
  * Remoção de tags HTML/JATS residuais;
  * Colapso de quebras de linha, tabulações e espaços múltiplos.

### 3.3. Remoção de Linhas Vazias e Alinhamento FAIR (`datapackage.json`)

* **Remoção de Linhas Nulas:** Descarta qualquer linha em que 100% das colunas estejam vazias após a higienização, contabilizando o total removido para auditoria.
* **Alinhamento de Esquema:** Lê `datapackage.json` e garante que todas as colunas declaradas em `schema.fields` existam na ordem exata especificada pelo contrato FAIR (preenchendo colunas ausentes com `""` e preservando eventuais colunas extras ao final).

### 3.4. Padronização de Chaves Primárias, Estrangeiras e Datas

* **Identificador de Referência (`id_ref`):** Normaliza variações manuais (`ref-1`, `REF 01`, `REF-001`) para o formato canônico `REF001` (`^REF[0-9]{3,}$`), extraindo o componente numérico e formatando com no mínimo 3 dígitos.
* **Código de Critério (`codigo_criterio`):** Padroniza códigos como `ci-1` ou `ce 2` para `CI01` e `CE02`, preservando o marcador explícito `N/A` quando aplicável.
* **Ano de Publicação (`ano`):** Remove sufixos decimais de leitura numérica (`2024.0` $\rightarrow$ `2024`), converte marcadores de ausência temporal (`S.D.`, `S/D`, `N/A`) para `XXXX` e delega a extração de 4 dígitos válidos (`1900–2099`) para `normalizar_ano()`, garantindo conformidade estrita com `^([0-9]{4}|XXXX)$`.

### 3.5. Limpeza de Marcadores Textuais de Ausência (`normalizar_ausente`)

* **Regra:** Campos descritivos vazios não devem conter textos artificiais que enganem verificações de completude nas etapas de enriquecimento via API.
* **Lógica:** Nas colunas `string_busca`, `autores`, `veiculo_publicacao`, `doi_ou_url`, `resumo` e `palavras_chave`, converte sentinelas como `"N/A"`, `"nan"`, `"none"`, `"null"`, `"-"`, `"não informado"` e `"sem resumo"` em string vazia (`""`).

### 3.6. Regras Específicas por Família de Dados (`00` a `04`)

* **Família `00` (`00_criterios_inclusao_exclusao.csv`):**
  * Padroniza `tipo` para `"Inclusão"` ou `"Exclusão"` e ordena deterministicamente por `codigo_criterio`.
* **Família `01` (`01a`, `01_identificacao_unica`, `01b`, `01c`):**
  * Canonicaliza `doi_ou_url` via `normalizar_doi_ou_url()` para o padrão `https://doi.org/10.xxxx/...` em minúsculas, contabilizando quantos registros tiveram o DOI corrigido.
  * Padroniza `origem_dados` (em `01a` e `01_identificacao_unica`) para o domínio fechado `{"Manual", "Online", "Arquivo Fonte"}`.
* **Família `02` (`02_triagem_decisao.csv`):**
  * Padroniza `status_triagem` para `{"Aprovado", "Excluído", "Duplicado", "Pendente"}` (assumindo `"Pendente"` quando vazio).
  * **Trava de Integridade de Motivo:** Preenche `motivo_triagem` com `"N/A"` **exclusivamente** quando `status_triagem == "Aprovado"` e o motivo estiver vazio, evitando mascarar registros `"Pendente"` ou `"Excluído"` sem justificativa.
* **Família `03` (`03_elegibilidade_eixos_tematicos.csv`):**
  * Padroniza campos booleanos (`aprovado_interseccional`, `aprovado_resolutividade`) para `"Sim"` ou `"Não"`.

### 3.7. Ordenação Estável e Persistência Atômica (`salvar_csv_atomico`)

* **Ordenação:** Ordena todas as tabelas que possuem `id_ref` utilizando algoritmo estável (`kind="mergesort"`), mantendo diffs limpos e previsíveis no controle de versão (Git).
* **Escrita Atômica:** Para evitar corrupção ou truncamento de dados em caso de interrupção abrupta (falha de energia ou `Ctrl+C`), o DataFrame é gravado primeiro em um arquivo temporário (`.csv.tmp`) em `UTF-8` com separador `,` e só então substitui o arquivo de destino via `os.replace()`.

## 4. Artefato de Auditoria Gerado

Ao término de cada execução, o script gera ou atualiza `logs/relatorio_normalizacao.md`, registrando:
* Data/hora UTC da execução;
* Status de processamento de cada dataset (`✅ Normalizado` ou `⚠️ Ausente`);
* Encoding original detectado antes da conversão para `UTF-8`;
* Quantidade total de registros válidos, linhas vazias removidas e DOIs canonicalizados.