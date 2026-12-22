from __future__ import annotations

import argparse
from pathlib import Path
import pandas as pd

COLUNAS_02 = [
    "id_ref",
    "titulo",
    "status_triagem",
    "codigo_criterio",
    "motivo_triagem",
    "observacao",
]


def carregar_csv(caminho: Path) -> pd.DataFrame:
    if not caminho.exists():
        return pd.DataFrame()
    return pd.read_csv(caminho, dtype=str, keep_default_na=False, encoding="utf-8")


def avaliar_regra_automatica(obra: pd.Series, protocolo: dict, criterios_ativos: set[str]) -> tuple[str, str, str] | None:
    """
    Retorna (status_triagem, codigo_criterio, motivo_triagem) quando houver regra segura,
    ou None para deixar como Pendente na fila do pesquisador.
    """
    # Exemplo: exclusão automática só se permitido no protocolo e critério ativo
    auto_excl = protocolo.get("permitir_auto_exclusao", "").strip().lower() in {"sim", "true", "1"}

    ano_str = obra.get("ano", "").strip()
    ano_ini = int(protocolo.get("ano_inicio", 0) or 0)
    ano_fim = int(protocolo.get("ano_fim", 9999) or 9999)

    if auto_excl and ano_str.isdigit() and "CE03" in criterios_ativos:
        ano = int(ano_str)
        if ano < ano_ini or ano > ano_fim:
            return ("Excluído", "CE03", f"Ano {ano} fora da janela {ano_ini}-{ano_fim}.")

    # Demais casos ficam para triagem humana em 02_triagem_decisao.csv
    return None


def triar_obras(base_dir: Path, id_revisao: str | None = None, dry_run: bool = False) -> pd.DataFrame:
    dados_dir = base_dir / "dados"
    df_obras = carregar_csv(dados_dir / "01_identificacao_completa.csv")
    df_decisao_atual = carregar_csv(dados_dir / "02_triagem_decisao.csv")
    df_criterios = carregar_csv(dados_dir / "00_criterios_inclusao_exclusao.csv")
    df_proto_crit = carregar_csv(dados_dir / "00_protocolo_criterios.csv")
    df_proto = carregar_csv(dados_dir / "00_protocolo_revisao.csv")

    protocolo = {}
    if not df_proto.empty:
        if id_revisao and "id_revisao" in df_proto.columns:
            sub = df_proto[df_proto["id_revisao"] == id_revisao]
            protocolo = (sub.iloc[0] if not sub.empty else df_proto.iloc[0]).to_dict()
        else:
            protocolo = df_proto.iloc[0].to_dict()

    criterios_ativos = set(df_criterios.get("codigo_criterio", pd.Series(dtype=str)))
    if not df_proto_crit.empty and "status_uso" in df_proto_crit.columns:
        ativos_proto = set(df_proto_crit[df_proto_crit["status_uso"].str.lower() == "ativo"]["codigo_criterio"])
        if ativos_proto:
            criterios_ativos &= ativos_proto

    decisoes_existentes = {}
    if not df_decisao_atual.empty:
        decisoes_existentes = {row["id_ref"]: row.to_dict() for _, row in df_decisao_atual.iterrows()}

    registros = []
    for _, obra in df_obras.iterrows():
        id_ref = obra["id_ref"].strip()
        atual = decisoes_existentes.get(id_ref)

        # Preserva decisões já trabalhadas manualmente pelo pesquisador
        if atual and atual.get("status_triagem") != "Pendente" and "AUTO:" not in atual.get("observacao", ""):
            registros.append({col: atual.get(col, "") for col in COLUNAS_02})
            continue

        resultado = avaliar_regra_automatica(obra, protocolo, criterios_ativos)
        if resultado is not None:
            status, cod_crit, motivo = resultado
            registros.append({
                "id_ref": id_ref,
                "titulo": obra.get("titulo", ""),
                "status_triagem": status,
                "codigo_criterio": cod_crit,
                "motivo_triagem": motivo,
                "observacao": "AUTO:triar_obras_criterios.py",
            })
        else:
            registros.append({
                "id_ref": id_ref,
                "titulo": obra.get("titulo", ""),
                "status_triagem": "Pendente",
                "codigo_criterio": atual.get("codigo_criterio", "N/A") if atual else "N/A",
                "motivo_triagem": atual.get("motivo_triagem", "") if atual else "",
                "observacao": atual.get("observacao", "") if atual else "",
            })

    df_out = pd.DataFrame(registros, columns=COLUNAS_02)
    if not dry_run:
        saida = dados_dir / "02_triagem_decisao.csv"
        df_out.to_csv(saida, index=False, encoding="utf-8")
    return df_out


def main() -> None:
    parser = argparse.ArgumentParser(description="Triagem inicial da família 02 a partir de 01_identificacao_completa.csv")
    parser.add_argument("--base-dir", type=Path, default=Path("."))
    parser.add_argument("--id-revisao", type=str, default=None)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    df_out = triar_obras(args.base_dir, id_revisao=args.id_revisao, dry_run=args.dry_run)
    print(df_out["status_triagem"].value_counts().to_string())


if __name__ == "__main__":
    main()