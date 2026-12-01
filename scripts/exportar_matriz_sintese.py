from pathlib import Path
import pandas as pd

try:
    from docx import Document
    from docx.enum.section import WD_ORIENT
    from docx.shared import Inches, Pt
    DOCX_DISPONIVEL = True
except ImportError:
    DOCX_DISPONIVEL = False

DIRETORIO_RAIZ = Path(__file__).resolve().parent.parent
ARQUIVO_CORPUS = DIRETORIO_RAIZ / "dados" / "03_corpus_final_extracao.csv"
PASTA_SAIDA = DIRETORIO_RAIZ / "report"

MAPA_EIXOS = {
    "Eixo 1": "Eixo 1 - Racismo Algorítmico e LLMs",
    "Eixo 2": "Eixo 2 - Políticas Afirmativas e Educação Antirracista na EPT",
    "Eixo 3": "Eixo 3 - Avaliação de Materiais Didáticos e Ética de IA",
}


def escapar_markdown(texto: str) -> str:
    if not texto:
        return "-"
    return str(texto).replace("|", "\\|").replace("\n", " ").strip()


def escapar_latex(texto: str) -> str:
    if not texto:
        return "-"
    substituicoes = {
        "\\": "\\textbackslash{}",
        "&": "\\&",
        "%": "\\%",
        "$": "\\$",
        "#": "\\#",
        "_": "\\_",
        "{": "\\{",
        "}": "\\}",
        "~": "\\textasciitilde{}",
        "^": "\\textasciicircum{}",
    }
    res = str(texto).replace("\n", " ").strip()
    for char, esc in substituicoes.items():
        res = res.replace(char, esc)
    return res


def exportar_markdown(df: pd.DataFrame, caminho: Path) -> None:
    linhas = ["# Matriz de Síntese do Corpus Final (PRISMA)\n"]

    for eixo, grupo in df.groupby("eixo_principal", sort=True):
        titulo_eixo = MAPA_EIXOS.get(eixo, eixo)
        linhas.append(f"## {titulo_eixo} ($n = {len(grupo)}$)\n")
        linhas.append(
            "| ID | Referência (ABNT) | Natureza | Dim. 1: Representatividade | "
            "Dim. 2: Descolonização | Dim. 3: Vieses/Alucinações | "
            "Dim. 4: Mediação Docente | Síntese dos Achados |"
        )
        linhas.append("|---|---|---|---|---|---|---|---|")

        for _, row in grupo.iterrows():
            cols = [
                escapar_markdown(row.get("id_ref", "")),
                escapar_markdown(row.get("citacao_abnt", "")),
                escapar_markdown(row.get("natureza_estudo", "")),
                escapar_markdown(row.get("dim_1_representatividade", "")),
                escapar_markdown(row.get("dim_2_descolonizacao", "")),
                escapar_markdown(row.get("dim_3_vieses_alucinacoes", "")),
                escapar_markdown(row.get("dim_4_mediacao_docente", "")),
                escapar_markdown(row.get("sintese_achados", "")),
            ]
            linhas.append("| " + " | ".join(cols) + " |")
        linhas.append("")

    caminho.write_text("\n".join(linhas), encoding="utf-8")
    print(f"  -> Markdown gerado: {caminho.relative_to(DIRETORIO_RAIZ)}")


def exportar_latex(df: pd.DataFrame, caminho: Path) -> None:
    linhas = [
        "% Requer no preâmbulo LaTeX: \\usepackage{longtable, booktabs, array}",
        "% Recomenda-se usar em página paisagem (\\usepackage{pdflscape})",
        "",
    ]

    for eixo, grupo in df.groupby("eixo_principal", sort=True):
        titulo_eixo = escapar_latex(MAPA_EIXOS.get(eixo, eixo))
        linhas.append(f"\\subsection*{{{titulo_eixo} ($n = {len(grupo)}$)}}")
        linhas.append(
            "\\begin{longtable}{p{1.2cm} p{3.5cm} p{1.8cm} p{2.8cm} p{2.8cm} p{2.8cm} p{2.8cm} p{4.0cm}}"
        )
        linhas.append("\\toprule")
        linhas.append(
            "\\textbf{ID} & \\textbf{Referência} & \\textbf{Natureza} & "
            "\\textbf{Dim. 1: Repres.} & \\textbf{Dim. 2: Descol.} & "
            "\\textbf{Dim. 3: Vieses} & \\textbf{Dim. 4: Mediação} & "
            "\\textbf{Síntese dos Achados} \\\\"
        )
        linhas.append("\\midrule")
        linhas.append("\\endhead")

        for _, row in grupo.iterrows():
            cols = [
                escapar_latex(row.get("id_ref", "")),
                escapar_latex(row.get("citacao_abnt", "")),
                escapar_latex(row.get("natureza_estudo", "")),
                escapar_latex(row.get("dim_1_representatividade", "")),
                escapar_latex(row.get("dim_2_descolonizacao", "")),
                escapar_latex(row.get("dim_3_vieses_alucinacoes", "")),
                escapar_latex(row.get("dim_4_mediacao_docente", "")),
                escapar_latex(row.get("sintese_achados", "")),
            ]
            linhas.append(" & ".join(cols) + " \\\\")
            linhas.append("\\midrule")

        linhas.append("\\bottomrule")
        linhas.append("\\end{longtable}\n")

    caminho.write_text("\n".join(linhas), encoding="utf-8")
    print(f"  -> LaTeX gerado: {caminho.relative_to(DIRETORIO_RAIZ)}")


def exportar_docx(df: pd.DataFrame, caminho: Path) -> None:
    if not DOCX_DISPONIVEL:
        print("  -> [AVISO] Biblioteca 'python-docx' não instalada. Pulando geração de .docx.")
        print("     Para habilitar, execute: pip install python-docx")
        return

    doc = Document()

    # Configura página em modo paisagem (Landscape) para comportar as 8 colunas
    secao = doc.sections[0]
    secao.orientation = WD_ORIENT.LANDSCAPE
    nova_largura, nova_altura = secao.page_height, secao.page_width
    secao.page_width = nova_largura
    secao.page_height = nova_altura
    secao.left_margin = Inches(0.5)
    secao.right_margin = Inches(0.5)
    secao.top_margin = Inches(0.6)
    secao.bottom_margin = Inches(0.6)

    doc.add_heading("Matriz de Síntese Analítica do Corpus Final (PRISMA)", level=1)

    cabecalhos = [
        "ID",
        "Referência (ABNT)",
        "Natureza",
        "Dim. 1: Representatividade",
        "Dim. 2: Descolonização",
        "Dim. 3: Vieses/Alucinações",
        "Dim. 4: Mediação Docente",
        "Síntese dos Achados",
    ]
    chaves = [
        "id_ref",
        "citacao_abnt",
        "natureza_estudo",
        "dim_1_representatividade",
        "dim_2_descolonizacao",
        "dim_3_vieses_alucinacoes",
        "dim_4_mediacao_docente",
        "sintese_achados",
    ]

    for eixo, grupo in df.groupby("eixo_principal", sort=True):
        titulo_eixo = MAPA_EIXOS.get(eixo, eixo)
        doc.add_heading(f"{titulo_eixo} (n = {len(grupo)})", level=2)

        tabela = doc.add_table(rows=1, cols=len(cabecalhos))
        tabela.style = "Table Grid"

        # Preenche cabeçalho
        celulas_cab = tabela.rows[0].cells
        for i, titulo in enumerate(cabecalhos):
            celulas_cab[i].text = titulo
            for paragrafo in celulas_cab[i].paragraphs:
                for run in paragrafo.runs:
                    run.bold = True
                    run.font.size = Pt(8.5)

        # Preenche linhas de dados
        for _, row in grupo.iterrows():
            celulas = tabela.add_row().cells
            for i, chave in enumerate(chaves):
                valor = str(row.get(chave, "")).strip() or "-"
                celulas[i].text = valor
                for paragrafo in celulas[i].paragraphs:
                    for run in paragrafo.runs:
                        run.font.size = Pt(8)

        doc.add_paragraph("")

    doc.save(caminho)
    print(f"  -> Word (.docx) gerado: {caminho.relative_to(DIRETORIO_RAIZ)}")


def main():
    if not ARQUIVO_CORPUS.exists():
        print(f"[ERRO] Arquivo não encontrado: {ARQUIVO_CORPUS}")
        return

    PASTA_SAIDA.mkdir(parents=True, exist_ok=True)
    print(f"Lendo corpus final de: {ARQUIVO_CORPUS.name}...\n")

    df = pd.read_csv(ARQUIVO_CORPUS, encoding="utf-8", dtype=str).fillna("")
    if df.empty:
        print("[AVISO] O arquivo CSV está vazio. Nenhum relatório gerado.")
        return

    exportar_markdown(df, PASTA_SAIDA / "matriz_sintese.md")
    exportar_latex(df, PASTA_SAIDA / "matriz_sintese.tex")
    exportar_docx(df, PASTA_SAIDA / "matriz_sintese.docx")

    print("\n=== Exportação concluída com sucesso! ===")


if __name__ == "__main__":
    main()

