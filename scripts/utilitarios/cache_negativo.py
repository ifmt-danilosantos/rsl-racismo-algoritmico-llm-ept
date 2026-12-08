# Criar um pequeno módulo auxiliar evita duplicar lógica entre enriquecer_metadados.py e extrair_resumos_palavras_chave.py
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path

DIRETORIO_RAIZ = Path(__file__).resolve().parent.parent
ARQUIVO_CACHE_NEGATIVO = DIRETORIO_RAIZ / "logs" / ".cache_consultas_sem_retorno.json"
FORMATO_DATA_UTC = "%Y-%m-%d %H:%M:%S UTC"


def gerar_assinatura_registro(campos: dict[str, str]) -> str:
    """Gera hash SHA-256 determinístico dos metadados usados na busca."""
    conteudo = "|".join(
        f"{k}:{str(v or '').strip().lower()}" for k, v in sorted(campos.items())
    )
    return hashlib.sha256(conteudo.encode("utf-8")).hexdigest()[:16]


class CacheNegativo:
    """Gerencia o histórico de registros já consultados sem retorno nas APIs."""

    def __init__(self, etapa: str, ativo: bool = True, ttl_dias: int | None = None):
        self.etapa = etapa
        self.ativo = ativo
        self.ttl_dias = ttl_dias
        self.dados: dict[str, dict] = self._carregar()
        self._alterado = False

    def _carregar(self) -> dict[str, dict]:
        if not ARQUIVO_CACHE_NEGATIVO.exists():
            return {}
        try:
            bruto = json.loads(ARQUIVO_CACHE_NEGATIVO.read_text(encoding="utf-8"))
            etapa_dados = bruto.get(self.etapa, {})
            return etapa_dados if isinstance(etapa_dados, dict) else {}
        except Exception:
            return {}

    def _expirou(self, entrada: dict) -> bool:
        if self.ttl_dias is None:
            return False
        data_str = entrada.get("ultima_tentativa", "")
        if not data_str:
            return True
        try:
            dt_tentativa = datetime.strptime(data_str, FORMATO_DATA_UTC).replace(tzinfo=timezone.utc)
            idade_dias = (datetime.now(timezone.utc) - dt_tentativa).total_seconds() / 86400.0
            return idade_dias >= self.ttl_dias
        except ValueError:
            return True

    def deve_pular(self, id_ref: str, assinatura: str) -> bool:
        """Retorna True se o ID já foi consultado com os mesmos metadados sem sucesso."""
        if not self.ativo:
            return False
        entrada = self.dados.get(id_ref)
        if not entrada or entrada.get("assinatura") != assinatura:
            return False
        return not self._expirou(entrada)

    def registrar_falha(self, id_ref: str, assinatura: str, motivo: str = "sem_retorno_api") -> None:
        """Registra que a consulta atual não encontrou dados novos."""
        anterior = self.dados.get(id_ref, {})
        tentativas = int(anterior.get("tentativas", 0)) + 1 if anterior.get("assinatura") == assinatura else 1
        self.dados[id_ref] = {
            "assinatura": assinatura,
            "motivo": motivo,
            "tentativas": tentativas,
            "ultima_tentativa": datetime.now(timezone.utc).strftime(FORMATO_DATA_UTC),
        }
        self._alterado = True

    def limpar_registro(self, id_ref: str) -> None:
        """Remove o ID do cache negativo caso uma nova tentativa tenha tido sucesso."""
        if id_ref in self.dados:
            del self.dados[id_ref]
            self._alterado = True

    def salvar(self) -> None:
        """Persiste o cache negativo no disco de forma atômica apenas se houve alterações."""
        if not self._alterado:
            return
        ARQUIVO_CACHE_NEGATIVO.parent.mkdir(parents=True, exist_ok=True)
        completo: dict = {}
        if ARQUIVO_CACHE_NEGATIVO.exists():
            try:
                completo = json.loads(ARQUIVO_CACHE_NEGATIVO.read_text(encoding="utf-8"))
                if not isinstance(completo, dict):
                    completo = {}
            except Exception:
                completo = {}

        completo[self.etapa] = dict(sorted(self.dados.items()))
        tmp_path = ARQUIVO_CACHE_NEGATIVO.with_suffix(f"{ARQUIVO_CACHE_NEGATIVO.suffix}.tmp")
        tmp_path.write_text(
            json.dumps(completo, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
        os.replace(tmp_path, ARQUIVO_CACHE_NEGATIVO)
        self._alterado = False
