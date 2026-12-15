# Documentação Técnica — `test_analisar_identificacao.py`

## 1. Visão Geral e Propósito

O arquivo `test_analisar_identificacao.py` contém testes unitários e de integração isolada para o módulo `analisar_identificacao.py` (responsável pela análise PRISMA, auditoria de qualidade de metadados e perfil bibliométrico da Família 01).

Seu papel na arquitetura do projeto é:

* Preparar o ambiente de execução inserindo `PASTA_SCRIPTS` em `sys.path`, criando *stubs* para `matplotlib`, `matplotlib.pyplot` e `matplotlib.patches` quando ausentes no ambiente e garantindo atributos padrão no pacote `base` antes de importar `analisar_identificacao` e `CodigoRetorno` / `ConfigGlobal`.

* Fornecer *fixtures* reutilizáveis (`dados_familia_01` e `caminhos_csv_temp`) com dados sintéticos da Família 01 (`bases`, `strings`, `bruta`, `completa` e `dedup`), incluindo sobreposição entre bases, duplicatas e lacunas de metadados.

* Validar funções analíticas e auxiliares de `analisar_identificacao` sem depender de arquivos reais do repositório ou de renderização gráfica em disco.

* Verificar o comportamento de `analisar_identificacao.executar` com `ConfigGlobal.de_dicionario(...)` e diretórios temporários nos cenários de `dry_run=True`, execução completa com isolamento das funções `plotar_*` e ausência de arquivos obrigatórios.

## 2. Fixtures e Casos de Teste

* *Fixtures* de teste:

  * `dados_familia_01`: constrói DataFrames sintéticos para `bases` (`Scopus`, `OpenAlex`), `strings` (`S1`, `S2`), `bruta` (`REF001`, `REF002`, `REF003`), `completa` (`REF001`, `REF003`) e `dedup` (`REF002`, regra `doi_exato`).

  * `caminhos_csv_temp`: salva os DataFrames de `dados_familia_01` em arquivos CSV em UTF-8 dentro de `tmp_path` e retorna o mapeamento `chave -> Path`.

* Testes implementados:

  * `test_extrair_autores_lista_formatos_variados_deduplica_e_filtra`: testa de forma parametrizada a extração de autores com separador `;`, conectores como `and`, filtragem de ruídos como `et al.` e deduplicação preservando a ordem.

  * `test_detectar_coluna_ausente_obrigatoria_levanta_key_error`: verifica que `detectar_coluna(..., obrigatoria=True)` levanta `KeyError` quando nenhuma coluna candidata existe.

  * `test_extrair_series_doi_url_colunas_separadas_e_unificada`: confere a extração de indicadores booleanos de DOI e URL tanto em colunas separadas (`doi` e `url`) quanto em coluna unificada (`doi_ou_url`), ignorando sentinelas como `"N/A"`.

  * `test_calcular_metricas_bases_com_sobreposicao_calcula_alcance_e_duplicatas`: valida `registros_brutos`, `registros_unicos_primarios`, `alcance_total_unicos`, `duplicatas_removidas`, `obras_multi_base` e `taxa_sobreposicao_pct` em um cenário com sobreposição entre bases.

  * `test_calcular_completude_pos_enriquecimento_calcula_ganho_percentual`: confere os percentuais de completude antes e depois do enriquecimento e o ganho em pontos percentuais (`ganho_pp`) para o campo `resumo`.

  * `test_analisar_idioma_estimado_titulos_com_lacuna_infere_idioma_pelo_titulo`: testa a estimativa de idioma quando o metadado oficial está ausente, verificando `sem_metadado_oficial` e `recuperados_via_titulo`.

  * `test_analisar_diagnostico_qualidade_metadados_identifica_pendencias_e_integridade`: valida a identificação de pendências (como `"DOI ausente"`) e as métricas de integridade (`total_registros`, `obras_metadados_integros`, `taxa_integridade_plena_pct`, `obras_com_alguma_pendencia`).

  * `test_analisar_tipologia_por_veiculo_combina_metadado_heuristica_e_genericos`: verifica a classificação tipológica combinando metadado oficial (`article`), heurística de eventos (`Proceedings of ICML`), veículos genéricos (`Google Scholar`) e campos vazios, além da taxa de inferência heurística.

  * `test_auditar_deduplicacao_log_vazio_e_preenchido`: assegura que um log vazio retorna DataFrame vazio e que um log preenchido agrega ocorrências por `criterio_deduplicacao`.

  * `test_executar_dry_run_nao_persiste_artefatos_e_preenche_metricas`: verifica que `executar(..., dry_run=True)` preenche `registros_brutos` e `registros_unicos` sem criar os diretórios de dados, figuras ou relatórios.

  * `test_executar_fluxo_completo_gera_csvs_e_relatorio_markdown`: valida a execução com `dry_run=False`, contornando funções `plotar_*` via `patch.object`, e confirma a geração de `resumo_01_prisma_bases.csv` e `analise_familia_01.md` contendo `"Síntese PRISMA"`.

  * `test_executar_arquivo_obrigatorio_ausente_retorna_erro_bloqueante`: garante que a ausência dos arquivos obrigatórios resulta em `CodigoRetorno.ERRO_BLOQUEANTE` e registra ao menos um erro.

## 3. Dependências e Integração no Projeto

Com base no código do arquivo e em `CONTEXTO.local_29.md`:

* **Módulos e pacotes utilizados:** utiliza `contextlib.ExitStack`, `importlib.util`, `pathlib`, `sys`, `types`, `unittest.mock` (`MagicMock`, `patch`), `pandas`, `pytest`, `analisar_identificacao` e os símbolos `CodigoRetorno` e `ConfigGlobal` do pacote `base`.

* **Alvo sob teste:** exercita `analisar_identificacao.py`, etapa executável do pipeline para a Família 01 que consome recursos via `datapackage.json` e utilitários do pacote `base` (`ConfigGlobal`, `ResultadoEtapa`, `CodigoRetorno`, `salvar_csv_atomico`, `salvar_texto_atomico`, entre outros), podendo ser acionada isoladamente ou por orquestradores como `exec/executar_pipeline_01.py`.

* **Relação com o pipeline:** não consta na tabela de arquivos de `scripts/` do `CONTEXTO.local_29.md` por ser um módulo de testes voltado à verificação isolada da etapa `analisar_identificacao.py`.