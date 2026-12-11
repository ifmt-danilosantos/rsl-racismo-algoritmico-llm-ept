"""Gera análise bibliométrica e nuvens de palavras-chave do corpus da RSL.

Este módulo processa os metadados consolidados da etapa de identificação da
Revisão Sistemática da Literatura (protocolo PRISMA) para higienizar,
normalizar e contabilizar as palavras-chave das obras recuperadas, comparando
o conjunto geral identificado com o subconjunto aprovado na triagem inicial.

As principais etapas executadas são:
    1. Separação e higienização de descritores (removendo ruídos editoriais do
       OJS/Crossref, numeração de ficha catalográfica e duplicatas internas).
    2. Normalização sem acentos para agrupamento de variantes ortográficas,
       preservando a grafia mais frequente para exibição.
    3. Geração de nuvens de tags em alta resolução (300 DPI) para o corpus
       geral e para os estudos aprovados na triagem.
    4. Exportação de relatório comparativo em Markdown com cobertura e ranking.

Entradas:
    - ``dados/01_identificacao_completa.csv``: Base consolidada contendo as
      colunas ``palavras_chave`` e ``status_triagem``.

Saídas:
    - ``figuras/fig6_nuvem_palavras_chave_geral.png``: Nuvem do corpus geral.
    - ``figuras/fig7_nuvem_palavras_chave_aprovados.png``: Nuvem dos aprovados.
    - ``report/relatorio_palavras_chave.md``: Relatório técnico em Markdown.
"""

from collections import Counter
from pathlib import Path
import re
import unicodedata

import matplotlib.pyplot as plt
import pandas as pd
from wordcloud import WordCloud

ARQUIVO_ENTRADA: Path = Path("dados") / "01_identificacao_completa.csv"
ARQUIVO_RELATORIO: Path = Path("report") / "relatorio_palavras_chave.md"
FIG_GERAL: Path = Path("figuras") / "fig6_nuvem_palavras_chave_geral.png"
FIG_APROVADOS: Path = Path("figuras") / "fig7_nuvem_palavras_chave_aprovados.png"

# Ruídos conhecidos vindos de metadados automáticos do OJS/Crossref
RUIDOS_EXATOS: frozenset[str] = frozenset(
    {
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
        (
            "south florida publishing journal of development journal of "
            "health journal of environmental and animal science"
        ),
    }
)


def normalizar_chave(termo: str) -> str:
    """Cria uma chave normalizada sem acentos e em minúsculas.

    Utilizada para agrupar variantes ortográficas e de capitalização de um
    mesmo descritor durante a contagem de frequências.

    Args:
        termo: Palavra-chave ou expressão original a ser normalizada.

    Returns:
        String em minúsculas, sem sinais diacríticos e com espaços simples.
    """
    nfkd = unicodedata.normalize("NFKD", termo.lower())
    sem_acento = "".join(c for c in nfkd if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", sem_acento).strip()


def limpar_e_separar_keywords(texto: str | None) -> list[str]:
    """Separa e higieniza as palavras-chave de um único registro.

    Divide a string por ponto e vírgula, barra espaçada ou ponto final seguido
    de letra maiúscula (preservando siglas e leis como ``10.639/03``), descarta
    ruídos editoriais e garante que cada conceito seja contado no máximo uma
    vez por obra.

    Args:
        texto: Conteúdo bruto da coluna ``palavras_chave`` de um registro.

    Returns:
        Lista ordenada de palavras-chave limpas e únicas dentro do registro.
    """
    if not texto or pd.isna(texto):
        return []

    texto_str = str(texto).strip()
    if texto_str.upper() in {"N/A", "NAN", "NONE", "-"}:
        return []

    # Divide por ';', ' / ' ou '.' antes de maiúscula, preservando '10.639/03'
    partes_brutas = re.split(r";|\s+/\s+|\.(?=\s+[A-ZÁÉÍÓÚÂÊÔÃÕÇ])", texto_str)

    termos_unicos_registro: dict[str, str] = {}
    for parte in partes_brutas:
        # Remove numeração de ficha catalográfica (ex.: "1. Educação.")
        limpo = re.sub(r"^\d+\.\s*", "", parte).strip(" .;-")
        # Descarta entradas secundárias de catalogação (ex.: "I. Título.")
        if re.match(r"^(I|II|III|IV)\.\s+", limpo):
            continue

        chave = normalizar_chave(limpo)
        if len(chave) < 2 or chave in RUIDOS_EXATOS:
            continue

        # Evita inflar contagem quando há tradução equivalente na mesma obra
        if chave not in termos_unicos_registro:
            termos_unicos_registro[chave] = limpo

    return list(termos_unicos_registro.values())


def contabilizar_frequencias(
    df_subset: pd.DataFrame,
) -> tuple[Counter[str], dict[str, str], int]:
    """Contabiliza frequências de palavras-chave e seleciona a grafia padrão.

    Agrupa os descritores pela chave normalizada e elege a variante gráfica
    mais recorrente no subconjunto para exibição nas tabelas e nuvens de tags.

    Args:
        df_subset: DataFrame contendo a coluna ``palavras_chave``.

    Returns:
        Tupla ``(contador_chaves, mapa_exibicao, registros_com_kw)`` onde:
            - ``contador_chaves`` mapeia a chave normalizada à frequência total.
            - ``mapa_exibicao`` mapeia a chave normalizada à grafia escolhida.
            - ``registros_com_kw`` indica quantos registros tinham termos válidos.
    """
    contador_chaves: Counter[str] = Counter()
    variantes_grafia: dict[str, Counter[str]] = {}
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

    mapa_exibicao: dict[str, str] = {}
    for chave, formas in variantes_grafia.items():
        melhor_forma = formas.most_common(1)[0][0]
        mapa_exibicao[chave] = melhor_forma

    return contador_chaves, mapa_exibicao, registros_com_kw


def gerar_nuvem_tags(
    contador_chaves: Counter[str],
    mapa_exibicao: dict[str, str],
    caminho_saida: str | Path,
    titulo: str,
    colormap: str = "viridis",
) -> None:
    """Gera e salva uma imagem de nuvem de palavras a partir das frequências.

    Args:
        contador_chaves: Contagem de ocorrências por chave normalizada.
        mapa_exibicao: Dicionário de tradução entre chave normalizada e rótulo.
        caminho_saida: Caminho de destino do arquivo PNG gerado.
        titulo: Título exibido no topo da figura.
        colormap: Nome do mapa de cores do Matplotlib aplicado aos termos.
    """
    arq_saida = Path(caminho_saida)
    arq_saida.parent.mkdir(parents=True, exist_ok=True)

    if not contador_chaves:
        print(f"Aviso: Sem dados suficientes para gerar {arq_saida}.")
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
    ax.set_title(
        titulo, fontsize=16, fontweight="bold", pad=16, color="#1f2937"
    )
    plt.tight_layout(pad=1.0)
    plt.savefig(arq_saida, dpi=300, bbox_inches="tight")
    plt.close(fig)
    print(f"Nuvem de tags salva em: {arq_saida}")


def gerar_relatorio_markdown(
    df: pd.DataFrame,
    freq_geral: Counter[str],
    mapa_geral: dict[str, str],
    com_kw_geral: int,
    freq_aprovados: Counter[str],
    mapa_aprovados: dict[str, str],
    com_kw_aprovados: int,
    caminho_relatorio: str | Path = ARQUIVO_RELATORIO,
) -> None:
    """Grava o relatório bibliométrico de palavras-chave em formato Markdown.

    Consolida métricas de cobertura de metadados, incorpora as figuras das
    nuvens de tags e lista os rankings completos de frequência para o corpus
    geral e para os estudos aprovados na triagem.

    Args:
        df: DataFrame completo da etapa de identificação.
        freq_geral: Frequências das palavras-chave no corpus geral.
        mapa_geral: Rótulos de exibição do corpus geral.
        com_kw_geral: Total de registros com ao menos uma palavra-chave no geral.
        freq_aprovados: Frequências das palavras-chave nos estudos aprovados.
        mapa_aprovados: Rótulos de exibição dos estudos aprovados.
        com_kw_aprovados: Total de registros aprovados com palavras-chave.
        caminho_relatorio: Caminho de saída do arquivo Markdown.
    """
    arq_relatorio = Path(caminho_relatorio)
    arq_relatorio.parent.mkdir(parents=True, exist_ok=True)

    total_geral = len(df)
    df_aprovados = df[
        df["status_triagem"].str.strip().str.lower() == "aprovado"
    ]
    total_aprovados = len(df_aprovados)

    with open(arq_relatorio, "w", encoding="utf-8") as f:
        f.write("# Análise Bibliométrica de Palavras-Chave (PRISMA)")
        f.write(
            "Relatório gerado automaticamente a partir de "
            "`dados/01_identificacao_completa.csv` pelo script "
            "`scripts/analise_palavras_chave.py`."
        )

        f.write("## 1. Cobertura de Metadados")
        f.write(
            "| Conjunto Analisado | Total de Obras | "
            "Obras com Palavras-Chave | Cobertura (%) | Termos Únicos | "
        )
        f.write("| :--- | :---: | :---: | :---: | :---: |")
        pct_geral = (com_kw_geral / total_geral * 100) if total_geral else 0
        pct_aprov = (
            (com_kw_aprovados / total_aprovados * 100) if total_aprovados else 0
        )
        f.write(
            f"| Identificação Bruta (Geral) | {total_geral} | {com_kw_geral} | "
            f"{pct_geral:.1f}% | {len(freq_geral)} |"
        )
        f.write(
            f"| Triagem Inicial (Aprovados) | {total_aprovados} | "
            f"{com_kw_aprovados} | {pct_aprov:.1f}% | {len(freq_aprovados)} | "
        )

        f.write("## 2. Nuvens de Palavras-Chave")
        f.write("### 2.1. Corpus Geral Identificado")
        f.write(
            "![Nuvem de Palavras-Chave - Geral]"
            "(../figuras/fig6_nuvem_palavras_chave_geral.png)"
        )
        f.write("### 2.2. Estudos Aprovados na Triagem Inicial")
        f.write(
            "![Nuvem de Palavras-Chave - Aprovados]"
            "(../figuras/fig7_nuvem_palavras_chave_aprovados.png)"
        )

        f.write("## 3. Ranking de Frequência — Estudos Aprovados na Triagem")
        if freq_aprovados:
            f.write(
                "| Posição | Palavra-Chave | Frequência (n) | "
                "Percentual sobre Obras c/ Keywords (%) | "
            )
            f.write("| :---: | :--- | :---: | :---: | ")
            for pos, (chave, qtd) in enumerate(
                freq_aprovados.most_common(), start=1
            ):
                termo = mapa_aprovados[chave].replace("|", "\\|")
                pct = (qtd / com_kw_aprovados * 100) if com_kw_aprovados else 0
                f.write(f"| {pos} | {termo} | {qtd} | {pct:.1f}% | ")
        else:
            f.write(
                "_Nenhuma palavra-chave encontrada para os registros aprovados._ "
            )

        f.write("## 4. Ranking Completo de Frequência — Corpus Geral")
        if freq_geral:
            f.write(
                "| Posição | Palavra-Chave | Frequência (n) | "
                "Percentual sobre Obras c/ Keywords (%) | "
            )
            f.write("| :---: | :--- | :---: | :---: | ")
            for pos, (chave, qtd) in enumerate(
                freq_geral.most_common(), start=1
            ):
                termo = mapa_geral[chave].replace("|", "\\|")
                pct = (qtd / com_kw_geral * 100) if com_kw_geral else 0
                f.write(f"| {pos} | {termo} | {qtd} | {pct:.1f}% | ")
        else:
            f.write(
                "_Nenhuma palavra-chave encontrada no conjunto geral._"
            )

    print(f"Relatório Markdown salvo em: {arq_relatorio}")


def main(caminho_entrada: str | Path = ARQUIVO_ENTRADA) -> None:
    """Orquestra a leitura do corpus, contagem de keywords e geração de saídas.

    Args:
        caminho_entrada: Caminho para o arquivo CSV consolidado da etapa de
            identificação.

    Raises:
        FileNotFoundError: Se o arquivo de entrada especificado não existir.
    """
    arq_entrada = Path(caminho_entrada)
    if not arq_entrada.exists():
        raise FileNotFoundError(
            f"Arquivo de entrada não encontrado: {arq_entrada}"
        )

    df = pd.read_csv(arq_entrada, dtype=str).fillna("")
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
