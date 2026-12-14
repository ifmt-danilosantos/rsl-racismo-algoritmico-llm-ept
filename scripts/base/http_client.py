"""Cliente HTTP resiliente com rate limiting adaptativo e backoff exponencial.

Centraliza a comunicação com APIs externas (OpenAlex, Crossref, Semantic
Scholar, CORE e resolvedores DOI) para os scripts da RSL, oferecendo:
    - Sessão HTTP persistente (``requests.Session``) com pool de conexões.
    - Cabeçalho ``User-Agent`` padronizado (com ``EMAIL_CONTATO`` para acesso
      ao *polite pool* de Crossref e OpenAlex).
    - Controle de vazão (*rate limiting*) thread-safe por domínio, com
      desaceleração adaptativa automática ao receber HTTP ``429`` ou ``503``.
    - Retentativas automáticas para erros transitórios (``429``, ``500``,
      ``502``, ``503``, ``504`` e falhas de rede) respeitando ``Retry-After``
      e aplicando backoff exponencial com *jitter*.
"""

from __future__ import annotations

from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
import os
import random
from threading import Lock
import time
from types import TracebackType
from typing import Any, ClassVar
from urllib.parse import urlparse

import requests

from .config_global import ConfigGlobal
from .constantes import CONFIG, TIMEOUT_REQUISICAO_HTTP_SEGUNDOS

STATUS_TRANSITORIOS: frozenset[int] = frozenset({429, 500, 502, 503, 504})


def _interpretar_retry_after(valor_cabecalho: str | None) -> float | None:
    """Converte o cabeçalho ``Retry-After`` (segundos ou data HTTP) em segundos.

    Args:
        valor_cabecalho: Valor bruto do cabeçalho ``Retry-After``, ou ``None``.

    Returns:
        Atraso não-negativo em segundos quando interpretável como número ou
        data HTTP válida; caso contrário, ``None``.
    """
    if not valor_cabecalho:
        return None
    texto = valor_cabecalho.strip()
    if not texto:
        return None

    try:
        segundos = float(texto)
        return max(0.0, segundos)
    except ValueError:
        pass

    try:
        dt_alvo = parsedate_to_datetime(texto)
        if dt_alvo.tzinfo is None:
            dt_alvo = dt_alvo.replace(tzinfo=timezone.utc)
        delta = (dt_alvo - datetime.now(timezone.utc)).total_seconds()
        return max(0.0, delta)
    except (TypeError, ValueError):
        return None


class ClienteHTTPResiliente:
    """Cliente HTTP compartilhado com controle de vazão adaptativo por host."""

    _instancia: ClassVar[ClienteHTTPResiliente | None] = None
    _instancia_lock: ClassVar[Lock] = Lock()

    def __init__(
        self,
        timeout_padrao: int | None = None,
        max_tentativas: int | None = None,
        backoff_base: float | None = None,
        email_contato: str | None = None,
        config: ConfigGlobal | None = None,
    ) -> None:
        """Inicializa a sessão HTTP, o cabeçalho de identificação e as políticas.

        Args:
            timeout_padrao: Tempo limite padrão por requisição em segundos.
            max_tentativas: Número máximo de tentativas por requisição.
            backoff_base: Base em segundos para o cálculo de *backoff*
                exponencial entre retentativas.
            email_contato: Endereço de e-mail para identificação no
                ``User-Agent``; se omitido, lê ``EMAIL_CONTATO`` do ambiente.
            config: Instância de ``ConfigGlobal`` usada para obter parâmetros
                configuráveis; se ``None``, utiliza ``CONFIG``.
        """
        cfg = config if config is not None else CONFIG

        self.timeout_padrao: int = (
            timeout_padrao
            if timeout_padrao is not None
            else cfg.get_int(
                "TIMEOUT_REQUISICAO_HTTP_SEGUNDOS",
                TIMEOUT_REQUISICAO_HTTP_SEGUNDOS,
            )
        )
        self.max_tentativas: int = (
            max_tentativas
            if max_tentativas is not None
            else cfg.get_int("HTTP_MAX_TENTATIVAS", 4)
        )
        self.backoff_base: float = (
            backoff_base
            if backoff_base is not None
            else cfg.get_float("HTTP_BACKOFF_BASE_SEGUNDOS", 1.5)
        )

        email = (
            email_contato
            if email_contato is not None
            else os.environ.get("EMAIL_CONTATO", "").strip()
        )
        contato_ua = f"mailto:{email}" if email else "rsl-prisma-pipeline"
        self.user_agent: str = (
            f"RSL-PRISMA-Pipeline/1.0 ({contato_ua}; Python-requests)"
        )

        self._sessao: requests.Session = requests.Session()
        self._sessao.headers.update(
            {
                "User-Agent": self.user_agent,
                "Accept": "application/json, text/html;q=0.9, */*;q=0.8",
            }
        )

        self._rate_lock: Lock = Lock()
        self._proximo_slot_host: dict[str, float] = {}
        self._intervalo_padrao: float = cfg.get_float(
            "HTTP_INTERVALO_MIN_PADRAO_S", 0.20
        )

        # Intervalos mínimos iniciais (piso seguro) por domínio conhecido
        self._intervalos_base_host: dict[str, float] = {
            "api.openalex.org": 0.12,
            "api.crossref.org": 0.15,
            "doi.org": 0.20,
            "dx.doi.org": 0.20,
            "api.semanticscholar.org": cfg.get_float(
                "HTTP_INTERVALO_SEMANTIC_SCHOLAR_S", 1.05
            ),
            "api.core.ac.uk": cfg.get_float(
                "HTTP_INTERVALO_CORE_S", 0.50
            ),
        }
        self._intervalos_host: dict[str, float] = dict(
            self._intervalos_base_host
        )

    @classmethod
    def obter_instancia(cls) -> ClienteHTTPResiliente:
        """Retorna a instância singleton compartilhada entre módulos.

        Returns:
            Instância única de ``ClienteHTTPResiliente``.
        """
        with cls._instancia_lock:
            if cls._instancia is None:
                cls._instancia = cls()
            return cls._instancia

    def __enter__(self) -> ClienteHTTPResiliente:
        """Retorna a própria instância ao entrar no bloco ``with``.

        Returns:
            A própria instância de ``ClienteHTTPResiliente``.
        """
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None:
        """Fecha a sessão HTTP ao sair do bloco ``with``.

        Args:
            exc_type: Tipo da exceção ocorrida no bloco, se houver.
            exc_val: Instância da exceção ocorrida no bloco, se houver.
            exc_tb: *Traceback* associado à exceção, se houver.
        """
        self.fechar()

    def _extrair_host(self, url: str) -> str:
        """Extrai o hostname em minúsculas de uma URL.

        Args:
            url: URL completa ou relativa.

        Returns:
            Nome do host em minúsculas, ou string vazia se ausente.
        """
        return urlparse(url).netloc.lower()

    def _obter_intervalo_base(self, host: str) -> float:
        """Retorna o piso mínimo de intervalo configurado para o host.

        Args:
            host: Nome do host em minúsculas.

        Returns:
            Intervalo base em segundos para o domínio ou subdomínio
            correspondente, ou ``self._intervalo_padrao``.
        """
        if host in self._intervalos_base_host:
            return self._intervalos_base_host[host]
        for dominio_base, intervalo in self._intervalos_base_host.items():
            if host.endswith(f".{dominio_base}"):
                return intervalo
        return self._intervalo_padrao

    def _obter_intervalo_host(self, host: str) -> float:
        """Obtém o intervalo mínimo configurado ou adaptado para o host.

        Args:
            host: Nome do host em minúsculas.

        Returns:
            Intervalo vigente em segundos para o host ou domínio base
            correspondente, ou ``self._intervalo_padrao``.
        """
        if host in self._intervalos_host:
            return self._intervalos_host[host]
        for dominio_base, intervalo in self._intervalos_host.items():
            if host.endswith(f".{dominio_base}"):
                return intervalo
        return self._intervalo_padrao

    def _aguardar_janela_host(self, host: str) -> None:
        """Reserva um slot temporal por host e aguarda fora do lock global.

        Args:
            host: Nome do host em minúsculas cujo intervalo será respeitado.
        """
        with self._rate_lock:
            intervalo = self._obter_intervalo_host(host)
            agora = time.monotonic()
            proximo_permitido = self._proximo_slot_host.get(host, agora)
            inicio_slot = max(agora, proximo_permitido)
            self._proximo_slot_host[host] = inicio_slot + intervalo
            espera = inicio_slot - agora

        if espera > 0:
            time.sleep(espera)

    def _penalizar_host(self, host: str, fator: float = 1.5) -> None:
        """Aumenta adaptativamente o intervalo mínimo do host após HTTP 429/503.

        Args:
            host: Nome do host em minúsculas a ser penalizado.
            fator: Multiplicador aplicado ao intervalo atual (limitado a 15.0s).
        """
        with self._rate_lock:
            atual = self._obter_intervalo_host(host)
            novo = min(15.0, max(atual * fator, atual + 0.25))
            self._intervalos_host[host] = round(novo, 3)

    def _recuperar_host_gradualmente(self, host: str) -> None:
        """Reduz suavemente a penalidade do host até o seu piso configurado.

        Args:
            host: Nome do host em minúsculas que obteve resposta bem-sucedida.
        """
        with self._rate_lock:
            if host not in self._intervalos_host:
                return
            atual = self._intervalos_host[host]
            piso = self._obter_intervalo_base(host)
            if atual > piso:
                self._intervalos_host[host] = round(
                    max(piso, atual * 0.95), 3
                )

    def requisitar(
        self,
        metodo: str,
        url: str,
        *,
        params: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
        json_body: Any = None,
        timeout: int | float | None = None,
        allow_redirects: bool = True,
        respeitar_rate_limit: bool = True,
    ) -> requests.Response:
        """Executa requisição HTTP com controle de vazão e retentativas automáticas.

        Args:
            metodo: Método HTTP (ex.: ``"GET"``, ``"HEAD"``, ``"POST"``).
            url: Endereço URL completo da requisição.
            params: Parâmetros de *query string* opcionais.
            headers: Cabeçalhos HTTP adicionais para esta requisição.
            json_body: Carga útil serializável em JSON para o corpo da
                requisição.
            timeout: *Timeout* em segundos para a chamada; se ``None``, usa
                ``self.timeout_padrao``.
            allow_redirects: Se ``True``, permite seguir redirecionamentos
                HTTP.
            respeitar_rate_limit: Se ``True``, aplica o controle de intervalo
                por host antes de cada tentativa.

        Returns:
            Instância de ``requests.Response`` retornada pela sessão HTTP.

        Raises:
            requests.exceptions.RequestException: Propaga falhas de rede ou
                *timeout* após esgotar ``self.max_tentativas``.
            RuntimeError: Caso o loop de tentativas termine sem resposta nem
                exceção registrada.
        """
        host = self._extrair_host(url)
        timeout_efetivo = (
            timeout if timeout is not None else self.timeout_padrao
        )
        ultima_excecao: Exception | None = None

        for tentativa in range(1, self.max_tentativas + 1):
            if respeitar_rate_limit and host:
                self._aguardar_janela_host(host)

            try:
                resposta = self._sessao.request(
                    method=metodo.upper(),
                    url=url,
                    params=params,
                    headers=headers,
                    json=json_body,
                    timeout=timeout_efetivo,
                    allow_redirects=allow_redirects,
                )

                if resposta.status_code not in STATUS_TRANSITORIOS:
                    if resposta.ok and host:
                        self._recuperar_host_gradualmente(host)
                    return resposta

                # Status transitório (429, 500, 502, 503, 504)
                if host and resposta.status_code in {429, 503}:
                    self._penalizar_host(host)

                if tentativa >= self.max_tentativas:
                    return resposta

                retry_after = _interpretar_retry_after(
                    resposta.headers.get("Retry-After")
                )
                try:
                    resposta.close()
                except Exception:
                    pass

                if retry_after is not None:
                    atraso = min(60.0, retry_after) + random.uniform(0.05, 0.35)
                else:
                    atraso = (
                        self.backoff_base * (2 ** (tentativa - 1))
                    ) + random.uniform(0.1, 0.6)

                time.sleep(atraso)

            except (
                requests.exceptions.Timeout,
                requests.exceptions.ConnectionError,
                requests.exceptions.ChunkedEncodingError,
            ) as exc:
                ultima_excecao = exc
                if tentativa >= self.max_tentativas:
                    raise
                atraso = (
                    self.backoff_base * (2 ** (tentativa - 1))
                ) + random.uniform(0.1, 0.6)
                time.sleep(atraso)

        if ultima_excecao is not None:
            raise ultima_excecao
        raise RuntimeError(f"Falha inesperada ao requisitar {url}")

    def get(self, url: str, **kwargs: Any) -> requests.Response:
        """Atalho para requisição ``GET`` resiliente.

        Args:
            url: Endereço URL da requisição ``GET``.
            **kwargs: Argumentos nomeados repassados a ``requisitar``.

        Returns:
            Instância de ``requests.Response``.
        """
        return self.requisitar("GET", url, **kwargs)

    def head(self, url: str, **kwargs: Any) -> requests.Response:
        """Atalho para requisição ``HEAD`` resiliente.

        Args:
            url: Endereço URL da requisição ``HEAD``.
            **kwargs: Argumentos nomeados repassados a ``requisitar``.

        Returns:
            Instância de ``requests.Response``.
        """
        return self.requisitar("HEAD", url, **kwargs)

    def get_json(
        self,
        url: str,
        *,
        params: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
        timeout: int | float | None = None,
    ) -> dict[str, Any] | None:
        """Executa ``GET`` e retorna o payload JSON decodificado (ou ``None`` se falhar).

        Args:
            url: Endereço URL do recurso JSON.
            params: Parâmetros de *query string* opcionais.
            headers: Cabeçalhos HTTP adicionais opcionais.
            timeout: *Timeout* em segundos para a requisição.

        Returns:
            Dicionário decodificado do JSON quando a resposta é ``ok`` e
            representa um objeto JSON; caso contrário, ``None``.
        """
        resposta = self.get(
            url,
            params=params,
            headers=headers,
            timeout=timeout,
        )
        if not resposta.ok:
            return None
        try:
            dados = resposta.json()
            return dados if isinstance(dados, dict) else None
        except ValueError:
            return None

    def obter_taxas_atuais(self) -> dict[str, float]:
        """Retorna cópia dos intervalos mínimos vigentes por domínio (em segundos).

        Returns:
            Novo dicionário mapeando cada host para seu intervalo atual em
            segundos.
        """
        with self._rate_lock:
            return dict(self._intervalos_host)

    def fechar(self) -> None:
        """Encerra a sessão HTTP subjacente liberando sockets abertos."""
        self._sessao.close()
