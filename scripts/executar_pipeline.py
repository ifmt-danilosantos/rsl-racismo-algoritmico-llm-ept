import argparse
from pathlib import Path
import subprocess
import sys

DIRETORIO_SCRIPTS = Path(__file__).resolve().parent


def rodar_etapa(nome_script: str, args_extras: list[str] | None = None) -> None:
    caminho = DIRETORIO_SCRIPTS / nome_script
    if not caminho.exists():
        raise FileNotFoundError(f"Script não encontrado: {caminho}")

    cmd = [sys.executable, str(caminho)] + (args_extras or [])
    print(f"\n{'=' * 70}\n>>> EXECUTANDO: {' '.join(cmd)}\n{'=' * 70}")
    resultado = subprocess.run(cmd)
    if resultado.returncode != 0:
        sys.exit(resultado.returncode)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Executa o pipeline completo da RSL na ordem canônica segura."
    )
    parser.add_argument(
        "--forcar-reconsulta",
        action="store_true",
        help="Repassa --forcar-reconsulta para enriquecer_metadados.py e extrair_resumos_palavras_chave.py.",
    )
    parser.add_argument(
        "--pular-apis",
        action="store_true",
        help="Executa apenas normalização, sincronização relacional e validação (sem consultas HTTP).",
    )
    args = parser.parse_args()

    flag_reconsulta = ["--forcar-reconsulta"] if args.forcar_reconsulta else []

    # 1. Normalização pré-enriquecimento (garante base bruta 01a limpa para consulta)
    rodar_etapa("normalizar_csv.py")

    if not args.pular_apis:
        # 2. Enriquecimento bibliográfico (01a -> 01b)
        rodar_etapa("enriquecer_metadados.py", flag_reconsulta)

        # 3. Extração de resumos e palavras-chave (01b -> 01c)
        rodar_etapa("extrair_resumos_palavras_chave.py", flag_reconsulta)

        # 4. Normalização pós-enriquecimento (saneia 01b e 01c após inserções de APIs/HTML)
        rodar_etapa("normalizar_csv.py")

    # 5. Sincronização relacional (propaga novos IDs para 02_triagem_decisao.csv)
    rodar_etapa("sincronizar_metadados_derivados.py")

    # 6. Validação estrutural e integridade referencial (Frictionless Data)
    rodar_etapa("validar_dados.py")

    print("\nPipeline concluído com sucesso e todos os CSVs validados!")


if __name__ == "__main__":
    main()
