# Relatório de Execução da Pipeline — Família 01 (RSL PRISMA)

- **Data/Hora da Execução:** `2026-12-16 14:56:29 UTC`
- **ID da Execução (Manifesto):** `6ee31a51-f657-4618-87b9-53eda47da42e`
- **Status Geral:** **CONCLUÍDO COM ALERTAS (CÓD. 2)**
- **Tempo Total:** `59.19s`

## 1. Resumo das Etapas Executadas

| Etapa | Script | Status | Cód. | Duração | Síntese / Métricas |
| :--- | :--- | :---: | :---: | :---: | :--- |
| 6. Auditoria Concorrente de Links e DOIs | `verificar_links.py` | ⚠️ Alerta (Cód. 2) | `2` | `47.51s` | Auditoria de links concluída (01_identificacao_bruta_enriquecido.csv): 89/232 válidos (143 pendência(s), 13 em aprovados). |
| 7. Auditoria de Falsos Positivos | `auditar_falsos_positivos.py` | ⚠️ Alerta (Cód. 2) | `2` | `0.13s` | Auditoria de falsos positivos concluída (01_identificacao_completa.csv): 7 sinalizado(s) em 97 obra(s) com resumo (4 recomendado(s) para blacklist). |
| 8. Deduplicação Residual do Corpus | `deduplicar_corpus.py` | ⚠️ Alerta (Cód. 2) | `2` | `0.15s` | Deduplicação concluída: 234 brutos -> 232 únicos (2 duplicatas removidas: 0 inter-bases, 2 intra-base). |
| 9. Análise Quantitativa da Identificação | `analisar_identificacao.py` | ⚠️ Alerta (Cód. 2) | `2` | `11.05s` | Análise da Família 01 concluída (232 registros únicos, 20 tabelas CSV, 21 figuras): report/analise_familia_01.md |
| 10. Portão de Validação Pós-Enriquecimento | `validar_dados.py` | ✅ OK | `0` | `0.35s` | Auditoria (Pós-Enriquecimento \| Família 01) concluída sem falhas! |

## 2. Alertas e Pendências Registrados (Código 2)

- [verificar_links] 143 link(s) apresentaram pendência ou falha de acesso (13 em registros aprovados na triagem).
- [auditar_fp] 4 novo(s) candidato(s) crítico(s) para blacklist e 0 obra(s) aprovada(s) com resumo suspeito (veja `logs/relatorio_falsos_positivos.md`).
- [deduplicar_corpus] 138 registro(s) bruto(s) não possuem DOI válido e dependeram de matching lexical por título/autoria.
- [analisar] 144 registro(s) apresentam alguma pendência de metadados na auditoria de qualidade.
- [analisar] 6 registro(s) estão sem ano válido no intervalo 2000–2026.
