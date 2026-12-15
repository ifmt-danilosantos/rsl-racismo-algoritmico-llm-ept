# Documentação Técnica: `deduplicar_corpus.py`

## 1. Visão Geral e Papel na Arquitetura

O módulo `scripts/deduplicar_corpus.py` é a etapa executável do pipeline da Revisão Sistemática da Literatura (RSL / protocolo PRISMA) responsável por consolidar `dados/01_identificacao_bruta.csv` (`01_identificacao_bruta`) em `dados/01_identificacao_unica.csv` (`01_identificacao_unica`), eliminando duplicatas intra-base e inter-bases antes da triagem.

Na arquitetura do projeto (`scripts/`), o script:

* Integra-se ao pacote `base` (`base/__init__.py`) para normalização bibliográfica, similaridade lexical, resolução de caminhos via `datapackage.json`, escrita atômica (`salvar_csv_atomico` e `salvar_texto_atomico`), logging estruturado (`obter_logger`) e conformidade ao contrato `EtapaPipeline` (`executar(config, dry_run) -> ResultadoEtapa`).

* Gera artefatos rastreáveis para o fluxo PRISMA: `01_identificacao_unica.csv`, `01_deduplicacao_log.csv` (resolvido via `datapackage.json` com fallback para `ARQUIVO_DEDUP_LOG_PADRAO` em `logs/01_deduplicacao_log.csv`) e o relatório `logs/relatorio_deduplicacao_prisma.md`.

## 2. Parâmetros, Blocagem e Regras de Deduplicação

### 2.1. `ParametrosDeduplicacao` e `ConfigGlobal`

Os limiares e regras de blocagem são encapsulados na dataclass imutável `ParametrosDeduplicacao`, carregada via `ParametrosDeduplicacao.a_partir_config(config)` com os seguintes padrões:

* `limiar_sim_autor: float = 0.90` (`DEDUP_SIMILARIDADE_AUTOR`): similaridade mínima de título exigida quando há sobrenome em comum.

* `limiar_sim_titulo_estrito: float = 0.96` (`DEDUP_SIMILARIDADE_TITULO_ESTRITO`): similaridade mínima de título quando nenhum dos registros possui sobrenomes extraídos.

* `tolerancia_anos: int = 1` (`DEDUP_TOLERANCIA_ANOS`): diferença máxima absoluta permitida entre anos de publicação de 4 dígitos.

* `tamanho_prefixo: int = 18` (`DEDUP_TAMANHO_PREFIXO`): tamanho máximo da chave de prefixo de título usada na blocagem.

* `tamanho_minimo_prefixo: int = 12` (`DEDUP_TAMANHO_MINIMO_PREFIXO`): tamanho mínimo da chave de prefixo para formar bloco de comparação.

### 2.2. Blocagem de Candidatos (`_construir_candidatos_pares`)

Para evitar comparação quadrática ingênua, `_construir_candidatos_pares()` indexa os registros em dois dicionários:

* **Bloco por DOI:** agrupa índices de registros com mesmo `extrair_doi_puro(reg.get("doi_ou_url", ""))`.

* **Bloco por prefixo de título:** agrupa índices com mesma chave de `_chave_prefixo_titulo(reg.get("titulo", ""), params.tamanho_prefixo)` quando o comprimento for $\ge$ `params.tamanho_minimo_prefixo`.

Os pares `(idx_a, idx_b)` com `idx_a < idx_b` formam o conjunto de candidatos avaliados em ordem lexicográfica.

### 2.3. Equivalência entre Pares (`verificar_duplicata`)

Para cada par candidato `(r1, r2)`, `verificar_duplicata()` aplica as seguintes regras:

1. **DOI explícito (`extrair_doi_puro`):** se ambos possuem DOI extraível, retornam `(True, "DOI_EXATO", 1.0)` se forem iguais ou `(False, "", 0.0)` se forem distintos (evitando pareamento indevido quando DOIs diferentes são informados).

2. **Título higienizado (`limpar_texto_bibliografico`):** exige títulos não vazios em ambos os registros.

3. **Marcadores seriados (`extrair_marcadores_seriados`):** se os conjuntos de marcadores seriados/anos no título diferirem (ex.: partes, volumes, edições), retorna `(False, "", 0.0)`.

4. **Janela temporal (`normalizar_ano`):** quando ambos os registros têm ano numérico de 4 dígitos, rejeita se `abs(int(ano1) - int(ano2)) > params.tolerancia_anos`.

5. **Similaridade e autoria (`calcular_similaridade_titulos` e `extrair_sobrenomes`):**

   * Se ambos os registros possuem sobrenomes extraídos, confirma duplicata com `regra_match = "TITULO_ANO_AUTOR"` quando `sob1.intersection(sob2)` não é vazio e `sim >= params.limiar_sim_autor`.

   * Se nenhum dos dois possui sobrenomes extraídos, confirma com `regra_match = "TITULO_ESTRITO"` quando `sim >= params.limiar_sim_titulo_estrito`.

## 3. Agrupamento Transitivo e Consolidação de Clusters

* **Componentes conexos (`UnionFind`):** utiliza estrutura *Disjoint-Set* com compressão de caminho e união por posto (`posto`) para agrupar transitivamente pares confirmados em `agrupar_duplicatas()`.

* **Eleição do registro canônico (`_consolidar_unico_cluster`):** ordena os membros do cluster por chave decrescente composta por `_pontuar_completude_registro(reg)` — que retorna `(campos_preenchidos_em_CAMPOS_COMPLETUDE, len(resumo_limpo))` — e `-idx` como critério de desempate estável. O primeiro elemento torna-se o registro canônico (`canon`).

* **Herança de campos e rastreabilidade:**

  * `_herdar_campos_faltantes()` preenche campos vazios de `canon` dentre `CAMPOS_HERDAVEIS` (`"autores"`, `"ano"`, `"veiculo_publicacao"`, `"doi_ou_url"`, `"resumo"`) com valores não vazios dos demais membros do cluster (normalizando o ano via `normalizar_ano()`).

  * Consolida `bases_encontradas` (valores distintos de `base_busca` separados por `"; "`) e `ids_duplicados_agrupados` (IDs dos demais membros separados por `"; "`).

  * Classifica cada duplicata consolidada como `"INTRA_BASE"` (mesma `base_busca` normalizada em minúsculas entre duplicado e canônico) ou `"INTER_BASES"`, e registra a regra/similaridade do par `(min_idx, max_idx)` ou `"TRANSITIVO_CLUSTER"` (`1.0`) quando a ligação ocorre apenas por transitividade.

## 4. Execução, Códigos de Retorno e Uso via CLI

A função `executar()` alinha as colunas de `df_unico` e `df_log` ao `datapackage.json` (`_alinhar_colunas_datapackage()`), registra métricas (`registros_brutos`, `registros_unicos`, `duplicatas_removidas`, `duplicatas_inter_bases`, `duplicatas_intra_base`, `registros_brutos_sem_doi`) e define `CodigoRetorno.ALERTA_NAO_BLOQUEANTE` quando há alertas (como registros brutos sem DOI válido).

```bash
# Execução padrão gerando CSVs e relatório PRISMA
python scripts/deduplicar_corpus.py

# Simulação em memória sem alterar arquivos em disco
python scripts/deduplicar_corpus.py --dry-run

# Caminhos alternativos, sem snapshot pré-escrita e saída JSON
python scripts/deduplicar_corpus.py --entrada dados/01_identificacao_bruta.csv --saida dados/01_identificacao_unica.csv --sem-backup --json
```