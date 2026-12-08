# Documentação Técnica: Workflow CI/CD `prisma-pipeline.yaml`

## 1. Visão Geral e Papel na Arquitetura

O arquivo `.github/workflows/prisma-pipeline.yaml` orquestra a execução automatizada de todo o pipeline de dados, auditoria, enriquecimento bibliográfico, validação FAIR e geração de artefatos da Revisão Sistemática da Literatura (RSL / Protocolo PRISMA 2020) no **GitHub Actions**.

Ele garante que qualquer atualização nos dados brutos, planilhas de triagem, protocolos ou scripts execute de forma reprodutível a cadeia completa de processamento, bloqueando a geração de artefatos finais caso os portões de qualidade (*quality gates*) detectem inconsistências estruturais.

---

## 2. Gatilhos, Permissões e Controle de Concorrência

### 2.1. Eventos de Disparo (`on`)
* **`push` (branch `main`):** Disparado automaticamente quando há alterações em `dados/**`, `scripts/**`, `protocolo/**`, `datapackage.json`, `requirements.txt` ou no próprio `.github/workflows/prisma-pipeline.yaml`.
* **`pull_request`:** Executa toda a cadeia de validação e auditoria em *Pull Requests* que modifiquem os mesmos diretórios, **sem realizar *commit* de retorno** no repositório.
* **`workflow_dispatch`:** Permite disparo manual pela aba *Actions* do GitHub, oferecendo o parâmetro booleano `forcar_reconsulta` (padrão `false`) para ignorar o cache negativo (`logs/.cache_consultas_sem_retorno.json`) e reconsultar todas as APIs externas.

### 2.2. Concorrência e Permissões
* **`concurrency`:** Agrupa execuções por `prisma-pipeline-${{ github.ref }}` com `cancel-in-progress: false`, enfileirando execuções simultâneas para evitar condições de corrida e conflitos de *push* nos arquivos CSV e logs.
* **`permissions.contents: write`:** Concede ao `github-actions[bot]` permissão para versionar automaticamente os logs, planilhas atualizadas, figuras e referências BibTeX geradas.

---

## 3. Fluxo de Execução em 15 Etapas

| Etapa | Nome no Workflow | Script / Ferramenta | Condição e Papel no Pipeline |
| :---: | :--- | :--- | :--- |
| **1** | **Deduplicar identificação bruta** | `scripts/deduplicar_identificacao.py` | Executa primeiro (`id: deduplicacao_bruta`). Consolida `01_identificacao_bruta.csv` em `01_identificacao_unica.csv` e gera o log PRISMA inicial. |
| **2** | **Portão de entrada — Auditoria inicial** | `scripts/validar_dados.py` | Executa se a Etapa 1 tiver sucesso (`id: auditoria_inicial`). Valida integridade referencial, chaves primárias e regras de negócio antes de qualquer transformação. |
| **3** | **Normalizar e padronizar CSVs** | `scripts/normalizar_csv.py` | Padroniza codificação UTF-8, datas, DOIs, autores e remoção de *mojibake*. |
| **4** | **Verificar disponibilidade de links e DOIs** | `scripts/verificar_links.py` | Audita acessibilidade HTTP e resolução de identificadores digitais. |
| **5** | **Enriquecer metadados faltantes** | `scripts/enriquecer_metadados.py` | Consulta Crossref, OpenAlex, Semantic Scholar e CORE (usa `EMAIL_CONTATO`, `CORE_API_KEY` e `--forcar-reconsulta` se acionado). |
| **6** | **Extrair resumos e palavras-chave** | `scripts/extrair_resumos_palavras_chave.py` | Recupera *abstracts* e descritores via APIs e *scraping* acadêmico controlado, gerando `01_identificacao_completa.csv`. |
| **7** | **Auditar falsos positivos** | `scripts/auditar_falsos_positivos.py` | Verifica coerência lexical entre título e resumo e sugere candidatos para `protocolo/blacklist_enriquecimento.json`. |
| **8** | **Auditar duplicatas remanescentes** | `scripts/deduplicar_corpus.py` | Detecta duplicatas reveladas após o enriquecimento e isola conflitos críticos entre registros `"Aprovado"`. |
| **9** | **Sincronizar metadados derivados** | `scripts/sincronizar_metadados_derivados.py` | Propaga metadados enriquecidos da Etapa 01 para as planilhas derivadas (`02_triagem_decisao.csv` e `03_extracao_dados.csv`). |
| **10** | **Portão de saída — Revalidação final** | `scripts/validar_dados.py --pos-enriquecimento` | Segundo portão de qualidade (`id: revalidacao_final`). Garante que todas as tabelas estejam consistentes após enriquecimento e sincronização. |
| **11** | **Validar Pacote de Dados FAIR** | `frictionless validate datapackage.json` | Executa somente se o portão de saída passar. Valida os CSVs contra o contrato formal de schemas em `datapackage.json` e salva `logs/relatorio_frictionless.json`. |
| **12** | **Gerar gráficos em alta resolução** | `scripts/gerar_graficos.py` | Gera visualizações analíticas da RSL em `300 DPI` dentro de `figuras/`. |
| **13** | **Gerar arquivo BibTeX** | `scripts/gerar_bibtex.py` | Exporta as referências bibliográficas padronizadas (`corpus_final.bib`). |
| **14** | **Publicar resumo no GitHub Actions** | Shell (`$GITHUB_STEP_SUMMARY`) | Executa `if: always()`. Concatena todos os 9 relatórios Markdown de `logs/` diretamente no painel visual da execução no GitHub. |
| **15** | **Persistir logs e artefatos no repositório** | Git (`commit` + `push`) | Executa `if: always() && github.event_name != 'pull_request'`. Versiona `logs/`, `dados/`, `figuras/` e `*.bib` usando `[skip ci]` na mensagem de *commit* para evitar *loop* infinito de disparos. |

---

## 4. Variáveis de Ambiente e *Secrets* Necessários

Para o funcionamento pleno das etapas de enriquecimento bibliográfico (Etapas 5 e 6), o repositório deve configurar os seguintes *Secrets* em **Settings $\rightarrow$ Secrets and variables $\rightarrow$ Actions**:

* **`EMAIL_CONTATO`:** Endereço de e-mail institucional utilizado no cabeçalho `User-Agent` / `mailto` para acesso ao *Polite Pool* das APIs Crossref e OpenAlex (garantindo maior limite de requisições por segundo).
* **`CORE_API_KEY`:** Chave de API gratuita do agregador CORE (utilizada como fonte complementar na recuperação de metadados e literatura aberta).

---

## 5. Salvaguarda contra *Loops* Infinitos

Como o workflow possui permissão de escrita (`contents: write`) e realiza *push* automático na branch `main` ao atualizar `dados/`, `logs/`, `figuras/` e `*.bib`, a mensagem de *commit* da Etapa 15 inclui obrigatoriamente a diretiva **`[skip ci]`**:

```text
chore: atualiza logs, dados completos e artefatos PRISMA [skip ci]
```

Essa marcação instrui o GitHub Actions a não disparar uma nova execução em cascata após o *commit* automatizado do próprio robô.