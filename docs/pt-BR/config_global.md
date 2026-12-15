# Documentação Técnica — `base/config_global.py`

## 1. Visão Geral e Propósito

O módulo `base/config_global.py` fornece a classe `ConfigGlobal`, responsável por carregar, manter em cache thread-safe e disponibilizar de forma tipada os parâmetros operacionais e limiares metodológicos da Revisão Sistemática da Literatura (**RSL / PRISMA**) armazenados em `dados/00_config_global.csv` (Família 00).

Entre suas responsabilidades centrais estão:

* Gerenciar cache em memória protegido por `threading.Lock` (`_lock`) e invalidação automática quando o carimbo de modificação (`st_mtime`) do arquivo CSV muda no disco.

* Oferecer acesso *thread-safe* a instâncias compartilhadas via `obter_instancia(caminho_csv)` e instâncias isoladas em memória via `de_dicionario(dados)`.

* Priorizar variáveis de ambiente não vazias (`os.getenv(chave)`) quando `respeitar_env=True`, com fallback seguro para o valor do CSV ou para o padrão informado em cada método de leitura.

* Expor métodos de leitura e conversão tipada (`get_str`, `get_int`, `get_float`, `get_bool`, `get_tuple`, `get_list`, `get` e `todas`), além de operações explícitas de controle de cache (`recarregar` e `limpar_cache`).

## 2. Gerenciamento de Instâncias e Cache

* `ConfigGlobal.__init__(self, caminho_csv: Path, *, respeitar_env: bool = True) -> None`: inicializa o caminho do CSV, a flag de prioridade para variáveis de ambiente (`_respeitar_env`), o cache interno (`_cache = None`), o `mtime` carregado (`_mtime_carregado = None`) e o modo somente memória (`_somente_memoria = False`).

* `ConfigGlobal.obter_instancia(cls, caminho_csv: Path) -> ConfigGlobal` *(classmethod)*: retorna a instância singleton em `_instancia` quando o `_caminho_csv` coincide com `caminho_csv`; caso contrário, cria e armazena uma nova instância sob `_lock`.

* `ConfigGlobal.de_dicionario(cls, dados: Mapping[str, Any], *, respeitar_env: bool = False) -> ConfigGlobal` *(classmethod)*: cria uma instância isolada com `_somente_memoria = True` e `_caminho_csv = Path(":memory:")`, normalizando chaves e valores não vazios via `str(...).strip()`.

* `ConfigGlobal._garantir_cache(self) -> dict[str, str]`:

  * Em modo somente memória (`_somente_memoria`), inicializa `_cache` como `{}` se for `None` e o retorna.

  * Se `_caminho_csv` não existir no disco, mantém ou inicializa `_cache` como `{}` e o retorna sem lançar erro.

  * Quando o arquivo existe, lê `st_mtime`; se `_cache` já estiver populado e `_mtime_carregado == mtime_atual`, retorna o cache existente sem nova leitura.

  * Caso contrário, lê o CSV em `utf-8-sig` usando `csv.DictReader`, extrai os campos `cfg_key` e `cfg_value` (aparados com `.strip()`), ignora linhas com `cfg_key` vazio e atualiza `_cache` e `_mtime_carregado`.

* `ConfigGlobal.recarregar(self) -> None`: fora do modo somente memória, zera `_cache` e `_mtime_carregado` sob `_lock` e força a releitura chamando `_garantir_cache()`.

* `ConfigGlobal.limpar_cache(self) -> None`: fora do modo somente memória, zera `_cache` e `_mtime_carregado` sob `_lock` (indicado para isolamento em testes).

## 3. Métodos de Acesso e Conversão de Valores

* `get_str(self, chave: str, padrao: str = "") -> str`: se `_respeitar_env` for `True`, retorna `os.getenv(chave).strip()` quando não for `None` nem vazio; caso contrário, consulta o cache por `chave` e retorna `padrao` se o valor for `None` ou `""`.

* `get_int(self, chave: str, padrao: int) -> int`: obtém o texto via `get_str(chave, "")` e converte com `int(float(bruto))`; em caso de string vazia ou `ValueError`, retorna `padrao`.

* `get_float(self, chave: str, padrao: float) -> float`: obtém o texto via `get_str(chave, "")`, substitui vírgula decimal por ponto (`bruto.replace(",", ".")`) e converte para `float`; retorna `padrao` se vazio ou inválido (`ValueError`).

* `get_bool(self, chave: str, padrao: bool) -> bool`: lê `get_str(chave, "").lower()`; retorna `True` para `{"sim", "s", "true", "1", "yes", "y"}`, `False` para `{"nao", "não", "n", "false", "0", "no"}` e `padrao` se vazio ou não reconhecido.

* `get_tuple(self, chave: str, padrao: tuple[str, ...], separador: str = "|") -> tuple[str, ...]`: divide o valor textual por `separador`, remove espaços e filtra itens vazios; retorna a tupla resultante se não vazia ou `padrao` caso contrário.

* `get_list(self, chave: str, padrao: tuple[str, ...], separador: str = "|") -> tuple[str, ...]`: divide o valor textual por `separador`, remove espaços e filtra itens vazios; retorna a lista resultante quando houver itens não vazios ou `padrao` caso contrário *(observação: a assinatura e o `padrao` no código atual recebem/retornam `tuple[str, ...]`, embora o corpo construa uma `list`)*.

* `get(self, chave: str, padrao: str = "") -> str`: delega diretamente a `self.get_str(chave, padrao)`.

* `todas(self) -> dict[str, str]`: retorna uma cópia rasa (`dict(self._garantir_cache())`) do dicionário de configurações em cache.

## 4. Integração no Projeto

Com base em `CONTEXTO.local_26.md` e no código do módulo:

* Instanciado e exportado em `base/constantes.py` como `CONFIG = ConfigGlobal.obter_instancia(ARQUIVO_CONFIG_GLOBAL)` e reexportado em `base/__init__.py`.

* Utilizado por `base/cache_negativo.py` e `base/http_client.py` para leitura de parâmetros operacionais.

* Consumido por `Parametros*.a_partir_config(...)` e pelas funções `executar(...)` / `main()` de etapas e orquestradores, incluindo `analisar_identificacao.py`, `auditar_falsos_positivos.py`, `deduplicar_corpus.py`, `deduplicar_identificacao.py`, `enriquecer_metadados.py`, `extrair_resumos_palavras_chave.py`, `normalizar_csv.py`, `validar_dados.py`, `verificar_links.py`, `exec/executar_pipeline.py.py` e `exec/executar_pipeline_01.py`.