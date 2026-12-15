# Documentação Técnica — `executar_pipeline.py`

## 1. Visão Geral e Papel na Arquitetura RSL/PRISMA

O script enviado (`executar_pipeline.py_2.py`, mapeado em `CONTEXTO.local_22.md` como `exec/executar_pipeline.py.py`) atua como um **orquestrador unificado por família de dados (`01` a `04` ou `todas`) ou etapa isolada** para o pipeline da Revisão Sistemática da Literatura (RSL).

Ele permite coordenar a execução de etapas selecionadas com suporte a modo de simulação (`--dry-run`), arquivo de configuração alternativo (`--config`) e continuidade opcional após falha (`--continuar-em-erro`), retornando um código inteiro de saída compatível com `CodigoRetorno`.

> **Nota de contexto e aderência ao repositório:** No `CONTEXTO.local_22.md`, existem outros orquestradores em `scripts/` (como `executar_pipeline.py` na raiz de `scripts/` e `exec/executar_pipeline_01.py`), além de módulos como `base/logger.py` (que expõe `inicializar_logging` e `obter_logger`). O código deste script importa `configurar_logger` de `base` e define `CATALOGO_ETAPAS` com `01_enriquecer_metadados` (`enriquecer_metadados`) e placeholders (`processar_familia_02`, `processar_familia_03`, `consolidar_analise`), os quais merecem atenção durante a integração final com os módulos existentes em `scripts/`.

## 2. Estruturas de Dados e Catálogo de Etapas

### 2.1. `EtapaPipeline` (`@dataclass(frozen=True)`)

Representa uma etapa executável vinculada a uma família de dados:

* `chave: str` — Identificador único da etapa no catálogo.
* `modulo: str` — Nome do módulo Python importável que deve expor uma função chamável `executar`.
* `familia: str` — Código da família de dados (`01` a `04`).
* `descricao: str` — Resumo funcional da etapa executada.

### 2.2. `ResultadoOrquestracao` (`@dataclass`)

Consolida o desfecho da execução orquestrada:

* `codigo_retorno: CodigoRetorno` — Código de saída consolidado (`CodigoRetorno.SUCESSO` ou `CodigoRetorno.ERRO_BLOQUEANTE`).
* `resultados_etapas: dict[str, Any]` — Mapeia `chave` da etapa ao objeto retornado por `modulo.executar(...)` (ou `None` em falhas de importação/assinatura).
* `erros: list[str]` — Lista de mensagens de erro acumuladas ao longo da execução.

### 2.3. `CATALOGO_ETAPAS` e `FAMILIAS_VALIDAS`

* `FAMILIAS_VALIDAS`: `("01", "02", "03", "04")`.
* `CATALOGO_ETAPAS`: tupla ordenada com as etapas declaradas:
  1. `01_enriquecer_metadados` $\rightarrow$ módulo `enriquecer_metadados` (família `01`).
  2. `02_processar_familia_02` $\rightarrow$ módulo `processar_familia_02` (família `02`).
  3. `03_processar_familia_03` $\rightarrow$ módulo `processar_familia_03` (família `03`).
  4. `04_consolidar_analise` $\rightarrow$ módulo `consolidar_analise` (família `04`).

## 3. Seleção, Execução de Módulos e Fluxo de Orquestração

### 3.1. Filtragem por Família e Etapa (`selecionar_etapas`)

* Aceita `familia` como `"todas"` (retorna todas as etapas de `CATALOGO_ETAPAS` em ordem) ou um código de família (`"01"`..`"04"`, normalizado com `.zfill(2)`).
* Caso `etapa` seja informada, filtra os itens selecionados verificando se `etapa.strip()` corresponde a `item.chave` ou `item.modulo`.
* Levanta `ValueError` se a família for inválida ou se a etapa não for encontrada para a família informada.

### 3.2. Importação e Invocação da Etapa (`_executar_etapa_modulo`)

1. Importa o módulo via `importlib.import_module(etapa.modulo)`. Se ocorrer `ModuleNotFoundError`, registra erro no logger e retorna `(False, None, msg)`.
2. Verifica se `getattr(modulo, "executar", None)` é chamável. Se não for, registra erro e retorna `(False, None, msg)`.
3. Invoca `fn_executar(config=config, dry_run=dry_run)` e lê `getattr(resultado, "codigo_retorno", CodigoRetorno.SUCESSO)`.
4. Se `codigo != CodigoRetorno.SUCESSO`, registra erro no logger e retorna `(False, resultado, msg)`; caso contrário, retorna `(True, resultado, None)`.

### 3.3. Coordenação da Rodada (`executar_orquestracao`)

* Inicializa o logger (`configurar_logger("orquestrador_pipeline")`) e resolve a lista de etapas via `selecionar_etapas`. Em caso de `ValueError`, retorna `ResultadoOrquestracao` com `CodigoRetorno.ERRO_BLOQUEANTE`.
* Instancia `ConfigGlobal(config_path or (_SCRIPTS_DIR / "00_config_global.csv"))`.
* Itera pelas etapas selecionadas, executando `_executar_etapa_modulo`:
  * Armazena cada retorno em `resumo.resultados_etapas[item.chave]`.
  * Em falha, anexa o erro a `resumo.erros`, define `resumo.codigo_retorno = CodigoRetorno.ERRO_BLOQUEANTE` e interrompe o laço a menos que `continuar_em_erro=True`.

## 4. Interface de Linha de Comando (CLI)

| Flag | Tipo | Padrão | Descrição |
| :--- | :--- | :--- | :--- |
| `--familia` | `str` (`choices=["01", "02", "03", "04", "todas"]`) | `"todas"` | Seleciona a família de dados a executar ou `"todas"`. |
| `--etapa` | `str` | `None` | Filtra por uma etapa específica (`chave` ou `modulo` dentro da família escolhida). |
| `--config` | `Path` | `None` | Caminho alternativo para `00_config_global.csv` (se omitido, usa `_SCRIPTS_DIR / "00_config_global.csv"`). |
| `--dry-run` | `bool` (`action="store_true"`) | `False` | Repassa `dry_run=True` às etapas sem persistir artefatos finais. |
| `--continuar-em-erro` | `bool` (`action="store_true"`) | `False` | Prossegue para as próximas etapas mesmo após falha de uma etapa. |

```bash
# Executa todas as etapas do catálogo
python executar_pipeline.py

# Executa apenas a etapa de enriquecimento da família 01 em modo simulação
python executar_pipeline.py --familia 01 --etapa 01_enriquecer_metadados --dry-run

# Executa a família 01 continuando mesmo se uma etapa falhar
python executar_pipeline.py --familia 01 --continuar-em-erro
```