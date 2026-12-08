import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import sys
import unicodedata
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from normalizacao_campos import limpar_texto_bibliografico

# Caminhos do repositório
DIRETORIO_RAIZ = Path(__file__).resolve().parent.parent
DATAPACKAGE_PATH = DIRETORIO_RAIZ / "datapackage.json"
ARQUIVO_ENTRADA_PADRAO = DIRETORIO_RAIZ / "dados" / "01_identificacao_completa.csv"
ARQUIVO_TRIAGEM_PADRAO = DIRETORIO_RAIZ / "dados" / "02_triagem_decisao.csv"
ARQUIVO_BLACKLIST = DIRETORIO_RAIZ / "protocolo" / "blacklist_enriquecimento.json"
ARQUIVO_RELATORIO = DIRETORIO_RAIZ / "logs" / "relatorio_falsos_positivos.md"

# Limiar mínimo de compatibilidade semântica/lexical entre título e resumo
LIMIAR_COMPATIBILIDADE_PADRAO = 0.25

# Stopwords trilíngues (PT, EN, ES) para isolar termos de conteúdo
STOPWORDS_PT_ES = {
    "a", "o", "as", "os", "um", "uma", "uns", "umas", "de", "do", "da", "dos", "das",
    "em", "no", "na", "nos", "nas", "por", "pelo", "pela", "pelos", "pelas", "para",
    "com", "sem", "sob", "sobre", "entre", "ate", "apos", "desde", "que", "qual", "quais",
    "quem", "onde", "como", "quando", "porque", "se", "mas", "ou", "e", "nem", "tambem",
    "nao", "sim", "mais", "menos", "muito", "pouco", "todo", "toda", "todos", "todas",
    "outro", "outra", "outros", "outras", "mesmo", "mesma", "esse", "essa", "este", "esta",
    "isso", "isto", "aquilo", "seu", "sua", "seus", "suas", "nosso", "nossa", "ser", "estar",
    "ter", "haver", "fazer", "ir", "vir", "poder", "dever", "artigo", "estudo", "pesquisa",
    "analise", "abordagem", "perspectiva", "reflexoes", "contribuicoes", "olhar", "caso",
    "el", "la", "los", "las", "un", "una", "unos", "unas", "del", "al", "lo", "le", "les",
    "su", "sus", "mi", "mis", "tu", "tus", "nuestro", "nuestra", "y", "pero", "sino",
    "aunque", "donde", "quien", "cual", "cuyos", "segun", "sin", "tras", "durante",
    "mediante", "estudio", "analisis",
}

STOPWORDS_EN = {
    "the", "and", "of", "to", "in", "is", "you", "that", "it", "he", "was", "for", "on",
    "are", "as", "with", "his", "they", "i", "at", "be", "this", "have", "from", "or",
    "one", "had", "by", "word", "but", "not", "what", "all", "were", "we", "when", "your",
    "can", "said", "there", "use", "an", "each", "which", "she", "do", "how", "their",
    "if", "will", "up", "other", "about", "out", "many", "then", "them", "these", "so",
    "some", "her", "would", "make", "like", "him", "into", "time", "has", "look", "two",
    "more", "write", "go", "see", "number", "no", "way", "could", "people", "my", "than",
    "first", "been", "call", "who", "its", "now", "find", "long", "down", "day", "did",
    "get", "come", "made", "may", "part", "study", "analysis", "research", "paper", "article",
}

STOPWORDS = STOPWORDS_PT_ES | STOPWORDS_EN

# Padrões típicos de falsos positivos (apresentações de livros, anais completos, expedientes)
PADROES_GENERICOS = [
    r"biografia dos organizadores",
    r"e-book .* re[uú]ne um conjunto",
    r"esta colet[aâ]nea",
    r"apresenta[cç][aã]o do dossi[eê]",
    r"apresenta[cç][aã]o da revista",
    r"conhe[cç]a o vol\.",
    r"ficha catalogr[aá]fica",
    r"diretrizes para autores",
    r"expediente editorial",
    r"table of contents",
    r"editorial team",
]


def resolver_caminhos_datapackage(entrada_cli: str | None = None) -> tuple[Path, Path]:
    """Resolve caminhos de 01_identificacao_completa e 02_triagem_decisao via datapackage.json."""
    arq_entrada = ARQUIVO_ENTRADA_PADRAO
    arq_triagem = ARQUIVO_TRIAGEM_PADRAO

    if DATAPACKAGE_PATH.exists():
        try:
            dp = json.loads(DATAPACKAGE_PATH.read_text(encoding="utf-8"))
            for res in dp.get("resources", []):
                nome = res.get("name", "")
                caminho = res.get("path", "")
                if nome == "01_identificacao_completa" and caminho:
                    arq_entrada = DIRETORIO_RAIZ / caminho
                elif nome == "02_triagem_decisao" and caminho:
                    arq_triagem = DIRETORIO_RAIZ / caminho
        except Exception:
            pass

    if entrada_cli:
        p = Path(entrada_cli)
        arq_entrada = p if p.is_absolute() else DIRETORIO_RAIZ / p

    return arq_entrada, arq_triagem


def carregar_blacklist() -> dict[str, str]:
    """Carrega os IDs já bloqueados para não sugeri-los novamente."""
    if not ARQUIVO_BLACKLIST.exists():
        return {}
    try:
        with open(ARQUIVO_BLACKLIST, "r", encoding="utf-8") as f:
            dados = json.load(f)
        bloqueados = dados.get("ids_bloqueados", {})
        if isinstance(bloqueados, list):
            return {str(i): "Bloqueado manualmente" for i in bloqueados}
        return bloqueados
    except Exception:
        return {}


def carregar_mapa_triagem(arq_triagem: Path) -> dict[str, str]:
    """Mapeia id_ref -> status_triagem a partir de 02_triagem_decisao.csv."""
    if not arq_triagem.exists():
        return {}
    try:
        df_tri = pd.read_csv(arq_triagem, dtype=str).fillna("")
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


def normalizar(texto: str) -> str:
    if not texto or pd.isna(texto):
        return ""
    nfkd = unicodedata.normalize("NFKD", str(texto).lower())
    sem_acento = "".join(c for c in nfkd if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9\s]", " ", sem_acento)


def detectar_idioma_predominante(texto: str) -> str:
    """Heurística leve baseada em stopwords para distinguir PT/ES de EN."""
    tokens = normalizar(texto).split()
    if not tokens:
        return "desconhecido"
    hits_pt_es = sum(1 for t in tokens if t in STOPWORDS_PT_ES)
    hits_en = sum(1 for t in tokens if t in STOPWORDS_EN)
    if hits_en > hits_pt_es and hits_en >= 2:
        return "en"
    if hits_pt_es > hits_en and hits_pt_es >= 2:
        return "pt_es"
    return "indefinido"


def extrair_radicais(texto: str) -> set[str]:
    """Extrai tokens significativos e reduz ao radical (5 primeiros caracteres)."""
    limpo = normalizar(texto)
    radicais = set()
    for token in limpo.split():
        if len(token) < 3 or token in STOPWORDS:
            continue
        if token.isdigit():
            radicais.add(token)
        else:
            radicais.add(token[:5])
    return radicais


def avaliar_compatibilidade(
    titulo: str, resumo: str, limiar: float = LIMIAR_COMPATIBILIDADE_PADRAO
) -> tuple[float, list[str], str]:
    """
    Calcula o índice de sobreposição entre radicais do título e do resumo.
    Retorna: (score, termos_ausentes, alerta_especifico)
    """
    resumo_limpo = limpar_texto_bibliografico(resumo)
    if not resumo_limpo:
        return 1.0, [], ""

    resumo_norm = normalizar(resumo_limpo)
    for padrao in PADROES_GENERICOS:
        if re.search(padrao, resumo_norm):
            return 0.0, [], "Resumo genérico de coletânea/dossiê/e-book/expediente"

    if len(resumo_limpo) < 100:
        return 0.10, [], "Resumo excessivamente curto (< 100 caracteres)"

    radicais_titulo = extrair_radicais(titulo)
    radicais_resumo = extrair_radicais(resumo_limpo)

    if not radicais_titulo:
        return 1.0, [], ""

    encontrados = radicais_titulo.intersection(radicais_resumo)
    score = len(encontrados) / len(radicais_titulo)

    ausentes = []
    for token in normalizar(titulo).split():
        if len(token) >= 4 and token not in STOPWORDS:
            rad = token if token.isdigit() else token[:5]
            if rad not in radicais_resumo and token not in ausentes:
                ausentes.append(token)

    alerta = ""
    if score < limiar:
        idioma_tit = detectar_idioma_predominante(titulo)
        idioma_res = detectar_idioma_predominante(resumo_limpo)
        if (
            idioma_tit in {"en", "pt_es"}
            and idioma_res in {"en", "pt_es"}
            and idioma_tit != idioma_res
        ):
            alerta = "Possível obra bilíngue (título e resumo em idiomas distintos — conferir antes de bloquear)"
        else:
            alerta = "Baixa correspondência temática entre título e resumo"

    return score, ausentes, alerta


def limpar_md(texto: str, limite: int = 160) -> str:
    limpo = limpar_texto_bibliografico(texto).replace("|", "\\|").replace("\n", " ").strip()
    return (limpo[:limite] + "...") if len(limpo) > limite else limpo


def salvar_texto_atomico(conteudo: str, destino: Path) -> None:
    destino.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = destino.with_suffix(f"{destino.suffix}.tmp")
    tmp_path.write_text(conteudo, encoding="utf-8")
    os.replace(tmp_path, destino)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Audita incompatibilidades entre título e resumo recuperado (falsos positivos)."
    )
    parser.add_argument(
        "--entrada",
        type=str,
        default=None,
        help="Caminho alternativo para o CSV completo (padrão: dados/01_identificacao_completa.csv).",
    )
    parser.add_argument(
        "--limiar",
        type=float,
        default=LIMIAR_COMPATIBILIDADE_PADRAO,
        help="Limiar mínimo de sobreposição lexical entre título e resumo (padrão: 0.25).",
    )
    args = parser.parse_args()

    arq_entrada, arq_triagem = resolver_caminhos_datapackage(args.entrada)
    if not arq_entrada.exists():
        raise FileNotFoundError(f"Arquivo não encontrado: {arq_entrada}")

    df = pd.read_csv(arq_entrada, dtype=str).fillna("")
    mapa_triagem = carregar_mapa_triagem(arq_triagem)
    blacklist_atual = carregar_blacklist()
    suspeitos = []
    total_com_resumo = 0

    for _, row in df.iterrows():
        id_ref = row["id_ref"].strip()
        titulo = limpar_texto_bibliografico(row.get("titulo", ""))
        resumo = limpar_texto_bibliografico(row.get("resumo", ""))
        link = row.get("doi_ou_url", "").strip()
        status = mapa_triagem.get(id_ref) or row.get("status_triagem", "").strip() or "Pendente"

        if not resumo:
            continue

        total_com_resumo += 1
        score, ausentes, alerta = avaliar_compatibilidade(titulo, resumo, limiar=args.limiar)

        if score < args.limiar or alerta:
            suspeitos.append(
                {
                    "id_ref": id_ref,
                    "status": status,
                    "prioridade": 0 if status == "Aprovado" else 1,
                    "na_blacklist": id_ref in blacklist_atual,
                    "bilingue": "bilíngue" in alerta.lower(),
                    "score": score,
                    "alerta": alerta or "Sobreposição abaixo do limiar",
                    "titulo": limpar_md(titulo, 120),
                    "resumo_inicio": limpar_md(resumo, 180),
                    "ausentes": ", ".join(ausentes[:6]) if ausentes else "-",
                    "link": link if link else "Vazio",
                }
            )

    suspeitos.sort(key=lambda x: (x["prioridade"], x["bilingue"], x["score"], x["id_ref"]))
    novos_suspeitos = [s for s in suspeitos if not s["na_blacklist"] and not s["bilingue"]]

    agora = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")

    linhas = [
        "# Relatório de Auditoria de Falsos Positivos (Título × Resumo)",
        "",
        f"- **Data/Hora da Execução:** `{agora}`",
        f"- **Bases Auditadas:** `dados/{arq_entrada.name}` × `dados/{arq_triagem.name}`",
        f"- **Total de obras na base:** `{len(df)}`",
        f"- **Obras com resumo avaliado:** `{total_com_resumo}`",
        f"- **Limiar de compatibilidade aplicado:** `{args.limiar*100:.0f}%`",
        f"- **Registros sinalizados no total:** `{len(suspeitos)}`",
        f"- **Novos candidatos recomendados para blacklist:** `{len(novos_suspeitos)}`",
        "",
        "## 1. Registros Sinalizados (Ordenados por Criticidade)",
        "",
    ]

    if suspeitos:
        linhas.extend([
            "| ID | Status | Blacklist? | Compat. | Diagnóstico | Título Original | Início do Resumo Recuperado | Termos Ausentes | Link / DOI |",
            "| :--- | :---: | :---: | :---: | :--- | :--- | :--- | :--- | :--- |",
        ])
        for item in suspeitos:
            link_md = f"[Link]({item['link']})" if item["link"].startswith("http") else item["link"]
            flag_bl = "Sim" if item["na_blacklist"] else "**Não**"
            linhas.append(
                f"| `{item['id_ref']}` | {item['status']} | {flag_bl} | {item['score']*100:.0f}% | "
                f"{item['alerta']} | {item['titulo']} | {item['resumo_inicio']} | "
                f"{item['ausentes']} | {link_md} |"
            )
    else:
        linhas.append("_Nenhum falso positivo detectado acima do limiar configurado._")

    linhas.extend([
        "",
        "## 2. Bloco JSON Pronto para `protocolo/blacklist_enriquecimento.json`",
        "",
    ])

    if novos_suspeitos:
        linhas.extend([
            "Após revisar a tabela acima, copie apenas os IDs confirmados como falsos positivos "
            "e cole dentro da chave `\"ids_bloqueados\"` em `protocolo/blacklist_enriquecimento.json` "
            "(obras prováveis bilíngues foram omitidas automaticamente deste bloco):",
            "",
        ])
        sugestoes_json = {}
        for item in novos_suspeitos:
            justificativa = (
                f"{item['alerta']} (Compatibilidade: {item['score']*100:.0f}%). "
                f"Resumo recuperado inicia com: '{item['resumo_inicio'][:90]}...'"
            )
            sugestoes_json[item["id_ref"]] = justificativa

        linhas.extend([
            "```json",
            json.dumps(sugestoes_json, indent=2, ensure_ascii=False),
            "```",
        ])
    else:
        linhas.append("_Nenhum novo candidato crítico fora da blacklist para bloqueio imediato._")

    salvar_texto_atomico("\n".join(linhas) + "\n", ARQUIVO_RELATORIO)

    print(f"Auditoria concluída! {len(suspeitos)} sinalizados ({len(novos_suspeitos)} recomendados para blacklist).")
    print(f"[LOG] Relatório salvo em: {ARQUIVO_RELATORIO}")


if __name__ == "__main__":
    main()
