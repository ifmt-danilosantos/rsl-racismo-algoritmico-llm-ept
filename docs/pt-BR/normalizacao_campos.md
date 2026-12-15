# Documentação Técnica: `normalizacao_campos.py`

**Localização no Repositório:** `scripts/base/normalizacao_campos.py`

**Pacote:** `base` (`scripts/base/__init__.py`)

## 1. Finalidade

O módulo `scripts/base/normalizacao_campos.py` reúne rotinas puras de **limpeza textual, reparo de codificação (*mojibake*) e canonicalização de metadados bibliográficos** (títulos, resumos, palavras-chave, identificadores DOI, URLs e anos de publicação) utilizados nas etapas de ingestão, enriquecimento, deduplicação, análise e validação do pipeline da Revisão Sistemática da Literatura (**PRISMA 2020**) no projeto `rsl-racismo-algoritmico-llm-ept`.

Ele centraliza a sanitização atômica em nível de célula para que os módulos do pipeline produzam dados consistentes e aderentes às restrições do `datapackage.json` e às verificações de `validar_dados.py`.

## 2. Pré-requisitos e Dependências

* **Versão do Python:** Python 3.x (com tipagem `from __future__ import annotations`, `re` e `typing.Any`).

* **Bibliotecas padrão e externas:** Utiliza exclusivamente bibliotecas padrão do Python (`html`, `re` e `typing.Any`); não possui dependências externas de terceiros.

* **Constantes de nível de módulo:**
  * `PADRAO_MOJIBAKE`: expressão regular `re.compile(r"(?:Ã[§£¡©ª\xad³´º¼]|â€[œ”™–—])")` para detecção rápida de caracteres corrompidos por dupla codificação.
  * `PADRAO_DOI_CRU`: expressão regular `re.compile(r"(10\.\d{4,9}/[-._;()/:A-Za-z0-9]+)", flags=re.IGNORECASE)` para localizar identificadores DOI.
  * `PADRAO_CONTROLE_ASCII`: expressão regular `re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")` para remover caracteres de controle ASCII não imprimíveis.
  * `SENTINELAS_NULAS`: `frozenset[str]` com `{"N/A", "NAN", "NONE", "NULL", "UNDEFINED", "<NA>", "NAT"}` para identificação de marcadores nulos em caixa alta.

## 3. Regras de Processamento e Normalização

### 3.1. Reparo de *Mojibake* (`reparar_mojibake`)

* **Comportamento:** Quando `texto` não é vazio e corresponde a `PADRAO_MOJIBAKE`, tenta reverter codificação UTF-8 interpretada incorretamente primeiro via `texto.encode("latin-1").decode("utf-8")` e, se ocorrer `UnicodeEncodeError` ou `UnicodeDecodeError`, tenta `texto.encode("cp1252").decode("utf-8")`.
* **Fallback:** Retorna o texto reparado quando não vazio, ou preserva `texto` original caso não haja correspondência ou ambas as tentativas falhem.

### 3.2. Higienização Textual Bibliográfica (`limpar_texto_bibliografico`)

* **Comportamento:** Trata `None` como `""` e converte `str(texto).strip()` para `""` se vazio ou presente em `SENTINELAS_NULAS` (em `.upper()`). Em seguida, aplica em sequência:
  1. `reparar_mojibake(s)`
  2. `html.unescape(s)`
  3. Substituição de tags `<[^>]+>` por espaço simples (`" "`)
  4. Remoção de caracteres de controle via `PADRAO_CONTROLE_ASCII.sub(" ", s)`
  5. Substituição de `[\r\n\t]+` e `\s+` por espaço simples com `.strip()` final.

### 3.3. Reconstrução de Resumo do OpenAlex (`reconstruir_abstract_openalex`)

* **Comportamento:** Recebe `inverted_index` (`dict[str, list[int]] | None`), valida se é um `dict` não vazio, achata os pares `(posicao, palavra)` para elementos cuja lista de posições é `list`, ordena por `posicao` e retorna `limpar_texto_bibliografico(" ".join(p[1] for p in palavras_pos))` (ou `""` se inválido/vazio).

### 3.4. Extração e Normalização de DOI / URL (`extrair_doi_puro` e `normalizar_doi_ou_url`)

* **`extrair_doi_puro(valor)`:** Rejeita `None`, strings vazias ou em `SENTINELAS_NULAS` (em `.upper()`), busca `PADRAO_DOI_CRU` em `s`, remove pontuação final `.,;)]}` e retorna o DOI em letras minúsculas (`""` se não encontrado).
* **`normalizar_doi_ou_url(valor)`:** Rejeita `None`, strings vazias ou em `SENTINELAS_NULAS` (em `.upper()`). Se `extrair_doi_puro(s)` retornar um `doi` e o texto em minúsculas contiver `"doi.org"`, começar com `"10."` ou contiver `"doi:"`, retorna `f"https://doi.org/{doi}"`; caso contrário, retorna `s` aparado.

### 3.5. Normalização de Ano (`normalizar_ano`)

* **Comportamento:** Retorna `"XXXX"` se `valor` for `None`, vazio ou estiver em `SENTINELAS_NULAS` (em `.upper()`). Caso contrário, busca `\b(19\d{2}|20\d{2})\b` em `s` e retorna o grupo capturado (`YYYY`), ou `"XXXX"` quando nenhum ano de quatro dígitos nesse intervalo é encontrado.

## 4. Funções e API do Módulo

| Função | Assinatura | Retorno | Descrição |
| :--- | :--- | :--- | :--- |
| `reparar_mojibake` | `(texto: str) -> str` | `str` | Reverte dupla codificação UTF-8 via `latin-1` ou `cp1252` quando há correspondência com `PADRAO_MOJIBAKE`. |
| `limpar_texto_bibliografico` | `(texto: Any) -> str` | `str` | Remove sentinelas nulas, *mojibake*, entidades HTML, tags HTML/JATS, caracteres de controle e espaços redundantes. |
| `reconstruir_abstract_openalex` | `(inverted_index: dict[str, list[int]] \| None) -> str` | `str` | Ordena palavras pelo índice invertido do OpenAlex e higieniza o texto resultante. |
| `extrair_doi_puro` | `(valor: Any) -> str` | `str` | Extrai o DOI em minúsculas sem pontuação final espúria ou retorna `""`. |
| `normalizar_doi_ou_url` | `(valor: Any) -> str` | `str` | Converte DOIs/links `doi.org`/`doi:` para `https://doi.org/<doi>` ou preserva a string aparada. |
| `normalizar_ano` | `(valor: Any) -> str` | `str` | Extrai ano no formato `19xx`/`20xx` ou devolve `"XXXX"`. |

## 5. Integração com o Pipeline e Outros Módulos

* **Camada compartilhada `base/`:** Reexportado por `base/__init__.py` e consumido diretamente por `base/matching_bibliografico.py` (`limpar_texto_bibliografico`).
* **Etapas e módulos do pipeline:** Utilizado em `normalizar_csv.py`, `deduplicar_corpus.py`, `deduplicar_identificacao.py`, `enriquecer_metadados.py`, `extrair_resumos_palavras_chave.py`, `auditar_falsos_positivos.py`, `verificar_links.py`, `analisar_identificacao.py` e `validar_dados.py`, sob orquestração de `exec/executar_pipeline_01.py`, `exec/executar_pipeline.py.py` e `executar_pipeline.py`.

## 6. Histórico de Alterações

| Versão | Data | Autor | Descrição |
| :--- | :--- | :--- | :--- |
| `0.1` | — | — | Documentação inicial do módulo `normalizacao_campos.py`. |
| `0.2` | `2026-12-14` | Assistente | Revisão técnica alinhada ao código-fonte enviado e ao contexto em `CONTEXTO.local_18.md`. |