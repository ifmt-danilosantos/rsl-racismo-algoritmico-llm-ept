# Documentação Técnica: `gerar_relatorio_busca.py`

## 1. Visão Geral

O script `gerar_relatorio_busca.py` é um módulo utilitário / CLI da etapa de identificação do protocolo **PRISMA 2020** no projeto de Revisão Sistemática da Literatura (`rsl-racismo-algoritmico-llm-ept`).

* **Finalidade principal:** Auditar a tabela de identificação bruta (`dados/01_identificacao_bruta.csv`) — com cruzamento opcional de status de triagem em `dados/02_triagem_decisao.csv` — e gerar um relatório consolidado em Markdown (`report/resumo_estrategia_busca.md`) contendo métricas iniciais de qualidade e tabelas de rendimento por base e string de busca.

* **Contexto do projeto:** Integra o pacote `scripts/utilitarios/` no repositório `scripts/` (36 arquivos Python / 23.234 linhas no mapa `CONTEXTO.local_15.md`), fornecendo indicadores quantitativos de coleta bruta e rendimento inicial para a seção de *Procedimentos Metodológicos* e o topo do fluxograma PRISMA 2020.

* **Linguagem / Ambiente:** Python 3.x com `pandas` (`pd.read_csv`), execução direta via CLI (`main()`) e escrita do relatório em UTF-8.

## 2. Pré-requisitos e Dependências

* **Versão do Python:** Python 3.x (com tipagem de `datetime`, `pathlib.Path` e `typing.Any`).

* **Bibliotecas externas e internas:**

  * Biblioteca externa: `pandas` (`pandas as pd`).

  * Bibliotecas padrão do Python: `datetime` (`datetime`, `timezone`), `pathlib` (`Path`), `typing` (`Any`).

* **Variáveis de ambiente / Configurações:** Não depende de variáveis de ambiente; resolve caminhos relativos à raiz do repositório (`DIRETORIO_RAIZ = Path(__file__).resolve().parents[2]`).

## 3. Entradas e Saídas

### 3.1. Entradas

* **Arquivos de dados:**

  * `dados/01_identificacao_bruta.csv` (`ARQUIVO_BRUTA`, obrigatório): base bruta da etapa de identificação.

  * `dados/02_triagem_decisao.csv` (`ARQUIVO_TRIAGEM`, opcional): base de decisão da triagem, utilizada quando existe e contém as colunas `id_ref` e `status_triagem`.

* **Campos/Colunas esperadas:** `base_busca`, `string_busca`, `ano`, `doi_ou_url` (em `01_identificacao_bruta.csv`), além de `id_ref` e `status_triagem` (quando `02_triagem_decisao.csv` está presente e contém ambas as colunas).

### 3.2. Saídas

* **Relatório Markdown consolidado:** `report/resumo_estrategia_busca.md` (`ARQUIVO_SAIDA`), criado com `mkdir(parents=True, exist_ok=True)` e gravado em UTF-8.

* **Indicadores e tabelas geradas no relatório:**

  * **Cabeçalho e sumário da coleta:** data/hora em UTC, fonte analisada, total de registros identificados, quantidade de bases utilizadas, registros sem ano na coleta bruta (`ano` em `["", "XXXX", "N/A", "s.d."]`) e registros sem DOI/URL na coleta bruta (`doi_ou_url` em `["", "N/A"]`).

  * **Seção 1 — Distribuição de registros por base de dados:** quantidade absoluta e percentual (`% do Total`), ordenadas por `-qtd` e `base`; quando há cruzamento com triagem, exibe também `Aprovados (02)`, `Duplicados (02)`, `Excluídos (02)` e `Pendentes (02)`.

  * **Seção 2 — Detalhamento das strings de busca por base:** contagem por `(base_busca, string_busca)` ordenada por `base` e `-qtd`.

* **Saída no console:** imprime `"[RELATÓRIO DE BUSCA] Gerado com sucesso em: <ARQUIVO_SAIDA>"` ao concluir.

## 4. Regras de Processamento e Funcionamento

1. **Validação e leitura da identificação bruta (`main`):** Verifica se `ARQUIVO_BRUTA` existe (lançando `FileNotFoundError` caso contrário) e lê o CSV com `pd.read_csv(ARQUIVO_BRUTA, dtype=str).fillna("")`.

2. **Cruzamento opcional com a triagem:** Caso `ARQUIVO_TRIAGEM` exista e possua `id_ref` e `status_triagem`, mapeia `id_ref` (com `.str.strip()`) para `status_triagem` em `df["status_triagem"]`, preenchendo ausências com `"Pendente"`.

3. **Consolidação por base e por string:** Agrupa por `base_busca` e por `["base_busca", "string_busca"]` (`dropna=False`), substituindo valores vazios ou apenas espaços por `"Não informada"` e calculando percentuais sobre `total_registros`.

4. **Diagnóstico inicial de metadados e escrita:** Contabiliza ausências iniciais em `ano` e `doi_ou_url` (quando presentes nas colunas do DataFrame), sanitiza células via `limpar_md` (escapando `|` e substituindo `\n` por espaço) e grava `ARQUIVO_SAIDA`.

## 5. Como Executar

```
python scripts/utilitarios/gerar_relatorio_busca.py


```

* **Argumentos / Flags:** O script não aceita argumentos CLI.

* **Exemplo de execução e resultado esperado:** Ao executar o comando a partir da raiz do repositório com `dados/01_identificacao_bruta.csv` disponível, o script gera ou atualiza `report/resumo_estrategia_busca.md` e exibe no terminal a confirmação com o caminho do arquivo gerado.

## 6. Estrutura do Código e Principais Funções

* **Constantes de caminho:** `DIRETORIO_RAIZ`, `ARQUIVO_BRUTA`, `ARQUIVO_TRIAGEM` e `ARQUIVO_SAIDA`.

* **`limpar_md(texto: Any) -> str`:** Escapa `|` como `\|`, remove quebras de linha (`\n`) e aplica `.strip()` para manter a integridade das tabelas Markdown.

* **`main() -> None`:** Orquestra a leitura dos CSVs, o cruzamento opcional com a triagem, a agregação por base e string, o cálculo de ausências de ano e DOI/URL e a escrita do relatório final.

## 7. Logs, Erros e Observabilidade

* **Níveis e formato de log:** Não utiliza `base.logger`; emite confirmação direta via `print(...)` e registra o carimbo `Data/Hora de Geração` em UTC dentro do próprio relatório Markdown.

* **Cenários de erro comuns e tratamento:**

  * Ausência de `dados/01_identificacao_bruta.csv`: levanta `FileNotFoundError` com a mensagem `Arquivo não encontrado: <ARQUIVO_BRUTA>`.

  * Ausência de `dados/02_triagem_decisao.csv` ou de colunas esperadas na triagem: segue normalmente gerando a tabela sem as colunas de status da triagem (`tem_triagem = False`).

  * Ausência das colunas `ano` ou `doi_ou_url` na base bruta: registra `0` para o respectivo contador de ausência inicial sem interromper a execução.

## 8. Histórico de Alterações

| Versão | Data | Autor | Descrição | 
| ----- | ----- | ----- | ----- | 
| `0.1` | — | — | Documentação anterior de referência (`gerar_relatorio_busca.md`). | 
| `0.2` | `2026-12-14` | Assistente | Atualização completa alinhada ao script enviado, ao mapa `CONTEXTO.local_15.md` e à documentação anterior. | 
