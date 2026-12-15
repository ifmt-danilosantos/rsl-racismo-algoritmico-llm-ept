# Documentação Técnica — `base/manifesto_execucao.py`

## 1. Visão Geral e Propósito (Auditoria e Reprodutibilidade FAIR)

O módulo `base/manifesto_execucao.py` faz parte da camada de infraestrutura compartilhada (`base/`) do pipeline da Revisão Sistemática da Literatura (RSL / PRISMA). Ele é responsável por construir e persistir o **Manifesto de Execução** em JSON (`logs/manifesto_execucao.json` por padrão), promovendo rastreabilidade, auditoria e reprodutibilidade segundo os princípios **FAIR**.

A cada rodada orquestrada, o módulo consolida:

* Identificador único da execução (`execucao_id` via `uuid.uuid4()`) e marcas temporais em UTC (`inicio_utc`, `fim_utc` e `duracao_total_segundos`).
* Parâmetros de linha de comando (`argumentos_cli`) e modo/contexto da execução.
* Snapshot inicial de `00_config_global.csv` (`CONFIG.todas()` ou dicionário fornecido) capturado antes de qualquer mutação nos artefatos.
* Metadados do ambiente de execução (versão e implementação do Python, executável, sistema operacional, arquitetura e versões de pacotes rastreados).
* Inventário de artefatos de entrada (incluindo automaticamente `datapackage.json`) e de saída, com digest SHA-256, tamanho em bytes e timestamp de modificação em UTC.
* Histórico de etapas executadas ou ignoradas e retenção de histórico de rodadas anteriores (`limite_historico`).

## 2. Constantes e Funções Auxiliares

### 2.1. Constantes de Módulo

* `ARQUIVO_MANIFESTO_PADRAO: Path` — Caminho padrão do manifesto (`PASTA_LOGS / "manifesto_execucao.json"`).
* `PACOTES_RASTREADOS: tuple[str, ...]` — Tupla de dependências verificadas no ambiente: `("pandas", "requests", "matplotlib", "seaborn", "numpy", "frictionless")`.

### 2.2. Funções Utilitárias

* **`calcular_sha256_arquivo(caminho: Path) -> str | None`**
  * Lê o arquivo em modo binário (`"rb"`) em blocos de `65536` bytes (64 KiB) para calcular o hash SHA-256 em minúsculas.
  * Retorna `None` caso o caminho não exista ou não seja um arquivo regular.

* **`_caminho_relativo_seguro(caminho: Path) -> str`**
  * Converte o `Path` para caminho relativo a `DIRETORIO_RAIZ` em formato POSIX (`as_posix()`).
  * Se o caminho estiver fora da árvore do repositório (`ValueError`), retorna o próprio caminho convertido em POSIX.

* **`coletar_inventario_arquivos(caminhos: list[Path] | tuple[Path, ...]) -> list[dict[str, Any]]`**
  * Deduplica caminhos normalizados preservando a ordem da primeira ocorrência.
  * Para cada item, monta um dicionário com `caminho`, `existe`, `sha256`, `tamanho_bytes` e `modificado_utc` (formato `%Y-%m-%dT%H:%M:%SZ` quando existente, ou `None` quando ausente).

* **`coletar_ambiente_execucao() -> dict[str, Any]`**
  * Coleta `python_versao`, `python_implementacao`, `executavel`, `sistema_operacional`, `arquitetura` e o dicionário `dependencias` usando `importlib.metadata.version` (registrando `"nao_instalado"` em caso de `metadata.PackageNotFoundError`).

## 3. Classe `ManifestoExecucao`

Responsável pelo ciclo de vida e pela escrita atômica do manifesto em JSON.

### 3.1. Inicialização (`__init__`)

```python
ManifestoExecucao(
    familia: str,
    orquestrador: str,
    argumentos_cli: dict[str, Any] | None = None,
    caminho_manifesto: Path = ARQUIVO_MANIFESTO_PADRAO,
    config_snapshot: dict[str, str] | None = None,
)
```

* Gera `execucao_id` (UUID v4) e captura `_inicio_dt` / `inicio_utc` em UTC.
* Captura `_snapshot_config` a partir de `config_snapshot` ou `CONFIG.todas()` antes de eventuais alterações em disco.
* Coleta `_ambiente` e inicializa as listas internas `_entradas`, `_saidas` e `_etapas`.

### 3.2. Registro de Dados e Etapas

* **`registrar_entradas(arquivos: list[Path] | tuple[Path, ...]) -> None`**
  * Prepend-inclui `DATAPACKAGE_PATH` junto a `arquivos` e popula `self._entradas` via `coletar_inventario_arquivos`.

* **`registrar_etapa(chave: str, nome: str, status: str, codigo_retorno: int, duracao_segundos: float) -> None`**
  * Anexa a `self._etapas` um registro contendo `chave`, `nome`, `status`, `codigo_retorno` e `duracao_segundos` arredondado a 3 casas decimais.

* **`registrar_saidas(arquivos: list[Path] | tuple[Path, ...]) -> None`**
  * Popula `self._saidas` via `coletar_inventario_arquivos` para os artefatos produzidos ou atualizados.

### 3.3. Consolidação e Persistência (`finalizar_e_salvar`)

```python
finalizar_e_salvar(
    status_geral: str,
    limite_historico: int = 50,
) -> dict[str, Any]
```

* Calcula `fim_utc` e `duracao_total_segundos` (arredondado a 3 casas decimais) e monta `registro_rodada`.
* Estrutura o documento JSON com `"schema_version": "1.0.0"`, `"ultima_execucao"` e `"historico_execucoes"`.
* Se `caminho_manifesto` já existir e contiver JSON válido, reaproveita `historico_execucoes` (tolerando `json.JSONDecodeError` e `OSError`), anexa `registro_rodada` e aplica o corte `[-limite_historico:]` quando `limite_historico > 0`.
* Persiste o JSON formatado (`indent=2`, `ensure_ascii=False`) por meio de `salvar_texto_atomico`.

## 4. Fluxo de Uso no Pipeline

No contexto do repositório (`CONTEXTO.local_23.md`), `ManifestoExecucao` é reexportado em `base/__init__.py` e utilizado por orquestradores como `exec/executar_pipeline_01.py` para registrar o ciclo completo da rodada:

```python
from pathlib import Path
from base import ManifestoExecucao, PASTA_DADOS

manifesto = ManifestoExecucao(
    familia="01",
    orquestrador="executar_pipeline_01.py",
    argumentos_cli={"dry_run": False, "offline": False},
)

manifesto.registrar_entradas([PASTA_DADOS / "01_identificacao_bruta.csv"])
manifesto.registrar_etapa(
    chave="deduplicar",
    nome="deduplicar_identificacao",
    status="SUCESSO",
    codigo_retorno=0,
    duracao_segundos=1.234,
)
manifesto.registrar_saidas([PASTA_DADOS / "01_identificacao_unica.csv"])

registro_final = manifesto.finalizar_e_salvar(status_geral="SUCESSO")
```