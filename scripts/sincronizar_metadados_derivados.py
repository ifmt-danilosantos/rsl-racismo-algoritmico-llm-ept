"""Sincroniza metadados bibliográficos e chaves relacionais (famílias 00–04).

Este módulo propaga alterações cadastrais e de critérios da tabela mestre de
identificação e da tabela de domínio de critérios para as tabelas derivadas da
Revisão Sistemática da Literatura (protocolo PRISMA), assegurando integridade
referencial e rastreabilidade via relatório de auditoria em Markdown.

As operações executadas durante a sincronização incluem:
    1. Inicialização de novos registros presentes em
       ``01_identificacao_completa.csv`` na tabela ``02_triagem_decisao.csv``
       com status ``"Pendente"``.
    2. Tratamento de registros órfãos em ``02_triagem_decisao.csv``: exclui
       automaticamente registros pendentes ou, quando acionada a flag
       ``--remover-avaliados``, remove em cascata também os já avaliados.
    3. Atualização dos títulos em ``02_triagem_decisao.csv`` a partir da base
       mestre e sincronização dos rótulos de ``motivo_triagem`` conforme
       ``00_criterios_inclusao_exclusao.csv``.
    4. Propagação de metadados bibliográficos (título, autores, ano, veículo,
       DOI/URL, resumo e palavras-chave) para
       ``03_elegibilidade_eixos_tematicos.csv`` e
       ``04_corpus_final_extracao.csv``.
    5. Emissão de relatório detalhado das alterações em
       ``logs/relatorio_sincronizacao.md``.

Entradas:
    - ``dados/00_criterios_inclusao_exclusao.csv`` (opcional): Catálogo de
      critérios de inclusão e exclusão.
    - ``dados/01_identificacao_completa.csv``: Base mestre consolidada.
    - ``dados/02_triagem_decisao.csv`` (opcional): Tabela de decisões de
      triagem.
    - ``dados/03_elegibilidade_eixos_tematicos.csv`` (opcional): Tabela de
      elegibilidade temática.
    - ``dados/04_corpus_final_extracao.csv`` (opcional): Corpus final extraído.

Saídas:
    - Arquivos CSV derivados atualizados em ``dados/``.
    - ``logs/relatorio_sincronizacao.md``: Histórico auditável das
      atualizações propagadas e alertas de registros órfãos protegidos.
"""

import argparse
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

DIRETORIO_RAIZ: Path = Path(__file__).resolve().parent.parent
ARQUIVO_CRITERIOS: Path = (
    DIRETORIO_RAIZ / "dados" / "00_criterios_inclusao_exclusao.csv"
)
ARQUIVO_MESTRE: Path = (
    DIRETORIO_RAIZ / "dados" / "01_identificacao_completa.csv"
)
ARQUIVO_TRIAGEM: Path = DIRETORIO_RAIZ / "dados" / "02_triagem_decisao.csv"
ARQUIVOS_DERIVADOS: tuple[Path, ...] = (
    DIRETORIO_RAIZ / "dados" / "03_elegibilidade_eixos_tematicos.csv",
    DIRETORIO_RAIZ / "dados" / "04_corpus_final_extracao.csv",
)
ARQUIVO_RELATORIO: Path = DIRETORIO_RAIZ / "logs" / "relatorio_sincronizacao.md"

COLUNAS_BIBLIOGRAFICAS: tuple[str, ...] = (
    "titulo",
    "autores",
    "ano",
    "veiculo_publicacao",
    "doi_ou_url",
    "resumo",
    "palavras_chave",
)

VALORES_VAZIOS: frozenset[str] = frozenset(
    {"", "N/A", "NA", "NAN", "NONE", "XXXX", "S.D.", "S/D"}
)


def eh_valor_valido(valor: object) -> bool:
    """Verifica se uma célula contém metadado útil e não uma sentinela vazia.

    Args:
        valor: Conteúdo da célula a ser avaliado.

    Returns:
        ``True`` caso o valor normalizado não pertença a ``VALORES_VAZIOS``;
        ``False`` caso contrário.
    """
    return str(valor).strip().upper() not in VALORES_VAZIOS


def limpar_md(texto: object, limite: int = 75) -> str:
    """Higieniza e trunca texto para exibição segura em células Markdown.

    Escapa barras verticais (``|``), substitui quebras de linha por espaços e
    limita o comprimento máximo da string para preservar a legibilidade das
    tabelas do relatório.

    Args:
        texto: Conteúdo textual a ser formatado.
        limite: Quantidade máxima de caracteres antes do truncamento com
            reticências.

    Returns:
        String escapada e eventualmente truncada em ``limite`` caracteres.
    """
    limpo = str(texto).replace("|", "\\|").replace("", " ").strip()
    return (limpo[:limite] + "...") if len(limpo) > limite else limpo


def main() -> None:
    """Executa a sincronização entre as tabelas 00–04 e gera o log final.

    Processa argumentos de linha de comando (``--remover-avaliados``),
    sincroniza inclusões, exclusões e títulos em ``02_triagem_decisao.csv``,
    propaga metadados bibliográficos para ``03_elegibilidade_eixos_tematicos.csv``
    e ``04_corpus_final_extracao.csv`` e grava o relatório em Markdown.

    Raises:
        FileNotFoundError: Caso o arquivo mestre
            ``01_identificacao_completa.csv`` não exista em ``dados/``.
    """
    parser = argparse.ArgumentParser(
        description="Sincroniza metadados e chaves estrangeiras (00–04)."
    )
    parser.add_argument(
        "--remover-avaliados",
        action="store_true",
        help=(
            "Remove de 02, 03 e 04 registros órfãos que já tenham status "
            "diferente de 'Pendente'."
        ),
    )
    args = parser.parse_args()

    if not ARQUIVO_MESTRE.exists():
        raise FileNotFoundError(
            f"Arquivo mestre não encontrado: {ARQUIVO_MESTRE}"
        )

    df_mestre = pd.read_csv(ARQUIVO_MESTRE, dtype=str).fillna("")
    indice_mestre = df_mestre.set_index("id_ref").to_dict(orient="index")

    mapa_criterios: dict[str, str] = {}
    if ARQUIVO_CRITERIOS.exists():
        df_crit = pd.read_csv(ARQUIVO_CRITERIOS, dtype=str).fillna("")
        mapa_criterios = dict(
            zip(
                df_crit["codigo_criterio"].str.strip(),
                df_crit["rotulo"].str.strip(),
            )
        )

    alteracoes_totais: list[dict[str, str]] = []
    resumo_arquivos: list[tuple[str, int, int, str]] = []

    # 1. Sincronizar e inicializar novos registros em 02_triagem_decisao.csv
    if ARQUIVO_TRIAGEM.exists():
        df_02 = pd.read_csv(ARQUIVO_TRIAGEM, dtype=str).fillna("")
    else:
        df_02 = pd.DataFrame(
            columns=[
                "id_ref",
                "titulo",
                "status_triagem",
                "codigo_criterio",
                "motivo_triagem",
                "observacao",
            ]
        )

    ids_02_existentes = (
        set(df_02["id_ref"].str.strip()) if not df_02.empty else set()
    )
    novas_linhas_02: list[dict[str, str]] = []
    alt_02 = 0

    for _, row_m in df_mestre.iterrows():
        id_ref = row_m["id_ref"].strip()
        if id_ref not in ids_02_existentes:
            novas_linhas_02.append(
                {
                    "id_ref": id_ref,
                    "titulo": row_m.get("titulo", "").strip(),
                    "status_triagem": "Pendente",
                    "codigo_criterio": "N/A",
                    "motivo_triagem": "N/A",
                    "observacao": "",
                }
            )
            alt_02 += 1
            alteracoes_totais.append(
                {
                    "arquivo": ARQUIVO_TRIAGEM.name,
                    "id_ref": id_ref,
                    "campo": "novo_registro",
                    "antes": "*(ausente)*",
                    "depois": "Pendente",
                }
            )

    if novas_linhas_02:
        df_02 = pd.concat(
            [df_02, pd.DataFrame(novas_linhas_02)], ignore_index=True
        )

    # Remove IDs órfãos que não existem mais na base mestre (com proteção para já avaliados)
    ids_mestre = set(indice_mestre.keys())
    orfaos_02 = df_02[~df_02["id_ref"].str.strip().isin(ids_mestre)].copy()
    ids_removidos: list[str] = []
    orfaos_protegidos: list[tuple[str, str]] = []

    for _, row_o in orfaos_02.iterrows():
        id_o = row_o["id_ref"].strip()
        st_o = str(row_o.get("status_triagem", "")).strip()
        if st_o in {"", "Pendente"} or args.remover_avaliados:
            ids_removidos.append(id_o)
            alt_02 += 1
            alteracoes_totais.append(
                {
                    "arquivo": ARQUIVO_TRIAGEM.name,
                    "id_ref": id_o,
                    "campo": "registro_orfao",
                    "antes": st_o or "Pendente",
                    "depois": "*(removido)*",
                }
            )
        else:
            orfaos_protegidos.append((id_o, st_o))

    if ids_removidos:
        df_02 = df_02[~df_02["id_ref"].str.strip().isin(ids_removidos)].copy()

    # Atualiza título e rótulo do critério na 02 a partir da 01 e da 00
    for idx, row in df_02.iterrows():
        id_ref = row["id_ref"].strip()
        if id_ref in indice_mestre:
            tit_m = str(indice_mestre[id_ref].get("titulo", "")).strip()
            if eh_valor_valido(tit_m) and tit_m != str(
                row.get("titulo", "")
            ).strip():
                df_02.at[idx, "titulo"] = tit_m
                alt_02 += 1

        cod = str(row.get("codigo_criterio", "")).strip()
        if (
            cod in mapa_criterios
            and mapa_criterios[cod] != str(row.get("motivo_triagem", "")).strip()
        ):
            df_02.at[idx, "motivo_triagem"] = mapa_criterios[cod]
            alt_02 += 1

    if alt_02 > 0 or not ARQUIVO_TRIAGEM.exists():
        df_02.to_csv(ARQUIVO_TRIAGEM, index=False, encoding="utf-8")
    resumo_arquivos.append(
        (ARQUIVO_TRIAGEM.name, len(df_02), alt_02, "Sincronizado")
    )

    # 2. Propagar metadados bibliográficos para 03_elegibilidade e 04_corpus_final
    for caminho_csv in ARQUIVOS_DERIVADOS:
        if not caminho_csv.exists():
            resumo_arquivos.append(
                (caminho_csv.name, 0, 0, "Arquivo não encontrado")
            )
            continue

        df_dest = pd.read_csv(caminho_csv, dtype=str).fillna("")
        if "id_ref" not in df_dest.columns:
            resumo_arquivos.append(
                (caminho_csv.name, len(df_dest), 0, "Sem coluna id_ref")
            )
            continue

        colunas_alvo = [
            c for c in COLUNAS_BIBLIOGRAFICAS if c in df_dest.columns
        ]
        celulas_atualizadas = 0

        if ids_removidos:
            mask_orfaos_dest = (
                df_dest["id_ref"].str.strip().isin(ids_removidos)
            )
            for id_rem in df_dest.loc[mask_orfaos_dest, "id_ref"].str.strip():
                celulas_atualizadas += 1
                alteracoes_totais.append(
                    {
                        "arquivo": caminho_csv.name,
                        "id_ref": id_rem,
                        "campo": "registro_orfao",
                        "antes": "*(presente)*",
                        "depois": "*(removido em cascata)*",
                    }
                )
            df_dest = df_dest[~mask_orfaos_dest].copy()

        for idx, row in df_dest.iterrows():
            id_ref = row["id_ref"].strip()
            if id_ref not in indice_mestre:
                continue

            ref_mestre = indice_mestre[id_ref]

            for col in colunas_alvo:
                val_novo = str(ref_mestre.get(col, "")).strip()
                val_atual = str(row.get(col, "")).strip()

                if not eh_valor_valido(val_novo):
                    continue

                deve_atualizar = False
                if not eh_valor_valido(val_atual):
                    deve_atualizar = True
                elif (
                    col in {"ano", "doi_ou_url", "veiculo_publicacao"}
                    and val_novo != val_atual
                ):
                    deve_atualizar = True

                if deve_atualizar:
                    df_dest.at[idx, col] = val_novo
                    celulas_atualizadas += 1
                    alteracoes_totais.append(
                        {
                            "arquivo": caminho_csv.name,
                            "id_ref": id_ref,
                            "campo": col,
                            "antes": (
                                limpar_md(val_atual)
                                if val_atual
                                else "*(vazio)*"
                            ),
                            "depois": limpar_md(val_novo),
                        }
                    )

        if celulas_atualizadas > 0:
            df_dest.to_csv(caminho_csv, index=False, encoding="utf-8")

        resumo_arquivos.append(
            (caminho_csv.name, len(df_dest), celulas_atualizadas, "Sincronizado")
        )

    ARQUIVO_RELATORIO.parent.mkdir(parents=True, exist_ok=True)
    agora = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")

    linhas = [
        "# Relatório de Sincronização de Metadados e Triagem (00–04)",
        "",
        f"- **Data/Hora da Execução:** `{agora}`",
        "- **Fonte Mestre:** `dados/01_identificacao_completa.csv` e `dados/00_criterios_inclusao_exclusao.csv`",
        f"- **Total de Atualizações Propagadas:** `{len(alteracoes_totais)}`",
        "",
        "## 1. Resumo por Tabela Derivada",
        "",
        "| Arquivo Derivado | Registros | Atualizações | Status |",
        "| :--- | :---: | :---: | :---: |",
    ]

    for nome, qtd_reg, qtd_alt, status in resumo_arquivos:
        linhas.append(f"| `{nome}` | {qtd_reg} | {qtd_alt} | {status} |")

    linhas.extend(
        [
            "",
            "## 2. Histórico de Atualizações Propagadas",
            "",
        ]
    )

    if alteracoes_totais:
        linhas.extend(
            [
                "| Arquivo | ID | Campo | Valor Anterior | Novo Valor |",
                "| :--- | :--- | :--- | :--- | :--- |",
            ]
        )
        for item in alteracoes_totais:
            linhas.append(
                f"| `{item['arquivo']}` | `{item['id_ref']}` | `{item['campo']}` | "
                f"{item['antes']} | {item['depois']} |"
            )
        linhas.append("")
    else:
        linhas.append(
            "_Todos os metadados e registros de triagem já estavam sincronizados._"
        )

    if orfaos_protegidos:
        linhas.extend(
            [
                "## ⚠️ Órfãos Protegidos (Já Avaliados na Triagem)",
                "",
                "Os IDs abaixo não existem mais em `01_identificacao_completa.csv`, mas foram mantidos por já possuírem decisão humana em `02_triagem_decisao.csv`. Execute com `--remover-avaliados` para removê-los em cascata:",
                "",
                "| ID | Status Atual em `02` |",
                "| :--- | :---: |",
            ]
        )
        for id_p, st_p in orfaos_protegidos:
            linhas.append(f"| `{id_p}` | {st_p} |")
        linhas.append("")

    ARQUIVO_RELATORIO.write_text("".join(linhas), encoding="utf-8")
    print(
        f"Sincronização concluída: {len(alteracoes_totais)} atualização(ões) propagada(s)."
    )
    print(f"[LOG] Relatório salvo em: {ARQUIVO_RELATORIO}")
    if orfaos_protegidos:
        print(
            f"[AVISO] {len(orfaos_protegidos)} ID(s) órfão(s) já avaliado(s) foram preservados por segurança. "
            "Use '--remover-avaliados' se desejar excluí-los."
        )


if __name__ == "__main__":
    main()
