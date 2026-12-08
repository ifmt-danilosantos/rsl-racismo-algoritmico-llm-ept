# Documentação Técnica: `extrair_resumos_palavras_chave.py`

## 1. Visão Geral e Papel na Arquitetura

O script `scripts/extrair_resumos_palavras_chave.py` é o **motor de recuperação textual de resumos (`resumo`) e descritores temáticos (`palavras_chave`)** do pipeline RSL/PRISMA.

Ele recebe como entrada prioritária o dataset enriquecido estruturalmente (`01_identificacao_bruta_enriquecido.csv` — `01b`) e materializa a base consolidada `dados/01_identificacao_completa.csv` (`01c`), fornecendo o insumo textual completo necessário para a etapa de triagem por título e resumo (`02_triagem_decisao.csv`).

## 2. Seleção de Entrada, Cache Incremental e Governança

### 2.1. Resolução de Entrada em Cascata

* **Padrão:** Lê `dados/01_identificacao_bruta_enriquecido.csv` (`01b`).

* **Fallbacks Automáticos:** Caso `01b` ainda não tenha sido gerado, recua sequencialmente para `01_identificacao_unica.csv` e `01_identificacao_bruta.csv` (`01a`), ou aceita caminho explícito via `--entrada`.

### 2.2. Reaproveitamento Incremental por Campo

* **Preservação da Coleta Original:** Se o registro já possui `resumo` ou `palavras_chave` trazidos diretamente da exportação da base (ex.: BibTeX/RIS da SciELO ou Scopus), esses valores são higienizados e preservados sem requisições externas.

* **Cache Positivo Local (`01_identificacao_completa.csv`):** Em reexecuções, carrega os resumos e palavras-chave já obtidos anteriormente em `01c`, consultando na rede **apenas** os campos que continuam vazios (`precisa_resumo` ou `precisa_kw`).

* **Blacklist e Cache Negativo:**

  * Respeita `protocolo/blacklist_enriquecimento.json` para pular referências bloqueadas manualmente.

  * Utiliza `CacheNegativo` com assinatura criptográfica (`gerar_assinatura_registro`) sobre `titulo`, `ano`, `doi_ou_url`, `resumo_atual` e `kw_atual`, evitando repetir consultas infrutíferas quando nenhum metadado foi alterado (salvo se `--forcar-reconsulta` for informado). O cache é salvo dentro de um bloco `try ... finally` para garantir persistência mesmo em interrupções (`Ctrl+C`).

## 3. Cascata de Recuperação (APIs e Scraping HTML)

Para cada registro com lacuna em `resumo` e/ou `palavras_chave`, o script executa uma cascata de **3 camadas** em ordem decrescente de confiabilidade estrutural:

### 3.1. Camada 1: Consulta Exata por DOI (OpenAlex e Crossref)

Quando o registro possui DOI válido (extraído via `extrair_doi_puro()` de `normalizacao_campos.py`):

1. **OpenAlex (`api.openalex.org/works/https://doi.org/{doi}`):**

   * Reconstrói o texto corrido do resumo a partir do índice invertido (`abstract_inverted_index`) ordenado por posição (`reconstruir_abstract_openalex`).

   * Extrai `keywords` oficiais da obra; caso ausentes, utiliza os 5 principais `concepts` como *fallback* temático, separados por `; `.

2. **Crossref (`api.crossref.org/works/{doi}`):**

   * Acionada se ainda faltar resumo ou palavras-chave após a OpenAlex.

   * Limpa tags XML/JATS (`<jats:p>`) do campo `abstract` e extrai `subject` como descritores complementares.

### 3.2. Camada 2: Busca por Título na OpenAlex com Trava Anti-Colisão

Caso o registro não possua DOI ou a Camada 1 não tenha preenchido ambos os campos, busca o título na OpenAlex (`per-page=5`) e submete cada candidato à função **`validar_match_bibliografico()`**:

* Bloqueia obras seriadas ou edições anuais divergentes (`extrair_marcadores_seriados`);

* Exige coerência de ano com tolerância máxima de $\pm 1$ ano;

* Exige interseção de pelo menos 1 sobrenome normalizado (`extrair_sobrenomes`) e similaridade $\ge 80\%$ (ou $\ge 92\%$ quando não houver autoria para cruzamento).

### 3.3. Camada 3: Raspagem HTML Leve (`fazer_scraping_metadados`)

Quando o registro possui uma URL HTTP/HTTPS válida (ex.: portais OJS, SciELO, repositórios DSpace) e ainda restam campos vazios:

* **Filtro de Segurança:** Ignora URLs que apontam diretamente para arquivos binários (`.pdf` ou `/download/`) ou respostas cujo `Content-Type` não seja `text/html`.

* **Correção de Charset:** Detecta respostas `ISO-8859-1` mal declaradas e ajusta para `apparent_encoding` antes do *parsing* com `BeautifulSoup`.

* **Extração Prioritária de Metatags Acadêmicas:** Busca primeiro tags padronizadas (`citation_abstract`, `DC.Description`, `DCTERMS.abstract`, `og:description`, `description`) exigindo comprimento mínimo $> 120$ caracteres para descartar slogans genéricos de site.

* **Fallback em Blocos DOM:** Caso as metatags estejam ausentes, inspeciona seletores padrão de repositórios científicos (`section.item.abstract`, `div#articleAbstract div`, `div.simple-item-view-description`), removendo prefixos como `"Resumo:"` ou `"Abstract:"`.

* **Palavras-Chave Web:** Extrai `citation_keywords`, `DC.Subject`, `keywords` ou `section.item.keywords span.value`, separando por `;` ou `,` e eliminando duplicatas preservando a ordem.

## 4. Higienização Unificada e Persistência Atômica

* **Conformidade com `normalizacao_campos.py`:** Todos os textos extraídos (sejam de cache, APIs ou HTML) passam por `limpar_texto_bibliografico()`, garantindo reparo automático de *mojibake*, remoção de entidades HTML/tags JATS, colapso de espaços e conversão de sentinelas nulas (`"N/A"`, `"nan"`, etc.) para `""`.

* **Alinhamento ao Esquema FAIR:** Projeta o DataFrame resultante estritamente na ordem de colunas declarada em `datapackage.json` para `01_identificacao_completa.csv`.

* **Escrita Atômica (`salvar_csv_atomico` / `salvar_texto_atomico`):** Tanto o dataset CSV quanto o relatório Markdown são gravados primeiro em arquivos temporários `.tmp` em `UTF-8` e substituídos via `os.replace()`, prevenindo corrupção em caso de falha de energia ou interrupção de rede.

## 5. Artefato de Auditoria Gerado

Ao término da execução, gera `logs/relatorio_resumos.md` contendo:

* Taxa percentual de cobertura de resumos (`com_resumo / total`);

* Tabela de distribuição quantitativa por origem da recuperação (Preservado da coleta, Cache, OpenAlex DOI, Crossref DOI, OpenAlex Título, Scraping HTML, Blacklist, Cache Negativo e Não encontrado);

* Lista de pendências (`Registros Sem Resumo Recuperado`) cruzada com `status_triagem` (`02_triagem_decisao.csv`) para orientar a busca manual dos resumos faltantes.