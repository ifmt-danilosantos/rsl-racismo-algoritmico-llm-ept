import os
import re
import unicodedata
from collections import Counter, defaultdict
import pandas as pd
import nltk
from nltk.corpus import stopwords

# Configuração de caminhos e URL fallback
CAMINHO_LOCAL = os.path.join("dados", "01_identificacao_bruta.csv")
URL_REMOTA = "https://raw.githubusercontent.com/ifmt-danilosantos/rsl-racismo-algoritmico-llm-ept/refs/heads/main/dados/01_identificacao_bruta.csv"
ARQUIVO_SAIDA = os.path.join("report", "relatorio_identificacao_bruta.md")


def remover_acentos(texto: str) -> str:
    nfkd = unicodedata.normalize("NFKD", texto)
    return "".join([c for c in nfkd if not unicodedata.combining(c)])


# Stopwords básicas (PT/EN/ES) separadas e unificadas para limpeza e detecção de idioma
nltk.download("stopwords", quiet=True)
SW_PT = {remover_acentos(w.lower()) for w in stopwords.words("portuguese")}
SW_EN = {remover_acentos(w.lower()) for w in stopwords.words("english")}
SW_ES = {remover_acentos(w.lower()) for w in stopwords.words("spanish")}
STOPWORDS = SW_PT | SW_EN | SW_ES


def formatar_ano(valor) -> str:
    if pd.isna(valor) or str(valor).strip() == "":
        return "Não informado"
    try:
        return str(int(float(valor)))
    except ValueError:
        return str(valor).strip()


def normalizar_titulo(texto: str) -> str:
    texto_limpo = remover_acentos(str(texto).lower())
    return re.sub(r"[^a-z0-9\s]", "", texto_limpo).strip()


def detectar_idioma_titulo(titulo: str) -> str:
    tokens = re.findall(r"\b[a-zA-ZÀ-ÿ]{2,}\b", str(titulo).lower())
    tokens_norm = [remover_acentos(t) for t in tokens]
    if not tokens_norm:
        return "Indeterminado"

    es_exclusivos = {"del", "los", "las", "una", "unos", "unas", "sobre", "desde", "hacia", "en", "el"} - SW_PT
    pt_exclusivos = {"dos", "das", "uma", "uns", "umas", "nao", "sao", "sobre", "entre", "no", "na", "nos", "nas", "ao", "aos"} - SW_ES

    score_pt = sum(1 for t in tokens_norm if t in SW_PT) + sum(2 for t in tokens_norm if t in pt_exclusivos)
    score_en = sum(1 for t in tokens_norm if t in SW_EN)
    score_es = sum(1 for t in tokens_norm if t in SW_ES) + sum(2 for t in tokens_norm if t in es_exclusivos)

    scores = {"Português": score_pt, "Inglês": score_en, "Espanhol": score_es}
    melhor_idioma, maior_score = max(scores.items(), key=lambda x: x[1])
    return melhor_idioma if maior_score > 0 else "Indeterminado"


def carregar_dados() -> pd.DataFrame:
    if os.path.exists(CAMINHO_LOCAL):
        df = pd.read_csv(CAMINHO_LOCAL, encoding="utf-8")
    else:
        df = pd.read_csv(URL_REMOTA, encoding="utf-8")
    
    # Padronização de nulos e tipos
    df["ano_fmt"] = df["ano"].apply(formatar_ano)
    df["veiculo_publicacao"] = df["veiculo_publicacao"].fillna("Não informado").astype(str).str.strip()
    df["motivo_exclusao"] = df["motivo_exclusao"].fillna("N/A (Aprovado)").astype(str).str.strip()
    df["motivo_exclusao"] = df["motivo_exclusao"].replace({"": "N/A (Aprovado)"})
    df["tem_link"] = df["doi_ou_url"].notna() & (df["doi_ou_url"].astype(str).str.strip() != "")
    df["idioma_estimado"] = df["titulo"].apply(detectar_idioma_titulo)
    df["titulo_norm"] = df["titulo"].apply(normalizar_titulo)
    return df


def tabela_md(headers: list, rows: list) -> str:
    linhas = [
        "| " + " | ".join(str(h).replace("|", "\\|") for h in headers) + " |",
        "| " + " | ".join(["---"] * len(headers)) + " |"
    ]
    for r in rows:
        linhas.append("| " + " | ".join(str(x).replace("|", "\\|") for x in r) + " |")
    return "\n".join(linhas) + "\n\n"

##################################
def classificar_tipologia_documental(veiculo: str) -> str:
  v_norm = remover_acentos(str(veiculo).lower()).strip()

  if not v_norm or v_norm in {"google scholar", "scielo", "nao informado"}:
    return "Não identificado (Metadado genérico da base)"

  # 1. Eventos científicos
  if any(
      k in v_norm
      for k in [
          "anais",
          "congresso",
          "seminario",
          "encontro",
          "simposio",
          "reuniao",
          "conference",
          "proceedings",
          "seurs",
          "educere",
          "intercom",
      ]
  ):
    return "Anais de Eventos / Conferências"

  # 2. Trabalhos acadêmicos (TCC, Dissertação, Tese)
  if any(
      k in v_norm
      for k in [
          "tcc",
          "tesis",
          "tese",
          "dissertacao",
          "monografia",
          "especializacao",
      ]
  ):
    return "Trabalhos de Conclusão / Teses / Dissertações"

  # 3. Livros, capítulos ou relatórios técnicos
  if any(
      k in v_norm
      for k in [
          "editora",
          "livros",
          "technical report",
          "lab.",
          "comunicacao ao servico do cidadao",
      ]
  ):
    return "Livros, Capítulos ou Relatórios Técnicos"

  # 4. Periódicos científicos explícitos
  if any(
      k in v_norm
      for k in [
          "revista",
          "journal",
          "cadernos",
          "caderno",
          "boletim",
          "bolema",
          "avaliacao",
          "educacao & sociedade",
          "texto livre",
          "contemporanea",
          "estudos e pesquisas",
          "debater a europa",
          "sala 8",
          "pesquisa e praticas",
          "odeere",
          "praxis educacional",
          "periferia",
          "e-mosaicos",
          "o social em questao",
          "holos",
          "rev.",
          "dialogos e diversidade",
          "confluencias",
          "estudos de literatura",
          "encitec",
          "muiraquita",
          "visioni",
          "teoria e pratica",
          "arquivos",
          "investigaciones",
          "linguagens",
          "pracs",
          "tempo e argumento",
          "comunicacao & educacao",
          "sapientiae",
          "interscienceplace",
          "quaderns-e",
          "psicoperspectivas",
          "cahiers",
          "linhas criticas",
          "jurnal",
          "acta scientiarum",
          "eccos",
          "fronteiras",
          "simbiotica",
          "curriculo sem fronteiras",
          "lengua y sociedad",
          "prometeica",
      ]
  ):
    return "Periódicos Científicos"

  # 5. Repositórios institucionais ou afiliações sem indicação de periódico
  if any(
      k in v_norm
      for k in [
          "universidade",
          "pucrs",
          "unisales",
          "ifpr",
          "high school",
          "deped",
      ]
  ):
    return "Repositórios Institucionais / Outros"

  return "Outros / Não classificado"


def extrair_tokens_validos(serie_titulos: pd.Series) -> Counter:
  contador = Counter()
  for titulo in serie_titulos.dropna():
    tokens = re.findall(r"\b[a-zA-ZÀ-ÿ]{3,}\b", str(titulo).lower())
    for t in tokens:
      t_norm = remover_acentos(t)
      if t_norm not in STOPWORDS and t not in STOPWORDS:
        contador[t] += 1
  return contador


def gerar_secoes_avancadas(df: pd.DataFrame) -> str:
  linhas = []

  # Garante colunas auxiliares normalizadas
  df = df.copy()
  df["tem_link"] = df["doi_ou_url"].notna() & (
      df["doi_ou_url"].astype(str).str.strip() != ""
  )
  df["tipologia_doc"] = df["veiculo_publicacao"].apply(
      classificar_tipologia_documental
  )

  # =========================================================================
  # 24. Eficiência e Precisão das Strings de Busca
  # =========================================================================
  linhas.append(
      "## 24. Eficiência e Precisão das Strings de Busca (Taxa de"
      " Aproveitamento)"
  )
  linhas.append(
      "| String de Busca | Recuperados (n) | Aprovados (n) | Excluídos (n) |"
      " Taxa de Precisão (%) |"
  )
  linhas.append("| --- | --- | --- | --- | --- |")

  resumo_str = (
      df.groupby("string_busca")
      .agg(
          total=("id_ref", "count"),
          aprovados=("status_triagem", lambda s: (s == "Aprovado").sum()),
          excluidos=("status_triagem", lambda s: (s == "Excluído").sum()),
      )
      .reset_index()
  )
  resumo_str["precisao"] = (resumo_str["aprovados"] / resumo_str["total"]) * 100
  resumo_str = resumo_str.sort_values(
      by=["precisao", "aprovados"], ascending=False
  )

  for _, r in resumo_str.iterrows():
    linhas.append(
        f"| {r['string_busca']} | {r['total']} | {r['aprovados']} |"
        f" {r['excluidos']} | {r['precisao']:.2f}% |"
    )
  linhas.append("")

  # =========================================================================
  # 25. Tipologia Documental Estimada vs. Resultado da Triagem
  # =========================================================================
  linhas.append(
      "## 25. Tipologia Documental Estimada por Veículo de Publicação"
  )
  linhas.append(
      "| Tipologia Documental | Total (n) | % do Corpus | Aprovado | Excluído |"
      " Excl. por Tipo Inválido |"
  )
  linhas.append("| --- | --- | --- | --- | --- | --- |")

  total_geral = len(df)
  resumo_tipo = (
      df.groupby("tipologia_doc")
      .agg(
          total=("id_ref", "count"),
          aprovados=("status_triagem", lambda s: (s == "Aprovado").sum()),
          excluidos=("status_triagem", lambda s: (s == "Excluído").sum()),
          tipo_inv=(
              "motivo_exclusao",
              lambda s: (s == "Tipo de documento inválido").sum(),
          ),
      )
      .reset_index()
      .sort_values(by="total", ascending=False)
  )

  for _, r in resumo_tipo.iterrows():
    pct = (r["total"] / total_geral) * 100
    linhas.append(
        f"| {r['tipologia_doc']} | {r['total']} | {pct:.2f}% |"
        f" {r['aprovados']} | {r['excluidos']} | {r['tipo_inv']} |"
    )
  linhas.append("")

  # =========================================================================
  # 26. Análise Semântica Comparativa: Termos em Aprovados vs. Excluídos
  # =========================================================================
  linhas.append(
      "## 26. Comparativo de Frequência Lexical: Obras Aprovadas vs. Excluídas"
      " (Top 15)"
  )
  top_aprov = extrair_tokens_validos(
      df[df["status_triagem"] == "Aprovado"]["titulo"]
  ).most_common(15)
  top_excl = extrair_tokens_validos(
      df[df["status_triagem"] == "Excluído"]["titulo"]
  ).most_common(15)

  linhas.append(
      "| Posição | Termo (Aprovados) | Freq. | Termo (Excluídos) | Freq. |"
  )
  linhas.append("| --- | --- | --- | --- | --- |")
  for i in range(15):
    p_ap, f_ap = top_aprov[i] if i < len(top_aprov) else ("-", 0)
    p_ex, f_ex = top_excl[i] if i < len(top_excl) else ("-", 0)
    linhas.append(f"| {i+1}º | {p_ap} | {f_ap} | {p_ex} | {f_ex} |")
  linhas.append("")

  # =========================================================================
  # 27. Impacto da Disponibilidade de Link (DOI/URL) na Triagem
  # =========================================================================
  linhas.append("## 27. Impacto da Disponibilidade de DOI/URL na Triagem")
  linhas.append(
      "| Disponibilidade de Link | Total (n) | Aprovado (n) | Excluído (n) |"
      " Taxa de Aprovação (%) |"
  )
  linhas.append("| --- | --- | --- | --- | --- |")

  for flag, rotulo in [(True, "Com DOI ou URL"), (False, "Sem DOI ou URL")]:
    sub = df[df["tem_link"] == flag]
    tot = len(sub)
    apr = (sub["status_triagem"] == "Aprovado").sum()
    exc = (sub["status_triagem"] == "Excluído").sum()
    taxa = (apr / tot * 100) if tot > 0 else 0.0
    linhas.append(f"| {rotulo} | {tot} | {apr} | {exc} | {taxa:.2f}% |")
  linhas.append("")

  # =========================================================================
  # 28. Concentração e Dispersão de Veículos (Lei de Bradford e Aprovados)
  # =========================================================================
  linhas.append(
      "## 28. Dispersão Bibliométrica e Veículos das Obras Aprovadas"
  )
  contagem_veiculos = df["veiculo_publicacao"].fillna("Não informado").value_counts()
  total_veiculos = len(contagem_veiculos)
  veiculos_unicos = (contagem_veiculos == 1).sum()
  pct_unicos = (veiculos_unicos / total_veiculos) * 100

  linhas.append(
      f"* **Total de veículos distintos identificados:** {total_veiculos}"
  )
  linhas.append(
      f"* **Veículos com apenas 1 obra (zona de dispersão):** {veiculos_unicos}"
      f" ({pct_unicos:.2f}%)"
  )
  linhas.append(
      "* **Veículos com 2 ou mais obras (núcleo de concentração):**"
      f" {total_veiculos - veiculos_unicos} ({100 - pct_unicos:.2f}%)\n"
  )

  linhas.append("### Veículos das Obras Aprovadas na Triagem (n = 25)")
  linhas.append("| Veículo de Publicação | Obras Aprovadas (n) | IDs |")
  linhas.append("| --- | --- | --- |")

  df_apr = df[df["status_triagem"] == "Aprovado"].copy()
  df_apr["veiculo_clean"] = df_apr["veiculo_publicacao"].fillna("Não informado")
  agrup_apr = (
      df_apr.groupby("veiculo_clean")
      .agg(
          qtd=("id_ref", "count"),
          ids=("id_ref", lambda s: ", ".join(sorted(s))),
      )
      .reset_index()
      .sort_values(by=["qtd", "veiculo_clean"], ascending=[False, True])
  )

  for _, r in agrup_apr.iterrows():
    linhas.append(f"| {r['veiculo_clean']} | {r['qtd']} | {r['ids']} |")
  linhas.append("")

  return "\n".join(linhas)


########################

def gerar_relatorio():
    df = carregar_dados()
    total = len(df)
    md = [
        "# Relatório Analítico: Identificação Bruta (PRISMA)\n",
        f"**Total de registros analisados:** {total} obras (`01_identificacao_bruta.csv`)\n\n"
    ]

    # 1. base_busca: absoluto e percentual
    md.append("## 1. Distribuição por Base de Busca (`base_busca`)\n")
    s_base = df["base_busca"].value_counts()
    rows = [[k, v, f"{(v / total * 100):.2f}%"] for k, v in s_base.items()]
    md.append(tabela_md(["Base de Busca", "Obras (n)", "Percentual (%)"], rows))

    # 2. string_busca: absoluto e percentual
    md.append("## 2. Distribuição por String de Busca (`string_busca`)\n")
    s_str = df["string_busca"].value_counts()
    rows = [[k, v, f"{(v / total * 100):.2f}%"] for k, v in s_str.items()]
    md.append(tabela_md(["String de Busca", "Obras (n)", "Percentual (%)"], rows))

    # 3. base_busca x string_busca
    md.append("## 3. Strings com Obras Identificadas por Base de Busca\n")
    ct_base_str = pd.crosstab(df["base_busca"], df["string_busca"])
    for base, row in ct_base_str.iterrows():
        ativas = [f"{col} ({val})" for col, val in row.items() if val > 0]
        md.append(f"* **{base}:** {', '.join(ativas)}\n")
    md.append("\n")

    # 4. Frequência de palavras nos títulos
    md.append("## 4. Frequência das Palavras nos Títulos (Top 30)\n")
    contador_palavras = Counter()
    for titulo in df["titulo"].dropna():
        tokens = re.findall(r"\b[a-zA-ZÀ-ÿ0-9-]{2,}\b", str(titulo).lower())
        tokens_filtrados = [
            t for t in tokens
            if remover_acentos(t) not in STOPWORDS and not t.isdigit()
        ]
        contador_palavras.update(tokens_filtrados)
    rows = [[palavra, freq] for palavra, freq in contador_palavras.most_common(30)]
    md.append(tabela_md(["Palavra", "Frequência"], rows))

    # 5. Obras que compartilham o mesmo autor
    md.append("## 5. Autores com Múltiplas Obras no Conjunto\n")
    mapa_autores = defaultdict(list)
    for _, row in df.iterrows():
        if pd.isna(row["autores"]):
            continue
        autores_lista = [a.strip() for a in str(row["autores"]).split(";") if a.strip()]
        for autor in autores_lista:
            mapa_autores[autor].append(f"{row['id_ref']} ({row['ano_fmt']})")
    
    autores_recorrentes = {k: v for k, v in mapa_autores.items() if len(v) > 1}
    autores_ordenados = sorted(autores_recorrentes.items(), key=lambda x: (-len(x[1]), x[0]))
    if autores_ordenados:
        rows = [[autor, len(obras), ", ".join(obras)] for autor, obras in autores_ordenados]
        md.append(tabela_md(["Autor(a)", "Qtd.", "Obras (ID e Ano)"], rows))
    else:
        md.append("Nenhum autor compartilhado encontrado.\n\n")

    # 6. Obras por ano
    md.append("## 6. Quantitativo de Obras por Ano de Publicação\n")
    s_ano = df["ano_fmt"].value_counts().sort_index()
    rows = [[k, v, f"{(v / total * 100):.2f}%"] for k, v in s_ano.items()]
    md.append(tabela_md(["Ano", "Obras (n)", "Percentual (%)"], rows))

    # 7. string_busca x ano
    md.append("## 7. Anos de Publicação por String de Busca\n")
    ct_str_ano = pd.crosstab(df["ano_fmt"], df["string_busca"]).sort_index()
    headers = ["Ano"] + list(ct_str_ano.columns) + ["Total"]
    rows = []
    for ano, r in ct_str_ano.iterrows():
        rows.append([ano] + list(r.values) + [r.sum()])
    md.append(tabela_md(headers, rows))

    # 8. base_busca x ano
    md.append("## 8. Anos de Publicação por Base de Busca\n")
    ct_base_ano = pd.crosstab(df["ano_fmt"], df["base_busca"]).sort_index()
    headers = ["Ano"] + list(ct_base_ano.columns) + ["Total"]
    rows = []
    for ano, r in ct_base_ano.iterrows():
        rows.append([ano] + list(r.values) + [r.sum()])
    md.append(tabela_md(headers, rows))

    # 9. veiculo_publicacao
    md.append("## 9. Veículos de Publicação Identificados\n")
    s_veic = df["veiculo_publicacao"].value_counts()
    rows = [[k, v] for k, v in s_veic.items()]
    md.append(tabela_md(["Veículo de Publicação", "Obras (n)"], rows))

    # 10. string_busca x veiculo_publicacao
    md.append("## 10. Veículos de Publicação por String de Busca\n")
    for string_b, grupo in df.groupby("string_busca"):
        md.append(f"### {string_b} (n = {len(grupo)})\n")
        cont = grupo["veiculo_publicacao"].value_counts()
        rows = [[k, v] for k, v in cont.items()]
        md.append(tabela_md(["Veículo de Publicação", "Obras (n)"], rows))

    # 11. base_busca x veiculo_publicacao
    md.append("## 11. Veículos de Publicação por Base de Busca\n")
    for base_b, grupo in df.groupby("base_busca"):
        md.append(f"### {base_b} (n = {len(grupo)})\n")
        cont = grupo["veiculo_publicacao"].value_counts()
        rows = [[k, v] for k, v in cont.items()]
        md.append(tabela_md(["Veículo de Publicação", "Obras (n)"], rows))

    # 12. doi_ou_url geral
    md.append("## 12. Disponibilidade de Link de Acesso (`doi_ou_url`)\n")
    com_link = int(df["tem_link"].sum())
    sem_link = total - com_link
    rows = [
        ["Com DOI ou URL", com_link, f"{(com_link / total * 100):.2f}%"],
        ["Sem DOI ou URL", sem_link, f"{(sem_link / total * 100):.2f}%"]
    ]
    md.append(tabela_md(["Situação", "Obras (n)", "Percentual (%)"], rows))

    # 13. string_busca x doi_ou_url
    md.append("## 13. Disponibilidade de DOI/URL por String de Busca\n")
    rows = []
    for string_b, grupo in df.groupby("string_busca"):
        c_link = int(grupo["tem_link"].sum())
        s_link = len(grupo) - c_link
        pct = (c_link / len(grupo) * 100) if len(grupo) else 0
        rows.append([string_b, len(grupo), c_link, s_link, f"{pct:.2f}%"])
    md.append(tabela_md(["String de Busca", "Total", "Com Link", "Sem Link", "% Com Link"], rows))

    # 14. base_busca x doi_ou_url
    md.append("## 14. Disponibilidade de DOI/URL por Base de Busca\n")
    rows = []
    for base_b, grupo in df.groupby("base_busca"):
        c_link = int(grupo["tem_link"].sum())
        s_link = len(grupo) - c_link
        pct = (c_link / len(grupo) * 100) if len(grupo) else 0
        rows.append([base_b, len(grupo), c_link, s_link, f"{pct:.2f}%"])
    md.append(tabela_md(["Base de Busca", "Total", "Com Link", "Sem Link", "% Com Link"], rows))

    # 15. status_triagem geral
    md.append("## 15. Resultado Geral da Triagem (`status_triagem`)\n")
    s_status = df["status_triagem"].value_counts()
    rows = [[k, v, f"{(v / total * 100):.2f}%"] for k, v in s_status.items()]
    md.append(tabela_md(["Status", "Obras (n)", "Percentual (%)"], rows))

    # 16. string_busca x status_triagem
    md.append("## 16. Status da Triagem por String de Busca\n")
    ct_str_st = pd.crosstab(df["string_busca"], df["status_triagem"])
    headers = ["String de Busca"] + list(ct_str_st.columns) + ["Total"]
    rows = [[idx] + list(r.values) + [r.sum()] for idx, r in ct_str_st.iterrows()]
    md.append(tabela_md(headers, rows))

    # 17. base_busca x status_triagem
    md.append("## 17. Status da Triagem por Base de Busca\n")
    ct_base_st = pd.crosstab(df["base_busca"], df["status_triagem"])
    headers = ["Base de Busca"] + list(ct_base_st.columns) + ["Total"]
    rows = [[idx] + list(r.values) + [r.sum()] for idx, r in ct_base_st.iterrows()]
    md.append(tabela_md(headers, rows))
  
    # 18. motivo_exclusao
    md.append("## 18. Motivos de Exclusão (motivo_exclusao)\n")
    df_excluidos = df[df["status_triagem"] == "Excluído"]
    total_exc = len(df_excluidos)
    df_exc = df_excluidos
    tot_exc = len(df_exc)
    s_mot = df_excluidos["motivo_exclusao"].value_counts()
    rows = [[k, v, f"{(v / total_exc * 100):.2f}%"] for k, v in s_mot.items()]
    md.append(tabela_md(["Motivo de Exclusão", "Obras (n)", "% sobre Excluídos"], rows))

    # Garante que df_exc, tot_exc e qtd_autores existam independentemente das seções anteriores
    df_exc = df[df["status_triagem"] == "Excluído"]
    tot_exc = len(df_exc)
    if "qtd_autores" not in df.columns:
        df["qtd_autores"] = df["autores"].fillna("").apply(
            lambda x: len([a.strip() for a in str(x).split(";") if a.strip()])
        )

    # 19. Cruzamento String de Busca x Motivo de Exclusão
    md.append("## 19. Motivos de Exclusão por String de Busca\n")
    if tot_exc > 0:
        ct_str_mot = pd.crosstab(df_exc["string_busca"], df_exc["motivo_exclusao"])
        headers = ["String de Busca"] + list(ct_str_mot.columns) + ["Total Excluídos"]
        rows = [[sb] + list(r.values) + [r.sum()] for sb, r in ct_str_mot.iterrows()]
        md.append(tabela_md(headers, rows))

    # 20. Evolução Temporal da Triagem (Ano x Status)
    md.append("## 20. Evolução Temporal da Triagem (Ano × Status)\n")
    ct_ano_st = pd.crosstab(df["ano_fmt"], df["status_triagem"]).sort_index()
    for col in ["Aprovado", "Excluído"]:
        if col not in ct_ano_st.columns:
            ct_ano_st[col] = 0
    rows = []
    for ano, r in ct_ano_st.iterrows():
        tot_a = r["Aprovado"] + r["Excluído"]
        taxa = (r["Aprovado"] / tot_a * 100) if tot_a else 0
        rows.append([ano, r["Aprovado"], r["Excluído"], tot_a, f"{taxa:.2f}%"])
    md.append(tabela_md(["Ano", "Aprovado", "Excluído", "Total", "Taxa de Aprovação"], rows))

    # 21. Estimativa de Idioma dos Títulos
    md.append("## 21. Distribuição Estimada por Idioma do Título\n")
    ct_idioma = pd.crosstab(df["idioma_estimado"], df["status_triagem"])
    for col in ["Aprovado", "Excluído"]:
        if col not in ct_idioma.columns:
            ct_idioma[col] = 0
    rows = []
    for idioma, r in ct_idioma.iterrows():
        tot_i = r["Aprovado"] + r["Excluído"]
        rows.append([idioma, tot_i, f"{(tot_i / total * 100):.2f}%", r["Aprovado"], r["Excluído"]])
    md.append(tabela_md(["Idioma Estimado", "Total (n)", "% do Corpus", "Aprovado", "Excluído"], rows))

    # 22. Perfil de Coautoria
    md.append("## 22. Perfil de Coautoria e Tamanho das Equipes\n")
    media_aut = df["qtd_autores"].mean()
    mediana_aut = df["qtd_autores"].median()
    max_aut = int(df["qtd_autores"].max())
    md.append(f"* **Média de autores por obra:** {media_aut:.2f}\n")
    md.append(f"* **Mediana de autores por obra:** {mediana_aut:.1f}\n")
    md.append(f"* **Número máximo de autores em uma obra:** {max_aut}\n\n")

    def categorizar_autoria(n: int) -> str:
        if n == 0:
            return "Não informado"
        if n == 1:
            return "Autoria única (1 autor)"
        if n <= 3:
            return "Coautoria pequena (2 a 3 autores)"
        return "Coautoria ampliada (4 ou mais autores)"

    df["faixa_autoria"] = df["qtd_autores"].apply(categorizar_autoria)
    s_aut = df["faixa_autoria"].value_counts()
    rows = [[k, v, f"{(v / total * 100):.2f}%"] for k, v in s_aut.items()]
    md.append(tabela_md(["Configuração de Autoria", "Obras (n)", "Percentual (%)"], rows))

    # 23. Diagnóstico de Qualidade dos Metadados e Anomalias
    md.append("## 23. Diagnóstico de Qualidade dos Metadados (Auditoria Técnica)\n")
    veiculos_genericos = df[df["veiculo_publicacao"].isin(["Google Scholar", "SciELO", "CAPES", "Não informado"])]
    sem_ano = df[df["ano_fmt"] == "Não informado"]
    duplicados_titulo = df[df.duplicated(subset=["titulo_norm"], keep=False)].sort_values("titulo_norm")

    rows_diag = [
        ["Veículo genérico (nome da base ou não informado)", len(veiculos_genericos), f"{(len(veiculos_genericos) / total * 100):.2f}%"],
        ["Ano de publicação ausente", len(sem_ano), f"{(len(sem_ano) / total * 100):.2f}%"],
        ["Registros com títulos idênticos/duplicados no conjunto", len(duplicados_titulo), f"{(len(duplicados_titulo) / total * 100):.2f}%"],
    ]
    md.append(tabela_md(["Indicador de Qualidade", "Registros (n)", "% do Total"], rows_diag))

    if not duplicados_titulo.empty:
        md.append("### Detalhamento de Títulos Duplicados Detectados\n")
        rows_dup = [
            [r["id_ref"], r["titulo"], r["ano_fmt"], r["status_triagem"], r["motivo_exclusao"]]
            for _, r in duplicados_titulo.iterrows()
        ]
        md.append(tabela_md(["ID", "Título", "Ano", "Status", "Motivo de Exclusão"], rows_dup))

    # relatório avançado
    md.append("\n" + gerar_secoes_avancadas(df))
    
    # Salvar arquivo
    os.makedirs(os.path.dirname(ARQUIVO_SAIDA), exist_ok=True)
    with open(ARQUIVO_SAIDA, "w", encoding="utf-8") as f:
        f.writelines(md)
    print(f"Relatório gerado com sucesso em: {ARQUIVO_SAIDA}")

if __name__ == "__main__":
    gerar_relatorio()

