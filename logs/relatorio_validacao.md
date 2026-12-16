# Relatório de Auditoria de Integridade (Pós-Enriquecimento | Escopo: Família 01)

- **Data/Hora da Execução:** `2026-12-16 14:56:29 UTC`
- **Escopo Cumulativo:** `['00', '01']`
- **Status Geral:** **APROVADO**

## 1. Inventário de Datasets Auditados

| Arquivo | Registros | Colunas | Situação |
| :--- | :---: | :---: | :--- |
| `00_config_global.csv` | 26 | 3 | OK |
| `00_criterios_inclusao_exclusao.csv` | 8 | 5 | OK |
| `00_base_busca.csv` | 3 | 6 | OK |
| `00_string_busca.csv` | 7 | 6 | OK |
| `01_identificacao_bruta.csv` | 234 | 11 | OK |
| `01_identificacao_unica.csv` | 232 | 13 | OK |
| `01_deduplicacao_log.csv` | 2 | 9 | OK |
| `01_identificacao_bruta_enriquecido.csv` | 232 | 8 | OK |
| `01_identificacao_completa.csv` | 232 | 10 | OK |

## 2. Resumo do Fluxo PRISMA (Até a Etapa Atual)

| Etapa do Fluxo | Quantidade |
| :--- | :---: |
| 0a. Critérios protocolados (`00_criterios_inclusao_exclusao`) | 8 |
| 0b. Bases de busca catalogadas (`00_base_busca`) | 3 |
| 0c. Strings de busca catalogadas (`00_string_busca`) | 7 |
| 1a. Identificação bruta nas bases (`01_identificacao_bruta`) | 234 |
| 1b. Duplicatas removidas antes da triagem (`01_deduplicacao_log`) | 2 |
| 1c. Registros únicos elegíveis para triagem (`01_identificacao_unica`) | 232 |

## 3. Distribuição por Origem dos Dados Brutos (`01_identificacao_bruta`)

| Origem da Aquisição | Registros |
| :--- | :---: |
| `Manual` | 234 |
| `Online` | 0 |
| `Arquivo Fonte` | 0 |

## 4. Diagnóstico de Erros e Avisos

_Nenhuma inconsistência estrutural ou referencial encontrada neste escopo._
