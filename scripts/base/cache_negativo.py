"""Gerenciamento de cache negativo persistente com política de expiração (TTL).

Evita reconsultas redundantes a APIs externas para registros bibliográficos
que já falharam anteriormente, mas permite reavaliação periódica automática
após ``CACHE_NEGATIVO_TTL_DIAS`` dias para capturar artigos recentemente
indexados pelas bases acadêmicas.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
from typing import Any

from .config_global import ConfigGlobal
from .constantes import (
    CACHE_NEGATIVO_TTL_DIAS,
    CONFIG,
    PASTA_LOGS,
)
from .io_datapackage import salvar_texto_atomico

_CHAVES_CABECALHO_CACHE: frozenset[str] = frozenset(
    {"etapa", "ttl_dias", "atualizado_em", "registros"}
)


def _valor_canonico_assinatura(valor: Any) -> str:
    """Converte um valor de campo em string normalizada para assinatura.

    Args:
        valor: Valor de metadado a ser normalizado.

    Returns:
        String em minúsculas e sem espaços nas extremidades, ou ``""`` para
        valores nulos ou ``NaN``.
    """
    if valor is None:
        return ""
    if isinstance(valor, float) and valor != valor:
        return ""
    return str(valor).strip().lower()


def gerar_assinatura_registro(campos: dict[str, Any]) -> str:
    """Gera hash SHA-256 determinístico a partir dos metadados do registro.

    Args:
        campos: Mapeamento de nomes de campos para valores relevantes do
            registro bibliográfico.

    Returns:
        Digest hexadecimal SHA-256 em letras minúsculas representando o estado
        normalizado dos campos.
    """
    normalizado = {
        str(k): _valor_canonico_assinatura(v)
        for k, v in sorted(campos.items())
    }
    bruto = json.dumps(normalizado, ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(bruto.encode("utf-8")).hexdigest()


def _agora_utc() -> datetime:
    """Retorna o instante atual em UTC com timezone explícito.

    Returns:
        Objeto ``datetime`` consciente de fuso horário em ``timezone.utc``.
    """
    return datetime.now(timezone.utc)


def _interpretar_timestamp_utc(valor: str | None) -> datetime | None:
    """Converte string ISO-8601 em ``datetime`` UTC (ou ``None`` se inválida).

    Args:
        valor: Carimbo temporal em formato ISO-8601 (com ou sem sufixo
            ``Z`` ou deslocamento de fuso), ou ``None``.

    Returns:
        Instância ``datetime`` convertida para ``timezone.utc``, ou ``None``
        se ausente, não textual ou malformada.
    """
    if not valor or not isinstance(valor, str):
        return None
    texto = valor.strip()
    if not texto:
        return None
    if texto.endswith("Z"):
        texto = f"{texto[:-1]}+00:00"
    try:
        dt = datetime.fromisoformat(texto)
        if dt.tzinfo is None:
            return dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except ValueError:
        return None


class CacheNegativo:
    """Cache persistente em JSON por etapa do pipeline com expiração (TTL)."""

    def __init__(
        self,
        etapa: str,
        ativo: bool = True,
        ttl_dias: int | None = None,
        arquivo_cache: Path | None = None,
        config: ConfigGlobal | None = None,
    ) -> None:
        """Inicializa o cache negativo e carrega eventuais entradas em disco.

        Args:
            etapa: Identificador da etapa do pipeline associada ao cache.
            ativo: Indica se consultas ao cache negativo devem suprimir
                reconsultas em ``deve_pular``.
            ttl_dias: Período de validade em dias para cada falha registrada;
                se ``None``, lê ``CACHE_NEGATIVO_TTL_DIAS`` de ``config``.
            arquivo_cache: Caminho do arquivo JSON de persistência; se
                ``None``, usa ``.cache_negativo_<etapa>.json`` em
                ``PASTA_LOGS``.
            config: Instância de ``ConfigGlobal`` para resolução de
                parâmetros; se ``None``, utiliza ``CONFIG``.
        """
        cfg = config if config is not None else CONFIG
        self.etapa: str = etapa.strip()
        self.ativo: bool = ativo
        self.ttl_dias: int = (
            ttl_dias
            if ttl_dias is not None
            else cfg.get_int("CACHE_NEGATIVO_TTL_DIAS", CACHE_NEGATIVO_TTL_DIAS)
        )
        self.arquivo_cache: Path = (
            arquivo_cache
            if arquivo_cache is not None
            else PASTA_LOGS / f".cache_negativo_{self.etapa}.json"
        )
        self._registros: dict[str, dict[str, Any]] = {}
        self._sujo: bool = False
        self._carregar()

    def _carregar(self) -> None:
        """Carrega entradas persistidas em disco."""
        if not self.arquivo_cache.exists():
            self._registros = {}
            return
        try:
            conteudo = json.loads(
                self.arquivo_cache.read_text(encoding="utf-8")
            )
            if isinstance(conteudo, dict):
                if "registros" in conteudo:
                    bruto = conteudo["registros"]
                else:
                    # Suporta estrutura legada em mapa plano ignorando chaves de cabeçalho
                    bruto = {
                        k: v
                        for k, v in conteudo.items()
                        if k not in _CHAVES_CABECALHO_CACHE
                    }

                if isinstance(bruto, dict):
                    self._registros = {
                        str(k): (
                            v
                            if isinstance(v, dict)
                            else {"assinatura": str(v), "timestamp": ""}
                        )
                        for k, v in bruto.items()
                    }
        except Exception:
            self._registros = {}

    def _esta_expirado(
        self, entrada: dict[str, Any], referencia: datetime | None = None
    ) -> bool:
        """Indica se o registro de falha ultrapassou o ``ttl_dias`` configurado.

        Args:
            entrada: Dicionário com metadados da falha (incluindo
                ``timestamp``).
            referencia: Instante de referência para cálculo de idade; se
                ``None``, utiliza o instante UTC atual.

        Returns:
            ``True`` se ``ttl_dias > 0`` e a entrada não tiver timestamp
            válido ou já tiver atingido ``ttl_dias``; ``False`` caso
            contrário.
        """
        if self.ttl_dias <= 0:
            return False

        dt_registro = _interpretar_timestamp_utc(entrada.get("timestamp"))
        if dt_registro is None:
            # Entradas legadas sem timestamp são reavaliadas para ganhar carimbo UTC
            return True

        agora = referencia if referencia is not None else _agora_utc()
        return (agora - dt_registro) >= timedelta(days=self.ttl_dias)

    def deve_pular(self, id_ref: str, assinatura: str) -> bool:
        """Retorna ``True`` se a falha ainda está válida dentro do TTL e assinatura.

        Args:
            id_ref: Identificador do registro avaliado.
            assinatura: Assinatura determinística atual dos metadados do
                registro.

        Returns:
            ``True`` quando o cache está ativo, ``id_ref`` possui entrada não
            expirada e a ``assinatura`` coincide; ``False`` caso contrário.
        """
        if not self.ativo:
            return False

        entrada = self._registros.get(id_ref)
        if not entrada:
            return False

        if str(entrada.get("assinatura", "")) != assinatura:
            return False

        if self._esta_expirado(entrada):
            return False

        return True

    def registrar_falha(
        self,
        id_ref: str,
        assinatura: str,
        motivo: str = "nao_encontrado",
        timestamp_utc: datetime | None = None,
    ) -> None:
        """Registra ou renova uma falha com carimbo temporal UTC.

        Args:
            id_ref: Identificador do registro que falhou na consulta.
            assinatura: Assinatura dos metadados no momento da falha.
            motivo: Descrição curta do motivo da falha.
            timestamp_utc: Instante opcional para registro do carimbo UTC; se
                ``None``, utiliza o instante UTC atual.
        """
        agora = timestamp_utc if timestamp_utc is not None else _agora_utc()
        self._registros[id_ref] = {
            "assinatura": assinatura,
            "motivo": motivo,
            "timestamp": agora.strftime("%Y-%m-%dT%H:%M:%SZ"),
        }
        self._sujo = True

    def limpar_registro(self, id_ref: str) -> None:
        """Remove o registro do cache negativo após sucesso na recuperação.

        Args:
            id_ref: Identificador do registro a ser removido do cache.
        """
        if id_ref in self._registros:
            del self._registros[id_ref]
            self._sujo = True

    def purgar_expirados(self) -> int:
        """Remove do dicionário em memória todos os registros vencidos pelo TTL.

        Returns:
            Quantidade de entradas removidas por expiração.
        """
        if self.ttl_dias <= 0:
            return 0
        agora = _agora_utc()
        expirados = [
            id_ref
            for id_ref, entrada in self._registros.items()
            if self._esta_expirado(entrada, referencia=agora)
        ]
        for id_ref in expirados:
            del self._registros[id_ref]
        if expirados:
            self._sujo = True
        return len(expirados)

    def salvar(self) -> None:
        """Persiste o cache em JSON de forma atômica caso haja modificações."""
        self.purgar_expirados()
        if not self._sujo:
            return
        if not self._registros and not self.arquivo_cache.exists():
            self._sujo = False
            return

        payload = {
            "etapa": self.etapa,
            "ttl_dias": self.ttl_dias,
            "atualizado_em": _agora_utc().strftime("%Y-%m-%dT%H:%M:%SZ"),
            "registros": dict(sorted(self._registros.items())),
        }
        conteudo_json = json.dumps(payload, ensure_ascii=False, indent=2)
        salvar_texto_atomico(conteudo_json + "\n", self.arquivo_cache)
        self._sujo = False
