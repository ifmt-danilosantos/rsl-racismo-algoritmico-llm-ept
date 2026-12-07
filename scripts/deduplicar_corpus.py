from datetime import datetime, timezone
from difflib import SequenceMatcher
from pathlib import Path
import re
import unicodedata
import pandas as pd

# Caminhos do repositório
DIRETORIO_RAIZ = Path(__file__).resolve().parent.parent
ARQUIVO_ENTRADA = DIRETORIO_RAIZ / "dados" / "01_identificacao_completa.csv"
ARQUIVO_TRIAGEM = DIRETORIO_RAIZ / "dados" / "02_triagem_decisao.csv"
ARQUIVO_RELATORIO = DIRETORIO_RAIZ / "logs" / "relatorio_duplicatas.md"

LIMIAR_SIMILARIDADE_TITULO = 0.88


def carregar_mapa_triagem() -> dict[str, str]:
    """Mapeia id_ref -> status_triagem a partir de 02_triagem_decisao.csv."""
    if not ARQUIVO_TRIAGEM.exists():
        return {}
    try:
        df_tri = pd.read_csv(ARQUIVO_TRIAGEM, dtype=str).fillna("")
        if "id_ref" in df_tri.columns and "status_triagem" in df_tri.columns:
            return dict(
                zip(
                    df_tri["id_ref"].str.strip(),
                    df_tri["status_triagem"].str.strip(),
                )
            )
    except Exception:
        pass
    return {}


def normalizar_texto(texto: str) -> str:
    if not texto or pd.isna(texto):
        return ""
    nfkd = unicodedata.normalize("NFKD", str(texto).lower())
    sem_acento = "".join(c for c in nfkd if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9\s]", " ", sem_acento).strip()


def extrair_doi(valor: str) -> str:
    if not valor or pd.isna(valor):
        return ""
    match = re.search(r"(10\.\d{4,9}/[-._;()/:A-Za-z0-9]+)", str(valor).strip())
    return match.group(1).lower().rstrip(".") if match else ""


def normalizar_url(valor: str) -> str:
    if not valor or pd.isna(valor):
        return ""
    u = str(valor).strip().lower()
    if not u.startswith("http"):
        return ""
    u = re.sub(r"^https?://(www\.)?", "", u)
    return u.rstrip("/")


def similaridade(t1: str, t2: str) -> float:
    s1 = re.sub(r"\s+", " ", normalizar_texto(t1))
    s2 = re.sub(r"\s+", " ", normalizar_texto(t2))
    if len(s1) < 12 or len(s2) < 12:
        return 0.0
    return SequenceMatcher(None, s1, s2).ratio()


def limpar_md(texto: str, limite: int = 90) -> str:
    limpo = str(texto).replace("|", "\\|").replace("\n", " ").strip()
    return (limpo[:limite] + "...") if len(limpo) > limite else limpo


def main():
    if not ARQUIVO_ENTRADA.exists():
        raise FileNotFoundError(f"Arquivo não encontrado: {ARQUIVO_ENTRADA}")

    df = pd.read_csv(ARQUIVO_ENTRADA, dtype=str).fillna("")
    mapa_triagem = carregar_mapa_triagem()

    registros = df.to_dict(orient="records")
    for reg in registros:
        id_ref = reg["id_ref"].strip()
        reg["id_ref"] = id_ref
        reg["status_triagem"] = mapa_triagem.get(id_ref) or reg.get("status_triagem", "").strip() or "Pendente"

    total = len(registros)
    pares_duplicados = []
    pares_vistos = set()

    # Índices rápidos para DOI e URL
    mapa_doi: dict[str, list[dict]] = {}
    mapa_url: dict[str, list[dict]] = {}

    for reg in registros:
        doi = extrair_doi(reg.get("doi_ou_url", ""))
        url = normalizar_url(reg.get("doi_ou_url", ""))
        if doi:
            mapa_doi.setdefault(doi, []).append(reg)
        if url:
            mapa_url.setdefault(url, []).append(reg)

    # 1. Duplicatas por DOI idêntico
    for doi, grupo in mapa_doi.items():
        if len(grupo) > 1:
            base = grupo[0]
            for dup in grupo[1:]:
                chave = tuple(sorted([base["id_ref"], dup["id_ref"]]))
                if chave not in pares_vistos:
                    pares_vistos.add(chave)
                    pares_duplicados.append({
                        "id_principal": base["id_ref"],
                        "status_principal": base["status_triagem"],
                        "id_duplicado": dup["id_ref"],
                        "status_duplicado": dup["status_triagem"],
                        "criterio": f"DOI idêntico (`{doi}`)",
                        "score": 1.0,
                        "titulo_1": limpar_md(base.get("titulo", "")),
                        "titulo_2": limpar_md(dup.get("titulo", "")),
                    })

    # 2. Duplicatas por URL canônica idêntica
    for url, grupo in mapa_url.items():
        if len(grupo) > 1:
            base = grupo[0]
            for dup in grupo[1:]:
                chave = tuple(sorted([base["id_ref"], dup["id_ref"]]))
                if chave not in pares_vistos:
                    pares_vistos.add(chave)
                    pares_duplicados.append({
                        "id_principal": base["id_ref"],
                        "status_principal": base["status_triagem"],
                        "id_duplicado": dup["id_ref"],
                        "status_duplicado": dup["status_triagem"],
                        "criterio": "URL idêntica",
                        "score": 1.0,
                        "titulo_1": limpar_md(base.get("titulo", "")),
                        "titulo_2": limpar_md(dup.get("titulo", "")),
                    })

    # 3. Duplicatas por similaridade lexical de título
    for i in range(total):
        for j in range(i + 1, total):
            r1, r2 = registros[i], registros[j]
            chave = tuple(sorted([r1["id_ref"], r2["id_ref"]]))
            if chave in pares_vistos:
                continue

            if "corrompida" in r1.get("titulo", "").lower() or "corrompida" in r2.get("titulo", "").lower():
                continue

            sim = similaridade(r1.get("titulo", ""), r2.get("titulo", ""))
            if sim >= LIMIAR_SIMILARIDADE_TITULO:
                ano1 = r1.get("ano", "").strip()
                ano2 = r2.get("ano", "").strip()
                if ano1.isdigit() and ano2.isdigit() and abs(int(ano1) - int(ano2)) > 1:
                    continue

                pares_vistos.add(chave)
                pares_duplicados.append({
                    "id_principal": r1["id_ref"],
                    "status_principal": r1["status_triagem"],
                    "id_duplicado": r2["id_ref"],
                    "status_duplicado": r2["status_triagem"],
                    "criterio": f"Similaridade de título ({sim*100:.1f}%)",
                    "score": sim,
                    "titulo_1": limpar_md(r1.get("titulo", "")),
                    "titulo_2": limpar_md(r2.get("titulo", "")),
                })

    conflitos_aprovados = [
        p for p in pares_duplicados
        if p["status_principal"] == "Aprovado" and p["status_duplicado"] == "Aprovado"
    ]

    ARQUIVO_RELATORIO.parent.mkdir(parents=True, exist_ok=True)
    agora = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")

    linhas = [
        "# Relatório de Auditoria de Duplicatas (Protocolo PRISMA)",
        "",
        f"- **Data/Hora da Execução:** `{agora}`",
        "- **Bases Auditadas:** `dados/01_identificacao_completa.csv` × `dados/02_triagem_decisao.csv`",
        f"- **Total de Registros Analisados:** `{total}`",
        f"- **Pares Potencialmente Duplicados Detectados:** `{len(pares_duplicados)}`",
        f"- **Conflitos Críticos (Ambos 'Aprovado'):** `{len(conflitos_aprovados)}`",
        "",
        "## 1. Conflitos Críticos no Corpus Aprovado",
        "",
    ]

    if conflitos_aprovados:
        linhas.extend([
            "| ID 1 | ID 2 | Critério | Título 1 | Título 2 |",
            "| :--- | :--- | :--- | :--- | :--- |",
        ])
        for c in conflitos_aprovados:
            linhas.append(
                f"| `{c['id_principal']}` | `{c['id_duplicado']}` | {c['criterio']} | {c['titulo_1']} | {c['titulo_2']} |"
            )
        linhas.append("")
    else:
        linhas.append("_Nenhuma duplicata ativa detectada entre os registros aprovados._\n")

    linhas.extend([
        "## 2. Todos os Pares Sinalizados na Identificação",
        "",
    ])

    if pares_duplicados:
        linhas.extend([
            "| ID 1 (Status) | ID 2 (Status) | Critério | Título 1 | Título 2 |",
            "| :--- | :--- | :--- | :--- | :--- |",
        ])
        for p in pares_duplicados:
            linhas.append(
                f"| `{p['id_principal']}` ({p['status_principal']}) | "
                f"`{p['id_duplicado']}` ({p['status_duplicado']}) | "
                f"{p['criterio']} | {p['titulo_1']} | {p['titulo_2']} |"
            )
        linhas.append("")
    else:
        linhas.append("_Nenhuma duplicata detectada na base._\n")

    ARQUIVO_RELATORIO.write_text("\n".join(linhas), encoding="utf-8")
    print(f"Auditoria de duplicatas concluída: {len(pares_duplicados)} par(es) encontrado(s).")
    print(f"[LOG] Relatório salvo em: {ARQUIVO_RELATORIO}")


if __name__ == "__main__":
    main()