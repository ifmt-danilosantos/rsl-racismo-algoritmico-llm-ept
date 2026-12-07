# Relatório de Auditoria de Integridade (Portão de Entrada)

- **Data/Hora da Execução:** `2026-12-07 02:06:26 UTC`
- **Status Geral:** **REPROVADO**

## 1. Inventário de Datasets

| Arquivo | Registros | Colunas | Situação |
| :--- | :---: | :---: | :--- |
| `01_identificacao_bruta.csv` | 0 | 0 | Ausente (Erro) |
| `02_triagem_eixos_tematicos.csv` | 0 | 0 | Ausente (Erro) |
| `03_corpus_final_extracao.csv` | 0 | 0 | Ausente (Erro) |
| `01_identificacao_bruta_enriquecido.csv` | 0 | 0 | Pendente de geração |
| `01_identificacao_completa.csv` | 0 | 0 | Pendente de geração |

## 3. Diagnóstico de Erros e Avisos

### Erros Críticos (Bloqueantes)

- [ERRO] Arquivo ausente: `01_identificacao_bruta.csv`
- [ERRO] Arquivo ausente: `02_triagem_eixos_tematicos.csv`
- [ERRO] Arquivo ausente: `03_corpus_final_extracao.csv`

### Avisos de Atenção

- [AVISO] Artefato derivado `01_identificacao_bruta_enriquecido.csv` ainda não existe (será gerado pelo pipeline).
- [AVISO] Artefato derivado `01_identificacao_completa.csv` ainda não existe (será gerado pelo pipeline).
