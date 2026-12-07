# Criar um pequeno módulo auxiliar evita duplicar lógica entre enriquecer_metadados.py e extrair_resumos_palavras_chave.py
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

DIRETORIO_RAIZ = Path(__file__).resolve().parent.parent
ARQUIVO_CACHE_NEGATIVO = DIRETORIO_RAIZ / "logs" / ".cache_consultas_sem_retorno.json"


def gerar_assinatura_registro(campos: dict[str, str]) -> str:
    """Gera hash SHA-256 determinístico dos metadados usados na busca."""
    conteudo = "|".join(
        f"{k}:{str(v).strip().lower()}" for k, v in sorted(campos.items())
    )
    return hashlib.sha256(conteudo.encode("utf-8")).hexdigest()[:16]


class CacheNegativo:
    """Gerencia o histórico de registros já consultados sem retorno nas APIs."""

    def __init__(self, etapa: str, ativo: bool = True):
        self.etapa = etapa
        self.ativo = ativo
        self.dados: dict[str, dict] = self._carregar()
        self._alterado = False

    def _carregar(self) -> dict[str, dict]:
        if not ARQUIVO_CACHE_NEGATIVO.exists():
            return {}
        try:
            bruto = json.loads(ARQUIVO_CACHE_NEGATIVO.read_text(encoding="utf-8"))
            return bruto.get(self.etapa, {})
        except Exception:
            return {}

    def deve_pular(self, id_ref: str, assinatura: str) -> bool:
        """Retorna True se o ID já foi consultado com os mesmos metadados sem sucesso."""
        if not self.ativo:
            return False
        entrada = self.dados.get(id_ref)
        return bool(entrada and entrada.get("assinatura") == assinatura)

    def registrar_falha(self, id_ref: str, assinatura: str, motivo: str = "sem_retorno_api") -> None:
        """Registra que a consulta atual não encontrou dados novos."""
        self.dados[id_ref] = {
            "assinatura": assinatura,
            "motivo": motivo,
            "ultima_tentativa": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"),
        }
        self._alterado = True

    def limpar_registro(self, id_ref: str) -> None:
        """Remove o ID do cache negativo caso uma nova tentativa tenha tido sucesso."""
        if id_ref in self.dados:
            del self.dados[id_ref]
            self._alterado = True

    def salvar(self) -> None:
        """Persiste o cache negativo no disco apenas se houve alterações."""
        if not self._alterado:
            return
        ARQUIVO_CACHE_NEGATIVO.parent.mkdir(parents=True, exist_ok=True)
        completo: dict = {}
        if ARQUIVO_CACHE_NEGATIVO.exists():
            try:
                completo = json.loads(ARQUIVO_CACHE_NEGATIVO.read_text(encoding="utf-8"))
            except Exception:
                completo = {}
        completo[self.etapa] = dict(sorted(self.dados.items()))
        ARQUIVO_CACHE_NEGATIVO.write_text(
            json.dumps(completo, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
