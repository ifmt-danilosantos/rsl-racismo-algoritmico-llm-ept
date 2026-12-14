"""Gerador de Manifesto de Execução para auditoria e reprodutibilidade (FAIR).

Registra a cada rodada do orquestrador:
    - Identificador único da execução e timestamps UTC (início, fim e duração).
    - Parâmetros de linha de comando (CLI) e modo de execução (``offline``, ``dry_run``).
    - Snapshot completo das chaves ativas de ``dados/00_config_global.csv``.
    - Versão do interpretador Python, sistema operacional e dependências instaladas.
    - Hashes SHA-256 e tamanhos em bytes dos arquivos de entrada, saída e contrato.
    - Status detalhado de cada etapa executada pelo pipeline.
"""

from __future__ import annotations

from datetime import datetime, timezone
import hashlib
from importlib import metadata
import json
from pathlib import Path
import platform
import sys
from typing import Any
import uuid

from .constantes import CONFIG, DATAPACKAGE_PATH, DIRETORIO_RAIZ, PASTA_LOGS
from .io_datapackage import salvar_texto_atomico

ARQUIVO_MANIFESTO_PADRAO: Path = PASTA_LOGS / "manifesto_execucao.json"

PACOTES_RASTREADOS: tuple[str, ...] = (
    "pandas",
    "requests",
    "matplotlib",
    "seaborn",
    "numpy",
    "frictionless",
)


def calcular_sha256_arquivo(caminho: Path) -> str | None:
    """Calcula o digest SHA-256 de um arquivo em blocos de 64 KiB.

    Retorna ``None`` caso o arquivo não exista no momento da aferição.

    Args:
        caminho: Caminho do arquivo a ser lido em disco.

    Returns:
        Digest hexadecimal SHA-256 em letras minúsculas, ou ``None`` se o
        caminho não existir ou não for um arquivo regular.
    """
    if not caminho.exists() or not caminho.is_file():
        return None

    sha256 = hashlib.sha256()
    with caminho.open("rb") as f:
        for bloco in iter(lambda: f.read(65536), b""):
            sha256.update(bloco)
    return sha256.hexdigest()


def _caminho_relativo_seguro(caminho: Path) -> str:
    """Converte um ``Path`` para caminho relativo à raiz do repositório em POSIX.

    Args:
        caminho: Caminho a ser convertido.

    Returns:
        Caminho relativo a ``DIRETORIO_RAIZ`` em formato POSIX quando dentro
        da árvore do repositório; caso contrário, o próprio caminho em POSIX.
    """
    try:
        return caminho.resolve().relative_to(DIRETORIO_RAIZ.resolve()).as_posix()
    except ValueError:
        return caminho.as_posix()


def coletar_inventario_arquivos(
    caminhos: list[Path] | tuple[Path, ...],
) -> list[dict[str, Any]]:
    """Gera o inventário com hash SHA-256, tamanho e status de existência.

    Deduplica entradas que apontam para o mesmo caminho relativo normalizado
    preservando a ordem da primeira ocorrência.

    Args:
        caminhos: Sequência de caminhos de arquivos a inspecionar.

    Returns:
        Lista de dicionários contendo ``caminho``, ``existe``, ``sha256``,
        ``tamanho_bytes`` e ``modificado_utc``.
    """
    inventario: list[dict[str, Any]] = []
    vistos: set[str] = set()

    for caminho in caminhos:
        rel = _caminho_relativo_seguro(caminho)
        if rel in vistos:
            continue
        vistos.add(rel)

        existe = caminho.exists() and caminho.is_file()
        sha256 = calcular_sha256_arquivo(caminho) if existe else None
        tamanho = caminho.stat().st_size if existe else None
        modificado_utc = (
            datetime.fromtimestamp(
                caminho.stat().st_mtime, tz=timezone.utc
            ).strftime("%Y-%m-%dT%H:%M:%SZ")
            if existe
            else None
        )

        inventario.append(
            {
                "caminho": rel,
                "existe": existe,
                "sha256": sha256,
                "tamanho_bytes": tamanho,
                "modificado_utc": modificado_utc,
            }
        )

    return inventario


def coletar_ambiente_execucao() -> dict[str, Any]:
    """Captura informações do interpretador Python, SO e dependências.

    Returns:
        Dicionário com versão e implementação do Python, executável,
        sistema operacional, arquitetura e versões dos pacotes em
        ``PACOTES_RASTREADOS``.
    """
    dependencias: dict[str, str] = {}
    for pacote in PACOTES_RASTREADOS:
        try:
            dependencias[pacote] = metadata.version(pacote)
        except metadata.PackageNotFoundError:
            dependencias[pacote] = "nao_instalado"

    return {
        "python_versao": platform.python_version(),
        "python_implementacao": platform.python_implementation(),
        "executavel": sys.executable,
        "sistema_operacional": platform.platform(),
        "arquitetura": platform.machine(),
        "dependencias": dependencias,
    }


class ManifestoExecucao:
    """Construtor e persistidor do manifesto de linhagem da execução."""

    def __init__(
        self,
        familia: str,
        orquestrador: str,
        argumentos_cli: dict[str, Any] | None = None,
        caminho_manifesto: Path = ARQUIVO_MANIFESTO_PADRAO,
        config_snapshot: dict[str, str] | None = None,
    ) -> None:
        """Inicializa o manifesto e captura o instante inicial e o ambiente.

        Args:
            familia: Identificador da família metodológica executada (ex.:
                ``"01"``).
            orquestrador: Nome ou identificador do script orquestrador.
            argumentos_cli: Dicionário opcional de parâmetros recebidos via
                linha de comando.
            caminho_manifesto: Caminho do arquivo JSON onde o manifesto será
                persistido; padrão em ``ARQUIVO_MANIFESTO_PADRAO``.
            config_snapshot: Cópia opcional da configuração global; se
                ``None``, captura ``CONFIG.todas()`` na inicialização.
        """
        self.execucao_id: str = str(uuid.uuid4())
        self.familia: str = familia
        self.orquestrador: str = orquestrador
        self.argumentos_cli: dict[str, Any] = argumentos_cli or {}
        self.caminho_manifesto: Path = caminho_manifesto

        self._inicio_dt: datetime = datetime.now(timezone.utc)
        self.inicio_utc: str = self._inicio_dt.strftime("%Y-%m-%dT%H:%M:%SZ")

        # Snapshot inicial antes de qualquer mutação nos arquivos
        self._snapshot_config: dict[str, str] = (
            dict(config_snapshot) if config_snapshot is not None else CONFIG.todas()
        )
        self._ambiente: dict[str, Any] = coletar_ambiente_execucao()
        self._entradas: list[dict[str, Any]] = []
        self._saidas: list[dict[str, Any]] = []
        self._etapas: list[dict[str, Any]] = []

    def registrar_entradas(
        self, arquivos: list[Path] | tuple[Path, ...]
    ) -> None:
        """Captura os hashes SHA-256 dos artefatos de entrada antes do pipeline.

        Inclui automaticamente ``DATAPACKAGE_PATH`` no inventário de entrada.

        Args:
            arquivos: Sequência de caminhos de arquivos de entrada da rodada.
        """
        todos = [DATAPACKAGE_PATH, *arquivos]
        self._entradas = coletar_inventario_arquivos(todos)

    def registrar_etapa(
        self,
        chave: str,
        nome: str,
        status: str,
        codigo_retorno: int,
        duracao_segundos: float,
    ) -> None:
        """Registra o desfecho individual de uma etapa executada ou ignorada.

        Args:
            chave: Chave identificadora da etapa no orquestrador.
            nome: Nome legível ou do módulo da etapa.
            status: Estado textual final da etapa.
            codigo_retorno: Código numérico de saída da etapa.
            duracao_segundos: Duração observada da etapa em segundos.
        """
        self._etapas.append(
            {
                "chave": chave,
                "nome": nome,
                "status": status,
                "codigo_retorno": codigo_retorno,
                "duracao_segundos": round(duracao_segundos, 3),
            }
        )

    def registrar_saidas(
        self, arquivos: list[Path] | tuple[Path, ...]
    ) -> None:
        """Captura os hashes SHA-256 dos artefatos produzidos após o pipeline.

        Args:
            arquivos: Sequência de caminhos de arquivos de saída produzidos ou
                atualizados na rodada.
        """
        self._saidas = coletar_inventario_arquivos(arquivos)

    def finalizar_e_salvar(
        self,
        status_geral: str,
        limite_historico: int = 50,
    ) -> dict[str, Any]:
        """Consolida o registro da rodada e persiste atomicamente em JSON.

        Atualiza ``ultima_execucao`` e anexa a rodada a
        ``historico_execucoes`` preservando até ``limite_historico`` entradas
        anteriores quando o arquivo já existir.

        Args:
            status_geral: Status consolidado da execução completa.
            limite_historico: Quantidade máxima de execuções mantidas em
                ``historico_execucoes``; se ``<= 0``, não trunca o histórico.

        Returns:
            Dicionário completo correspondente ao registro da rodada atual.
        """
        fim_dt = datetime.now(timezone.utc)
        duracao_total = (fim_dt - self._inicio_dt).total_seconds()

        registro_rodada: dict[str, Any] = {
            "execucao_id": self.execucao_id,
            "familia": self.familia,
            "orquestrador": self.orquestrador,
            "status_geral": status_geral,
            "inicio_utc": self.inicio_utc,
            "fim_utc": fim_dt.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "duracao_total_segundos": round(duracao_total, 3),
            "argumentos_cli": self.argumentos_cli,
            "config_global_snapshot": self._snapshot_config,
            "ambiente": self._ambiente,
            "artefatos_entrada": self._entradas,
            "artefatos_saida": self._saidas,
            "etapas_executadas": self._etapas,
        }

        documento: dict[str, Any] = {
            "schema_version": "1.0.0",
            "ultima_execucao": registro_rodada,
            "historico_execucoes": [],
        }

        if self.caminho_manifesto.exists():
            try:
                existente = json.loads(
                    self.caminho_manifesto.read_text(encoding="utf-8")
                )
                if isinstance(existente, dict):
                    historico_antigo = existente.get("historico_execucoes", [])
                    if isinstance(historico_antigo, list):
                        documento["historico_execucoes"] = historico_antigo
            except (json.JSONDecodeError, OSError):
                pass

        documento["historico_execucoes"].append(registro_rodada)
        if limite_historico > 0:
            documento["historico_execucoes"] = documento[
                "historico_execucoes"
            ][-limite_historico:]

        conteudo_json = json.dumps(documento, ensure_ascii=False, indent=2)
        salvar_texto_atomico(conteudo_json + "\n", self.caminho_manifesto)
        return registro_rodada
