# Documentação Técnica — `base/http_client.py`

## 1. Visão Geral e Propósito

O módulo `base/http_client.py` implementa o cliente HTTP resiliente compartilhado (`ClienteHTTPResiliente`) para comunicação com APIs científicas externas (como OpenAlex, Crossref, Semantic Scholar, CORE e resolvedores DOI) e verificação de links no pipeline da Revisão Sistemática da Literatura (**RSL / PRISMA**).

Entre suas responsabilidades centrais estão:

* Manter uma sessão persistente `requests.Session` com pool de conexões e cabeçalho `User-Agent` padronizado (incluindo `mailto:<EMAIL_CONTATO>` quando `EMAIL_CONTATO` está definido no ambiente, favorecendo o *polite pool* de APIs acadêmicas).
* Aplicar controle de vazão (*rate limiting*) *thread-safe* por host, com intervalos mínimos configuráveis e ajuste adaptativo automático diante de respostas `429` ou `503`.
* Executar retentativas automáticas para códigos de status transitórios (`STATUS_TRANSITORIOS`: `429`, `500`, `502`, `503`, `504`) e falhas transitórias de rede (`Timeout`, `ConnectionError`, `ChunkedEncodingError`), respeitando o cabeçalho `Retry-After` e utilizando *backoff* exponencial com *jitter*.

## 2. Constante e Função Auxiliar

* `STATUS_TRANSITORIOS`: `frozenset[int] = frozenset({429, 500, 502, 503, 504})`. Define os códigos HTTP tratados como transitórios em `requisitar`.

* `_interpretar_retry_after(valor_cabecalho: str | None) -> float | None`: interpreta o cabeçalho `Retry-After` tanto como número de segundos (`float`) quanto como data HTTP via `parsedate_to_datetime` (normalizando *naive datetimes* para `timezone.utc`). Retorna o atraso não-negativo em segundos ou `None` quando vazio ou inválido.

## 3. Classe `ClienteHTTPResiliente`

A classe coordena a sessão HTTP e o controle concorrente de intervalos por domínio por meio de `threading.Lock` (`_instancia_lock` para o singleton de classe e `_rate_lock` para os intervalos e slots por host).

### 3.1. Inicialização, Singleton e Gerenciamento de Contexto

* `__init__(timeout_padrao: int | None = None, max_tentativas: int | None = None, backoff_base: float | None = None, email_contato: str | None = None, config: ConfigGlobal | None = None) -> None`:
  * Carrega parâmetros de `ConfigGlobal` (padrão `CONFIG` de `base/constantes.py`) quando omitidos: `TIMEOUT_REQUISICAO_HTTP_SEGUNDOS` (fallback `TIMEOUT_REQUISICAO_HTTP_SEGUNDOS`), `HTTP_MAX_TENTATIVAS` (padrão `4`), `HTTP_BACKOFF_BASE_SEGUNDOS` (padrão `1.5`), `HTTP_INTERVALO_MIN_PADRAO_S` (padrão `0.20`), `HTTP_INTERVALO_SEMANTIC_SCHOLAR_S` (padrão `1.05`) e `HTTP_INTERVALO_CORE_S` (padrão `0.50`).
  * Configura `self.user_agent` no formato `RSL-PRISMA-Pipeline/1.0 (<contato>; Python-requests)` usando `email_contato` ou `os.environ.get("EMAIL_CONTATO", "").strip()`.
  * Inicializa `self._sessao` (`requests.Session`) com `User-Agent` e `Accept: application/json, text/html;q=0.9, */*;q=0.8`.
  * Define os intervalos base por host para `api.openalex.org` (`0.12s`), `api.crossref.org` (`0.15s`), `doi.org` (`0.20s`), `dx.doi.org` (`0.20s`), `api.semanticscholar.org` e `api.core.ac.uk`.

* `obter_instancia() -> ClienteHTTPResiliente` *(classmethod)*: retorna a instância singleton compartilhada entre módulos (`_instancia`).

* `__enter__() -> ClienteHTTPResiliente` e `__exit__(exc_type, exc_val, exc_tb) -> None`: permitem o uso em blocos `with`, chamando `self.fechar()` na saída.

* `fechar() -> None`: encerra `self._sessao` para liberar conexões e *sockets*.

### 3.2. Controle de Vazão e Ajuste Adaptativo por Host

* `_extrair_host(url: str) -> str`: extrai `urlparse(url).netloc.lower()`.

* `_obter_intervalo_base(host: str) -> float` e `_obter_intervalo_host(host: str) -> float`: buscam correspondência exata ou por sufixo de subdomínio (`.<dominio_base>`) nos mapas de intervalos base ou vigentes, caindo em `self._intervalo_padrao` quando não encontrados.

* `_aguardar_janela_host(host: str) -> None`: reserva o próximo slot temporal sob `_rate_lock` (`inicio_slot = max(agora, proximo_permitido)`, atualizando `_proximo_slot_host[host] = inicio_slot + intervalo`) e executa `time.sleep(espera)` fora do lock.

* `_penalizar_host(host: str, fator: float = 1.5) -> None`: após respostas `429` ou `503`, eleva o intervalo vigente do host para `min(15.0, max(atual * fator, atual + 0.25))` arredondado a 3 casas decimais.

* `_recuperar_host_gradualmente(host: str) -> None`: em respostas com `resposta.ok` e `host` presente em `_intervalos_host`, reduz suavemente o intervalo acima do piso (`max(piso, atual * 0.95)`) arredondado a 3 casas decimais.

* `obter_taxas_atuais() -> dict[str, float]`: retorna uma cópia de `_intervalos_host` sob `_rate_lock`.

### 3.3. Requisições e Atalhos

* `requisitar(metodo: str, url: str, *, params=None, headers=None, json_body=None, timeout=None, allow_redirects=True, respeitar_rate_limit=True) -> requests.Response`:
  * Aguarda a janela do host se `respeitar_rate_limit` for `True` e `host` não for vazio.
  * Em respostas fora de `STATUS_TRANSITORIOS`, aplica recuperação gradual quando `resposta.ok` e retorna `resposta`.
  * Em `STATUS_TRANSITORIOS`, aplica `_penalizar_host(host)` para `429` ou `503`; na última tentativa retorna a resposta, caso contrário fecha o corpo da resposta anterior e aguarda usando `Retry-After` (limitado a `60.0s` + *jitter* `0.05..0.35s`) ou *backoff* exponencial `backoff_base * (2 ** (tentativa - 1))` + *jitter* `0.1..0.6s`.
  * Em `Timeout`, `ConnectionError` ou `ChunkedEncodingError`, propaga após `max_tentativas` ou aguarda *backoff* exponencial com *jitter* e tenta novamente.

* `get(url: str, **kwargs: Any) -> requests.Response`: atalho para `requisitar("GET", url, **kwargs)`.

* `head(url: str, **kwargs: Any) -> requests.Response`: atalho para `requisitar("HEAD", url, **kwargs)`.

* `get_json(url: str, *, params=None, headers=None, timeout=None) -> dict[str, Any] | None`: executa `GET` e retorna o dicionário JSON se `resposta.ok` e o payload decodificado for `dict`; caso contrário, retorna `None`.

## 4. Integração no Projeto

Conforme registrado em `CONTEXTO.local_24.md`:

* `ClienteHTTPResiliente` é reexportado em `base/__init__.py`.
* É consumido por módulos de enriquecimento, extração e auditoria de rede como `enriquecer_metadados.py`, `extrair_resumos_palavras_chave.py` e `verificar_links.py` (que aceitam `http_client: ClienteHTTPResiliente | None = None` em `executar`).
* Integra-se a `ConfigGlobal` e `base/constantes.py` (`CONFIG`, `TIMEOUT_REQUISICAO_HTTP_SEGUNDOS`).