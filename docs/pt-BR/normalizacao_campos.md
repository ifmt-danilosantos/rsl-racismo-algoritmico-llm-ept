# Documentação Técnica: `normalizacao_campos.py`

## 1. Visão Geral e Papel na Arquitetura

O módulo `scripts/normalizacao_campos.py` é a biblioteca compartilhada de **higienização, reparo de codificação e canonicalização de metadados** do pipeline RSL/PRISMA.

Ele centraliza as regras de limpeza atômica em nível de célula para garantir que todos os scripts da cadeia (`normalizar_csv.py`, `deduplicar_identificacao.py`, `enriquecer_metadados.py`, `extrair_resumos_palavras_chave.py` e `sincronizar_metadados_derivados.py`) produzam valores compatíveis com os portões de validação de `validar_dados.py`.

---

## 2. Regras de Negócio e Lógica de Transformação

### 2.1. Reparo Seguro de *Mojibake* (`reparar_mojibake`)

* **Problema de Negócio:** Exportações de bases bibliográficas (como Google Scholar, Portal de Periódicos CAPES e arquivos BibTeX/RIS convertidos) frequentemente sofrem dupla interpretação de codificação (bytes `UTF-8` decodificados incorretamente como `Latin-1` ou `Windows-1252`), gerando sequências como `EducaÃ§Ã£o` ou `â€œalgoritmoâ€`. Isso degrada o cálculo de similaridade na deduplicação e aciona alertas no `validar_dados.py`.
* **Regra Implementada:**
  1. Inspeciona a string com a expressão regular `PADRAO_MOJIBAKE` (`(?:Ã[§£¡©ª­³´º¼]|â€[œ”™–—])`).
  2. Caso detecte o padrão, tenta reverter a codificação via `texto.encode("latin-1").decode("utf-8")`.
  3. **Trava de Segurança:** A substituição só é aceita se a decodificação ocorrer sem exceções (`UnicodeEncodeError` / `UnicodeDecodeError`) e não introduzir o caractere de substituição Unicode (`\ufffd`). Caso contrário, o texto original é preservado intacto.

### 2.2. Higienização Textual Bibliográfica (`limpar_texto_bibliografico`)

* **Problema de Negócio:** APIs acadêmicas (Crossref, OpenAlex, SciELO) retornam títulos e resumos embutidos em marcações XML/HTML (`<jats:p>`, `<i>`, `<sub>`) e entidades HTML (`&amp;`, `&quot;`), além de quebras de linha internas que comprometem a leitura tabular de arquivos CSV e strings sentinelas nulas.
* **Pipeline de Limpeza (Ordem Determinística):**
  1. **Reparo de Codificação:** Executa `reparar_mojibake(texto)`.
  2. **Decodificação de Entidades:** Converte entidades HTML para caracteres Unicode reais via `html.unescape()`.
  3. **Remoção de Marcações:** Remove qualquer tag HTML ou JATS (`<[^>]+>`) substituindo-a por espaço simples para evitar aglutinação de palavras (ex.: `palavra1</p><p>palavra2` $\rightarrow$ `palavra1 palavra2`).
  4. **Colapso de Espaços:** Substitui quebras de linha e tabulações (`[\r\n\t]+`) e múltiplos espaços consecutivos (`\s+`) por um único espaço, aplicando `.strip()`.
  5. **Filtro de Sentinelas Nulas:** Se o resultado em caixa alta corresponder a `{"N/A", "NAN", "NONE", "NULL", "UNDEFINED"}`, retorna string vazia (`""`) para padronizar a representação de dado ausente.

### 2.3. Extração e Canonicalização de DOI (`extrair_doi_puro` e `normalizar_doi_ou_url`)

* **Problema de Negócio:** Um mesmo artigo pode ser coletado com o DOI em formatos heterogêneos (`10.1590/S0102...`, `doi:10.1590/s0102...`, `http://dx.doi.org/10.1590/...` ou envolto em parênteses/pontuação no texto). Sem canonicalização, a deduplicação exata por DOI falha e `validar_dados.py` reporta aviso de formato não canônico.
* **Regras Implementadas:**
  * **`extrair_doi_puro(valor)`:**
    1. Aplica `limpar_texto_bibliografico(valor)`.
    2. Localiza o padrão oficial de DOI (`10\.\d{4,9}/[-._;()/:A-Za-z0-9]+`).
    3. Remove pontuação terminal residual (`.`, `,`, `;`) e converte todo o identificador para **letras minúsculas** (`.lower()`), garantindo invariância de caixa entre provedores como Springer, Zenodo e SciELO.
    4. **Balanceamento de Parênteses:** Remove parênteses finais sobrando (`while doi_puro.endswith(")") and doi_puro.count(")") > doi_puro.count("(")`) sem mutilar DOIs válidos que contêm parênteses pareados em sua estrutura (como alguns DOIs da Elsevier ou Wiley).
  * **`normalizar_doi_ou_url(valor)`:**
    1. Tenta extrair o DOI puro via `extrair_doi_puro()`.
    2. Se encontrado, retorna estritamente no formato canônico `https://doi.org/{doi_puro}`.
    3. Caso o campo contenha uma URL comum sem DOI (ex.: link direto de repositório institucional ou Google Scholar), preserva a URL higienizada.

### 2.4. Padronização de Ano de Publicação (`normalizar_ano`)

* **Problema de Negócio:** Exportações bibliográficas frequentemente trazem o ano como número decimal (`2023.0`) ou acompanhado de texto descritivo (`Publicado em 2023`), violando a expressão regular exigida por `validar_dados.py` (`^([0-9]{4}|XXXX)$`).
* **Regra Implementada:**
  1. Higieniza o valor de entrada.
  2. Preserva o marcador protocolar `XXXX` (utilizado quando o documento não possui data identificável na fonte).
  3. Extrai o primeiro ano válido de 4 dígitos no intervalo `1900–2099` (`\b(19\d{2}|20\d{2})\b`). Caso nenhum ano válido seja encontrado, retorna `""`.

---

## 3. Resumo da API do Módulo

| Função | Entrada | Saída Esperada | Uso Principal no Pipeline |
| :--- | :--- | :--- | :--- |
| `reparar_mojibake(texto)` | `str` | `str` corrigida ou original | Correção silenciosa de encoding UTF-8/Latin-1 |
| `limpar_texto_bibliografico(texto)` | `str` | `str` limpa ou `""` | Sanitização de `titulo`, `autores`, `veiculo_publicacao`, `resumo` |
| `extrair_doi_puro(valor)` | `str` | `10.xxxx/...` (minúsculo) ou `""` | Chave de deduplicação exata (`deduplicar_identificacao.py`) e consulta Crossref |
| `normalizar_doi_ou_url(valor)` | `str` | `https://doi.org/10.xxxx/...` ou URL | Padronização da coluna `doi_ou_url` para auditoria FAIR |
| `normalizar_ano(valor)` | `str` | `YYYY`, `XXXX` ou `""` | Conformidade da coluna `ano` com o esquema `datapackage.json` |