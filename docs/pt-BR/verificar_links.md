# Documentação Técnica: `verificar_links.py`

## 1. Visão Geral e Papel na Arquitetura

O script `scripts/verificar_links.py` é o **auditor de acessibilidade e integridade de identificadores persistentes (DOIs e URLs)** do pipeline RSL/PRISMA.

Seu objetivo é garantir que as referências coletadas e enriquecidas possuam links ativos ou DOIs oficialmente registrados antes que o pesquisador avance para a etapa de leitura na íntegra (`03_elegibilidade_eixos_tematicos.csv`) e extração de dados (`04_corpus_final_extracao.csv`).

## 2. Seleção em Cascata da Fonte de Dados (`resolver_arquivos_alvo`)

Para evitar desperdício de requisições HTTP com registros duplicados (já descartados na deduplicação) e auditar os DOIs/URLs mais recentemente recuperados pelas APIs, o script resolve automaticamente o artefato mais completo disponível na pasta `dados/`, seguindo esta ordem estrita de prioridade:

1. `01_identificacao_completa.csv` (`01c` — enriquecido + resumos/palavras-chave)
2. `01_identificacao_bruta_enriquecido.csv` (`01b` — enriquecido via APIs bibliográficas)
3. `01_identificacao_unica.csv` (base canônica pós-deduplicação intra e inter-bases)
4. `01_identificacao_bruta.csv` (`01a` — fallback caso o pipeline ainda não tenha sido executado)

*(Opcionalmente, o usuário pode forçar um arquivo específico via `--arquivo <caminho>` ou restringir a verificação apenas aos estudos aprovados na triagem via `--apenas-aprovados`.)*

## 3. Regras de Negócio e Lógica de Verificação HTTP/DOI

### 3.1. Concorrência Segura (`ThreadPoolExecutor` + `threading.local`)

* Utiliza um pool de `8` *workers* paralelos (`MAX_WORKERS = 8`) com política de retentativas automáticas (`Retry` com *backoff* exponencial para códigos transitórios `429`, `502`, `503` e `504`).
* **Isolamento por Thread:** Cada *worker* instancia e reutiliza sua própria `requests.Session` via `threading.local()`, eliminando condições de corrida (*race conditions*) na manipulação de *cookies* e conexões persistentes.

### 3.2. Validação Sintática Pré-Requisição

Antes de abrir qualquer conexão de rede, o registro passa por duas verificações locais:

* **Ausência de Link:** Valores vazios, `"N/A"` ou `"nan"` são classificados imediatamente como `VAZIO / SEM LINK`.
* **Protocolo Obrigatório:** URLs que não iniciam com `http://` ou `https://` são sinalizadas como `FORMATO INVÁLIDO (falta http/https)`.

### 3.3. Estratégia `HEAD` $\rightarrow$ `GET` e Detecção de *Soft-404*

1. **Requisição Leve (`HEAD`):** Envia inicialmente uma requisição `HEAD` (com `timeout = 12s`) para economizar banda.
2. **Fallback (`GET` com `stream=True`):** Muitos portais acadêmicos (especialmente periódicos OJS e repositórios institucionais) rejeitam `HEAD` com `403`, `404`, `405`, `418`, `429` ou `500`. Nesses casos, o script executa uma requisição `GET` em modo *streaming* e fecha a conexão imediatamente após ler o cabeçalho de resposta.
3. **Detecção de *Soft-404*:** Quando o servidor retorna status `200–399`, o script inspeciona a URL final após redirecionamentos (`resp.url`). Caso o portal tenha redirecionado o link do artigo para a página inicial genérica do periódico (padrão `/index.php/<revista>(/index)?$`), emite o alerta `ALERTA SOFT-404 (redirecionou para home do periódico)` para evitar falsos positivos de acessibilidade.

### 3.4. Validação Cruzada de DOIs via APIs (Crossref e OpenAlex)

Portais comerciais (como Elsevier/ScienceDirect, Wiley e Taylor & Francis) frequentemente bloqueiam requisições automatizadas com códigos `403 Forbidden`, `418` ou `429`, ou retornam `404` temporário na *landing page* mesmo quando o DOI é válido.

Para não penalizar registros legítimos, sempre que um registro possui um DOI válido (extraído via `extrair_doi_puro()` de `normalizacao_campos.py`) e sofre bloqueio HTTP (`403`, `418`, `429`), erro `404` ou `Timeout`, o script consulta:

1. **API da Crossref** (`https://api.crossref.org/works/{doi}`)
2. **API da OpenAlex** (`https://api.openalex.org/works/https://doi.org/{doi}`) — *fallback* para repositórios e *preprints* não indexados na Crossref (ex.: Zenodo, arXiv).

Se qualquer uma das APIs confirmar `HTTP 200`, o registro é classificado como `OK (DOI validado via Crossref/OpenAlex; ...)` e contabilizado como válido.

## 4. Priorização PRISMA e Relatório de Auditoria

Ao final da execução, o script cruza os resultados com `dados/02_triagem_decisao.csv` e gera o relatório `logs/relatorio_links.md`, aplicando a seguinte regra de negócio na tabela de pendências:

* **Prioridade Alta (`0`):** Estudos marcados como `"Aprovado"` na triagem aparecem no topo da tabela de links com falha, pois exigem acesso imediato ao texto completo para a etapa de elegibilidade (`03`).
* **Prioridade Secundária (`1`):** Registros `"Pendente"`, `"Excluído"` ou sem triagem são ordenados logo abaixo por `id_ref`.

## 5. Exemplos de Uso via CLI

```bash
# Audita automaticamente o dataset mais completo disponível (ex.: 01_identificacao_completa.csv)
python scripts/verificar_links.py

# Audita apenas os estudos aprovados na triagem (antes da leitura na íntegra)
python scripts/verificar_links.py --apenas-aprovados

# Audita um arquivo específico
python scripts/verificar_links.py --arquivo dados/01_identificacao_unica.csv
```