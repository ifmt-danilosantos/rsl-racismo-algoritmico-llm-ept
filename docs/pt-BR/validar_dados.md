# Documentação Técnica — `validar_dados.py`

## 1. Visão Geral e Papel na Arquitetura RSL/PRISMA

O módulo `validar_dados.py` (mapeado no contexto estático em `scripts/validar_dados.py`, com `2051` linhas) atua como auditor de qualidade, integridade referencial, consistência do fluxo PRISMA 2020 e conformidade FAIR (`datapackage.json`) das bases da Revisão Sistemática da Literatura (RSL) sobre racismo algorítmico e LLMs.

Ele implementa o contrato padrão `EtapaPipeline` (`executar(config, dry_run) -> ResultadoEtapa`) e o sistema unificado de logging (`obter_logger`), podendo ser invocado diretamente via CLI, como `EtapaPipeline` ou por orquestradores (como as etapas 1 e 10 da Família 01 em `exec/executar_pipeline_01.py`).

### Modos de Operação e Escopos

A execução combina um **escopo cumulativo de famílias** (`--familia`: `00`, `01`, `02`, `03`, `04` ou `all`) com o modo **pós-enriquecimento** (`--pos-enriquecimento`):

| Regime | Flag / Parâmetro | Comportamento frente a Artefatos Derivados (`01_identificacao_unica`, `01_deduplicacao_log`, `01_identificacao_bruta_enriquecido`, `01_identificacao_completa`) e Sincronismo com `02` |
| :--- | :--- | :--- |
| **Portão de Entrada** (Padrão) | `pos_enriquecimento=False` | Tolera artefatos derivados ainda não gerados ou com IDs pendentes de sincronização/propagação para `02_triagem_decisao.csv`, registrando alertas não-bloqueantes. |
| **Pós-Enriquecimento** (Estrito) | `--pos-enriquecimento` (`pos_enriquecimento=True`) | Exige a existência e o sincronismo dos artefatos derivados da Família `01` e a cobertura completa da base canônica em `02_triagem_decisao.csv`, tratando lacunas ou dessincronizações como erros bloqueantes. |

---

## 2. Códigos de Retorno (`CodigoRetorno`)

Conforme `base/etapa_protocolo.py` e `_finalizar_resultado(...)`:

* `0` (`CodigoRetorno.SUCESSO`): Nenhuma inconsistência estrutural, referencial ou de alerta foi encontrada no escopo.
* `1` (`CodigoRetorno.ERRO` / `CodigoRetorno.ERRO_BLOQUEANTE`): Um ou mais erros críticos foram detectados (arquivos obrigatórios ausentes/ilegíveis, violação de esquema/restrições, quebra de chaves estrangeiras ou inconsistência de partição).
* `2` (`CodigoRetorno.ALERTA_NAO_BLOQUEANTE`): Zero erros bloqueantes, mas há avisos de atenção (ex.: artefatos derivados pendentes no portão de entrada, anos fora da janela `ANO_MINIMO_VALIDO`–`ANO_MAXIMO_VALIDO`, mojibake, tags HTML/JATS, DOIs não canonicalizados ou campos vazios em `03`/`04`).

---

## 3. Inventário de Datasets e Recursos Auditados

Os caminhos são resolvidos via `resolver_recurso_datapackage` quando `diretorio_dados == "dados"`, ou diretamente em `base_dir` caso contrário:

### 3.1. Datasets Obrigatórios por Família (`ORDEM_FAMILIAS = ("00", "01", "02", "03", "04")`)

* **Família `00`:**
  * `config_global` (`00_config_global.csv`)
  * `criterios` (`00_criterios_inclusao_exclusao.csv`)
  * `bases` (`00_base_busca.csv`)
  * `strings` (`00_string_busca.csv`)
* **Família `01`:**
  * `identificacao` (`01_identificacao_bruta.csv`)
* **Família `02`:**
  * `triagem` (`02_triagem_decisao.csv`)
* **Família `03`:**
  * `elegibilidade` (`03_elegibilidade_eixos_tematicos.csv`)
* **Família `04`:**
  * `corpus` (`04_corpus_final_extracao.csv`)

### 3.2. Artefatos Derivados da Família `01` (Quando `"01"` Está no Escopo)

* `unica` (`01_identificacao_unica.csv`)
* `dedup_log` (`01_deduplicacao_log.csv`)
* `enriquecido` (`01_identificacao_bruta_enriquecido.csv`)
* `completa` (`01_identificacao_completa.csv`)

---

## 4. Regras de Validação Implementadas

### 4.1. Conformidade FAIR (`datapackage.json`)
* Carrega `datapackage.json` via `carregar_datapackage()` e verifica a existência de `resources`.
* Para cada recurso pertencente ao escopo cumulativo, checa a existência do arquivo CSV e compara a lista ordenada de campos do schema (`obter_esquema_datapackage` / `schema.fields`) com o cabeçalho do CSV. Divergências em `01_identificacao_bruta_enriquecido.csv` ou `01_identificacao_completa.csv` viram aviso quando `pos_enriquecimento=False` e erro quando `pos_enriquecimento=True`.
* Aplica `validar_constraints_recurso(...)` (`required`, `enum` e `pattern` extraídos via `obter_restricoes_recurso`) aos datasets carregados mapeados em `MAPA_DATASET_RECURSO`.
* Emite aviso para arquivos `*.csv` presentes no diretório inspecionado (exceto prefixo `resumo_`) que não constam em `datapackage.json`.

### 4.2. Configuração Global e Família `00`
* **`00_config_global.csv`:** Exige colunas `id_cfg`, `cfg_key` e `cfg_value`; valida formato de `id_cfg` (`^CFG[0-9]{3,}$` quando não há `pattern` no datapackage) e `cfg_key` (`^[A-Z0-9_]+$`), não-nulidade de `cfg_value` e unicidade de `id_cfg` e `cfg_key`.
* **Família `00`:** Valida não-nulidade e unicidade de `codigo_criterio` em `00_criterios_inclusao_exclusao.csv`, `base_busca` em `00_base_busca.csv` e `string_busca` em `00_string_busca.csv`, além de exigir `expressao_booleana` preenchida em `00_string_busca.csv`.

### 4.3. Família `01` (`01_identificacao_bruta.csv` e Derivados)
* Valida `id_ref` (padrão `^REF[0-9]{3,}$` quando não coberto por `pattern`), obrigatoriedade de `base_busca` e `titulo`, e chaves estrangeiras `base_busca -> 00_base_busca` e `string_busca -> 00_string_busca` (quando `string_busca` não está vazia).
* Valida `ano` (`^([0-9]{4}|XXXX)$`, tolerando sufixo `.0+` apenas em `pos_enriquecimento=False`) e sinaliza em `avisos` anos fora do intervalo `ano_minimo`–`ano_maximo` (lidos de `config.get_int("ANO_MINIMO_VALIDO", 2000)` e `config.get_int("ANO_MAXIMO_VALIDO", 2026)`).
* Acumula contagem por `origem_dados` e alerta sobre possível *mojibake* via `reparar_mojibake`.
* Exige pareamento entre `01_identificacao_unica.csv` e `01_deduplicacao_log.csv` (se um existir, o outro também deve existir).
* Verifica consistência da deduplicação: ausência de interseção entre `id_ref_duplicado` e `id_ref_canonico`, inexistência de IDs do log fora da base bruta, ausência de duplicados em `01_identificacao_unica.csv` e fechamento da união $IDs_{\text{única}} \cup IDs_{\text{duplicados}} = IDs_{\text{bruta}}$ quando `dedup_log` existe.
* Verifica sincronismo de `id_ref` entre a base canônica da Família `01` e `01_identificacao_bruta_enriquecido.csv` / `01_identificacao_completa.csv` (aviso se `pos_enriquecimento=False`; erro se `pos_enriquecimento=True`).
* Audita derivados (`01_identificacao_bruta_enriquecido.csv` e `01_identificacao_completa.csv`) quanto a anos fora da janela, tags HTML/JATS residuais (`limpar_texto_bibliografico`), *mojibake* (`reparar_mojibake`) e DOIs crus fora da forma canônica `https://doi.org/...` (`PADRAO_DOI_CRU`, `extrair_doi_puro`, `normalizar_doi_ou_url`).

### 4.4. Famílias `02`, `03` e `04`
* **Família `02` (`02_triagem_decisao.csv`):** Valida `id_ref`, bloqueia IDs que constam em `ids_duplicados_log` ou que não pertencem a `ids_base_canonica`, trata IDs canônicos ausentes em `02` como aviso (pré-enriquecimento) ou erro (`pos_enriquecimento=True`), e exige `codigo_criterio` válido em `codigos_validos` para registros com `status_triagem != "Pendente"`. Calcula métricas de `excluidos` (`"Excluído"`, `"Duplicado"`) e `pendentes` (`"Pendente"`).
* **Família `03` (`03_elegibilidade_eixos_tematicos.csv`):** Valida `id_ref` e verifica simetria entre registros `"Aprovado"` em `02_triagem_decisao.csv` e os registros presentes em `03_elegibilidade_eixos_tematicos.csv`.
* **Família `04` (`04_corpus_final_extracao.csv`):** Valida `id_ref` e verifica que não haja registros em `04_corpus_final_extracao.csv` ausentes em `03_elegibilidade_eixos_tematicos.csv`.
* **Completude `03` e `04`:** Registra avisos para campos vazios ou sentinela (`_esta_vazio_ou_sentinela`) em `decisao_elegibilidade`, `status_elegibilidade` e `eixo_tematico` (Família `03`) e nas demais colunas de `04_corpus_final_extracao.csv`.

---

## 5. Interface de Linha de Comando (CLI) e Funções Principais

### Parâmetros CLI (`main()`)

| Parâmetro CLI | Tipo / Comportamento | Padrão | Descrição |
| :--- | :--- | :--- | :--- |
| `--diretorio-dados` | `str` | `"dados"` | Diretório relativo a `DIRETORIO_RAIZ` ou caminho absoluto dos CSVs. |
| `--familia` | Escolha em `["00", "01", "02", "03", "04", "all"]` | `"all"` | Escopo cumulativo da validação até a família indicada. |
| `--pos-enriquecimento` | Flag (`action="store_true"`) | `False` | Exige sincronização de derivados e cobertura pós-enriquecimento. |
| `--dry-run` | Flag (`action="store_true"`) | `False` | Executa em memória sem gravar o relatório em disco. |
| `--json` | Flag (`action="store_true"`) | `False` | Emite o resultado estruturado via `executar_cli_etapa`. |

### Funções Principais e Wrapper Legado

* `executar(config=CONFIG, dry_run=False, *, diretorio_dados="dados", familia="all", pos_enriquecimento=False, caminho_relatorio=None) -> ResultadoEtapa`: executa a validação completa e retorna o envelope `ResultadoEtapa` (registrando o caminho do relatório em `artefatos_gerados` quando `not dry_run`).
* `validar_repositorio(diretorio_dados="dados", familia="all", pos_enriquecimento=False) -> None`: função de compatibilidade legada que chama `executar(..., dry_run=False)` e encerra o processo com `sys.exit(int(res.codigo_retorno))`.
* `gravar_relatorio(...) -> None`: persiste atomicamente o relatório em Markdown (`ARQUIVO_LOG`, padrão `logs/relatorio_validacao.md`, via `salvar_texto_atomico`), contendo inventário de datasets, resumo PRISMA, distribuição por origem dos dados brutos e diagnóstico de erros e avisos.