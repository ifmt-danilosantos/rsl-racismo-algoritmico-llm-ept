from __future__ import annotations

from pathlib import Path
import pandas as pd
import pytest

import normalizar_csv as mod_norm


@pytest.mark.parametrize(
    ("bruto", "esperado"),
    [
        ("ref_7", "REF007"),
        ("REF012", "REF012"),
        ("", ""),
    ],
)
def test_padronizar_id_ref_formatos_esperados(bruto: str, esperado: str) -> None:
    # Arrange & Act
    resultado = mod_norm.padronizar_id_ref(bruto)

    # Assert
    assert resultado == esperado


def test_ler_csv_robusto_encoding_invalido_levanta_value_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Arrange
    arquivo = tmp_path / "invalido.csv"
    arquivo.write_text("col1,col2\n", encoding="utf-8")

    def _raise_decode(*args: object, **kwargs: object) -> pd.DataFrame:
        raise UnicodeDecodeError("utf-8", b"\xff", 0, 1, "invalid start byte")

    monkeypatch.setattr(mod_norm.pd, "read_csv", _raise_decode)

    # Act & Assert
    with pytest.raises(ValueError, match="Não foi possível decodificar"):
        mod_norm.ler_csv_robusto(arquivo)


def test_normalizar_arquivo_dry_run_nao_persiste_em_disco(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Arrange
    csv_path = tmp_path / "01_identificacao_bruta.csv"
    csv_path.write_text("id_ref,ano\nref_3,2022.0\n", encoding="utf-8")
    chamadas_salvar: list[Path] = []

    def _fake_salvar(df: pd.DataFrame, destino: Path, criar_backup: bool = True) -> None:
        chamadas_salvar.append(destino)

    monkeypatch.setattr(mod_norm, "salvar_csv_atomico", _fake_salvar)

    # Act
    res = mod_norm.normalizar_arquivo(
        "01_identificacao_bruta.csv",
        {"01_identificacao_bruta.csv": ["id_ref", "ano"]},
        pasta_dados=tmp_path,
        dry_run=True,
    )

    # Assert
    assert res["registros"] == 1
    assert chamadas_salvar == []
