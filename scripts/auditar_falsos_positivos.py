#!/usr/bin/env python3
"""Audita a coerência lexical entre títulos e resumos recuperados na RSL.

Este módulo verifica se o resumo recuperado de cada referência bibliográfica
apresenta coerência temática e lexical mínima com o respectivo título na
Revisão Sistemática da Literatura (Família 01), sinalizando resumos
genéricos de coletâneas/dossiês, textos excessivamente curtos, baixa
sobreposição de radicais lexicais e possíveis obras bilíngues, além de
gerar sugestões estruturadas para ``protocolo/blacklist_enriquecimento.json``.

Implementa o contrato padrão ``EtapaPipeline`` (``executar(config, dry_run) ->
ResultadoEtapa``) e o sistema unificado de logging (``obter_logger``),
emitindo métricas estruturadas, alertas não-bloqueantes (código 2), erros
bloqueantes (código 1) e suporte completo a execução simulada (``--dry-run``)
e saída JSON (``--json``).
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from datetime import datetime, timezone
import json
import logging
from pathlib import Path
import re
import sys
from typing import Any

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from base import (
    ARQUIVO_BLACKLIST_ENRIQUECIMENTO,
    ARQUIVO_IDENTIFICACAO_COMPLETA_PADRAO,
    ARQUIVO_TRIAGEM_DECISAO_PADRAO,
    CONFIG,
    DIRETORIO_RAIZ,
    EXTENSAO_MINIMA_RESUMO_AUDITORIA,
    LIMIAR_COMPATIBILIDADE_RESUMO,
    PASTA_LOGS,
    CodigoRetorno,
    ConfigGlobal,
    ResultadoEtapa,
    detectar_idioma_predominante as _detectar_idioma_base,
    executar_cli_etapa,
    extrair_radicais_lexicais,
    limpar_texto_bibliografico,
    obter_logger,
    registrar_separador_etapa,
    remover_acentos,
    resolver_recurso_datapackage,
    salvar_texto_atomico,
)

ARQUIVO_RELATORIO: Path = PASTA_LOGS / "relatorio_falsos_positivos.md"
LIMIAR_COMPATIBILIDADE_PADRAO: float = LIMIAR_COMPATIBILIDADE_RESUMO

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

_PADROES_GENERICOS_COMPILADOS: tuple[re.Pattern[str], ...] = tuple(
    re.compile(padrao) for padrao in PADROES_GENERICOS
)


@dataclass(frozen=True)
class ParametrosAuditoriaFP:
    """Parâmetros governáveis para auditoria de falsos positivos.

    Attributes:
        limiar_compatibilidade: Razão mínima de radicais do título presentes no resumo.
        min_chars_resumo: Quantidade mínima de caracteres para considerar o resumo extenso.
    """

    limiar_compatibilidade: float = LIMIAR_COMPATIBILIDADE_PADRAO
    min_chars_resumo: int = EXTENSAO_MINIMA_RESUMO_AUDITORIA

    @classmethod
    def a_partir_config(
        cls, config: ConfigGlobal, limiar_override: float | None = None
    ) -> ParametrosAuditoriaFP:
        """Carrega parâmetros de ``ConfigGlobal`` com opcional sobrescrita CLI.

        Args:
            config: Instância de configuração global do pipeline.
            limiar_override: Valor explícito de limiar informado via CLI ou chamada.

        Returns:
            Instância imutável de ``ParametrosAuditoriaFP``.
        """
        limiar_cfg = config.get_float(
            "FP_LIMIAR_COMPATIBILIDADE", LIMIAR_COMPATIBILIDADE_PADRAO
        )
        return cls(
            limiar_compatibilidade=(
                limiar_override if limiar_override is not None else limiar_cfg
            ),
            min_chars_resumo=config.get_int(
                "FP_MIN_CHARS_RESUMO", EXTENSAO_MINIMA_RESUMO_AUDITORIA
            ),
        )


def _resolver_caminho_opcional(valor: str | Path) -> Path:
    """Converte string ou Path em caminho absoluto ancorado em ``DIRETORIO_RAIZ``.

    Args:
        valor: Caminho relativo ou absoluto a ser resolvido.

    Returns:
        Objeto ``Path`` absoluto.
    """
    caminho = Path(valor)
    return caminho if caminho.is_absolute() else DIRETORIO_RAIZ / caminho


def resolver_caminhos(
    entrada_cli: str | Path | None = None,
    triagem_cli: str | Path | None = None,
) -> tuple[Path, Path]:
    """Resolve caminhos dos CSVs de identificação completa e triagem.

    Args:
        entrada_cli: Caminho alternativo opcional para o CSV completo.
        triagem_cli: Caminho alternativo opcional para o CSV de triagem.

    Returns:
        Tupla ``(caminho_identificacao_completa, caminho_triagem_decisao)``.
    """
    arq_entrada = resolver_recurso_datapackage(
        "01_identificacao_completa", ARQUIVO_IDENTIFICACAO_COMPLETA_PADRAO
    )
    arq_triagem = resolver_recurso_datapackage(
        "02_triagem_decisao", ARQUIVO_TRIAGEM_DECISAO_PADRAO
    )
    if entrada_cli:
        arq_entrada = _resolver_caminho_opcional(entrada_cli)
    if triagem_cli:
        arq_triagem = _resolver_caminho_opcional(triagem_cli)
    return arq_entrada, arq_triagem


def carregar_blacklist(
    caminho_blacklist: Path = ARQUIVO_BLACKLIST_ENRIQUECIMENTO,
) -> dict[str, str]:
    """Carrega os identificadores já bloqueados na blacklist de enriquecimento.

    Args:
        caminho_blacklist: Caminho do arquivo JSON de blacklist.

    Returns:
        Mapeamento de ``id_ref`` bloqueado para o respectivo motivo registrado.
    """
    if not caminho_blacklist.exists():
        return {}
    try:
        dados = json.loads(caminho_blacklist.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    bloqueados = dados.get("ids_bloqueados", {}) if isinstance(dados, dict) else {}
    if isinstance(bloqueados, list):
        return {str(item): "Bloqueado manualmente" for item in bloqueados}
    if isinstance(bloqueados, dict):
        return {str(k): str(v) for k, v in bloqueados.items()}
    return {}


def carregar_mapa_triagem(arq_triagem: Path) -> dict[str, str]:
    """Mapeia ``id_ref`` para ``status_triagem`` a partir da base de triagem.

    Args:
        arq_triagem: Caminho do CSV de decisão da triagem.

    Returns:
        Dicionário ``{id_ref: status_triagem}`` ou dicionário vazio se indisponível.
    """
    if not arq_triagem.exists():
        return {}
    try:
        df_tri = pd.read_csv(
            arq_triagem,
            sep=",",
            encoding="utf-8",
            dtype=str,
            keep_default_na=False,
        ).fillna("")
    except (OSError, UnicodeDecodeError, ValueError, pd.errors.EmptyDataError):
        return {}

    if "id_ref" not in df_tri.columns or "status_triagem" not in df_tri.columns:
        return {}
    return dict(
        zip(
            df_tri["id_ref"].str.strip(),
            df_tri["status_triagem"].str.strip(),
        )
    )


def normalizar(texto: str | None) -> str:
    """Normaliza texto para comparação lexical sem acentos ou pontuação.

    Args:
        texto: Texto bruto de entrada.

    Returns:
        String em minúsculas, sem acentos e com caracteres não alfanuméricos
        substituídos por espaço.
    """
    if not texto or pd.isna(texto):
        return ""
    sem_acento = remover_acentos(str(texto).lower())
    return re.sub(r"[^a-z0-9\s]", " ", sem_acento)


def detectar_idioma_predominante(texto: str) -> str:
    """Identifica o idioma predominante do texto por contagem de stopwords.

    Args:
        texto: Texto a ser analisado.

    Returns:
        Código de idioma predominante (``"en"``, ``"pt_es"`` ou fallback da base).
    """
    tokens = normalizar(texto).split()
    if not tokens:
        return "desconhecido"
    hits_pt_es = sum(1 for token in tokens if token in STOPWORDS_PT_ES)
    hits_en = sum(1 for token in tokens if token in STOPWORDS_EN)
    if hits_en > hits_pt_es and hits_en >= 2:
        return "en"
    if hits_pt_es > hits_en and hits_pt_es >= 2:
        return "pt_es"
    # Fallback para heurística de base quando contagem local é inconclusiva.
    idioma_base = _detectar_idioma_base(texto)
    return "pt_es" if idioma_base in {"pt", "es"} else idioma_base


def extrair_radicais(texto: str) -> set[str]:
    """Extrai radicais lexicais significativos truncados aos 5 primeiros caracteres.

    Args:
        texto: Texto de onde os radicais serão extraídos.

    Returns:
        Conjunto de radicais alfabéticos (5 caracteres) ou tokens numéricos.
    """
    limpo = normalizar(texto)
    radicais: set[str] = set()
    for token in limpo.split():
        if len(token) < 3 or token in STOPWORDS:
            continue
        radicais.add(token if token.isdigit() else token[:5])
    if radicais:
        return radicais
    return extrair_radicais_lexicais(limpo)


def _coletar_tokens_ausentes(titulo: str, radicais_resumo: set[str]) -> list[str]:
    """Lista termos relevantes do título cujos radicais não constam no resumo.

    Args:
        titulo: Título da referência bibliográfica.
        radicais_resumo: Conjunto de radicais extraídos do resumo.

    Returns:
        Lista ordenada pela primeira ocorrência dos tokens ausentes no resumo.
    """
    ausentes: list[str] = []
    for token in normalizar(titulo).split():
        if len(token) < 4 or token in STOPWORDS:
            continue
        radical = token if token.isdigit() else token[:5]
        if radical not in radicais_resumo and token not in ausentes:
            ausentes.append(token)
    return ausentes


def _classificar_alerta_baixa_compatibilidade(
    titulo: str, resumo_limpo: str
) -> str:
    """Distingue prováveis obras bilíngues de incompatibilidade temática direta.

    Args:
        titulo: Título higienizado da obra.
        resumo_limpo: Resumo higienizado da obra.

    Returns:
        Descrição diagnóstica do alerta de baixa compatibilidade.
    """
    idioma_tit = detectar_idioma_predominante(titulo)
    idioma_res = detectar_idioma_predominante(resumo_limpo)
    if (
        idioma_tit in {"en", "pt_es"}
        and idioma_res in {"en", "pt_es"}
        and idioma_tit != idioma_res
    ):
        return (
            "Possível obra bilíngue (título e resumo em idiomas "
            "distintos — conferir antes de bloquear)"
        )
    return "Baixa correspondência temática entre título e resumo"


def avaliar_compatibilidade(
    titulo: str,
    resumo: str,
    limiar: float = LIMIAR_COMPATIBILIDADE_PADRAO,
    min_chars_resumo: int = EXTENSAO_MINIMA_RESUMO_AUDITORIA,
) -> tuple[float, list[str], str]:
    """Avalia a coerência temática e lexical entre título e resumo recuperado.

    Args:
        titulo: Título bruto da referência bibliográfica.
        resumo: Resumo bruto recuperado da referência.
        limiar: Limiar mínimo aceitável de sobreposição de radicais.
        min_chars_resumo: Extensão mínima exigida para resumos não curtos.

    Returns:
        Tupla ``(score_compatibilidade, termos_ausentes, mensagem_alerta)``.
    """
    resumo_limpo = limpar_texto_bibliografico(resumo)
    if not resumo_limpo:
        return 1.0, [], ""

    resumo_norm = normalizar(resumo_limpo)
    if any(padrao.search(resumo_norm) for padrao in _PADROES_GENERICOS_COMPILADOS):
        return 0.0, [], "Resumo genérico de coletânea/dossiê/e-book/expediente"

    if len(resumo_limpo) < min_chars_resumo:
        return (
            0.10,
            [],
            f"Resumo excessivamente curto (< {min_chars_resumo} caracteres)",
        )

    radicais_titulo = extrair_radicais(titulo)
    if not radicais_titulo:
        return 1.0, [], ""

    radicais_resumo = extrair_radicais(resumo_limpo)
    score = len(radicais_titulo.intersection(radicais_resumo)) / len(radicais_titulo)
    ausentes = _coletar_tokens_ausentes(titulo, radicais_resumo)
    alerta = (
        _classificar_alerta_baixa_compatibilidade(titulo, resumo_limpo)
        if score < limiar
        else ""
    )
    return score, ausentes, alerta


def limpar_md(texto: str, limite: int = 160) -> str:
    """Sanitiza e trunca texto para exibição segura em células de tabela Markdown.

    Args:
        texto: Texto bruto a ser formatado.
        limite: Número máximo de caracteres antes de truncar com ``...``.

    Returns:
        Texto limpo sem quebras excessivas ou pipes sem escape.
    """
    limpo = re.sub(
        r"\s+", " ", limpar_texto_bibliografico(texto).replace("|", "\\|")
    ).strip()
    return (limpo[:limite] + "...") if len(limpo) > limite else limpo


def _montar_item_suspeito(
    row: pd.Series,
    mapa_triagem: dict[str, str],
    blacklist_atual: dict[str, str],
    score: float,
    ausentes: list[str],
    alerta: str,
) -> dict[str, object]:
    """Constrói registro estruturado para uma obra sinalizada na auditoria.

    Args:
        row: Linha do ``DataFrame`` de identificação completa.
        mapa_triagem: Mapeamento de ``id_ref`` para ``status_triagem``.
        blacklist_atual: Mapeamento de ``id_ref`` já presentes na blacklist.
        score: Índice de compatibilidade calculado para o registro.
        ausentes: Lista de termos relevantes do título ausentes no resumo.
        alerta: Mensagem de alerta gerada pela avaliação.

    Returns:
        Dicionário com campos formatados para exibição e ordenação.
    """
    id_ref = str(row.get("id_ref", "")).strip()
    titulo = limpar_texto_bibliografico(row.get("titulo", ""))
    resumo = limpar_texto_bibliografico(row.get("resumo", ""))
    link = str(row.get("doi_ou_url", "")).strip()
    status = (
        mapa_triagem.get(id_ref)
        or str(row.get("status_triagem", "")).strip()
        or "Pendente"
    )
    na_blacklist = id_ref in blacklist_atual
    bilingue = "bilíngue" in alerta.lower()
    return {
        "id_ref": id_ref,
        "status": status,
        "prioridade": 0 if status == "Aprovado" else 1,
        "na_blacklist": na_blacklist,
        "bilingue": bilingue,
        "score": score,
        "alerta": alerta or "Sobreposição abaixo do limiar",
        "titulo": limpar_md(titulo, 120),
        "resumo_inicio": limpar_md(resumo, 180),
        "ausentes": ", ".join(ausentes[:6]) if ausentes else "-",
        "link": link if link else "Vazio",
    }


def auditar_registros(
    df: pd.DataFrame,
    mapa_triagem: dict[str, str],
    blacklist_atual: dict[str, str],
    limiar: float = LIMIAR_COMPATIBILIDADE_PADRAO,
    min_chars_resumo: int = EXTENSAO_MINIMA_RESUMO_AUDITORIA,
    logger: logging.Logger | None = None,
) -> tuple[int, list[dict[str, object]], list[dict[str, object]]]:
    """Avalia todos os registros com resumo e classifica candidatos suspeitos.

    Args:
        df: ``DataFrame`` com os registros bibliográficos completos.
        mapa_triagem: Status de triagem indexado por ``id_ref``.
        blacklist_atual: Registros já bloqueados na blacklist.
        limiar: Limiar mínimo de compatibilidade lexical.
        min_chars_resumo: Extensão mínima de resumo considerada adequada.
        logger: Instância de logger opcional para registros de depuração.

    Returns:
        Tupla ``(total_com_resumo, suspeitos, novos_suspeitos)``.
    """
    log = logger or obter_logger("auditar_falsos_positivos", familia="01")
    suspeitos: list[dict[str, object]] = []
    total_com_resumo = 0

    for _, row in df.iterrows():
        titulo = limpar_texto_bibliografico(row.get("titulo", ""))
        resumo = limpar_texto_bibliografico(row.get("resumo", ""))
        if not resumo:
            continue

        total_com_resumo += 1
        score, ausentes, alerta = avaliar_compatibilidade(
            titulo,
            resumo,
            limiar=limiar,
            min_chars_resumo=min_chars_resumo,
        )
        if score >= limiar and not alerta:
            continue

        item = _montar_item_suspeito(
            row, mapa_triagem, blacklist_atual, score, ausentes, alerta
        )
        log.debug(
            "[%s] Sinalizado (status=%s, blacklist=%s, compat=%.0f%%): %s",
            item["id_ref"],
            item["status"],
            "sim" if item["na_blacklist"] else "não",
            float(item["score"]) * 100.0,
            item["alerta"],
        )
        suspeitos.append(item)

    suspeitos.sort(
        key=lambda x: (x["prioridade"], x["bilingue"], x["score"], x["id_ref"])
    )
    novos_suspeitos = [
        s for s in suspeitos if not s["na_blacklist"] and not s["bilingue"]
    ]
    return total_com_resumo, suspeitos, novos_suspeitos


def _formatar_caminho_relatorio(caminho: Path) -> str:
    """Formata um caminho relativo à raiz do projeto quando possível.

    Args:
        caminho: Caminho de arquivo a ser formatado.

    Returns:
        Caminho relativo em estilo POSIX ou caminho absoluto em POSIX.
    """
    try:
        return caminho.relative_to(DIRETORIO_RAIZ).as_posix()
    except ValueError:
        return caminho.as_posix()


def renderizar_relatorio_markdown(
    total_obras: int,
    total_com_resumo: int,
    suspeitos: list[dict[str, object]],
    novos_suspeitos: list[dict[str, object]],
    arq_entrada: Path,
    arq_triagem: Path,
    limiar: float,
) -> str:
    """Constrói o conteúdo completo do relatório Markdown de falsos positivos.

    Args:
        total_obras: Total de linhas avaliadas na base de entrada.
        total_com_resumo: Quantidade de obras que possuem resumo não vazio.
        suspeitos: Lista ordenada de registros sinalizados na auditoria.
        novos_suspeitos: Candidatos fora da blacklist e não classificados como bilíngues.
        arq_entrada: Caminho do CSV de identificação completa auditado.
        arq_triagem: Caminho do CSV de triagem utilizado para enriquecer o status.
        limiar: Limiar de compatibilidade aplicado na execução.

    Returns:
        String contendo o documento Markdown completo do relatório.
    """
    agora = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    linhas = [
        "# Relatório de Auditoria de Falsos Positivos (Título × Resumo)",
        "",
        f"- **Data/Hora da Execução:** `{agora}`",
        (
            f"- **Bases Auditadas:** `{_formatar_caminho_relatorio(arq_entrada)}` "
            f"× `{_formatar_caminho_relatorio(arq_triagem)}`"
        ),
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
                f"[Link]({link_str})" if link_str.startswith("http") else link_str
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
            sugestoes_json[str(item["id_ref"])] = (
                f"{item['alerta']} (Compatibilidade: {score_val * 100:.0f}%). "
                f"Resumo recuperado inicia com: '{resumo_ini[:90]}...'"
            )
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


def _registrar_metricas_e_alertas(
    resultado: ResultadoEtapa,
    total_obras: int,
    total_com_resumo: int,
    suspeitos: list[dict[str, object]],
    novos_suspeitos: list[dict[str, object]],
    caminho_relatorio: Path,
    logger: logging.Logger,
) -> None:
    """Registra métricas estruturadas e promove alerta quando há sinalizações.

    Args:
        resultado: Envelope ``ResultadoEtapa`` da execução atual.
        total_obras: Total de obras na base auditada.
        total_com_resumo: Quantidade de obras com resumo avaliado.
        suspeitos: Lista completa de registros sinalizados.
        novos_suspeitos: Candidatos recomendados para bloqueio na blacklist.
        caminho_relatorio: Caminho do relatório Markdown gerado.
        logger: Logger estruturado da etapa.
    """
    aprovados_suspeitos = sum(
        1 for item in suspeitos if item.get("status") == "Aprovado"
    )
    bilingues_sinalizados = sum(
        1 for item in suspeitos if bool(item.get("bilingue"))
    )

    resultado.registrar_metrica("obras_totais", total_obras)
    resultado.registrar_metrica("obras_com_resumo", total_com_resumo)
    resultado.registrar_metrica("registros_sinalizados", len(suspeitos))
    resultado.registrar_metrica(
        "novos_candidatos_blacklist", len(novos_suspeitos)
    )
    resultado.registrar_metrica("aprovados_sinalizados", aprovados_suspeitos)
    resultado.registrar_metrica("possiveis_bilingues", bilingues_sinalizados)

    if novos_suspeitos or aprovados_suspeitos > 0:
        msg_alerta = (
            f"{len(novos_suspeitos)} novo(s) candidato(s) crítico(s) para blacklist e "
            f"{aprovados_suspeitos} obra(s) aprovada(s) com resumo suspeito "
            f"(veja `{_formatar_caminho_relatorio(caminho_relatorio)}`)."
        )
        resultado.registrar_alerta(msg_alerta)
        resultado.codigo_retorno = CodigoRetorno.ALERTA_NAO_BLOQUEANTE
        logger.warning("%s", msg_alerta)


def executar(
    config: ConfigGlobal = CONFIG,
    dry_run: bool = False,
    *,
    entrada: str | Path | None = None,
    arquivo_triagem: str | Path | None = None,
    caminho_blacklist: Path = ARQUIVO_BLACKLIST_ENRIQUECIMENTO,
    caminho_relatorio: Path = ARQUIVO_RELATORIO,
    limiar: float | None = None,
) -> ResultadoEtapa:
    """Executa a auditoria de falsos positivos seguindo ``EtapaPipeline``.

    Args:
        config: Instância de configuração global do pipeline.
        dry_run: Quando ``True``, executa em memória sem gravar o relatório em disco.
        entrada: Caminho alternativo para o CSV completo de identificação.
        arquivo_triagem: Caminho alternativo para o CSV de decisão da triagem.
        caminho_blacklist: Caminho do arquivo JSON da blacklist de enriquecimento.
        caminho_relatorio: Caminho do relatório Markdown de saída.
        limiar: Limiar opcional de compatibilidade para sobrescrever a configuração.

    Returns:
        Instância de ``ResultadoEtapa`` com métricas, alertas, erros e artefatos.
    """
    logger = obter_logger("auditar_falsos_positivos", familia="01")
    resultado = ResultadoEtapa(
        etapa="auditar_falsos_positivos",
        familia="01",
        dry_run=dry_run,
    )

    params = ParametrosAuditoriaFP.a_partir_config(config, limiar)
    arq_entrada, arq_triagem = resolver_caminhos(entrada, arquivo_triagem)

    registrar_separador_etapa(
        logger,
        "Auditoria de Falsos Positivos (Título × Resumo)",
        dry_run=dry_run,
    )

    if not arq_entrada.exists():
        msg_erro = (
            f"Base de identificação completa não encontrada: `{arq_entrada}`."
        )
        resultado.registrar_erro(msg_erro)
        resultado.mensagem = (
            "Auditoria de falsos positivos abortada: arquivo de origem ausente."
        )
        logger.error("%s", msg_erro)
        return resultado

    try:
        df = pd.read_csv(
            arq_entrada,
            sep=",",
            encoding="utf-8",
            dtype=str,
            keep_default_na=False,
        ).fillna("")
    except (OSError, UnicodeDecodeError, ValueError, pd.errors.EmptyDataError) as exc:
        msg_erro = f"Falha ao ler `{arq_entrada.name}`: {exc}"
        resultado.registrar_erro(msg_erro)
        resultado.mensagem = (
            "Auditoria de falsos positivos abortada por erro de leitura na base."
        )
        logger.error("%s", msg_erro)
        return resultado

    mapa_triagem = carregar_mapa_triagem(arq_triagem)
    blacklist_atual = carregar_blacklist(caminho_blacklist)
    total_com_resumo, suspeitos, novos_suspeitos = auditar_registros(
        df=df,
        mapa_triagem=mapa_triagem,
        blacklist_atual=blacklist_atual,
        limiar=params.limiar_compatibilidade,
        min_chars_resumo=params.min_chars_resumo,
        logger=logger,
    )

    # Em dry-run, omite persistência em disco para manter execução idempotente.
    if not dry_run:
        conteudo_md = renderizar_relatorio_markdown(
            total_obras=len(df),
            total_com_resumo=total_com_resumo,
            suspeitos=suspeitos,
            novos_suspeitos=novos_suspeitos,
            arq_entrada=arq_entrada,
            arq_triagem=arq_triagem,
            limiar=params.limiar_compatibilidade,
        )
        salvar_texto_atomico(conteudo_md, caminho_relatorio)
        resultado.registrar_artefato(caminho_relatorio)
        logger.info("Relatório de falsos positivos salvo em: %s", caminho_relatorio)

    _registrar_metricas_e_alertas(
        resultado=resultado,
        total_obras=len(df),
        total_com_resumo=total_com_resumo,
        suspeitos=suspeitos,
        novos_suspeitos=novos_suspeitos,
        caminho_relatorio=caminho_relatorio,
        logger=logger,
    )

    modo = "Simulação (dry-run)" if dry_run else "Auditoria de falsos positivos"
    resultado.mensagem = (
        f"{modo} concluída ({arq_entrada.name}): {len(suspeitos)} sinalizado(s) "
        f"em {total_com_resumo} obra(s) com resumo ({len(novos_suspeitos)} recomendado(s) para blacklist)."
    )
    logger.info("%s", resultado.mensagem)
    return resultado


def main() -> None:
    """Ponto de entrada CLI seguindo o contrato padrão do pipeline."""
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
        default=None,
        help=(
            "Limiar mínimo de sobreposição lexical entre título e resumo "
            "(padrão: FP_LIMIAR_COMPATIBILIDADE ou 0.25)."
        ),
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Executa a auditoria em memória sem gravar logs/relatorio_falsos_positivos.md.",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Emite o resultado estruturado da auditoria em formato JSON.",
    )
    args = parser.parse_args()

    executar_cli_etapa(
        lambda config, dry_run: executar(
            config=config,
            dry_run=dry_run,
            entrada=args.entrada,
            limiar=args.limiar,
        ),
        etapa="auditar_falsos_positivos",
        familia="01",
        dry_run=args.dry_run,
        emitir_json=args.json,
    )


if __name__ == "__main__":
    main()
```[cite: 6]