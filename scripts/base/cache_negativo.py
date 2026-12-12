"""Módulo utilitário de cache negativo para consultas a APIs bibliográficas.

Evita a duplicação de lógica e requisições redundantes entre etapas do pipeline
(como enriquecimento de metadados e extração de resumos/palavras-chave). O cache
armazena assinaturas determinísticas (hashes SHA-256 truncados) de registros que
não retornaram resultados em consultas anteriores, suportando expiração por TTL
(Time-To-Live) e escrita atômica em disco.
"""

from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
from typing import Any

DIRETORIO_RAIZ: Path = Path(__file__).resolve().parent.parent
ARQUIVO_CACHE_NEGATIVO: Path = (
    DIRETORIO_RAIZ / "logs" / ".cache_consultas_sem_retorno.json"
)
FORMATO_DATA_UTC: str = "%Y-%m-%d %H:%M:%S UTC"


def gerar_assinatura_registro(campos: dict[str, str]) -> str:
    """Gera um hash SHA-256 determinístico dos metadados usados na busca.

    Ordena as chaves do dicionário e normaliza valores (remoção de espaços
    nas extremidades e conversão para minúsculas) antes de calcular o digest,
    garantindo que pequenas variações de formatação não invalidem o cache.

    Args:
        campos: Dicionário mapeando nomes de campos aos seus respectivos valores
            utilizados como parâmetros de busca (ex.: título, DOI, autores).

    Returns:
        str: Primeiros 16 caracteres hexadecimais do hash SHA-256 resultante.
    """
    conteudo = "|".join(
        f"{k}:{str(v or '').strip().lower()}" for k, v in sorted(campos.items())
    )
    return hashlib.sha256(conteudo.encode("utf-8")).hexdigest()[:16]


class CacheNegativo:
    """Gerencia o histórico de registros consultados sem retorno nas APIs.

    Isola entradas por ``etapa`` dentro de um arquivo JSON compartilhado,
    permitindo invalidação automática caso os metadados do registro sejam
    alterados (via comparação de assinatura) ou caso o tempo de vida (TTL)
    configure expiração.

    Attributes:
        etapa: Identificador do estágio do pipeline (namespace no JSON).
        ativo: Indica se a verificação de cache deve bloquear novas consultas.
        ttl_dias: Tempo máximo de validade de uma entrada em dias. Se ``None``,
            as entradas nunca expiram por tempo.
        dados: Mapeamento em memória de ``id_ref`` para seus metadados de falha.
    """

    def __init__(
        self,
        etapa: str,
        ativo: bool = True,
        ttl_dias: int | None = None,
    ) -> None:
        """Inicializa a instância e carrega o cache existente do disco.

        Args:
            etapa: Nome da etapa do fluxo de processamento (ex.: ``"metadados"``).
            ativo: Se ``False``, ``deve_pular`` sempre retornará ``False``, mas
                novas falhas ainda podem ser registradas.
            ttl_dias: Número de dias até que um registro sem retorno seja
                elegível para nova tentativa. ``None`` desativa a expiração.
        """
        self.etapa: str = etapa
        self.ativo: bool = ativo
        self.ttl_dias: int | None = ttl_dias
        self.dados: dict[str, dict[str, Any]] = self._carregar()
        self._alterado: bool = False

    def _carregar(self) -> dict[str, dict[str, Any]]:
        """Carrega os dados da etapa atual a partir do arquivo JSON de cache.

        Returns:
            dict[str, dict[str, Any]]: Dicionário indexado por ``id_ref`` ou
            dicionário vazio caso o arquivo não exista ou esteja inválido.
        """
        if not ARQUIVO_CACHE_NEGATIVO.exists():
            return {}
        try:
            bruto = json.loads(ARQUIVO_CACHE_NEGATIVO.read_text(encoding="utf-8"))
            etapa_dados = bruto.get(self.etapa, {})
            return etapa_dados if isinstance(etapa_dados, dict) else {}
        except (OSError, json.JSONDecodeError, AttributeError):
            return {}

    def _expirou(self, entrada: dict[str, Any]) -> bool:
        """Verifica se uma entrada do cache ultrapassou o limite ``ttl_dias``.

        Args:
            entrada: Dicionário de metadados associado a um ``id_ref``.

        Returns:
            bool: ``True`` se o registro expirou ou possui timestamp inválido;
            ``False`` caso contrário ou se ``ttl_dias`` for ``None``.
        """
        if self.ttl_dias is None:
            return False
        data_str = entrada.get("ultima_tentativa", "")
        if not data_str:
            return True
        try:
            dt_tentativa = datetime.strptime(
                data_str, FORMATO_DATA_UTC
            ).replace(tzinfo=timezone.utc)
            idade_dias = (
                datetime.now(timezone.utc) - dt_tentativa
            ).total_seconds() / 86400.0
            return idade_dias >= self.ttl_dias
        except ValueError:
            return True

    def deve_pular(self, id_ref: str, assinatura: str) -> bool:
        """Avalia se a consulta para um registro deve ser ignorada.

        Args:
            id_ref: Identificador único da referência bibliográfica.
            assinatura: Hash gerado por ``gerar_assinatura_registro`` para os
                metadados atuais do registro.

        Returns:
            bool: ``True`` se o cache estiver ativo, a assinatura coincidir com
            a tentativa anterior e o TTL não tiver expirado.
        """
        if not self.ativo:
            return False
        entrada = self.dados.get(id_ref)
        if not entrada or entrada.get("assinatura") != assinatura:
            return False
        return not self._expirou(entrada)

    def registrar_falha(
        self,
        id_ref: str,
        assinatura: str,
        motivo: str = "sem_retorno_api",
    ) -> None:
        """Registra ou atualiza uma falha de consulta no cache negativo.

        Incrementa o contador de tentativas caso a assinatura seja idêntica à
        anterior ou reinicia a contagem em 1 se os metadados mudaram.

        Args:
            id_ref: Identificador único da referência bibliográfica.
            assinatura: Hash determinístico dos metadados consultados.
            motivo: Código descritivo da falha (padrão: ``"sem_retorno_api"``).
        """
        anterior = self.dados.get(id_ref, {})
        tentativas = (
            int(anterior.get("tentativas", 0)) + 1
            if anterior.get("assinatura") == assinatura
            else 1
        )
        self.dados[id_ref] = {
            "assinatura": assinatura,
            "motivo": motivo,
            "tentativas": tentativas,
            "ultima_tentativa": datetime.now(timezone.utc).strftime(
                FORMATO_DATA_UTC
            ),
        }
        self._alterado = True

    def limpar_registro(self, id_ref: str) -> None:
        """Remove o identificador do cache negativo após uma consulta bem-sucedida.

        Args:
            id_ref: Identificador único da referência a ser removida.
        """
        if id_ref in self.dados:
            del self.dados[id_ref]
            self._alterado = True

    def salvar(self) -> None:
        """Persiste o cache negativo em disco de forma atômica se houve alterações.

        Relê o arquivo completo antes de gravar para preservar dados de outras
        etapas concorrentes, escreve em um arquivo temporário ``.tmp`` e usa
        ``os.replace`` para evitar corrupção em caso de interrupção.
        """
        if not self._alterado:
            return
        ARQUIVO_CACHE_NEGATIVO.parent.mkdir(parents=True, exist_ok=True)
        completo: dict[str, Any] = {}
        if ARQUIVO_CACHE_NEGATIVO.exists():
            try:
                completo = json.loads(
                    ARQUIVO_CACHE_NEGATIVO.read_text(encoding="utf-8")
                )
                if not isinstance(completo, dict):
                    completo = {}
            except (OSError, json.JSONDecodeError):
                completo = {}

        completo[self.etapa] = dict(sorted(self.dados.items()))
        tmp_path = ARQUIVO_CACHE_NEGATIVO.with_suffix(
            f"{ARQUIVO_CACHE_NEGATIVO.suffix}.tmp"
        )
        tmp_path.write_text(
            json.dumps(completo, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
        os.replace(tmp_path, ARQUIVO_CACHE_NEGATIVO)
        self._alterado = False
