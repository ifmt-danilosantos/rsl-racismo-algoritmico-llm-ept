from collections import defaultdict
from datetime import datetime, timezone
from difflib import SequenceMatcher
import json
from pathlib import Path
import re
import unicodedata

import pandas as pd

DIRETORIO_RAIZ = Path(__file__).resolve().parent.parent
ARQUIVO_BRUTO = DIRETORIO_RAIZ / "dados" / "01_identificacao_bruta.csv"
ARQUIVO_UNICO = DIRETORIO_RAIZ / "dados" / "01_identificacao_unica.csv"
ARQUIVO_LOG_CSV = DIRETORIO_RAIZ / "dados" / "01_deduplicacao_log.csv"
ARQUIVO_RELATORIO_MD = DIRETORIO_RAIZ / "logs" / "relatorio_deduplicacao_prisma.md"


def _norm_basico(texto: str) -> str:
    if not texto or pd.isna(texto):
        return ""
    nfkd = unicodedata.normalize("NFKD", str(texto).lower())
    sem_acento = "".join(c for c in nfkd if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9\s]", " ", sem_acento).strip()


def _limpar_str(val: str) -> str:
    if not val or pd.isna(val):
        return ""
    s = re.sub(r"\s+", " ", str(val)).strip()
    return "" if s.lower() in {"n/a", "nan", "none", "null", "xxxx"} else s


def extrair_doi_puro(link: str) -> str:
    s = _limpar_str(link)
    if not s:
        return ""
    m = re.search(r"(10\.\d{4,9}/[-._;()/:A-Za-z0-9]+)", s, flags=re.IGNORECASE)
    return m.group(1).rstrip(".,;").lower() if m else ""


def extrair_marcadores_seriados(titulo: str) -> set[str]:
    t = _norm_basico(titulo)
    padroes = [
        r"\b(?:parte|part|pt|vol|volume|v|etapa|fase|capitulo|cap|ed|edicao|tomo|t)\s*([ivxlcdm]+|\d+)\b",
        r"\b([ivxlcdm]{1,5}|\d{1,2})\s*(?:parte|etapa|fase|edicao)\b",
        r"\b(20\d{2})\b",
    ]
    marcadores = set()
    for padrao in padroes:
        for m in re.finditer(padrao, t):
            marcadores.add(m.group(0).strip())
    return marcadores


def extrair_sobrenomes(autores_str: str) -> set[str]:
    s = _limpar_str(autores_str)
    if not s:
        return set()
    sobrenomes = set()
    for autor in re.split(r";|\band\b", s, flags=re.IGNORECASE):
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
    s1, s2 = _norm_basico(t1), _norm_basico(t2)
    if not s1 or not s2:
        return 0.0
    if s1 == s2:
        return 1.0
    return SequenceMatcher(None, s1, s2).ratio()


def pontuar_completude(row: dict) -> tuple[int, str]:
    """Calcula escore de qualidade dos metadados para eleger o registro canônico."""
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
    if len(re.sub(r"\D", "", _limpar_str(row.get("ano", "")))) == 4:
        score += 1
    # Desempate determinístico pelo id_ref (mantém o primeiro coletado)
    return (score, row.get("id_ref", ""))


def verificar_duplicata(r1: dict, r2: dict) -> tuple[bool, str, float]:
    """Compara dois registros e retorna (eh_duplicata, regra, similaridade)."""
    doi1 = extrair_doi_puro(r1.get("doi_ou_url", ""))
    doi2 = extrair_doi_puro(r2.get("doi_ou_url", ""))

    # 1. Match exato por DOI
    if doi1 and doi2:
        if doi1 == doi2:
            return True, "DOI_EXATO", 1.0
        # DOIs explicitamente diferentes indicam obras diferentes
        return False, "", 0.0

    t1 = _limpar_str(r1.get("titulo", ""))
    t2 = _limpar_str(r2.get("titulo", ""))
    if not t1 or not t2:
        return False, "", 0.0

    # Bloqueio de séries/volumes/anos no título
    if extrair_marcadores_seriados(t1) != extrair_marcadores_seriados(t2):
        return False, "", 0.0

    # Verificação de ano (±1 ano de tolerância)
    ano1 = re.sub(r"\D", "", _limpar_str(r1.get("ano", "")))
    ano2 = re.sub(r"\D", "", _limpar_str(r2.get("ano", "")))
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
    def __init__(self, n: int):
        self.pai = list(range(n))

    def find(self, x: int) -> int:
        while self.pai[x] != x:
            self.pai[x] = self.pai[self.pai[x]]
            x = self.pai[x]
        return x

    def union(self, x: int, y: int) -> None:
        rx, ry = self.find(x), self.find(y)
        if rx != ry:
            self.pai[ry] = rx


def main() -> None:
    if not ARQUIVO_BRUTO.exists():
        raise FileNotFoundError(f"Arquivo bruto não encontrado: {ARQUIVO_BRUTO}")

    df = pd.read_csv(ARQUIVO_BRUTO, sep=",", encoding="utf-8", dtype=str).fillna("")
    df["id_ref"] = df["id_ref"].str.strip()
    registros = df.to_dict(orient="records")
    n = len(registros)

    uf = UnionFind(n)
    pares_detectados: dict[tuple[int, int], tuple[str, float]] = {}

    # Indexação rápida por DOI e por prefixo normalizado de título para evitar O(n²) cego
    indice_doi: dict[str, list[int]] = defaultdict(list)
    indice_prefixo: dict[str, list[int]] = defaultdict(list)

    for i, r in enumerate(registros):
        doi = extrair_doi_puro(r.get("doi_ou_url", ""))
        if doi:
            indice_doi[doi].append(i)
        norm_t = _norm_basico(r.get("titulo", ""))
        if len(norm_t) >= 12:
            indice_prefixo[norm_t[:18]].append(i)

    candidatos_pares: set[tuple[int, int]] = set()
    for grupo in indice_doi.values():
        for idx_a in range(len(grupo)):
            for idx_b in range(idx_a + 1, len(grupo)):
                candidatos_pares.add((grupo[idx_a], grupo[idx_b]))

    for grupo in indice_prefixo.values():
        for idx_a in range(len(grupo)):
            for idx_b in range(idx_a + 1, len(grupo)):
                candidatos_pares.add((grupo[idx_a], grupo[idx_b]))

    # Compara pares candidatos
    for i, j in sorted(candidatos_pares):
        eh_dup, regra, sim = verificar_duplicata(registros[i], registros[j])
        if eh_dup:
            uf.union(i, j)
            pares_detectados[(i, j)] = (regra, sim)

    # Agrupa clusters
    clusters: dict[int, list[int]] = defaultdict(list)
    for i in range(n):
        clusters[uf.find(i)].append(i)

    registros_unicos = []
    logs_duplicatas = []
    campos_herdaveis = ["autores", "ano", "veiculo_publicacao", "doi_ou_url", "resumo"]

    for _, indices in sorted(clusters.items(), key=lambda item: item[1][0]):
        # Elege o melhor registro do cluster como canônico
        indices_ordenados = sorted(
            indices,
            key=lambda idx: (
                pontuar_completude(registros[idx])[0],
                -idx,  # em caso de empate, mantém o que apareceu primeiro no CSV
            ),
            reverse=True,
        )
        idx_canon = indices_ordenados[0]
        canon = dict(registros[idx_canon])

        bases_cluster = []
        ids_duplicados = []

        for idx_membro in indices:
            base_m = _limpar_str(registros[idx_membro].get("base_busca", ""))
            if base_m and base_m not in bases_cluster:
                bases_cluster.append(base_m)

        for idx_dup in indices_ordenados[1:]:
            dup = registros[idx_dup]
            ids_duplicados.append(dup["id_ref"])

            # Herda metadados complementares da duplicata para o canônico
            for campo in campos_herdaveis:
                if not _limpar_str(canon.get(campo, "")) and _limpar_str(dup.get(campo, "")):
                    canon[campo] = dup[campo]

            # Recupera regra/similaridade registrada
            par_key = (min(idx_canon, idx_dup), max(idx_canon, idx_dup))
            regra_usada, sim_usada = pares_detectados.get(par_key, ("TRANSITIVO_CLUSTER", 1.0))
            mesma_base = (
                _limpar_str(canon.get("base_busca", "")).lower()
                == _limpar_str(dup.get("base_busca", "")).lower()
            )

            logs_duplicatas.append({
                "id_ref_duplicado": dup["id_ref"],
                "id_ref_canonico": canon["id_ref"],
                "tipo_duplicata": "INTRA_BASE" if mesma_base else "INTER_BASES",
                "base_duplicado": _limpar_str(dup.get("base_busca", "")),
                "base_canonico": _limpar_str(canon.get("base_busca", "")),
                "regra_match": regra_usada,
                "similaridade_titulo": f"{sim_usada:.4f}",
                "titulo_duplicado": _limpar_str(dup.get("titulo", "")),
                "titulo_canonico": _limpar_str(canon.get("titulo", "")),
            })

        canon["bases_encontradas"] = "; ".join(bases_cluster)
        canon["ids_duplicados_agrupados"] = "; ".join(ids_duplicados)
        registros_unicos.append(canon)

    df_unico = pd.DataFrame(registros_unicos)
    df_unico.to_csv(ARQUIVO_UNICO, index=False, encoding="utf-8")

    colunas_log = [
        "id_ref_duplicado",
        "id_ref_canonico",
        "tipo_duplicata",
        "base_duplicado",
        "base_canonico",
        "regra_match",
        "similaridade_titulo",
        "titulo_duplicado",
        "titulo_canonico",
    ]
    df_log = pd.DataFrame(logs_duplicatas, columns=colunas_log)
    df_log.to_csv(ARQUIVO_LOG_CSV, index=False, encoding="utf-8")

    # Gera relatório PRISMA em Markdown
    ARQUIVO_RELATORIO_MD.parent.mkdir(parents=True, exist_ok=True)
    agora = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    total_bruto = len(df)
    total_unicos = len(df_unico)
    total_removidos = len(df_log)
    qtd_intra = sum(1 for x in logs_duplicatas if x["tipo_duplicata"] == "INTRA_BASE")
    qtd_inter = sum(1 for x in logs_duplicatas if x["tipo_duplicata"] == "INTER_BASES")

    contagem_por_base = df["base_busca"].apply(_limpar_str).value_counts().to_dict()

    linhas_md = [
        "# Relatório Auditável de Deduplicação (Fluxograma PRISMA)",
        "",
        f"- **Data/Hora da Execução:** `{agora}`",
        f"- **Total de registros identificados nas bases (`01_identificacao_bruta.csv`):** `{total_bruto}`",
        f"- **Registros duplicados removidos antes da triagem:** `{total_removidos}` "
        f"(`{qtd_inter}` inter-bases | `{qtd_intra}` intra-base)",
        f"- **Registros únicos rastreados (`01_identificacao_unica.csv`):** `{total_unicos}`",
        "",
        "## 1. Identificação por Base de Dados (Topo do Fluxograma PRISMA)",
        "",
        "| Base de Busca | Registros Identificados (`n`) |",
        "| :--- | :---: |",
    ]
    for base, qtd in contagem_por_base.items():
        linhas_md.append(f"| {base or 'Não informada'} | {qtd} |")

    linhas_md.extend([
        "",
        "## 2. Resumo por Regra de Deduplicação",
        "",
        "| Regra Aplicada | Duplicatas Removidas |",
        "| :--- | :---: |",
    ])
    contagem_regras = df_log["regra_match"].value_counts().to_dict() if not df_log.empty else {}
    for regra, qtd in contagem_regras.items():
        linhas_md.append(f"| `{regra}` | {qtd} |")

    ARQUIVO_RELATORIO_MD.write_text("\n".join(linhas_md) + "\n", encoding="utf-8")

    print(f"Deduplicação concluída: {total_bruto} brutos -> {total_unicos} únicos ({total_removidos} duplicatas removidas).")
    print(f"Arquivos gerados:\n - {ARQUIVO_UNICO}\n - {ARQUIVO_LOG_CSV}\n - {ARQUIVO_RELATORIO_MD}")


if __name__ == "__main__":
    main()
