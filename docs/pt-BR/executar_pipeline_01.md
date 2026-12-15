# Documentação Técnica — `executar_pipeline_01.py`

## 1. Visão Geral e Papel na Arquitetura

O script `executar_pipeline_01.py` (mapeado no contexto estático do diretório `scripts/` como `exec/executar_pipeline_01.py`, com `795` linhas) é o orquestrador da pipeline validada da **Família 01** (*Identificação*, conforme o protocolo PRISMA 2020) da Revisão Sistemática da Literatura (RSL) sobre racismo algorítmico e LLMs.

Sua função é coordenar de forma sequencial, rastreável e auditável as **10 etapas** que transformam os dados brutos da Família 01 (`01_identificacao_bruta.csv`) nos artefatos consolidados que alimentam a triagem da **Família 02** (`02_triagem_decisao.csv`) e demais etapas analíticas, utilizando portões de validação (*quality gates*) antes e depois do processamento.

O módulo implementa o contrato padrão `EtapaPipeline` (`executar(config, dry_run) -> ResultadoEtapa`) e utiliza a infraestrutura compartilhada de `base/`:

- `ConfigGlobal` e `CONFIG` (`base/config_global.py`, `base/constantes.py`)
- `ResultadoEtapa` e `CodigoRetorno` (`base/etapa_protocolo.py`)
- `ManifestoExecucao` (`base/manifesto_execucao.py`)
- `obter_logger` e `registrar_separador_etapa` (`base/logger.py`)
- `resolver_recurso_datapackage` e `salvar_texto_atomico` (`base/io_datapackage.py`)
- `executar_cli_etapa` (`base/etapa_protocolo.py`)

---

## 2. Códigos de Retorno e Semântica de Status

A orquestração padroniza a saída conforme `CodigoRetorno` em `base/etapa_protocolo.py`:

| Código | Enum `CodigoRetorno` | Significado na Orquestração |
| :---: | :--- | :--- |
| `0` | `SUCESSO` | Execução concluída sem erros bloqueantes nem alertas registrados. |
| `1` | `ERRO` | Falha bloqueante em etapa crítica (`critica=True`), ausência/assinatura inválida de `executar`, tipo de retorno diferente de `ResultadoEtapa`, exceção não tratada ou etapa inicial inválida. Interrompe a sequência. |
| `2` | `ALERTA_NAO_BLOQUEANTE` | Execução concluída sem erro bloqueante, mas com avisos/pendências registradas (ou falha em etapa com `critica=False`). Não interrompe as demais etapas. |

---

## 3. Sequência de Etapas da Família 01 (`ETAPAS_FAMILIA_01`)

A sequência é definida declarativamente na tupla `ETAPAS_FAMILIA_01` (composta por instâncias imutáveis de `EspecificacaoEtapa01`):

| Ordem | Chave (`chave`) | Nome (`nome`) | Módulo (`modulo`) | `kwargs` Extras | Requer Rede | Crítica | Repassa `forcar_reconsulta` |
| :---: | :--- | :--- | :--- | :--- | :---: | :---: | :---: |
| 1 | `validar_entrada` | `1. Portão de Validação Inicial` | `validar_dados` | `{"familia": "01"}` | Não | Sim | Não |
| 2 | `normalizar` | `2. Normalização Estrutural CSV` | `normalizar_csv` | `{"familia": "01"}` | Não | Sim | Não |
| 3 | `deduplicar_id` | `3. Deduplicação da Identificação` | `deduplicar_identificacao` | `{}` | Não | Sim | Não |
| 4 | `enriquecer` | `4. Enriquecimento de Metadados via APIs` | `enriquecer_metadados` | `{}` | Sim | Sim | Sim |
| 5 | `extrair_resumos` | `5. Extração de Resumos e Palavras-Chave` | `extrair_resumos_palavras_chave` | `{}` | Sim | Sim | Sim |
| 6 | `verificar_links` | `6. Auditoria Concorrente de Links e DOIs` | `verificar_links` | `{}` | Sim | Não | Não |
| 7 | `auditar_fp` | `7. Auditoria de Falsos Positivos` | `auditar_falsos_positivos` | `{}` | Não | Não | Não |
| 8 | `deduplicar_corpus` | `8. Deduplicação Residual do Corpus` | `deduplicar_corpus` | `{}` | Não | Sim | Não |
| 9 | `analisar` | `9. Análise Quantitativa da Identificação` | `analisar_identificacao` | `{}` | Não | Não | Não |
| 10 | `validar_final` | `10. Portão de Validação Pós-Enriquecimento` | `validar_dados` | `{"familia": "01", "pos_enriquecimento": True}` | Não | Sim | Não |

### Relação com o Fluxo de Arquivos da Família 01

O fluxo orquestrado abrange e expande o processamento dos arquivos da Família 01:

1. **Validação e Normalização Inicial (`validar_dados` e `normalizar_csv`):** Verifica a integridade da entrada e higieniza/padroniza os CSVs da Família `01` (`01_identificacao_bruta.csv` e demais recursos aplicáveis).
2. **Deduplicação Pré-Triagem (`deduplicar_identificacao`):** Consolida registros equivalentes a partir de `01_identificacao_bruta.csv`, gerando `01_identificacao_unica.csv` e o log de rastreabilidade `01_deduplicacao_log.csv` (ou `logs/01_deduplicacao_log.csv` conforme o recurso/constante).
3. **Enriquecimento de Metadados (`enriquecer_metadados`):** Completa lacunas bibliográficas (como `ano`, `veiculo_publicacao` e `doi_ou_url` normalizado) via APIs (OpenAlex, Crossref, Semantic Scholar, CORE), utilizando infraestrutura como `CacheNegativo` e `ClienteHTTPResiliente`, produzindo `01_identificacao_bruta_enriquecido.csv`.
4. **Extração de Resumos e Palavras-Chave (`extrair_resumos_palavras_chave`):** Recupera resumos faltantes e preenche `palavras_chave` em cascata (APIs e *scraping* HTML controlado), consolidando `01_identificacao_completa.csv`.
5. **Auditorias, Deduplicação Residual, Análise e Portão Final:** Executa verificação de links/DOIs (`verificar_links`), auditoria de coerência/falsos positivos (`auditar_falsos_positivos`), deduplicação residual (`deduplicar_corpus`), análise bibliométrica e visualizações (`analisar_identificacao`) e a validação final pós-enriquecimento (`validar_dados` com `pos_enriquecimento=True`).

---

## 4. Estrutura Interna do Script

### Constantes e Dataclass

- `SCRIPTS_DIR`: `Path(__file__).resolve().parent`.
- `RELATORIO_ORQUESTRADOR`: `PASTA_LOGS / "relatorio_pipeline_01.md"`.
- `EspecificacaoEtapa01` (dataclass `frozen=True`):
  - Atributos: `chave`, `nome`, `modulo`, `kwargs`, `aceita_forcar_reconsulta`, `requer_rede`, `critica`.
  - Propriedade `script -> str`: retorna `f"{self.modulo}.py"`.
- `ETAPAS_FAMILIA_01`: tupla ordenada com as 10 especificações de etapa.

### Funções Principais

- `_formatar_chamada(spec, kwargs_efetivos, dry_run) -> str`: monta a representação textual da invocação `<modulo>.executar(...)` para fins de auditoria e log.
- `invocar_etapa_modulo(spec, config, dry_run=False, forcar_reconsulta=False, logger=None) -> tuple[ResultadoEtapa, float, str]`:
  - Combina `spec.kwargs` com `forcar_reconsulta=True` quando `forcar_reconsulta` e `spec.aceita_forcar_reconsulta` são verdadeiros.
  - Importa dinamicamente `spec.modulo` via `importlib.import_module`, verifica se `executar` é chamável e valida se o retorno é instância de `ResultadoEtapa`.
  - Captura exceções não tratadas e `ImportError`/`AttributeError`/`TypeError` de contrato, encapsulando-os em um `ResultadoEtapa` com erro registrado e medindo a duração com `time.perf_counter()`.
- `gerar_relatorio_orquestracao(linhas_etapas, detalhes_alertas, tempo_total_s, status_geral, execucao_id=None, caminho_relatorio=RELATORIO_ORQUESTRADOR) -> None`:
  - Gera o relatório em Markdown com data/hora UTC, ID opcional da execução no manifesto, status geral, tempo total, tabela de etapas (escapando `|` nos resumos) e seção de alertas/pendências quando houver.
  - Persiste o arquivo de forma atômica via `salvar_texto_atomico`.
- `executar(config=CONFIG, dry_run=False, *, inicio_etapa=None, pular=None, offline=False, forcar_reconsulta=False, silencioso=False, caminho_relatorio_override=None, caminho_manifesto_override=None, diretorio_raiz_override=None) -> ResultadoEtapa`:
  - Valida `inicio_etapa` contra as chaves de `ETAPAS_FAMILIA_01`.
  - Suporta sobrescrita de caminhos via `diretorio_raiz_override`, `caminho_relatorio_override` e `caminho_manifesto_override`, resolvendo recursos pelo `datapackage.json` quando aplicável.
  - Quando `not dry_run`, instancia `ManifestoExecucao` (`familia="01"`, `orquestrador="scripts/executar_pipeline_01.py"`), registra os arquivos de entrada (`00_config_global.csv`, `00_base_busca.csv`, `00_string_busca.csv`, `00_criterios_inclusao_exclusao.csv` e `01_identificacao_bruta.csv`) e registra cada etapa (`PULADA`, `CONCLUIDA`, `CONCLUIDA_COM_ALERTA`, `FALHA_CRITICA` ou `FALHA_NAO_CRITICA`).
  - Propaga métricas prefixadas como `<chave>.<metrica>`, alertas prefixados como `[<chave>] <aviso>` e artefatos sem duplicatas para o `resultado_global`.
  - Em caso de falha bloqueante (`codigo_retorno == CodigoRetorno.ERRO` e `spec.critica=True`), aborta as etapas subsequentes para preservar a integridade dos dados.
  - Ao final (quando `not dry_run`), grava `relatorio_pipeline_01.md`, registra os artefatos de saída no manifesto (incluindo `01_identificacao_unica`, log de deduplicação, `01_identificacao_bruta_enriquecido`, `01_identificacao_completa`, o relatório e os artefatos acumulados) e salva o `manifesto_execucao.json`.
  - Registra métricas consolidadas (`etapas_selecionadas`, `etapas_concluidas`, `etapas_com_alerta`, `etapas_puladas`, `tempo_total_segundos`) e define `resultado_global.mensagem`.
- `main() -> None`: configura o `argparse.ArgumentParser` e delega a execução ao `executar_cli_etapa`.

---

## 5. Interface de Linha de Comando (CLI)

| Parâmetro CLI | Tipo / Comportamento | Padrão | Descrição |
| :--- | :--- | :--- | :--- |
| `--inicio-etapa` | Escolha dentre as chaves de `ETAPAS_FAMILIA_01` | Primeira etapa (`validar_entrada`) | Inicia a execução a partir da etapa especificada. |
| `--pular` | `nargs="*"`, escolhas dentre as chaves de `ETAPAS_FAMILIA_01` | `[]` | Lista de chaves de etapas a serem ignoradas. |
| `--offline` | Flag (`action="store_true"`) | `False` | Pula automaticamente etapas marcadas com `requer_rede=True` (`enriquecer`, `extrair_resumos`, `verificar_links`). |
| `--forcar-reconsulta` | Flag (`action="store_true"`) | `False` | Repassa `forcar_reconsulta=True` para etapas com `aceita_forcar_reconsulta=True` (`enriquecer`, `extrair_resumos`). |
| `--dry-run` | Flag (`action="store_true"`) | `False` | Executa em modo simulado sem gravar CSVs, relatório Markdown ou manifesto JSON. |
| `--json` | Flag (`action="store_true"`) | `False` | Ajusta o nível do console para `ERROR` (`silencioso=True`) e emite o resultado consolidado em JSON via `executar_cli_etapa`. |

---

## 6. Saídas e Artefatos Produzidos/Registrados

- **Em execução normal (`dry_run=False`):**
  - Artefatos gerados pelas etapas em `dados/`, `logs/`, `report/` ou `figuras/` conforme cada módulo.
  - `logs/relatorio_pipeline_01.md` (ou caminho definido em `caminho_relatorio_override`): tabela resumo por etapa, alertas e tempo total.
  - `logs/manifesto_execucao.json` (ou caminho definido em `caminho_manifesto_override`): hashes SHA-256 de entradas e saídas, histórico de etapas, ambiente e configuração.
  - `logs/pipeline.log`: log unificado da execução.
- **Em modo simulação (`dry_run=True`):**
  - Invoca as etapas com `dry_run=True` e **não** grava `relatorio_pipeline_01.md` nem `manifesto_execucao.json`.

---

## 7. Observações de Manutenção e Contexto do Repositório

- No mapeamento estático atual (`CONTEXTO.local_21.md`), o arquivo consta em `exec/executar_pipeline_01.py`, enquanto o próprio código referencia `scripts/executar_pipeline_01.py` no campo `orquestrador` do manifesto e ajusta `sys.path` para o diretório pai do script (`Path(__file__).resolve().parent`). Ao mover ou invocar o script fora do diretório esperado, verifique a resolução de `sys.path` e os caminhos dos módulos importados.