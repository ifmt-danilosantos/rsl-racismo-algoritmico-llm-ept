# Relatório de Auditoria de Integridade dos Dados (PRISMA)

- **Data/Hora da Execução:** `2026-12-04 17:01:45 UTC`
- **Status Geral:** **❌ FALHA DE INTEGRIDADE**
- **Total de Erros Críticos:** `2`
- **Total de Avisos:** `0`

---

## 1. Inventário de Arquivos Verificados

| Arquivo | Status | Registros | Colunas |
| :--- | :---: | :---: | :---: |
| `dados/01_identificacao_bruta.csv` | ✅ OK | 234 | 10 |
| `dados/02_triagem_eixos_tematicos.csv` | ✅ OK | 186 | 10 |
| `dados/03_corpus_final_extracao.csv` | ✅ OK | 66 | 9 |
| `dados/01_identificacao_bruta_enriquecido.csv` | ✅ OK | 234 | 10 |
| `dados/01_identificacao_completa.csv` | ✅ OK | 234 | 12 |

## 2. Resumo Quantitativo do Fluxo PRISMA

| Etapa do Fluxo | Quantidade |
| :--- | :---: |
| 1. Identificação bruta (`01_identificacao_bruta.csv`) | 234 |
| 2. Excluídos na triagem inicial | 209 |
| 3. Aprovados na triagem (`02_triagem_eixos_tematicos.csv`) | 186 |
| 4. Corpus final selecionado (`03_corpus_final_extracao.csv`) | 66 |

## 3. Detalhamento das Inconsistências Encontradas

| Categoria | Descrição do Problema | IDs Afetados |
| :--- | :--- | :--- |
| **Divergência de Triagem (01 vs 02)** | Divergência entre registros marcados como `Aprovado` na tabela 01 (25) e o total de registros na tabela 02 (186). | `REF002`, `REF003`, `REF006`, `REF007`, `REF009`, `REF010`, `REF011`, `REF012`, `REF013`, `REF014`, `REF016`, `REF017`, `REF018`, `REF019`, `REF020`, `REF021`, `REF022`, `REF023`, `REF026`, `REF027`, `REF028`, `REF029`, `REF030`, `REF031`, `REF032`, `REF033`, `REF034`, `REF037`, `REF038`, `REF039`, `REF040`, `REF042`, `REF043`, `REF044`, `REF046`, `REF047`, `REF048`, `REF049`, `REF050`, `REF051`, `REF054`, `REF056`, `REF058`, `REF059`, `REF060`, `REF061`, `REF062`, `REF063`, `REF064`, `REF065`, `REF066`, `REF067`, `REF068`, `REF069`, `REF070`, `REF071`, `REF072`, `REF074`, `REF075`, `REF077`, `REF078`, `REF079`, `REF080`, `REF081`, `REF082`, `REF083`, `REF084`, `REF085`, `REF086`, `REF087`, `REF088`, `REF089`, `REF090`, `REF091`, `REF092`, `REF093`, `REF094`, `REF095`, `REF096`, `REF098`, `REF099`, `REF104`, `REF107`, `REF115`, `REF124`, `REF130`, `REF135`, `REF141`, `REF142`, `REF152`, `REF153`, `REF154`, `REF158`, `REF159`, `REF160`, `REF161`, `REF162`, `REF163`, `REF164`, `REF165`, `REF166`, `REF167`, `REF169`, `REF170`, `REF171`, `REF172`, `REF173`, `REF174`, `REF175`, `REF176`, `REF177`, `REF178`, `REF179`, `REF180`, `REF181`, `REF182`, `REF183`, `REF184`, `REF185`, `REF186`, `REF187`, `REF188`, `REF189`, `REF190`, `REF191`, `REF192`, `REF193`, `REF194`, `REF195`, `REF196`, `REF197`, `REF198`, `REF199`, `REF200`, `REF201`, `REF202`, `REF203`, `REF204`, `REF205`, `REF206`, `REF207`, `REF208`, `REF209`, `REF210`, `REF211`, `REF212`, `REF213`, `REF214`, `REF215`, `REF216`, `REF217`, `REF218`, `REF219`, `REF220`, `REF221`, `REF222`, `REF223`, `REF225`, `REF226`, `REF227`, `REF228`, `REF229`, `REF230`, `REF231`, `REF232`, `REF233`, `REF234` |
| **Elegibilidade Qualitativa Incompleta (02 vs 03)** | Estudos presentes no corpus final (`03`), mas sem `'Sim'` em ambas as colunas `aprovado_interseccional` e `aprovado_resolutividade` na tabela 02. | `REF099`, `REF134`, `REF162`, `REF165`, `REF166`, `REF167`, `REF169`, `REF171`, `REF177`, `REF179`, `REF187`, `REF190`, `REF191`, `REF194`, `REF196`, `REF198`, `REF199`, `REF203`, `REF204`, `REF212`, `REF225`, `REF226`, `REF227`, `REF228`, `REF229`, `REF232`, `REF234` |
