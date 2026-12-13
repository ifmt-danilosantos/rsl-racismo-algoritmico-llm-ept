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
    """Converte um valor de campo em string normalizada para assinatura."""
    if valor is None:
        return ""
    if isinstance(valor, float) and valor != valor:
        return ""
    return str(valor).strip().lower()


def gerar_assinatura_registro(campos: dict[str, Any]) -> str:
    """Gera hash SHA-256 determinístico a partir dos metadados do registro."""
    normalizado = {
        str(k): _valor_canonico_assinatura(v)
        for k, v in sorted(campos.items())
    }
    bruto = json.dumps(normalizado, ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(bruto.encode("utf-8")).hexdigest()


def _agora_utc() -> datetime:
    """Retorna o instante atual em UTC com timezone explícito."""
    return datetime.now(timezone.utc)


def _interpretar_timestamp_utc(valor: str | None) -> datetime | None:
    """Converte string ISO-8601 em ``datetime`` UTC (ou ``None`` se inválida)."""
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
        """Indica se o registro de falha ultrapassou o ``ttl_dias`` configurado."""
        if self.ttl_dias <= 0:
            return False

        dt_registro = _interpretar_timestamp_utc(entrada.get("timestamp"))
        if dt_registro is None:
            # Entradas legadas sem timestamp são reavaliadas para ganhar carimbo UTC
            return True

        agora = referencia if referencia is not None else _agora_utc()
        return (agora - dt_registro) >= timedelta(days=self.ttl_dias)

    def deve_pular(self, id_ref: str, assinatura: str) -> bool:
        """Retorna ``True`` se a falha ainda está válida dentro do TTL e assinatura."""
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
        """Registra ou renova uma falha com carimbo temporal UTC."""
        agora = timestamp_utc if timestamp_utc is not None else _agora_utc()
        self._registros[id_ref] = {
            "assinatura": assinatura,
            "motivo": motivo,
            "timestamp": agora.strftime("%Y-%m-%dT%H:%M:%SZ"),
        }
        self._sujo = True

    def limpar_registro(self, id_ref: str) -> None:
        """Remove o registro do cache negativo após sucesso na recuperação."""
        if id_ref in self._registros:
            del self._registros[id_ref]
            self._sujo = True

    def purgar_expirados(self) -> int:
        """Remove do dicionário em memória todos os registros vencidos pelo TTL."""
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
```[cite: 10]

Qual é o próximo ficheiro que pretende auditar?