# Documentação Técnica — `test_extrair_resumos_palavras_chave.py`

## 1. Visão Geral e Propósito

O arquivo `test_extrair_resumos_palavras_chave.py` reúne testes unitários e de integração isolada para o módulo `extrair_resumos_palavras_chave.py` (etapa executável do pipeline PRISMA da Família 01 responsável por extrair resumos e palavras-chave faltantes).

Seu papel na arquitetura do projeto é:

* Ajustar `sys.path` para importar utilitários compartilhados de `base` e o módulo `extrair_resumos_palavras_chave` a partir do diretório de `scripts/`.

* Simular o acesso HTTP em memória por meio de `_FakeHttpClient` e respostas HTML mínimas, evitando chamadas reais de rede durante os testes.

* Isolar caminhos, schemas e artefatos em diretórios temporários com a *fixture* `ambiente_isolado` (`datapackage.json`, CSVs de entrada/saída/triagem, blacklist e relatório).

* Validar regras de extração de marcadores seriados, correspondência bibliográfica, reconstrução de resumo do OpenAlex, deduplicação de palavras-chave, *scraping* HTML, recuperação em cascata e fluxos de `executar` (`dry_run`, persistência e arquivo inexistente).

## 2. Helpers, Fixtures e Casos de Teste

* *Helpers* e *fixtures*:

  * `_FakeHttpClient`: cliente HTTP em memória que registra chamadas JSON e requisições brutas, simula respostas por correspondência de URL e permite injetar exceções (`raise_on_json` e `raise_on_req`).

  * `ambiente_isolado`: *fixture* (`@pytest.fixture`) que cria pastas temporárias (`dados`, `logs`, `protocolo`), grava um `datapackage.json` de teste e redireciona atributos e funções de resolução de recursos/esquemas em `extrair_resumos_palavras_chave` via `monkeypatch`.

* Testes implementados:

  * `test_extrair_marcadores_seriados_identifica_parte_e_ano`: verifica se `extrair_marcadores_seriados` identifica `"parte 2"` e `"2024"` no título.

  * `test_validar_match_bibliografico_cenarios_criticos`: testa de forma parametrizada a validação de correspondência bibliográfica (match válido, bloqueio por partes distintas, bloqueio por diferença de anos e bloqueio por ausência de autor).

  * `test_reconstruir_abstract_openalex_casos_e_nulos`: confere `reconstruir_abstract_openalex` para `None`, dicionário vazio e índice invertido ordenado.

  * `test_extrair_keywords_openalex_usa_fallback_de_conceitos_e_dedup_exato`: valida o uso de `concepts` quando `keywords` está vazio e a remoção de duplicatas exatas (`"Algorithmic bias; Fairness"`).

  * `test_consultar_openalex_por_doi_falha_rede_retorna_vazio`: verifica que `consultar_openalex_por_doi` retorna `("", "")` quando ocorre `requests.Timeout`.

  * `test_fazer_scraping_metadados_ignora_pdf_e_tolera_resposta_sem_close`: testa que URLs `.pdf` retornam `("", "")` e que respostas HTML sem método `close` são toleradas na extração de resumo e palavras-chave.

  * `test_extrair_resumo_e_palavras_chave_html_com_seletor_fallback`: confere a extração de resumo e palavras-chave via seletores HTML quando não há *meta tags* válidas.

  * `test_recuperar_metadados_cascata_preenche_resumo_e_keywords`: valida o preenchimento de resumo, palavras-chave e fonte (`"OpenAlex (DOI)"`) em `recuperar_metadados_cascata`.

  * `test_executar_arquivo_inexistente_retorna_erro_bloqueante`: verifica retorno `CodigoRetorno.ERRO_BLOQUEANTE` e um erro registrado quando o CSV de entrada não existe.

  * `test_executar_dry_run_nao_grava_arquivos_e_retorna_alerta_quando_falta_resumo`: testa `executar(..., dry_run=True)` com registro aprovado sem resumo, conferindo `CodigoRetorno.ALERTA_NAO_BLOQUEANTE`, métricas (`1` total, `1` sem resumo, `1` aprovado sem resumo) e ausência de arquivos de saída e relatório.

  * `test_executar_persiste_saida_e_relatorio_quando_todos_tem_resumo`: valida `executar(..., dry_run=False)` quando o registro já possui resumo e palavras-chave, conferindo `CodigoRetorno.SUCESSO`, `0` consultas de rede e criação do CSV consolidado e do relatório Markdown.

## 3. Dependências e Integração no Projeto

Com base no código do arquivo e em `CONTEXTO.local_29.md`:

* **Módulos e pacotes utilizados:** utiliza `json`, `pathlib.Path`, `sys`, `typing.Any`, `unittest.mock.MagicMock`, `bs4.BeautifulSoup`, `pandas`, `pytest` e `requests`, além de `CacheNegativo`, `CodigoRetorno`, `ConfigGlobal`, `limpar_texto_bibliografico`, `obter_esquema_datapackage` e `resolver_recurso_datapackage` de `base`.

* **Alvo sob teste:** exercita `extrair_resumos_palavras_chave.py` (etapa executável do pipeline da Família 01 com `executar` e `main`, que consulta APIs como OpenAlex e CrossRef, faz *scraping* HTML, usa `CacheNegativo` e `ClienteHTTPResiliente` e consolida resumos e palavras-chave).

* **Relação com o pipeline:** não aparece no inventário de `scripts/` do `CONTEXTO.local_29.md` por se tratar de um arquivo de testes isolados da etapa de extração de resumos e palavras-chave.