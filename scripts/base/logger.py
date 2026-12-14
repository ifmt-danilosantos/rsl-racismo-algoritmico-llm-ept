#!/usr/bin/env python3
"""Sistema de logging estruturado e unificado do pipeline RSL PRISMA.

Fornece um logger padronizado sob a hierarquia ``rsl.<etapa>`` que escreve
simultaneamente:
    1. No console (``sys.stderr``), com formatação concisa e legível para
       acompanhamento interativo sem interferir na saída estruturada ``--json``
       em ``sys.stdout``.
    2. No arquivo persistente ``logs/pipeline.log`` (com rotação automática
       e encoding UTF-8), incluindo carimbo temporal UTC, nível, etapa,
       identificador de processo/thread e traceback completo em exceções.

Governança via ``00_config_global.csv`` / variáveis de ambiente:
    - ``LOG_NIVEL_CONSOLE`` (padrão: ``INFO``)
    - ``LOG_NIVEL_ARQUIVO`` (padrão: ``DEBUG``)
    - ``LOG_ARQUIVO_MAX_BYTES`` (padrão: ``5242880`` — 5 MB)
    - ``LOG_ARQUIVO_BACKUPS`` (padrão: ``3``)
"""

from __future__ import annotations

import logging
from logging.handlers import RotatingFileHandler
import os
from pathlib import Path
import sys
import threading
import time
from typing import TextIO

# Resolve caminhos base sem criar dependência circular com base/__init__.py
_DIRETORIO_BASE: Path = Path(__file__).resolve().parents[2]
_PASTA_LOGS: Path = _DIRETORIO_BASE / "logs"
ARQUIVO_PIPELINE_LOG: Path = _PASTA_LOGS / "pipeline.log"

_LOGGER_RAIZ_NOME: str = "rsl"
_LOCK_CONFIG: threading.RLock = threading.RLock()
_INICIALIZADO: bool = False
_HANDLER_CONSOLE: logging.StreamHandler[TextIO] | None = None
_HANDLER_ARQUIVO: RotatingFileHandler | None = None


class _FormatadorUTC(logging.Formatter):
    """Formatador que força timestamps em UTC (ISO-8601 / padronizado)."""

    converter = time.gmtime


class _FormatadorConsole(logging.Formatter):
    """Formatador conciso para console com suporte opcional a cores ANSI."""

    _CORES: dict[int, str] = {
        logging.DEBUG: "\033[36m",       # Ciano
        logging.INFO: "\033[32m",        # Verde
        logging.WARNING: "\033[33m",     # Amarelo
        logging.ERROR: "\033[31m",       # Vermelho
        logging.CRITICAL: "\033[1;31m",  # Vermelho negrito
    }
    _RESET: str = "\033[0m"

    def __init__(self, usar_cores: bool = False) -> None:
        """Inicializa o formatador de console com nome curto de etapa.

        Args:
            usar_cores: Se ``True``, envolve a mensagem formatada com códigos
                ANSI correspondentes ao nível do registro.
        """
        super().__init__(
            fmt="[%(asctime)s] [%(levelname)-7s] [%(etapa_curta)s] %(message)s",
            datefmt="%H:%M:%S",
        )
        self.usar_cores = usar_cores

    def format(self, record: logging.LogRecord) -> str:
        """Formata o registro adicionando ``etapa_curta`` e cor opcional.

        Args:
            record: Registro de log a ser formatado.

        Returns:
            Texto formatado para exibição no console.
        """
        nome = record.name
        record.etapa_curta = (
            nome[len(_LOGGER_RAIZ_NOME) + 1 :]
            if nome.startswith(f"{_LOGGER_RAIZ_NOME}.")
            else nome
        )
        texto = super().format(record)
        if self.usar_cores and record.levelno in self._CORES:
            cor = self._CORES[record.levelno]
            return f"{cor}{texto}{self._RESET}"
        return texto


def _parse_nivel(valor: str | int | None, padrao: int) -> int:
    """Converte nome ou número de nível de log para constante ``logging``.

    Args:
        valor: Nome textual de nível (ex.: ``"INFO"``), código numérico ou
            ``None``.
        padrao: Nível inteiro retornado quando ``valor`` é vazio, ``None`` ou
            inválido.

    Returns:
        Constante numérica de nível do módulo ``logging``.
    """
    if isinstance(valor, int):
        return valor
    if not valor:
        return padrao
    nivel = getattr(logging, str(valor).strip().upper(), None)
    return nivel if isinstance(nivel, int) else padrao


def _suporta_ansi(stream: TextIO) -> bool:
    """Detecta se o stream de saída suporta sequências de cor ANSI.

    Args:
        stream: Fluxo de saída onde o log de console será escrito.

    Returns:
        ``True`` quando ``NO_COLOR`` não está definido e o stream possui
        ``isatty()`` verdadeiro; ``False`` caso contrário.
    """
    if os.getenv("NO_COLOR"):
        return False
    try:
        return hasattr(stream, "isatty") and stream.isatty()
    except Exception:
        return False


def inicializar_logging(
    *,
    arquivo_log: Path = ARQUIVO_PIPELINE_LOG,
    nivel_console: str | int | None = None,
    nivel_arquivo: str | int | None = None,
    max_bytes: int | None = None,
    backup_count: int | None = None,
    forcar_reconfiguracao: bool = False,
) -> logging.Logger:
    """Configura de forma idempotente os handlers de console e arquivo do pipeline.

    Args:
        arquivo_log: Caminho do arquivo de log consolidado (padrão: ``logs/pipeline.log``).
        nivel_console: Nível mínimo exibido no console (padrão: ``LOG_NIVEL_CONSOLE`` ou ``INFO``).
        nivel_arquivo: Nível mínimo gravado em disco (padrão: ``LOG_NIVEL_ARQUIVO`` ou ``DEBUG``).
        max_bytes: Tamanho máximo de cada arquivo antes da rotação (padrão: 5 MB).
        backup_count: Quantidade de arquivos rotacionados mantidos (padrão: 3).
        forcar_reconfiguracao: Se ``True``, recria os handlers existentes.

    Returns:
        Instância do logger raiz ``rsl``.
    """
    global _INICIALIZADO, _HANDLER_CONSOLE, _HANDLER_ARQUIVO

    with _LOCK_CONFIG:
        logger_raiz = logging.getLogger(_LOGGER_RAIZ_NOME)
        if _INICIALIZADO and not forcar_reconfiguracao:
            return logger_raiz

        # Remove handlers prévios se houver reconfiguração explícita
        for h in list(logger_raiz.handlers):
            logger_raiz.removeHandler(h)
            try:
                h.close()
            except Exception:
                pass
        _HANDLER_CONSOLE = None
        _HANDLER_ARQUIVO = None

        lvl_console = _parse_nivel(
            nivel_console if nivel_console is not None else os.getenv("LOG_NIVEL_CONSOLE"),
            logging.INFO,
        )
        lvl_arquivo = _parse_nivel(
            nivel_arquivo if nivel_arquivo is not None else os.getenv("LOG_NIVEL_ARQUIVO"),
            logging.DEBUG,
        )
        limite_bytes = (
            max_bytes
            if max_bytes is not None
            else int(os.getenv("LOG_ARQUIVO_MAX_BYTES", str(5 * 1024 * 1024)))
        )
        qtd_backups = (
            backup_count
            if backup_count is not None
            else int(os.getenv("LOG_ARQUIVO_BACKUPS", "3"))
        )

        logger_raiz.setLevel(min(lvl_console, lvl_arquivo))
        logger_raiz.propagate = False

        # 1. Handler de Console (stderr para manter stdout limpo para --json)
        stream_console = sys.stderr
        handler_console = logging.StreamHandler(stream_console)
        handler_console.setLevel(lvl_console)
        handler_console.setFormatter(
            _FormatadorConsole(usar_cores=_suporta_ansi(stream_console))
        )
        logger_raiz.addHandler(handler_console)
        _HANDLER_CONSOLE = handler_console

        # 2. Handler de Arquivo Rotativo (logs/pipeline.log)
        try:
            arquivo_log.parent.mkdir(parents=True, exist_ok=True)
            handler_arquivo = RotatingFileHandler(
                filename=str(arquivo_log),
                maxBytes=limite_bytes,
                backupCount=qtd_backups,
                encoding="utf-8",
            )
            handler_arquivo.setLevel(lvl_arquivo)
            handler_arquivo.setFormatter(
                _FormatadorUTC(
                    fmt=(
                        "%(asctime)s UTC | %(levelname)-8s | %(name)-34s | "
                        "%(threadName)s | %(message)s"
                    ),
                    datefmt="%Y-%m-%d %H:%M:%S",
                )
            )
            logger_raiz.addHandler(handler_arquivo)
            _HANDLER_ARQUIVO = handler_arquivo
        except OSError as exc:
            # Degradação graciosa: mantém execução apenas no console se disco estiver somente-leitura
            logger_raiz.warning(
                "Não foi possível abrir '%s' para gravação de log (%s). "
                "Seguindo apenas com saída no console.",
                arquivo_log,
                exc,
            )

        # Reduz ruído de bibliotecas HTTP subjacentes no log
        for lib_ruidosa in ("urllib3", "requests", "charset_normalizer"):
            logging.getLogger(lib_ruidosa).setLevel(logging.WARNING)

        _INICIALIZADO = True
        return logger_raiz


def obter_logger(
    etapa: str,
    familia: str | None = None,
    nivel_console: str | int | None = None,
) -> logging.Logger:
    """Retorna um logger filho configurado para uma etapa específica do pipeline.

    Exemplo de uso::

        from base import obter_logger
        logger = obter_logger("enriquecer_metadados", familia="01")
        logger.info("Iniciando consulta em cascata para %d registros...", total)

    Args:
        etapa: Nome lógico do script ou componente (ex.: ``"verificar_links"``).
        familia: Prefixo opcional da família PRISMA (ex.: ``"01"`` -> ``rsl.01.verificar_links``).
        nivel_console: Sobrescrita opcional do nível de saída no console para esta execução.

    Returns:
        ``logging.Logger`` pronto para uso imediato.
    """
    logger_raiz = inicializar_logging(nivel_console=nivel_console)
    if nivel_console is not None:
        with _LOCK_CONFIG:
            lvl = _parse_nivel(nivel_console, logging.INFO)
            if _HANDLER_CONSOLE is not None:
                _HANDLER_CONSOLE.setLevel(lvl)
            if logger_raiz.level == logging.NOTSET or lvl < logger_raiz.level:
                logger_raiz.setLevel(lvl)

    etapa_limpa = etapa.strip().removesuffix(".py")
    if familia:
        nome_completo = f"{_LOGGER_RAIZ_NOME}.{familia.strip()}.{etapa_limpa}"
    else:
        nome_completo = f"{_LOGGER_RAIZ_NOME}.{etapa_limpa}"
    return logging.getLogger(nome_completo)


def configurar_modo_json(ativo: bool = True) -> None:
    """Ajusta o console para ``ERROR`` quando ``--json`` está ativo.

    Garante que o ``stdout``/terminal não receba mensagens informativas
    intercaladas ao payload JSON final, preservando o registro completo
    em ``logs/pipeline.log``.

    Args:
        ativo: Se ``True``, restringe o handler de console a ``logging.ERROR``;
            se ``False``, restaura o nível de ``LOG_NIVEL_CONSOLE`` (padrão
            ``INFO``).
    """
    logger_raiz = inicializar_logging()
    with _LOCK_CONFIG:
        if _HANDLER_CONSOLE is not None:
            if ativo:
                _HANDLER_CONSOLE.setLevel(logging.ERROR)
            else:
                lvl = _parse_nivel(
                    os.getenv("LOG_NIVEL_CONSOLE"), logging.INFO
                )
                _HANDLER_CONSOLE.setLevel(lvl)
                if logger_raiz.level == logging.NOTSET or lvl < logger_raiz.level:
                    logger_raiz.setLevel(lvl)


def registrar_separador_etapa(
    logger: logging.Logger,
    titulo: str,
    dry_run: bool = False,
) -> None:
    """Emite cabeçalho visual padronizado no console e no arquivo de log.

    Args:
        logger: Instância de ``logging.Logger`` usada para emitir as linhas.
        titulo: Título descritivo da etapa ou bloco de execução.
        dry_run: Se ``True``, prefixa o título com ``"[DRY-RUN] "``.
    """
    prefixo = "[DRY-RUN] " if dry_run else ""
    logger.info("=" * 68)
    logger.info("%s%s", prefixo, titulo)
    logger.info("=" * 68)
