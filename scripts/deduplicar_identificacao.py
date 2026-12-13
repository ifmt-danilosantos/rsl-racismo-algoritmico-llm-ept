#!/usr/bin/env python3
"""Deduplica registros da identificação bruta da RSL (fluxograma PRISMA).

Este módulo consolida os registros coletados na etapa de identificação da
Revisão Sistemática da Literatura, eliminando duplicatas intra-base e
inter-bases antes da etapa de triagem, mantendo rastreabilidade completa dos
agrupamentos realizados.

Implementa o contrato padrão ``EtapaPipeline`` (``executar(config, dry_run) ->
ResultadoEtapa``) e o sistema unificado de logging (``obter_logger``),
emitindo métricas estruturadas, alertas não-bloqueantes (código 2), erros
bloqueantes (código 1) e suporte completo a execução simulada (``--dry-run``)
e saída JSON (``--json``).

O fluxo algorítmico de deduplicação compreende:
    1. Blocagem eficiente por DOI normalizado e por prefixo de título sem
       artigos iniciais (evitando comparações quadráticas exaustivas).
    2. Verificação de equivalência em três níveis: DOI exato, combinação de
       título + ano (±1 ano configurável) + sobrenomes de autoria (similaridade
       >= 0.90) e título estrito (similaridade >= 0.96) quando faltam autores.
    3. Agrupamento transitivo via estrutura de conjuntos disjuntos
       (``UnionFind``) e eleição do registro canônico por escore de completude
       de metadados, herdando campos vazios dos registros duplicados.
    4. Exportação atômica da base única, do log granular em CSV e do relatório
       auditável em Markdown para o fluxograma PRISMA.

Entradas:
    - ``dados/01_identificacao_bruta.csv`` (ou caminho via ``--entrada``)
    - ``datapackage.json`` (opcional, para resolução dinâmica de caminhos e esquemas)

Saídas:
    - ``dados/01_identificacao_unica.csv`` (ou caminho via ``--saida``; omitido em ``--dry-run``)
    - ``dados/01_deduplicacao_log.csv`` (omitido em ``--dry-run``)
    - ``logs/relatorio_deduplicacao_prisma.md`` (omitido em ``--dry-run``)
    - ``logs/pipeline.log``: Registro contínuo da execução via logger padrão.
"""

from __future__ import annotations

import argparse
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, timezone
from difflib import SequenceMatcher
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
    executar_cli_etapa,
    extrair_doi_puro,
    extrair_sobrenomes,
    limpar_texto_bibliografico,
    normalizar_ano,
    obter_esquema_datapackage,
    obter_logger,
    registrar_separador_etapa,
    remover_acentos,
    resolver_recurso_datapackage,
    salvar_csv_atomico,
    salvar_texto_atomico,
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
    """Parâmetros governáveis do algoritmo de deduplicação bibliográfica."""

    limiar_sim_autor: float = 0.90
    limiar_sim_titulo_estrito: float = 0.96
    tolerancia_anos: int = 1
    tamanho_prefixo: int = 18
    tamanho_minimo_prefixo: int = 12

    @classmethod
    def a_partir_config(cls, config: ConfigGlobal) -> ParametrosDeduplicacao:
        """Carrega parâmetros a partir de ``ConfigGlobal`` com fallbacks seguros."""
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


def resolver_caminhos_execucao(
    entrada_cli: str | None = None,
    saida_cli: str | None = None,
) -> tuple[Path, Path, Path]:
    """Resolve caminhos de entrada, saída única e log de deduplicação."""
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
        p = Path(entrada_cli)
        arq_bruto = p if p.is_absolute() else DIRETORIO_RAIZ / p
    if saida_cli:
        p = Path(saida_cli)
        arq_unico = p if p.is_absolute() else DIRETORIO_RAIZ / p

    return arq_bruto, arq_unico, arq_log


def _norm_basico(texto: str | None) -> str:
    """Normaliza texto removendo acentos, pontuação e caixa alta."""
    if not texto or pd.isna(texto):
        return ""
    sem_acento = remover_acentos(str(texto).lower())
    return re.sub(r"[^a-z0-9\s]", " ", sem_acento).strip()


def _limpar_str(val: str | None) -> str:
    """Aplica limpeza bibliográfica padrão a um valor textual."""
    return limpar_texto_bibliografico(val or "")


def _chave_prefixo_titulo(titulo: str, tamanho_prefixo: int = 18) -> str:
    """Gera chave de blocagem removendo artigos iniciais comuns."""
    norm = re.sub(r"\s+", " ", _norm_basico(titulo))
    norm_sem_artigo = re.sub(
        r"^(?:o|a|os|as|um|uma|the|an|el|la|los|las)\s+", "", norm
    )
    return norm_sem_artigo[:tamanho_prefixo]


def extrair_marcadores_seriados(titulo: str) -> set[str]:
    """Detecta indicadores de partes, volumes, edições ou anos no título."""
    t = _norm_basico(titulo)
    padroes = (
        r"\b(?:parte|part|pt|vol|volume|v|etapa|fase|capitulo|cap|ed|edicao|tomo|t)\s*([ivxlcdm]+|\d+)\b",
        r"\b([ivxlcdm]{1,5}|\d{1,2})\s*(?:parte|etapa|fase|edicao)\b",
        r"\b(20\d{2})\b",
    )
    marcadores: set[str] = set()
    for padrao in padroes:
        for m in re.finditer(padrao, t):
            marcadores.add(m.group(0).strip())
    return marcadores


def calcular_similaridade(t1: str, t2: str) -> float:
    """Calcula a similaridade lexical normalizada entre dois títulos."""
    s1 = re.sub(r"\s+", " ", _norm_basico(t1))
    s2 = re.sub(r"\s+", " ", _norm_basico(t2))
    if not s1 or not s2:
        return 0.0
    if s1 == s2:
        return 1.0
    return SequenceMatcher(None, s1, s2).ratio()


def pontuar_completude(row: dict[str, str]) -> tuple[int, str]:
    """Calcula escore de completude dos metadados para eleger o registro canônico."""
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
    """Avalia se dois registros representam a mesma obra bibliográfica."""
    doi1 = extrair_doi_puro(r1.get("doi_ou_url", ""))
    doi2 = extrair_doi_puro(r2.get("doi_ou_url", ""))

    # 1. Match exato por DOI
    if doi1 and doi2:
        if doi1 == doi2:
            return True, "DOI_EXATO", 1.0
        return False, "", 0.0

    t1 = _limpar_str(r1.get("titulo", ""))
    t2 = _limpar_str(r2.get("titulo", ""))
    if not t1 or not t2:
        return False, "", 0.0

    # Bloqueio de séries/volumes/anos no título
    if extrair_marcadores_seriados(t1) != extrair_marcadores_seriados(t2):
        return False, "", 0.0

    # Verificação de ano (±tolerancia_anos)
    ano1 = re.sub(r"\D", "", normalizar_ano(r1.get("ano", "")))
    ano2 = re.sub(r"\D", "", normalizar_ano(r2.get("ano", "")))
    if len(ano1) == 4 and len(ano2) == 4:
        if abs(int(ano1) - int(ano2)) > params.tolerancia_anos:
            return False, "", 0.0

    sim = calcular_similaridade(t1, t2)
    sob1 = extrair_sobrenomes(r1.get("autores", ""))
    sob2 = extrair_sobrenomes(r2.get("autores", ""))

    # 2. Match por Título + Autor
    if sob1 and sob2:
        if sob1.intersection(sob2) and sim >= params.limiar_sim_autor:
            return True, "TITULO_ANO_AUTOR", sim
        return False, "", sim

    # 3. Match estrito apenas por título (quando falta autor em um dos lados)
    if sim >= params.limiar_sim_titulo_estrito:
        return True, "TITULO_ESTRITO", sim

    return False, "", sim


class UnionFind:
    """Estrutura de conjuntos disjuntos (Disjoint-Set) com compressão de caminho."""

    def __init__(self, n: int) -> None:
        self.pai: list[int] = list(range(n))

    def find(self, x: int) -> int:
        while self.pai[x] != x:
            self.pai[x] = self.pai[self.pai[x]]
            x = self.pai[x]
        return x

    def union(self, x: int, y: int) -> None:
        rx, ry = self.find(x), self.find(y)
        if rx != ry:
            self.pai[ry] = rx


def agrupar_duplicatas(
    registros: list[dict[str, str]],
    params: ParametrosDeduplicacao = ParametrosDeduplicacao(),
    logger: logging.Logger | None = None,
) -> tuple[dict[int, list[int]], dict[tuple[int, int], tuple[str, float]]]:
    """Indexa registros em blocos e agrupa duplicatas transitivamente."""
    log = logger or obter_logger("deduplicar_identificacao", familia="01")
    n = len(registros)
    uf = UnionFind(n)
    pares_detectados: dict[tuple[int, int], tuple[str, float]] = {}

    indice_doi: dict[str, list[int]] = defaultdict(list)
    indice_prefixo: dict[str, list[int]] = defaultdict(list)

    for i, r in enumerate(registros):
        doi = extrair_doi_puro(r.get("doi_ou_url", ""))
        if doi:
            indice_doi[doi].append(i)
        chave_pref = _chave_prefixo_titulo(
            r.get("titulo", ""), params.tamanho_prefixo
        )
        if len(chave_pref) >= params.tamanho_minimo_prefixo:
            indice_prefixo[chave_pref].append(i)

    candidatos_pares: set[tuple[int, int]] = set()
    for grupo in (*indice_doi.values(), *indice_prefixo.values()):
        for idx_a in range(len(grupo)):
            for idx_b in range(idx_a + 1, len(grupo)):
                candidatos_pares.add((grupo[idx_a], grupo[idx_b]))

    log.debug(
        "Blocagem concluída: %d blocos DOI, %d blocos prefixo, %d pares candidatos.",
        len(indice_doi),
        len(indice_prefixo),
        len(candidatos_pares),
    )

    for i, j in sorted(candidatos_pares):
        eh_dup, regra, sim = verificar_duplicata(
            registros[i], registros[j], params
        )
        if eh_dup:
            uf.union(i, j)
            pares_detectados[(i, j)] = (regra, sim)

    clusters: dict[int, list[int]] = defaultdict(list)
    for i in range(n):
        clusters[uf.find(i)].append(i)

    return clusters, pares_detectados


def consolidar_clusters(
    registros: list[dict[str, str]],
    clusters: dict[int, list[int]],
    pares_detectados: dict[tuple[int, int], tuple[str, float]],
    logger: logging.Logger | None = None,
) -> tuple[list[dict[str, str]], list[dict[str, str]]]:
    """Elege o registro canônico de cada cluster e herda metadados faltantes."""
    log = logger or obter_logger("deduplicar_identificacao", familia="01")
    registros_unicos: list[dict[str, str]] = []
    logs_duplicatas: list[dict[str, str]] = []

    for _, indices in sorted(clusters.items(), key=lambda item: item[1][0]):
        indices_ordenados = sorted(
            indices,
            key=lambda idx: (
                pontuar_completude(registros[idx])[0],
                -idx,
            ),
            reverse=True,
        )
        idx_canon = indices_ordenados[0]
        canon = dict(registros[idx_canon])

        bases_cluster: list[str] = []
        ids_duplicados: list[str] = []

        for idx_membro in indices:
            base_m = _limpar_str(registros[idx_membro].get("base_busca", ""))
            if base_m and base_m not in bases_cluster:
                bases_cluster.append(base_m)

        for idx_dup in indices_ordenados[1:]:
            dup = registros[idx_dup]
            ids_duplicados.append(dup["id_ref"])

            for campo in CAMPOS_HERDAVEIS:
                val_canon = _limpar_str(canon.get(campo, ""))
                val_dup = _limpar_str(dup.get(campo, ""))
                if not val_canon and val_dup:
                    canon[campo] = (
                        normalizar_ano(val_dup)
                        if campo == "ano"
                        else dup[campo]
                    )

            par_key = (min(idx_canon, idx_dup), max(idx_canon, idx_dup))
            regra_usada, sim_usada = pares_detectados.get(
                par_key, ("TRANSITIVO_CLUSTER", 1.0)
            )
            mesma_base = (
                _limpar_str(canon.get("base_busca", "")).lower()
                == _limpar_str(dup.get("base_busca", "")).lower()
            )
            tipo_dup = "INTRA_BASE" if mesma_base else "INTER_BASES"

            log.debug(
                "Duplicata consolidada: %s -> %s (%s | regra=%s | sim=%.4f)",
                dup["id_ref"],
                canon["id_ref"],
                tipo_dup,
                regra_usada,
                sim_usada,
            )

            logs_duplicatas.append(
                {
                    "id_ref_duplicado": dup["id_ref"],
                    "id_ref_canonico": canon["id_ref"],
                    "tipo_duplicata": tipo_dup,
                    "base_duplicado": _limpar_str(dup.get("base_busca", "")),
                    "base_canonico": _limpar_str(canon.get("base_busca", "")),
                    "regra_match": regra_usada,
                    "similaridade_titulo": f"{sim_usada:.4f}",
                    "titulo_duplicado": _limpar_str(dup.get("titulo", "")),
                    "titulo_canonico": _limpar_str(canon.get("titulo", "")),
                }
            )

        canon["bases_encontradas"] = "; ".join(bases_cluster)
        canon["ids_duplicados_agrupados"] = "; ".join(ids_duplicados)
        registros_unicos.append(canon)

    return registros_unicos, logs_duplicatas


def _alinhar_colunas_datapackage(
    df: pd.DataFrame, nome_recurso: str, colunas_fallback: list[str]
) -> pd.DataFrame:
    """Alinha a ordem de colunas do DataFrame ao esquema declarado em ``datapackage.json``."""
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
    """Grava o relatório auditável de deduplicação em Markdown."""
    agora = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    total_bruto = len(df_bruto)
    total_unicos = len(df_unico)
    total_removidos = len(df_log)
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
        f"- **Total de registros identificados nas bases (`{nome_bruto}`):** `{total_bruto}`",
        f"- **Registros duplicados removidos antes da triagem:** `{total_removidos}` "
        f"(`{qtd_inter}` inter-bases | `{qtd_intra}` intra-base)",
        f"- **Registros únicos rastreados (`{nome_unico}`):** `{total_unicos}`",
        "",
        "## 1. Identificação por Base de Dados (Topo do Fluxograma PRISMA)",
        "",
        "| Base de Busca | Registros Identificados (`n`) |",
        "| :--- | :---: |",
    ]
    if contagem_por_base:
        for base, qtd in contagem_por_base.items():
            linhas_md.append(f"| {base or 'Não informada'} | {qtd} |")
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
    entrada: str | None = None,
    saida: str | None = None,
    criar_backup: bool = True,
) -> ResultadoEtapa:
    """Executa a deduplicação da identificação bruta seguindo ``EtapaPipeline``."""
    logger = obter_logger("deduplicar_identificacao", familia="01")
    resultado = ResultadoEtapa(
        etapa="deduplicar_identificacao",
        familia="01",
        dry_run=dry_run,
    )

    params = ParametrosDeduplicacao.a_partir_config(config)
    arq_bruto, arq_unico, arq_log_csv = resolver_caminhos_execucao(
        entrada, saida
    )

    registrar_separador_etapa(
        logger,
        "Deduplicação da Identificação Bruta (PRISMA)",
        dry_run=dry_run,
    )
    logger.debug(
        "Parâmetros ativos: sim_autor=%.2f, sim_titulo_estrito=%.2f, "
        "tolerancia_anos=%d, prefixo=%d (min=%d)",
        params.limiar_sim_autor,
        params.limiar_sim_titulo_estrito,
        params.tolerancia_anos,
        params.tamanho_prefixo,
        params.tamanho_minimo_prefixo,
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
    except Exception as exc:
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

    logger.debug(
        "Dataset bruto '%s' carregado com %d registro(s).",
        arq_bruto.name,
        len(df),
    )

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

    qtd_intra = sum(
        1 for x in logs_duplicatas if x["tipo_duplicata"] == "INTRA_BASE"
    )
    qtd_inter = sum(
        1 for x in logs_duplicatas if x["tipo_duplicata"] == "INTER_BASES"
    )
    qtd_sem_doi = sum(
        1 for r in registros if not extrair_doi_puro(r.get("doi_ou_url", ""))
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
            caminho_relatorio=ARQUIVO_RELATORIO_MD,
        )
        resultado.registrar_artefato(arq_unico)
        resultado.registrar_artefato(arq_log_csv)
        resultado.registrar_artefato(ARQUIVO_RELATORIO_MD)
        logger.info(
            "Artefatos salvos: '%s', '%s' e '%s'.",
            arq_unico,
            arq_log_csv,
            ARQUIVO_RELATORIO_MD,
        )

    resultado.registrar_metrica("registros_brutos", len(df))
    resultado.registrar_metrica("registros_unicos", len(df_unico))
    resultado.registrar_metrica("duplicatas_removidas", len(df_log))
    resultado.registrar_metrica("duplicatas_inter_bases", qtd_inter)
    resultado.registrar_metrica("duplicatas_intra_base", qtd_intra)
    resultado.registrar_metrica("registros_brutos_sem_doi", qtd_sem_doi)

    if resultado.avisos:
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
        help=(
            "Caminho alternativo para o CSV bruto "
            "(padrão: dados/01_identificacao_bruta.csv)."
        ),
    )
    parser.add_argument(
        "--saida",
        type=str,
        default=None,
        help=(
            "Caminho alternativo para o CSV único "
            "(padrão: dados/01_identificacao_unica.csv)."
        ),
    )
    parser.add_argument(
        "--sem-backup",
        action="store_true",
        help="Não gera cópias de segurança (.bak) antes de sobrescrever os CSVs.",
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