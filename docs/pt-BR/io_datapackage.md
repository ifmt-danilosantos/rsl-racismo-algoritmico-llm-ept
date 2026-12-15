# Documentação Técnica — `base/io_datapackage.py`

## 1. Visão Geral e Propósito

O módulo `base/io_datapackage.py` reúne primitivas compartilhadas de infraestrutura para leitura de esquemas Frictionless (`datapackage.json`), resolução de recursos e restrições de domínio, além de escrita atômica de arquivos com controle de snapshots pré-escrita no pipeline da Revisão Sistemática da Literatura (**RSL / PRISMA**).

Entre suas responsabilidades centrais estão:

* Gerenciar snapshots históricos datados em `dados/.historico/` (`PASTA_HISTORICO_DADOS`) com deduplicação por hash SHA-256 e política de retenção (`max_versoes`), permitindo inspeção e restauração da versão mais recente.

* Realizar escrita atômica de DataFrames CSV (`salvar_csv_atomico`) e conteúdos textuais (`salvar_texto_atomico`) via arquivo temporário no mesmo diretório e substituição via `os.replace`, removendo temporários em caso de falha.

* Ler e resolver recursos, esquemas e restrições (`constraints` de `schema.fields`, incluindo `enum`, `pattern`, `required`, além de metadados `_type` e `_format`) declarados no `datapackage.json`.

* Padronizar valores brutos contra listas permitidas de `enum` (`normalizar_valor_por_enum`) com suporte a correspondência exata, comparação normalizada (sem acentos, em minúsculas e com espaços colapsados via `_chave_canonica`) e mapas de `aliases`.

## 2. Snapshots Pré-Escrita e Persistência Atômica

* `_hash_rapido(caminho: Path) -> str`: lê `caminho` em blocos de `65536` bytes e retorna o digest hexadecimal SHA-256 em letras minúsculas.

* `criar_snapshot_pre_escrita(destino: Path, pasta_historico: Path = PASTA_HISTORICO_DADOS, max_versoes: int = BACKUP_PRE_ESCRITA_MAX_VERSOES, pasta_dados: Path | None = None, *, ativo: bool | None = None, arquivos_permitidos: set[str] | frozenset[str] | None = None) -> Path | None`:

  * Verifica se o recurso está habilitado (`BACKUP_PRE_ESCRITA_ATIVO` ou `ativo`), `max_versoes > 0`, `destino` existe e é arquivo regular, reside em `pasta_dados` (padrão `PASTA_DADOS`) e consta em `arquivos_permitidos` (padrão `BACKUP_PRE_ESCRITA_ARQUIVOS`).

  * Compara tamanho e `_hash_rapido` com o último snapshot existente (ordenado por `st_mtime`); se forem idênticos, retorna `None` sem criar cópia duplicada.

  * Grava o snapshot `<stem>_<YYYYMMDDTHHMMSS_ffffffZ><suffix>` em `pasta_historico` com `shutil.copy2` e remove versões excedentes além de `max_versoes`.

* `salvar_csv_atomico(df: pd.DataFrame, destino: Path, criar_backup: bool = True) -> None`: cria `destino.parent`, chama `criar_snapshot_pre_escrita(destino)` quando `criar_backup` é `True`, escreve o CSV em UTF-8 (`index=False`) em arquivo temporário e aplica `os.replace`.

* `salvar_texto_atomico(conteudo: str, destino: Path, encoding: str = "utf-8") -> None`: cria `destino.parent`, escreve `conteudo` em arquivo temporário com `encoding` e aplica `os.replace`.

* `listar_snapshots(nome_arquivo: str, pasta_historico: Path = PASTA_HISTORICO_DADOS) -> list[Path]`: retorna os snapshots de `nome_arquivo` ordenados por `st_mtime` ascendente (ou `[]` se `pasta_historico` não existir).

* `restaurar_ultimo_snapshot(nome_arquivo: str, pasta_dados: Path = PASTA_DADOS, pasta_historico: Path = PASTA_HISTORICO_DADOS) -> Path`: copia o snapshot mais recente de `pasta_historico` para `pasta_dados / nome_arquivo` via `shutil.copy2` e retorna o caminho do snapshot; levanta `FileNotFoundError` se não houver snapshots disponíveis.

## 3. Leitura do `datapackage.json` e Resolução de Recursos / Esquemas

* `carregar_datapackage(datapackage_path: Path | None = None) -> dict[str, Any]`: carrega e decodifica o JSON em `datapackage_path` ou `DATAPACKAGE_PATH`; levanta `FileNotFoundError` se o arquivo não existir.

* `obter_recurso_datapackage(nome_recurso: str, datapackage_path: Path | None = None) -> dict[str, Any] | None`: busca em `resources` o item cujo `name` seja igual a `nome_recurso`.

* `resolver_recurso_datapackage(nome_recurso: str, fallback: Path | None = None, datapackage_path: Path | None = None, diretorio_raiz: Path | None = None) -> Path`:

  * Resolve `(raiz / recurso["path"]).resolve()` quando o recurso possui `path`.

  * Se o recurso não for encontrado ou não tiver `path`, retorna `fallback.resolve()` quando fornecido ou `(raiz / "dados" / f"{nome_recurso}.csv").resolve()`.

  * Caso `carregar_datapackage` levante `FileNotFoundError`, retorna `fallback.resolve()` se houver `fallback` ou propaga `FileNotFoundError`.

* `obter_esquema_datapackage(nome_recurso: str, datapackage_path: Path | None = None) -> list[str]`: retorna a lista ordenada de `name` em `schema.fields` do recurso, ou `[]` se inexistente.

## 4. Regras de Domínio e Constraints Dirigidas pelo `datapackage.json`

* `_chave_canonica(texto: str) -> str`: colapsa espaços consecutivos, aplica `remover_acentos` (de `base.matching_bibliografico`) e converte para minúsculas.

* `obter_restricoes_recurso(nome_recurso: str, datapackage_path: Path | None = None) -> dict[str, dict[str, Any]]`: extrai por campo o dicionário `constraints` e acrescenta `_type` e `_format` quando presentes no campo.

* `normalizar_valor_por_enum(valor: str | None, valores_permitidos: list[str] | tuple[str, ...], aliases: dict[str, str] | None = None) -> str`:

  * Retorna `""` se `valor is None` ou `pd.isna(valor)`, ou normaliza espaços internos e apara extremidades.

  * Retorna `valor` diretamente se já estiver em `valores_permitidos`; caso contrário, compara usando `_chave_canonica` contra `aliases` (quando o mapeado pertence a `valores_permitidos`) e contra `valores_permitidos`.

  * Se nenhuma regra corresponder, retorna o texto limpo para que etapas de validação (como `validar_dados.py`) sinalizem a divergência.

## 5. Integração no Projeto

Com base em `CONTEXTO.local_25.md` e nas importações do módulo:

* Reexportado em `base/__init__.py` (`obter_esquema_datapackage`, `resolver_recurso_datapackage`, `salvar_csv_atomico`, `salvar_texto_atomico`, `obter_restricoes_recurso`, `normalizar_valor_por_enum`).

* Consumido por `base/cache_negativo.py` e `base/manifesto_execucao.py` (`salvar_texto_atomico`), por `normalizar_csv.py` (`obter_esquema_datapackage`, `resolver_recurso_datapackage`, `obter_restricoes_recurso`, `normalizar_valor_por_enum`, `salvar_csv_atomico`, `salvar_texto_atomico`), por `validar_dados.py` (`carregar_datapackage`, `obter_esquema_datapackage`, `obter_restricoes_recurso`, `resolver_recurso_datapackage`, `salvar_texto_atomico`) e por etapas como `deduplicar_corpus.py`, `deduplicar_identificacao.py`, `enriquecer_metadados.py`, `extrair_resumos_palavras_chave.py`, `verificar_links.py` e `analisar_identificacao.py`.