# Documentação Técnica — `test_deduplicar_corpus.py`

## 1. Visão Geral e Propósito

O arquivo `test_deduplicar_corpus.py` contém testes unitários e de integração isolada para o módulo `deduplicar_corpus.py` (responsável pela deduplicação bibliográfica de registros da identificação bruta da RSL no fluxo PRISMA).

Seu papel na arquitetura do projeto é:

* Incluir `_PASTA_SCRIPTS` em `sys.path` para importar `CodigoRetorno` e `ConfigGlobal` de `base` e o módulo `deduplicar_corpus` como `dedup`.

* Fornecer *helpers* de apoio para montar registros bibliográficos sintéticos (`_criar_registro`), gravar CSVs brutos de entrada (`_escrever_csv_bruto`) e redirecionar recursos de `datapackage.json`, escrita atômica e snapshots de histórico para `tmp_path` (`_isolar_escrita_e_schema`).

* Validar regras de correspondência (`verificar_duplicata`), leitura de parâmetros (`ParametrosDeduplicacao.a_partir_config`), agrupamento transitivo e consolidação de clusters (`agrupar_duplicatas` e `consolidar_clusters`) sem depender de dados reais do repositório.

* Verificar o comportamento de `deduplicar_corpus.executar` e `deduplicar_corpus.main` em cenários de arquivo de entrada ausente, CSV vazio em `dry_run`, fluxo completo com persistência de CSVs e relatório Markdown, criação de *snapshot* com `criar_backup=True` e execução via CLI com `--json`.

## 2. Helpers e Casos de Teste

* *Helpers* de teste:

  * `_criar_registro`: monta um dicionário com as 11 colunas da base bruta (`id_ref`, `data_coleta`, `base_busca`, `string_busca`, `titulo`, `autores`, `ano`, `veiculo_publicacao`, `doi_ou_url`, `resumo`, `palavras_chave`).

  * `_escrever_csv_bruto`: grava um DataFrame em CSV codificado em UTF-8 no diretório temporário do teste.

  * `_isolar_escrita_e_schema`: faz *monkeypatch* de `resolver_recurso_datapackage`, `obter_esquema_datapackage`, `salvar_csv_atomico` e `salvar_texto_atomico` em `deduplicar_corpus` e retorna os caminhos isolados (`bruto`, `unico`, `log`, `relatorio` e `historico`).

* Testes implementados:

  * `test_parametros_a_partir_config_carrega_valores_customizados`: verifica que `ParametrosDeduplicacao.a_partir_config` lê `DEDUP_SIMILARIDADE_AUTOR`, `DEDUP_SIMILARIDADE_TITULO_ESTRITO`, `DEDUP_TOLERANCIA_ANOS`, `DEDUP_TAMANHO_PREFIXO` e `DEDUP_TAMANHO_MINIMO_PREFIXO` a partir de `ConfigGlobal.de_dicionario`.

  * `test_verificar_duplicata_dois_exatos_retorna_verdadeiro`: valida que DOIs equivalentes após normalização (`https://doi.org/10.1234/ABC.1` e `10.1234/abc.1`) retornam `(True, "DOI_EXATO", 1.0)` mesmo com títulos diferentes.

  * `test_verificar_duplicata_dois_distintos_bloqueia_match`: confere que DOIs diferentes bloqueiam a duplicação mesmo quando os títulos são idênticos.

  * `test_verificar_duplicata_marcadores_seriados_distintos_nao_duplica`: verifica que títulos com marcadores seriados distintos (`Part 1` vs. `Part 2`) sem DOI não são agrupados como duplicata.

  * `test_verificar_duplicata_tolerancia_anos_com_autor_compartilhado`: testa de forma parametrizada a tolerância de anos (`2023` vs. `2024` com regra `"TITULO_ANO_AUTOR"` e `2020` vs. `2024` sem duplicação) quando há autoria compartilhada.

  * `test_consolidar_clusters_desempata_por_menor_indice_em_completude_igual`: assegura que, em caso de completude idêntica, o registro canônico escolhido é o de menor índice (`REF001`).

  * `test_agrupar_duplicatas_agrupa_transitivamente_e_consolida_canonico`: verifica o encadeamento transitivo entre registros, a eleição do registro mais completo (`REF003`), a consolidação das bases em `bases_encontradas` e o registro `"INTER_BASES"` no log.

  * `test_executar_arquivo_ausente_retorna_erro_bloqueante`: confere que a inexistência do CSV de entrada resulta em `CodigoRetorno.ERRO_BLOQUEANTE`, `resultado.sucesso is False` e um erro registrado.

  * `test_executar_csv_vazio_retorna_alerta_nao_bloqueante`: valida que `executar(..., dry_run=True)` com CSV vazio retorna `CodigoRetorno.ALERTA_NAO_BLOQUEANTE`, zera `registros_brutos` e `registros_unicos` e não cria o CSV único.

  * `test_executar_fluxo_completo_persiste_csvs_e_relatorio_markdown`: testa `executar(..., dry_run=False, criar_backup=False)` com duplicata intrabase (`"INTRA_BASE"`) e registro único, conferindo métricas, criação de `01_identificacao_unica.csv`, `01_deduplicacao_log.csv` e o relatório Markdown.

  * `test_executar_cria_snapshot_quando_criar_backup_ativo`: verifica que `criar_backup=True` salva `snapshot_01_identificacao_unica.csv` na pasta de histórico com o conteúdo anterior do arquivo único.

  * `test_main_emite_json_via_cli`: simula a execução via linha de comando com `--entrada`, `--saida`, `--dry-run` e `--json`, verificando saída com `SystemExit(0)` e payload JSON contendo `"etapa": "deduplicar_corpus"`.

## 3. Dependências e Integração no Projeto

Com base no código do arquivo e em `CONTEXTO.local_29.md`:

* **Módulos e pacotes utilizados:** utiliza `json`, `pathlib`, `sys`, `typing.Any`, `pandas`, `pytest`, os símbolos `CodigoRetorno` e `ConfigGlobal` de `base` e o módulo `deduplicar_corpus`.

* **Alvo sob teste:** exercita `deduplicar_corpus.py`, etapa executável do pipeline (`executar` + `main`) que usa estruturas como `UnionFind` e `ParametrosDeduplicacao`, lê recursos via `datapackage.json` e utilitários de `base` (`salvar_csv_atomico`, `salvar_texto_atomico`, `obter_esquema_datapackage`, `resolver_recurso_datapackage`, entre outros), podendo rodar isoladamente ou por orquestradores da pipeline.

* **Relação com o pipeline:** não consta na tabela de arquivos de `scripts/` do `CONTEXTO.local_29.md` por ser um arquivo de testes voltado à validação isolada de `deduplicar_corpus.py`.