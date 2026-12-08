# Relatório Auditável de Deduplicação (Fluxograma PRISMA)

- **Data/Hora da Execução:** `2026-12-08 22:17:19 UTC`
- **Total de registros identificados nas bases (`01_identificacao_bruta.csv`):** `234`
- **Registros duplicados removidos antes da triagem:** `2` (`0` inter-bases | `2` intra-base)
- **Registros únicos rastreados (`01_identificacao_unica.csv`):** `232`

## 1. Identificação por Base de Dados (Topo do Fluxograma PRISMA)

| Base de Busca | Registros Identificados (`n`) |
| :--- | :---: |
| Google Scholar | 228 |
| SciELO | 6 |

## 2. Resumo por Regra de Deduplicação

| Regra Aplicada | Duplicatas Removidas |
| :--- | :---: |
| `TITULO_ANO_AUTOR` | 1 |
| `DOI_EXATO` | 1 |
