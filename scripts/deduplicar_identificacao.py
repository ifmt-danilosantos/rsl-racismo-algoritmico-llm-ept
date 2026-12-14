#!/usr/bin/env python3
"""Deduplica registros da identificação bruta da RSL (fluxograma PRISMA).

Agrupa registros bibliográficos equivalentes (por DOI exato ou similaridade
bibliográfica validada por título, ano e autores) usando estrutura
``UnionFind`` em blocos candidatos, elege o registro canônico mais completo
por *cluster*, herda campos ausentes, grava os artefatos de saída de forma
atômica e gera o relatório auditável do fluxo PRISMA.
"""

from __future__ import annotations

import argparse
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, timezone
import logging
from pathlib import Path
import re
import sys

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from base import (
    ARQUIVO_IDENTIFICACAO_BRUTA_PADRAO,
    ARQUIVO_IDENTIFICACAO_UNICA_PADRAO,
    CONFIG,
    DIRETORIO_RAIZ,
    PASTA_DADOS,
    PASTA_LOGS,
    CodigoRetorno,
    ConfigGlobal,
    ResultadoEtapa,
    chave_prefixo_titulo,
    executar_cli_etapa,
    extrair_doi_puro,
    extrair_marcadores_seriados as _extrair_marcadores_base,
    extrair_sobrenomes,
    limpar_texto_bibliografico,
    normalizar_ano,
    obter_esquema_datapackage,
    obter_logger,
    registrar_separador_etapa,
    resolver_recurso_datapackage,
    salvar_csv_atomico,
    salvar_texto_atomico,
    similaridade_titulos,
    validar_match_bibliografico,
)

ARQUIVO_LOG_CSV_PADRAO: Path = PASTA_DADOS / "01_deduplicacao_log.csv"
ARQUIVO_RELATORIO_MD: Path = PASTA_LOGS / "relatorio_deduplicacao_prisma.md"

COLUNAS_LOG_DEDUP: tuple[str, ...] = (
    "id_ref_duplicado",
    "id_ref_canonico",
    "tipo_duplicata",
    "base_duplicado",
    "base_canonico",
    "regra_match",
    "similaridade_titulo",
    "titulo_duplicado",
    "titulo_canonico",
)

CAMPOS_HERDAVEIS: tuple[str, ...] = (
    "autores",
    "ano",
    "veiculo_publicacao",
    "doi_ou_url",
    "resumo",
)


@dataclass(frozen=True)
class ParametrosDeduplicacao:
    """Parâmetros governáveis do algoritmo de deduplicação bibliográfica.

    Attributes:
        limiar_sim_autor: Similaridade mínima de título quando há autores para validar.
        limiar_sim_titulo_estrito: Similaridade mínima exigida sem autores validáveis.
        tolerancia_anos: Diferença máxima tolerada entre anos de publicação.
        tamanho_prefixo: Quantidade de caracteres usados na chave de prefixo.
        tamanho_minimo_prefixo: Tamanho mínimo da chave para gerar bloco por prefixo.
    """

    limiar_sim_autor: float = 0.90
    limiar_sim_titulo_estrito: float = 0.96
    tolerancia_anos: int = 1
    tamanho_prefixo: int = 18
    tamanho_minimo_prefixo: int = 12

    @classmethod
    def a_partir_config(cls, config: ConfigGlobal) -> ParametrosDeduplicacao:
        """Carrega parâmetros a partir de ``ConfigGlobal`` com fallbacks seguros.

        Args:
            config: Instância de configuração global do pipeline.

        Returns:
            Parâmetros de deduplicação resolvidos.
        """
        return cls(
            limiar_sim_autor=config.get_float("DEDUP_SIMILARIDADE_AUTOR", 0.90),
            limiar_sim_titulo_estrito=config.get_float(
                "DEDUP_SIMILARIDADE_TITULO_ESTRITO", 0.96
            ),
            tolerancia_anos=config.get_int("DEDUP_TOLERANCIA_ANOS", 1),
            tamanho_prefixo=config.get_int("DEDUP_TAMANHO_PREFIXO", 18),
            tamanho_minimo_prefixo=config.get_int(
                "DEDUP_TAMANHO_MINIMO_PREFIXO", 12
            ),
        )


class UnionFind:
    """Estrutura de conjuntos disjuntos (Disjoint-Set) com compressão de caminho."""

    def __init__(self, n: int) -> None:
        """Inicializa ``n`` conjuntos unitários.

        Args:
            n: Quantidade total de elementos indexados.
        """
        self.pai: list[int] = list(range(n))

    def find(self, x: int) -> int:
        """Retorna o representante do conjunto contendo ``x``.

        Args:
            x: Índice do elemento.

        Returns:
            Índice raiz do conjunto.
        """
        while self.pai[x] != x:
            self.pai[x] = self.pai[self.pai[x]]
            x = self.pai[x]
        return x

    def union(self, x: int, y: int) -> None:
        """Une os conjuntos de ``x`` e ``y`` caso pertençam a grupos distintos.

        Args:
            x: Primeiro índice.
            y: Segundo índice.
        """
        rx, ry = self.find(x), self.find(y)
        if rx != ry:
            self.pai[ry] = rx


def _resolver_caminho_opcional(valor: str | Path) -> Path:
    """Converte string ou Path em caminho absoluto ancorado em ``DIRETORIO_RAIZ``.

    Args:
        valor: Caminho relativo ou absoluto a ser resolvido.

    Returns:
        Objeto ``Path`` absoluto correspondente.
    """
    p = Path(valor)
    return p if p.is_absolute() else DIRETORIO_RAIZ / p


def resolver_caminhos_execucao(
    entrada_cli: str | Path | None = None,
    saida_cli: str | Path | None = None,
    log_csv_cli: str | Path | None = None,
) -> tuple[Path, Path, Path]:
    """Resolve caminhos de entrada, saída única e log de deduplicação.

    Args:
        entrada_cli: Caminho opcional de entrada informado via CLI/API.
        saida_cli: Caminho opcional de saída única informado via CLI/API.
        log_csv_cli: Caminho opcional do CSV de log informado via CLI/API.

    Returns:
        Tupla ``(arq_bruto, arq_unico, arq_log_csv)``.
    """
    arq_bruto = resolver_recurso_datapackage(
        "01_identificacao_bruta", ARQUIVO_IDENTIFICACAO_BRUTA_PADRAO
    )
    arq_unico = resolver_recurso_datapackage(
        "01_identificacao_unica", ARQUIVO_IDENTIFICACAO_UNICA_PADRAO
    )
    arq_log = resolver_recurso_datapackage(
        "01_deduplicacao_log", ARQUIVO_LOG_CSV_PADRAO
    )

    if entrada_cli:
        arq_bruto = _resolver_caminho_opcional(entrada_cli)
    if saida_cli:
        arq_unico = _resolver_caminho_opcional(saida_cli)
    if log_csv_cli:
        arq_log = _resolver_caminho_opcional(log_csv_cli)

    return arq_bruto, arq_unico, arq_log


def _limpar_str(val: str | None) -> str:
    """Aplica limpeza bibliográfica padrão a um valor textual.

    Args:
        val: Texto bruto ou ``None``.

    Returns:
        Texto higienizado.
    """
    return limpar_texto_bibliografico(val or "")


def _chave_prefixo_titulo(titulo: str, tamanho_prefixo: int = 18) -> str:
    """Gera chave de blocagem delegando à camada ``base``.

    Args:
        titulo: Título bibliográfico de origem.
        tamanho_prefixo: Tamanho máximo da chave de prefixo.

    Returns:
        Chave normalizada para blocagem por prefixo.
    """
    return chave_prefixo_titulo(titulo, tamanho=tamanho_prefixo)


def extrair_marcadores_seriados(titulo: str) -> set[str]:
    """Detecta indicadores de partes, volumes, edições ou anos delegando a ``base``.

    Args:
        titulo: Título bibliográfico bruto ou higienizado.

    Returns:
        Conjunto de marcadores de série, volume, edição ou ano encontrados.
    """
    return _extrair_marcadores_base(titulo)


def calcular_similaridade(t1: str, t2: str) -> float:
    """Calcula a similaridade lexical normalizada entre dois títulos.

    Args:
        t1: Primeiro título.
        t2: Segundo título.

    Returns:
        Escore de similaridade entre ``0.0`` e ``1.0``.
    """
    return similaridade_titulos(t1, t2)


def pontuar_completude(row: dict[str, str]) -> tuple[int, str]:
    """Calcula escore de completude dos metadados para eleger o registro canônico.

    Args:
        row: Dicionário com campos de um registro bibliográfico.

    Returns:
        Tupla ``(escore, id_ref)`` para ordenação determinística.
    """
    score = 0
    if extrair_doi_puro(row.get("doi_ou_url", "")):
        score += 4
    elif _limpar_str(row.get("doi_ou_url", "")):
        score += 1
    if len(_limpar_str(row.get("resumo", ""))) >= 80:
        score += 3
    if _limpar_str(row.get("autores", "")):
        score += 2
    if _limpar_str(row.get("veiculo_publicacao", "")):
        score += 1
    if len(re.sub(r"\D", "", normalizar_ano(row.get("ano", "")))) == 4:
        score += 1
    return (score, row.get("id_ref", ""))


def verificar_duplicata(
    r1: dict[str, str],
    r2: dict[str, str],
    params: ParametrosDeduplicacao = ParametrosDeduplicacao(),
) -> tuple[bool, str, float]:
    """Avalia se dois registros representam a mesma obra bibliográfica.

    Args:
        r1: Primeiro registro.
        r2: Segundo registro.
        params: Parâmetros de similaridade e tolerância temporal.

    Returns:
        Tupla ``(eh_duplicata, regra_match, similaridade_titulo)``.
    """
    doi1 = extrair_doi_puro(r1.get("doi_ou_url", ""))
    doi2 = extrair_doi_puro(r2.get("doi_ou_url", ""))

    # DOI explícito e idêntico tem precedência absoluta; DOIs distintos bloqueiam match.
    if doi1 and doi2:
        if doi1 == doi2:
            return True, "DOI_EXATO", 1.0
        return False, "", 0.0

    t1 = _limpar_str(r1.get("titulo", ""))
    t2 = _limpar_str(r2.get("titulo", ""))
    if not t1 or not t2:
        return False, "", 0.0

    sim = calcular_similaridade(t1, t2)
    autores1 = r1.get("autores", "")
    autores2 = r2.get("autores", "")
    valido = validar_match_bibliografico(
        titulo_local=t1,
        titulo_api=t2,
        sim_titulo=sim,
        ano_local=normalizar_ano(r1.get("ano", "")),
        ano_api=normalizar_ano(r2.get("ano", "")),
        autores_local=autores1,
        autores_api=autores2,
        limiar_base=params.limiar_sim_autor,
        limiar_sem_autor=params.limiar_sim_titulo_estrito,
        tolerancia_anos=params.tolerancia_anos,
    )
    if not valido:
        return False, "", sim

    if extrair_sobrenomes(autores1) and extrair_sobrenomes(autores2):
        return True, "TITULO_ANO_AUTOR", sim
    return True, "TITULO_ESTRITO", sim


def _gerar_candidatos_pares(
    registros: list[dict[str, str]],
    params: ParametrosDeduplicacao,
    logger: logging.Logger,
) -> set[tuple[int, int]]:
    """Constrói pares candidatos a partir de blocos por DOI e prefixo de título.

    Args:
        registros: Lista de registros normalizados como dicionários.
        params: Parâmetros de tamanho de prefixo para blocagem.
        logger: Logger para registrar estatísticas da blocagem.

    Returns:
        Conjunto de pares ordenados de índices ``(idx_a, idx_b)`` candidatos.
    """
    indice_doi: dict[str, list[int]] = defaultdict(list)
    indice_prefixo: dict[str, list[int]] = defaultdict(list)

    for idx, registro in enumerate(registros):
        doi = extrair_doi_puro(registro.get("doi_ou_url", ""))
        if doi:
            indice_doi[doi].append(idx)
        chave_pref = _chave_prefixo_titulo(
            registro.get("titulo", ""), params.tamanho_prefixo
        )
        if len(chave_pref) >= params.tamanho_minimo_prefixo:
            indice_prefixo[chave_pref].append(idx)

    candidatos_pares: set[tuple[int, int]] = set()
    for grupo in (*indice_doi.values(), *indice_prefixo.values()):
        for pos_a, idx_a in enumerate(grupo):
            for idx_b in grupo[pos_a + 1 :]:
                candidatos_pares.add((idx_a, idx_b))

    logger.debug(
        "Blocagem concluída: %d blocos DOI, %d blocos prefixo, %d pares candidatos.",
        len(indice_doi),
        len(indice_prefixo),
        len(candidatos_pares),
    )
    return candidatos_pares


def agrupar_duplicatas(
    registros: list[dict[str, str]],
    params: ParametrosDeduplicacao = ParametrosDeduplicacao(),
    logger: logging.Logger | None = None,
) -> tuple[dict[int, list[int]], dict[tuple[int, int], tuple[str, float]]]:
    """Indexa registros em blocos e agrupa duplicatas transitivamente.

    Args:
        registros: Lista de registros normalizados como dicionários.
        params: Parâmetros de blocagem e similaridade.
        logger: Logger opcional da etapa.

    Returns:
        Tupla ``(clusters, pares_detectados)``.
    """
    log = logger or obter_logger("deduplicar_identificacao", familia="01")
    n = len(registros)
    uf = UnionFind(n)
    pares_detectados: dict[tuple[int, int], tuple[str, float]] = {}

    candidatos_pares = _gerar_candidatos_pares(registros, params, log)
    for i, j in sorted(candidatos_pares):
        eh_dup, regra, sim = verificar_duplicata(
            registros[i], registros[j], params
        )
        if eh_dup:
            uf.union(i, j)
            pares_detectados[(i, j)] = (regra, sim)

    clusters: dict[int, list[int]] = defaultdict(list)
    for idx in range(n):
        clusters[uf.find(idx)].append(idx)

    return clusters, pares_detectados


def _ordenar_membros_cluster(
    registros: list[dict[str, str]], indices: list[int]
) -> list[int]:
    """Ordena membros do cluster para colocar o registro canônico em primeiro.

    Args:
        registros: Lista completa de registros.
        indices: Índices pertencentes ao mesmo *cluster*.

    Returns:
        Índices ordenados por completude decrescente e ordem de chegada.
    """
    return sorted(
        indices,
        key=lambda idx: (pontuar_completude(registros[idx])[0], -idx),
        reverse=True,
    )


def _herdar_campos_faltantes(
    canon: dict[str, str], dup: dict[str, str]
) -> None:
    """Preenche campos ausentes do registro canônico com valores do duplicado.

    Args:
        canon: Dicionário mutável do registro canônico.
        dup: Dicionário do registro duplicado doador.
    """
    for campo in CAMPOS_HERDAVEIS:
        val_canon = _limpar_str(canon.get(campo, ""))
        val_dup = _limpar_str(dup.get(campo, ""))
        if not val_canon and val_dup:
            canon[campo] = (
                normalizar_ano(val_dup) if campo == "ano" else dup[campo]
            )


def _montar_entrada_log(
    canon: dict[str, str],
    dup: dict[str, str],
    idx_canon: int,
    idx_dup: int,
    pares_detectados: dict[tuple[int, int], tuple[str, float]],
) -> dict[str, str]:
    """Constrói o registro de auditoria para uma duplicata consolidada.

    Args:
        canon: Registro canônico escolhido para o *cluster*.
        dup: Registro duplicado consolidado no canônico.
        idx_canon: Índice original do registro canônico.
        idx_dup: Índice original do registro duplicado.
        pares_detectados: Mapeamento de pares validados para regra e similaridade.

    Returns:
        Dicionário formatado conforme ``COLUNAS_LOG_DEDUP``.
    """
    par_key = (min(idx_canon, idx_dup), max(idx_canon, idx_dup))
    regra_usada, sim_usada = pares_detectados.get(
        par_key, ("TRANSITIVO_CLUSTER", 1.0)
    )
    base_canon = _limpar_str(canon.get("base_busca", ""))
    base_dup = _limpar_str(dup.get("base_busca", ""))
    tipo_dup = (
        "INTRA_BASE" if base_canon.lower() == base_dup.lower() else "INTER_BASES"
    )
    return {
        "id_ref_duplicado": dup["id_ref"],
        "id_ref_canonico": canon["id_ref"],
        "tipo_duplicata": tipo_dup,
        "base_duplicado": base_dup,
        "base_canonico": base_canon,
        "regra_match": regra_usada,
        "similaridade_titulo": f"{sim_usada:.4f}",
        "titulo_duplicado": _limpar_str(dup.get("titulo", "")),
        "titulo_canonico": _limpar_str(canon.get("titulo", "")),
    }


def consolidar_clusters(
    registros: list[dict[str, str]],
    clusters: dict[int, list[int]],
    pares_detectados: dict[tuple[int, int], tuple[str, float]],
    logger: logging.Logger | None = None,
) -> tuple[list[dict[str, str]], list[dict[str, str]]]:
    """Elege o registro canônico de cada cluster e herda metadados faltantes.

    Args:
        registros: Registros originais da identificação bruta.
        clusters: Mapeamento de raiz para índices de membros do cluster.
        pares_detectados: Regras e similaridades por par de índices.
        logger: Logger opcional da etapa.

    Returns:
        Tupla ``(registros_unicos, logs_duplicatas)``.
    """
    log = logger or obter_logger("deduplicar_identificacao", familia="01")
    registros_unicos: list[dict[str, str]] = []
    logs_duplicatas: list[dict[str, str]] = []

    for _, indices in sorted(clusters.items(), key=lambda item: item[1][0]):
        ordenados = _ordenar_membros_cluster(registros, indices)
        idx_canon = ordenados[0]
        canon = dict(registros[idx_canon])

        bases_cluster: list[str] = []
        for idx_membro in indices:
            base_m = _limpar_str(registros[idx_membro].get("base_busca", ""))
            if base_m and base_m not in bases_cluster:
                bases_cluster.append(base_m)

        ids_duplicados: list[str] = []
        for idx_dup in ordenados[1:]:
            dup = registros[idx_dup]
            ids_duplicados.append(dup["id_ref"])
            _herdar_campos_faltantes(canon, dup)
            entrada_log = _montar_entrada_log(
                canon, dup, idx_canon, idx_dup, pares_detectados
            )
            log.debug(
                "Duplicata consolidada: %s -> %s (%s | regra=%s | sim=%s)",
                entrada_log["id_ref_duplicado"],
                entrada_log["id_ref_canonico"],
                entrada_log["tipo_duplicata"],
                entrada_log["regra_match"],
                entrada_log["similaridade_titulo"],
            )
            logs_duplicatas.append(entrada_log)

        canon["bases_encontradas"] = "; ".join(bases_cluster)
        canon["ids_duplicados_agrupados"] = "; ".join(ids_duplicados)
        registros_unicos.append(canon)

    return registros_unicos, logs_duplicatas


def _alinhar_colunas_datapackage(
    df: pd.DataFrame, nome_recurso: str, colunas_fallback: list[str]
) -> pd.DataFrame:
    """Alinha a ordem de colunas do DataFrame ao esquema do ``datapackage.json``.

    Args:
        df: ``DataFrame`` a ser reordenado.
        nome_recurso: Nome do recurso no ``datapackage.json``.
        colunas_fallback: Colunas usadas caso o esquema não esteja disponível.

    Returns:
        ``DataFrame`` com colunas alinhadas e eventuais colunas extras ao final.
    """
    esquema = obter_esquema_datapackage(nome_recurso)
    colunas_alvo = esquema if esquema else colunas_fallback
    for col in colunas_alvo:
        if col not in df.columns:
            df[col] = ""
    extras = [c for c in df.columns if c not in colunas_alvo]
    return df[colunas_alvo + extras]


def gerar_relatorio_deduplicacao(
    df_bruto: pd.DataFrame,
    df_unico: pd.DataFrame,
    df_log: pd.DataFrame,
    logs_duplicatas: list[dict[str, str]],
    nome_bruto: str,
    nome_unico: str,
    caminho_relatorio: Path = ARQUIVO_RELATORIO_MD,
) -> None:
    """Grava o relatório auditável de deduplicação em Markdown.

    Args:
        df_bruto: DataFrame bruto de entrada.
        df_unico: DataFrame consolidado com registros únicos.
        df_log: DataFrame granular de duplicatas removidas.
        logs_duplicatas: Registros detalhados de deduplicação.
        nome_bruto: Nome do arquivo bruto para exibição.
        nome_unico: Nome do arquivo único para exibição.
        caminho_relatorio: Caminho de destino do relatório Markdown.
    """
    agora = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    qtd_intra = sum(
        1 for x in logs_duplicatas if x["tipo_duplicata"] == "INTRA_BASE"
    )
    qtd_inter = sum(
        1 for x in logs_duplicatas if x["tipo_duplicata"] == "INTER_BASES"
    )
    contagem_por_base = (
        df_bruto["base_busca"].apply(_limpar_str).value_counts().to_dict()
        if "base_busca" in df_bruto.columns and not df_bruto.empty
        else {}
    )

    linhas_md = [
        "# Relatório Auditável de Deduplicação (Fluxograma PRISMA)",
        "",
        f"- **Data/Hora da Execução:** `{agora}`",
        f"- **Total de registros identificados nas bases (`{nome_bruto}`):** `{len(df_bruto)}`",
        f"- **Registros duplicados removidos antes da triagem:** `{len(df_log)}` "
        f"(`{qtd_inter}` inter-bases | `{qtd_intra}` intra-base)",
        f"- **Registros únicos rastreados (`{nome_unico}`):** `{len(df_unico)}`",
        "",
        "## 1. Identificação por Base de Dados (Topo do Fluxograma PRISMA)",
        "",
        "| Base de Busca | Registros Identificados (`n`) |",
        "| :--- | :---: |",
    ]
    if contagem_por_base:
        for base_nome, qtd in contagem_por_base.items():
            linhas_md.append(f"| {base_nome or 'Não informada'} | {qtd} |")
    else:
        linhas_md.append("| _Nenhum registro na base bruta_ | 0 |")

    linhas_md.extend(
        [
            "",
            "## 2. Resumo por Regra de Deduplicação",
            "",
            "| Regra Aplicada | Duplicatas Removidas |",
            "| :--- | :---: |",
        ]
    )
    contagem_regras = (
        df_log["regra_match"].value_counts().to_dict()
        if not df_log.empty
        else {}
    )
    if contagem_regras:
        for regra, qtd in contagem_regras.items():
            linhas_md.append(f"| `{regra}` | {qtd} |")
    else:
        linhas_md.append("| _Nenhuma duplicata detectada_ | 0 |")

    salvar_texto_atomico("\n".join(linhas_md) + "\n", caminho_relatorio)


def executar(
    config: ConfigGlobal = CONFIG,
    dry_run: bool = False,
    *,
    entrada: str | Path | None = None,
    saida: str | Path | None = None,
    log_csv: str | Path | None = None,
    relatorio_md: Path = ARQUIVO_RELATORIO_MD,
    criar_backup: bool = True,
) -> ResultadoEtapa:
    """Executa a deduplicação da identificação bruta seguindo ``EtapaPipeline``.

    Args:
        config: Configuração global da execução.
        dry_run: Quando ``True``, simula sem persistir artefatos em disco.
        entrada: Caminho alternativo para o CSV bruto.
        saida: Caminho alternativo para o CSV único.
        log_csv: Caminho alternativo para o log granular em CSV.
        relatorio_md: Caminho de saída do relatório Markdown.
        criar_backup: Indica se snapshots pré-escrita devem ser gerados.

    Returns:
        Objeto ``ResultadoEtapa`` com métricas, status e artefatos gerados.
    """
    logger = obter_logger("deduplicar_identificacao", familia="01")
    resultado = ResultadoEtapa(
        etapa="deduplicar_identificacao",
        familia="01",
        dry_run=dry_run,
    )
    params = ParametrosDeduplicacao.a_partir_config(config)
    arq_bruto, arq_unico, arq_log_csv = resolver_caminhos_execucao(
        entrada, saida, log_csv
    )

    registrar_separador_etapa(
        logger,
        "Deduplicação da Identificação Bruta (PRISMA)",
        dry_run=dry_run,
    )
    if not arq_bruto.exists():
        msg_erro = f"Arquivo bruto de identificação não encontrado: `{arq_bruto}`."
        resultado.registrar_erro(msg_erro)
        resultado.mensagem = (
            "Deduplicação abortada: arquivo `01_identificacao_bruta.csv` ausente."
        )
        logger.error("%s", msg_erro)
        return resultado

    try:
        df = pd.read_csv(
            arq_bruto, sep=",", encoding="utf-8", dtype=str
        ).fillna("")
    except (
        OSError,
        UnicodeDecodeError,
        pd.errors.ParserError,
        pd.errors.EmptyDataError,
    ) as exc:
        msg_erro = (
            f"Falha ao ler `{arq_bruto.name}` (verifique UTF-8 e delimitadores): {exc}"
        )
        resultado.registrar_erro(msg_erro)
        resultado.mensagem = (
            "Deduplicação abortada por erro de leitura na base bruta."
        )
        logger.error("%s", msg_erro)
        return resultado

    if "id_ref" in df.columns:
        df["id_ref"] = df["id_ref"].str.strip()
    if df.empty:
        msg_vazio = (
            f"A base `{arq_bruto.name}` está vazia (0 registros identificados)."
        )
        resultado.registrar_alerta(msg_vazio)
        logger.warning("%s", msg_vazio)

    colunas_base = list(df.columns)
    for col_extra in ("bases_encontradas", "ids_duplicados_agrupados"):
        if col_extra not in colunas_base:
            colunas_base.append(col_extra)

    registros: list[dict[str, str]] = df.to_dict(orient="records")
    clusters, pares_detectados = agrupar_duplicatas(
        registros, params, logger=logger
    )
    registros_unicos, logs_duplicatas = consolidar_clusters(
        registros, clusters, pares_detectados, logger=logger
    )
    df_unico = _alinhar_colunas_datapackage(
        pd.DataFrame(registros_unicos, columns=colunas_base),
        "01_identificacao_unica",
        colunas_base,
    )
    df_log = _alinhar_colunas_datapackage(
        pd.DataFrame(logs_duplicatas, columns=COLUNAS_LOG_DEDUP),
        "01_deduplicacao_log",
        list(COLUNAS_LOG_DEDUP),
    )

    if not dry_run:
        salvar_csv_atomico(df_unico, arq_unico, criar_backup=criar_backup)
        salvar_csv_atomico(df_log, arq_log_csv, criar_backup=criar_backup)
        gerar_relatorio_deduplicacao(
            df_bruto=df,
            df_unico=df_unico,
            df_log=df_log,
            logs_duplicatas=logs_duplicatas,
            nome_bruto=arq_bruto.name,
            nome_unico=arq_unico.name,
            caminho_relatorio=relatorio_md,
        )
        resultado.registrar_artefato(arq_unico)
        resultado.registrar_artefato(arq_log_csv)
        resultado.registrar_artefato(relatorio_md)

    qtd_intra = sum(
        1 for x in logs_duplicatas if x["tipo_duplicata"] == "INTRA_BASE"
    )
    qtd_inter = sum(
        1 for x in logs_duplicatas if x["tipo_duplicata"] == "INTER_BASES"
    )
    qtd_sem_doi = sum(
        1 for r in registros if not extrair_doi_puro(r.get("doi_ou_url", ""))
    )

    resultado.registrar_metrica("registros_brutos", len(df))
    resultado.registrar_metrica("registros_unicos", len(df_unico))
    resultado.registrar_metrica("duplicatas_removidas", len(df_log))
    resultado.registrar_metrica("duplicatas_inter_bases", qtd_inter)
    resultado.registrar_metrica("duplicatas_intra_base", qtd_intra)
    resultado.registrar_metrica("registros_brutos_sem_doi", qtd_sem_doi)

    if resultado.alertas:
        resultado.codigo_retorno = CodigoRetorno.ALERTA_NAO_BLOQUEANTE

    modo = "Simulação (dry-run)" if dry_run else "Deduplicação"
    resultado.mensagem = (
        f"{modo} concluída: {len(df)} brutos -> {len(df_unico)} únicos "
        f"({len(df_log)} duplicatas removidas: {qtd_inter} inter-bases, {qtd_intra} intra-base)."
    )
    logger.info("%s", resultado.mensagem)
    return resultado


def main() -> None:
    """Ponto de entrada CLI seguindo o contrato padrão do pipeline."""
    parser = argparse.ArgumentParser(
        description=(
            "Deduplica 01_identificacao_bruta.csv gerando "
            "01_identificacao_unica.csv e log PRISMA."
        )
    )
    parser.add_argument(
        "--entrada",
        type=str,
        default=None,
        help="Caminho alternativo para o CSV bruto.",
    )
    parser.add_argument(
        "--saida",
        type=str,
        default=None,
        help="Caminho alternativo para o CSV único.",
    )
    parser.add_argument(
        "--sem-backup",
        action="store_true",
        help="Não gera snapshots pré-escrita antes de sobrescrever os CSVs.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Executa toda a deduplicação em memória sem gravar CSVs ou relatórios.",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Emite o resultado estruturado da etapa em formato JSON.",
    )
    args = parser.parse_args()

    executar_cli_etapa(
        lambda config, dry_run: executar(
            config=config,
            dry_run=dry_run,
            entrada=args.entrada,
            saida=args.saida,
            criar_backup=not args.sem_backup,
        ),
        etapa="deduplicar_identificacao",
        familia="01",
        dry_run=args.dry_run,
        emitir_json=args.json,
    )


if __name__ == "__main__":
    main()