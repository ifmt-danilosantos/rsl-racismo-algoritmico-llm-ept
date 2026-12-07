# Relatório de Auditoria de Integridade (Portão de Entrada)

- **Data/Hora da Execução:** `2026-12-07 02:07:21 UTC`
- **Status Geral:** **REPROVADO**

## 1. Inventário de Datasets

| Arquivo | Registros | Colunas | Situação |
| :--- | :---: | :---: | :--- |
| `01_identificacao_bruta.csv` | 234 | 8 | OK |
| `02_triagem_eixos_tematicos.csv` | 0 | 0 | Ausente (Erro) |
| `03_corpus_final_extracao.csv` | 0 | 0 | Ausente (Erro) |
| `01_identificacao_bruta_enriquecido.csv` | 234 | 8 | OK |
| `01_identificacao_completa.csv` | 234 | 10 | OK |

## 3. Diagnóstico de Erros e Avisos

### Erros Críticos (Bloqueantes)

- [ERRO] Arquivo ausente: `02_triagem_eixos_tematicos.csv`
- [ERRO] Arquivo ausente: `03_corpus_final_extracao.csv`
