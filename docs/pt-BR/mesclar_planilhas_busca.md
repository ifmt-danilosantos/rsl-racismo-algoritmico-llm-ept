# Utilitário de Mesclagem de Planilhas de Busca (`mesclar_planilhas_busca.md`)

**Localização:** `scripts/utilitarios/mesclar_planilhas_busca.py`  
**Destino dos Dados:** `dados/01_identificacao_bruta.csv`

## 1. Finalidade

O script `mesclar_planilhas_busca.py` consolida planilhas tabulares (`.csv`, `.xlsx` ou `.xls`) exportadas de repositórios digitais e ferramentas de busca — como **BDTD**, **Oasisbr**, **Google Scholar** (via *Publish or Perish*), **Scopus** ou **Web of Science** — diretamente para o esquema padronizado de `dados/01_identificacao_bruta.csv`.

Ele resolve o problema de cabeçalhos heterogêneos entre plataformas, detectando automaticamente colunas equivalentes em português e inglês (com suporte a mapeamento explícito via CLI), continuando a numeração `REFxxx` e evitando a importação repetida de títulos já cadastrados.

---

## 2. Mapeamento Automático de Colunas

O script normaliza os nomes das colunas da planilha de entrada (removendo acentos, espaços e pontuação) e associa automaticamente os seguintes sinônimos:

| Coluna Destino (`01_identificacao_bruta.csv`) | Sinônimos Reconhecidos Automaticamente | Regra de Fallback / Padronização |
| :--- | :--- | :--- |
| `id_ref` | Gerado automaticamente | Continua a sequência a partir do maior `REFxxx` existente. |
| `base_busca` | Parâmetro CLI `--base` | Nome exato informado na linha de comando. |
| `string_busca` | Parâmetro CLI `--string` | Expressão booleana exata utilizada na busca. |
| `titulo` | `titulo`, `title`, `documenttitle`, `articletitle`, `ti`, `obra`, `nome` | Obrigatório. Linhas sem título são descartadas. |
| `autores` | `autores`, `autor`, `authors`, `author`, `au`, `creators`, `criadores` | Padrão quando ausente: `N/A`. |
| `ano` | `ano`, `year`, `publicationyear`, `py`, `data`, `date`, `anopublicacao` | Extrai os 4 dígitos do ano. Padrão quando ausente: `XXXX`. |
| `veiculo_publicacao` | `veiculopublicacao`, `veiculo`, `source`, `sourcetitle`, `journal`, `periodico`, `revista`, `evento`, `booktitle`, `publisher`, `instituicao`, `programa` | Padrão quando ausente: `N/A`. |
| `doi_ou_url` | `doi`, `do`, `digitalobjectidentifier` (prioritário) + `url`, `articleurl`, `link`, `uri`, `endereco`, `sourceurl`, `fulltexturl` | Prioriza o DOI e converte para `https://doi.org/10.xxxx/...`. Padrão: `N/A`. |

---

## 3. Parâmetros de Linha de Comando (CLI)

| Argumento | Obrigatório | Descrição |
| :--- | :---: | :--- |
| `--arquivo` | Sim | Caminho para a planilha de entrada (`.csv`, `.xlsx` ou `.xls`). |
| `--base` | Sim | Nome padronizado da base ou repositório (ex.: `"BDTD"`, `"Google Scholar"`). |
| `--string` | Sim | String booleana exata utilizada na consulta. |
| `--col-titulo` | Não | Sobrescreve a detecção automática informando o nome exato da coluna de título. |
| `--col-autores` | Não | Informa o nome exato da coluna de autores. |
| `--col-ano` | Não | Informa o nome exato da coluna de ano. |
| `--col-veiculo` | Não | Informa o nome exato da coluna de periódico/instituição/fonte. |
| `--col-doi` | Não | Informa o nome exato da coluna de DOI. |
| `--col-url` | Não | Informa o nome exato da coluna de URL. |
| `--permitir-duplicatas` | Não | Permite anexar registros mesmo que o título normalizado já exista em `01_identificacao_bruta.csv`. |

---

## 4. Exemplos de Uso

### Mesclar exportação CSV do Publish or Perish (Google Scholar)
```bash
python scripts/utilitarios/mesclar_planilhas_busca.py \
  --arquivo dados/importacao_pendente/scholar_pop.csv \
  --base "Google Scholar" \
  --string '"racismo algorítmico" "educação profissional"'
```

### Mesclar planilha Excel da BDTD especificando colunas personalizadas
```
python scripts/utilitarios/mesclar_planilhas_busca.py \
  --arquivo dados/importacao_pendente/bdtd_resultados.xlsx \
  --base "BDTD" \
  --string '("inteligência artificial" AND "racismo")' \
  --col-veiculo "Instituição de Defesa" \
  --col-url "Endereço Eletrônico"
```

## 5. Dependências e Integração
Para arquivos `.csv`, utiliza apenas pandas (com detecção automática de separador , ou ; e *encoding UTF-8*/*Latin-1*).

Para arquivos `.xlsx` ou `.xls`, requer o pacote openpyxl instalado no ambiente Python.

Após a mesclagem, execute o pipeline principal para normalizar os dados, enriquecer metadados ausentes e criar os registros pendentes em `dados/02_triagem_decisao.csv`.
