# Documentação Técnica — `base/matching_bibliografico.py`

## 1. Visão Geral e Propósito

O módulo `base/matching_bibliografico.py` reúne funções compartilhadas para comparação, normalização e validação de correspondência entre registros bibliográficos na arquitetura modular da Revisão Sistemática da Literatura (**RSL / PRISMA**).

Suas principais funções no pacote `base/` são:

* Higienizar e normalizar strings de títulos, autores, resumos e URLs para comparação determinística, sem acentos, pontuação ou ruídos de formatação.

* Gerar chaves de blocagem por prefixo de título e detectar marcadores de obras seriadas (partes, volumes, edições ou anos) para evitar agrupamentos indevidos.

* Extrair sobrenomes normalizados de listas de autores considerando formatos variados, separadores e sufixos genealógicos (`_SUFIXOS_GENEALOGICOS`).

* Calcular similaridade lexical entre títulos e validar correspondências bibliográficas (`validar_match_bibliografico`) combinando título, ano e autoria.

* Oferecer detecção heurística de idioma predominante e extração de radicais lexicais truncados para análises comparativas e auditoria de coerência textual.

## 2. Normalização, Blocagem e Extração de Atributos

* `_e_nulo(valor: Any) -> bool`: identifica valores nulos (`None` ou `float("nan")`) sem depender de `pandas`.

* `remover_acentos(texto: Any) -> str`: aplica decomposição Unicode `NFKD` e descarta caracteres combinantes de acentuação; retorna `""` quando nulo.

* `normalizar_texto_comparacao(texto: Any) -> str`: sanitiza o texto com `limpar_texto_bibliografico` (de `base/normalizacao_campos.py`), remove acentos, converte para minúsculas, substitui caracteres não alfanuméricos por espaço e colapsa espaços em branco.

* `normalizar_titulo_para_match(texto: Any) -> str`: delega diretamente a `normalizar_texto_comparacao(texto)` para padronização de títulos na comparação e blocagem.

* `chave_prefixo_titulo(titulo: str, tamanho: int = 18) -> str`: normaliza o título, remove artigos iniciais comuns em português, inglês ou espanhol (`a`, `o`, `as`, `os`, `um`, `uma`, `uns`, `umas`, `the`, `an`, `el`, `la`, `los`, `las`, `un`, `una`) e fatia até `tamanho` caracteres.

* `extrair_marcadores_seriados(titulo: str) -> set[str]`: normaliza o título e aplica os regex de `PADROES_MARCADORES_SERIADOS` (`base/constantes.py`), devolvendo o conjunto de trechos normalizados encontrados.

* `extrair_sobrenomes(autores_str: Any) -> set[str]`: divide a string por separadores (`;`, `|`, `and`, `e`), interpreta tanto `Sobrenome, Nome` quanto `Nome Sobrenome`, ignora tokens em `_SUFIXOS_GENEALOGICOS` (`junior`, `jr`, `filho`, `neto`, `sobrinho`, `ii`, `iii`, `iv`) e retorna o conjunto de sobrenomes normalizados com pelo menos 2 caracteres.

* `normalizar_url_canonica(valor: Any) -> str`: converte prefixo `http://` para `https://` (em correspondência `case-insensitive`), mantém `https://` inalterado, remove barras finais `/` e retorna `""` para entradas nulas ou vazias; outras strings sem esquema HTTP(S) têm apenas as barras finais removidas.

## 3. Similaridade, Validação de Match e Análise Lexical

* `calcular_similaridade_titulos(t1: str, t2: str, tamanho_minimo: int = 1) -> float`: normaliza `t1` e `t2`; retorna `0.0` se algum deles tiver tamanho menor que `tamanho_minimo`, `1.0` se forem idênticos após normalização ou `round(SequenceMatcher(None, n1, n2).ratio(), 4)` caso contrário.

* `similaridade_titulos(t1: str, t2: str, tamanho_minimo: int = 1) -> float`: wrapper que delega a `calcular_similaridade_titulos(t1, t2, tamanho_minimo=tamanho_minimo)`.

* `validar_match_bibliografico(...) -> bool`: valida um par candidato exigindo `titulo_api` não vazio, igualdade entre `extrair_marcadores_seriados(titulo_local)` e `extrair_marcadores_seriados(titulo_api)`, diferença de anos de 4 dígitos dentro de `tolerancia_anos` (quando ambos estiverem presentes) e interseção de sobrenomes quando ambas as fontes tiverem autores; usa `limiar_base` quando há interseção de sobrenomes e `max(limiar_base, limiar_sem_autor)` quando falta validação cruzada de autoria, comparando com `sim_titulo`.

* `detectar_idioma_predominante(texto: str) -> str`: extrai tokens alfabéticos de 2+ letras do texto normalizado e retorna `"en"` quando as ocorrências em `STOPWORDS_EN` superam `STOPWORDS_PT_ES`, `"pt"` quando há ocorrências em `STOPWORDS_PT_ES` sem superar `"en"`, `"outro"` quando há tokens sem match nessas listas ou `"desconhecido"` se não houver tokens.

* `extrair_radicais_lexicais(texto: str) -> set[str]`: extrai tokens alfanuméricos de 3+ caracteres do texto normalizado, exclui itens em `STOPWORDS_TRILINGUES` e strings puramente numéricas, e retorna o conjunto dos prefixos de até 5 caracteres (`t[:5]`).

## 4. Integração no Projeto

Com base em `CONTEXTO.local_27.md` e no código do módulo:

* Reexportado por `base/__init__.py` (`calcular_similaridade_titulos`, `detectar_idioma_predominante`, `extrair_marcadores_seriados`, `extrair_radicais_lexicais`, `extrair_sobrenomes`, `normalizar_titulo_para_match`, `normalizar_url_canonica`, `remover_acentos`, `similaridade_titulos`, `validar_match_bibliografico`, `chave_prefixo_titulo` e `_e_nulo`).

* Utilizado por `base/io_datapackage.py` (`remover_acentos`), `deduplicar_corpus.py`, `deduplicar_identificacao.py`, `extrair_resumos_palavras_chave.py`, `normalizar_csv.py`, `verificar_links.py` e `auditar_falsos_positivos.py` (que também importa `detectar_idioma_predominante` sob o alias `_detectar_idioma_base`).