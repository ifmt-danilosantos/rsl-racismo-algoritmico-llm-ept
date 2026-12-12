#!/usr/bin/env python3
"""Audita a coerência lexical entre títulos e resumos recuperados na RSL.

Este módulo executa o controle de qualidade pós-enriquecimento no pipeline
PRISMA da Revisão Sistemática da Literatura, identificando falsos positivos
em que o resumo extraído por APIs ou scraping pertence a outro documento
(como apresentações de coletâneas, expedientes editoriais ou homônimos).

As verificações realizadas incluem:
    1. Detecção de padrões textuais genéricos (dossiês, anais, expedientes).
    2. Validação de extensão mínima do resumo recuperado (>= 100 caracteres).
    3. Cálculo de sobreposição lexical por radicais trilíngues (PT, EN, ES).
    4. Distinção automática de prováveis obras bilíngues (título e resumo em
       idiomas diferentes) para evitar bloqueios indevidos.
    5. Geração de relatório em Markdown com tabela priorizada e bloco JSON
       pronto para incorporação em ``protocolo/blacklist_enriquecimento.json``.

Entradas:
    - ``dados/01_identificacao_completa.csv`` (ou caminho via ``--entrada``)
    - ``dados/02_triagem_decisao.csv``
    - ``protocolo/blacklist_enriquecimento.json``

Saídas:
    - ``logs/relatorio_falsos_positivos.md``
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import sys

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from base import (
    ARQUIVO_BLACKLIST_ENRIQUECIMENTO,
    ARQUIVO_IDENTIFICACAO_COMPLETA_PADRAO,
    ARQUIVO_TRIAGEM_DECISAO_PADRAO,
    DIRETORIO_RAIZ,
    PASTA_LOGS,
    limpar_texto_bibliografico,
    remover_acentos,
    resolver_recurso_datapackage,
    salvar_texto_atomico,
)

ARQUIVO_RELATORIO: Path = PASTA_LOGS / "relatorio_falsos_positivos.md"

# Limiar mínimo de compatibilidade semântica/lexical entre título e resumo
LIMIAR_COMPATIBILIDADE_PADRAO: float = 0.25

# Stopwords trilíngues (PT, EN, ES) para isolar termos de conteúdo
STOPWORDS_PT_ES: frozenset[str] = frozenset(
    {
        "a", "o", "as", "os", "um", "uma", "uns", "umas", "de", "do", "da",
        "dos", "das", "em", "no", "na", "nos", "nas", "por", "pelo", "pela",
        "pelos", "pelas", "para", "com", "sem", "sob", "sobre", "entre", "ate",
        "apos", "desde", "que", "qual", "quais", "quem", "onde", "como",
        "quando", "porque", "se", "mas", "ou", "e", "nem", "tambem", "nao",
        "sim", "mais", "menos", "muito", "pouco", "todo", "toda", "todos",
        "todas", "outro", "outra", "outros", "outras", "mesmo", "mesma",
        "esse", "essa", "este", "esta", "isso", "isto", "aquilo", "seu",
        "sua", "seus", "suas", "nosso", "nossa", "ser", "estar", "ter",
        "haver", "fazer", "ir", "vir", "poder", "dever", "artigo", "estudo",
        "pesquisa", "analise", "abordagem", "perspectiva", "reflexoes",
        "contribuicoes", "olhar", "caso", "el", "la", "los", "las", "un",
        "una", "unos", "unas", "del", "al", "lo", "le", "les", "su", "sus",
        "mi", "mis", "tu", "tus", "nuestro", "nuestra", "y", "pero", "sino",
        "aunque", "donde", "quien", "cual", "cuyos", "segun", "sin", "tras",
        "durante", "mediante", "estudio", "analisis",
    }
)

STOPWORDS_EN: frozenset[str] = frozenset(
    {
        "the", "and", "of", "to", "in", "is", "you", "that", "it", "he",
        "was", "for", "on", "are", "as", "with", "his", "they", "i", "at",
        "be", "this", "have", "from", "or", "one", "had", "by", "word", "but",
        "not", "what", "all", "were", "we", "when", "your", "can", "said",
        "there", "use", "an", "each", "which", "she", "do", "how", "their",
        "if", "will", "up", "other", "about", "out", "many", "then", "them",
        "these", "so", "some", "her", "would", "make", "like", "him", "into",
        "time", "has", "look", "two", "more", "write", "go", "see", "number",
        "no", "way", "could", "people", "my", "than", "first", "been", "call",
        "who", "its", "now", "find", "long", "down", "day", "did", "get",
        "come", "made", "may", "part", "study", "analysis", "research",
        "paper", "article",
    }
)

STOPWORDS: frozenset[str] = STOPWORDS_PT_ES | STOPWORDS_EN

# Padrões típicos de falsos positivos (apresentações de livros, anais, expedientes)
PADROES_GENERICOS: tuple[str, ...] = (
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
)


def resolver_caminhos(entrada_cli: str | None = None) -> tuple[Path, Path]:
    """Resolve caminhos dos CSVs de identificação completa e triagem.

    Consulta ``datapackage.json`` para localizar dinamicamente os recursos
    ``01_identificacao_completa`` e ``02_triagem_decisao``, aplicando os
    caminhos padrão como fallback e respeitando eventuais sobrescritas via CLI.

    Args:
        entrada_cli: Caminho opcional informado pelo usuário na linha de
            comando para substituir o CSV de identificação completa.

    Returns:
        Tupla ``(arq_entrada, arq_triagem)`` com os objetos ``Path`` resolvidos.
    """
    arq_entrada = resolver_recurso_datapackage(
        "01_identificacao_completa", ARQUIVO_IDENTIFICACAO_COMPLETA_PADRAO
    )
    arq_triagem = resolver_recurso_datapackage(
        "02_triagem_decisao", ARQUIVO_TRIAGEM_DECISAO_PADRAO
    )

    if entrada_cli:
        p = Path(entrada_cli)
        arq_entrada = p if p.is_absolute() else DIRETORIO_RAIZ / p

    return arq_entrada, arq_triagem


def carregar_blacklist() -> dict[str, str]:
    """Carrega os identificadores já bloqueados na blacklist de enriquecimento.

    Suporta tanto o formato atual de dicionário (``id_ref -> justificativa``)
    quanto listas legadas de IDs.

    Returns:
        Dicionário mapeando cada ``id_ref`` bloqueado ao motivo registrado, ou
        dicionário vazio caso o arquivo não exista ou esteja inválido.
    """
    if not ARQUIVO_BLACKLIST_ENRIQUECIMENTO.exists():
        return {}
    try:
        dados = json.loads(
            ARQUIVO_BLACKLIST_ENRIQUECIMENTO.read_text(encoding="utf-8")
        )
        bloqueados = dados.get("ids_bloqueados", {})
        if isinstance(bloqueados, list):
            return {str(i): "Bloqueado manualmente" for i in bloqueados}
        return bloqueados
    except Exception:
        return {}


def carregar_mapa_triagem(arq_triagem: Path) -> dict[str, str]:
    """Mapeia ``id_ref`` para ``status_triagem`` a partir da base de triagem.

    Args:
        arq_triagem: Caminho para o arquivo ``02_triagem_decisao.csv``.

    Returns:
        Dicionário ``{id_ref: status_triagem}`` com chaves e valores sem
        espaços excedentes.
    """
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


def normalizar(texto: str | None) -> str:
    """Normaliza texto para comparação lexical sem acentos ou pontuação.

    Args:
        texto: Texto bruto a ser higienizado.

    Returns:
        String em minúsculas contendo apenas letras ASCII, dígitos e espaços.
    """
    if not texto or pd.isna(texto):
        return ""
    sem_acento = remover_acentos(str(texto).lower())
    return re.sub(r"[^a-z0-9\s]", " ", sem_acento)


def detectar_idioma_predominante(texto: str) -> str:
    """Identifica o idioma predominante do texto por contagem de stopwords.

    Utiliza heurística leve para distinguir textos em inglês (``"en"``) de
    textos em português ou espanhol (``"pt_es"``), auxiliando na sinalização
    de obras bilíngues (ex.: título em português e resumo em inglês).

    Args:
        texto: Trecho textual (título ou resumo) a ser classificado.

    Returns:
        Um dos rótulos: ``"en"``, ``"pt_es"``, ``"indefinido"`` ou
        ``"desconhecido"``.
    """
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
    """Extrai radicais lexicais significativos truncados aos 5 primeiros caracteres.

    Descarta stopwords trilíngues e tokens curtos (< 3 caracteres), preservando
    números inteiros (como anos e leis) sem truncamento.

    Args:
        texto: Texto de origem para extração de vocabulário.

    Returns:
        Conjunto de radicais normalizados representativos do texto.
    """
    limpo = normalizar(texto)
    radicais: set[str] = set()
    for token in limpo.split():
        if len(token) < 3 or token in STOPWORDS:
            continue
        if token.isdigit():
            radicais.add(token)
        else:
            radicais.add(token[:5])
    return radicais


def avaliar_compatibilidade(
    titulo: str,
    resumo: str,
    limiar: float = LIMIAR_COMPATIBILIDADE_PADRAO,
) -> tuple[float, list[str], str]:
    """Avalia a coerência temática e lexical entre título e resumo recuperado.

    Aplica regras sequenciais para detectar metadados espúrios:
        1. Rejeita resumos com expressões típicas de expedientes ou dossiês.
        2. Sinaliza resumos excessivamente curtos (< 100 caracteres).
        3. Calcula a razão de radicais do título presentes no resumo.
        4. Verifica divergência de idioma entre título e resumo quando o
           índice fica abaixo do ``limiar``.

    Args:
        titulo: Título original da referência bibliográfica.
        resumo: Resumo recuperado para a referência.
        limiar: Proporção mínima (``0.0`` a ``1.0``) de radicais do título
            esperados no resumo.

    Returns:
        Tupla ``(score, termos_ausentes, alerta_especifico)`` contendo o índice
        de compatibilidade, a lista de palavras do título ausentes no resumo e
        uma mensagem diagnóstica (vazia quando aprovado).
    """
    resumo_limpo = limpar_texto_bibliografico(resumo)
    if not resumo_limpo:
        return 1.0, [], ""

    resumo_norm = normalizar(resumo_limpo)
    for padrao in PADROES_GENERICOS:
        if re.search(padrao, resumo_norm):
            return (
                0.0,
                [],
                "Resumo genérico de coletânea/dossiê/e-book/expediente",
            )

    if len(resumo_limpo) < 100:
        return 0.10, [], "Resumo excessivamente curto (< 100 caracteres)"

    radicais_titulo = extrair_radicais(titulo)
    radicais_resumo = extrair_radicais(resumo_limpo)

    if not radicais_titulo:
        return 1.0, [], ""

    encontrados = radicais_titulo.intersection(radicais_resumo)
    score = len(encontrados) / len(radicais_titulo)

    ausentes: list[str] = []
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
            alerta = (
                "Possível obra bilíngue (título e resumo em idiomas "
                "distintos — conferir antes de bloquear)"
            )
        else:
            alerta = "Baixa correspondência temática entre título e resumo"

    return score, ausentes, alerta


def limpar_md(texto: str, limite: int = 160) -> str:
    """Sanitiza e trunca texto para exibição segura em células de tabela Markdown.

    Args:
        texto: Conteúdo textual bruto.
        limite: Número máximo de caracteres antes de acrescentar reticências.

    Returns:
        Texto higienizado, sem quebras de linha e com pipes escapados.
    """
    limpo = re.sub(
        r"\s+", " ", limpar_texto_bibliografico(texto).replace("|", "\\|")
    ).strip()
    return (limpo[:limite] + "...") if len(limpo) > limite else limpo


def auditar_registros(
    df: pd.DataFrame,
    mapa_triagem: dict[str, str],
    blacklist_atual: dict[str, str],
    limiar: float = LIMIAR_COMPATIBILIDADE_PADRAO,
) -> tuple[int, list[dict[str, object]], list[dict[str, object]]]:
    """Avalia todos os registros com resumo e classifica candidatos suspeitos.

    Args:
        df: DataFrame com a base bibliográfica enriquecida.
        mapa_triagem: Mapeamento ``id_ref -> status_triagem``.
        blacklist_atual: Registros já incluídos na blacklist.
        limiar: Limiar mínimo de compatibilidade lexical.

    Returns:
        Tupla ``(total_com_resumo, suspeitos, novos_suspeitos)``.
    """
    suspeitos: list[dict[str, object]] = []
    total_com_resumo = 0

    for _, row in df.iterrows():
        id_ref = row.get("id_ref", "").strip()
        titulo = limpar_texto_bibliografico(row.get("titulo", ""))
        resumo = limpar_texto_bibliografico(row.get("resumo", ""))
        link = row.get("doi_ou_url", "").strip()
        status = (
            mapa_triagem.get(id_ref)
            or row.get("status_triagem", "").strip()
            or "Pendente"
        )

        if not resumo:
            continue

        total_com_resumo += 1
        score, ausentes, alerta = avaliar_compatibilidade(
            titulo, resumo, limiar=limiar
        )

        if score < limiar or alerta:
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

    suspeitos.sort(
        key=lambda x: (x["prioridade"], x["bilingue"], x["score"], x["id_ref"])
    )
    novos_suspeitos = [
        s for s in suspeitos if not s["na_blacklist"] and not s["bilingue"]
    ]
    return total_com_resumo, suspeitos, novos_suspeitos


def renderizar_relatorio_markdown(
    total_obras: int,
    total_com_resumo: int,
    suspeitos: list[dict[str, object]],
    novos_suspeitos: list[dict[str, object]],
    arq_entrada: Path,
    arq_triagem: Path,
    limiar: float,
) -> str:
    """Constrói o conteúdo completo do relatório Markdown de falsos positivos."""
    agora = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")

    linhas = [
        "# Relatório de Auditoria de Falsos Positivos (Título × Resumo)",
        "",
        f"- **Data/Hora da Execução:** `{agora}`",
        f"- **Bases Auditadas:** `dados/{arq_entrada.name}` × `dados/{arq_triagem.name}`",
        f"- **Total de obras na base:** `{total_obras}`",
        f"- **Obras com resumo avaliado:** `{total_com_resumo}`",
        f"- **Limiar de compatibilidade aplicado:** `{limiar * 100:.0f}%`",
        f"- **Registros sinalizados no total:** `{len(suspeitos)}`",
        f"- **Novos candidatos recomendados para blacklist:** `{len(novos_suspeitos)}`",
        "",
        "## 1. Registros Sinalizados (Ordenados por Criticidade)",
        "",
    ]

    if suspeitos:
        linhas.extend(
            [
                "| ID | Status | Blacklist? | Compat. | Diagnóstico | Título Original | Início do Resumo Recuperado | Termos Ausentes | Link / DOI |",
                "| :--- | :---: | :---: | :---: | :--- | :--- | :--- | :--- | :--- |",
            ]
        )
        for item in suspeitos:
            link_str = str(item["link"])
            link_md = (
                f"[Link]({link_str})"
                if link_str.startswith("http")
                else link_str
            )
            flag_bl = "Sim" if item["na_blacklist"] else "**Não**"
            score_val = float(item["score"])
            linhas.append(
                f"| `{item['id_ref']}` | {item['status']} | {flag_bl} | "
                f"{score_val * 100:.0f}% | {item['alerta']} | {item['titulo']} | "
                f"{item['resumo_inicio']} | {item['ausentes']} | {link_md} |"
            )
    else:
        linhas.append(
            "_Nenhum falso positivo detectado acima do limiar configurado._"
        )

    linhas.extend(
        [
            "",
            "## 2. Bloco JSON Pronto para `protocolo/blacklist_enriquecimento.json`",
            "",
        ]
    )

    if novos_suspeitos:
        linhas.extend(
            [
                "Após revisar a tabela acima, copie apenas os IDs confirmados como falsos positivos "
                "e cole dentro da chave `\"ids_bloqueados\"` em `protocolo/blacklist_enriquecimento.json` "
                "(obras prováveis bilíngues foram omitidas automaticamente deste bloco):",
                "",
            ]
        )
        sugestoes_json: dict[str, str] = {}
        for item in novos_suspeitos:
            score_val = float(item["score"])
            resumo_ini = str(item["resumo_inicio"])
            justificativa = (
                f"{item['alerta']} (Compatibilidade: {score_val * 100:.0f}%). "
                f"Resumo recuperado inicia com: '{resumo_ini[:90]}...'"
            )
            sugestoes_json[str(item["id_ref"])] = justificativa

        linhas.extend(
            [
                "```json",
                json.dumps(sugestoes_json, indent=2, ensure_ascii=False),
                "```",
            ]
        )
    else:
        linhas.append(
            "_Nenhum novo candidato crítico fora da blacklist para bloqueio imediato._"
        )

    return "\n".join(linhas) + "\n"


def main() -> None:
    """Executa a auditoria de falsos positivos via CLI e gera o relatório."""
    parser = argparse.ArgumentParser(
        description=(
            "Audita incompatibilidades entre título e resumo recuperado "
            "(falsos positivos)."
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
        default=LIMIAR_COMPATIBILIDADE_PADRAO,
        help=(
            "Limiar mínimo de sobreposição lexical entre título e resumo "
            "(padrão: 0.25)."
        ),
    )
    args = parser.parse_args()

    arq_entrada, arq_triagem = resolver_caminhos(args.entrada)
    if not arq_entrada.exists():
        raise FileNotFoundError(f"Arquivo não encontrado: {arq_entrada}")

    df = pd.read_csv(arq_entrada, dtype=str).fillna("")
    mapa_triagem = carregar_mapa_triagem(arq_triagem)
    blacklist_atual = carregar_blacklist()

    total_com_resumo, suspeitos, novos_suspeitos = auditar_registros(
        df=df,
        mapa_triagem=mapa_triagem,
        blacklist_atual=blacklist_atual,
        limiar=args.limiar,
    )

    conteudo_md = renderizar_relatorio_markdown(
        total_obras=len(df),
        total_com_resumo=total_com_resumo,
        suspeitos=suspeitos,
        novos_suspeitos=novos_suspeitos,
        arq_entrada=arq_entrada,
        arq_triagem=arq_triagem,
        limiar=args.limiar,
    )
    salvar_texto_atomico(conteudo_md, ARQUIVO_RELATORIO)

    print(
        f"Auditoria concluída! {len(suspeitos)} sinalizados "
        f"({len(novos_suspeitos)} recomendados para blacklist)."
    )
    print(f"[LOG] Relatório salvo em: {ARQUIVO_RELATORIO}")


if __name__ == "__main__":
    main()
