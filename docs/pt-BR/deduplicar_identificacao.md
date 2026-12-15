# Documentação Técnica: `deduplicar_identificacao.py`

## 1. Visão Geral e Papel na Arquitetura

O módulo `scripts/deduplicar_identificacao.py` é uma etapa executável do pipeline (`executar` + `main`) da Família 01 da Revisão Sistemática da Literatura (RSL / protocolo PRISMA). Ele consolida os registros brutos de identificação (`01_identificacao_bruta`, padrão `dados/01_identificacao_bruta.csv`) em registros únicos (`01_identificacao_unica`, padrão `dados/01_identificacao_unica.csv`), elimina duplicatas antes da triagem e registra a auditoria do processo.

Dentro da arquitetura do projeto (`scripts/`), o módulo integra-se ao pacote compartilhado `base` (`base/__init__.py`) para:

* Resolver caminhos de recursos e esquemas de colunas via `datapackage.json` (`resolver_recurso_datapackage`, `obter_esquema_datapackage`) com fallbacks em `base/constantes.py` (incluindo `ARQUIVO_LOG_CSV_PADRAO` em `dados/01_deduplicacao_log.csv` e `ARQUIVO_RELATORIO_MD` em `logs/relatorio_deduplicacao_prisma.md`).

* Reaproveitar funções de normalização e comparação bibliográfica (`extrair_doi_puro`, `limpar_texto_bibliografico`, `normalizar_ano`, `chave_prefixo_titulo`, `extrair_marcadores_seriados`, `similaridade_titulos`, `validar_match_bibliografico`, `extrair_sobrenomes`).

* Executar escrita atômica com suporte a snapshots pré-escrita (`salvar_csv_atomico`, `salvar_texto_atomico`), logging estruturado (`obter_logger`, `registrar_separador_etapa`) e conformidade ao contrato `EtapaPipeline` (`executar(config, dry_run) -> ResultadoEtapa` e `executar_cli_etapa`).

## 2. Parâmetros, Blocagem e Regras de Deduplicação

### 2.1. `ParametrosDeduplicacao` e `ConfigGlobal`

Os parâmetros da etapa são representados pela dataclass imutável `ParametrosDeduplicacao` e carregados via `ParametrosDeduplicacao.a_partir_config(config)` com os seguintes valores padrão:

* `limiar_sim_autor: float = 0.90` (`DEDUP_SIMILARIDADE_AUTOR`): similaridade mínima de título quando há sobrenomes extraídos para validação.

* `limiar_sim_titulo_estrito: float = 0.96` (`DEDUP_SIMILARIDADE_TITULO_ESTRITO`): similaridade mínima de título quando não há sobrenomes extraídos em ambos os registros.

* `tolerancia_anos: int = 1` (`DEDUP_TOLERANCIA_ANOS`): diferença máxima absoluta permitida entre anos de publicação normalizados.

* `tamanho_prefixo: int = 18` (`DEDUP_TAMANHO_PREFIXO`): tamanho máximo da chave de prefixo de título usada na blocagem.

* `tamanho_minimo_prefixo: int = 12` (`DEDUP_TAMANHO_MINIMO_PREFIXO`): tamanho mínimo da chave de prefixo para formar bloco de comparação.

### 2.2. Blocagem de Candidatos (`_gerar_candidatos_pares`)

Para evitar comparação quadrática completa, `_gerar_candidatos_pares()` constrói dois índices em memória:

* **Bloco por DOI:** agrupa índices de registros com mesmo `extrair_doi_puro(registro.get("doi_ou_url", ""))`.

* **Bloco por prefixo de título:** agrupa índices com mesma chave de `_chave_prefixo_titulo(registro.get("titulo", ""), params.tamanho_prefixo)` quando o comprimento da chave for $\ge$ `params.tamanho_minimo_prefixo`.

Os pares `(idx_a, idx_b)` extraídos desses grupos formam o conjunto de candidatos avaliados em ordem crescente em `agrupar_duplicatas()`.

### 2.3. Verificação de Duplicatas (`verificar_duplicata`)

Para cada par candidato `(r1, r2)`, `verificar_duplicata()` aplica as seguintes regras:

1. **DOI explícito (`extrair_doi_puro`):** quando ambos os registros possuem DOI válido, DOIs iguais retornam `(True, "DOI_EXATO", 1.0)` e DOIs diferentes retornam `(False, "", 0.0)`.

2. **Título higienizado (`_limpar_str`):** exige títulos não vazios em ambos os registros.

3. **Validação bibliográfica (`validar_match_bibliografico` e `calcular_similaridade`):** avalia a similaridade lexical dos títulos (`similaridade_titulos`) junto a `ano_local`/`ano_api` (via `normalizar_ano`), `autores_local`/`autores_api`, `params.limiar_sim_autor`, `params.limiar_sim_titulo_estrito` e `params.tolerancia_anos` (incluindo checagem de marcadores seriados/anos via `extrair_marcadores_seriados` e janela temporal).

4. **Classificação da regra confirmada (`extrair_sobrenomes`):** se o par for válido, retorna `"TITULO_ANO_AUTOR"` quando ambos os registros possuem sobrenomes extraídos ou `"TITULO_ESTRITO"` caso contrário.

## 3. Agrupamento Transitivo e Consolidação de Clusters

* **Componentes conexos (`UnionFind`):** utiliza estrutura *Disjoint-Set* com compressão de caminho (`find` e `union`) para agrupar transitivamente os pares confirmados em `agrupar_duplicatas()`.

* **Ordenação e eleição do canônico (`pontuar_completude` e `_ordenar_membros_cluster`):** cada membro recebe `(escore, id_ref)` em `pontuar_completude()` (+4 para DOI extraível ou +1 para texto de URL/DOI; +3 para resumo com $\ge 80$ caracteres; +2 para autores preenchidos; +1 para veículo preenchido; +1 para ano com 4 dígitos). `_ordenar_membros_cluster()` ordena os membros pela chave `(pontuar_completude(registros[idx])[0], -idx)` em ordem decrescente, elegendo o primeiro índice como canônico (`canon`).

* **Herança de campos e geração de logs (`consolidar_clusters`, `_herdar_campos_faltantes`, `_montar_entrada_log`):**

  * `_herdar_campos_faltantes()` preenche campos vazios de `canon` dentre `CAMPOS_HERDAVEIS` (`"autores"`, `"ano"`, `"veiculo_publicacao"`, `"doi_ou_url"`, `"resumo"`) com valores não vazios das duplicatas do *cluster* (normalizando o ano via `normalizar_ano()`).

  * Preenche `bases_encontradas` (bases distintas do *cluster* separadas por `"; "`) e `ids_duplicados_agrupados` (`id_ref` das duplicatas separadas por `"; "`).

  * `_montar_entrada_log()` classifica cada duplicata como `"INTRA_BASE"` (mesma `base_busca` em caixa baixa entre canônico e duplicado) ou `"INTER_BASES"`, registrando a regra e similaridade do par `(min(idx_canon, idx_dup), max(idx_canon, idx_dup))` ou `("TRANSITIVO_CLUSTER", 1.0)` quando a conexão é transitiva.

## 4. Execução, Métricas e Uso via CLI

A função `executar()` alinha as colunas de `df_unico` e `df_log` ao `datapackage.json` (`_alinhar_colunas_datapackage()`), grava os artefatos quando `dry_run=False`, registra as métricas `registros_brutos`, `registros_unicos`, `duplicatas_removidas`, `duplicatas_inter_bases`, `duplicatas_intra_base` e `registros_brutos_sem_doi`, e define `CodigoRetorno.ALERTA_NAO_BLOQUEANTE` caso existam alertas (como base bruta vazia).

```bash
# Execução padrão gerando CSVs e relatório PRISMA
python scripts/deduplicar_identificacao.py

# Caminhos alternativos para entrada e saída, sem backup pré-escrita e em JSON
python scripts/deduplicar_identificacao.py --entrada dados/01_identificacao_bruta.csv --saida dados/01_identificacao_unica.csv --sem-backup --json

# Simulação em memória sem gravar arquivos em disco
python scripts/deduplicar_identificacao.py --dry-run
```