"""Módulo de auditoria e geração de relatório metodológico da etapa de busca.

Audita o arquivo ``dados/01_identificacao_bruta.csv`` e, quando disponível,
cruza os registros com ``dados/02_triagem_decisao.csv`` para gerar o relatório
consolidado em ``report/resumo_estrategia_busca.md``. As tabelas produzidas
fornecem os indicadores quantitativos exigidos na seção de Procedimentos
Metodológicos e no topo do fluxograma PRISMA 2020 (total bruto por base,
strings aplicadas, métricas de qualidade inicial e taxa de aproveitamento).

Exemplo de uso via linha de comando:
    $ python utilitarios/gerar_relatorio_busca.py
"""

from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd

DIRETORIO_RAIZ: Path = Path(__file__).resolve().parents[2]
ARQUIVO_BRUTA: Path = DIRETORIO_RAIZ / "dados" / "01_identificacao_bruta.csv"
ARQUIVO_TRIAGEM: Path = DIRETORIO_RAIZ / "dados" / "02_triagem_decisao.csv"
ARQUIVO_SAIDA: Path = DIRETORIO_RAIZ / "report" / "resumo_estrategia_busca.md"


def limpar_md(texto: Any) -> str:
    """Escapa caracteres especiais de Markdown para inserção segura em tabelas.

    Substitui barras verticais (``|``) por ``\\|`` e converte quebras de linha
    em espaços simples, evitando a quebra de layout em células Markdown.

    Args:
        texto: Valor bruto a ser formatado na célula da tabela.

    Returns:
        str: String sanitizada em linha única, pronta para renderização Markdown.
    """
    return str(texto).replace("|", "\\|").replace("\n", " ").strip()


def main() -> None:
    """Executa a auditoria dos dados brutos e gera o relatório Markdown PRISMA.

    Lê os registros coletados na identificação bruta, realiza o cruzamento
    opcional com o status da etapa de triagem, calcula métricas de qualidade
    (ausência de ano ou DOI/URL) e grava o arquivo final em ``ARQUIVO_SAIDA``.

    Raises:
        FileNotFoundError: Se o arquivo ``01_identificacao_bruta.csv`` não for
            encontrado no diretório esperado.
    """
    if not ARQUIVO_BRUTA.exists():
        raise FileNotFoundError(f"Arquivo não encontrado: {ARQUIVO_BRUTA}")

    df = pd.read_csv(ARQUIVO_BRUTA, dtype=str).fillna("")
    total_registros = len(df)

    # Cruza opcionalmente com 02_triagem_decisao.csv para calcular rendimento por base
    tem_triagem = False
    if ARQUIVO_TRIAGEM.exists():
        df_tri = pd.read_csv(ARQUIVO_TRIAGEM, dtype=str).fillna("")
        if {"id_ref", "status_triagem"}.issubset(df_tri.columns):
            mapa_status = dict(
                zip(
                    df_tri["id_ref"].str.strip(),
                    df_tri["status_triagem"].str.strip(),
                )
            )
            df["status_triagem"] = (
                df["id_ref"].str.strip().map(mapa_status).fillna("Pendente")
            )
            tem_triagem = True

    # 1. Consolidado por Base de Dados
    linhas_bases: list[dict[str, Any]] = []
    for base, grupo in df.groupby("base_busca", dropna=False):
        nome_base = str(base).strip() or "Não informada"
        qtd = len(grupo)
        pct = (qtd / total_registros * 100) if total_registros else 0.0
        if tem_triagem:
            aprovados = int((grupo["status_triagem"] == "Aprovado").sum())
            duplicados = int((grupo["status_triagem"] == "Duplicado").sum())
            excluidos = int((grupo["status_triagem"] == "Excluído").sum())
            pendentes = int((grupo["status_triagem"] == "Pendente").sum())
        else:
            aprovados = duplicados = excluidos = pendentes = 0

        linhas_bases.append({
            "base": nome_base,
            "qtd": qtd,
            "pct": pct,
            "aprovados": aprovados,
            "duplicados": duplicados,
            "excluidos": excluidos,
            "pendentes": pendentes,
        })

    linhas_bases.sort(key=lambda x: (-x["qtd"], x["base"]))

    # 2. Consolidado por Base + String de Busca
    linhas_strings: list[dict[str, Any]] = []
    for (base, string_b), grupo in df.groupby(
        ["base_busca", "string_busca"], dropna=False
    ):
        linhas_strings.append({
            "base": str(base).strip() or "Não informada",
            "string": str(string_b).strip() or "Não informada",
            "qtd": len(grupo),
        })
    linhas_strings.sort(key=lambda x: (x["base"], -x["qtd"]))

    # 3. Qualidade inicial dos metadados brutos
    sem_ano = (
        int(df["ano"].str.strip().isin(["", "XXXX", "N/A", "s.d."]).sum())
        if "ano" in df.columns
        else 0
    )
    sem_doi = (
        int(df["doi_ou_url"].str.strip().isin(["", "N/A"]).sum())
        if "doi_ou_url" in df.columns
        else 0
    )

    ARQUIVO_SAIDA.parent.mkdir(parents=True, exist_ok=True)
    agora = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")

    md: list[str] = [
        "# Relatório Consolidado da Estratégia de Busca (Etapa de Identificação PRISMA)",
        "",
        f"- **Data/Hora de Geração:** `{agora}`",
        "- **Fonte Analisada:** `dados/01_identificacao_bruta.csv`",
        f"- **Total de Registros Identificados:** `{total_registros}`",
        f"- **Bases de Dados Utilizadas:** `{len(linhas_bases)}`",
        f"- **Registros sem Ano na Coleta Bruta (`XXXX`):** `{sem_ano}`",
        f"- **Registros sem DOI/URL na Coleta Bruta (`N/A`):** `{sem_doi}`",
        "",
        "## 1. Distribuição de Registros por Base de Dados",
        "",
    ]

    if tem_triagem:
        md.extend([
            "| Base de Dados | Identificados | % do Total | Aprovados (`02`) | Duplicados (`02`) | Excluídos (`02`) | Pendentes (`02`) |",
            "| :--- | :---: | :---: | :---: | :---: | :---: | :---: |",
        ])
        for b in linhas_bases:
            md.append(
                f"| {limpar_md(b['base'])} | {b['qtd']} | {b['pct']:.1f}% | "
                f"{b['aprovados']} | {b['duplicados']} | {b['excluidos']} | {b['pendentes']} |"
            )
    else:
        md.extend([
            "| Base de Dados | Registros Identificados | % do Total |",
            "| :--- | :---: | :---: |",
        ])
        for b in linhas_bases:
            md.append(
                f"| {limpar_md(b['base'])} | {b['qtd']} | {b['pct']:.1f}% |"
            )

    md.extend([
        "",
        "## 2. Detalhamento das Strings de Busca por Base",
        "",
        "| Base de Dados | String de Busca Utilizada | Registros |",
        "| :--- | :--- | :---: |",
    ])

    for s in linhas_strings:
        md.append(
            f"| {limpar_md(s['base'])} | `{limpar_md(s['string'])}` | {s['qtd']} |"
        )

    md.append("")
    ARQUIVO_SAIDA.write_text("\n".join(md), encoding="utf-8")
    print(f"[RELATÓRIO DE BUSCA] Gerado com sucesso em: {ARQUIVO_SAIDA}")


if __name__ == "__main__":
    main()
