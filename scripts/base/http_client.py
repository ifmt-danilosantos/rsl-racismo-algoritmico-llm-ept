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
from typing import Any, ClassVar
from urllib.parse import urlparse

import requests

from .constantes import CONFIG, TIMEOUT_REQUISICAO_HTTP_SEGUNDOS

STATUS_TRANSITORIOS: frozenset[int] = frozenset({429, 500, 502, 503, 504})


def _interpretar_retry_after(valor_cabecalho: str | None) -> float | None:
    """Converte o cabeçalho ``Retry-After`` (segundos ou data HTTP) em segundos."""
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
    ) -> None:
        self.timeout_padrao: int = (
            timeout_padrao
            if timeout_padrao is not None
            else TIMEOUT_REQUISICAO_HTTP_SEGUNDOS
        )
        self.max_tentativas: int = (
            max_tentativas
            if max_tentativas is not None
            else CONFIG.get_int("HTTP_MAX_TENTATIVAS", 4)
        )
        self.backoff_base: float = (
            backoff_base
            if backoff_base is not None
            else CONFIG.get_float("HTTP_BACKOFF_BASE_SEGUNDOS", 1.5)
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
        self._ultimo_acesso_host: dict[str, float] = {}
        self._intervalo_padrao: float = CONFIG.get_float(
            "HTTP_INTERVALO_MIN_PADRAO_S", 0.20
        )

        # Intervalos mínimos iniciais por domínio conhecido
        self._intervalos_host: dict[str, float] = {
            "api.openalex.org": 0.12,
            "api.crossref.org": 0.15,
            "doi.org": 0.20,
            "dx.doi.org": 0.20,
            "api.semanticscholar.org": CONFIG.get_float(
                "HTTP_INTERVALO_SEMANTIC_SCHOLAR_S", 1.05
            ),
            "api.core.ac.uk": CONFIG.get_float(
                "HTTP_INTERVALO_CORE_S", 0.50
            ),
        }

    @classmethod
    def obter_instancia(cls) -> ClienteHTTPResiliente:
        """Retorna a instância singleton compartilhada entre módulos."""
        with cls._instancia_lock:
            if cls._instancia is None:
                cls._instancia = cls()
            return cls._instancia

    def _extrair_host(self, url: str) -> str:
        """Extrai o hostname em minúsculas de uma URL."""
        return urlparse(url).netloc.lower()

    def _obter_intervalo_host(self, host: str) -> float:
        """Obtém o intervalo mínimo configurado ou adaptado para o host."""
        if host in self._intervalos_host:
            return self._intervalos_host[host]
        for dominio_base, intervalo in self._intervalos_host.items():
            if host.endswith(f".{dominio_base}"):
                return intervalo
        return self._intervalo_padrao

    def _aguardar_janela_host(self, host: str) -> None:
        """Garante espaçamento mínimo entre chamadas consecutivas ao mesmo host."""
        with self._rate_lock:
            intervalo = self._obter_intervalo_host(host)
            agora = time.monotonic()
            ultimo = self._ultimo_acesso_host.get(host)
            if ultimo is not None:
                espera = intervalo - (agora - ultimo)
                if espera > 0:
                    time.sleep(espera)
            self._ultimo_acesso_host[host] = time.monotonic()

    def _penalizar_host(self, host: str, fator: float = 1.5) -> None:
        """Aumenta adaptativamente o intervalo mínimo do host após HTTP 429/503."""
        with self._rate_lock:
            atual = self._obter_intervalo_host(host)
            novo = min(15.0, max(atual * fator, atual + 0.25))
            self._intervalos_host[host] = round(novo, 3)

    def _recuperar_host_gradualmente(self, host: str) -> None:
        """Reduz suavemente a penalidade do host após requisições bem-sucedidas."""
        with self._rate_lock:
            if host not in self._intervalos_host:
                return
            atual = self._intervalos_host[host]
            if atual > self._intervalo_padrao * 2:
                self._intervalos_host[host] = round(
                    max(self._intervalo_padrao, atual * 0.95), 3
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
        """Executa requisição HTTP com controle de vazão e retentativas automáticas."""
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
        """Atalho para requisição ``GET`` resiliente."""
        return self.requisitar("GET", url, **kwargs)

    def head(self, url: str, **kwargs: Any) -> requests.Response:
        """Atalho para requisição ``HEAD`` resiliente."""
        return self.requisitar("HEAD", url, **kwargs)

    def get_json(
        self,
        url: str,
        *,
        params: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
        timeout: int | float | None = None,
    ) -> dict[str, Any] | None:
        """Executa ``GET`` e retorna o payload JSON decodificado (ou ``None`` se falhar)."""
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
        """Retorna cópia dos intervalos mínimos vigentes por domínio (em segundos)."""
        with self._rate_lock:
            return dict(self._intervalos_host)

    def fechar(self) -> None:
        """Encerra a sessão HTTP subjacente liberando sockets abertos."""
        self._sessao.close()
