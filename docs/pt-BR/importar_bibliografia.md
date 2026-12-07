# Utilitário de Importação Bibliográfica (`importar_bibliografia.py`)

**Localização:** `scripts/utilitarios/importar_bibliografia.py`

**Destino dos Dados:** `dados/01_identificacao_bruta.csv`

---

## 1. Finalidade

O script `importar_bibliografia.py` automatiza a ingestão de referências exportadas de bases de dados científicas e gerenciadores bibliográficos para a tabela primária de identificação bruta (`dados/01_identificacao_bruta.csv`).

Ele elimina a digitação manual de metadados, garante conformidade imediata com o esquema da arquitetura proposta neste modelo, mantém a rastreabilidade da estratégia de busca (`base_busca` e `string_busca`) e preserva a integridade da numeração sequencial (`REFxxx`) sem sobrescrever registros anteriores.


## 2. Formatos Suportados e Mapeamento de Campos

O `parser` opera em Python puro (sem dependências externas de `parsing`) e detecta automaticamente a codificação do arquivo de entrada (`UTF-8`, `UTF-8-SIG`, `Latin-1` ou `CP1252`).


| Coluna Destino (`01_identificacao_bruta.csv`) | Origem BibTeX (`.bib`) | Origem RIS (`.ris`) | Regra de Fallback / Padronização |
| :----- | ----- | ----- | ----- |
id_ref | Gerado automaticamente | Gerado automaticamente | Continua a sequência a partir do maior `REFxxx` existente (ex.: REF042) |
base_busca | Parâmetro CLI `--base` | Parâmetro CLI `--base` | Texto exato informado na execução |
string_busca | Parâmetro CLI `--string` | Parâmetro CLI `--string` | Expressão booleana exata utilizada na coleta |
titulo | `title` | `TI` ou `T1` | Registros sem título são descartados. Chaves {} e quebras de linha são removidas |
autores | `author` ou `editor` | `AU` ou `A1` | Múltiplos autores são unidos por ; (ponto e vírgula). Padrão: N/A. |
ano | `year`,`"PY`, `Y1` ou `DA` " | Extrai os 4 dígitos do ano | Padrão quando ausente: `XXXX` |
veiculo_publicacao| "`journal`, `booktitle`, `publisher` ou `school`" | "`T2`, `JO`, `JF` ou `PB`" | Padrão quando ausente: N/A |
doi_ou_url | `doi` (prioritário) ou `url` | "`DO` (prioritário), `UR` ou `L1`" | DOIs são normalizados para o formato canônico `[https://doi.org/10.xxxx/](https://doi.org/10.xxxx/)....` Padrão: N/A.


## 3. Parâmetros de Linha de Comando (CLI)

| Argumento | Obrigatório | Tipo / Formato | Descrição
| --- | :---: | --- | --- |
`--arquivo` | Sim | Caminho (`.bib` ou `.ris`) | Caminho relativo ou absoluto do arquivo exportado pela base de dados.
`--base` | Sim | Texto | Nome padronizado da base ou repositório (ex.: "Portal de Periódicos CAPES", "SciELO", "Scopus").
`--string` | Sim | Texto | String booleana exata utilizada na consulta para fins de reprodutibilidade PRISMA.
`--permitir-duplicatas` | Não | Flag booleana | Quando omitida, o script bloqueia a inserção de obras cujo título normalizado (sem acentos, pontuação ou caixa alta) já exista em 01_identificacao_bruta.csv. Use esta flag apenas se desejar registrar ocorrências redundantes entre bases antes da etapa formal de deduplicação."


## 4. Exemplos de Uso

Importação de arquivo `.ris` (Portal CAPES, Web of Science, Zotero)

```
python scripts/utilitarios/importar_bibliografia.py \
  --arquivo dados/importacao_pendente/capes_2026.ris \
  --base "Portal de Periódicos CAPES" \
  --string '("racismo algorítmico" OR "viés algorítmico") AND ("educação profissional" OR "ensino técnico")'
```

Importação de arquivo .bib (Google Scholar, Scopus, SciELO, ACM, IEEE)

```
python scripts/utilitarios/importar_bibliografia.py \
  --arquivo dados/importacao_pendente/scielo_busca.bib \
  --base "SciELO" \
  --string '("inteligência artificial" AND "racismo")'
```

Importação mantendo duplicatas inter-bases para contagem bruta PRISMA

```
python scripts/utilitarios/importar_bibliografia.py \
  --arquivo dados/importacao_pendente/scopus_export.bib \
  --base "Scopus" \
  --string '("algorithmic racism" AND "vocational education")' \
  --permitir-duplicatas
```

## 5. Comportamento e Integração com o Pipeline

**1. Modo Cumulativo (*Append-Only*):** Se `dados/01_identificacao_bruta.csv` já existir, os novos registros são anexados ao final sem modificar nem reordenar os `id_ref` anteriores. Se o arquivo não existir, ele é criado automaticamente com o cabeçalho padrão.

**2. Deduplicação Preventiva na Entrada:** Por padrão, títulos idênticos após normalização Unicode (NFKD) e remoção de caracteres não alfanuméricos são ignorados tanto dentro do próprio lote importado quanto em relação aos registros já cadastrados.

**3. Encadeamento com a Automação:** Após a importação, basta executar o pipeline principal (localmente ou via `push` no GitHub Actions) para que os novos registros passem pela normalização (`normalizar_csv.py`), verificação de links, enriquecimento via APIs, extração de resumos e inicialização automática com `status_triagem = Pendente` em `dados/02_triagem_decisao.csv`.
