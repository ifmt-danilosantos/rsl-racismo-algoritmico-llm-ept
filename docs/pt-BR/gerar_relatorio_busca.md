---

### 4. Documentação: `docs/pt-BR/gerar_relatorio_busca.md`

```markdown
# Utilitário de Relatório da Estratégia de Busca (`gerar_relatorio_busca.py`)

**Localização:** `scripts/utilitarios/gerar_relatorio_busca.py`  
**Entrada:** `dados/01_identificacao_bruta.csv` (e `dados/02_triagem_decisao.csv`, quando disponível)  
**Saída:** `logs/resumo_estrategia_busca.md`

## 1. Finalidade

O script `gerar_relatorio_busca.py` audita a tabela de identificação bruta (`dados/01_identificacao_bruta.csv`) e gera um relatório técnico consolidado em Markdown (`logs/resumo_estrategia_busca.md`) contendo os indicadores quantitativos exigidos pelo protocolo **PRISMA 2020** para a etapa de identificação.

Ele fornece tabelas prontas para serem transcritas na seção de *Procedimentos Metodológicos* de artigos científicos, dissertações ou relatórios técnicos, permitindo rastrear quantos registros foram recuperados por base de dados, quais strings de busca foram aplicadas e qual foi a taxa de aproveitamento de cada base após a triagem.

---

## 2. Indicadores Gerados no Relatório

1. **Sumário Executivo da Coleta:**
   * Total absoluto de registros recuperados (`n` inicial do diagrama PRISMA).
   * Número de bases de dados e repositórios consultados.
   * Diagnóstico de completude bruta antes do enriquecimento automatizado (contagem de registros sem ano `XXXX` e sem identificador persistente `N/A`).
2. **Tabela 1 — Distribuição e Rendimento por Base de Dados:**
   * Quantidade absoluta e percentual de registros identificados por base.
   * Quando `dados/02_triagem_decisao.csv` já estiver preenchido, exibe também o cruzamento por base de registros **Aprovados**, **Duplicados**, **Excluídos** e **Pendentes**.
3. **Tabela 2 — Inventário de Strings de Busca:**
   * Relação completa de cada par `(base_busca, string_busca)` e o respectivo volume de registros retornados.

---

## 3. Como Executar

O script não exige argumentos obrigatórios e pode ser executado a qualquer momento a partir da raiz do repositório:

```bash
python scripts/utilitarios/gerar_relatorio_busca.py
```

O relatório atualizado será gravado em `logs/resumo_estrategia_busca.md`.

