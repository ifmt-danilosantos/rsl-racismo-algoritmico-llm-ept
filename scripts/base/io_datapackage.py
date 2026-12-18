"""Funções compartilhadas de I/O do datapackage.json, restrições de domínio e escrita atômica.

Fornece primitivas determinísticas para leitura do esquema Frictionless
(``datapackage.json``), resolução de caminhos e esquemas de recursos,
extração de restrições (``enum``, ``pattern``, ``required``) e persistência
atômica de CSV e texto com snapshots pré-escrita.
"""

from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import tempfile
from typing import Any

import pandas as pd

from .constantes import (
    BACKUP_PRE_ESCRITA_ARQUIVOS,
    BACKUP_PRE_ESCRITA_ATIVO,
    BACKUP_PRE_ESCRITA_MAX_VERSOES,
    DATAPACKAGE_PATH,
    DIRETORIO_RAIZ,
    PASTA_DADOS,
    PASTA_HISTORICO_DADOS,
    RELATORIO_ORQUESTRADOR_MAX_VERSOES,
)
from .matching_bibliografico import remover_acentos


# ==============================================================================
# 1. SNAPSHOTS PRÉ-ESCRITA E PERSISTÊNCIA ATÔMICA
# ==============================================================================


def _hash_rapido(caminho: Path) -> str:
    """Calcula SHA-256 de um arquivo existente para evitar snapshots duplicados.

    Args:
        caminho: Caminho do arquivo em disco a ser lido em blocos.

    Returns:
        Digest hexadecimal SHA-256 em letras minúsculas.
    """
    h = hashlib.sha256()
    with caminho.open("rb") as f:
        for bloco in iter(lambda: f.read(65536), b""):
            h.update(bloco)
    return h.hexdigest()


def _salvar_versao_historico_relatorio(
    conteudo: str,
    caminho_relatorio: Path,
    execucao_id: str | None = None,
    max_versoes: int = RELATORIO_ORQUESTRADOR_MAX_VERSOES,
) -> Path | None:
    if max_versoes <= 0:
        return None

    pasta_hist = caminho_relatorio.parent / ".historico"
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    sufixo_id = re.sub(r"[^A-Za-z0-9_-]", "", (execucao_id or ""))[:8]
    tag_id = f"_{sufixo_id}" if sufixo_id else ""
    nome_base = caminho_relatorio.stem
    ext = caminho_relatorio.suffix or ".md"

    arq_versao = pasta_hist / f"{nome_base}_{stamp}{tag_id}{ext}"
    salvar_texto_atomico(conteudo, arq_versao)

    padrao_glob = f"{nome_base}_*{ext}"
    snapshots = sorted(pasta_hist.glob(padrao_glob), key=lambda p: p.name)
    for antigo in snapshots[:-max_versoes]:
        antigo.unlink(missing_ok=True)

    return arq_versao
    

def criar_snapshot_pre_escrita(
    destino: Path,
    pasta_historico: Path = PASTA_HISTORICO_DADOS,
    max_versoes: int = BACKUP_PRE_ESCRITA_MAX_VERSOES,
    pasta_dados: Path | None = None,
    *,
    ativo: bool | None = None,
    arquivos_permitidos: set[str] | frozenset[str] | None = None,
) -> Path | None:
    """Cria uma cópia datada em ``dados/.historico/`` antes de sobrescrever ``destino``.

    Aplica retenção automática mantendo apenas os ``max_versoes`` snapshots mais
    recentes para o arquivo alvo e ignora a criação caso o último snapshot já
    possua conteúdo idêntico (mesmo SHA-256).

    Args:
        destino: Caminho do arquivo que será sobrescrito.
        pasta_historico: Diretório onde os snapshots são armazenados.
        max_versoes: Número máximo de versões mantidas para o mesmo arquivo.
        pasta_dados: Diretório base esperado para ``destino``; se ``None``,
            utiliza ``PASTA_DADOS``.
        ativo: Sobrescreve ``BACKUP_PRE_ESCRITA_ATIVO`` quando informado.
        arquivos_permitidos: Conjunto de nomes de arquivo elegíveis para
            snapshot; se ``None``, utiliza ``BACKUP_PRE_ESCRITA_ARQUIVOS``.

    Returns:
        Caminho do snapshot criado, ou ``None`` quando desabilitado, não
        elegível, inexistente ou sem alteração de conteúdo.
    """
    habilitado = BACKUP_PRE_ESCRITA_ATIVO if ativo is None else ativo
    if not habilitado or max_versoes <= 0:
        return None

    if not destino.exists() or not destino.is_file():
        return None

    base_dados = pasta_dados if pasta_dados is not None else PASTA_DADOS
    try:
        esta_em_dados = destino.resolve().parent == base_dados.resolve()
    except OSError:
        esta_em_dados = False

    permitidos = (
        BACKUP_PRE_ESCRITA_ARQUIVOS
        if arquivos_permitidos is None
        else arquivos_permitidos
    )

    if not esta_em_dados or destino.name not in permitidos:
        return None

    pasta_historico.mkdir(parents=True, exist_ok=True)
    prefixo = destino.stem
    sufixo = destino.suffix

    snapshots_existentes = sorted(
        pasta_historico.glob(f"{prefixo}_*{sufixo}"),
        key=lambda p: p.stat().st_mtime,
    )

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
    """Persiste DataFrame em CSV UTF-8 de forma atômica, com snapshot pré-escrita.

    Args:
        df: DataFrame a ser serializado sem coluna de índice.
        destino: Caminho final do arquivo CSV de saída.
        criar_backup: Se ``True``, tenta gerar snapshot pré-escrita antes da
            substituição atômica.
    """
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


def salvar_texto_atomico(
    conteudo: str,
    destino: Path,
    encoding: str = "utf-8",
) -> None:
    """Persiste conteúdo textual (Markdown, JSON, logs) de forma atômica.

    Args:
        conteudo: Texto completo a ser gravado no arquivo de destino.
        destino: Caminho final do arquivo textual.
        encoding: Codificação de caracteres utilizada na escrita.
    """
    destino.parent.mkdir(parents=True, exist_ok=True)

    fd, temp_path_str = tempfile.mkstemp(
        dir=str(destino.parent),
        prefix=f".{destino.stem}_",
        suffix=".tmp",
    )
    temp_path = Path(temp_path_str)
    try:
        os.close(fd)
        temp_path.write_text(conteudo, encoding=encoding)
        os.replace(temp_path, destino)
    except Exception:
        if temp_path.exists():
            temp_path.unlink(missing_ok=True)
        raise


def listar_snapshots(
    nome_arquivo: str,
    pasta_historico: Path = PASTA_HISTORICO_DADOS,
) -> list[Path]:
    """Lista os snapshots disponíveis de um dataset ordenados do mais antigo ao mais recente.

    Args:
        nome_arquivo: Nome do arquivo de referência (ex.: ``01_identificacao_bruta.csv``).
        pasta_historico: Diretório onde os snapshots são pesquisados.

    Returns:
        Lista de caminhos de snapshots ordenados por ``st_mtime`` ascendente.
    """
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
    """Restaura a cópia mais recente de ``dados/.historico/`` para ``dados/``.

    Args:
        nome_arquivo: Nome do arquivo a ser restaurado no diretório de dados.
        pasta_dados: Diretório de destino para restauração.
        pasta_historico: Diretório de origem dos snapshots.

    Returns:
        Caminho do arquivo de snapshot utilizado na restauração.

    Raises:
        FileNotFoundError: Quando não há snapshots disponíveis para
            ``nome_arquivo`` em ``pasta_historico``.
    """
    snapshots = listar_snapshots(nome_arquivo, pasta_historico)
    if not snapshots:
        raise FileNotFoundError(
            f"Nenhum snapshot encontrado em '{pasta_historico}' para '{nome_arquivo}'."
        )
    mais_recente = snapshots[-1]
    destino = pasta_dados / nome_arquivo
    shutil.copy2(mais_recente, destino)
    return mais_recente


# ==============================================================================
# 2. LEITURA DO DATAPACKAGE.JSON E RESOLUÇÃO DE RECURSOS / ESQUEMAS
# ==============================================================================


def carregar_datapackage(datapackage_path: Path | None = None) -> dict[str, Any]:
    """Carrega e interpreta o arquivo ``datapackage.json`` do projeto.

    Args:
        datapackage_path: Caminho opcional para o ``datapackage.json``; se
            ``None``, utiliza ``DATAPACKAGE_PATH``.

    Returns:
        Dicionário decodificado do descritor JSON.

    Raises:
        FileNotFoundError: Quando o arquivo ``datapackage.json`` não existe.
    """
    caminho = datapackage_path or DATAPACKAGE_PATH
    if not caminho.exists():
        raise FileNotFoundError(f"Arquivo datapackage.json não encontrado: {caminho}")
    with caminho.open("r", encoding="utf-8") as f:
        return json.load(f)


def obter_recurso_datapackage(
    nome_recurso: str,
    datapackage_path: Path | None = None,
) -> dict[str, Any] | None:
    """Retorna o bloco de definição de um recurso específico em ``datapackage.json``.

    Args:
        nome_recurso: Identificador ``name`` do recurso em ``resources``.
        datapackage_path: Caminho opcional para o ``datapackage.json``.

    Returns:
        Dicionário do recurso correspondente, ou ``None`` se não encontrado.
    """
    dp = carregar_datapackage(datapackage_path)
    return next(
        (r for r in dp.get("resources", []) if r.get("name") == nome_recurso),
        None,
    )


def resolver_recurso_datapackage(
    nome_recurso: str,
    fallback: Path | None = None,
    datapackage_path: Path | None = None,
    diretorio_raiz: Path | None = None,
) -> Path:
    """Resolve o caminho absoluto no sistema de arquivos para um recurso do ``datapackage.json``.

    Args:
        nome_recurso: Nome do recurso declarado no ``datapackage.json``.
        fallback: Caminho alternativo usado quando o recurso não está no
            descritor ou quando ``datapackage.json`` não é encontrado.
        datapackage_path: Caminho opcional para o ``datapackage.json``.
        diretorio_raiz: Diretório base para resolver caminhos relativos do
            recurso; se ``None``, utiliza ``DIRETORIO_RAIZ``.

    Returns:
        Caminho ``Path`` resolvido para o recurso.

    Raises:
        FileNotFoundError: Quando ``datapackage.json`` não existe e nenhum
            ``fallback`` foi fornecido.
    """
    raiz = diretorio_raiz or DIRETORIO_RAIZ
    try:
        recurso = obter_recurso_datapackage(nome_recurso, datapackage_path)
    except FileNotFoundError:
        if fallback is not None:
            return fallback.resolve()
        raise

    if recurso and recurso.get("path"):
        return (raiz / recurso["path"]).resolve()
    if fallback is not None:
        return fallback.resolve()
    return (raiz / "dados" / f"{nome_recurso}.csv").resolve()


def obter_esquema_datapackage(
    nome_recurso: str,
    datapackage_path: Path | None = None,
) -> list[str]:
    """Retorna a lista ordenada de nomes de colunas declarada no schema do recurso.

    Args:
        nome_recurso: Nome do recurso no ``datapackage.json``.
        datapackage_path: Caminho opcional para o ``datapackage.json``.

    Returns:
        Lista de nomes de campos definidos em ``schema.fields``, ou lista
        vazia se o recurso não existir ou não possuir campos nomeados.
    """
    recurso = obter_recurso_datapackage(nome_recurso, datapackage_path)
    if not recurso:
        return []
    fields = recurso.get("schema", {}).get("fields", [])
    return [f["name"] for f in fields if isinstance(f, dict) and f.get("name")]


# ==============================================================================
# 3. REGRAS DE DOMÍNIO E CONSTRAINTS DIRIGIDAS PELO DATAPACKAGE.JSON
# ==============================================================================


def _chave_canonica(texto: str) -> str:
    """Gera chave normalizada (sem acentos, minúscula e com espaços colapsados).

    Args:
        texto: String de entrada a ser normalizada.

    Returns:
        Chave canônica sem acentos, em minúsculas e sem espaços redundantes.
    """
    limpo = re.sub(r"\s+", " ", str(texto).strip())
    return remover_acentos(limpo).lower()


def obter_restricoes_recurso(
    nome_recurso: str,
    datapackage_path: Path | None = None,
) -> dict[str, dict[str, Any]]:
    """Extrai ``constraints`` e metadados de schema de cada campo do recurso.

    Retorna um dicionário ``{nome_campo: {"enum": [...], "pattern": "...", ...}}``.

    Args:
        nome_recurso: Nome do recurso no ``datapackage.json``.
        datapackage_path: Caminho opcional para o ``datapackage.json``.

    Returns:
        Mapeamento de nome de campo para dicionário de restrições e metadados
        (``_type`` e ``_format``, quando presentes).
    """
    recurso = obter_recurso_datapackage(nome_recurso, datapackage_path)
    if not recurso:
        return {}

    resultado: dict[str, dict[str, Any]] = {}
    for field in recurso.get("schema", {}).get("fields", []):
        nome = field.get("name")
        if not nome:
            continue
        constraints = dict(field.get("constraints", {}))
        if "type" in field:
            constraints["_type"] = field["type"]
        if "format" in field:
            constraints["_format"] = field["format"]
        resultado[nome] = constraints

    return resultado


def normalizar_valor_por_enum(
    valor: str | None,
    valores_permitidos: list[str] | tuple[str, ...],
    aliases: dict[str, str] | None = None,
) -> str:
    """Converte um valor bruto para o item canônico de ``constraints.enum``.

    Aplica correspondência exata, depois insensível a caixa/acentos, e por fim
    consulta ``aliases`` opcionais (ex.: ``{"online": "API"}``). Se não houver
    correspondência, devolve o valor limpo para que ``validar_dados.py`` o sinalize.

    Args:
        valor: Valor bruto a ser normalizado.
        valores_permitidos: Sequência de valores canônicos permitidos.
        aliases: Mapeamento opcional de sinônimos para valores canônicos.

    Returns:
        Valor canônico correspondente em ``valores_permitidos``, ou o texto
        limpo (ou ``""`` se nulo/``NaN``) quando não houver correspondência.
    """
    if valor is None or pd.isna(valor):
        return ""
    texto = re.sub(r"\s+", " ", str(valor).strip())
    if not texto or not valores_permitidos:
        return texto

    if texto in valores_permitidos:
        return texto

    mapa_canonico = {_chave_canonica(v): v for v in valores_permitidos}
    chave = _chave_canonica(texto)

    if aliases:
        aliases_norm = {_chave_canonica(k): v for k, v in aliases.items()}
        if chave in aliases_norm:
            alvo = aliases_norm[chave]
            if alvo in valores_permitidos:
                return alvo

    return mapa_canonico.get(chave, texto)
