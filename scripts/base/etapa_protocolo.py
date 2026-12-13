"""Contrato padrão (Protocol) e estruturas de retorno para etapas do pipeline RSL.

Padroniza a assinatura de execução, os códigos de saída e a emissão de
métricas estruturadas para todos os scripts das famílias 01 a 04:
    - Assinatura uniforme: ``executar(config: ConfigGlobal, dry_run: bool = False) -> ResultadoEtapa``
    - Códigos de retorno padronizados:
        * ``0`` (``SUCESSO``): Etapa concluída sem pendências críticas.
        * ``1`` (``ERRO_BLOQUEANTE``): Falha estrutural ou violação de contrato
          que impede o prosseguimento seguro do pipeline.
        * ``2`` (``ALERTA_NAO_BLOQUEANTE``): Etapa concluída com avisos,
          pendências de revisão humana ou lacunas parciais.
    - Telemetria unificada (``ResultadoEtapa``) pronta para consolidação em
      relatórios Markdown e no ``ManifestoExecucao``.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import IntEnum
from pathlib import Path
import sys
import time
import traceback
from typing import Any, Protocol, runtime_checkable

from .config_global import CONFIG, ConfigGlobal
from .logger import obter_logger


class CodigoRetorno(IntEnum):
    """Códigos de saída padronizados para etapas do pipeline PRISMA."""

    SUCESSO = 0
    ERRO_BLOQUEANTE = 1
    ALERTA_NAO_BLOQUEANTE = 2


@dataclass
class ResultadoEtapa:
    """Envelope estruturado de métricas, diagnósticos e status de uma etapa."""

    etapa: str
    familia: str = "01"
    codigo_retorno: CodigoRetorno = CodigoRetorno.SUCESSO
    mensagem: str = "Etapa concluída com sucesso."
    dry_run: bool = False
    duracao_segundos: float = 0.0
    metricas: dict[str, int | float | str | bool] = field(default_factory=dict)
    alertas: list[str] = field(default_factory=list)
    erros: list[str] = field(default_factory=list)
    artefatos_gerados: list[str] = field(default_factory=list)
    executado_em: str = field(
        default_factory=lambda: datetime.now(timezone.utc).strftime(
            "%Y-%m-%dT%H:%M:%SZ"
        )
    )

    @property
    def sucesso(self) -> bool:
        """Indica se a etapa concluiu sem erro bloqueante (código 0 ou 2)."""
        return self.codigo_retorno in (
            CodigoRetorno.SUCESSO,
            CodigoRetorno.ALERTA_NAO_BLOQUEANTE,
        )

    @property
    def status_textual(self) -> str:
        """Retorna rótulo legível correspondente ao ``codigo_retorno``."""
        mapa = {
            CodigoRetorno.SUCESSO: "SUCESSO",
            CodigoRetorno.ERRO_BLOQUEANTE: "ERRO_BLOQUEANTE",
            CodigoRetorno.ALERTA_NAO_BLOQUEANTE: "ALERTA_NAO_BLOQUEANTE",
        }
        return mapa.get(CodigoRetorno(self.codigo_retorno), "DESCONHECIDO")

    def registrar_metrica(
        self, chave: str, valor: int | float | str | bool
    ) -> None:
        """Adiciona ou atualiza uma métrica quantitativa da etapa."""
        self.metricas[chave] = valor

    def registrar_alerta(
        self, texto: str, promover_codigo: bool = True
    ) -> None:
        """Registra um aviso não-bloqueante e opcionalmente ajusta o código para 2."""
        self.alertas.append(texto)
        if (
            promover_codigo
            and self.codigo_retorno == CodigoRetorno.SUCESSO
        ):
            self.codigo_retorno = CodigoRetorno.ALERTA_NAO_BLOQUEANTE

    def registrar_erro(self, texto: str) -> None:
        """Registra um erro bloqueante e define o código de retorno como 1."""
        self.erros.append(texto)
        self.codigo_retorno = CodigoRetorno.ERRO_BLOQUEANTE

    def registrar_artefato(self, caminho: Path | str) -> None:
        """Registra o caminho de um arquivo produzido/atualizado pela etapa."""
        caminho_str = str(caminho)
        if caminho_str not in self.artefatos_gerados:
            self.artefatos_gerados.append(caminho_str)

    def to_dict(self) -> dict[str, Any]:
        """Serializa o resultado para dicionário compatível com JSON/Manifesto."""
        return {
            "etapa": self.etapa,
            "familia": self.familia,
            "codigo_retorno": int(self.codigo_retorno),
            "status": self.status_textual,
            "mensagem": self.mensagem,
            "dry_run": self.dry_run,
            "duracao_segundos": round(self.duracao_segundos, 3),
            "executado_em": self.executado_em,
            "metricas": dict(self.metricas),
            "alertas": list(self.alertas),
            "erros": list(self.erros),
            "artefatos_gerados": list(self.artefatos_gerados),
        }

    def formatar_resumo_markdown(self) -> str:
        """Gera bloco Markdown padronizado para relatórios consolidados."""
        icone = {
            CodigoRetorno.SUCESSO: "✅",
            CodigoRetorno.ALERTA_NAO_BLOQUEANTE: "⚠️",
            CodigoRetorno.ERRO_BLOQUEANTE: "❌",
        }.get(CodigoRetorno(self.codigo_retorno), "•")

        modo = " *(DRY-RUN)*" if self.dry_run else ""
        linhas = [
            f"### {icone} `{self.etapa}` (Família {self.familia}){modo}",
            "",
            f"- **Status:** `{self.status_textual}` (código `{int(self.codigo_retorno)}`)",
            f"- **Duração:** `{self.duracao_segundos:.2f}s`",
            f"- **Mensagem:** {self.mensagem}",
        ]

        if self.metricas:
            linhas.append("- **Métricas:**")
            for k, v in self.metricas.items():
                linhas.append(f"  - `{k}`: `{v}`")

        if self.alertas:
            linhas.append("- **Alertas:**")
            for alerta in self.alertas:
                linhas.append(f"  - {alerta}")

        if self.erros:
            linhas.append("- **Erros:**")
            for erro in self.erros:
                linhas.append(f"  - {erro}")

        return "\n".join(linhas)


@runtime_checkable
class EtapaPipeline(Protocol):
    """Protocolo estrutural que todo módulo/etapa do pipeline deve satisfazer."""

    def executar(
        self, config: ConfigGlobal, dry_run: bool = False
    ) -> ResultadoEtapa:
        """Executa a etapa do pipeline e retorna métricas estruturadas."""
        ...


class FuncaoEtapa(Protocol):
    """Assinatura funcional equivalente para funções ``executar`` de módulos."""

    def __call__(
        self, config: ConfigGlobal, dry_run: bool = False
    ) -> ResultadoEtapa:
        ...
 

def invocar_etapa_segura(
    fn_executar: FuncaoEtapa,
    *,
    etapa: str,
    familia: str = "01",
    config: ConfigGlobal | None = None,
    dry_run: bool = False,
) -> ResultadoEtapa:
    """Executa uma função ``executar`` medindo tempo e capturando falhas inesperadas.

    Garante que qualquer exceção não tratada seja convertida em um
    ``ResultadoEtapa`` com ``CodigoRetorno.ERRO_BLOQUEANTE (1)``, preservando
    a rastreabilidade no relatório consolidado.
    """
    cfg = config if config is not None else CONFIG
    inicio = time.perf_counter()

    try:
        resultado = fn_executar(cfg, dry_run=dry_run)
        if resultado.duracao_segundos <= 0.0:
            resultado.duracao_segundos = time.perf_counter() - inicio
        resultado.dry_run = dry_run
        return resultado
    except Exception as exc:
        duracao = time.perf_counter() - inicio
        res_erro = ResultadoEtapa(
            etapa=etapa,
            familia=familia,
            codigo_retorno=CodigoRetorno.ERRO_BLOQUEANTE,
            mensagem=f"Falha não tratada ({type(exc).__name__}): {exc}",
            dry_run=dry_run,
            duracao_segundos=duracao,
        )
        res_erro.registrar_erro(f"{type(exc).__name__}: {exc}")
        res_erro.registrar_metrica(
            "traceback_resumido", traceback.format_exc().splitlines()[-1]
        )
        return res_erro

def invocar_etapa_segura(
    fn_executar: FuncaoEtapa,
    *,
    etapa: str,
    familia: str = "01",
    config: ConfigGlobal | None = None,
    dry_run: bool = False,
) -> ResultadoEtapa:
    """Executa uma função ``executar`` medindo tempo e capturando falhas inesperadas.

    Garante que qualquer exceção não tratada seja convertida em um
    ResultadoEtapa`` com ``CodigoRetorno.ERRO_BLOQUEANTE (1)``, preservando
    a rastreabilidade no relatório consolidado.
    """
    cfg = config if config is not None else CONFIG
    inicio = time.perf_counter()

    try:
        resultado = fn_executar(cfg, dry_run=dry_run)
        if resultado.duracao_segundos <= 0.0:
            resultado.duracao_segundos = time.perf_counter() - inicio
        resultado.dry_run = dry_run
        return resultado
    except Exception as exc:
        duracao = time.perf_counter() - inicio
        logger = obter_logger(etapa, familia=familia)
        logger.exception(
            "Exceção não tratada na etapa '%s' (família %s).", etapa, familia
        )
        res_erro = ResultadoEtapa(
            etapa=etapa,
            familia=familia,
            codigo_retorno=CodigoRetorno.ERRO_BLOQUEANTE,
            mensagem=f"Falha não tratada ({type(exc).__name__}): {exc}",
            dry_run=dry_run,
            duracao_segundos=duracao,
        )
        res_erro.registrar_erro(f"{type(exc).__name__}: {exc}")
        res_erro.registrar_metrica(
            "traceback_resumido", traceback.format_exc().splitlines()[-1]
        )
        return res_erro


def executar_cli_etapa(
    fn_executar: FuncaoEtapa,
    *,
    etapa: str,
    familia: str = "01",
    dry_run: bool = False,
    emitir_json: bool = False,
    config: ConfigGlobal | None = None,
) -> None:
    """Ponto de entrada CLI padronizado para encerrar o processo com o código correto."""
    import json

    resultado = invocar_etapa_segura(
        fn_executar,
        etapa=etapa,
        familia=familia,
        config=config,
        dry_run=dry_run,
    )

    if emitir_json:
        print(json.dumps(resultado.to_dict(), ensure_ascii=False, indent=2))
    else:
        print(
            f"[{resultado.status_textual}] Etapa '{resultado.etapa}' "
            f"(código={int(resultado.codigo_retorno)}, "
            f"duração={resultado.duracao_segundos:.2f}s): {resultado.mensagem}"
        )

    sys.exit(int(resultado.codigo_retorno))
