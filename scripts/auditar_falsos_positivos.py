import os
import re
import unicodedata
import pandas as pd

# Caminhos do repositório
ARQUIVO_ENTRADA = os.path.join("dados", "01_identificacao_completa.csv")
ARQUIVO_RELATORIO = os.path.join("report", "auditoria_falsos_positivos.md")

# Limiar mínimo de compatibilidade semântica/lexical entre título e resumo
LIMIAR_COMPATIBILIDADE = 0.25

# Stopwords trilíngues (PT, EN, ES) para isolar termos de conteúdo
STOPWORDS = {
    "a", "o", "as", "os", "um", "uma", "uns", "umas", "de", "do", "da", "dos", "das",
    "em", "no", "na", "nos", "nas", "por", "pelo", "pela", "pelos", "pelas", "para",
    "com", "sem", "sob", "sobre", "entre", "ate", "apos", "desde", "que", "qual", "quais",
    "quem", "onde", "como", "quando", "porque", "se", "mas", "ou", "e", "nem", "tambem",
    "nao", "sim", "mais", "menos", "muito", "pouco", "todo", "toda", "todos", "todas",
    "outro", "outra", "outros", "outras", "mesmo", "mesma", "esse", "essa", "este", "esta",
    "isso", "isto", "aquilo", "seu", "sua", "seus", "suas", "nosso", "nossa", "ser", "estar",
    "ter", "haver", "fazer", "ir", "vir", "poder", "dever", "artigo", "estudo", "pesquisa",
    "analise", "abordagem", "perspectiva", "reflexoes", "contribuicoes", "olhar", "caso",
    "the", "and", "of", "to", "in", "is", "you", "that", "it", "he", "was", "for", "on",
    "are", "as", "with", "his", "they", "i", "at", "be", "this", "have", "from", "or",
    "one", "had", "by", "word", "but", "not", "what", "all", "were", "we", "when", "your",
    "can", "said", "there", "use", "an", "each", "which", "she", "do", "how", "their",
    "if", "will", "up", "other", "about", "out", "many", "then", "them", "these", "so",
    "some", "her", "would", "make", "like", "him", "into", "time", "has", "look", "two",
    "more", "write", "go", "see", "number", "no", "way", "could", "people", "my", "than",
    "first", "been", "call", "who", "its", "now", "find", "long", "down", "day", "did",
    "get", "come", "made", "may", "part", "study", "analysis", "research", "paper", "article",
    "el", "la", "los", "las", "un", "una", "unos", "unas", "del", "al", "lo", "le", "les",
    "se", "su", "sus", "mi", "mis", "tu", "tus", "nuestro", "nuestra", "y", "o", "pero",
    "mas", "sino", "porque", "aunque", "como", "cuando", "donde", "quien", "cual", "cuyos",
    "para", "por", "segun", "sin", "sobre", "tras", "durante", "mediante", "estudio", "analisis",
}

# Padrões típicos de falsos positivos (apresentações de livros, anais completos, expedientes)
PADROES_GENERICOS = [
    r"biografia dos organizadores",
    r"e-book .* re[uú]ne um conjunto",
    r"esta colet[aâ]nea",
    r"apresenta[cç][aã]o do dossi[eê]",
    r"apresenta[cç][aã]o da revista",
    r"conhe[cç]a o vol\.",
]


def normalizar(texto: str) -> str:
    if not texto or pd.isna(texto):
        return ""
    nfkd = unicodedata.normalize("NFKD", str(texto).lower())
    sem_acento = "".join(c for c in nfkd if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9\s]", " ", sem_acento)


def extrair_radicais(texto: str) -> set[str]:
    """Extrai tokens significativos e reduz ao radical (5 primeiros caracteres) para cruzar PT/EN/ES."""
    limpo = normalizar(texto)
    radicais = set()
    for token in limpo.split():
        if len(token) < 3 or token in STOPWORDS:
            continue
        # Preserva números de leis/anos (ex: 10639, 11645) inteiros
        if token.isdigit():
            radicais.add(token)
        else:
            radicais.add(token[:5])
    return radicais


def avaliar_compatibilidade(titulo: str, resumo: str) -> tuple[float, list[str], str]:
    """
    Calcula o índice de sobreposição entre radicais do título e do resumo.
    Retorna: (score, termos_ausentes, alerta_especifico)
    """
    if not resumo or resumo.strip().upper() in {"N/A", "NAN", ""}:
        return 1.0, [], ""

    resumo_norm = normalizar(resumo)
    for padrao in PADROES_GENERICOS:
        if re.search(padrao, resumo_norm):
            return 0.0, [], "Resumo genérico de coletânea/dossiê/e-book"

    if len(resumo.strip()) < 100:
        return 0.10, [], "Resumo excessivamente curto (< 100 caracteres)"

    radicais_titulo = extrair_radicais(titulo)
    radicais_resumo = extrair_radicais(resumo)

    if not radicais_titulo:
        return 1.0, [], ""

    encontrados = radicais_titulo.intersection(radicais_resumo)
    score = len(encontrados) / len(radicais_titulo)

    # Identifica palavras originais do título cujo radical não apareceu no resumo
    ausentes = []
    for token in normalizar(titulo).split():
        if len(token) >= 4 and token not in STOPWORDS:
            rad = token if token.isdigit() else token[:5]
            if rad not in radicais_resumo and token not in ausentes:
                ausentes.append(token)

    alerta = ""
    if score < LIMIAR_COMPATIBILIDADE:
        alerta = "Baixa correspondência temática entre título e resumo"

    return score, ausentes, alerta


def limpar_md(texto: str, limite: int = 160) -> str:
    limpo = str(texto).replace("|", "\\|").replace("\n", " ").strip()
    return (limpo[:limite] + "...") if len(limpo) > limite else limpo


def main():
    if not os.path.exists(ARQUIVO_ENTRADA):
        raise FileNotFoundError(f"Arquivo não encontrado: {ARQUIVO_ENTRADA}")

    df = pd.read_csv(ARQUIVO_ENTRADA, dtype=str).fillna("")
    suspeitos = []
    total_com_resumo = 0

    for _, row in df.iterrows():
        id_ref = row["id_ref"]
        titulo = row["titulo"]
        resumo = row.get("resumo", "")
        link = row.get("doi_ou_url", "")
        status = row.get("status_triagem", "")

        if not resumo or resumo.strip().upper() == "N/A":
            continue

        total_com_resumo += 1
        score, ausentes, alerta = avaliar_compatibilidade(titulo, resumo)

        if score < LIMIAR_COMPATIBILIDADE or alerta:
            suspeitos.append(
                {
                    "id_ref": id_ref,
                    "status": status,
                    "score": score,
                    "alerta": alerta or "Sobreposição abaixo do limiar",
                    "titulo": limpar_md(titulo, 120),
                    "resumo_inicio": limpar_md(resumo, 180),
                    "ausentes": ", ".join(ausentes[:6]) if ausentes else "-",
                    "link": link if link else "Vazio",
                }
            )

    # Ordena do mais crítico (menor score) para o menos crítico
    suspeitos.sort(key=lambda x: x["score"])

    os.makedirs(os.path.dirname(ARQUIVO_RELATORIO), exist_ok=True)
    with open(ARQUIVO_RELATORIO, "w", encoding="utf-8") as f:
        f.write("# Relatório de Auditoria de Falsos Positivos (Título × Resumo)\n\n")
        f.write(
            "Auditoria automatizada executada sobre `dados/01_identificacao_completa.csv` "
            "para identificar resumos ou DOIs recuperados que possam pertencer a outra obra.\n\n"
        )
        f.write("## 1. Resumo da Auditoria\n\n")
        f.write(f"- **Total de obras na base:** {len(df)}\n")
        f.write(f"- **Obras com resumo avaliado:** {total_com_resumo}\n")
        f.write(f"- **Limiar de compatibilidade aplicado:** {LIMIAR_COMPATIBILIDADE*100:.0f}%\n")
        f.write(f"- **Registros sinalizados para revisão:** {len(suspeitos)}\n\n")

        f.write("## 2. Registros Sinalizados (Ordenados por Criticidade)\n\n")
        if suspeitos:
            f.write(
                "| ID | Status | Compat. | Diagnóstico | Título Original | Início do Resumo Recuperado | Termos Ausentes | Link / DOI |\n"
            )
            f.write("| :--- | :---: | :---: | :--- | :--- | :--- | :--- | :--- |\n")
            for item in suspeitos:
                link_md = f"[Link]({item['link']})" if item["link"].startswith("http") else item["link"]
                f.write(
                    f"| {item['id_ref']} | {item['status']} | {item['score']*100:.0f}% | "
                    f"{item['alerta']} | {item['titulo']} | {item['resumo_inicio']} | "
                    f"{item['ausentes']} | {link_md} |\n"
                )
        else:
            f.write("_Nenhum falso positivo detectado acima do limiar configurado._\n")

    print(f"Auditoria concluída! {len(suspeitos)}/{total_com_resumo} resumos sinalizados.")
    print(f"Relatório salvo em: {ARQUIVO_RELATORIO}")


if __name__ == "__main__":
    main()

