# Documentação Técnica — `test_verificar_links.py`

## 1. Visão Geral e Propósito

O arquivo `test_verificar_links.py` contém testes unitários e de integração offline para o módulo `verificar_links.py` (que audita a acessibilidade HTTP e a validade de DOIs/URLs na revisão sistemática PRISMA).

Seu papel no conjunto de testes e na arquitetura do projeto é:

* Simular respostas HTTP e exceções de rede de forma determinística via dublês (`_RespostaFake` e `_ClienteHTTPFake`), sem realizar chamadas externas reais.

* Validar a leitura e os limites de configuração de `ParametrosVerificacaoLinks.a_partir_config` a partir de `ConfigGlobal`.

* Cobrir classificações de entrada (`testar_url`), *soft-404* em páginas iniciais OJS, *fallback* `GET` com fechamento seguro de streams, contingência de DOI via Crossref, cenários de `404` e *timeout*, junção e filtragem da tabela de triagem (`carregar_registros_alvo`), estouro de *timeout* global (`executar_verificacao_concorrente`) e execução em modo `dry_run` (`executar`).

## 2. Dublês, Fixtures e Casos de Teste

* Dublês e *fixture*:

  * `_RespostaFake`: *dataclass* com `status_code`, `url` e `closed`, expondo `close()` para simular fechamento de resposta sem depender do atributo `raw`.

  * `_ClienteHTTPFake`: dublê de `ClienteHTTPResiliente` que armazena respostas/exceções para `HEAD` e `GET`, registra chamadas feitas e delega `head(...)` e `requisitar(...)`.

  * `registro_base`: *fixture* (`pytest.fixture`) que fornece um registro bibliográfico padrão (`REF001`, `OpenAlex`, `Aprovado`, título e `doi_ou_url` em `https://doi.org/...`).

* Testes implementados:

  * `test_parametros_a_partir_config_aplica_limites_e_minimo_workers`: verifica `LINKS_TIMEOUT_VERIFICACAO`, `LINKS_TIMEOUT_API_DOI`, `LINKS_TIMEOUT_GLOBAL` e o piso mínimo de `1` worker quando `LINKS_MAX_WORKERS` é `0`.

  * `test_testar_url_entradas_vazias_ou_invalidas_retorna_classificacao`: testa parametrização com `""`, `"N/A"`, `"nan"` e `"ftp://..."` sem disparar chamadas `HEAD`.

  * `test_testar_url_resposta_200_retorna_ok`: valida retorno `"OK"` e `"200"` para resposta HTTP `200` na mesma URL.

  * `test_testar_url_redirecionamento_home_ojs_retorna_alerta_soft_404`: valida detecção de *soft-404* quando há redirecionamento de artigo OJS para a *home* do periódico.

  * `test_testar_url_fallback_get_fecha_resposta_fake_sem_erro`: valida *fallback* para `GET` com `stream=True` após `403` no `HEAD` e verifica `resp_get.closed is True`.

  * `test_testar_url_404_com_doi_valido_na_crossref_retorna_ok_contingencia`: valida a consulta de contingência na API da Crossref (`https://api.crossref.org/works/...`) quando a página retorna `404`.

  * `test_testar_url_404_sem_doi_valido_retorna_quebrado`: verifica classificação `"QUEBRADO (404 Not Found)"` quando não há confirmação via API de DOI.

  * `test_testar_url_timeout_sem_doi_retorna_timeout`: verifica classificação `"TIMEOUT (demorou demais para responder)"` após `requests.exceptions.Timeout`.

  * `test_carregar_registros_alvo_mescla_triagem_e_filtra_aprovados`: testa leitura de `01_identificacao_unica.csv` e `02_triagem_decisao.csv` em `tmp_path` com `apenas_aprovados=True`.

  * `test_executar_verificacao_concorrente_timeout_global_marca_pendentes`: usa `monkeypatch` em `testar_url` e `as_completed` para simular `FuturesTimeoutError` e verificar a marcação dos registros pendentes.

  * `test_executar_dry_run_nao_grava_relatorio_e_retorna_metricas`: executa `verificar_links.executar(..., dry_run=True)` com arquivos temporários e confere métricas, código `ALERTA_NAO_BLOQUEANTE` e ausência do arquivo de relatório.

## 3. Dependências e Integração no Projeto

Com base no código do arquivo e em `CONTEXTO.local_28.md`:

* **Módulos e pacotes utilizados:** importa `verificar_links`, `CodigoRetorno` e `ConfigGlobal` (via pacote `base`), além de `dataclasses`, `pathlib`, `typing`, `unittest.mock`, `pandas`, `pytest` e `requests`.

* **Alvo sob teste:** exercita diretamente funções, classes e o ponto de entrada `executar` de `verificar_links.py`, que por sua vez integra `base` (`ClienteHTTPResiliente`, `ConfigGlobal`, `ResultadoEtapa`, `CodigoRetorno`, `resolver_recurso_datapackage`, `salvar_texto_atomico`, entre outros).

* **Relação com o pipeline:** não aparece no inventário de `scripts/` do `CONTEXTO.local_28.md` por se tratar de um arquivo de teste focado na etapa de auditoria de links/DOIs da RSL.