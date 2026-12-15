# Documentação Técnica — `base/logger.py`

## 1. Visão Geral e Propósito

O módulo `base/logger.py` integra a camada de infraestrutura compartilhada (`base/`) do pipeline da Revisão Sistemática da Literatura (**RSL / PRISMA**). Ele centraliza e padroniza o logging da aplicação sob o namespace raiz `rsl` (`rsl.<etapa>` ou `rsl.<familia>.<etapa>`), garantindo saída simultânea e segura em dois destinos:

1. **Console (`sys.stderr`)**: exibição legível e concisa para acompanhamento interativo, com cores ANSI opcionais e isolamento de `sys.stdout` para não contaminar payloads emitidos com `--json`.
2. **Arquivo rotativo (`logs/pipeline.log`)**: registro persistente em UTF-8 com timestamps em UTC, rotação automática por tamanho (`RotatingFileHandler`) e retenção de backups, útil para auditoria e diagnóstico com tracebacks completos.

---

## 2. Governança, Variáveis de Ambiente e Constantes

A configuração do logger é orientada por variáveis de ambiente / `00_config_global.csv` e sincronizada por `threading.RLock`:

| Chave / Constante | Significado | Padrão |
| :--- | :--- | :--- |
| `LOG_NIVEL_CONSOLE` | Nível mínimo exibido no `sys.stderr` | `INFO` |
| `LOG_NIVEL_ARQUIVO` | Nível mínimo gravado em `logs/pipeline.log` | `DEBUG` |
| `LOG_ARQUIVO_MAX_BYTES` | Limite em bytes antes da rotação do arquivo | `5242880` (5 MB) |
| `LOG_ARQUIVO_BACKUPS` | Quantidade de arquivos rotacionados mantidos | `3` |
| `NO_COLOR` | Quando definido, desativa sequências ANSI no console | Não definido |

Constantes internas relevantes no módulo:

* `_DIRETORIO_BASE`: `Path(__file__).resolve().parents[2]`
* `_PASTA_LOGS`: `_DIRETORIO_BASE / "logs"`
* `ARQUIVO_PIPELINE_LOG`: `_PASTA_LOGS / "pipeline.log"`
* `_LOGGER_RAIZ_NOME`: `"rsl"`

---

## 3. Formatadores e Funções Auxiliares

### 3.1. Formatadores de Log

* **`_FormatadorUTC(logging.Formatter)`**
  * Força os carimbos de data/hora para **UTC** atribuindo `converter = time.gmtime`.
* **`_FormatadorConsole(logging.Formatter)`**
  * Formata registros com o padrão `[%(asctime)s] [%(levelname)-7s] [%(etapa_curta)s] %(message)s` (`datefmt="%H:%M:%S"`).
  * Deriva `etapa_curta` removendo o prefixo `rsl.` quando o nome do logger pertence à hierarquia `rsl.*`.
  * Aplica códigos de cor ANSI (`DEBUG` ciano, `INFO` verde, `WARNING` amarelo, `ERROR` vermelho, `CRITICAL` vermelho negrito) quando `usar_cores=True`.

### 3.2. Funções Utilitárias

* **`_parse_nivel(valor: str | int | None, padrao: int) -> int`**
  * Aceita um inteiro ou nome de nível (como `"INFO"`, `"DEBUG"`, `"WARNING"`, `"ERROR"`, `"CRITICAL"`), retornando `padrao` se for `None`, vazio ou inválido.
* **`_suporta_ansi(stream: TextIO) -> bool`**
  * Retorna `False` se `NO_COLOR` estiver ativo ou se `stream.isatty()` não for verdadeiro / falhar.

---

## 4. API Pública do Módulo

### 4.1. `inicializar_logging(...) -> logging.Logger`

Configura de forma idempotente os handlers do logger raiz `rsl` (protegida por `_LOCK_CONFIG`):

* **Parâmetros**: `arquivo_log`, `nivel_console`, `nivel_arquivo`, `max_bytes`, `backup_count` e `forcar_reconfiguracao`.
* Define o nível do logger raiz como `min(lvl_console, lvl_arquivo)` e `propagate = False`.
* Cria o `StreamHandler` em `sys.stderr` e o `RotatingFileHandler` em UTF-8.
* Em caso de `OSError` ao abrir o arquivo de log (ex.: sistema de arquivos somente-leitura), registra um aviso no console e mantém a operação sem interromper o pipeline.
* Eleva para `logging.WARNING` os loggers ruidosos `"urllib3"`, `"requests"` e `"charset_normalizer"`.

### 4.2. `obter_logger(etapa: str, familia: str | None = None, nivel_console: str | int | None = None) -> logging.Logger`

Retorna um logger filho na hierarquia do projeto:

* Garante a inicialização via `inicializar_logging(nivel_console=nivel_console)`.
* Remove o sufixo `.py` de `etapa` e monta o nome como `rsl.<familia>.<etapa_limpa>` (quando `familia` é informada) ou `rsl.<etapa_limpa>`.
* Se `nivel_console` for passado, ajusta o nível do handler de console e do logger raiz conforme necessário.

### 4.3. `configurar_modo_json(ativo: bool = True) -> None`

Ajusta o nível do handler de console para evitar que mensagens informativas poluam a saída estruturada em execuções com `--json`:

* Quando `ativo=True`, restringe o handler de console a `logging.ERROR`.
* Quando `ativo=False`, restaura o nível de `LOG_NIVEL_CONSOLE` (padrão `INFO`).

### 4.4. `registrar_separador_etapa(logger: logging.Logger, titulo: str, dry_run: bool = False) -> None`

Emite um bloco visual de 68 caracteres `=` com o título da etapa no nível `INFO`, prefixando `"[DRY-RUN] "` quando `dry_run=True`.

---

## 5. Exemplos de Uso no Pipeline

Conforme o mapa do repositório (`CONTEXTO.local_24.md`), `obter_logger`, `configurar_modo_json`, `registrar_separador_etapa` e `ARQUIVO_PIPELINE_LOG` são reexportados em `base/__init__.py` e consumidos pelas etapas executáveis e orquestradores (como `enriquecer_metadados.py`, `verificar_links.py`, `validar_dados.py` e `exec/executar_pipeline_01.py`):

```python
from base import (
    configurar_modo_json,
    obter_logger,
    registrar_separador_etapa,
)

# Em execuções CLI com saída JSON estruturada no stdout:
configurar_modo_json(ativo=True)

logger = obter_logger("enriquecer_metadados", familia="01")
registrar_separador_etapa(logger, "Enriquecimento de Metadados", dry_run=False)

logger.info("Iniciando consulta em cascata...")
try:
    ...
except Exception:
    logger.exception("Falha inesperada durante o enriquecimento")
```