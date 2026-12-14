#!/usr/bin/env python3
"""Deduplica registros da identificação bruta da RSL (fluxograma PRISMA).

Consolida registros da etapa de identificação (`01_identificacao_bruta.csv`)
eliminando duplicatas intra-base e inter-bases antes da triagem, com blocagem
por DOI e prefixo de título, equivalência por DOI exato, título/ano/autor ou
título estrito e agrupamento transitivo via estrutura ``UnionFind``.

Elege o registro canônico de cada cluster por completude de metadados e
extensão do resumo, herda campos ausentes dos duplicados e preserva
rastreabilidade completa via ``01_identificacao_unica.csv``,
``01_deduplicacao_log.csv`` e ``logs/relatorio_deduplicacao_prisma.md``.

Implementa o contrato padrão ``EtapaPipeline`` (``executar(config, dry_run) ->
ResultadoEtapa``) e o sistema unificado de logging (``obter_logger``),
emitindo métricas estruturadas, alertas não-bloqueantes (código 2), erros
bloqueantes (código 1) e suporte completo a execução simulada (``--dry-run``)
e saída JSON (``--json``).
"""

from __future__ import annotations

import argparse
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, timezone
import logging
from pathlib import Path
import sys
from typing import Any

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from base import (
    ARQUIVO_DEDUP_LOG_PADRAO,
    ARQUIVO_IDENTIFICACAO_BRUTA_PADRAO,
    ARQUIVO_IDENTIFICACAO_UNICA_PADRAO,
    CONFIG,
    DIRETORIO_RAIZ,
    PASTA_LOGS,
    CodigoRetorno,
    ConfigGlobal,
    ResultadoEtapa,
    calcular_similaridade_titulos,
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
)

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

CAMPOS_COMPLETUDE: tuple[str, ...] = (
    "titulo",
    "autores",
    "ano",
    "veiculo_publicacao",
    "doi_ou_url",
    "resumo",
    "palavras_chave",
)


class UnionFind:
    """Estrutura de conjuntos disjuntos (Disjoint-Set) com compressão de caminho."""

    def __init__(self, n: int) -> None:
        """Inicializa ``n`` conjuntos unitários.

        Args:
            n: Quantidade de elementos indexados de ``0`` a ``n - 1``.
        """
        self.pai = list(range(n))
        self.posto = [0] * n

    def find(self, x: int) -> int:
        """Retorna o representante do conjunto contendo ``x``.

        Args:
            x: Índice do elemento consultado.

        Returns:
            Representante raiz do componente conexo.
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
        raiz_x = self.find(x)
        raiz_y = self.find(y)
        if raiz_x == raiz_y:
            return

        if self.posto[raiz_x] < self.posto[raiz_y]:
            self.pai[raiz_x] = raiz_y
        elif self.posto[raiz_x] > self.posto[raiz_y]:
            self.pai[raiz_y] = raiz_x
        else:
            self.pai[raiz_y] = raiz_x
            self.posto[raiz_x] += 1


@dataclass(frozen=True)
class ParametrosDeduplicacao:
    """Parâmetros governáveis do algoritmo de deduplicação bibliográfica.

    Attributes:
        limiar_sim_autor: Similaridade mínima de título exigida quando há sobrenome comum.
        limiar_sim_titulo_estrito: Similaridade mínima de título quando não há autores.
        tolerancia_anos: Diferença máxima absoluta permitida entre anos de publicação.
        tamanho_prefixo: Quantidade máxima de caracteres da chave de prefixo de título.
        tamanho_minimo_prefixo: Tamanho mínimo da chave de prefixo para formar bloco.
    """

    limiar_sim_autor: float = 0.90
    limiar_sim_titulo_estrito: float = 0.96
    tolerancia_anos: int = 1
    tamanho_prefixo: int = 18
    tamanho_minimo_prefixo: int = 12

    @classmethod
    def a_partir_config(cls, config: ConfigGlobal) -> ParametrosDeduplicacao:
        """Carrega parâmetros de ``ConfigGlobal`` com fallbacks seguros.

        Args:
            config: Instância de configuração global do pipeline.

        Returns:
            Instância imutável de ``ParametrosDeduplicacao``.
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


def _resolver_caminho_opcional(valor: str | Path) -> Path:
    """Converte ``str`` ou ``Path`` em caminho absoluto ancorado em ``DIRETORIO_RAIZ``.

    Args:
        valor: Caminho relativo ou absoluto a ser resolvido.

    Returns:
        Objeto ``Path`` absoluto.
    """
    caminho = Path(valor)
    return caminho if caminho.is_absolute() else DIRETORIO_RAIZ / caminho


def resolver_caminhos(
    entrada_cli: str | Path | None = None,
    saida_cli: str | Path | None = None,
    log_csv_cli: str | Path | None = None,
) -> tuple[Path, Path, Path]:
    """Resolve caminhos de entrada, saída única e log de deduplicação.

    Args:
        entrada_cli: Caminho opcional informado via CLI para a base bruta.
        saida_cli: Caminho opcional informado via CLI para a base única.
        log_csv_cli: Caminho opcional para o CSV de log de deduplicação.

    Returns:
        Tupla ``(arq_bruto, arq_unico, arq_log)`` resolvida.
    """
    arq_bruto = resolver_recurso_datapackage(
        "01_identificacao_bruta", ARQUIVO_IDENTIFICACAO_BRUTA_PADRAO
    )
    arq_unico = resolver_recurso_datapackage(
        "01_identificacao_unica", ARQUIVO_IDENTIFICACAO_UNICA_PADRAO
    )
    arq_log = resolver_recurso_datapackage(
        "01_deduplicacao_log", ARQUIVO_DEDUP_LOG_PADRAO
    )

    if entrada_cli:
        arq_bruto = _resolver_caminho_opcional(entrada_cli)
    if saida_cli:
        arq_unico = _resolver_caminho_opcional(saida_cli)
    if log_csv_cli:
        arq_log = _resolver_caminho_opcional(log_csv_cli)

    return arq_bruto, arq_unico, arq_log


def _chave_prefixo_titulo(titulo: str, tamanho_prefixo: int = 18) -> str:
    """Gera chave de blocagem delegando à função canônica da camada ``base``.

    Args:
        titulo: Título bruto da referência bibliográfica.
        tamanho_prefixo: Comprimento máximo da chave de prefixo.

    Returns:
        Chave de prefixo normalizada para blocagem.
    """
    return chave_prefixo_titulo(titulo, tamanho=tamanho_prefixo)


def extrair_marcadores_seriados(titulo: str) -> set[str]:
    """Detecta marcadores seriados ou anos no título via camada ``base``.

    Args:
        titulo: Título da obra a ser inspecionado.

    Returns:
        Conjunto de marcadores de parte, volume, edição ou ano encontrados.
    """
    return _extrair_marcadores_base(titulo)


def _pontuar_completude_registro(registro: dict[str, str]) -> tuple[int, int]:
    """Calcula pontuação de completude de metadados e tamanho do resumo.

    Args:
        registro: Dicionário representando um registro bibliográfico.

    Returns:
        Tupla ``(quantidade_campos_preenchidos, tamanho_resumo_limpo)``.
    """
    score = sum(
        1
        for campo in CAMPOS_COMPLETUDE
        if limpar_texto_bibliografico(registro.get(campo, ""))
    )
    tamanho_resumo = len(limpar_texto_bibliografico(registro.get("resumo", "")))
    return score, tamanho_resumo


def verificar_duplicata(
    r1: dict[str, str],
    r2: dict[str, str],
    params: ParametrosDeduplicacao = ParametrosDeduplicacao(),
) -> tuple[bool, str, float]:
    """Avalia se dois registros representam a mesma obra bibliográfica.

    Args:
        r1: Primeiro registro bibliográfico.
        r2: Segundo registro bibliográfico.
        params: Parâmetros de similaridade e tolerância temporal.

    Returns:
        Tupla ``(eh_duplicata, regra_match, similaridade)``.
    """
    doi1 = extrair_doi_puro(r1.get("doi_ou_url", ""))
    doi2 = extrair_doi_puro(r2.get("doi_ou_url", ""))

    # Evita falsos positivos quando dois DOIs distintos são explicitamente informados.
    if doi1 and doi2:
        if doi1 == doi2:
            return True, "DOI_EXATO", 1.0
        return False, "", 0.0

    t1 = limpar_texto_bibliografico(r1.get("titulo", ""))
    t2 = limpar_texto_bibliografico(r2.get("titulo", ""))
    if not t1 or not t2:
        return False, "", 0.0

    if extrair_marcadores_seriados(t1) != extrair_marcadores_seriados(t2):
        return False, "", 0.0

    ano1 = "".join(ch for ch in normalizar_ano(r1.get("ano", "")) if ch.isdigit())
    ano2 = "".join(ch for ch in normalizar_ano(r2.get("ano", "")) if ch.isdigit())
    if len(ano1) == 4 and len(ano2) == 4:
        if abs(int(ano1) - int(ano2)) > params.tolerancia_anos:
            return False, "", 0.0

    sim = calcular_similaridade_titulos(t1, t2)
    sob1 = extrair_sobrenomes(r1.get("autores", ""))
    sob2 = extrair_sobrenomes(r2.get("autores", ""))

    if sob1 and sob2:
        if sob1.intersection(sob2) and sim >= params.limiar_sim_autor:
            return True, "TITULO_ANO_AUTOR", sim
        return False, "", sim

    if sim >= params.limiar_sim_titulo_estrito:
        return True, "TITULO_ESTRITO", sim

    return False, "", sim


def _construir_candidatos_pares(
    registros: list[dict[str, str]],
    params: ParametrosDeduplicacao,
) -> tuple[set[tuple[int, int]], int, int]:
    """Indexa registros por DOI e prefixo de título para gerar pares candidatos.

    Args:
        registros: Lista de registros bibliográficos da base bruta.
        params: Parâmetros de blocagem por prefixo.

    Returns:
        Tupla ``(candidatos_pares, qtd_blocos_doi, qtd_blocos_prefixo)``.
    """
    indice_doi: dict[str, list[int]] = defaultdict(list)
    indice_prefixo: dict[str, list[int]] = defaultdict(list)

    for idx, reg in enumerate(registros):
        doi = extrair_doi_puro(reg.get("doi_ou_url", ""))
        if doi:
            indice_doi[doi].append(idx)
        chave_pref = _chave_prefixo_titulo(
            reg.get("titulo", ""), params.tamanho_prefixo
        )
        if len(chave_pref) >= params.tamanho_minimo_prefixo:
            indice_prefixo[chave_pref].append(idx)

    candidatos_pares: set[tuple[int, int]] = set()
    for indice in (indice_doi, indice_prefixo):
        for grupo in indice.values():
            for pos_a in range(len(grupo)):
                for pos_b in range(pos_a + 1, len(grupo)):
                    candidatos_pares.add((grupo[pos_a], grupo[pos_b]))

    return candidatos_pares, len(indice_doi), len(indice_prefixo)


def agrupar_duplicatas(
    registros: list[dict[str, str]],
    params: ParametrosDeduplicacao = ParametrosDeduplicacao(),
    logger: logging.Logger | None = None,
) -> tuple[dict[int, list[int]], dict[tuple[int, int], tuple[str, float]]]:
    """Executa blocagem e agrupamento transitivo via ``UnionFind``.

    Args:
        registros: Lista de dicionários de registros bibliográficos.
        params: Parâmetros de blocagem e equivalência.
        logger: Logger opcional para diagnóstico.

    Returns:
        Tupla ``(clusters, pares_detectados)``.
    """
    log = logger or obter_logger("deduplicar_corpus", familia="01")
    total = len(registros)
    uf = UnionFind(total)
    pares_detectados: dict[tuple[int, int], tuple[str, float]] = {}

    candidatos_pares, qtd_doi, qtd_prefixo = _construir_candidatos_pares(
        registros, params
    )
    log.debug(
        "Blocagem concluída: %d blocos DOI, %d blocos prefixo, %d par(es) candidato(s).",
        qtd_doi,
        qtd_prefixo,
        len(candidatos_pares),
    )

    for idx_i, idx_j in sorted(candidatos_pares):
        eh_dup, regra, sim = verificar_duplicata(
            registros[idx_i], registros[idx_j], params
        )
        if eh_dup:
            uf.union(idx_i, idx_j)
            pares_detectados[(idx_i, idx_j)] = (regra, sim)

    clusters: dict[int, list[int]] = defaultdict(list)
    for idx in range(total):
        clusters[uf.find(idx)].append(idx)

    return clusters, pares_detectados


def _herdar_campos_faltantes(
    canonico: dict[str, str], duplicado: dict[str, str]
) -> None:
    """Preenche campos ausentes do registro canônico com dados do duplicado.

    Args:
        canonico: Dicionário do registro canônico atualizado in-place.
        duplicado: Dicionário de um registro duplicado do mesmo cluster.
    """
    for campo in CAMPOS_HERDAVEIS:
        val_canon = limpar_texto_bibliografico(canonico.get(campo, ""))
        val_dup = limpar_texto_bibliografico(duplicado.get(campo, ""))
        if not val_canon and val_dup:
            canonico[campo] = (
                normalizar_ano(val_dup) if campo == "ano" else duplicado[campo]
            )


def _consolidar_unico_cluster(
    registros: list[dict[str, str]],
    indices: list[int],
    pares_detectados: dict[tuple[int, int], tuple[str, float]],
    logger: logging.Logger,
) -> tuple[dict[str, str], list[dict[str, str]]]:
    """Consolida um cluster individual elegendo o canônico e gerando seus logs.

    Args:
        registros: Lista completa de registros bibliográficos.
        indices: Índices dos registros pertencentes ao cluster.
        pares_detectados: Dicionário de pares confirmados e suas regras/similaridades.
        logger: Logger estruturado da etapa.

    Returns:
        Tupla ``(registro_canonico_consolidado, linhas_de_log_do_cluster)``.
    """
    indices_ordenados = sorted(
        indices,
        key=lambda idx: (_pontuar_completude_registro(registros[idx]), -idx),
        reverse=True,
    )
    idx_canon = indices_ordenados[0]
    canon = dict(registros[idx_canon])

    bases_cluster: list[str] = []
    for idx_membro in indices:
        base_m = limpar_texto_bibliografico(
            registros[idx_membro].get("base_busca", "")
        )
        if base_m and base_m not in bases_cluster:
            bases_cluster.append(base_m)

    ids_duplicados: list[str] = []
    logs_cluster: list[dict[str, str]] = []
    base_canon = limpar_texto_bibliografico(canon.get("base_busca", ""))

    for idx_dup in indices_ordenados[1:]:
        dup = registros[idx_dup]
        ids_duplicados.append(dup.get("id_ref", ""))
        _herdar_campos_faltantes(canon, dup)

        par_key = (min(idx_canon, idx_dup), max(idx_canon, idx_dup))
        regra_usada, sim_usada = pares_detectados.get(
            par_key, ("TRANSITIVO_CLUSTER", 1.0)
        )
        base_dup = limpar_texto_bibliografico(dup.get("base_busca", ""))
        tipo_dup = (
            "INTRA_BASE"
            if base_canon.lower() == base_dup.lower()
            else "INTER_BASES"
        )

        logger.debug(
            "[%s -> %s] %s | regra=%s | sim=%.4f (%s vs %s)",
            dup.get("id_ref", ""),
            canon.get("id_ref", ""),
            tipo_dup,
            regra_usada,
            sim_usada,
            base_dup or "N/A",
            base_canon or "N/A",
        )
        logs_cluster.append(
            {
                "id_ref_duplicado": dup.get("id_ref", ""),
                "id_ref_canonico": canon.get("id_ref", ""),
                "tipo_duplicata": tipo_dup,
                "base_duplicado": base_dup,
                "base_canonico": base_canon,
                "regra_match": regra_usada,
                "similaridade_titulo": f"{sim_usada:.4f}",
                "titulo_duplicado": limpar_texto_bibliografico(dup.get("titulo", "")),
                "titulo_canonico": limpar_texto_bibliografico(
                    canon.get("titulo", "")
                ),
            }
        )

    canon["bases_encontradas"] = "; ".join(bases_cluster)
    canon["ids_duplicados_agrupados"] = "; ".join(ids_duplicados)
    return canon, logs_cluster


def consolidar_clusters(
    registros: list[dict[str, str]],
    clusters: dict[int, list[int]],
    pares_detectados: dict[tuple[int, int], tuple[str, float]],
    logger: logging.Logger | None = None,
) -> tuple[list[dict[str, str]], list[dict[str, str]]]:
    """Elege o registro canônico de cada cluster, herda campos e gera o log.

    Args:
        registros: Lista de registros originais.
        clusters: Mapeamento de raiz do ``UnionFind`` para índices do cluster.
        pares_detectados: Pares equivalentes e respectivas regras/similaridades.
        logger: Logger opcional para diagnóstico.

    Returns:
        Tupla ``(registros_unicos, logs_duplicatas)``.
    """
    log = logger or obter_logger("deduplicar_corpus", familia="01")
    registros_unicos: list[dict[str, str]] = []
    logs_duplicatas: list[dict[str, str]] = []

    for _, indices in sorted(clusters.items(), key=lambda item: item[1][0]):
        canon, logs_cluster = _consolidar_unico_cluster(
            registros, indices, pares_detectados, log
        )
        registros_unicos.append(canon)
        logs_duplicatas.extend(logs_cluster)

    return registros_unicos, logs_duplicatas


def _alinhar_colunas_datapackage(
    df: pd.DataFrame, nome_recurso: str, colunas_fallback: list[str]
) -> pd.DataFrame:
    """Alinha a ordem de colunas ao esquema declarado em ``datapackage.json``.

    Args:
        df: ``DataFrame`` a ser reordenado e completado com colunas faltantes.
        nome_recurso: Nome lógico do recurso no ``datapackage.json``.
        colunas_fallback: Ordem de colunas utilizada quando não há esquema no pacote.

    Returns:
        ``DataFrame`` alinhado ao esquema esperado.
    """
    esquema = obter_esquema_datapackage(nome_recurso)
    colunas_alvo = esquema if esquema else colunas_fallback
    for col in colunas_alvo:
        if col not in df.columns:
            df[col] = ""
    extras = [c for c in df.columns if c not in colunas_alvo]
    return df[colunas_alvo + extras]


def gerar_relatorio_markdown(
    df_bruto: pd.DataFrame,
    df_unico: pd.DataFrame,
    df_log: pd.DataFrame,
    logs_duplicatas: list[dict[str, str]],
    arq_bruto: Path,
    arq_unico: Path,
    caminho_relatorio: Path = ARQUIVO_RELATORIO_MD,
) -> None:
    """Gera o relatório auditável de deduplicação em Markdown para o PRISMA.

    Args:
        df_bruto: DataFrame de entrada da identificação bruta.
        df_unico: DataFrame consolidado de registros únicos.
        df_log: DataFrame granular de duplicatas removidas.
        logs_duplicatas: Lista de registros de log de deduplicação.
        arq_bruto: Caminho do arquivo de entrada.
        arq_unico: Caminho do arquivo de saída única.
        caminho_relatorio: Caminho de destino do relatório Markdown.
    """
    agora = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    qtd_intra = sum(
        1 for item in logs_duplicatas if item["tipo_duplicata"] == "INTRA_BASE"
    )
    qtd_inter = sum(
        1 for item in logs_duplicatas if item["tipo_duplicata"] == "INTER_BASES"
    )

    contagem_por_base = (
        df_bruto["base_busca"]
        .apply(limpar_texto_bibliografico)
        .value_counts()
        .to_dict()
        if "base_busca" in df_bruto.columns and not df_bruto.empty
        else {}
    )

    linhas_md = [
        "# Relatório Auditável de Deduplicação (Fluxograma PRISMA)",
        "",
        f"- **Data/Hora da Execução:** `{agora}`",
        f"- **Total de registros identificados nas bases (`{arq_bruto.name}`):** `{len(df_bruto)}`",
        f"- **Registros duplicados removidos antes da triagem:** `{len(df_log)}` "
        f"(`{qtd_inter}` inter-bases | `{qtd_intra}` intra-base)",
        f"- **Registros únicos rastreados (`{arq_unico.name}`):** `{len(df_unico)}`",
        "",
        "## 1. Identificação por Base de Dados (Topo do Fluxograma PRISMA)",
        "",
        "| Base de Busca | Registros Identificados (`n`) |",
        "| :--- | :---: |",
    ]
    if contagem_por_base:
        for nome_base, qtd in contagem_por_base.items():
            linhas_md.append(f"| {nome_base or 'Não informada'} | {qtd} |")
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
        df_log["regra_match"].value_counts().to_dict() if not df_log.empty else {}
    )
    if contagem_regras:
        for regra, qtd in contagem_regras.items():
            linhas_md.append(f"| `{regra}` | {qtd} |")
    else:
        linhas_md.append("| _Nenhuma duplicata detectada_ | 0 |")

    salvar_texto_atomico("\n".join(linhas_md) + "\n", caminho_relatorio)


def _carregar_base_bruta(
    arq_bruto: Path, resultado: ResultadoEtapa, logger: logging.Logger
) -> pd.DataFrame | None:
    """Carrega e higieniza minimamente o CSV de identificação bruta.

    Args:
        arq_bruto: Caminho do arquivo CSV da base bruta.
        resultado: Instância de ``ResultadoEtapa`` para registro de erros ou alertas.
        logger: Logger estruturado da etapa.

    Returns:
        ``DataFrame`` carregado ou ``None`` em caso de ausência ou falha de leitura.
    """
    if not arq_bruto.exists():
        msg_erro = f"Arquivo bruto de identificação não encontrado: `{arq_bruto}`."
        resultado.registrar_erro(msg_erro)
        resultado.mensagem = (
            "Deduplicação abortada: arquivo `01_identificacao_bruta.csv` ausente."
        )
        logger.error("%s", msg_erro)
        return None

    try:
        df = pd.read_csv(
            arq_bruto,
            sep=",",
            encoding="utf-8",
            dtype=str,
            keep_default_na=False,
        ).fillna("")
    except (OSError, UnicodeDecodeError, ValueError, pd.errors.EmptyDataError) as exc:
        msg_erro = (
            f"Falha ao ler `{arq_bruto.name}` (verifique UTF-8 e delimitadores): {exc}"
        )
        resultado.registrar_erro(msg_erro)
        resultado.mensagem = (
            "Deduplicação abortada por erro de leitura na base bruta."
        )
        logger.error("%s", msg_erro)
        return None

    if "id_ref" in df.columns:
        df["id_ref"] = df["id_ref"].str.strip()

    if df.empty:
        msg_vazio = f"A base `{arq_bruto.name}` está vazia (0 registros identificados)."
        resultado.registrar_alerta(msg_vazio)
        logger.warning("%s", msg_vazio)

    return df


def _persistir_artefatos(
    df_unico: pd.DataFrame,
    df_log: pd.DataFrame,
    logs_duplicatas: list[dict[str, str]],
    df_bruto: pd.DataFrame,
    arq_bruto: Path,
    arq_unico: Path,
    arq_log_csv: Path,
    caminho_relatorio: Path,
    criar_backup: bool,
    resultado: ResultadoEtapa,
    logger: logging.Logger,
) -> None:
    """Salva CSVs únicos/log e relatório Markdown de forma atômica.

    Args:
        df_unico: ``DataFrame`` consolidado de registros únicos.
        df_log: ``DataFrame`` granular de duplicatas removidas.
        logs_duplicatas: Lista de dicionários que compõem o log de deduplicação.
        df_bruto: ``DataFrame`` original da identificação bruta.
        arq_bruto: Caminho do CSV de entrada.
        arq_unico: Caminho do CSV de saída única.
        arq_log_csv: Caminho do CSV de log de deduplicação.
        caminho_relatorio: Caminho de saída do relatório Markdown.
        criar_backup: Indica se snapshots pré-escrita devem ser gerados.
        resultado: Instância de ``ResultadoEtapa`` onde os artefatos são registrados.
        logger: Logger estruturado da etapa.
    """
    salvar_csv_atomico(df_unico, arq_unico, criar_backup=criar_backup)
    salvar_csv_atomico(df_log, arq_log_csv, criar_backup=criar_backup)
    gerar_relatorio_markdown(
        df_bruto=df_bruto,
        df_unico=df_unico,
        df_log=df_log,
        logs_duplicatas=logs_duplicatas,
        arq_bruto=arq_bruto,
        arq_unico=arq_unico,
        caminho_relatorio=caminho_relatorio,
    )
    resultado.registrar_artefato(arq_unico)
    resultado.registrar_artefato(arq_log_csv)
    resultado.registrar_artefato(caminho_relatorio)
    logger.info(
        "Artefatos salvos: '%s', '%s' e '%s'.",
        arq_unico,
        arq_log_csv,
        caminho_relatorio,
    )


def executar(
    config: ConfigGlobal | None = None,
    dry_run: bool = False,
    *,
    entrada: str | Path | None = None,
    saida: str | Path | None = None,
    log_csv: str | Path | None = None,
    relatorio_md: Path | None = None,
    criar_backup: bool = True,
) -> ResultadoEtapa:
    """Executa a deduplicação do corpus bruto seguindo ``EtapaPipeline``.

    Args:
        config: Configuração global da execução; usa ``CONFIG`` quando ``None``.
        dry_run: Quando ``True``, executa sem gravar arquivos em disco.
        entrada: Caminho opcional de entrada da base bruta.
        saida: Caminho opcional de saída da base única.
        log_csv: Caminho opcional para o log granular em CSV.
        relatorio_md: Caminho opcional do relatório Markdown; usa padrão quando ``None``.
        criar_backup: Indica se snapshots pré-escrita devem ser gerados.

    Returns:
        Objeto ``ResultadoEtapa`` com métricas, alertas, erros e artefatos.
    """
    cfg_ativa = config if config is not None else CONFIG
    destino_relatorio = (
        relatorio_md if relatorio_md is not None else ARQUIVO_RELATORIO_MD
    )
    logger = obter_logger("deduplicar_corpus", familia="01")
    resultado = ResultadoEtapa(
        etapa="deduplicar_corpus",
        familia="01",
        dry_run=dry_run,
    )

    params = ParametrosDeduplicacao.a_partir_config(cfg_ativa)
    arq_bruto, arq_unico, arq_log_csv = resolver_caminhos(entrada, saida, log_csv)

    registrar_separador_etapa(
        logger,
        "Deduplicação Bibliográfica do Corpus Bruto (PRISMA)",
        dry_run=dry_run,
    )

    df = _carregar_base_bruta(arq_bruto, resultado, logger)
    if df is None:
        return resultado

    colunas_base = list(df.columns)
    for col_extra in ("bases_encontradas", "ids_duplicados_agrupados"):
        if col_extra not in colunas_base:
            colunas_base.append(col_extra)

    registros: list[dict[str, Any]] = df.to_dict(orient="records")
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

    qtd_intra = sum(
        1 for item in logs_duplicatas if item["tipo_duplicata"] == "INTRA_BASE"
    )
    qtd_inter = sum(
        1 for item in logs_duplicatas if item["tipo_duplicata"] == "INTER_BASES"
    )
    qtd_sem_doi = sum(
        1 for reg in registros if not extrair_doi_puro(reg.get("doi_ou_url", ""))
    )

    if qtd_sem_doi > 0:
        msg_sem_doi = (
            f"{qtd_sem_doi} registro(s) bruto(s) não possuem DOI válido e "
            "dependeram de matching lexical por título/autoria."
        )
        resultado.registrar_alerta(msg_sem_doi)
        logger.warning("%s", msg_sem_doi)

    if not dry_run:
        _persistir_artefatos(
            df_unico=df_unico,
            df_log=df_log,
            logs_duplicatas=logs_duplicatas,
            df_bruto=df,
            arq_bruto=arq_bruto,
            arq_unico=arq_unico,
            arq_log_csv=arq_log_csv,
            caminho_relatorio=destino_relatorio,
            criar_backup=criar_backup,
            resultado=resultado,
            logger=logger,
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
        help="Caminho alternativo para o CSV bruto (padrão: dados/01_identificacao_bruta.csv).",
    )
    parser.add_argument(
        "--saida",
        type=str,
        default=None,
        help="Caminho alternativo para o CSV único (padrão: dados/01_identificacao_unica.csv).",
    )
    parser.add_argument(
        "--sem-backup",
        action="store_true",
        help="Não gera snapshots pré-escrita em dados/.historico/ antes de sobrescrever os CSVs.",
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
        etapa="deduplicar_corpus",
        familia="01",
        dry_run=args.dry_run,
        emitir_json=args.json,
    )


if __name__ == "__main__":
    main()