# Documentação Técnica: `enriquecer_metadados.py`

## 1. Visão Geral e Papel na Arquitetura

O script `scripts/enriquecer_metadados.py` é o **motor de recuperação e complementação automatizada de metadados bibliográficos** do pipeline RSL/PRISMA.

Ele atua sobre os registros únicos identificados na Etapa 1 (`01_identificacao_unica.csv`, com *fallback* para `01_identificacao_bruta.csv`) para preencher lacunas críticas em três campos estruturais — **`veiculo_publicacao`**, **`doi_ou_url`** e **`ano`** — gerando o dataset intermediário auditável `dados/01_identificacao_bruta_enriquecido.csv` (`01b`).

## 2. Priorização de Entrada e Preservação da Separação de Conceitos

* **Entrada Prioritária PRISMA:** O script prioriza a leitura de `dados/01_identificacao_unica.csv` (pós-deduplicação intra e inter-bases), evitando desperdício de cota de requisições e tempo de rede com referências duplicadas já descartadas. Caso a deduplicação ainda não tenha sido executada, recua automaticamente para `dados/01_identificacao_bruta.csv` (`01a`) ou aceita caminho explícito via `--entrada`.
* **Imutabilidade da Fonte Bruta:** Nenhum dado é sobrescrito em `01_identificacao_bruta.csv` ou `01_identificacao_unica.csv`. Todo o enriquecimento é materializado exclusivamente em `dados/01_identificacao_bruta_enriquecido.csv`, mantendo rastreabilidade total entre o registro coletado na base original e o metadado recuperado via API.
* **Herança Incremental (`carregar_base_enriquecimento`):** Em execuções subsequentes, o script carrega os metadados válidos já persistidos anteriormente em `01_identificacao_bruta_enriquecido.csv`, evitando reconsultar registros já resolvidos e preservando correções manuais anteriores.

## 3. Regras de Negócio de Elegibilidade e Governança

Antes de disparar qualquer consulta externa, cada registro passa por filtros determinísticos:

1. **Blacklist Protocolar (`protocolo/blacklist_enriquecimento.json`):** IDs explicitamente bloqueados pelo pesquisador (ex.: homônimos recorrentes ou documentos cinzentos sem indexação) são ignorados com registro em log.
2. **Critério de Lacuna Real:** Apenas registros com pelo menos um campo pendente são consultados:
   * `veiculo_publicacao` vazio ou contendo apenas o nome genérico do agregador (`"google scholar"`, `"scielo"`, `"capes"`, `"não informado"`);
   * `doi_ou_url` vazio ou sentinela nula (`"n/a"`, `"nan"`, `"none"`);
   * `ano` vazio ou marcado como indeterminado (`"XXXX"`).
3. **Filtro de Qualidade Mínima:** Títulos marcados com `"codificação corrompida"` ou com menos de `10` caracteres são ignorados para evitar consultas ruidosas.
4. **Cache Negativo com Assinatura (`CacheNegativo`):** Calcula um *hash* determinístico (`gerar_assinatura_registro`) sobre `titulo`, `autores`, `ano`, `veiculo_publicacao` e `doi_ou_url`. Se o registro já foi consultado sem sucesso e nenhum desses campos foi alterado manualmente desde então, o registro é pulado automaticamente (exceto quando `--forcar-reconsulta` é acionado). A persistência do cache ocorre dentro de um bloco `try ... finally` para garantir salvamento mesmo em interrupções (`Ctrl+C`).

## 4. Cascata de Fontes Bibliográficas

Para cada registro elegível, o script consulta sequencialmente até **5 fontes**, interrompendo a cascata assim que todas as lacunas do registro (`veiculo_publicacao`, `doi_ou_url`, `ano`) forem preenchidas (`falta_algo(match)`):

1. **Crossref (Busca Direta por DOI):** Se o registro já possui um DOI válido (extraído via `extrair_doi_puro()`), consulta `https://api.crossref.org/works/{doi}` com similaridade `1.0` para obter o periódico oficial e o ano de publicação.
2. **OpenAlex (`api.openalex.org/works`):** Executa até 3 estratégias progressivas de consulta (`título + sobrenome`, `título completo`, `título principal sem subtítulo`).
3. **Crossref (`api.crossref.org/works`):** Consulta bibliográfica estruturada (`query.title` e `query.author`).
4. **Semantic Scholar (`api.semanticscholar.org/graph/v1/paper/search`):** Especialmente eficaz para anais de eventos de computação/engenharia e preprints/PDFs de acesso aberto sem DOI.
5. **CORE API v3 (`api.core.ac.uk/v3/search/works`):** Ativada quando a variável de ambiente `CORE_API_KEY` está configurada, cobrindo repositórios institucionais, teses e dissertações.

*(Metadados complementares obtidos em etapas distintas da cascata são combinados via `mesclar_match()`, registrando todas as fontes que contribuíram para o registro.)*

## 5. Travas Anti-Falso Positivo (`validar_match_bibliografico`)

Para impedir a contaminação da RSL por obras homônimas ou de séries distintas, toda obra candidata retornada por busca textual precisa satisfazer **4 regras simultâneas**:

1. **Invariância de Marcadores Seriados (`extrair_marcadores_seriados`):** Bloqueia o casamento caso os títulos possuam indicadores divergentes de parte, volume, edição, capítulo, tomo ou ano embutido (ex.: *"Parte I"* vs. *"Parte II"*).
2. **Coerência Temporal ($\pm 1$ ano):** Se tanto o registro local quanto o retorno da API possuem ano de 4 dígitos, a diferença absoluta não pode ultrapassar `1` ano (tolerância necessária para publicações *Online First* vs. fascículo final).
3. **Interseção de Autoria (`extrair_sobrenomes`):** Quando ambos os lados informam autores, exige pelo menos **1 sobrenome normalizado em comum** (com $\ge 3$ caracteres).
4. **Limiar Dinâmico de Similaridade:**
   * Com confirmação de sobrenome: exige similaridade textual $\ge 80\%$ (`LIMIAR_SIMILARIDADE = 0.80`).
   * Sem possibilidade de cruzar sobrenomes (autoria ausente em um dos lados): eleva automaticamente o rigor para $\ge 92\%$ (`0.92`).

## 6. Higienização Pós-Enriquecimento e Persistência Atômica

* **Normalização Imediata:** Todos os valores recuperados das APIs passam pelas funções compartilhadas de `normalizacao_campos.py` antes de serem gravados no DataFrame:
  * `limpar_texto_bibliografico()` para `veiculo_publicacao`;
  * `normalizar_doi_ou_url()` para canonicalizar DOIs em `https://doi.org/10.xxxx/...`;
  * `normalizar_ano()` para garantir o formato estrito `YYYY`.
* **Escrita Atômica (`salvar_csv_atomico`):** O dataset `01_identificacao_bruta_enriquecido.csv` é gravado primeiro em `.csv.tmp` em `UTF-8` e substituído via `os.replace()`, protegendo a base acumulada contra corrupção por falha de disco ou interrupção de rede.

## 7. Artefato de Auditoria Gerado

Ao final da execução, gera `logs/relatorio_enriquecimento.md` contendo:

* Estatísticas da rodada (registros consultados, pulados via cache negativo, enriquecidos e pendentes);
* Tabela auditável de todos os registros enriquecidos com status da triagem (`02`), fonte(s) da API, percentual de similaridade e valores antigos $\rightarrow$ novos;
* Tabela de contingência para registros não resolvidos automaticamente, incluindo **links diretos de busca rápida no Google Scholar** para curadoria manual do pesquisador.