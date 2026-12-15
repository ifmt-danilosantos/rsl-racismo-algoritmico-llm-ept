# Documentação Técnica — `test_auditar_falsos_positivos.py`

## 1. Visão Geral e Propósito

O arquivo `test_auditar_falsos_positivos.py` contém testes unitários e de integração para o módulo `auditar_falsos_positivos.py` (responsável por auditar a coerência lexical e temática entre títulos e resumos recuperados na revisão sistemática PRISMA).

Seu papel na arquitetura do projeto é:

* Carregar o script alvo de forma isolada via `importlib.util`, localizando `auditar_falsos_positivos.py` (ou variantes de fallback) independentemente do diretório de execução dos testes.

* Validar funções lexicais e de compatibilidade (`normalizar`, `detectar_idioma_predominante`, `extrair_radicais` e `avaliar_compatibilidade`) em cenários de entradas nulas/vazias, resumos genéricos, resumos curtos e prováveis obras bilíngues.

* Testar a ordenação de prioridades, a separação de casos bilíngues/vazios e a identificação de novos candidatos à *blacklist* em `auditar_registros`, além do carregamento flexível de *blacklist* (`carregar_blacklist`) e da renderização Markdown (`renderizar_relatorio_markdown`).

* Verificar o comportamento de `executar` com `ConfigGlobal` em memória e arquivos temporários nos cenários de alerta não bloqueante, modo `dry_run` e ausência do arquivo de entrada.

## 2. Fixtures, Auxiliares e Casos de Teste

* *Fixtures* e auxiliares de teste:

  * `_localizar_arquivo_alvo()` e `_carregar_modulo_auditoria()`: resolvem o caminho do módulo alvo e registram o módulo em `sys.modules` sob o nome `"auditar_falsos_positivos"`.

  * `mod_fp` (`@pytest.fixture`): fornece uma instância isolada do módulo `auditar_falsos_positivos` por teste.

  * `config_padrao` (`@pytest.fixture`): cria uma instância isolada de `ConfigGlobal.de_dicionario(...)` com `FP_LIMIAR_COMPATIBILIDADE="0.25"` e `FP_MIN_CHARS_RESUMO="100"`, ignorando variáveis de ambiente (`respeitar_env=False`).

  * `_escrever_csv_identificacao(...)` e `_escrever_csv_triagem(...)`: gravam CSVs mínimos em UTF-8 no diretório temporário (`tmp_path`) para simular dados de identificação completa e triagem.

* Testes implementados:

  * `test_normalizar_remove_acentos_pontuacao_e_trata_nulos`: verifica remoção de acentos e pontuação e o tratamento de `None` e `NaN`.

  * `test_detectar_idioma_predominante_casos_conhecidos`: testa de forma parametrizada os idiomas `"pt_es"`, `"en"` e `""` (`"desconhecido"`).

  * `test_extrair_radicais_retorna_radicais_e_numeros`: confere a presença de radicais e tokens numéricos como `"audit"`, `"algor"`, `"model"`, `"lingu"` e `"2026"`.

  * `test_avaliar_compatibilidade_resumo_vazio_retorna_score_um`: valida retorno `score == 1.0`, `ausentes == []` e `alerta == ""` para resumo vazio/espaços.

  * `test_avaliar_compatibilidade_padrao_generico_retorna_zero`: verifica `score == 0.0` e alerta indicando padrão genérico.

  * `test_avaliar_compatibilidade_resumo_curto_retorna_score_baixo`: verifica pontuação `0.10` e aviso de `"100 caracteres"` para resumo abaixo do limite mínimo.

  * `test_avaliar_compatibilidade_obra_bilingue_sinaliza_alerta_especifico`: valida que a divergência entre título em inglês e resumo em português reduz o score e sinaliza `"bilíngue"`.

  * `test_auditar_registros_prioriza_aprovado_e_separa_bilingues`: testa ordenação por prioridade, exclusão de registros sem resumo da contagem `total_com_resumo` e filtragem de `novos_suspeitos`.

  * `test_carregar_blacklist_suporta_dict_lista_e_arquivo_inexistente`: valida leitura quando `ids_bloqueados` é um dicionário, uma lista ou quando o arquivo JSON inexiste.

  * `test_renderizar_relatorio_markdown_omite_bilingues_do_bloco_json`: verifica que o relatório contém o título esperado e inclui `"REF001"` no bloco JSON enquanto omite `"REF005"` (marcado como bilíngue).

  * `test_executar_gera_relatorio_e_retorna_alerta_quando_ha_suspeitos`: valida retorno `CodigoRetorno.ALERTA_NAO_BLOQUEANTE`, métricas de suspeitos e geração do arquivo de relatório.

  * `test_executar_dry_run_nao_grava_relatorio_em_disco`: confere que `dry_run=True` retorna `CodigoRetorno.SUCESSO`, não cria o arquivo de relatório e mantém `artefatos_gerados == []`.

  * `test_executar_arquivo_ausente_retorna_erro_bloqueante`: verifica o retorno de `CodigoRetorno.ERRO_BLOQUEANTE` e o registro de erro quando o CSV de entrada não existe.

## 3. Dependências e Integração no Projeto

Com base no código do arquivo e em `CONTEXTO.local_29.md`:

* **Módulos e pacotes utilizados:** utiliza `importlib.util`, `json`, `pathlib`, `sys`, `typing`, `pandas`, `pytest`, `base.config_global.ConfigGlobal` e `base.etapa_protocolo` (`CodigoRetorno`, `ResultadoEtapa`), além de carregar dinamicamente `auditar_falsos_positivos`.

* **Alvo sob teste:** exercita diretamente `auditar_falsos_positivos.py`, que integra a camada `base` (`ConfigGlobal`, `ResultadoEtapa`, `CodigoRetorno`, `extrair_radicais_lexicais`, `limpar_texto_bibliografico`, `remover_acentos`, `resolver_recurso_datapackage`, `salvar_texto_atomico`, entre outros).

* **Relação com o pipeline:** não consta na tabela de arquivos de `scripts/` do `CONTEXTO.local_29.md` por ser um arquivo de teste focado na etapa de auditoria de falsos positivos da RSL.