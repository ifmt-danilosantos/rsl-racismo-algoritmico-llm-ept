# Documentação Técnica — `test_enriquecer_metadados.py`

## 1. Visão Geral e Propósito

O arquivo `test_enriquecer_metadados.py` reúne testes unitários e de etapa isolada para o módulo `enriquecer_metadados.py` (responsável por enriquecer metadados bibliográficos faltantes do corpus da revisão sistemática PRISMA via consultas a APIs acadêmicas).

Seu papel na arquitetura do projeto é:

* Garantir que `_SCRIPTS_DIR` esteja presente em `sys.path` para importar os utilitários da camada compartilhada `base` e o módulo alvo `enriquecer_metadados`.

* Simular respostas de APIs sem acesso à rede por meio do duplo de teste `_FakeHTTP`, que herda de `ClienteHTTPResiliente` e registra chamadas feitas ao método `get_json`.

* Validar funções auxiliares de normalização, extração de sobrenomes e marcadores seriados, mesclagem de correspondências entre fontes, tratamento de falhas HTTP na consulta por DOI e leitura de arquivos de *blacklist* e triagem.

* Verificar o comportamento de `enriquecer_metadados.executar` com `ConfigGlobal`, `CacheNegativo` e arquivos CSV/JSON temporários nos cenários de entrada inexistente, modo `dry_run` com cache negativo ativo e enriquecimento completo com geração de artefatos.

## 2. Auxiliares e Casos de Teste

* Classes e funções auxiliares de teste:

  * `_FakeHTTP(ClienteHTTPResiliente)`: simula `get_json` a partir de uma fila de respostas ou exceções e armazena o histórico de chamadas em `chamadas`.

  * `_criar_config_global(tmp_path: Path)`: cria um CSV temporário de configuração e retorna uma instância de `ConfigGlobal`.

  * `_criar_cache_negativo(monkeypatch: pytest.MonkeyPatch, ativo: bool = True)`: instancia `CacheNegativo` para a etapa `"enriquecer_metadados"` e neutraliza `salvar` para evitar gravação fora do diretório temporário.

  * `_linha_padrao(**overrides: str)` e `_escrever_csv(caminho: Path, linhas: list[dict[str, str]])`: montam registros e gravam CSVs em UTF-8 aderentes a `COLUNAS_IDENTIFICACAO_ENRIQUECIDA`.

* Testes implementados:

  * `test_normalizar_higieniza_texto_e_trata_vazios`: testa de forma parametrizada a remoção de acentos e pontuação e o retorno de string vazia para entradas vazias ou apenas com espaços.

  * `test_extrair_primeiro_sobrenome_retorna_sobrenome_normalizado`: verifica a extração e normalização do sobrenome do primeiro autor em listas separadas por ponto e vírgula, nomes completos e string vazia.

  * `test_extrair_marcadores_seriados_identifica_ano_no_titulo`: confere se `"2025"` é identificado entre os marcadores extraídos de um título com parte e ano.

  * `test_mesclar_match_completa_campos_ausentes_e_mantem_existentes`: valida que `mesclar_match` preenche campos ausentes (`veiculo`, `ano`), mantém valores existentes (`doi_ou_url`) e combina `fonte_api`.

  * `test_consultar_por_doi_retorna_none_em_falha_http`: assegura que `consultar_por_doi` retorna `None` quando `get_json` lança `requests.ConnectionError`.

  * `test_carregar_blacklist_e_mapa_triagem_leem_arquivos_validos`: valida a leitura de `ids_bloqueados` em um JSON temporário e de `id_ref` -> `status_triagem` em um CSV temporário.

  * `test_executar_entrada_inexistente_registra_erro`: verifica que `executar` retorna `CodigoRetorno.ERRO_BLOQUEANTE`, registra erro e informa `"arquivo de identificação ausente"` na mensagem quando o arquivo de entrada não existe.

  * `test_executar_respeita_cache_negativo_e_dry_run`: confere que em `dry_run=True` os registros cobertos por `CacheNegativo` são ignorados (`ignorados_cache_negativo == 1`), nenhuma chamada HTTP é feita e os arquivos de saída e log não são criados.

  * `test_executar_enriquece_registro_e_gera_artefatos`: valida que `executar` com `dry_run=False` consulta o payload simulado do OpenAlex, retorna `CodigoRetorno.SUCESSO`, contabiliza `registros_enriquecidos == 1`, grava o CSV de saída e o log e preenche `veiculo_publicacao` e `doi_ou_url`.

## 3. Dependências e Integração no Projeto

Com base no código do arquivo e em `CONTEXTO.local_29.md`:

* **Módulos e pacotes utilizados:** utiliza `json`, `pathlib`, `sys`, `typing`, `pandas`, `pytest`, `requests`, `enriquecer_metadados` e os símbolos `COLUNAS_IDENTIFICACAO_ENRIQUECIDA`, `CacheNegativo`, `ClienteHTTPResiliente`, `CodigoRetorno`, `ConfigGlobal` e `gerar_assinatura_registro` do pacote `base`.

* **Alvo sob teste:** exercita `enriquecer_metadados.py`, etapa executável da Família 01 do pipeline que integra `base` (`CacheNegativo`, `ClienteHTTPResiliente`, `ConfigGlobal`, `ResultadoEtapa`, `CodigoRetorno`, `salvar_csv_atomico`, `salvar_texto_atomico`, entre outros) e é orquestrada por módulos como `exec/executar_pipeline.py.py` e `exec/executar_pipeline_01.py`.

* **Relação com o pipeline:** não aparece na tabela de arquivos de `scripts/` do `CONTEXTO.local_29.md` por ser um arquivo de teste voltado à validação isolada da etapa de enriquecimento de metadados.