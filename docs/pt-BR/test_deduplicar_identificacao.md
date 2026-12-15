# Documentação Técnica — `test_deduplicar_identificacao.py`

## 1. Visão Geral e Propósito

O arquivo `test_deduplicar_identificacao.py` reúne testes unitários e de integração para o módulo `deduplicar_identificacao.py` (e funções de apoio de `base`), responsável por deduplicar registros da identificação bruta da Revisão Sistemática da Literatura (RSL) no fluxo PRISMA.

Seu papel na arquitetura do projeto é:

* Ajustar `sys.path` para importar `base` e `deduplicar_identificacao` a partir do diretório de scripts sem alterar o repositório de dados do projeto.

* Fornecer fábricas de dados em memória e em disco (`_registro_base` e `_escrever_csv_bruto`) com as colunas canônicas de `COLUNAS_IDENTIFICACAO_BRUTA`.

* Validar as regras de normalização, extração de marcadores seriados, similaridade de títulos, estrutura `UnionFind`, carregamento de `ParametrosDeduplicacao` via `ConfigGlobal` e pontuação de completude (`pontuar_completude`).

* Cobrir os cenários de `verificar_duplicata`, agrupamento transitivo e consolidação de clusters (`agrupar_duplicatas`, `consolidar_clusters`), resolução de caminhos (`resolver_caminhos_execucao`), geração de relatório Markdown (`gerar_relatorio_deduplicacao`) e diferentes modos/falhas de `executar` (`dry_run`, persistência, arquivo inexistente, CSV vazio e erro de leitura).

## 2. Helpers e Casos de Teste

* *Helpers* de teste:

  * `_registro_base`: gera um dicionário com todas as colunas de `COLUNAS_IDENTIFICACAO_BRUTA` e valores padrão válidos, aceitando sobrescritas por palavra-chave.

  * `_escrever_csv_bruto`: grava um DataFrame em CSV UTF-8 separado por vírgula a partir de uma lista de registros.

* Testes implementados:

  * `test_normalizar_titulo_para_match_remove_acentos_e_pontuacao`: verifica a remoção de acentos e pontuação e o colapso de espaços por `normalizar_titulo_para_match`.

  * `test_extrair_marcadores_seriados_identifica_parte_volume_e_ano`: confere a identificação de marcadores seriados e anos (`"parte 2"`, `"vol 3"`, `"2024"`).

  * `test_similaridade_titulos_retorna_escore_esperado`: testa similaridade alta entre títulos equivalentes e baixa entre títulos distintos.

  * `test_union_find_une_e_comprime_caminhos`: valida `union` e `find` em `UnionFind` para componentes unidos e disjuntos.

  * `test_parametros_deduplicacao_a_partir_config_carrega_valores`: verifica o carregamento de limiares, tolerância de anos e tamanhos de prefixo via `ConfigGlobal.de_dicionario`.

  * `test_pontuar_completude_prioriza_metadados_mais_completos`: confere que um registro completo obtém pontuação maior do que um registro com campos ausentes ou resumidos.

  * `test_verificar_duplicata_cenarios_principais`: testa de forma parametrizada correspondências `DOI_EXATO`, `TITULO_ANO_AUTOR`, `TITULO_ESTRITO` e bloqueios por DOI divergente, marcadores seriados distintos ou diferença de anos fora da tolerância.

  * `test_agrupar_e_consolidar_clusters_inter_bases_e_heranca_campos`: valida a eleição do registro canônico (`"REF002"`), a agregação de bases e IDs duplicados e a classificação `INTER_BASES` e `INTRA_BASE`.

  * `test_resolver_caminhos_execucao_respeita_overrides_cli`: confere a resolução de caminhos relativos e absolutos passados a `resolver_caminhos_execucao`.

  * `test_gerar_relatorio_deduplicacao_escreve_markdown_com_metricas`: verifica a gravação do relatório Markdown com a regra `DOI_EXATO` e a contagem `1 inter-bases | 0 intra-base`.

  * `test_executar_persiste_artefatos_e_registra_metricas`: testa o fluxo de `executar` com `dry_run=False`, conferindo métricas (`3` brutos, `2` únicos, `1` duplicata removida) e geração de saída, log e relatório.

  * `test_executar_dry_run_nao_grava_arquivos_em_disco`: assegura que `executar(..., dry_run=True)` não cria arquivos de saída, log ou relatório em disco.

  * `test_executar_arquivo_inexistente_retorna_erro_bloqueante`: confere retorno `CodigoRetorno.ERRO_BLOQUEANTE` e um erro registrado quando o CSV bruto não existe.

  * `test_executar_csv_vazio_retorna_alerta_nao_bloqueante`: verifica retorno `CodigoRetorno.ALERTA_NAO_BLOQUEANTE` e um alerta quando o CSV bruto não possui linhas.

  * `test_executar_erro_leitura_csv_malformado_retorna_erro_bloqueante`: testa o retorno `CodigoRetorno.ERRO_BLOQUEANTE` quando `pd.read_csv` lança `UnicodeDecodeError`.

## 3. Dependências e Integração no Projeto

Com base no código do arquivo e em `CONTEXTO.local_29.md`:

* **Módulos e pacotes utilizados:** utiliza `pathlib.Path`, `sys`, `unittest.mock.patch`, `pandas` e `pytest`, além de símbolos de `base` (`COLUNAS_IDENTIFICACAO_BRUTA`, `CodigoRetorno`, `ConfigGlobal`, `normalizar_titulo_para_match`, `similaridade_titulos`) e de `deduplicar_identificacao`.

* **Alvo sob teste:** exercita `deduplicar_identificacao.py` (etapa executável do pipeline PRISMA de deduplicação da identificação bruta), que integra-se à camada `base` (`ConfigGlobal`, `CodigoRetorno`, `ResultadoEtapa`, `obter_esquema_datapackage`, `resolver_recurso_datapackage`, `salvar_csv_atomico`, `salvar_texto_atomico`, entre outros).

* **Relação com o pipeline:** não consta no inventário de `scripts/` do `CONTEXTO.local_29.md` por ser um arquivo de testes voltado à verificação automatizada de `deduplicar_identificacao.py`.