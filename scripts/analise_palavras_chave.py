from collections import Counter
import os
import re
import unicodedata
import matplotlib.pyplot as plt
import pandas as pd
from wordcloud import WordCloud

# Caminhos do repositório
ARQUIVO_ENTRADA = os.path.join("dados", "01_identificacao_completa.csv")
ARQUIVO_RELATORIO = os.path.join("report", "relatorio_palavras_chave.md")
FIG_GERAL = os.path.join("figuras", "fig6_nuvem_palavras_chave_geral.png")
FIG_APROVADOS = os.path.join(
    "figuras", "fig7_nuvem_palavras_chave_aprovados.png"
)

# Ruídos conhecidos vindos de metadados automáticos do OJS/Crossref
RUIDOS_EXATOS = {
    "",
    "-",
    "n/a",
    "nan",
    "none",
    "open access",
    "scholarly publishing",
    "open source software",
    "non-profit organizations",
    "scholarly journals",
    "free software",
    "sitio web",
    "revista isl",
    "south florida publishing journal of development journal of health journal of environmental and animal science",
}


def normalizar_chave(termo: str) -> str:
    """Cria uma chave normalizada (sem acento e minúscula) para agrupar variantes."""
    nfkd = unicodedata.normalize("NFKD", termo.lower())
    sem_acento = "".join(c for c in nfkd if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", sem_acento).strip()


def limpar_e_separar_keywords(texto: str) -> list[str]:
    """Separa e higieniza as palavras-chave de um registro, evitando duplicatas internas."""
    if not texto or pd.isna(texto):
        return []

    texto_str = str(texto).strip()
    if texto_str.upper() in {"N/A", "NAN", "NONE", "-"}:
        return []

    # Divide por ponto e vírgula, barra ou ponto final seguido de espaço (preservando siglas/leis como 10.639/03)
    partes_brutas = re.split(r";|\s+/\s+|\.(?=\s+[A-ZÁÉÍÓÚÂÊÔÃÕÇ])", texto_str)

    termos_unicos_registro = {}
    for parte in partes_brutas:
        # Remove numeração de ficha catalográfica (ex: "1. Educação. 2. Ensino.") e pontos finais
        limpo = re.sub(r"^\d+\.\s*", "", parte).strip(" .;-")
        # Remove sufixos como "I. Título." ou "II. Autor."
        if re.match(r"^(I|II|III|IV)\.\s+", limpo):
            continue

        chave = normalizar_chave(limpo)
        if len(chave) < 2 or chave in RUIDOS_EXATOS:
            continue

        # Mantém apenas uma ocorrência por registro (evita inflar contagem com traduções na mesma linha)
        if chave not in termos_unicos_registro:
            termos_unicos_registro[chave] = limpo

    return list(termos_unicos_registro.values())


def contabilizar_frequencias(
    df_subset: pd.DataFrame,
) -> tuple[Counter, dict[str, str], int]:
    """Contabiliza a frequência de cada palavra-chave e escolhe a melhor grafia de exibição."""
    contador_chaves = Counter()
    variantes_grafia: dict[str, Counter] = {}
    registros_com_kw = 0

    for _, row in df_subset.iterrows():
        termos = limpar_e_separar_keywords(row.get("palavras_chave", ""))
        if termos:
            registros_com_kw += 1
        for termo in termos:
            chave = normalizar_chave(termo)
            contador_chaves[chave] += 1
            if chave not in variantes_grafia:
                variantes_grafia[chave] = Counter()
            variantes_grafia[chave][termo] += 1

    # Escolhe a grafia mais frequente (com preferência para formas acentuadas/capitalizadas)
    mapa_exibicao = {}
    for chave, formas in variantes_grafia.items():
        melhor_forma = formas.most_common(1)[0][0]
        mapa_exibicao[chave] = melhor_forma

    return contador_chaves, mapa_exibicao, registros_com_kw


def gerar_nuvem_tags(
    contador_chaves: Counter,
    mapa_exibicao: dict[str, str],
    caminho_saida: str,
    titulo: str,
    colormap: str = "viridis",
) -> None:
    """Gera e salva uma imagem de nuvem de palavras a partir das frequências."""
    os.makedirs(os.path.dirname(caminho_saida), exist_ok=True)

    if not contador_chaves:
        print(f"Aviso: Sem dados suficientes para gerar {caminho_saida}.")
        return

    frequencias_exibicao = {
        mapa_exibicao[chave]: freq for chave, freq in contador_chaves.items()
    }

    wc = WordCloud(
        width=1600,
        height=900,
        background_color="white",
        colormap=colormap,
        max_words=100,
        prefer_horizontal=0.85,
        relative_scaling=0.5,
        random_state=42,
    ).generate_from_frequencies(frequencias_exibicao)

    fig, ax = plt.subplots(figsize=(14, 8), dpi=300)
    ax.imshow(wc, interpolation="bilinear")
    ax.axis("off")
    ax.set_title(titulo, fontsize=16, fontweight="bold", pad=16, color="#1f2937")
    plt.tight_layout(pad=1.0)
    plt.savefig(caminho_saida, dpi=300, bbox_inches="tight")
    plt.close(fig)
    print(f"Nuvem de tags salva em: {caminho_saida}")


def gerar_relatorio_markdown(
    df: pd.DataFrame,
    freq_geral: Counter,
    mapa_geral: dict[str, str],
    com_kw_geral: int,
    freq_aprovados: Counter,
    mapa_aprovados: dict[str, str],
    com_kw_aprovados: int,
) -> None:
    """Gera o relatório completo em Markdown na pasta report/."""
    os.makedirs(os.path.dirname(ARQUIVO_RELATORIO), exist_ok=True)

    total_geral = len(df)
    df_aprovados = df[
        df["status_triagem"].str.strip().str.lower() == "aprovado"
    ]
    total_aprovados = len(df_aprovados)

    with open(ARQUIVO_RELATORIO, "w", encoding="utf-8") as f:
        f.write("# Análise Bibliométrica de Palavras-Chave (PRISMA)\n\n")
        f.write(
            "Relatório gerado automaticamente a partir de "
            "`dados/01_identificacao_completa.csv` pelo script "
            "`scripts/analise_palavras_chave.py`.\n\n"
        )

        f.write("## 1. Cobertura de Metadados\n\n")
        f.write("| Conjunto Analisado | Total de Obras | Obras com Palavras-Chave | Cobertura (%) | Termos Únicos |\n")
        f.write("| :--- | :---: | :---: | :---: | :---: |\n")
        pct_geral = (com_kw_geral / total_geral * 100) if total_geral else 0
        pct_aprov = (
            (com_kw_aprovados / total_aprovados * 100) if total_aprovados else 0
        )
        f.write(
            f"| Identificação Bruta (Geral) | {total_geral} | {com_kw_geral} | "
            f"{pct_geral:.1f}% | {len(freq_geral)} |\n"
        )
        f.write(
            f"| Triagem Inicial (Aprovados) | {total_aprovados} | {com_kw_aprovados} | "
            f"{pct_aprov:.1f}% | {len(freq_aprovados)} |\n\n"
        )

        f.write("## 2. Nuvens de Palavras-Chave\n\n")
        f.write("### 2.1. Corpus Geral Identificado\n\n")
        f.write(
            "![Nuvem de Palavras-Chave - Geral](../figuras/fig6_nuvem_palavras_chave_geral.png)\n\n"
        )
        f.write("### 2.2. Estudos Aprovados na Triagem Inicial\n\n")
        f.write(
            "![Nuvem de Palavras-Chave - Aprovados](../figuras/fig7_nuvem_palavras_chave_aprovados.png)\n\n"
        )

        f.write("## 3. Ranking de Frequência — Estudos Aprovados na Triagem\n\n")
        if freq_aprovados:
            f.write("| Posição | Palavra-Chave | Frequência (n) | Percentual sobre Obras c/ Keywords (%) |\n")
            f.write("| :---: | :--- | :---: | :---: |\n")
            for pos, (chave, qtd) in enumerate(
                freq_aprovados.most_common(), start=1
            ):
                termo = mapa_aprovados[chave].replace("|", "\\|")
                pct = (qtd / com_kw_aprovados * 100) if com_kw_aprovados else 0
                f.write(f"| {pos} | {termo} | {qtd} | {pct:.1f}% |\n")
        else:
            f.write("_Nenhuma palavra-chave encontrada para os registros aprovados._\n")

        f.write("\n## 4. Ranking Completo de Frequência — Corpus Geral\n\n")
        if freq_geral:
            f.write("| Posição | Palavra-Chave | Frequência (n) | Percentual sobre Obras c/ Keywords (%) |\n")
            f.write("| :---: | :--- | :---: | :---: |\n")
            for pos, (chave, qtd) in enumerate(
                freq_geral.most_common(), start=1
            ):
                termo = mapa_geral[chave].replace("|", "\\|")
                pct = (qtd / com_kw_geral * 100) if com_kw_geral else 0
                f.write(f"| {pos} | {termo} | {qtd} | {pct:.1f}% |\n")
        else:
            f.write("_Nenhuma palavra-chave encontrada no conjunto geral._\n")

    print(f"Relatório Markdown salvo em: {ARQUIVO_RELATORIO}")


def main():
    if not os.path.exists(ARQUIVO_ENTRADA):
        raise FileNotFoundError(
            f"Arquivo de entrada não encontrado: {ARQUIVO_ENTRADA}"
        )

    df = pd.read_csv(ARQUIVO_ENTRADA, dtype=str).fillna("")
    df_aprovados = df[
        df["status_triagem"].str.strip().str.lower() == "aprovado"
    ]

    freq_geral, mapa_geral, com_kw_geral = contabilizar_frequencias(df)
    freq_aprovados, mapa_aprovados, com_kw_aprovados = contabilizar_frequencias(
        df_aprovados
    )

    gerar_nuvem_tags(
        freq_geral,
        mapa_geral,
        FIG_GERAL,
        "Nuvem de Palavras-Chave — Identificação Geral (PRISMA)",
        colormap="viridis",
    )

    gerar_nuvem_tags(
        freq_aprovados,
        mapa_aprovados,
        FIG_APROVADOS,
        "Nuvem de Palavras-Chave — Estudos Aprovados na Triagem",
        colormap="plasma",
    )

    gerar_relatorio_markdown(
        df,
        freq_geral,
        mapa_geral,
        com_kw_geral,
        freq_aprovados,
        mapa_aprovados,
        com_kw_aprovados,
    )


if __name__ == "__main__":
    main()

