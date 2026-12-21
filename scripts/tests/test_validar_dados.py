"""Testes unitários e de integração isolada para ``validar_dados.py``."""

from __future__ import annotations

import importlib.util
from pathlib import Path
import re
import sys
import types
from typing import Any
from unittest.mock import patch

import pandas as pd
import pytest


def _reparar_mojibake_stub(texto: str) -> str:
    """Repara mojibake simples (UTF-8 lido como latin-1/cp1252) no stub.

    Args:
        texto: Cadeia de caracteres potencialmente corrompida.

    Returns:
        Texto corrigido quando a conversão é reversível ou o original.
    """
    if not texto:
        return texto
    for encoding in ("latin-1", "cp1252"):
        try:
            corrigido = texto.encode(encoding).decode("utf-8")
        except (UnicodeEncodeError, UnicodeDecodeError):
            continue
        if corrigido != texto:
            return corrigido
    return texto


def _instalar_stub_base(tmp_path: Path) -> types.ModuleType:
    """Instala um módulo stub ``base`` isolado em ``sys.modules`` para o teste.

    Args:
        tmp_path: Diretório temporário base isolado pelo ``pytest``.

    Returns:
        Módulo stub ``base`` configurado para execução offline.
    """
    stub = types.ModuleType("base")

    class _ConfigGlobal:
        """Dublê de configuração global compatível com ``get_int``."""

        def __init__(self, dados: dict[str, Any] | None = None) -> None:
            """Inicializa o dublê com pares chave-valor opcionais."""
            self._dados: dict[str, Any] = dict(dados) if dados else {}

        def get_int(self, chave: str, padrao: int = 0) -> int:
            """Retorna inteiro convertido da configuração ou o valor padrão."""
            valor = self._dados.get(chave, padrao)
            try:
                return int(valor)
            except (TypeError, ValueError):
                return padrao

    stub.CONFIG = _ConfigGlobal()
    stub.ConfigGlobal = _ConfigGlobal
    stub.DIRETORIO_RAIZ = tmp_path
    stub.PASTA_LOGS = tmp_path / "logs"
    stub.PASTA_LOGS.mkdir(parents=True, exist_ok=True)
    stub.SENTINELAS_NULAS = frozenset(
        {"", "na", "n/a", "none", "null", "nan", "nat", "-"}
    )
    stub.PADRAO_DOI_CRU = re.compile(
        r"^(?:https?://(?:dx\.)?doi\.org/|doi:\s*)?(10\.\d{4,9}/\S+)$",
        re.IGNORECASE,
    )
    stub.PASTA_DADOS = tmp_path / "dados"
    stub.PASTA_DADOS.mkdir(parents=True, exist_ok=True)

    class _ProtocoloError(ValueError):
        """Erro de governança de protocolo no stub."""

        def __init__(self, message: str, *, codigo: str = "PROTOCOLO_INVALIDO") -> None:
            super().__init__(message)
            self.codigo = codigo

    stub.ProtocoloError = _ProtocoloError
    stub.resolver_protocolo_ativo = lambda *_args, **_kwargs: None

    class _CodigoRetorno:
        """Códigos de retorno padrão das etapas do pipeline."""

        SUCESSO = 0
        ERRO_BLOQUEANTE = 1
        ALERTA_NAO_BLOQUEANTE = 2

    class _ResultadoEtapa:
        """Envelope de resultado da etapa para testes isolados."""

        def __init__(
            self,
            etapa: str,
            familia: str,
            dry_run: bool = False,
        ) -> None:
            """Inicializa métricas, alertas, erros e artefatos da etapa."""
            self.etapa = etapa
            self.familia = familia
            self.dry_run = dry_run
            self.codigo_retorno = _CodigoRetorno.SUCESSO
            self.mensagem = ""
            self.metricas: dict[str, object] = {}
            self.alertas: list[str] = []
            self.erros: list[str] = []
            self.artefatos: list[Path] = []

        def registrar_metrica(self, chave: str, valor: object) -> None:
            """Armazena uma métrica da execução."""
            self.metricas[chave] = valor

        def registrar_alerta(self, alerta: str) -> None:
            """Registra um alerta não bloqueante."""
            self.alertas.append(alerta)

        def registrar_erro(self, erro: str) -> None:
            """Registra um erro de auditoria."""
            self.erros.append(erro)

        def registrar_artefato(self, caminho: Path) -> None:
            """Registra um artefato salvo em disco."""
            self.artefatos.append(caminho)

    def _extrair_doi_puro(valor: str) -> str:
        """Extrai DOI puro quando o texto corresponde ao padrão esperado."""
        texto = str(valor).strip()
        match = stub.PADRAO_DOI_CRU.match(texto)
        return match.group(1).strip() if match else ""

    def _normalizar_doi_ou_url(valor: str) -> str:
        """Converte DOI válido para URL ``https://doi.org/...``."""
        doi = _extrair_doi_puro(valor)
        return f"https://doi.org/{doi.lower()}" if doi else str(valor).strip()

    def _limpar_texto_bibliografico(texto: str) -> str:
        """Remove marcações HTML simples e normaliza espaços."""
        sem_tags = re.sub(r"<[^>]+>", "", str(texto))
        return " ".join(sem_tags.split())

    def _resolver_recurso_stub(_recurso: str, fallback: str | Path) -> Path:
        """Resolve recurso a partir de ``fallback`` ou ``DIRETORIO_RAIZ/dados``."""
        caminho_fallback = Path(fallback)
        if caminho_fallback.exists():
            return caminho_fallback
        candidato_dados = stub.DIRETORIO_RAIZ / "dados" / caminho_fallback.name
        if candidato_dados.exists():
            return candidato_dados
        return caminho_fallback

    def _salvar_texto_atomico(conteudo: str, destino: Path) -> None:
        """Salva o conteúdo textual criando diretórios pais se necessário."""
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_text(conteudo, encoding="utf-8")

    stub.CodigoRetorno = _CodigoRetorno
    stub.ResultadoEtapa = _ResultadoEtapa
    stub.carregar_datapackage = lambda: {}
    stub.executar_cli_etapa = lambda fn, **_kwargs: fn(stub.CONFIG, False)
    stub.extrair_doi_puro = _extrair_doi_puro
    stub.limpar_texto_bibliografico = _limpar_texto_bibliografico
    stub.normalizar_doi_ou_url = _normalizar_doi_ou_url
    stub.obter_esquema_datapackage = lambda _recurso: []
    stub.obter_logger = lambda *_args, **_kwargs: types.SimpleNamespace(
        info=lambda *_a, **_kw: None,
        warning=lambda *_a, **_kw: None,
        error=lambda *_a, **_kw: None,
        debug=lambda *_a, **_kw: None,
    )
    stub.obter_restricoes_recurso = lambda _recurso: {}
    stub.registrar_separador_etapa = lambda *_args, **_kwargs: None
    stub.reparar_mojibake = _reparar_mojibake_stub
    stub.resolver_recurso_datapackage = _resolver_recurso_stub
    stub.salvar_texto_atomico = _salvar_texto_atomico
    sys.modules["base"] = stub
    return stub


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


def test_config_global_stub_retorna_inteiro_e_fallback(
    tmp_path: Path,
) -> None:
    """Valida que ``ConfigGlobal`` no stub converte inteiros e aplica padrão."""
    # Arrange
    stub = _instalar_stub_base(tmp_path)
    cfg = stub.ConfigGlobal({"ANO_MINIMO_VALIDO": "2005", "INVALIDO": "abc"})

    # Act
    minimo = cfg.get_int("ANO_MINIMO_VALIDO", 2000)
    fallback = cfg.get_int("INVALIDO", 2026)

    # Assert
    assert minimo == 2005
    assert fallback == 2026


def test_reparar_mojibake_stub_corrige_utf8_decodificado_como_latin1() -> None:
    """Valida que ``_reparar_mojibake_stub`` restaura caracteres acentuados."""
    # Arrange
    texto_corrompido = "AÃ§Ã£o em saÃºde"

    # Act
    corrigido = _reparar_mojibake_stub(texto_corrompido)

    # Assert
    assert corrigido == "Ação em saúde"


def test_instalar_stub_base_expoe_sentinelas_nulas_para_importacao(
    modulo_validador: types.ModuleType,
) -> None:
    """Valida que ``SENTINELAS_NULAS`` está disponível no módulo carregado."""
    # Arrange
    esperado = "n/a"

    # Act
    sentinelas = modulo_validador.SENTINELAS_NULAS

    # Assert
    assert esperado in sentinelas


def _popular_familia_00(pasta_dados: Path) -> None:
    """Cria CSVs mínimos válidos da Família 00."""
    (pasta_dados / "00_config_global.csv").write_text(
        "id_cfg,cfg_key,cfg_value\nCFG001,ANO_MINIMO_VALIDO,2015\n",
        encoding="utf-8",
    )
    (pasta_dados / "00_protocolo_revisao.csv").write_text(
        "id_revisao,titulo_revisao,ano_inicio,ano_fim,idiomas_permitidos,permitir_auto_exclusao,status_protocolo\n"
        "REV001,Revisao teste,2015,2026,pt|en|es,false,ativo\n",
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
    (pasta_dados / "00_protocolo_strings.csv").write_text(
        "id_revisao,id_string,status_uso\n"
        "REV001,STR01,ativa\n",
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
    # Arrange / Act
    obtido = modulo_validador.familias_ativas(alvo)

    # Assert
    assert obtido == esperado


def test_familias_ativas_familia_invalida_levanta_value_error(
    modulo_validador: types.ModuleType,
) -> None:
    """Verifica erro explícito quando a família alvo não existe."""
    # Arrange / Act / Assert
    with pytest.raises(ValueError, match="Família alvo inválida"):
        modulo_validador.familias_ativas("99")


def test_validar_config_global_linha_invalida_registra_erro(
    modulo_validador: types.ModuleType,
) -> None:
    """Verifica detecção de id_cfg fora do padrão e cfg_value vazio."""
    # Arrange
    df = pd.DataFrame(
        [{"id_cfg": "INVALIDO", "cfg_key": "CHAVE_OK", "cfg_value": ""}]
    )
    erros: list[str] = []

    # Act
    modulo_validador.validar_config_global(df, erros)

    # Assert
    assert len(erros) == 2
    assert any("`id_cfg` inválido" in item for item in erros)
    assert any("`cfg_value` vazio" in item for item in erros)


def test_validar_familia_00_chaves_duplicadas_registra_erro(
    modulo_validador: types.ModuleType,
) -> None:
    """Verifica detecção de código de critério duplicado e expressão vazia."""
    # Arrange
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

    # Act
    codigos, bases, strings = modulo_validador.validar_familia_00(
        df_crit, df_bases, df_strings, erros
    )

    # Assert
    assert codigos == {"INC01"}
    assert bases == {"SCOPUS"}
    assert strings == {"STR01"}
    assert any(
        "duplicadas em `00_criterios_inclusao_exclusao.csv`" in e for e in erros
    )
    assert any("`expressao_booleana` vazia" in e for e in erros)


def test_validar_regras_identificacao_bruta_base_orfa_e_mojibake_classifica_corretamente(
    modulo_validador: types.ModuleType,
) -> None:
    """Verifica erro para base órfã e aviso para mojibake e ano fora da janela."""
    # Arrange
    df_01 = pd.DataFrame(
        [
            {
                "id_ref": "REF001",
                "id_base": "BASE_INEXISTENTE",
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

    # Act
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

    # Assert
    assert contagem["Online"] == 1
    assert any("Violação de chave estrangeira" in item for item in erros)
    assert any("mojibake" in item for item in avisos)
    assert any("fora da janela 2000–2026" in item for item in avisos)


def test_validar_familia_02_duplicado_na_triagem_registra_erro(
    modulo_validador: types.ModuleType,
) -> None:
    """Verifica bloqueio quando ID removido na deduplicação aparece na triagem."""
    # Arrange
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

    # Act
    metricas = modulo_validador.validar_familia_02(
        df_02=df_02,
        ids_base_canonica={"REF001"},
        ids_duplicados_log={"REF002"},
        codigos_validos={"EXC01"},
        pos_enriquecimento=True,
        erros=erros,
        avisos=avisos,
    )

    # Assert
    assert metricas == {"excluidos": 1, "pendentes": 0}
    assert any("Registros duplicados" in item for item in erros)


def test_validar_familia_03_e_04_divergencia_e_orfaos_registram_erros(
    modulo_validador: types.ModuleType,
) -> None:
    """Verifica inconsistências entre triagem aprovada, elegibilidade e corpus final."""
    # Arrange
    df_02 = pd.DataFrame(
        [
            {"id_ref": "REF001", "status_triagem": "Aprovado"},
            {"id_ref": "REF002", "status_triagem": "Aprovado"},
        ]
    )
    df_03 = pd.DataFrame([{"id_ref": "REF001"}])
    df_04 = pd.DataFrame([{"id_ref": "REF999"}])
    erros: list[str] = []

    # Act
    m03 = modulo_validador.validar_familia_03(df_03, df_02, erros)
    m04 = modulo_validador.validar_familia_04(df_04, df_03, erros)

    # Assert
    assert m03 == {"total_03": 1}
    assert m04 == {"total_04": 1}
    assert any("Divergência entre 'Aprovado'" in item for item in erros)
    assert any("ausentes em `03_elegibilidade`" in item for item in erros)


def test_executar_dry_run_nao_grava_relatorio_e_retorna_metricas(
    modulo_validador: types.ModuleType,
    tmp_path: Path,
) -> None:
    """Verifica execução simulada em memória sem persistir relatório no disco."""
    # Arrange
    pasta_dados = tmp_path / "dados_teste"
    pasta_dados.mkdir(parents=True)
    _popular_repositorio_completo_valido(pasta_dados)
    relatorio = tmp_path / "logs" / "relatorio_validacao.md"

    # Act
    with patch.object(modulo_validador, "carregar_datapackage", return_value={}):
        resultado = modulo_validador.executar(
            config=modulo_validador.ConfigGlobal({"ANO_MINIMO_VALIDO": "2000"}),
            dry_run=True,
            diretorio_dados=str(pasta_dados),
            familia="all",
            caminho_relatorio=relatorio,
        )

    # Assert
    assert resultado.codigo_retorno == modulo_validador.CodigoRetorno.ALERTA_NAO_BLOQUEANTE
    assert resultado.metricas["total_04"] == 1
    assert not relatorio.exists()


def test_executar_persistindo_relatorio_registra_artefato_e_conteudo(
    modulo_validador: types.ModuleType,
    tmp_path: Path,
) -> None:
    """Verifica gravação atômica do relatório quando dry_run é falso."""
    # Arrange
    pasta_dados = tmp_path / "dados_ok"
    pasta_dados.mkdir(parents=True)
    _popular_repositorio_completo_valido(pasta_dados)
    relatorio = tmp_path / "logs" / "relatorio_validacao.md"

    # Act
    with patch.object(modulo_validador, "carregar_datapackage", return_value={}):
        resultado = modulo_validador.executar(
            config=modulo_validador.ConfigGlobal(),
            dry_run=False,
            diretorio_dados=str(pasta_dados),
            familia="00",
            caminho_relatorio=relatorio,
        )

    # Assert
    assert relatorio.is_file()
    assert relatorio in resultado.artefatos
    assert "00_config_global.csv" in relatorio.read_text(encoding="utf-8")


def test_executar_com_config_invalida_retorna_erro_bloqueante(
    modulo_validador: types.ModuleType,
    tmp_path: Path,
) -> None:
    """Verifica que ``executar`` retorna ``ERRO_BLOQUEANTE`` com CSV inválido."""
    # Arrange
    pasta_dados = tmp_path / "dados_executar_invalido"
    pasta_dados.mkdir(parents=True)
    _popular_familia_00(pasta_dados)
    (pasta_dados / "00_config_global.csv").write_text(
        "id_cfg,cfg_key,cfg_value\nINVALIDO,CHAVE_OK,\n",
        encoding="utf-8",
    )
    relatorio = tmp_path / "logs" / "relatorio_erro.md"

    # Act
    with patch.object(modulo_validador, "carregar_datapackage", return_value={}):
        resultado = modulo_validador.executar(
            config=modulo_validador.ConfigGlobal(),
            dry_run=True,
            diretorio_dados=str(pasta_dados),
            familia="00",
            caminho_relatorio=relatorio,
        )

    # Assert
    assert resultado.codigo_retorno == modulo_validador.CodigoRetorno.ERRO_BLOQUEANTE
    assert len(resultado.erros) >= 2


def test_validar_repositorio_encerra_com_codigo_esperado(
    modulo_validador: types.ModuleType,
    tmp_path: Path,
) -> None:
    """Verifica wrapper legado encerrando via SystemExit com ``ERRO_BLOQUEANTE``."""
    # Arrange
    pasta_dados = tmp_path / "dados_invalido"
    pasta_dados.mkdir(parents=True)
    _popular_familia_00(pasta_dados)
    (pasta_dados / "00_config_global.csv").write_text(
        "id_cfg,cfg_key,cfg_value\nINVALIDO,CHAVE_OK,\n",
        encoding="utf-8",
    )
    relatorio = tmp_path / "logs" / "relatorio_validacao.md"

    # Act / Assert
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
