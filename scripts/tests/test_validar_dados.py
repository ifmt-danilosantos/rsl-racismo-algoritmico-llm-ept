from __future__ import annotations

import importlib.util
import logging
from pathlib import Path
import re
import sys
import types
from typing import Any
from unittest.mock import patch

import pandas as pd
import pytest


def _instalar_stub_base(raiz_tmp: Path) -> None:
    """Instala um módulo ``base`` sintético para isolar ``validar_dados.py``."""
    base_mod = types.ModuleType("base")

    class CodigoRetorno:
        OK = 0
        ALERTA_NAO_BLOQUEANTE = 2
        ERRO_BLOQUEANTE = 1

    class ConfigGlobal:
        def __init__(self, valores: dict[str, str] | None = None) -> None:
            self._valores = valores or {}

        def get_int(self, chave: str, padrao: int) -> int:
            bruto = self._valores.get(chave)
            if bruto is None:
                return padrao
            return int(bruto)

    class ResultadoEtapa:
        def __init__(
            self,
            etapa: str,
            familia: str = "all",
            dry_run: bool = False,
        ) -> None:
            self.etapa = etapa
            self.familia = familia
            self.dry_run = dry_run
            self.codigo_retorno = CodigoRetorno.ERRO_BLOQUEANTE
            self.mensagem = ""
            self.metricas: dict[str, Any] = {}
            self.alertas: list[str] = []
            self.erros: list[str] = []
            self.artefatos: list[Path] = []

        def registrar_metrica(self, chave: str, valor: Any) -> None:
            self.metricas[chave] = valor

        def registrar_alerta(self, mensagem: str) -> None:
            self.alertas.append(mensagem)

        def registrar_erro(self, mensagem: str) -> None:
            self.erros.append(mensagem)

        def registrar_artefato(self, caminho: Path) -> None:
            self.artefatos.append(caminho)

    def _salvar_atomico(texto: str, destino: Path) -> None:
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_text(texto, encoding="utf-8")

    base_mod.CONFIG = ConfigGlobal()
    base_mod.DIRETORIO_RAIZ = raiz_tmp
    base_mod.PADRAO_DOI_CRU = re.compile(r"^10\.\d{4,9}/[-._;()/:A-Za-z0-9]+$")
    base_mod.PASTA_LOGS = raiz_tmp / "logs"
    base_mod.CodigoRetorno = CodigoRetorno
    base_mod.ConfigGlobal = ConfigGlobal
    base_mod.ResultadoEtapa = ResultadoEtapa
    base_mod.carregar_datapackage = lambda: {}
    base_mod.executar_cli_etapa = lambda *args, **kwargs: None
    base_mod.limpar_texto_bibliografico = lambda texto: re.sub(r"<[^>]+>", "", texto)
    base_mod.obter_esquema_datapackage = lambda nome: []
    base_mod.obter_logger = lambda nome, familia=None: logging.getLogger(
        f"{nome}.{familia}"
    )
    base_mod.obter_restricoes_recurso = lambda nome: {}
    base_mod.registrar_separador_etapa = lambda *args, **kwargs: None
    base_mod.reparar_mojibake = lambda texto: texto.replace("Ã§", "ç").replace(
        "Ã£", "ã"
    )
    base_mod.resolver_recurso_datapackage = lambda recurso, fallback: fallback
    base_mod.salvar_texto_atomico = _salvar_atomico
    sys.modules["base"] = base_mod


@pytest.fixture
def modulo_validador(tmp_path: Path) -> types.ModuleType:
    """Carrega ``validar_dados.py`` com dependências ``base`` isoladas."""
    _instalar_stub_base(tmp_path)
    alvo = Path(__file__).resolve().parent.parent / "validar_dados.py"
    spec = importlib.util.spec_from_file_location("validar_dados", alvo)
    assert spec is not None and spec.loader is not None
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


def _popular_familia_00(pasta_dados: Path) -> None:
    """Cria CSVs mínimos válidos da Família 00."""
    (pasta_dados / "00_config_global.csv").write_text(
        "id_cfg,cfg_key,cfg_value\nCFG001,ANO_MINIMO_VALIDO,2015\n",
        encoding="utf-8",
    )
    (pasta_dados / "00_criterios_inclusao_exclusao.csv").write_text(
        "codigo_criterio,tipo,descricao\nINC01,Inclusao,Estudo empirico\n",
        encoding="utf-8",
    )
    (pasta_dados / "00_base_busca.csv").write_text(
        "base_busca,nome_base\nSCOPUS,Scopus\n",
        encoding="utf-8",
    )
    (pasta_dados / "00_string_busca.csv").write_text(
        "string_busca,expressao_booleana\nSTR01,(LLM OR agent)\n",
        encoding="utf-8",
    )


def _popular_repositorio_completo_valido(pasta_dados: Path) -> None:
    """Cria um repositório completo (00 a 04) íntegro."""
    _popular_familia_00(pasta_dados)
    (pasta_dados / "01_identificacao_bruta.csv").write_text(
        "id_ref,base_busca,string_busca,titulo,autores,resumo,ano,origem_dados\n"
        "REF001,SCOPUS,STR01,Titulo valido,Autor A,Resumo limpo,2023,Online\n",
        encoding="utf-8",
    )
    (pasta_dados / "01_identificacao_unica.csv").write_text(
        "id_ref,titulo,ano\nREF001,Titulo valido,2023\n",
        encoding="utf-8",
    )
    (pasta_dados / "01_deduplicacao_log.csv").write_text(
        "id_ref_duplicado,id_ref_canonico,motivo\n,REF001,sem_duplicata\n",
        encoding="utf-8",
    )
    (pasta_dados / "02_triagem_decisao.csv").write_text(
        "id_ref,status_triagem,codigo_criterio\nREF001,Aprovado,INC01\n",
        encoding="utf-8",
    )
    (pasta_dados / "03_elegibilidade_eixos_tematicos.csv").write_text(
        "id_ref,decisao_elegibilidade,status_elegibilidade,eixo_tematico\n"
        "REF001,Incluir,Aprovado,Eixo 1\n",
        encoding="utf-8",
    )
    (pasta_dados / "04_corpus_final_extracao.csv").write_text(
        "id_ref,achado_principal\nREF001,Resultado relevante\n",
        encoding="utf-8",
    )


@pytest.mark.parametrize(
    ("alvo", "esperado"),
    [
        ("00", {"00"}),
        ("02", {"00", "01", "02"}),
        ("04", {"00", "01", "02", "03", "04"}),
        ("all", {"00", "01", "02", "03", "04"}),
    ],
)
def test_familias_ativas_escopo_valido_retorna_conjunto_cumulativo(
    modulo_validador: types.ModuleType,
    alvo: str,
    esperado: set[str],
) -> None:
    """Verifica escopo cumulativo para famílias válidas e 'all'."""
    obtido = modulo_validador.familias_ativas(alvo)

    assert obtido == esperado


def test_familias_ativas_familia_invalida_levanta_value_error(
    modulo_validador: types.ModuleType,
) -> None:
    """Verifica erro explícito quando a família alvo não existe."""
    with pytest.raises(ValueError, match="Família alvo inválida"):
        modulo_validador.familias_ativas("99")


def test_validar_config_global_linha_invalida_registra_erro(
    modulo_validador: types.ModuleType,
) -> None:
    """Verifica detecção de id_cfg fora do padrão e cfg_value vazio."""
    df = pd.DataFrame(
        [{"id_cfg": "INVALIDO", "cfg_key": "CHAVE_OK", "cfg_value": ""}]
    )
    erros: list[str] = []

    modulo_validador.validar_config_global(df, erros)

    assert len(erros) == 2
    assert any("`id_cfg` inválido" in item for item in erros)
    assert any("`cfg_value` vazio" in item for item in erros)


def test_validar_familia_00_chaves_duplicadas_registra_erro(
    modulo_validador: types.ModuleType,
) -> None:
    """Verifica detecção de código de critério duplicado e expressão vazia."""
    df_crit = pd.DataFrame(
        [
            {"codigo_criterio": "INC01"},
            {"codigo_criterio": "INC01"},
        ]
    )
    df_bases = pd.DataFrame([{"base_busca": "SCOPUS"}])
    df_strings = pd.DataFrame(
        [{"string_busca": "STR01", "expressao_booleana": "   "}]
    )
    erros: list[str] = []

    codigos, bases, strings = modulo_validador.validar_familia_00(
        df_crit, df_bases, df_strings, erros
    )

    assert codigos == {"INC01"}
    assert bases == {"SCOPUS"}
    assert strings == {"STR01"}
    assert any("duplicadas em `00_criterios_inclusao_exclusao.csv`" in e for e in erros)
    assert any("`expressao_booleana` vazia" in e for e in erros)


def test_validar_regras_identificacao_bruta_base_orfa_e_mojibake_classifica_corretamente(
    modulo_validador: types.ModuleType,
) -> None:
    """Verifica erro para base órfã e aviso para mojibake e ano fora da janela."""
    df_01 = pd.DataFrame(
        [
            {
                "id_ref": "REF001",
                "base_busca": "BASE_INEXISTENTE",
                "string_busca": "STR01",
                "titulo": "AÃ§Ã£o em saÃºde",
                "autores": "Silva",
                "resumo": "Resumo",
                "ano": "1990",
                "origem_dados": "Online",
            }
        ]
    )
    erros: list[str] = []
    avisos: list[str] = []

    contagem = modulo_validador.validar_regras_identificacao_bruta(
        df_01=df_01,
        bases_validas={"SCOPUS"},
        strings_validas={"STR01"},
        pos_enriquecimento=False,
        ano_minimo=2000,
        ano_maximo=2026,
        erros=erros,
        avisos=avisos,
    )

    assert contagem["Online"] == 1
    assert any("Violação de chave estrangeira" in item for item in erros)
    assert any("mojibake" in item for item in avisos)
    assert any("fora da janela 2000–2026" in item for item in avisos)


def test_validar_familia_02_duplicado_na_triagem_registra_erro(
    modulo_validador: types.ModuleType,
) -> None:
    """Verifica bloqueio quando ID removido na deduplicação aparece na triagem."""
    df_02 = pd.DataFrame(
        [
            {
                "id_ref": "REF002",
                "status_triagem": "Excluído",
                "codigo_criterio": "EXC01",
            }
        ]
    )
    erros: list[str] = []
    avisos: list[str] = []

    metricas = modulo_validador.validar_familia_02(
        df_02=df_02,
        ids_base_canonica={"REF001"},
        ids_duplicados_log={"REF002"},
        codigos_validos={"EXC01"},
        pos_enriquecimento=True,
        erros=erros,
        avisos=avisos,
    )

    assert metricas == {"excluidos": 1, "pendentes": 0}
    assert any("Registros duplicados" in item for item in erros)


def test_validar_familia_03_e_04_divergencia_e_orfaos_registram_erros(
    modulo_validador: types.ModuleType,
) -> None:
    """Verifica inconsistências entre triagem aprovada, elegibilidade e corpus final."""
    df_02 = pd.DataFrame(
        [
            {"id_ref": "REF001", "status_triagem": "Aprovado"},
            {"id_ref": "REF002", "status_triagem": "Aprovado"},
        ]
    )
    df_03 = pd.DataFrame([{"id_ref": "REF001"}])
    df_04 = pd.DataFrame([{"id_ref": "REF999"}])
    erros: list[str] = []

    m03 = modulo_validador.validar_familia_03(df_03, df_02, erros)
    m04 = modulo_validador.validar_familia_04(df_04, df_03, erros)

    assert m03 == {"total_03": 1}
    assert m04 == {"total_04": 1}
    assert any("Divergência entre 'Aprovado'" in item for item in erros)
    assert any("ausentes em `03_elegibilidade`" in item for item in erros)


def test_executar_dry_run_nao_grava_relatorio_e_retorna_metricas(
    modulo_validador: types.ModuleType,
    tmp_path: Path,
) -> None:
    """Verifica execução simulada em memória sem persistir relatório no disco."""
    pasta_dados = tmp_path / "dados_teste"
    pasta_dados.mkdir(parents=True)
    _popular_repositorio_completo_valido(pasta_dados)
    relatorio = tmp_path / "logs" / "relatorio_validacao.md"

    with patch.object(modulo_validador, "carregar_datapackage", return_value={}):
        resultado = modulo_validador.executar(
            config=modulo_validador.ConfigGlobal({"ANO_MINIMO_VALIDO": "2000"}),
            dry_run=True,
            diretorio_dados=str(pasta_dados),
            familia="all",
            caminho_relatorio=relatorio,
        )

    assert resultado.codigo_retorno == modulo_validador.CodigoRetorno.ALERTA_NAO_BLOQUEANTE
    assert resultado.metricas["total_04"] == 1
    assert not relatorio.exists()


def test_executar_persistindo_relatorio_registra_artefato_e_conteudo(
    modulo_validador: types.ModuleType,
    tmp_path: Path,
) -> None:
    """Verifica gravação atômica do relatório quando dry_run é falso."""
    pasta_dados = tmp_path / "dados_ok"
    pasta_dados.mkdir(parents=True)
    _popular_repositorio_completo_valido(pasta_dados)
    relatorio = tmp_path / "logs" / "relatorio_validacao.md"

    with patch.object(modulo_validador, "carregar_datapackage", return_value={}):
        resultado = modulo_validador.executar(
            config=modulo_validador.ConfigGlobal(),
            dry_run=False,
            diretorio_dados=str(pasta_dados),
            familia="00",
            caminho_relatorio=relatorio,
        )

    assert relatorio.is_file()
    assert relatorio in resultado.artefatos
    assert "00_config_global.csv" in relatorio.read_text(encoding="utf-8")


def test_validar_repositorio_encerra_com_codigo_esperado(
    modulo_validador: types.ModuleType,
    tmp_path: Path,
) -> None:
    """Verifica wrapper legado encerrando via SystemExit com código de retorno."""
    pasta_dados = tmp_path / "dados_vazio"
    pasta_dados.mkdir(parents=True)
    relatorio = tmp_path / "logs" / "relatorio_validacao.md"

    with (
        patch.object(modulo_validador, "ARQUIVO_LOG", relatorio),
        patch.object(modulo_validador, "carregar_datapackage", return_value={}),
        pytest.raises(SystemExit) as exc_info,
    ):
        modulo_validador.validar_repositorio(
            diretorio_dados=str(pasta_dados),
            familia="00",
            pos_enriquecimento=False,
        )

    assert exc_info.value.code == int(modulo_validador.CodigoRetorno.ERRO_BLOQUEANTE)
