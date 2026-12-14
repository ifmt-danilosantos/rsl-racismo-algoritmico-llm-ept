# `scripts/exec` — Orquestradores de Execução do Pipeline RSL

Este diretório concentra os scripts orquestradores responsáveis por coordenar a execução das etapas do pipeline da Revisão Sistemática da Literatura (RSL — protocolo PRISMA) e registrar evidências de execução (relatórios e manifesto de linhagem).

---

## Arquivos em `scripts/exec/`

De acordo com o inventário atual do repositório e os arquivos analisados:

```text
scripts/exec/
├── executar_pipeline_01.py      # Orquestrador da pipeline validada da Família 01
└── executar_pipeline.py.py      # Orquestrador unificado experimental / em transição
```

> **Observações do código-fonte:**
> * `executar_pipeline_01.py` é a orquestração validada e integrada ao contrato `EtapaPipeline` (`executar(config, dry_run) -> ResultadoEtapa`), ao sistema de logging (`obter_logger`), ao `datapackage.json` e ao `ManifestoExecucao` (`logs/manifesto_execucao.json`).
> * `executar_pipeline.py.py` possui nome duplicado (`.py.py`), aponta `_SCRIPTS_DIR` para o próprio diretório `scripts/exec` (onde não residem os scripts das etapas em `scripts/`), referencia módulos não listados no inventário atual (`processar_familia_02`, `processar_familia_03`, `consolidar_analise`) e usa `configurar_logger` / `ConfigGlobal(...)` com assinatura distinta de `base`.

---

## Orquestrador Principal: `executar_pipeline_01.py`

Coordena sequencialmente as **10 etapas** da **Família 01** (identificação, normalização, deduplicação, enriquecimento via APIs, extração de resumos/palavras-chave, verificação de links, auditoria de falsos positivos, deduplicação residual, análise quantitativa e validação final):

1. `validar_entrada` (`validar_dados.py`, `familia="01"`) — Portão de validação inicial.
2. `normalizar` (`normalizar_csv.py`, `familia="01"`) — Padronização estrutural e UTF-8.
3. `deduplicar_id` (`deduplicar_identificacao.py`) — Deduplicação da identificação.
4. `enriquecer` (`enriquecer_metadados.py`, requer rede, aceita `--forcar-reconsulta`) — Enriquecimento de metadados via APIs.
5. `extrair_resumos` (`extrair_resumos_palavras_chave.py`, requer rede, aceita `--forcar-reconsulta`) — Extração de resumos e palavras-chave.
6. `verificar_links` (`verificar_links.py`, requer rede, `critica=False`) — Auditoria concorrente de links e DOIs.
7. `auditar_fp` (`auditar_falsos_positivos.py`, `critica=False`) — Auditoria de falsos positivos.
8. `deduplicar_corpus` (`deduplicar_corpus.py`) — Deduplicação residual do corpus.
9. `analisar` (`analisar_identificacao.py`, `critica=False`) — Análise quantitativa da identificação.
10. `validar_final` (`validar_dados.py`, `familia="01"`, `pos_enriquecimento=True`) — Portão de validação pós-enriquecimento.

### Códigos de Retorno

* `0` (`CodigoRetorno.SUCESSO`): concluído sem erros ou pendências.
* `1` (`CodigoRetorno.ERRO`): falha bloqueante em etapa crítica ou erro de I/O.
* `2` (`CodigoRetorno.ALERTA_NAO_BLOQUEANTE`): concluído com alertas/pendências não-bloqueantes.

### Artefatos Gerados (quando `dry_run=False`)

* `logs/relatorio_pipeline_01.md`: resumo executivo de status, códigos, durações e métricas por etapa.
* `logs/manifesto_execucao.json`: manifesto FAIR com *hashes* SHA-256 de entradas/saídas, histórico de etapas, ambiente e configuração.
* `logs/pipeline.log`: registro contínuo via logger do pipeline.
* Artefatos de dados e relatórios produzidos pelas etapas invocadas.

---

## Como Executar

A partir da raiz do repositório:

```bash
# Execução completa da Família 01
python scripts/exec/executar_pipeline_01.py

# Simulação sem gravar relatório final, manifesto ou artefatos finais
python scripts/exec/executar_pipeline_01.py --dry-run

# Modo offline (ignora etapas que requerem rede) e saída em JSON
python scripts/exec/executar_pipeline_01.py --offline --json

# Retomar a partir de uma etapa específica ou pular etapas
python scripts/exec/executar_pipeline_01.py --inicio-etapa enriquecer --pular verificar_links auditar_fp
```

---

## Diretrizes de Manutenção

* **Aderência a `EtapaPipeline`:** qualquer etapa orquestrada deve expor `executar(config: ConfigGlobal, dry_run: bool = False, **kwargs) -> ResultadoEtapa`.
* **Consistência de caminhos:** ao adicionar novos orquestradores em `scripts/exec/`, garanta que o diretório `scripts/` esteja no `sys.path` caso o módulo precise importar scripts irmãos da raiz de `scripts/`.
* **Limpeza do orquestrador legado/duplicado:** revise `scripts/exec/executar_pipeline.py.py` (nome, resolução de caminhos e imports em `base`) antes de utilizá-lo em produção.