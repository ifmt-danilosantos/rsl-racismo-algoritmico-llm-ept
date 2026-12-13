"""Funções compartilhadas de normalização lexical e matching bibliográfico.

Fornece primitivas determinísticas para remoção de diacríticos, extração de
sobrenomes normalizados de cadeias de autoria e cálculo de similaridade entre
títulos de obras científicas, usadas nas etapas de deduplicação,
enriquecimento de metadados e auditoria de falsos positivos.
"""

from __future__ import annotations

from difflib import SequenceMatcher
import re
import unicodedata
from datetime import datetime, timezone
import hashlib
import os
from pathlib import Path
import shutil
import tempfile

import pandas as pd

from .constantes import (
    BACKUP_PRE_ESCRITA_ARQUIVOS,
    BACKUP_PRE_ESCRITA_ATIVO,
    BACKUP_PRE_ESCRITA_MAX_VERSOES,
    PASTA_DADOS,
    PASTA_HISTORICO_DADOS,
)

def remover_acentos(texto: str) -> str:
    """Remove marcas diacríticas (acentos) de uma string Unicode via NFKD.

    Args:
        texto: String de entrada possivelmente contendo caracteres acentuados.

    Returns:
        Cadeia equivalente apenas com caracteres base sem marcas combinantes.
    """
    if not texto:
        return ""
    nfkd = unicodedata.normalize("NFKD", str(texto))
    return "".join(c for c in nfkd if not unicodedata.combining(c))


def _normalizar_para_comparacao(texto: str) -> str:
    """Normaliza string para ASCII em minúsculas sem pontuação.

    Args:
        texto: Texto bruto de entrada.

    Returns:
        Texto em caixa baixa, sem diacríticos e com caracteres não
        alfanuméricos substituídos por espaços simples.
    """
    if not texto:
        return ""
    sem_acento = remover_acentos(str(texto).lower())
    return re.sub(r"[^a-z0-9\s]", " ", sem_acento).strip()


def extrair_sobrenomes(autores_str: str | None) -> set[str]:
    """Extrai o conjunto de sobrenomes normalizados de uma lista de autores.

    Suporta registros separados por ponto e vírgula (``;``) ou conjunção
    ``and`` (case-insensitive), tanto no formato invertido
    (``Sobrenome, Nome``) quanto no formato direto (``Nome Sobrenome``).

    Args:
        autores_str: Cadeia textual contendo os autores da publicação.

    Returns:
        Conjunto de sobrenomes normalizados em minúsculas sem acentos com
        comprimento mínimo de 3 caracteres.
    """
    if not autores_str:
        return set()
    sobrenomes: set[str] = set()
    for autor in re.split(r";| and ", str(autores_str), flags=re.IGNORECASE):
        autor_limpo = autor.strip()
        if not autor_limpo:
            continue
        if "," in autor_limpo:
            sobrenome = autor_limpo.split(",", maxsplit=1)[0].strip()
        else:
            partes = autor_limpo.split()
            sobrenome = partes[-1] if partes else ""
        norm = _normalizar_para_comparacao(sobrenome)
        if len(norm) >= 3:
            sobrenomes.add(norm)
    return sobrenomes


def calcular_similaridade_titulos(titulo_a: str, titulo_b: str) -> float:
    """Calcula a razão de similaridade lexical entre dois títulos normalizados.

    Args:
        titulo_a: Primeiro título para comparação.
        titulo_b: Segundo título para comparação.

    Returns:
        Pontuação de similaridade no intervalo ``[0.0, 1.0]`` obtida via
        ``difflib.SequenceMatcher`` após normalização lexical e colapso de
        espaços.
    """
    s1 = re.sub(r"\s+", " ", _normalizar_para_comparacao(titulo_a))
    s2 = re.sub(r"\s+", " ", _normalizar_para_comparacao(titulo_b))
    if not s1 or not s2:
        return 0.0
    if s1 == s2:
        return 1.0
    return SequenceMatcher(None, s1, s2).ratio()

def _hash_rapido(caminho: Path) -> str:
    """Calcula SHA-256 de um arquivo existente para evitar snapshots duplicados."""
    h = hashlib.sha256()
    with caminho.open("rb") as f:
        for bloco in iter(lambda: f.read(65536), b""):
            h.update(bloco)
    return h.hexdigest()


def criar_snapshot_pre_escrita(
    destino: Path,
    pasta_historico: Path = PASTA_HISTORICO_DADOS,
    max_versoes: int = BACKUP_PRE_ESCRITA_MAX_VERSOES,
) -> Path | None:
    """Cria uma cópia datada em ``dados/.historico/`` antes de sobrescrever ``destino``.

    Aplica retenção automática mantendo apenas os ``max_versoes`` snapshots mais
    recentes para o arquivo alvo e ignora a criação caso o último snapshot já
    possua conteúdo idêntico (mesmo SHA-256).
    """
    if not BACKUP_PRE_ESCRITA_ATIVO or max_versoes <= 0:
        return None

    if not destino.exists() or not destino.is_file():
        return None

    # Restringe aos arquivos críticos configurados e localizados em PASTA_DADOS
    try:
        esta_em_dados = destino.resolve().parent == PASTA_DADOS.resolve()
    except OSError:
        esta_em_dados = False

    if not esta_em_dados or destino.name not in BACKUP_PRE_ESCRITA_ARQUIVOS:
        return None

    pasta_historico.mkdir(parents=True, exist_ok=True)
    prefixo = destino.stem
    sufixo = destino.suffix

    snapshots_existentes = sorted(
        pasta_historico.glob(f"{prefixo}_*{sufixo}"),
        key=lambda p: p.stat().st_mtime,
    )

    # Evita duplicar snapshot se o arquivo atual não mudou desde o último backup
    if snapshots_existentes:
        ultimo_snap = snapshots_existentes[-1]
        if (
            ultimo_snap.stat().st_size == destino.stat().st_size
            and _hash_rapido(ultimo_snap) == _hash_rapido(destino)
        ):
            return None

    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S_%fZ")
    caminho_snapshot = pasta_historico / f"{prefixo}_{timestamp}{sufixo}"
    shutil.copy2(destino, caminho_snapshot)

    # Aplica política de retenção (mantém apenas as últimas `max_versoes` cópias)
    todos_snapshots = sorted(
        pasta_historico.glob(f"{prefixo}_*{sufixo}"),
        key=lambda p: p.stat().st_mtime,
    )
    excedentes = len(todos_snapshots) - max_versoes
    if excedentes > 0:
        for antigo in todos_snapshots[:excedentes]:
            try:
                antigo.unlink()
            except OSError:
                pass

    return caminho_snapshot


def salvar_csv_atomico(
    df: pd.DataFrame,
    destino: Path,
    criar_backup: bool = True,
) -> None:
    """Persiste DataFrame em CSV UTF-8 de forma atômica, com snapshot pré-escrita."""
    destino.parent.mkdir(parents=True, exist_ok=True)

    if criar_backup:
        criar_snapshot_pre_escrita(destino)

    fd, temp_path_str = tempfile.mkstemp(
        dir=str(destino.parent),
        prefix=f".{destino.stem}_",
        suffix=".tmp",
    )
    temp_path = Path(temp_path_str)
    try:
        os.close(fd)
        df.to_csv(temp_path, index=False, encoding="utf-8")
        os.replace(temp_path, destino)
    except Exception:
        if temp_path.exists():
            temp_path.unlink(missing_ok=True)
        raise
        
def listar_snapshots(
    nome_arquivo: str,
    pasta_historico: Path = PASTA_HISTORICO_DADOS,
) -> list[Path]:
    """Lista os snapshots disponíveis de um dataset ordenados do mais antigo ao mais recente."""
    p = Path(nome_arquivo)
    if not pasta_historico.exists():
        return []
    return sorted(
        pasta_historico.glob(f"{p.stem}_*{p.suffix}"),
        key=lambda item: item.stat().st_mtime,
    )


def restaurar_ultimo_snapshot(
    nome_arquivo: str,
    pasta_dados: Path = PASTA_DADOS,
    pasta_historico: Path = PASTA_HISTORICO_DADOS,
) -> Path:
    """Restaura a cópia mais recente de ``dados/.historico/`` para ``dados/``."""
    snapshots = listar_snapshots(nome_arquivo, pasta_historico)
    if not snapshots:
        raise FileNotFoundError(
            f"Nenhum snapshot encontrado em '{pasta_historico}' para '{nome_arquivo}'."
        )
    mais_recente = snapshots[-1]
    destino = pasta_dados / nome_arquivo
    shutil.copy2(mais_recente, destino)
    return mais_recente
