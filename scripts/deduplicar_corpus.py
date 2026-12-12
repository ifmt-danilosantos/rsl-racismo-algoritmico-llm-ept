"""Audita duplicatas remanescentes no corpus enriquecido da RSL (PRISMA).

Este módulo realiza a verificação pós-enriquecimento de duplicidade sobre os
registros consolidados da etapa de identificação da Revisão Sistemática da
Literatura, cruzando identificadores persistentes, endereços canônicos e
similaridade textual de títulos.

As três camadas de detecção aplicadas em sequência são:
    1. Correspondência exata por DOI normalizado.
    2. Correspondência exata por URL canônica (excluindo domínios raiz).
    3. Similaridade lexical de título (``SequenceMatcher``) com salvaguardas
       para obras seriadas (ex.: 'Parte I' vs. 'Parte II'), janela temporal
       máxima de 1 ano e interseção de sobrenomes de autoria.

Entradas:
    - ``dados/01_identificacao_completa.csv`` (ou caminho via ``--entrada``)
    - ``dados/02_triagem_decisao.csv``

Saídas:
    - ``logs/relatorio_duplicatas.md``: Relatório técnico destacando conflitos
      críticos (pares em que ambos os registros constam como ``Aprovado``) e
      demais pares sinalizados na base.
"""

import argparse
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

# Caminhos do repositório
DIRETORIO_RAIZ: Path = Path(__file__).resolve().parent.parent
DATAPACKAGE_PATH: Path = DIRETORIO_RAIZ / "datapackage.json"
ARQUIVO_ENTRADA_PADRAO: Path = (
    DIRETORIO_RAIZ / "dados" / "01_identificacao_completa.csv"
)
ARQUIVO_TRIAGEM_PADRAO: Path = (
    DIRETORIO_RAIZ / "dados" / "02_triagem_decisao.csv"
)
ARQUIVO_RELATORIO: Path = (
    DIRETORIO_RAIZ / "logs" / "relatorio_duplicatas.md"
)

LIMIAR_SIMILARIDADE_TITULO_PADRAO: float = 0.88


def resolver_caminhos_datapackage(
    entrada_cli: str | None = None,
) -> tuple[Path, Path]:
    """Resolve caminhos dos CSVs de identificação completa e triagem.

    Consulta ``datapackage.json`` para localizar dinamicamente os recursos
    ``01_identificacao_completa`` e ``02_triagem_decisao``, aplicando os
    caminhos padrão como fallback e respeitando eventuais sobrescritas via CLI.

    Args:
        entrada_cli: Caminho opcional informado na linha de comando para
            substituir o CSV de identificação completa.

    Returns:
        Tupla ``(arq_entrada, arq_triagem)`` com os objetos ``Path`` resolvidos.
    """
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


def carregar_mapa_triagem(arq_triagem: Path) -> dict[str, dict[str, str]]:
    """Mapeia ``id_ref`` para decisão de triagem e motivo de exclusão.

    Args:
        arq_triagem: Caminho para o arquivo ``02_triagem_decisao.csv``.

    Returns:
        Dicionário mapeando cada ``id_ref`` a um sub-dicionário contendo
        ``status_triagem`` e ``motivo_exclusao``.
    """
    if not arq_triagem.exists():
        return {}
    try:
        df_tri = pd.read_csv(arq_triagem, dtype=str).fillna("")
        if "id_ref" in df_tri.columns and "status_triagem" in df_tri.columns:
            mapa: dict[str, dict[str, str]] = {}
            for _, row in df_tri.iterrows():
                id_ref = row["id_ref"].strip()
                if id_ref:
                    mapa[id_ref] = {
                        "status_triagem": row["status_triagem"].strip(),
                        "motivo_exclusao": row.get(
                            "motivo_exclusao", ""
                        ).strip(),
                    }
            return mapa
    except Exception:
        pass
    return {}


def normalizar_texto(texto: str | None) -> str:
    """Normaliza texto para comparação lexical sem acentos ou pontuação.

    Args:
        texto: Texto bruto a ser higienizado.

    Returns:
        String em minúsculas contendo apenas letras ASCII, dígitos e espaços.
    """
    if not texto or pd.isna(texto):
        return ""
    nfkd = unicodedata.normalize("NFKD", str(texto).lower())
    sem_acento = "".join(c for c in nfkd if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9\s]", " ", sem_acento).strip()


def extrair_marcadores_seriados(titulo: str) -> set[str]:
    """Detecta indicadores de partes, volumes, edições ou anos no título.

    Utilizado como salvaguarda para impedir que obras seriadas distintas
    (ex.: 'Parte I' e 'Parte II') sejam sinalizadas como duplicatas.

    Args:
        titulo: Título da referência bibliográfica.

    Returns:
        Conjunto de marcadores seriais normalizados extraídos do título.
    """
    t = normalizar_texto(titulo)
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
        autores_str: String contendo um ou mais autores da obra.

    Returns:
        Conjunto de sobrenomes normalizados com ao menos 3 caracteres.
    """
    if not autores_str or pd.isna(autores_str):
        return set()
    sobrenomes: set[str] = set()
    lista = re.split(r";| and ", str(autores_str), flags=re.IGNORECASE)
    for autor in lista:
        autor = autor.strip()
        if not autor:
            continue
        if "," in autor:
            sobrenome = autor.split(",")[0].strip()
        else:
            partes = autor.split()
            sobrenome = partes[-1] if partes else ""
        norm = normalizar_texto(sobrenome)
        if len(norm) >= 3:
            sobrenomes.add(norm)
    return sobrenomes


def normalizar_url(valor: str | None) -> str:
    """Converte uma URL HTTP(S) em forma canônica comparável.

    Remove esquema (``http://`` ou ``https://``), prefixo ``www.`` e barra
    final, descartando domínios raiz sem caminho específico para evitar falsos
    agrupamentos de portais institucionais.

    Args:
        valor: Endereço URL ou identificador bruto.

    Returns:
        URL canônica normalizada ou string vazia se inválida/genérica.
    """
    if not valor or pd.isna(valor):
        return ""
    u = str(valor).strip().lower()
    if not u.startswith("http"):
        return ""
    u = re.sub(r"^https?://(www\.)?", "", u).rstrip("/")
    # Ignora URLs raiz sem caminho específico (evita agrupar links genéricos)
    if "/" not in u:
        return ""
    return u


def similaridade(t1: str, t2: str) -> float:
    """Calcula a razão de similaridade lexical entre dois títulos normalizados.

    Args:
        t1: Primeiro título para comparação.
        t2: Segundo título para comparação.

    Returns:
        Índice entre ``0.0`` e ``1.0`` (retorna ``0.0`` se algum título
        normalizado tiver menos de 12 caracteres).
    """
    s1 = re.sub(r"\s+", " ", normalizar_texto(t1))
    s2 = re.sub(r"\s+", " ", normalizar_texto(t2))
    if len(s1) < 12 or len(s2) < 12:
        return 0.0
    return SequenceMatcher(None, s1, s2).ratio()


def limpar_md(texto: str, limite: int = 90) -> str:
    """Sanitiza e trunca texto para exibição segura em células Markdown.

    Args:
        texto: Conteúdo textual bruto.
        limite: Número máximo de caracteres antes de acrescentar reticências.

    Returns:
        Texto higienizado, sem quebras de linha e com pipes escapados.
    """
    limpo = (
        limpar_texto_bibliografico(texto)
        .replace("|", "\\|")
        .replace("", " ")
        .strip()
    )
    return (limpo[:limite] + "...") if len(limpo) > limite else limpo


def salvar_texto_atomico(conteudo: str, destino: Path) -> None:
    """Grava arquivo de texto de forma atômica via arquivo temporário.

    Args:
        conteudo: Conteúdo textual completo a ser escrito em UTF-8.
        destino: Caminho final do arquivo de saída.
    """
    destino.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = destino.with_suffix(f"{destino.suffix}.tmp")
    tmp_path.write_text(conteudo, encoding="utf-8")
    os.replace(tmp_path, destino)


def main() -> None:
    """Executa a auditoria de duplicatas via CLI e grava o relatório."""
    parser = argparse.ArgumentParser(
        description=(
            "Audita duplicatas remanescentes no corpus enriquecido "
            "(Protocolo PRISMA)."
        )
    )
    parser.add_argument(
        "--entrada",
        type=str,
        default=None,
        help=(
            "Caminho alternativo para o CSV completo "
            "(padrão: dados/01_identificacao_completa.csv)."
        ),
    )
    parser.add_argument(
        "--limiar",
        type=float,
        default=LIMIAR_SIMILARIDADE_TITULO_PADRAO,
        help=(
            "Limiar mínimo de similaridade lexical de título (padrão: 0.88)."
        ),
    )
    args = parser.parse_args()

    arq_entrada, arq_triagem = resolver_caminhos_datapackage(args.entrada)
    if not arq_entrada.exists():
        raise FileNotFoundError(f"Arquivo não encontrado: {arq_entrada}")

    df = pd.read_csv(arq_entrada, dtype=str).fillna("")
    mapa_triagem = carregar_mapa_triagem(arq_triagem)

    registros = df.to_dict(orient="records")
    for reg in registros:
        id_ref = reg["id_ref"].strip()
        reg["id_ref"] = id_ref
        info_tri = mapa_triagem.get(id_ref, {})
        reg["status_triagem"] = (
            info_tri.get("status_triagem")
            or reg.get("status_triagem", "").strip()
            or "Pendente"
        )
        reg["motivo_exclusao"] = info_tri.get("motivo_exclusao", "")

    total = len(registros)
    pares_duplicados: list[dict[str, object]] = []
    pares_vistos: set[tuple[str, ...]] = set()

    # Índices rápidos para DOI e URL
    mapa_doi: dict[str, list[dict[str, object]]] = {}
    mapa_url: dict[str, list[dict[str, object]]] = {}

    for reg in registros:
        doi = extrair_doi_puro(str(reg.get("doi_ou_url", "")))
        url = normalizar_url(str(reg.get("doi_ou_url", "")))
        if doi:
            mapa_doi.setdefault(doi, []).append(reg)
        if url:
            mapa_url.setdefault(url, []).append(reg)

    # 1. Duplicatas por DOI idêntico
    for doi, grupo in mapa_doi.items():
        if len(grupo) > 1:
            base = grupo[0]
            for dup in grupo[1:]:
                chave = tuple(
                    sorted([str(base["id_ref"]), str(dup["id_ref"])])
                )
                if chave not in pares_vistos:
                    pares_vistos.add(chave)
                    pares_duplicados.append(
                        {
                            "id_principal": base["id_ref"],
                            "status_principal": base["status_triagem"],
                            "id_duplicado": dup["id_ref"],
                            "status_duplicado": dup["status_triagem"],
                            "criterio": f"DOI idêntico (`{doi}`)",
                            "score": 1.0,
                            "titulo_1": limpar_md(str(base.get("titulo", ""))),
                            "titulo_2": limpar_md(str(dup.get("titulo", ""))),
                        }
                    )

    # 2. Duplicatas por URL canônica idêntica
    for url, grupo in mapa_url.items():
        if len(grupo) > 1:
            base = grupo[0]
            for dup in grupo[1:]:
                chave = tuple(
                    sorted([str(base["id_ref"]), str(dup["id_ref"])])
                )
                if chave not in pares_vistos:
                    pares_vistos.add(chave)
                    pares_duplicados.append(
                        {
                            "id_principal": base["id_ref"],
                            "status_principal": base["status_triagem"],
                            "id_duplicado": dup["id_ref"],
                            "status_duplicado": dup["status_triagem"],
                            "criterio": "URL idêntica",
                            "score": 1.0,
                            "titulo_1": limpar_md(str(base.get("titulo", ""))),
                            "titulo_2": limpar_md(str(dup.get("titulo", ""))),
                        }
                    )

    # 3. Duplicatas por similaridade lexical de título (com salvaguardas)
    for i in range(total):
        for j in range(i + 1, total):
            r1, r2 = registros[i], registros[j]
            chave = tuple(sorted([str(r1["id_ref"]), str(r2["id_ref"])]))
            if chave in pares_vistos:
                continue

            tit1 = limpar_texto_bibliografico(str(r1.get("titulo", "")))
            tit2 = limpar_texto_bibliografico(str(r2.get("titulo", "")))
            if "corrompida" in tit1.lower() or "corrompida" in tit2.lower():
                continue

            if extrair_marcadores_seriados(
                tit1
            ) != extrair_marcadores_seriados(tit2):
                continue

            sim = similaridade(tit1, tit2)
            if sim >= args.limiar:
                ano1 = normalizar_ano(str(r1.get("ano", "")))
                ano2 = normalizar_ano(str(r2.get("ano", "")))
                if (
                    ano1.isdigit()
                    and ano2.isdigit()
                    and abs(int(ano1) - int(ano2)) > 1
                ):
                    continue

                sob1 = extrair_sobrenomes(str(r1.get("autores", "")))
                sob2 = extrair_sobrenomes(str(r2.get("autores", "")))
                if sob1 and sob2 and not sob1.intersection(sob2):
                    continue

                pares_vistos.add(chave)
                pares_duplicados.append(
                    {
                        "id_principal": r1["id_ref"],
                        "status_principal": r1["status_triagem"],
                        "id_duplicado": r2["id_ref"],
                        "status_duplicado": r2["status_triagem"],
                        "criterio": f"Similaridade de título ({sim*100:.1f}%)",
                        "score": sim,
                        "titulo_1": limpar_md(tit1),
                        "titulo_2": limpar_md(tit2),
                    }
                )

    conflitos_aprovados = [
        p
        for p in pares_duplicados
        if p["status_principal"] == "Aprovado"
        and p["status_duplicado"] == "Aprovado"
    ]

    agora = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")

    linhas = [
        "# Relatório de Auditoria de Duplicatas (Protocolo PRISMA)",
        "",
        f"- **Data/Hora da Execução:** `{agora}`",
        f"- **Bases Auditadas:** `dados/{arq_entrada.name}` × `dados/{arq_triagem.name}`",
        f"- **Limiar de Similaridade de Título:** `{args.limiar*100:.0f}%`",
        f"- **Total de Registros Analisados:** `{total}`",
        f"- **Pares Potencialmente Duplicados Detectados:** `{len(pares_duplicados)}`",
        f"- **Conflitos Críticos (Ambos 'Aprovado'):** `{len(conflitos_aprovados)}`",
        "",
        "## 1. Conflitos Críticos no Corpus Aprovado",
        "",
    ]

    if conflitos_aprovados:
        linhas.extend(
            [
                "| ID 1 | ID 2 | Critério | Título 1 | Título 2 |",
                "| :--- | :--- | :--- | :--- | :--- |",
            ]
        )
        for c in conflitos_aprovados:
            linhas.append(
                f"| `{c['id_principal']}` | `{c['id_duplicado']}` | "
                f"{c['criterio']} | {c['titulo_1']} | {c['titulo_2']} |"
            )
        linhas.append("")
    else:
        linhas.append(
            "_Nenhuma duplicata ativa detectada entre os registros aprovados._"
        )

    linhas.extend(
        [
            "## 2. Todos os Pares Sinalizados na Identificação",
            "",
        ]
    )

    if pares_duplicados:
        linhas.extend(
            [
                "| ID 1 (Status) | ID 2 (Status) | Critério | Título 1 | Título 2 |",
                "| :--- | :--- | :--- | :--- | :--- |",
            ]
        )
        for p in pares_duplicados:
            linhas.append(
                f"| `{p['id_principal']}` ({p['status_principal']}) | "
                f"`{p['id_duplicado']}` ({p['status_duplicado']}) | "
                f"{p['criterio']} | {p['titulo_1']} | {p['titulo_2']} |"
            )
        linhas.append("")
    else:
        linhas.append("_Nenhuma duplicata detectada na base._")

    salvar_texto_atomico("".join(linhas), ARQUIVO_RELATORIO)
    print(
        f"Auditoria de duplicatas concluída: {len(pares_duplicados)} par(es) encontrado(s) "
        f"({len(conflitos_aprovados)} conflito(s) crítico(s))."
    )
    print(f"[LOG] Relatório salvo em: {ARQUIVO_RELATORIO}")


if __name__ == "__main__":
    main()
