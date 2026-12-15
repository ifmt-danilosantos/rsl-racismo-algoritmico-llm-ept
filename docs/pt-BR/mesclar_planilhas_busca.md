# Utilitário de Mesclagem de Planilhas de Busca (`mesclar_planilhas_busca.py`)

**Localização:** `scripts/utilitarios/mesclar_planilhas_busca.py`

**Destino dos Dados:** `dados/01_identificacao_bruta.csv`

## 1. Finalidade

O script `mesclar_planilhas_busca.py` consolida planilhas tabulares (`.csv`, `.xlsx` ou `.xls`) exportadas de repositórios digitais e ferramentas de busca — como **BDTD**, **Oasisbr**, **Google Scholar** (via *Publish or Perish*), **Scopus** ou **Web of Science** — diretamente para a tabela primária de identificação bruta (`dados/01_identificacao_bruta.csv`) no fluxo **PRISMA 2020** do projeto `rsl-racismo-algoritmico-llm-ept`.

Ele resolve a heterogeneidade de cabeçalhos entre plataformas por meio da normalização e correspondência de sinônimos em português e inglês (com suporte a sobrescrita manual via CLI), padroniza identificadores DOI/URL, preserva a sequência incremental `REFxxx` e evita a anexação repetida de títulos já existentes.

## 2. Pré-requisitos e Dependências

* **Versão do Python:** Python 3.x (com tipagem de `pathlib.Path`, `re`, `typing.Any` e `unicodedata`).

* **Bibliotecas externas e padrão:**

  * Biblioteca externa obrigatória: `pandas` (`pandas as pd`).

  * Dependência condicional para planilhas Excel (`.xlsx` e `.xls`): `openpyxl` (utilizado por `pd.read_excel`).

  * Bibliotecas padrão do Python: `argparse`, `pathlib` (`Path`), `re`, `typing` (`Any`) e `unicodedata`.

* **Variáveis de ambiente / Configurações:** Não exige variáveis de ambiente; grava por padrão em `DIRETORIO_RAIZ / "dados" / "01_identificacao_bruta.csv"`, onde `DIRETORIO_RAIZ` é `Path(__file__).resolve().parents[2]`.

## 3. Formatos Suportados e Mapeamento de Colunas

O script lê arquivos `.csv` (testando sequencialmente as codificações `utf-8-sig`, `utf-8`, `latin-1` e `cp1252` com detecção automática de separador via `sep=None` e `engine="python"`) e planilhas `.xlsx`/`.xls` via `ler_planilha_robusta`.

`mapear_colunas` normaliza os cabeçalhos via `normalizar_chave_coluna` (minúsculas, decomposição Unicode NFKD sem acentos e remoção de caracteres não alfanuméricos) e aplica primeiro as sobrescritas explícitas da CLI antes de consultar `SINONIMOS_COLUNAS`:

| Coluna Destino (`01_identificacao_bruta.csv`) | Sinônimos Reconhecidos Automaticamente | Regra de Fallback / Padronização | 
| ----- | ----- | ----- | 
| `id_ref` | Gerado automaticamente | Sequencial `REFxxx` a partir do maior inteiro encontrado em `id_ref` (inicia em `REF001`). | 
| `base_busca` | `--base` | Texto informado via CLI com `.strip()`. | 
| `string_busca` | `--string` | Expressão booleana informada via CLI com `.strip()`. | 
| `titulo` | `titulo`, `title`, `documenttitle`, `articletitle`, `ti`, `obra`, `nome` | Obrigatório; linhas sem título após `limpar_texto` são descartadas e contabilizadas. | 
| `autores` | `autores`, `autor`, `authors`, `author`, `au`, `creators`, `criadores` | Higienizado em linha única via `limpar_texto`; quando vazio, assume `"N/A"`. | 
| `ano` | `ano`, `year`, `publicationyear`, `py`, `data`, `date`, `anopublicacao` | Extrai os 4 primeiros dígitos encontrados (`\d{4}`); quando ausente, assume `"XXXX"`. | 
| `veiculo_publicacao` | `veiculopublicacao`, `veiculo`, `source`, `sourcetitle`, `journal`, `periodico`, `revista`, `evento`, `booktitle`, `publisher`, `instituicao`, `programa` | Higienizado via `limpar_texto`; quando vazio, assume `"N/A"`. | 
| `doi_ou_url` | `doi`, `do`, `digitalobjectidentifier` (prioritário) + `url`, `articleurl`, `link`, `uri`, `endereco`, `sourceurl`, `fulltexturl` | `padronizar_doi_url` converte DOIs válidos (`10.xxxx/...` ou `doi:...`) para `https://doi.org/...`, normaliza `dx.doi.org` ou mantém URL `http(s)`; padrão: `"N/A"`. | 

## 4. Regras de Processamento e Funcionamento

1. **Validação de entrada e leitura (`main` e `ler_planilha_robusta`):** Verifica a existência do arquivo informado em `--arquivo` (lançando `FileNotFoundError` se ausente) e carrega os dados como `str` com valores nulos convertidos em `""`.

2. **Resolução e validação do mapeamento (`mapear_colunas`):** Valida se colunas passadas via `--col-*` existem no DataFrame de origem (lançando `ValueError` caso contrário) e exige a presença da coluna `titulo` mapeada (lançando `ValueError` se não encontrada).

3. **Deduplicação por título normalizado:** Extrai a chave alfanumérica normalizada (`normalizar_chave_dedup`) dos títulos já presentes em `dados/01_identificacao_bruta.csv` (se existente) e, salvo quando `--permitir-duplicatas` estiver ativo, ignora linhas cuja chave já conste na base ou já tenha sido adicionada no lote atual.

4. **Persistência cumulativa:** Quando há novos registros válidos, concatena-os ao DataFrame atual e grava `dados/01_identificacao_bruta.csv` com `index=False` e `encoding="utf-8"`.

## 5. Parâmetros de Linha de Comando (CLI)

| Argumento | Obrigatório | Tipo / Formato | Descrição | 
| ----- | ----- | ----- | ----- | 
| `--arquivo` | Sim | Caminho (`.csv`, `.xlsx` ou `.xls`) | Caminho da planilha exportada pela base ou ferramenta de busca. | 
| `--base` | Sim | Texto | Nome padronizado da base ou repositório (ex.: `"BDTD"`, `"Google Scholar"`). | 
| `--string` | Sim | Texto | String booleana exata utilizada na consulta. | 
| `--col-titulo` | Não | Texto | Sobrescreve a detecção automática informando o nome exato da coluna de título. | 
| `--col-autores` | Não | Texto | Informa o nome exato da coluna de autores. | 
| `--col-ano` | Não | Texto | Informa o nome exato da coluna de ano. | 
| `--col-veiculo` | Não | Texto | Informa o nome exato da coluna de veículo, periódico, instituição ou fonte. | 
| `--col-doi` | Não | Texto | Informa o nome exato da coluna de DOI. | 
| `--col-url` | Não | Texto | Informa o nome exato da coluna de URL. | 
| `--permitir-duplicatas` | Não | Flag booleana | Permite anexar registros mesmo que o título normalizado já exista em `01_identificacao_bruta.csv`. | 

## 6. Exemplos de Uso

### Mesclar exportação CSV do Publish or Perish (Google Scholar)

```
python scripts/utilitarios/mesclar_planilhas_busca.py \
  --arquivo dados/importacao_pendente/scholar_pop.csv \
  --base "Google Scholar" \
  --string '"racismo algorítmico" "educação profissional"'

```

### Mesclar planilha Excel especificando colunas personalizadas e permitindo duplicatas

```
python scripts/utilitarios/mesclar_planilhas_busca.py \
  --arquivo dados/importacao_pendente/bdtd_resultados.xlsx \
  --base "BDTD" \
  --string '("inteligência artificial" AND "racismo")' \
  --col-veiculo "Instituição de Defesa" \
  --col-url "Endereço Eletrônico" \
  --permitir-duplicatas

```

## 7. Estrutura do Código e Principais Funções

* **Constantes:** `DIRETORIO_RAIZ`, `ARQUIVO_SAIDA`, `COLUNAS_01` e `SINONIMOS_COLUNAS`.

* **`normalizar_chave_coluna(nome: str) -> str`:** Normaliza cabeçalhos para correspondência insensível a acentos, caixa e pontuação.

* **`limpar_texto(valor: Any) -> str`:** Trata `NaN`/nulos e colapsa quebras de linha, tabulações e espaços múltiplos em linha única.

* **`normalizar_chave_dedup(titulo: str) -> str`:** Gera chave alfanumérica normalizada do título para verificação de duplicidade.

* **`padronizar_doi_url(doi: str, url: str) -> str`:** Prioriza DOI (`https://doi.org/...`) sobre URL HTTP/HTTPS ou retorna `"N/A"`.

* **`ler_planilha_robusta(caminho: Path) -> pd.DataFrame`:** Lê planilhas Excel (`.xlsx`/`.xls`) ou CSV com detecção de separador e codificação.

* **`mapear_colunas(df: pd.DataFrame, overrides: dict[str, str]) -> dict[str, str]`:** Resolve o mapeamento manual ou automático das colunas e valida a presença de `titulo`.

* **`obter_proximo_indice(df: pd.DataFrame) -> int` e `main() -> None`:** Calculam a próxima sequência `REFxxx` e orquestram a CLI, deduplicação e gravação do CSV.

## 8. Comportamento, Integração com o Pipeline e Observabilidade

* **Modo cumulativo (*append-only*):** Preserva os registros e identificadores `REFxxx` já presentes em `dados/01_identificacao_bruta.csv`, anexando apenas as novas linhas ao final.

* **Integração com o pipeline e orquestradores:** Alimenta a etapa inicial da Família 01 (`normalizar_csv.py`, `deduplicar_identificacao.py` / `deduplicar_corpus.py`, `enriquecer_metadados.py`, `extrair_resumos_palavras_chave.py`, `auditar_falsos_positivos.py`, `verificar_links.py`, `analisar_identificacao.py` e `validar_dados.py`, orquestrados por `exec/executar_pipeline_01.py`, `exec/executar_pipeline.py.py` e `executar_pipeline.py`) e os utilitários complementares em `utilitarios/` (`buscar_apis_abertas.py`, `importar_bibliografia.py` e `gerar_relatorio_busca.py`).

* **Logs, erros e saída no console:** Imprime no stdout o resumo com nome da planilha, base, mapeamento detectado, total de novos registros anexados e contagens de linhas ignoradas por duplicidade ou ausência de título; levanta `FileNotFoundError` ou `ValueError` em entradas ou mapeamentos inválidos.

## 9. Histórico de Alterações

| Versão | Data | Autor | Descrição | 
| ----- | ----- | ----- | ----- | 
| `0.1` | — | — | Documentação inicial do utilitário `mesclar_planilhas_busca.py`. | 
| `0.2` | `2026-12-14` | Assistente | Atualização técnica alinhada ao código-fonte, ao contexto em `CONTEXTO.local_17.md` e à documentação anterior. | 
