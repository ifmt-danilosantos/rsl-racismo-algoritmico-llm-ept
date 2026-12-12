"""Deduplica registros da identificação bruta da RSL (fluxograma PRISMA).

Este módulo consolida os registros coletados na etapa de identificação da
Revisão Sistemática da Literatura, eliminando duplicatas intra-base e
inter-bases antes da etapa de triagem, mantendo rastreabilidade completa dos
agrupamentos realizados.

O fluxo algorítmico de deduplicação compreende:
    1. Blocagem eficiente por DOI normalizado e por prefixo de título sem
       artigos iniciais (evitando comparações quadráticas exaustivas).
    2. Verificação de equivalência em três níveis: DOI exato, combinação de
       título + ano (±1 ano) + sobrenomes de autoria (similaridade >= 0.90) e
       título estrito (similaridade >= 0.96) quando faltam autores.
    3. Agrupamento transitivo via estrutura de conjuntos disjuntos
       (``UnionFind``) e eleição do registro canônico por escore de completude
       de metadados, herdando campos vazios dos registros duplicados.
    4. Exportação da base única, do log granular em CSV e do relatório
       auditável em Markdown para o fluxograma PRISMA.

Entradas:
    - ``dados/01_identificacao_bruta.csv`` (ou caminho via ``--entrada``)
    - ``datapackage.json`` (opcional, para resolução dinâmica de caminhos)

Saídas:
    - ``dados/01_identificacao_unica.csv`` (ou caminho via ``--saida``)
    - ``dados/01_deduplicacao_log.csv``
    - ``logs/relatorio_deduplicacao_prisma.md``
"""

import argparse
from collections import defaultdict
from datetime import datetime, timezone
from difflib import SequenceMatcher
import json
import os
from pathlib import Path
import re
import sys
import unicodedata

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from normalizacao_campos import (
    extrair_doi_puro,
    limpar_texto_bibliografico,
    normalizar_ano,
)

DIRETORIO_RAIZ: Path = Path(__file__).resolve().parent.parent
DATAPACKAGE_PATH: Path = DIRETORIO_RAIZ / "datapackage.json"
ARQUIVO_BRUTO_PADRAO: Path = (
    DIRETORIO_RAIZ / "dados" / "01_identificacao_bruta.csv"
)
ARQUIVO_UNICO_PADRAO: Path = (
    DIRETORIO_RAIZ / "dados" / "01_identificacao_unica.csv"
)
ARQUIVO_LOG_CSV_PADRAO: Path = (
    DIRETORIO_RAIZ / "dados" / "01_deduplicacao_log.csv"
)
ARQUIVO_RELATORIO_MD: Path = (
    DIRETORIO_RAIZ / "logs" / "relatorio_deduplicacao_prisma.md"
)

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


def resolver_caminhos_datapackage(
    entrada_cli: str | None = None,
    saida_cli: str | None = None,
) -> tuple[Path, Path, Path]:
    """Resolve caminhos de entrada, saída única e log de deduplicação.

    Consulta ``datapackage.json`` para localizar dinamicamente os recursos
    ``01_identificacao_bruta``, ``01_identificacao_unica`` e
    ``01_deduplicacao_log``, usando os caminhos padrão como fallback e
    respeitando eventuais argumentos fornecidos via CLI.

    Args:
        entrada_cli: Caminho opcional via linha de comando para o CSV bruto.
        saida_cli: Caminho opcional via linha de comando para o CSV único.

    Returns:
        Tupla ``(arq_bruto, arq_unico, arq_log)`` com objetos ``Path``.
    """
    arq_bruto = ARQUIVO_BRUTO_PADRAO
    arq_unico = ARQUIVO_UNICO_PADRAO
    arq_log = ARQUIVO_LOG_CSV_PADRAO

    if DATAPACKAGE_PATH.exists():
        try:
            dp = json.loads(DATAPACKAGE_PATH.read_text(encoding="utf-8"))
            for res in dp.get("resources", []):
                nome = res.get("name", "")
                caminho = res.get("path", "")
                if nome == "01_identificacao_bruta" and caminho:
                    arq_bruto = DIRETORIO_RAIZ / caminho
                elif nome == "01_identificacao_unica" and caminho:
                    arq_unico = DIRETORIO_RAIZ / caminho
                elif nome == "01_deduplicacao_log" and caminho:
                    arq_log = DIRETORIO_RAIZ / caminho
        except Exception:
            pass

    if entrada_cli:
        p = Path(entrada_cli)
        arq_bruto = p if p.is_absolute() else DIRETORIO_RAIZ / p
    if saida_cli:
        p = Path(saida_cli)
        arq_unico = p if p.is_absolute() else DIRETORIO_RAIZ / p

    return arq_bruto, arq_unico, arq_log


def _norm_basico(texto: str | None) -> str:
    """Normaliza texto removendo acentos, pontuação e caixa alta.

    Args:
        texto: Texto bruto a ser normalizado.

    Returns:
        String alfanumérica em minúsculas com espaços simples.
    """
    if not texto or pd.isna(texto):
        return ""
    nfkd = unicodedata.normalize("NFKD", str(texto).lower())
    sem_acento = "".join(c for c in nfkd if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9\s]", " ", sem_acento).strip()


def _limpar_str(val: str | None) -> str:
    """Aplica limpeza bibliográfica padrão a um valor textual.

    Args:
        val: Conteúdo textual bruto.

    Returns:
        Texto higienizado sem espaços excedentes ou caracteres espúrios.
    """
    return limpar_texto_bibliografico(val or "")


def _chave_prefixo_titulo(titulo: str) -> str:
    """Gera chave de blocagem removendo artigos iniciais comuns.

    Evita falhas de agrupamento quando uma base indexa o título com artigo
    definido/indefinido inicial (ex.: ``"The ..."`` ou ``"A ..."``) e outra
    base o omite.

    Args:
        titulo: Título da referência bibliográfica.

    Returns:
        Prefixo normalizado de até 18 caracteres sem artigos iniciais.
    """
    norm = re.sub(r"\s+", " ", _norm_basico(titulo))
    norm_sem_artigo = re.sub(
        r"^(?:o|a|os|as|um|uma|the|an|el|la|los|las)\s+", "", norm
    )
    return norm_sem_artigo[:18]


def extrair_marcadores_seriados(titulo: str) -> set[str]:
    """Detecta indicadores de partes, volumes, edições ou anos no título.

    Utilizado como barreira de segurança para impedir que partes distintas
    de uma mesma série (ex.: 'Parte 1' vs. 'Parte 2') sejam fundidas.

    Args:
        titulo: Título da referência bibliográfica.

    Returns:
        Conjunto de marcadores seriais normalizados identificados.
    """
    t = _norm_basico(titulo)
    padroes = [
        r" (?:parte|part|pt|vol|volume|v|etapa|fase|capitulo|cap|ed|edicao|tomo|t)\s*([ivxlcdm]+|\d+) ",
        r" ([ivxlcdm]{1,5}|\d{1,2})\s*(?:parte|etapa|fase|edicao) ",
        r" (20\d{2}) ",
    ]
    marcadores: set[str] = set()
    for padrao in padroes:
        for m in re.finditer(padrao, t):
            marcadores.add(m.group(0).strip())
    return marcadores


def extrair_sobrenomes(autores_str: str | None) -> set[str]:
    """Extrai o conjunto de sobrenomes normalizados de uma string de autores.

    Suporta formatos invertidos (``Sobrenome, Nome``) e diretos
    (``Nome Sobrenome``), separados por ``;`` ou ``and``.

    Args:
        autores_str: String contendo os autores da obra.

    Returns:
        Conjunto de sobrenomes normalizados com pelo menos 3 caracteres.
    """
    s = _limpar_str(autores_str)
    if not s:
        return set()
    sobrenomes: set[str] = set()
    for autor in re.split(r";| and ", s, flags=re.IGNORECASE):
        autor = autor.strip()
        if not autor:
            continue
        if "," in autor:
            sob = autor.split(",")[0].strip()
        else:
            partes = autor.split()
            sob = partes[-1] if partes else ""
        norm = _norm_basico(sob)
        if len(norm) >= 3:
            sobrenomes.add(norm)
    return sobrenomes


def calcular_similaridade(t1: str, t2: str) -> float:
    """Calcula a similaridade lexical normalizada entre dois títulos.

    Args:
        t1: Primeiro título para comparação.
        t2: Segundo título para comparação.

    Returns:
        Razão de similaridade entre ``0.0`` e ``1.0`` via ``SequenceMatcher``.
    """
    s1 = re.sub(r"\s+", " ", _norm_basico(t1))
    s2 = re.sub(r"\s+", " ", _norm_basico(t2))
    if not s1 or not s2:
        return 0.0
    if s1 == s2:
        return 1.0
    return SequenceMatcher(None, s1, s2).ratio()


def pontuar_completude(row: dict[str, str]) -> tuple[int, str]:
    """Calcula escore de completude dos metadados para eleger o registro canônico.

    Atribui pesos cumulativos conforme a presença e qualidade dos campos:
    DOI válido (+4) ou URL (+1), resumo >= 80 caracteres (+3), autores (+2),
    veículo de publicação (+1) e ano com 4 dígitos (+1).

    Args:
        row: Dicionário representando um registro bibliográfico.

    Returns:
        Tupla ``(score, id_ref)`` usada como chave de ordenação.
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
    r1: dict[str, str], r2: dict[str, str]
) -> tuple[bool, str, float]:
    """Avalia se dois registros representam a mesma obra bibliográfica.

    Aplica regras hierárquicas de correspondência:
        1. ``DOI_EXATO``: ambos possuem DOI válido e idêntico.
        2. ``TITULO_ANO_AUTOR``: ausência de conflito de série/ano (±1 ano),
           interseção de sobrenomes e similaridade de título >= ``0.90``.
        3. ``TITULO_ESTRITO``: quando falta autoria em ao menos um registro,
           exige similaridade de título >= ``0.96``.

    Args:
        r1: Primeiro registro bibliográfico.
        r2: Segundo registro bibliográfico.

    Returns:
        Tupla ``(eh_duplicata, regra_match, similaridade_titulo)``.
    """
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

    # Verificação de ano (±1 ano de tolerância)
    ano1 = re.sub(r"\D", "", normalizar_ano(r1.get("ano", "")))
    ano2 = re.sub(r"\D", "", normalizar_ano(r2.get("ano", "")))
    if len(ano1) == 4 and len(ano2) == 4:
        if abs(int(ano1) - int(ano2)) > 1:
            return False, "", 0.0

    sim = calcular_similaridade(t1, t2)
    sob1 = extrair_sobrenomes(r1.get("autores", ""))
    sob2 = extrair_sobrenomes(r2.get("autores", ""))

    # 2. Match por Título + Autor
    if sob1 and sob2:
        if sob1.intersection(sob2) and sim >= 0.90:
            return True, "TITULO_ANO_AUTOR", sim
        return False, "", sim

    # 3. Match estrito apenas por título (quando falta autor em um dos lados)
    if sim >= 0.96:
        return True, "TITULO_ESTRITO", sim

    return False, "", sim


class UnionFind:
    """Estrutura de conjuntos disjuntos (Disjoint-Set) com compressão de caminho.

    Utilizada para agrupar transitivamente pares de registros duplicados em
    componentes conexos (clusters de mesma obra).

    Attributes:
        pai: Lista de ponteiros para o representante de cada elemento.
    """

    def __init__(self, n: int) -> None:
        """Inicializa ``n`` conjuntos unitários isolados.

        Args:
            n: Número total de registros indexados de ``0`` a ``n - 1``.
        """
        self.pai: list[int] = list(range(n))

    def find(self, x: int) -> int:
        """Localiza o representante raiz do conjunto de ``x``.

        Args:
            x: Índice do registro consultado.

        Returns:
            Índice do elemento raiz do cluster.
        """
        while self.pai[x] != x:
            self.pai[x] = self.pai[self.pai[x]]
            x = self.pai[x]
        return x

    def union(self, x: int, y: int) -> None:
        """Une os conjuntos que contêm os índices ``x`` e ``y``.

        Args:
            x: Índice do primeiro registro.
            y: Índice do segundo registro.
        """
        rx, ry = self.find(x), self.find(y)
        if rx != ry:
            self.pai[ry] = rx


def salvar_csv_atomico(df: pd.DataFrame, destino: Path) -> None:
    """Salva DataFrame em CSV UTF-8 de forma atômica via arquivo temporário.

    Args:
        df: DataFrame a ser persistido.
        destino: Caminho final do arquivo CSV.
    """
    destino.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = destino.with_suffix(f"{destino.suffix}.tmp")
    df.to_csv(tmp_path, index=False, encoding="utf-8")
    os.replace(tmp_path, destino)


def salvar_texto_atomico(conteudo: str, destino: Path) -> None:
    """Grava arquivo de texto UTF-8 de forma atômica via arquivo temporário.

    Args:
        conteudo: Conteúdo textual completo a ser escrito.
        destino: Caminho final do arquivo de saída.
    """
    destino.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = destino.with_suffix(f"{destino.suffix}.tmp")
    tmp_path.write_text(conteudo, encoding="utf-8")
    os.replace(tmp_path, destino)


def main() -> None:
    """Orquestra a deduplicação do corpus bruto e gera artefatos PRISMA."""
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
    args = parser.parse_args()

    arq_bruto, arq_unico, arq_log_csv = resolver_caminhos_datapackage(
        args.entrada, args.saida
    )
    if not arq_bruto.exists():
        raise FileNotFoundError(f"Arquivo bruto não encontrado: {arq_bruto}")

    df = pd.read_csv(arq_bruto, sep=",", encoding="utf-8", dtype=str).fillna("")
    if "id_ref" in df.columns:
        df["id_ref"] = df["id_ref"].str.strip()

    colunas_base = list(df.columns)
    for col_extra in ["bases_encontradas", "ids_duplicados_agrupados"]:
        if col_extra not in colunas_base:
            colunas_base.append(col_extra)

    registros: list[dict[str, str]] = df.to_dict(orient="records")
    n = len(registros)

    uf = UnionFind(n)
    pares_detectados: dict[tuple[int, int], tuple[str, float]] = {}

    indice_doi: dict[str, list[int]] = defaultdict(list)
    indice_prefixo: dict[str, list[int]] = defaultdict(list)

    for i, r in enumerate(registros):
        doi = extrair_doi_puro(r.get("doi_ou_url", ""))
        if doi:
            indice_doi[doi].append(i)
        chave_pref = _chave_prefixo_titulo(r.get("titulo", ""))
        if len(chave_pref) >= 12:
            indice_prefixo[chave_pref].append(i)

    candidatos_pares: set[tuple[int, int]] = set()
    for grupo in indice_doi.values():
        for idx_a in range(len(grupo)):
            for idx_b in range(idx_a + 1, len(grupo)):
                candidatos_pares.add((grupo[idx_a], grupo[idx_b]))

    for grupo in indice_prefixo.values():
        for idx_a in range(len(grupo)):
            for idx_b in range(idx_a + 1, len(grupo)):
                candidatos_pares.add((grupo[idx_a], grupo[idx_b]))

    for i, j in sorted(candidatos_pares):
        eh_dup, regra, sim = verificar_duplicata(registros[i], registros[j])
        if eh_dup:
            uf.union(i, j)
            pares_detectados[(i, j)] = (regra, sim)

    clusters: dict[int, list[int]] = defaultdict(list)
    for i in range(n):
        clusters[uf.find(i)].append(i)

    registros_unicos: list[dict[str, str]] = []
    logs_duplicatas: list[dict[str, str]] = []
    campos_herdaveis = (
        "autores",
        "ano",
        "veiculo_publicacao",
        "doi_ou_url",
        "resumo",
    )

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

            for campo in campos_herdaveis:
                if not _limpar_str(canon.get(campo, "")) and _limpar_str(
                    dup.get(campo, "")
                ):
                    canon[campo] = dup[campo]

            par_key = (min(idx_canon, idx_dup), max(idx_canon, idx_dup))
            regra_usada, sim_usada = pares_detectados.get(
                par_key, ("TRANSITIVO_CLUSTER", 1.0)
            )
            mesma_base = (
                _limpar_str(canon.get("base_busca", "")).lower()
                == _limpar_str(dup.get("base_busca", "")).lower()
            )

            logs_duplicatas.append(
                {
                    "id_ref_duplicado": dup["id_ref"],
                    "id_ref_canonico": canon["id_ref"],
                    "tipo_duplicata": (
                        "INTRA_BASE" if mesma_base else "INTER_BASES"
                    ),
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

    df_unico = pd.DataFrame(registros_unicos, columns=colunas_base)
    salvar_csv_atomico(df_unico, arq_unico)

    df_log = pd.DataFrame(logs_duplicatas, columns=COLUNAS_LOG_DEDUP)
    salvar_csv_atomico(df_log, arq_log_csv)

    agora = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    total_bruto = len(df)
    total_unicos = len(df_unico)
    total_removidos = len(df_log)
    qtd_intra = sum(
        1 for x in logs_duplicatas if x["tipo_duplicata"] == "INTRA_BASE"
    )
    qtd_inter = sum(
        1 for x in logs_duplicatas if x["tipo_duplicata"] == "INTER_BASES"
    )

    contagem_por_base = (
        df["base_busca"].apply(_limpar_str).value_counts().to_dict()
        if "base_busca" in df.columns and not df.empty
        else {}
    )

    linhas_md = [
        "# Relatório Auditável de Deduplicação (Fluxograma PRISMA)",
        "",
        f"- **Data/Hora da Execução:** `{agora}`",
        f"- **Total de registros identificados nas bases (`{arq_bruto.name}`):** `{total_bruto}`",
        f"- **Registros duplicados removidos antes da triagem:** `{total_removidos}` "
        f"(`{qtd_inter}` inter-bases | `{qtd_intra}` intra-base)",
        f"- **Registros únicos rastreados (`{arq_unico.name}`):** `{total_unicos}`",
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

    salvar_texto_atomico("".join(linhas_md) + "", ARQUIVO_RELATORIO_MD)

    print(
        f"Deduplicação concluída: {total_bruto} brutos -> {total_unicos} únicos "
        f"({total_removidos} duplicatas removidas)."
    )
    print(
        f"Arquivos gerados: - {arq_unico} - {arq_log_csv} - {ARQUIVO_RELATORIO_MD}"
    )


if __name__ == "__main__":
    main()
