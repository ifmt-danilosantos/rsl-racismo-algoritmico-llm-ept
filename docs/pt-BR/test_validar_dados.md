# Documentação Técnica — `test_validar_dados.py`

## 1. Visão Geral e Propósito

O arquivo `test_validar_dados.py` reúne testes unitários e de integração isolada para o módulo `validar_dados.py`, responsável por validar a integridade estrutural, referencial e FAIR das bases da Revisão Sistemática da Literatura (RSL) ao longo das famílias `00` a `04` (PRISMA).

Seu papel na arquitetura do projeto é:

* Isolar o carregamento dinâmico de `validar_dados.py` via `importlib.util.spec_from_file_location` e injetar um módulo stub `base` em `sys.modules` (`_instalar_stub_base`), permitindo executar os testes offline e sem tocar nos dados reais do repositório.

* Fornecer *helpers* e *fixtures* para criar repositórios temporários parciais ou completos (`_popular_familia_00`, `_popular_repositorio_completo_valido`, `modulo_validador`) e testar utilitários do dublê (`_reparar_mojibake_stub`, `_ConfigGlobal`).

* Validar regras de escopo cumulativo (`familias_ativas`), configuração global (`validar_config_global`), chaves e expressões da Família 00 (`validar_familia_00`), chaves estrangeiras e qualidade textual da Família 01 (`validar_regras_identificacao_bruta`), partição da Família 02 (`validar_familia_02`) e consistência relacional das Famílias 03 e 04 (`validar_familia_03` e `validar_familia_04`).

* Verificar o comportamento de `executar` (em modo `dry_run` e com persistência de relatório) e do wrapper legado `validar_repositorio` frente a repositórios íntegros e inválidos.

## 2. Helpers, Fixtures e Casos de Teste

* *Helpers* e *fixtures* de teste:

  * `_reparar_mojibake_stub`: tenta reverter cadeias de caracteres lidas como `latin-1` ou `cp1252` para `utf-8`.

  * `_instalar_stub_base`: cria e registra em `sys.modules["base"]` um dublê com `_ConfigGlobal`, `CodigoRetorno`, `ResultadoEtapa`, `SENTINELAS_NULAS`, `PADRAO_DOI_CRU`, `DIRETORIO_RAIZ`, `PASTA_LOGS` e funções auxiliares de normalização, resolução de recursos e escrita de texto.

  * `modulo_validador`: *fixture* do `pytest` que instala o stub em `tmp_path` e carrega `validar_dados.py` de forma isolada.

  * `_popular_familia_00` e `_popular_repositorio_completo_valido`: populam diretórios temporários com CSVs mínimos para os grupos de tabelas `00` ou `00` a `04`.

* Testes implementados:

  * `test_config_global_stub_retorna_inteiro_e_fallback`: confere que `_ConfigGlobal.get_int` converte inteiros válidos (`2005`) e devolve o padrão (`2026`) em valores inválidos.

  * `test_reparar_mojibake_stub_corrige_utf8_decodificado_como_latin1`: valida que `"AÃ§Ã£o em saÃºde"` é restaurado para `"Ação em saúde"`.

  * `test_instalar_stub_base_expoe_sentinelas_nulas_para_importacao`: verifica que `"n/a"` consta em `modulo_validador.SENTINELAS_NULAS`.

  * `test_familias_ativas_escopo_valido_retorna_conjunto_cumulativo`: testa de forma parametrizada os alvos `"00"`, `"02"`, `"04"` e `"all"`.

  * `test_familias_ativas_familia_invalida_levanta_value_error`: confere que um alvo inexistente (`"99"`) levanta `ValueError`.

  * `test_validar_config_global_linha_invalida_registra_erro`: verifica o registro de erros para `id_cfg` fora do padrão e `cfg_value` vazio.

  * `test_validar_familia_00_chaves_duplicadas_registra_erro`: valida a detecção de `codigo_criterio` duplicado (`"INC01"`) e `expressao_booleana` vazia em `00_string_busca.csv`.

  * `test_validar_regras_identificacao_bruta_base_orfa_e_mojibake_classifica_corretamente`: assegura que base órfã (`"BASE_INEXISTENTE"`) gera erro e que mojibake e ano fora da janela (`"1990"`) geram avisos, mantendo a contagem por `origem_dados`.

  * `test_validar_familia_02_duplicado_na_triagem_registra_erro`: confere o registro de erro quando um `id_ref` presente em `ids_duplicados_log` (`"REF002"`) aparece na triagem.

  * `test_validar_familia_03_e_04_divergencia_e_orfaos_registram_erros`: testa inconsistências entre registros aprovados na Família 02, presença na Família 03 e `id_ref` órfão (`"REF999"`) na Família 04.

  * `test_executar_dry_run_nao_grava_relatorio_e_retorna_metricas`: verifica que `executar(..., dry_run=True)` preenche `resultado.metricas["total_04"] == 1`, retorna `CodigoRetorno.ALERTA_NAO_BLOQUEANTE` e não grava o relatório em disco.

  * `test_executar_persistindo_relatorio_registra_artefato_e_conteudo`: confere que `executar(..., dry_run=False, familia="00")` grava o relatório Markdown e registra o caminho em `resultado.artefatos`.

  * `test_executar_com_config_invalida_retorna_erro_bloqueante`: valida que `00_config_global.csv` inválido faz `executar` retornar `CodigoRetorno.ERRO_BLOQUEANTE` com ao menos dois erros.

  * `test_validar_repositorio_encerra_com_codigo_esperado`: verifica que o wrapper `validar_repositorio` dispara `SystemExit` com `CodigoRetorno.ERRO_BLOQUEANTE` diante de configuração inválida.

## 3. Dependências e Integração no Projeto

Com base no código do arquivo e em `CONTEXTO.local_29.md`:

* **Módulos e pacotes utilizados:** emprega `importlib.util`, `pathlib.Path`, `re`, `sys`, `types`, `typing.Any`, `unittest.mock.patch`, `pandas` e `pytest`, além de montar um dublê de `base` para importar `validar_dados.py`.

* **Alvo sob teste:** exercita `validar_dados.py` (etapa executável do pipeline com `executar` e `main`, além do wrapper `validar_repositorio`), que no projeto real integra-se a `base` (`ConfigGlobal`, `CodigoRetorno`, `ResultadoEtapa`, `carregar_datapackage`, `obter_esquema_datapackage`, `obter_restricoes_recurso`, `resolver_recurso_datapackage`, `salvar_texto_atomico`, entre outros).

* **Relação com o pipeline:** não aparece na tabela de arquivos de `scripts/` do `CONTEXTO.local_29.md` por ser um arquivo de testes dedicado a validar `validar_dados.py` de forma isolada.