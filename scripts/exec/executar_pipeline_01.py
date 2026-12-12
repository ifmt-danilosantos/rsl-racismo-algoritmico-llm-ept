#!/usr/bin/env python3
"""Orquestrador da pipeline validada da Família 01 da RSL (protocolo PRISMA).

Executa de forma sequencial, rastreável e auditável as etapas oficiais de
normalização, deduplicação, enriquecimento, extração de resumos, verificação
de links, auditoria e análise exploratória da Família 01, protegidas por
portões de validação (*quality gates*) antes e depois do processamento.

Fluxo padrão de execução:
    1. ``validar_dados.py --familia 01`` (Portão de entrada)
    2. ``normalizar_csv.py`` (Padronização estrutural e encoding UTF-8)
    3. ``deduplicar_identificacao.py`` (Deduplicação intra e inter-bases)
    4. ``enriquecer_metadados.py`` (Enriquecimento via OpenAlex/Crossref/etc.)
    5. ``extrair_resumos_palavras_chave.py`` (Extração de abstracts e keywords)
    6. ``verificar_links.py`` (Auditoria HTTP/DOI concorrente)
    7. ``auditar_falsos_positivos.py`` (Auditoria semântica e de colisões)
    8. ``deduplicar_corpus.py`` (Verificação residual de duplicatas)
    9. ``analisar_identificacao.py`` (Geração de métricas e gráficos PRISMA)
    10. ``validar_dados.py --familia 01 --pos-enriquecimento`` (Portão final)

Saídas:
    - Artefatos gerados por cada etapa em ``dados/`` e ``logs/``.
    - ``logs/relatorio_pipeline_01.md``: Resumo executivo dos tempos, códigos
      de retorno e status de cada etapa.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
import subprocess
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from base import DIRETORIO_RAIZ, PASTA_LOGS, salvar_texto_atomico

SCRIPTS_DIR: Path = Path(__file__).resolve().parent
RELATORIO_ORQUESTRADOR: Path = PASTA_LOGS / "relatorio_pipeline_01.md"


@dataclass(frozen=True)
class EtapaPipeline:
    """Representa uma etapa executável na pipeline da Família 01."""

    chave: str
    nome: str
    script: str
    args: tuple[str, ...] = ()
    requer_rede: bool = False
    critica: bool = True


ETAPAS_FAMILIA_01: tuple[EtapaPipeline, ...] = (
    EtapaPipeline(
        chave="validar_entrada",
        nome="1. Portão de Validação Inicial",
        script="validar_dados.py",
        args=("--familia", "01"),
        critica=True,
    ),
    EtapaPipeline(
        chave="normalizar",
        nome="2. Normalização Estrutural CSV",
        script="normalizar_csv.py",
        critica=True,
    ),
    EtapaPipeline(
        chave="deduplicar_id",
        nome="3. Deduplicação da Identificação",
        script="deduplicar_identificacao.py",
        critica=True,
    ),
    EtapaPipeline(
        chave="enriquecer",
        nome="4. Enriquecimento de Metadados via APIs",
        script="enriquecer_metadados.py",
        requer_rede=True,
        critica=True,
    ),
    EtapaPipeline(
        chave="extrair_resumos",
        nome="5. Extração de Resumos e Palavras-Chave",
        script="extrair_resumos_palavras_chave.py",
        requer_rede=True,
        critica=True,
    ),
    EtapaPipeline(
        chave="verificar_links",
        nome="6. Auditoria Concorrente de Links e DOIs",
        script="verificar_links.py",
        requer_rede=True,
        critica=False,
    ),
    EtapaPipeline(
        chave="auditar_fp",
        nome="7. Auditoria de Falsos Positivos",
        script="auditar_falsos_positivos.py",
        critica=False,
    ),
    EtapaPipeline(
        chave="deduplicar_corpus",
        nome="8. Deduplicação Residual do Corpus",
        script="deduplicar_corpus.py",
        critica=True,
    ),
    EtapaPipeline(
        chave="analisar",
        nome="9. Análise Quantitativa da Identificação",
        script="analisar_identificacao.py",
        critica=False,
    ),
    EtapaPipeline(
        chave="validar_final",
        nome="10. Portão de Validação Pós-Enriquecimento",
        script="validar_dados.py",
        args=("--familia", "01", "--pos-enriquecimento"),
        critica=True,
    ),
)


def gerar_relatorio_orquestracao(
    resultados: list[dict[str, str]],
    tempo_total_s: float,
    status_geral: str,
) -> None:
    """Grava relatório consolidado da execução em ``logs/relatorio_pipeline_01.md``."""
    agora = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    linhas = [
        "# Relatório de Execução da Pipeline — Família 01 (RSL PRISMA)",
        "",
        f"- **Data/Hora da Execução:** `{agora}`",
        f"- **Status Geral:** **{status_geral}**",
        f"- **Tempo Total:** `{tempo_total_s:.2f}s`",
        "",
        "| Etapa | Script | Status | Duração | Comando |",
        "| :--- | :--- | :---: | :---: | :--- |",
    ]

    for r in resultados:
        linhas.append(
            f"| {r['nome']} | `{r['script']}` | {r['status']} | "
            f"`{r['duracao']}` | `{r['comando']}` |"
        )

    salvar_texto_atomico("\n".join(linhas) + "\n", RELATORIO_ORQUESTRADOR)
    print(f"[LOG] Relatório da orquestração salvo em: {RELATORIO_ORQUESTRADOR}")


def executar_etapa(
    etapa: EtapaPipeline,
    forcar_reconsulta: bool = False,
    dry_run: bool = False,
) -> tuple[bool, float, str]:
    """Executa uma etapa via subprocesso isolado usando o mesmo interpretador Python."""
    caminho_script = SCRIPTS_DIR / etapa.script
    cmd = [sys.executable, str(caminho_script), *etapa.args]

    if forcar_reconsulta and etapa.chave in {"enriquecer", "extrair_resumos"}:
        cmd.append("--forcar-reconsulta")

    cmd_str = " ".join(
        Path(p).name if p == sys.executable else p for p in cmd
    )

    if dry_run:
        print(f"[DRY-RUN] {etapa.nome}: {cmd_str}")
        return True, 0.0, cmd_str

    if not caminho_script.exists():
        print(f"[ERRO] Script não encontrado: {caminho_script}")
        return False, 0.0, cmd_str

    print(f"\n{'=' * 72}")
    print(f"EXECUTANDO: {etapa.nome}")
    print(f"COMANDO:    {cmd_str}")
    print(f"{'=' * 72}")

    inicio = time.perf_counter()
    proc = subprocess.run(cmd, cwd=str(DIRETORIO_RAIZ), check=False)
    duracao = time.perf_counter() - inicio

    sucesso = proc.returncode == 0
    return sucesso, duracao, cmd_str


def main() -> None:
    """Interpreta argumentos CLI e coordena o ciclo de vida da pipeline."""
    chaves_disponiveis = [e.chave for e in ETAPAS_FAMILIA_01]

    parser = argparse.ArgumentParser(
        description="Orquestrador da pipeline validada da Família 01 da RSL."
    )
    parser.add_argument(
        "--inicio-etapa",
        choices=chaves_disponiveis,
        default=chaves_disponiveis[0],
        help="Inicia a execução a partir da etapa especificada.",
    )
    parser.add_argument(
        "--pular",
        nargs="*",
        choices=chaves_disponiveis,
        default=[],
        help="Lista de chaves de etapas a serem ignoradas.",
    )
    parser.add_argument(
        "--offline",
        action="store_true",
        help="Pula automaticamente etapas que realizam consultas HTTP externas.",
    )
    parser.add_argument(
        "--forcar-reconsulta",
        action="store_true",
        help="Repassa --forcar-reconsulta para etapas de enriquecimento e extração.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Exibe a ordem e os comandos das etapas sem executá-los.",
    )
    args = parser.parse_args()

    idx_inicio = chaves_disponiveis.index(args.inicio_etapa)
    etapas_selecionadas = ETAPAS_FAMILIA_01[idx_inicio:]
    etapas_puladas = set(args.pular)

    resultados: list[dict[str, str]] = []
    inicio_global = time.perf_counter()
    falha_critica = False

    for etapa in etapas_selecionadas:
        if etapa.chave in etapas_puladas or (args.offline and etapa.requer_rede):
            motivo = "Pulado (--offline)" if (args.offline and etapa.requer_rede) else "Pulado (--pular)"
            print(f"[SKIP] {etapa.nome} -> {motivo}")
            resultados.append(
                {
                    "nome": etapa.nome,
                    "script": etapa.script,
                    "status": f"⏭️ {motivo}",
                    "duracao": "0.00s",
                    "comando": "—",
                }
            )
            continue

        sucesso, duracao, cmd_str = executar_etapa(
            etapa=etapa,
            forcar_reconsulta=args.forcar_reconsulta,
            dry_run=args.dry_run,
        )

        if args.dry_run:
            status_item = "🔍 Dry-Run"
        elif sucesso:
            status_item = "✅ OK"
        elif etapa.critica:
            status_item = "❌ Falha Crítica"
        else:
            status_item = "⚠️ Falha Não-Crítica"

        resultados.append(
            {
                "nome": etapa.nome,
                "script": etapa.script,
                "status": status_item,
                "duracao": f"{duracao:.2f}s",
                "comando": cmd_str,
            }
        )

        if not sucesso and etapa.critica:
            falha_critica = True
            print(
                f"\n[ABORTADO] Etapa crítica '{etapa.nome}' falhou. "
                "Pipeline interrompida para preservar integridade."
            )
            break

    tempo_total = time.perf_counter() - inicio_global
    status_geral = (
        "SIMULAÇÃO (DRY-RUN)"
        if args.dry_run
        else ("REPROVADO" if falha_critica else "CONCLUÍDO COM SUCESSO")
    )

    if not args.dry_run:
        gerar_relatorio_orquestracao(resultados, tempo_total, status_geral)

    if falha_critica:
        sys.exit(1)


if __name__ == "__main__":
    main()
