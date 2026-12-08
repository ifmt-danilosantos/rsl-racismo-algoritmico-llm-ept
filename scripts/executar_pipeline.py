import argparse
from datetime import datetime, timezone
from pathlib import Path
import subprocess
import sys
import time

DIRETORIO_SCRIPTS = Path(__file__).resolve().parent
DIRETORIO_RAIZ = DIRETORIO_SCRIPTS.parent


def rodar_etapa(nome_script: str, descricao: str, args_extras: list[str] | None = None) -> float:
    """Executa uma etapa do pipeline e interrompe imediatamente em caso de erro."""
    caminho = DIRETORIO_SCRIPTS / nome_script
    if not caminho.exists():
        raise FileNotFoundError(f"Script não encontrado: {caminho}")

    cmd = [sys.executable, str(caminho)] + (args_extras or [])
    print(f"\n{'=' * 75}")
    print(f">>> {descricao}")
    print(f"    Comando: {' '.join(cmd)}")
    print(f"{'=' * 75}")

    inicio = time.perf_counter()
    resultado = subprocess.run(cmd, cwd=str(DIRETORIO_RAIZ))
    duracao = time.perf_counter() - inicio

    if resultado.returncode != 0:
        print(f"\n[ERRO] Falha na etapa '{nome_script}' (código de saída: {resultado.returncode}). Pipeline interrompido.")
        sys.exit(resultado.returncode)

    print(f"[OK] Etapa '{nome_script}' concluída em {duracao:.2f}s.")
    return duracao


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Orquestrador oficial do pipeline RSL/PRISMA (deduplicação, enriquecimento, extração, normalização e validação)."
    )
    parser.add_argument(
        "--forcar-reconsulta",
        action="store_true",
        help="Ignora o cache negativo e reconsulta APIs para registros incompletos.",
    )
    parser.add_argument(
        "--pular-apis",
        action="store_true",
        help="Executa apenas etapas locais (normalização, deduplicação, sincronização e validação), sem consultas HTTP.",
    )
    parser.add_argument(
        "--pular-deduplicacao",
        action="store_true",
        help="Pula a etapa de deduplicação intra e inter-bases (01a -> 01_identificacao_unica.csv).",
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
            "ETAPA 2/7: Deduplicação intra e inter-bases (01_identificacao_bruta -> 01_identificacao_unica)",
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
        "ETAPA 7/7: Validação de esquemas e integridade referencial (Frictionless Data)",
        ["--pos-enriquecimento"],
    )
    tempos.append(("7. Validação final", t))

    duracao_total = time.perf_counter() - inicio_total
    print(f"\n{'=' * 75}")
    print("RESUMO DE EXECUÇÃO DO PIPELINE RSL/PRISMA")
    print(f"{'=' * 75}")
    for etapa, segs in tempos:
        print(f" - {etapa:<42} {segs:>6.2f}s")
    print(f"{'-' * 75}")
    print(f"Tempo total: {duracao_total:.2f}s | Status: SUCESSO (todos os dados validados)")


if __name__ == "__main__":
    main()
