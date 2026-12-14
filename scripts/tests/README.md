# Testes Automatizados — `scripts/tests/`

Este diretório reúne os testes unitários e de integração isolada (executados via `pytest` em modo offline, com `tmp_path`, `monkeypatch` e dublês/stubs) para as etapas e módulos do pipeline da Revisão Sistemática da Literatura (PRISMA).

---
## Estrutura do Diretório

```text
scripts/tests/
├── README.md        # Documentação da suíte de testes e diretrizes de execução
├── .old/            # Testes legados (ex.: baseados em unittest ou versões anteriores do pipeline)
└── test_*.py        # Módulos de teste automatizados executados via pytest
```

## Arquivos de Teste Presentes

* `test_normalizar_csv_2.py`: testes unitários para `normalizar_csv.py` (`padronizar_id_ref`, `ler_csv_robusto` com erro de codificação UTF-8 e `normalizar_arquivo` com `dry_run=True` sem persistir em disco).
* `test_deduplicar_identificacao_2.py`: testes unitários e de integração para `deduplicar_identificacao.py` (normalização de título, marcadores seriados, `similaridade_titulos`, `UnionFind`, `ParametrosDeduplicacao`, `pontuar_completude`, `verificar_duplicata`, `agrupar_duplicatas`, `consolidar_clusters`, `resolver_caminhos_execucao`, `gerar_relatorio_deduplicacao`, `executar` com `dry_run` e persistência).
* `test_enriquecer_metadados_3.py`: testes unitários e de etapa isolada para `enriquecer_metadados.py` (`normalizar`, `extrair_primeiro_sobrenome`, `extrair_marcadores_seriados`, `mesclar_match`, `consultar_por_doi` com falha HTTP, `carregar_blacklist`, `carregar_mapa_triagem` e `executar` com arquivo inexistente, `CacheNegativo`, `dry_run` e enriquecimento via OpenAlex).
* `test_verificar_links_3.py`: testes unitários e de integração offline para `verificar_links.py` (`ParametrosVerificacaoLinks.a_partir_config`, `testar_url` para URLs vazias/inválidas, HTTP `200`, *soft-404* OJS, *fallback* `GET` com `stream=True` e fechamento seguro sem `raw`, contingência `404` via Crossref, `404` sem DOI válido e `timeout`; `carregar_registros_alvo` com filtro `apenas_aprovados`; `executar_verificacao_concorrente` com *timeout* global; e `executar` em `dry_run`).
* `test_extrair_resumos_palavras_chave_2.py`: testes unitários e de integração isolada para `extrair_resumos_palavras_chave.py` (`extrair_marcadores_seriados`, `validar_match_bibliografico`, `reconstruir_abstract_openalex`, `extrair_keywords_openalex`, `consultar_openalex_por_doi`, `fazer_scraping_metadados` ignorando PDF e tolerando resposta sem `close`, `_extrair_resumo_html`, `_extrair_palavras_chave_html`, `recuperar_metadados_cascata` e `executar`).
* `test_auditar_falsos_positivos_3.py`: testes unitários e de integração para `auditar_falsos_positivos.py` (`normalizar`, `detectar_idioma_predominante`, `extrair_radicais`, `avaliar_compatibilidade` incluindo resumos vazios/curtos/genéricos e obras bilíngues, `auditar_registros`, `carregar_blacklist`, `renderizar_relatorio_markdown` omitindo bilíngues no bloco JSON e `executar`).
* `test_deduplicar_corpus_2.py`: testes unitários e de integração isolada para `deduplicar_corpus.py` (`ParametrosDeduplicacao.a_partir_config`, `verificar_duplicata`, `agrupar_duplicatas`, `consolidar_clusters` com desempate por índice e agrupamento transitivo/inter-bases, `executar` e `main` com `--json`).
* `test_analisar_identificacao_2.py`: testes unitários e de integração isolada para `analisar_identificacao.py` (`_extrair_autores_lista`, `detectar_coluna`, `_extrair_series_doi_url`, `calcular_metricas_bases`, `calcular_completude`, `analisar_idioma_estimado_titulos`, `analisar_diagnostico_qualidade_metadados`, `analisar_tipologia_por_veiculo`, `auditar_deduplicacao_log` e `executar` em `dry_run`, fluxo completo isolando `plotar_*` e arquivo ausente).
* `test_validar_dados_2.py`: testes unitários e de integração isolada para `validar_dados.py` (`ConfigGlobal` e `_reparar_mojibake_stub` no stub de `base`, `familias_ativas`, `validar_config_global`, `validar_familia_00`, `validar_regras_identificacao_bruta`, `validar_familia_02`, `validar_familia_03`, `validar_familia_04`, `executar` e `validar_repositorio`).

---

## Como Executar

Na raiz do repositório:

```bash
    # Executar todos os testes em scripts/tests
    pytest scripts/tests

```

# Executar com saída detalhada

```
    pytest scripts/tests -v

```

# Executar um arquivo específico

```
    pytest scripts/tests/test_verificar_links_3.py

```

---

## Como Executar

Na raiz do repositório:

```bash  
    # Executar todos os testes em scripts/tests  
    pytest scripts/tests


    # Executar com saída detalhada  
    pytest scripts/tests -v


    # Executar um arquivo específico  
    pytest scripts/tests/test_verificar_links.py

```

## **Diretrizes para Escrever e Manter Testes**

Para manter a suíte rápida, determinística e segura contra regressões no pipeline:

* **Isolamento e diretórios temporários:** utilize `tmp_path` e `monkeypatch` do `pytest` em vez de depender de caminhos absolutos fixos do repositório ou mutar arquivos reais em `dados/`, `logs/` ou `report/`.  
* **Execução offline e mocks resilientes:** evite chamadas reais de rede durante os testes unitários. Ao simular clientes HTTP, respostas (`requests.Response` / streams) ou handlers de log, garanta que objetos mockados tolerem fechamento/limpeza segura sem depender de atributos internos ausentes.  
* **Injeção de configuração e caminhos:** prefira passar instâncias isoladas de `ConfigGlobal` (por exemplo via `ConfigGlobal.de_dicionario(...)`), caches/clientes injetados ou parâmetros de caminho explícitos, evitando acoplamento a estado global ou ordem implícita de execução entre testes.  
* **Testes legados em `.old/`:** mantenha em `scripts/tests/.old/` os testes antigos que não seguem o padrão atual ou dependem de estruturas superadas, evitando misturá-los aos testes ativos da arquitetura `00`–`04`.

## Cobertura por Módulo Testado

| Arquivo de Teste | Módulo Alvo | Cenários Cobertos |
| :---- | :---- | :---- |
| test\_normalizar\_csv\_2.py | normalizar\_csv.py | Padronização de id\_ref, falha de decodificação em ler\_csv\_robusto e dry\_run sem escrita |
| test\_deduplicar\_identificacao\_2.py | deduplicar\_identificacao.py | Normalização, marcadores seriados, similaridade, UnionFind, regras de duplicata, clusters/consolidação, resolução de caminhos, relatório e executar |
| test\_enriquecer\_metadados\_3.py | enriquecer\_metadados.py | Normalização, extração de autor/marcadores, mesclar\_match, consulta por DOI com falha HTTP, blacklist/triagem, cache negativo, dry\_run e enriquecimento |
| test\_verificar\_links\_3.py | verificar\_links.py | Parâmetros/workers, classificação de URL/DOI, *soft-404* OJS, *fallback* GET com stream e fechamento seguro, contingência Crossref, *timeout* por URL e global, filtro de triagem e dry\_run |
| test\_extrair\_resumos\_palavras\_chave\_2.py | extrair\_resumos\_palavras\_chave.py | Match bibliográfico, *inverted index* e *keywords* do OpenAlex, falha de rede, *scraping* HTML/PDF e resposta sem close, cascata e executar |
| test\_auditar\_falsos\_positivos\_3.py | auditar\_falsos\_positivos.py | Normalização, detecção de idioma, radicais, compatibilidade (vazio, genérico, curto, bilíngue), priorização, blacklist, renderização Markdown/JSON e executar |
| test\_deduplicar\_corpus\_2.py | deduplicar\_corpus.py | Parâmetros, regras de duplicata e bloqueios, desempate e consolidação transitiva, executar (erro, vazio, *dry\_run*, persistência, *snapshot*) e CLI main \--json |
| test\_analisar\_identificacao\_2.py | analisar\_identificacao.py | Autores, colunas, DOI/URL, métricas de bases e sobreposição, completude, idioma, qualidade de metadados, tipologia, log de deduplicação e executar |
| test\_validar\_dados\_2.py | validar\_dados.py | Escopo de famílias 00–04/all, validação de config/famílias 00–04, mojibake/chaves estrangeiras/duplicados na triagem, executar e validar\_repositorio |

## **Padrões Observados na Suíte**

* **Isolamento total de disco e rede:** os testes utilizam `tmp_path`, `monkeypatch` e clientes HTTP ou stubs em memória (`_ClienteHTTPFake`, `_FakeHTTP`, `_FakeHttpClient`, `_instalar_stub_base`), sem depender de acesso externo ou mutar os dados reais do repositório.  
* **Validação de `dry_run` e `CodigoRetorno`:** as etapas são testadas quanto ao retorno de `CodigoRetorno.SUCESSO`, `CodigoRetorno.ALERTA_NAO_BLOQUEANTE` e `CodigoRetorno.ERRO_BLOQUEANTE`, garantindo que `dry_run=True` não grave artefatos em disco.  
* **Resiliência a objetos simulados:** há casos dedicados a mocks sem `raw` ou sem `close`, além de cenários de *timeout* e arquivos ausentes/malformados.

