# Utilitário de Importação Bibliográfica (`importar_bibliografia.py`)

**Localização:** `scripts/utilitarios/importar_bibliografia.py`

**Destino dos Dados:** `dados/01_identificacao_bruta.csv`

---

## 1. Finalidade

O script `importar_bibliografia.py` automatiza a ingestão de referências bibliográficas exportadas de bases científicas e gerenciadores de referências (`.bib` e `.ris`) para a tabela primária de identificação bruta (`dados/01_identificacao_bruta.csv`) no fluxo **PRISMA 2020** do projeto `rsl-racismo-algoritmico-llm-ept`.

Ele elimina a digitação manual de metadados, detecta automaticamente codificações legadas, padroniza identificadores DOI/URL, mantém a rastreabilidade da estratégia de busca (`base_busca` e `string_busca`), preserva a sequência incremental de identificadores (`REFxxx`) e registra cada execução no histórico de auditoria PRISMA (`logs/historico_buscas_prisma.json`).

---

## 2. Pré-requisitos e Dependências

* **Versão do Python:** Python 3.x (com tipagem de `datetime`, `pathlib.Path`, `typing.Any` e `unicodedata`).
* **Bibliotecas externas e padrão:**
  * Biblioteca externa: `pandas` (`pandas as pd`).
  * Bibliotecas padrão do Python: `argparse`, `datetime` (`datetime`, `timezone`), `json`, `pathlib` (`Path`), `re`, `typing` (`Any`) e `unicodedata`.
* **Variáveis de ambiente / Configurações:** Não exige variáveis de ambiente; resolve o destino de saída consultando opcionalmente o recurso `01_identificacao_bruta` em `datapackage.json` (com fallback para `dados/01_identificacao_bruta.csv`).

---

## 3. Formatos Suportados e Mapeamento de Campos

O parser opera em Python puro (sem dependências externas de parsing de `.bib`/`.ris`) e testa sequencialmente as codificações `utf-8-sig`, `utf-8`, `latin-1` e `cp1252` por meio de `ler_arquivo_texto`.

| Coluna Destino (`01_identificacao_bruta.csv`) | Origem BibTeX (`.bib`) | Origem RIS (`.ris`) | Regra de Fallback / Padronização |
| :--- | :--- | :--- | :--- |
| `id_ref` | Gerado automaticamente | Gerado automaticamente | Sequencial `REFxxx` a partir do maior número encontrado em `id_ref` existente (inicia em `REF001`). |
| `data_coleta` | Parâmetro em execução | Parâmetro em execução | Timestamp UTC no formato `%Y-%m-%dT%H:%M:%SZ`. |
| `base_busca` | `--base` | `--base` | Texto informado via CLI com `.strip()`. |
| `string_busca` | `--string` | `--string` | Expressão booleana informada via CLI com `.strip()`. |
| `titulo` | `title` | `TI` ou `T1` | Registros sem título são descartados; tags HTML/XML, chaves `{}` e quebras/espaços múltiplos são removidos. |
| `autores` | `author` ou `editor` | `AU` ou `A1` | Separados por `and` (no `.bib`) ou tags repetidas (no `.ris`), unidos por `; `. Padrão: `"N/A"`. |
| `ano` | `year` | `PY`, `Y1` ou `DA` | Extrai os 4 primeiros dígitos encontrados (`\d{4}`). Padrão quando ausente: `"XXXX"`. |
| `veiculo_publicacao` | `journal`, `booktitle`, `school` ou `publisher` | `T2`, `JO`, `JF` ou `PB` | Prioriza o primeiro campo preenchido; quando ausente, assume `"N/A"`. |
| `doi_ou_url` | `doi` (prioritário) ou `url` | `DO` (prioritário), `UR` ou `L1` | Normaliza DOIs válidos (`10.xxxx/...` ou `doi:...`) para `https://doi.org/...` ou mantém URL `http(s)`. Padrão: `"N/A"`. |
| `resumo` | `abstract` | `AB` ou `N2` | Higienizado em linha única via `limpar_texto` (vazio quando ausente). |
| `origem_dados` | Fixo pelo importador | Fixo pelo importador | Definido como `"Arquivo Fonte"`. |

---

## 4. Regras de Processamento e Funcionamento

1. **Validação de entrada e formato (`main`):** Verifica a existência do arquivo informado em `--arquivo` (lançando `FileNotFoundError` caso ausente), decodifica o conteúdo e exige extensão `.bib` ou `.ris` (lançando `ValueError` para outros formatos).
2. **Extração e higienização:** Executa `parse_bibtex` ou `parse_ris`, descartando entradas sem `titulo` e limpando campos textuais e identificadores DOI/URL.
3. **Deduplicação preventiva:** Gera chaves canônicas via `normalizar_chave_dedup` priorizando DOI (`doi:10.xxxx/...`) e, na ausência de DOI válido, o título normalizado sem acentos e sem caracteres não alfanuméricos (`tit:...`). Quando `--permitir-duplicatas` não está ativo, ignora registros cuja chave de DOI ou de título já exista na base atual ou já tenha sido inserida no lote corrente.
4. **Persistência e auditoria:** Quando `--dry-run` não está ativo, anexa os novos registros em `dados/01_identificacao_bruta.csv` (encoding UTF-8) e registra a operação em `logs/historico_buscas_prisma.json` via `registrar_log_prisma`.

---

## 5. Parâmetros de Linha de Comando (CLI)

| Argumento | Obrigatório | Tipo / Formato | Descrição |
| :--- | :---: | :--- | :--- |
| `--arquivo` | Sim | Caminho (`.bib` ou `.ris`) | Caminho relativo ou absoluto do arquivo exportado pela base de dados. |
| `--base` | Sim | Texto | Nome padronizado da base ou repositório (ex.: `"Portal CAPES"`, `"SciELO"`, `"BDTD"`). |
| `--string` | Sim | Texto | String booleana exata utilizada na consulta para fins de reprodutibilidade PRISMA. |
| `--permitir-duplicatas` | Não | Flag booleana | Permite importar registros mesmo quando o DOI ou título normalizado já conste na base bruta. |
| `--dry-run` | Não | Flag booleana | Simula a importação e exibe o resumo no console sem alterar CSV ou histórico JSON. |

---

## 6. Exemplos de Uso

### Importação de arquivo `.ris` (Portal CAPES, Web of Science, Zotero)

```bash
python scripts/utilitarios/importar_bibliografia.py \
  --arquivo dados/importacao_pendente/capes_2026.ris \
  --base "Portal de Periódicos CAPES" \
  --string '("racismo algorítmico" OR "viés algorítmico") AND ("educação profissional" OR "ensino técnico")'
```

### Importação de arquivo `.bib` (Google Scholar, Scopus, SciELO, ACM, IEEE)

```bash
python scripts/utilitarios/importar_bibliografia.py \
  --arquivo dados/importacao_pendente/scielo_busca.bib \
  --base "SciELO" \
  --string '("inteligência artificial" AND "racismo")'
```

### Simulação (`--dry-run`) e importação mantendo duplicatas inter-bases

```bash
python scripts/utilitarios/importar_bibliografia.py \
  --arquivo dados/importacao_pendente/scopus_export.bib \
  --base "Scopus" \
  --string '("algorithmic racism" AND "vocational education")' \
  --permitir-duplicatas \
  --dry-run
```

---

## 7. Estrutura do Código e Principais Funções

* **Constantes:** `DIRETORIO_RAIZ`, `DATAPACKAGE_PATH`, `ARQUIVO_SAIDA_PADRAO`, `LOG_BUSCAS_PATH` e `COLUNAS_01`.
* **`resolver_caminho_saida() -> Path`:** Localiza o caminho do recurso `01_identificacao_bruta` em `datapackage.json` ou retorna `ARQUIVO_SAIDA_PADRAO`.
* **`limpar_texto(texto: str | None) -> str`:** Remove tags HTML/XML, chaves `{}` e normaliza quebras de linha e espaços.
* **`normalizar_chave_dedup(titulo: str, doi_ou_url: str = "") -> str`:** Constrói chave canônica `doi:` ou `tit:` para deduplicação preventiva.
* **`padronizar_doi_url(doi: str, url: str) -> str`:** Padroniza DOIs para `https://doi.org/...` ou preserva URL HTTP/HTTPS válida (ou `"N/A"`).
* **`ler_arquivo_texto(caminho: Path) -> str`:** Decodifica o arquivo testando `utf-8-sig`, `utf-8`, `latin-1` e `cp1252`.
* **`parse_bibtex(conteudo: str) -> list[dict[str, str]]` e `parse_ris(conteudo: str) -> list[dict[str, str]]`:** Extraem e normalizam os campos bibliográficos de entradas `.bib` e `.ris`.
* **`obter_proximo_indice(df: pd.DataFrame) -> int`:** Calcula o próximo inteiro sequencial para composição de `REFxxx`.
* **`registrar_log_prisma(registro: dict[str, Any]) -> None` e `main() -> None`:** Gravadora do histórico JSON e orquestradora CLI da importação.

---

## 8. Comportamento, Integração com o Pipeline e Observabilidade

* **Modo cumulativo (*append-only*):** Preserva registros e identificadores `REFxxx` existentes em `dados/01_identificacao_bruta.csv`, anexando apenas as novas linhas ao final.
* **Integração com o pipeline e orquestradores:** Os novos registros alimentam a etapa de identificação bruta da Família 01 (`normalizar_csv.py`, `deduplicar_identificacao.py` / `deduplicar_corpus.py`, `enriquecer_metadados.py`, `extrair_resumos_palavras_chave.py` e `validar_dados.py`, orquestrados por `exec/executar_pipeline_01.py` e `exec/executar_pipeline.py.py`) e os utilitários complementares em `utilitarios/` (`buscar_apis_abertas.py`, `mesclar_planilhas_busca.py` e `gerar_relatorio_busca.py`).
* **Logs, erros e saída no console:** Imprime o resumo da execução no stdout (com marcador `[DRY-RUN]` quando simulado), anexa o registro estruturado em `logs/historico_buscas_prisma.json` (tolerante a arquivo inexistente ou JSON corrompido) e levanta `FileNotFoundError` ou `ValueError` em entradas inválidas.

---

## 9. Histórico de Alterações

| Versão | Data | Autor | Descrição |
| :--- | :--- | :--- | :--- |
| `0.1` | — | — | Documentação inicial do utilitário `importar_bibliografia.py`. |
| `0.2` | `2026-12-14` | Assistente | Atualização técnica alinhada ao código-fonte, ao contexto em `CONTEXTO.local_16.md` e à documentação anterior. |