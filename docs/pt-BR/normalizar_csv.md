# Documentação Técnica: `normalizar_csv.py`

**Localização no Repositório:** `scripts/normalizar_csv.py`

**Tipo de Módulo:** Etapa executável do pipeline (`executar` + `main`, compatível com `EtapaPipeline`)

## 1. Finalidade

O script `scripts/normalizar_csv.py` é o **motor de padronização tabular e conformidade estrutural** da arquitetura de dados (`00` a `04`) da Revisão Sistemática da Literatura (**PRISMA 2020**) no projeto `rsl-racismo-algoritmico-llm-ept`.

Ele higieniza colunas, células, identificadores, datas, valores ausentes e enums conforme os esquemas e restrições declarados no `datapackage.json` (Frictionless Data) e as configurações de `ConfigGlobal`, além de emitir `ResultadoEtapa`, logs estruturados e relatório em Markdown.

## 2. Pré-requisitos, Dependências e Parâmetros

* **Dependências:** Python 3.x, `pandas` e os módulos internos do pacote `base` (`CONFIG`, `PASTA_DADOS`, `PASTA_LOGS`, `SENTINELAS_NULAS`, `CodigoRetorno`, `ConfigGlobal`, `ResultadoEtapa`, `_e_nulo`, `executar_cli_etapa`, `limpar_texto_bibliografico`, `normalizar_ano`, `normalizar_doi_ou_url`, `normalizar_valor_por_enum`, `obter_esquema_datapackage`, `obter_logger`, `obter_restricoes_recurso`, `registrar_separador_etapa`, `resolver_recurso_datapackage`, `salvar_csv_atomico`, `salvar_texto_atomico`).

* **Constantes e configurações:**

  * `ARQUIVO_LOG`: `PASTA_LOGS / "relatorio_normalizacao.md"`.

  * `ANO_MINIMO_PADRAO` / `ANO_MAXIMO_PADRAO`: `2000` e `2026` (podendo ser sobrescritos em `executar()` pelas chaves `ANO_MINIMO_VALIDO` e `ANO_MAXIMO_VALIDO` da instância de `ConfigGlobal`).

  * `ARQUIVOS_CSV`: tupla com os 11 arquivos da arquitetura `00`–`04` (`00_config_global.csv`, `00_criterios_inclusao_exclusao.csv`, `00_base_busca.csv`, `00_string_busca.csv`, `01_identificacao_bruta.csv`, `01_identificacao_unica.csv`, `01_identificacao_bruta_enriquecido.csv`, `01_identificacao_completa.csv`, `02_triagem_decisao.csv`, `03_elegibilidade_eixos_tematicos.csv` e `04_corpus_final_extracao.csv`).

  * `MARCADORES_AUSENTES`: união em minúsculas de `SENTINELAS_NULAS` e `_MARCADORES_AUSENTES_RSL` (`"não informado"`, `"nao informado"`, `"sem resumo"`, `"não disponível"`, `"nao disponivel"`).

  * `COLUNAS_TEXTUAIS_01`: `("string_busca", "autores", "veiculo_publicacao", "doi_ou_url", "resumo", "palavras_chave")`.

  * `ARQUIVOS_FAMILIA_01`: `{"01_identificacao_bruta.csv", "01_identificacao_unica.csv", "01_identificacao_bruta_enriquecido.csv", "01_identificacao_completa.csv"}`.

  * `ALIASES_LEGADOS`: mapeamentos de sinônimos para `tipo`, `origem_dados`, `status_triagem` e colunas binárias (`ativa`, `acesso_restrito`, `aprovado_interseccional`, `aprovado_resolutividade`).

* **Interface de Linha de Comando (`main`):** Aceita `--familia` (`00`, `01`, `02`, `03`, `04`, `all`; padrão `all`), `--sem-backup`, `--dry-run` e `--json`.

## 3. Regras de Processamento e Normalização

Para cada arquivo alvo (filtrado via `_selecionar_arquivos_por_familia(familia)`), `normalizar_arquivo()` aplica o seguinte fluxo:

1. **Resolução de caminho e leitura resiliente (`_resolver_caminho_arquivo` e `ler_csv_robusto`):** Quando `pasta_dados` corresponde a `PASTA_DADOS`, consulta `resolver_recurso_datapackage(nome_recurso, fallback)`; caso contrário, usa `pasta_dados / nome_arquivo`. Se o arquivo não existir, retorna `_resultado_ausente()` com status `"⚠️ Ausente"`. Se existir, lê como `str` testando `("utf-8", "utf-8-sig", "latin-1", "cp1252")` com `sep=None` e `engine="python"`.

2. **Higienização e alinhamento de colunas (`_higienizar_e_alinhar_df`):** Aplica `limpar_texto_bibliografico()` aos nomes de colunas e células, remove linhas totalmente vazias (`""`), alinha o DataFrame à ordem de `schemas_dp[nome_arquivo]` (adicionando colunas ausentes com `""` e mantendo extras ao final) e padroniza `id_ref` (`REFXXX`), `codigo_criterio` (`CIXX`/`CEXX`/`N/A`) e `ano` (`YYYY`/`XXXX`), além de converter marcadores em `MARCADORES_AUSENTES` para `""` nas colunas de `COLUNAS_TEXTUAIS_01`.

3. **Restrições de esquema (`aplicar_regras_schema_df`):** Consulta `obter_restricoes_recurso(nome_recurso)` e normaliza valores segundo `constraints.enum` (usando `normalizar_valor_por_enum()` com `ALIASES_LEGADOS` quando houver), além de aplicar `.upper()` em colunas com `pattern` ancorado em caixa alta sem minúsculas.

4. **Regras por família e ordenação (`_aplicar_regras_familia` e `_ordenar_estavel`):**

   * **Família `00` (`_aplicar_regras_familia_00`):** Padroniza `id_cfg` (`CFGXXX`) e `cfg_key` (`.strip().upper()`) em `00_config_global.csv` e ordena estavelmente (`kind="mergesort"`) por `codigo_criterio`, `id_cfg`, `base_busca` ou `string_busca` conforme o arquivo.

   * **Família `01`:** Padroniza `doi_ou_url` via `normalizar_doi_ou_url()` e contabiliza alterações em `dois_corrigidos`.

   * **Família `02`:** Preenche `status_triagem` vazio com `"Pendente"` e define `motivo_triagem = "N/A"` apenas quando `status_triagem == "Aprovado"` e `motivo_triagem == ""`.

   * **Família `03`:** Substitui `motivo_exclusao_qualitativa` vazio por `"N/A"`.

   * **Ordenação final:** Ordena estavelmente por `id_ref` quando a coluna estiver presente.

5. **Detecção de janela temporal, escrita e alertas (`_detectar_anos_fora_janela`, `salvar_csv_atomico` e `_registrar_alertas_arquivo`):** Identifica anos numéricos de 4 dígitos fora de `[ano_minimo, ano_maximo]`, grava o CSV via `salvar_csv_atomico()` (salvo se `dry_run=True`), gera o relatório em `gerar_log_normalizacao()` e registra alertas de encoding legado ou ano fora da janela em `ResultadoEtapa`.

## 4. Funções e API do Módulo

| Função | Assinatura | Retorno | Descrição | 
| ----- | ----- | ----- | ----- | 
| `carregar_schemas_datapackage` | `(arquivos: tuple[str, ...] = ARQUIVOS_CSV) -> dict[str, list[str]]` | `dict[str, list[str]]` | Carrega a lista ordenada de campos de cada recurso via `obter_esquema_datapackage`. | 
| `aplicar_regras_schema_df` | `(df: pd.DataFrame, nome_recurso: str, logger: logging.Logger) -> pd.DataFrame` | `pd.DataFrame` | Aplica normalização por `enum` e `pattern` conforme `obter_restricoes_recurso`. | 
| `normalizar_ausente` | `(valor: object) -> str` | `str` | Converte valores nulos ou em `MARCADORES_AUSENTES` para `""`. | 
| `ler_csv_robusto` | `(caminho: Path) -> tuple[pd.DataFrame, str]` | `tuple[pd.DataFrame, str]` | Lê CSV como `str` testando codecs UTF-8/Latin-1/CP1252 e separador automático. | 
| `padronizar_id_ref` | `(id_val: str) -> str` | `str` | Formata identificadores numéricos/textuais para `REFXXX`. | 
| `padronizar_id_cfg` | `(id_val: str) -> str` | `str` | Formata identificadores de configuração para `CFGXXX`. | 
| `padronizar_codigo_criterio` | `(cod: str) -> str` | `str` | Padroniza códigos `CI`/`CE` para `CIXX`/`CEXX` ou preserva `N/A`. | 
| `padronizar_ano_coluna` | `(valor: str) -> str` | `str` | Remove `.0` final, trata marcadores sem data como `"XXXX"` e aplica `normalizar_ano`. | 
| `_ordenar_estavel` | `(df: pd.DataFrame, coluna: str) -> pd.DataFrame` | `pd.DataFrame` | Ordena o `DataFrame` por `coluna` usando `mergesort` quando ela existe. | 
| `_aplicar_regras_familia_00` | `(nome_arquivo: str, df: pd.DataFrame) -> pd.DataFrame` | `pd.DataFrame` | Padroniza campos e ordena os datasets da Família `00`. | 
| `_aplicar_regras_familia` | `(nome_arquivo: str, df: pd.DataFrame) -> tuple[pd.DataFrame, int]` | `tuple[pd.DataFrame, int]` | Aplica regras específicas das famílias `00`–`03` e retorna `(df, dois_corrigidos)`. | 
| `_detectar_anos_fora_janela` | `(df: pd.DataFrame, ano_minimo: int, ano_maximo: int) -> list[str]` | `list[str]` | Lista ocorrências `id_ref(ano)` com ano de 4 dígitos fora da janela. | 
| `_resolver_caminho_arquivo` | `(nome_arquivo: str, pasta_dados: Path) -> Path` | `Path` | Resolve o caminho do recurso via `datapackage.json` na pasta padrão ou em `pasta_dados`. | 
| `_higienizar_e_alinhar_df` | `(df: pd.DataFrame, nome_arquivo: str, schemas_dp: dict[str, list[str]]) -> tuple[pd.DataFrame, int, list[str]]` | `tuple[pd.DataFrame, int, list[str]]` | Higieniza textos, remove linhas vazias, alinha colunas e padroniza chaves/ano. | 
| `_resultado_ausente` | `(nome_arquivo: str, pasta_dados: Path, caminho: Path) -> dict[str, Any]` | `dict[str, Any]` | Monta o dicionário de retorno para arquivos ausentes. | 
| `normalizar_arquivo` | `(nome_arquivo: str, schemas_dp: dict[str, list[str]], *, pasta_dados: Path | None = None, ano_minimo: int = ANO_MINIMO_PADRAO, ano_maximo: int = ANO_MAXIMO_PADRAO, dry_run: bool = False, criar_backup: bool = True, logger: logging.Logger | None = None) -> dict[str, Any]` | `dict[str, Any]` | Executa leitura, higienização, regras de esquema/família, ordenação e gravação opcional. | 
| `gerar_log_normalizacao` | `(resultados: list[dict[str, Any]], caminho_log: Path | None = None) -> None` | `None` | Grava atomicamente o relatório Markdown em `caminho_log` (padrão: `ARQUIVO_LOG`). | 
| `_selecionar_arquivos_por_familia` | `(familia: str) -> tuple[str, ...]` | `tuple[str, ...]` | Filtra `ARQUIVOS_CSV` pelo prefixo `<familia>_` ou retorna todos quando `familia == "all"`. | 
| `_registrar_alertas_arquivo` | `(res_arq: dict[str, Any], ano_minimo: int, ano_maximo: int, resultado: ResultadoEtapa, logger: logging.Logger) -> bool` | `bool` | Registra alertas de encoding legado e anos fora da janela; retorna `True` se encoding legado. | 
| `executar` | `(config: ConfigGlobal | None = None, dry_run: bool = False, *, familia: str = "all", criar_backup: bool = True, pasta_dados: Path | None = None, caminho_log: Path | None = None) -> ResultadoEtapa` | `ResultadoEtapa` | Executa a etapa para o escopo informado e retorna `ResultadoEtapa` com métricas e status. | 
| `main` | `() -> None` | `None` | Interpreta argumentos CLI e delega a execução a `executar_cli_etapa`. | 

## 5. Integração com o Pipeline e Outros Módulos

* **Camada compartilhada `base/`:** Consome `ConfigGlobal`, `ResultadoEtapa`, `CodigoRetorno`, `executar_cli_etapa`, `obter_logger`, `registrar_separador_etapa`, `limpar_texto_bibliografico`, `normalizar_ano`, `normalizar_doi_ou_url`, `normalizar_valor_por_enum`, `obter_esquema_datapackage`, `obter_restricoes_recurso`, `resolver_recurso_datapackage`, `salvar_csv_atomico`, `salvar_texto_atomico` e `_e_nulo`.

* **Orquestração e validação:** Integra-se ao contrato de etapas do pipeline (`exec/executar_pipeline_01.py`, `exec/executar_pipeline.py.py`, `executar_pipeline.py`) e prepara os datasets das famílias `00`–`04` para etapas subsequentes de deduplicação, enriquecimento, sincronização (`sincronizar_metadados_derivados.py`) e auditoria de integridade (`validar_dados.py`).

## 6. Histórico de Alterações

| Versão | Data | Autor | Descrição | 
| ----- | ----- | ----- | ----- | 
| `0.1` | — | — | Documentação inicial do script `normalizar_csv.py`. | 
| `0.2` | `2026-12-14` | Assistente | Atualização técnica alinhada ao código-fonte atual e ao contexto em `CONTEXTO.local_19.md`. | 
