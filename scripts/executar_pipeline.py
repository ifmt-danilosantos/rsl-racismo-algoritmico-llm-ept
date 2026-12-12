"""Orquestra a execução sequencial do pipeline completo da RSL (PRISMA).

Este módulo atua como ponto de entrada único para processar os dados da
Revisão Sistemática da Literatura desde a normalização dos registros brutos
até a validação final de integridade referencial, cronometrando cada etapa
e interrompendo a execução imediatamente caso ocorra qualquer falha.

As sete etapas encadeadas pelo orquestrador são:
    1. ``normalizar_csv.py``: Normalização inicial dos CSVs brutos (01a).
    2. ``deduplicar_identificacao.py``: Deduplicação intra e inter-bases
       (``01_identificacao_bruta.csv`` -> ``01_identificacao_unica.csv``).
    3. ``enriquecer_metadados.py``: Enriquecimento bibliográfico via APIs
       acadêmicas externas (01b).
    4. ``extrair_resumos_palavras_chave.py``: Extração incremental de resumos
       e palavras-chave faltantes (01c).
    5. ``normalizar_csv.py``: Pós-saneamento e normalização canonicalizada das
       bases enriquecidas (01b e 01c).
    6. ``sincronizar_metadados_derivados.py``: Sincronização relacional dos IDs
       canônicos com a base de triagem (``02_triagem_decisao.csv``).
    7. ``validar_dados.py``: Validação estrutural e de integridade referencial
       baseada no padrão Frictionless Data (``--pos-enriquecimento``).

Opções de Linha de Comando (CLI):
    --forcar-reconsulta: Ignora o cache negativo e reconsulta APIs para todos
        os registros incompletos nas etapas 3 e 4.
    --pular-apis: Omite as etapas que dependem de requisições HTTP (etapas 3,
        4 e 5), executando apenas o processamento local.
    --pular-deduplicacao: Omite a etapa 2 de deduplicação intra/inter-bases.
"""

import argparse
from datetime import datetime, timezone
from pathlib import Path
import subprocess
import sys
import time

DIRETORIO_SCRIPTS: Path = Path(__file__).resolve().parent
DIRETORIO_RAIZ: Path = DIRETORIO_SCRIPTS.parent


def rodar_etapa(
    nome_script: str,
    descricao: str,
    args_extras: list[str] | None = None,
) -> float:
    """Executa um script auxiliar como subprocesso e mede seu tempo de execução.

    Inicia o interpretador Python atual sobre o script alvo no diretório raiz
    do repositório. Caso o processo retorne código diferente de zero, exibe
    mensagem de erro e encerra imediatamente todo o pipeline.

    Args:
        nome_script: Nome do arquivo ``.py`` localizado em ``DIRETORIO_SCRIPTS``.
        descricao: Título descritivo da etapa exibido no banner do terminal.
        args_extras: Lista opcional de argumentos de linha de comando repassados
            ao script filho.

    Returns:
        Tempo decorrido de execução da etapa em segundos (``float``).

    Raises:
        FileNotFoundError: Se o arquivo ``nome_script`` não existir na pasta de
            scripts.
        SystemExit: Propagado com o mesmo ``returncode`` caso o subprocesso
            termine com erro.
    """
    caminho = DIRETORIO_SCRIPTS / nome_script
    if not caminho.exists():
        raise FileNotFoundError(f"Script não encontrado: {caminho}")

    cmd = [sys.executable, str(caminho)] + (args_extras or [])
    print(f"{'=' * 75}")
    print(f">>> {descricao}")
    print(f"    Comando: {' '.join(cmd)}")
    print(f"{'=' * 75}")

    inicio = time.perf_counter()
    resultado = subprocess.run(cmd, cwd=str(DIRETORIO_RAIZ))
    duracao = time.perf_counter() - inicio

    if resultado.returncode != 0:
        print(
            f"[ERRO] Falha na etapa '{nome_script}' "
            f"(código de saída: {resultado.returncode}). Pipeline interrompido."
        )
        sys.exit(resultado.returncode)

    print(f"[OK] Etapa '{nome_script}' concluída em {duracao:.2f}s.")
    return duracao


def main() -> None:
    """Analisa argumentos CLI e executa sequencialmente as etapas do pipeline."""
    parser = argparse.ArgumentParser(
        description=(
            "Orquestrador oficial do pipeline RSL/PRISMA (deduplicação, "
            "enriquecimento, extração, normalização e validação)."
        )
    )
    parser.add_argument(
        "--forcar-reconsulta",
        action="store_true",
        help=(
            "Ignora o cache negativo e reconsulta APIs para registros "
            "incompletos."
        ),
    )
    parser.add_argument(
        "--pular-apis",
        action="store_true",
        help=(
            "Executa apenas etapas locais (normalização, deduplicação, "
            "sincronização e validação), sem consultas HTTP."
        ),
    )
    parser.add_argument(
        "--pular-deduplicacao",
        action="store_true",
        help=(
            "Pula a etapa de deduplicação intra e inter-bases "
            "(01a -> 01_identificacao_unica.csv)."
        ),
    )
    args = parser.parse_args()

    inicio_total = time.perf_counter()
    agora = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    print(f"Iniciando pipeline RSL/PRISMA em {agora}...")

    flag_reconsulta = ["--forcar-reconsulta"] if args.forcar_reconsulta else []
    tempos: list[tuple[str, float]] = []

    # 1. Normalização pré-deduplicação/enriquecimento (garante base bruta 01a limpa)
    t = rodar_etapa(
        "normalizar_csv.py",
        "ETAPA 1/7: Normalização inicial dos CSVs brutos (01a)",
    )
    tempos.append(("1. Normalização inicial", t))

    # 2. Deduplicação intra e inter-bases com rastreabilidade PRISMA
    if not args.pular_deduplicacao:
        t = rodar_etapa(
            "deduplicar_identificacao.py",
            (
                "ETAPA 2/7: Deduplicação intra e inter-bases "
                "(01_identificacao_bruta -> 01_identificacao_unica)"
            ),
        )
        tempos.append(("2. Deduplicação PRISMA", t))

    if not args.pular_apis:
        # 3. Enriquecimento bibliográfico via APIs (DOI, OpenAlex, Crossref, Semantic Scholar, CORE)
        t = rodar_etapa(
            "enriquecer_metadados.py",
            "ETAPA 3/7: Enriquecimento de metadados bibliográficos via APIs (01b)",
            flag_reconsulta,
        )
        tempos.append(("3. Enriquecimento de metadados", t))

        # 4. Extração de resumos e palavras-chave faltantes
        t = rodar_etapa(
            "extrair_resumos_palavras_chave.py",
            "ETAPA 4/7: Extração incremental de resumos e palavras-chave (01c)",
            flag_reconsulta,
        )
        tempos.append(("4. Extração de resumos e palavras-chave", t))

        # 5. Normalização pós-enriquecimento (saneia 01b e 01c após inserções de APIs/HTML)
        t = rodar_etapa(
            "normalizar_csv.py",
            "ETAPA 5/7: Pós-saneamento e normalização canonicalizada (01b e 01c)",
        )
        tempos.append(("5. Pós-saneamento CSV", t))

    # 6. Sincronização relacional (propaga IDs canônicos para 02_triagem_decisao.csv)
    t = rodar_etapa(
        "sincronizar_metadados_derivados.py",
        "ETAPA 6/7: Sincronização relacional com 02_triagem_decisao.csv",
    )
    tempos.append(("6. Sincronização relacional", t))

    # 7. Validação estrutural e integridade referencial (Frictionless Data)
    t = rodar_etapa(
        "validar_dados.py",
        (
            "ETAPA 7/7: Validação de esquemas e integridade referencial "
            "(Frictionless Data)"
        ),
        ["--pos-enriquecimento"],
    )
    tempos.append(("7. Validação final", t))

    duracao_total = time.perf_counter() - inicio_total
    print(f"{'=' * 75}")
    print("RESUMO DE EXECUÇÃO DO PIPELINE RSL/PRISMA")
    print(f"{'=' * 75}")
    for etapa, segs in tempos:
        print(f" - {etapa:<42} {segs:>6.2f}s")
    print(f"{'-' * 75}")
    print(
        f"Tempo total: {duracao_total:.2f}s | "
        "Status: SUCESSO (todos os dados validados)"
    )


if __name__ == "__main__":
    main()
