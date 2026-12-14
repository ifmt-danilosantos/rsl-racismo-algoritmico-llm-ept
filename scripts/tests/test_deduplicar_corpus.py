"""Testes unitários e de integração isolada para ``deduplicar_corpus.py``."""

from __future__ import annotations

import json
from pathlib import Path
import sys
from typing import Any

import pandas as pd
import pytest

_RAIZ_REPO = Path(__file__).resolve().parent.parent
_PASTA_SCRIPTS = _RAIZ_REPO / "scripts"
if str(_PASTA_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_PASTA_SCRIPTS))

from base import CodigoRetorno, ConfigGlobal  # noqa: E402
import deduplicar_corpus as dedup  # noqa: E402


def _criar_registro(
    id_ref: str,
    *,
    titulo: str = "Algorithmic Racism in Large Language Models",
    autores: str = "Silva, Ana; Souza, Bruno",
    ano: str = "2024",
    veiculo_publicacao: str = "Journal of AI Ethics",
    doi_ou_url: str = "https://doi.org/10.1000/exemplo.1",
    resumo: str = "Abstract with sufficient length to represent metadata.",
    palavras_chave: str = "llm; racism",
    base_busca: str = "Scopus",
    string_busca: str = "STR01",
    data_coleta: str = "2026-01-10",
) -> dict[str, str]:
    """Monta um registro bibliográfico completo para cenários de teste."""
    return {
        "id_ref": id_ref,
        "data_coleta": data_coleta,
        "base_busca": base_busca,
        "string_busca": string_busca,
        "titulo": titulo,
        "autores": autores,
        "ano": ano,
        "veiculo_publicacao": veiculo_publicacao,
        "doi_ou_url": doi_ou_url,
        "resumo": resumo,
        "palavras_chave": palavras_chave,
    }


def _escrever_csv_bruto(caminho: Path, registros: list[dict[str, str]]) -> Path:
    """Grava um CSV bruto em UTF-8 no diretório temporário do teste."""
    colunas = [
        "id_ref",
        "data_coleta",
        "base_busca",
        "string_busca",
        "titulo",
        "autores",
        "ano",
        "veiculo_publicacao",
        "doi_ou_url",
        "resumo",
        "palavras_chave",
    ]
    df = pd.DataFrame(registros, columns=colunas).fillna("")
    df.to_csv(caminho, index=False, encoding="utf-8")
    return caminho


def _isolar_escrita_e_schema(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> dict[str, Path]:
    """Redireciona esquema, gravações atômicas e histórico para ``tmp_path``."""
    pasta_historico = tmp_path / "dados" / ".historico"

    def _resolver_recurso(nome: str, fallback: Path | None = None, **_: Any) -> Path:
        """Resolve caminhos de recursos para arquivos temporários em ``tmp_path``."""
        mapeamento = {
            "01_identificacao_bruta": tmp_path / "01_identificacao_bruta.csv",
            "01_identificacao_unica": tmp_path / "01_identificacao_unica.csv",
            "01_deduplicacao_log": tmp_path / "01_deduplicacao_log.csv",
        }
        return mapeamento.get(nome, fallback or (tmp_path / f"{nome}.csv"))

    def _salvar_csv(
        df: pd.DataFrame, destino: Path, criar_backup: bool = True
    ) -> None:
        """Persiste o DataFrame em CSV e cria snapshot opcional em histórico."""
        destino.parent.mkdir(parents=True, exist_ok=True)
        if criar_backup and destino.exists():
            pasta_historico.mkdir(parents=True, exist_ok=True)
            snapshot = pasta_historico / f"snapshot_{destino.name}"
            snapshot.write_bytes(destino.read_bytes())
        df.to_csv(destino, index=False, encoding="utf-8")

    def _salvar_texto(
        conteudo: str, destino: Path, encoding: str = "utf-8"
    ) -> None:
        """Persiste conteúdo textual no caminho de destino em ``tmp_path``."""
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_text(conteudo, encoding=encoding)

    monkeypatch.setattr(dedup, "resolver_recurso_datapackage", _resolver_recurso)
    monkeypatch.setattr(dedup, "obter_esquema_datapackage", lambda *_: [])
    monkeypatch.setattr(dedup, "salvar_csv_atomico", _salvar_csv)
    monkeypatch.setattr(dedup, "salvar_texto_atomico", _salvar_texto)

    return {
        "bruto": tmp_path / "01_identificacao_bruta.csv",
        "unico": tmp_path / "01_identificacao_unica.csv",
        "log": tmp_path / "01_deduplicacao_log.csv",
        "relatorio": tmp_path / "relatorio_deduplicacao_prisma.md",
        "historico": pasta_historico,
    }


def test_parametros_a_partir_config_carrega_valores_customizados() -> None:
    """Verifica leitura de parâmetros de deduplicação a partir de ``ConfigGlobal``."""
    # Arrange
    cfg = ConfigGlobal.de_dicionario(
        {
            "DEDUP_SIMILARIDADE_AUTOR": "0.85",
            "DEDUP_SIMILARIDADE_TITULO_ESTRITO": "0.98",
            "DEDUP_TOLERANCIA_ANOS": "2",
            "DEDUP_TAMANHO_PREFIXO": "24",
            "DEDUP_TAMANHO_MINIMO_PREFIXO": "10",
        }
    )

    # Act
    params = dedup.ParametrosDeduplicacao.a_partir_config(cfg)

    # Assert
    assert params.limiar_sim_autor == pytest.approx(0.85)
    assert params.limiar_sim_titulo_estrito == pytest.approx(0.98)
    assert params.tolerancia_anos == 2
    assert params.tamanho_prefixo == 24
    assert params.tamanho_minimo_prefixo == 10


def test_verificar_duplicata_dois_exatos_retorna_verdadeiro() -> None:
    """Verifica correspondência exata por DOI normalizado independentemente do título."""
    # Arrange
    r1 = _criar_registro("REF001", doi_ou_url="https://doi.org/10.1234/ABC.1")
    r2 = _criar_registro(
        "REF002",
        titulo="Completely Different Title",
        doi_ou_url="10.1234/abc.1",
    )

    # Act
    eh_dup, regra, sim = dedup.verificar_duplicata(r1, r2)

    # Assert
    assert eh_dup is True
    assert regra == "DOI_EXATO"
    assert sim == pytest.approx(1.0)


def test_verificar_duplicata_dois_distintos_bloqueia_match() -> None:
    """Verifica que DOIs distintos impedem duplicação mesmo com títulos iguais."""
    # Arrange
    r1 = _criar_registro("REF001", doi_ou_url="https://doi.org/10.1234/doi-a")
    r2 = _criar_registro("REF002", doi_ou_url="https://doi.org/10.1234/doi-b")

    # Act
    eh_dup, regra, sim = dedup.verificar_duplicata(r1, r2)

    # Assert
    assert eh_dup is False
    assert regra == ""
    assert sim == pytest.approx(0.0)


def test_verificar_duplicata_marcadores_seriados_distintos_nao_duplica() -> None:
    """Verifica bloqueio de duplicata quando títulos têm partes seriadas distintas."""
    # Arrange
    r1 = _criar_registro(
        "REF001",
        titulo="Algorithmic Bias in Education - Part 1",
        doi_ou_url="",
    )
    r2 = _criar_registro(
        "REF002",
        titulo="Algorithmic Bias in Education - Part 2",
        doi_ou_url="",
    )

    # Act
    eh_dup, regra, _ = dedup.verificar_duplicata(r1, r2)

    # Assert
    assert eh_dup is False
    assert regra == ""


@pytest.mark.parametrize(
    ("ano1", "ano2", "esperado"),
    [
        ("2023", "2024", True),
        ("2020", "2024", False),
    ],
)
def test_verificar_duplicata_tolerancia_anos_com_autor_compartilhado(
    ano1: str, ano2: str, esperado: bool
) -> None:
    """Verifica aplicação da tolerância de anos quando há autoria compartilhada."""
    # Arrange
    r1 = _criar_registro(
        "REF001",
        titulo="Algorithmic Racism in Large Language Models",
        autores="Silva, Ana",
        ano=ano1,
        doi_ou_url="",
    )
    r2 = _criar_registro(
        "REF002",
        titulo="Algorithmic Racism in Large Language Models",
        autores="Ana Silva; Costa, Pedro",
        ano=ano2,
        doi_ou_url="",
    )
    params = dedup.ParametrosDeduplicacao(tolerancia_anos=1)

    # Act
    eh_dup, regra, _ = dedup.verificar_duplicata(r1, r2, params)

    # Assert
    assert eh_dup is esperado
    if esperado:
        assert regra == "TITULO_ANO_AUTOR"


def test_consolidar_clusters_desempata_por_menor_indice_em_completude_igual() -> None:
    """Verifica desempate pelo primeiro registro em caso de completude idêntica."""
    # Arrange
    resumo_comum = "Resumo com tamanho identico para desempate por indice."
    primeiro = _criar_registro(
        "REF001",
        titulo="Fairness Audits in Large Language Models",
        autores="Silva, Ana",
        ano="2024",
        veiculo_publicacao="Journal A",
        doi_ou_url="https://doi.org/10.1000/empate",
        resumo=resumo_comum,
        palavras_chave="fairness; llm",
        base_busca="Scopus",
    )
    segundo = _criar_registro(
        "REF002",
        titulo="Fairness Audits in Large Language Models",
        autores="Silva, Ana",
        ano="2024",
        veiculo_publicacao="Journal A",
        doi_ou_url="https://doi.org/10.1000/empate",
        resumo=resumo_comum,
        palavras_chave="fairness; llm",
        base_busca="OpenAlex",
    )
    registros = [primeiro, segundo]
    clusters, pares = dedup.agrupar_duplicatas(registros)

    # Act
    unicos, logs = dedup.consolidar_clusters(registros, clusters, pares)

    # Assert
    assert len(unicos) == 1
    assert unicos[0]["id_ref"] == "REF001"
    assert len(logs) == 1
    assert logs[0]["id_ref_canonico"] == "REF001"
    assert logs[0]["id_ref_duplicado"] == "REF002"


def test_agrupar_duplicatas_agrupa_transitivamente_e_consolida_canonico() -> None:
    """Verifica agrupamento transitivo, eleição do canônico e agregação de bases."""
    # Arrange
    incompleto = _criar_registro(
        "REF001",
        titulo="Bias in Generative AI Models",
        autores="",
        ano="",
        veiculo_publicacao="",
        doi_ou_url="",
        resumo="",
        palavras_chave="",
        base_busca="Scopus",
    )
    intermediario = _criar_registro(
        "REF002",
        titulo="Bias in Generative AI Models",
        autores="Lima, Carla",
        ano="2024",
        veiculo_publicacao="",
        doi_ou_url="",
        resumo="Resumo curto.",
        palavras_chave="",
        base_busca="OpenAlex",
    )
    completo = _criar_registro(
        "REF003",
        titulo="Bias in Generative AI Models",
        autores="Lima, Carla; Alves, Diego",
        ano="2024",
        veiculo_publicacao="IEEE Transactions on AI",
        doi_ou_url="https://doi.org/10.1000/bias-ai",
        resumo="Resumo detalhado com informacoes completas do estudo.",
        palavras_chave="bias; generative ai",
        base_busca="Web of Science",
    )
    registros = [incompleto, intermediario, completo]

    # Act
    clusters, pares = dedup.agrupar_duplicatas(registros)
    unicos, logs = dedup.consolidar_clusters(registros, clusters, pares)

    # Assert
    assert len(unicos) == 1
    assert len(logs) == 2
    assert unicos[0]["id_ref"] == "REF003"
    assert "Scopus" in unicos[0]["bases_encontradas"]
    assert "OpenAlex" in unicos[0]["bases_encontradas"]
    assert "Web of Science" in unicos[0]["bases_encontradas"]
    assert {item["tipo_duplicata"] for item in logs} == {"INTER_BASES"}


def test_executar_arquivo_ausente_retorna_erro_bloqueante(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Verifica retorno de ``ERRO_BLOQUEANTE`` quando o CSV de entrada inexiste."""
    # Arrange
    caminhos = _isolar_escrita_e_schema(monkeypatch, tmp_path)
    cfg = ConfigGlobal.de_dicionario({})

    # Act
    resultado = dedup.executar(
        config=cfg,
        entrada=caminhos["bruto"],
        saida=caminhos["unico"],
        log_csv=caminhos["log"],
        relatorio_md=caminhos["relatorio"],
    )

    # Assert
    assert resultado.codigo_retorno == CodigoRetorno.ERRO_BLOQUEANTE
    assert resultado.sucesso is False
    assert len(resultado.erros) == 1


def test_executar_csv_vazio_retorna_alerta_nao_bloqueante(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Verifica retorno de ``ALERTA_NAO_BLOQUEANTE`` em ``dry_run`` com CSV vazio."""
    # Arrange
    caminhos = _isolar_escrita_e_schema(monkeypatch, tmp_path)
    _escrever_csv_bruto(caminhos["bruto"], [])
    cfg = ConfigGlobal.de_dicionario({})

    # Act
    resultado = dedup.executar(
        config=cfg,
        dry_run=True,
        entrada=caminhos["bruto"],
        saida=caminhos["unico"],
        log_csv=caminhos["log"],
        relatorio_md=caminhos["relatorio"],
    )

    # Assert
    assert resultado.codigo_retorno == CodigoRetorno.ALERTA_NAO_BLOQUEANTE
    assert resultado.metricas["registros_brutos"] == 0
    assert resultado.metricas["registros_unicos"] == 0
    assert not caminhos["unico"].exists()


def test_executar_fluxo_completo_persiste_csvs_e_relatorio_markdown(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Verifica persistência de CSVs e relatório Markdown no fluxo completo."""
    # Arrange
    caminhos = _isolar_escrita_e_schema(monkeypatch, tmp_path)
    reg_a = _criar_registro(
        "REF001",
        titulo="Fairness Audits in Large Language Models",
        doi_ou_url="https://doi.org/10.1000/fair-llm",
        base_busca="Scopus",
    )
    reg_b = _criar_registro(
        "REF002",
        titulo="Fairness Audits in Large Language Models",
        doi_ou_url="https://doi.org/10.1000/fair-llm",
        base_busca="Scopus",
    )
    reg_c = _criar_registro(
        "REF003",
        titulo="Prompt Injection Risks in Enterprise Agents",
        doi_ou_url="",
        base_busca="IEEE Xplore",
    )
    _escrever_csv_bruto(caminhos["bruto"], [reg_a, reg_b, reg_c])
    cfg = ConfigGlobal.de_dicionario({})

    # Act
    resultado = dedup.executar(
        config=cfg,
        dry_run=False,
        entrada=caminhos["bruto"],
        saida=caminhos["unico"],
        log_csv=caminhos["log"],
        relatorio_md=caminhos["relatorio"],
        criar_backup=False,
    )

    # Assert
    assert resultado.codigo_retorno == CodigoRetorno.ALERTA_NAO_BLOQUEANTE
    assert resultado.metricas["registros_brutos"] == 3
    assert resultado.metricas["registros_unicos"] == 2
    assert resultado.metricas["duplicatas_removidas"] == 1
    assert resultado.metricas["duplicatas_intra_base"] == 1
    assert caminhos["unico"].exists()
    assert caminhos["log"].exists()
    assert caminhos["relatorio"].exists()

    df_unico = pd.read_csv(caminhos["unico"], dtype=str).fillna("")
    df_log = pd.read_csv(caminhos["log"], dtype=str).fillna("")
    conteudo_md = caminhos["relatorio"].read_text(encoding="utf-8")
    assert len(df_unico) == 2
    assert len(df_log) == 1
    assert df_log.loc[0, "tipo_duplicata"] == "INTRA_BASE"
    assert "Relatório Auditável de Deduplicação" in conteudo_md


def test_executar_cria_snapshot_quando_criar_backup_ativo(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Verifica criação de *snapshot* anterior quando ``criar_backup=True``."""
    # Arrange
    caminhos = _isolar_escrita_e_schema(monkeypatch, tmp_path)
    caminhos["unico"].write_text(
        "id_ref,titulo\nREF999,Versao Anterior\n", encoding="utf-8"
    )
    _escrever_csv_bruto(
        caminhos["bruto"],
        [_criar_registro("REF001", doi_ou_url="https://doi.org/10.1000/snap-1")],
    )
    cfg = ConfigGlobal.de_dicionario({})

    # Act
    resultado = dedup.executar(
        config=cfg,
        dry_run=False,
        entrada=caminhos["bruto"],
        saida=caminhos["unico"],
        log_csv=caminhos["log"],
        relatorio_md=caminhos["relatorio"],
        criar_backup=True,
    )

    # Assert
    assert resultado.sucesso is True
    snapshot_unico = caminhos["historico"] / "snapshot_01_identificacao_unica.csv"
    assert snapshot_unico.exists()
    assert "Versao Anterior" in snapshot_unico.read_text(encoding="utf-8")


def test_main_emite_json_via_cli(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Verifica execução pela CLI com ``--json`` e encerramento com código 0."""
    # Arrange
    caminhos = _isolar_escrita_e_schema(monkeypatch, tmp_path)
    _escrever_csv_bruto(
        caminhos["bruto"],
        [_criar_registro("REF001", doi_ou_url="https://doi.org/10.1000/cli-1")],
    )
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "deduplicar_corpus.py",
            "--entrada",
            str(caminhos["bruto"]),
            "--saida",
            str(caminhos["unico"]),
            "--dry-run",
            "--json",
        ],
    )

    # Act
    with pytest.raises(SystemExit) as exc_info:
        dedup.main()

    # Assert
    assert exc_info.value.code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["etapa"] == "deduplicar_corpus"
    assert payload["metricas"]["registros_unicos"] == 1
