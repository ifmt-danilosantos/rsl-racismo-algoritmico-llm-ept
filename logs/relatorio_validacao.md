# Relatório de Auditoria de Integridade (Portão de Entrada)

- **Data/Hora da Execução:** `2026-12-08 15:23:30 UTC`
- **Status Geral:** **REPROVADO**

## 1. Inventário de Datasets (Arquitetura 00–04)

| Arquivo | Registros | Colunas | Situação |
| :--- | :---: | :---: | :--- |
| `00_criterios_inclusao_exclusao.csv` | 8 | 5 | OK |
| `00_base_busca.csv` | 3 | 6 | OK |
| `00_string_busca.csv` | 7 | 6 | OK |
| `01_identificacao_bruta.csv` | 234 | 11 | OK |
| `02_triagem_decisao.csv` | 234 | 6 | OK |
| `03_elegibilidade_eixos_tematicos.csv` | 186 | 10 | OK |
| `04_corpus_final_extracao.csv` | 66 | 9 | OK |
| `01_identificacao_unica.csv` | 232 | 13 | OK |
| `01_deduplicacao_log.csv` | 2 | 9 | OK |
| `01_identificacao_bruta_enriquecido.csv` | 234 | 8 | OK |
| `01_identificacao_completa.csv` | 234 | 10 | OK |

## 2. Resumo do Fluxo PRISMA

| Etapa do Fluxo | Quantidade |
| :--- | :---: |
| 0a. Critérios protocolados (`00_criterios_inclusao_exclusao`) | 8 |
| 0b. Bases de busca catalogadas (`00_base_busca`) | 3 |
| 0c. Strings de busca catalogadas (`00_string_busca`) | 7 |
| 1a. Identificação bruta nas bases (`01_identificacao_bruta`) | 234 |
| 1b. Duplicatas removidas antes da triagem (`01_deduplicacao_log`) | 2 |
| 1c. Registros únicos elegíveis para triagem (`01_identificacao_unica`) | 232 |
| 2a. Excluídos/Duplicados na triagem (`02`) | 209 |
| 2b. Pendentes na triagem (`02`) | 0 |
| 3. Elegibilidade temática (`03`) | 186 |
| 4. Corpus final incluído (`04`) | 66 |

## 3. Distribuição por Origem dos Dados Brutos (`01_identificacao_bruta`)

| Origem da Aquisição | Registros |
| :--- | :---: |
| `Manual` | 234 |
| `Online` | 0 |
| `Arquivo Fonte` | 0 |

## 4. Diagnóstico de Erros e Avisos

### Erros Críticos (Bloqueantes)

- [ERRO] Esquema FAIR dessincronizado em `dados/01_identificacao_bruta_enriquecido.csv`: faltando no datapackage=[], sobrando no datapackage=['data_coleta', 'resumo', 'origem_dados', 'bases_encontradas', 'ids_duplicados_agrupados'].
- [ERRO] Esquema FAIR dessincronizado em `dados/01_identificacao_completa.csv`: faltando no datapackage=[], sobrando no datapackage=['data_coleta', 'origem_dados', 'bases_encontradas', 'ids_duplicados_agrupados'].
- [ERRO] Esquema FAIR dessincronizado em `dados/03_elegibilidade_eixos_tematicos.csv`: faltando no datapackage=['aderencia_problema', 'justificativa'], sobrando no datapackage=[].
- [ERRO] Esquema FAIR dessincronizado em `dados/04_corpus_final_extracao.csv`: faltando no datapackage=['citacao_abnt', 'eixo_principal', 'natureza_estudo', 'dim_1_representatividade', 'dim_2_descolonizacao', 'dim_3_vieses_alucinacoes', 'dim_4_mediacao_docente', 'sintese_achados'], sobrando no datapackage=['titulo', 'autores', 'ano', 'veiculo_publicacao', 'doi_ou_url'].
- [ERRO] Registros com `codigo_criterio` vazio em `00_criterios_inclusao_exclusao.csv`.
- [ERRO] Registro `REF001` (linha 2): formato de `ano` inválido (`2026.0`).
- [ERRO] Registro `REF002` (linha 3): formato de `ano` inválido (`2026.0`).
- [ERRO] Registro `REF003` (linha 4): formato de `ano` inválido (`2025.0`).
- [ERRO] Registro `REF004` (linha 5): formato de `ano` inválido (`2025.0`).
- [ERRO] Registro `REF005` (linha 6): formato de `ano` inválido (`2025.0`).
- [ERRO] Registro `REF006` (linha 7): formato de `ano` inválido (`2026.0`).
- [ERRO] Registro `REF007` (linha 8): formato de `ano` inválido (`2026.0`).
- [ERRO] Registro `REF008` (linha 9): formato de `ano` inválido (`2021.0`).
- [ERRO] Registro `REF009` (linha 10): formato de `ano` inválido (`2026.0`).
- [ERRO] Registro `REF010` (linha 11): formato de `ano` inválido (`2025.0`).
- [ERRO] Registro `REF011` (linha 12): formato de `ano` inválido (`2014.0`).
- [ERRO] Registro `REF012` (linha 13): formato de `ano` inválido (`2020.0`).
- [ERRO] Registro `REF013` (linha 14): formato de `ano` inválido (`2020.0`).
- [ERRO] Registro `REF014` (linha 15): formato de `ano` inválido (`2024.0`).
- [ERRO] Registro `REF015` (linha 16): formato de `ano` inválido (`2023.0`).
- [ERRO] Registro `REF016` (linha 17): formato de `ano` inválido (`2023.0`).
- [ERRO] Registro `REF017` (linha 18): formato de `ano` inválido (`2025.0`).
- [ERRO] Registro `REF018` (linha 19): formato de `ano` inválido (`2026.0`).
- [ERRO] Registro `REF019` (linha 20): formato de `ano` inválido (`2010.0`).
- [ERRO] Registro `REF020` (linha 21): formato de `ano` inválido (`2025.0`).
- [ERRO] Registro `REF021` (linha 22): formato de `ano` inválido (`2021.0`).
- [ERRO] Registro `REF022` (linha 23): formato de `ano` inválido (`2019.0`).
- [ERRO] Registro `REF023` (linha 24): formato de `ano` inválido (`2025.0`).
- [ERRO] Registro `REF024` (linha 25): formato de `ano` inválido (`2020.0`).
- [ERRO] Registro `REF025` (linha 26): formato de `ano` inválido (`2019.0`).
- [ERRO] Registro `REF026` (linha 27): formato de `ano` inválido (`2023.0`).
- [ERRO] Registro `REF027` (linha 28): formato de `ano` inválido (`2024.0`).
- [ERRO] Registro `REF028` (linha 29): formato de `ano` inválido (`2023.0`).
- [ERRO] Registro `REF029` (linha 30): formato de `ano` inválido (`2020.0`).
- [ERRO] Registro `REF030` (linha 31): formato de `ano` inválido (`2020.0`).
- [ERRO] Registro `REF031` (linha 32): formato de `ano` inválido (`2026.0`).
- [ERRO] Registro `REF032` (linha 33): formato de `ano` inválido (`2020.0`).
- [ERRO] Registro `REF033` (linha 34): formato de `ano` inválido (`2025.0`).
- [ERRO] Registro `REF034` (linha 35): formato de `ano` inválido (`2018.0`).
- [ERRO] Registro `REF035` (linha 36): formato de `ano` inválido (`2020.0`).
- [ERRO] Registro `REF036` (linha 37): formato de `ano` inválido (`2025.0`).
- [ERRO] Registro `REF037` (linha 38): formato de `ano` inválido (`2020.0`).
- [ERRO] Registro `REF038` (linha 39): formato de `ano` inválido (`2021.0`).
- [ERRO] Registro `REF039` (linha 40): formato de `ano` inválido (`2023.0`).
- [ERRO] Registro `REF040` (linha 41): formato de `ano` inválido (`2021.0`).
- [ERRO] Registro `REF041` (linha 42): formato de `ano` inválido (`2021.0`).
- [ERRO] Registro `REF042` (linha 43): formato de `ano` inválido (`2026.0`).
- [ERRO] Registro `REF043` (linha 44): formato de `ano` inválido (`2016.0`).
- [ERRO] Registro `REF044` (linha 45): formato de `ano` inválido (`2017.0`).
- [ERRO] Registro `REF045` (linha 46): formato de `ano` inválido (`2023.0`).
- [ERRO] Registro `REF046` (linha 47): formato de `ano` inválido (`2023.0`).
- [ERRO] Registro `REF047` (linha 48): formato de `ano` inválido (`2009.0`).
- [ERRO] Registro `REF048` (linha 49): formato de `ano` inválido (`2018.0`).
- [ERRO] Registro `REF049` (linha 50): formato de `ano` inválido (`2024.0`).
- [ERRO] Registro `REF050` (linha 51): formato de `ano` inválido (`2021.0`).
- [ERRO] Registro `REF051` (linha 52): formato de `ano` inválido (`2016.0`).
- [ERRO] Registro `REF052` (linha 53): formato de `ano` inválido (`2020.0`).
- [ERRO] Registro `REF053` (linha 54): formato de `ano` inválido (`2023.0`).
- [ERRO] Registro `REF054` (linha 55): formato de `ano` inválido (`2019.0`).
- [ERRO] Registro `REF055` (linha 56): formato de `ano` inválido (`2024.0`).
- [ERRO] Registro `REF058` (linha 59): formato de `ano` inválido (`2016.0`).
- [ERRO] Registro `REF059` (linha 60): formato de `ano` inválido (`2026.0`).
- [ERRO] Registro `REF060` (linha 61): formato de `ano` inválido (`2019.0`).
- [ERRO] Registro `REF061` (linha 62): formato de `ano` inválido (`2023.0`).
- [ERRO] Registro `REF062` (linha 63): formato de `ano` inválido (`2023.0`).
- [ERRO] Registro `REF063` (linha 64): formato de `ano` inválido (`2021.0`).
- [ERRO] Registro `REF064` (linha 65): formato de `ano` inválido (`2023.0`).
- [ERRO] Registro `REF065` (linha 66): formato de `ano` inválido (`2012.0`).
- [ERRO] Registro `REF067` (linha 68): formato de `ano` inválido (`2017.0`).
- [ERRO] Registro `REF069` (linha 70): formato de `ano` inválido (`2025.0`).
- [ERRO] Registro `REF070` (linha 71): formato de `ano` inválido (`2019.0`).
- [ERRO] Registro `REF071` (linha 72): formato de `ano` inválido (`2025.0`).
- [ERRO] Registro `REF072` (linha 73): formato de `ano` inválido (`2015.0`).
- [ERRO] Registro `REF073` (linha 74): formato de `ano` inválido (`2017.0`).
- [ERRO] Registro `REF074` (linha 75): formato de `ano` inválido (`2019.0`).
- [ERRO] Registro `REF075` (linha 76): formato de `ano` inválido (`2024.0`).
- [ERRO] Registro `REF076` (linha 77): formato de `ano` inválido (`2019.0`).
- [ERRO] Registro `REF077` (linha 78): formato de `ano` inválido (`2023.0`).
- [ERRO] Registro `REF078` (linha 79): formato de `ano` inválido (`2020.0`).
- [ERRO] Registro `REF079` (linha 80): formato de `ano` inválido (`2022.0`).
- [ERRO] Registro `REF080` (linha 81): formato de `ano` inválido (`2020.0`).
- [ERRO] Registro `REF081` (linha 82): formato de `ano` inválido (`2022.0`).
- [ERRO] Registro `REF082` (linha 83): formato de `ano` inválido (`2013.0`).
- [ERRO] Registro `REF083` (linha 84): formato de `ano` inválido (`2016.0`).
- [ERRO] Registro `REF084` (linha 85): formato de `ano` inválido (`2024.0`).
- [ERRO] Registro `REF085` (linha 86): formato de `ano` inválido (`2022.0`).
- [ERRO] Registro `REF086` (linha 87): formato de `ano` inválido (`2023.0`).
- [ERRO] Registro `REF087` (linha 88): formato de `ano` inválido (`2022.0`).
- [ERRO] Registro `REF088` (linha 89): formato de `ano` inválido (`2022.0`).
- [ERRO] Registro `REF089` (linha 90): formato de `ano` inválido (`2022.0`).
- [ERRO] Registro `REF090` (linha 91): formato de `ano` inválido (`2017.0`).
- [ERRO] Registro `REF092` (linha 93): formato de `ano` inválido (`2016.0`).
- [ERRO] Registro `REF093` (linha 94): formato de `ano` inválido (`2026.0`).
- [ERRO] Registro `REF094` (linha 95): formato de `ano` inválido (`2024.0`).
- [ERRO] Registro `REF095` (linha 96): formato de `ano` inválido (`2016.0`).
- [ERRO] Registro `REF096` (linha 97): formato de `ano` inválido (`2009.0`).
- [ERRO] Registro `REF097` (linha 98): formato de `ano` inválido (`2026.0`).
- [ERRO] Registro `REF098` (linha 99): formato de `ano` inválido (`2023.0`).
- [ERRO] Registro `REF099` (linha 100): formato de `ano` inválido (`2021.0`).
- [ERRO] Registro `REF100` (linha 101): formato de `ano` inválido (`2022.0`).
- [ERRO] Registro `REF101` (linha 102): formato de `ano` inválido (`2023.0`).
- [ERRO] Registro `REF102` (linha 103): formato de `ano` inválido (`2020.0`).
- [ERRO] Registro `REF103` (linha 104): formato de `ano` inválido (`2012.0`).
- [ERRO] Registro `REF104` (linha 105): formato de `ano` inválido (`2020.0`).
- [ERRO] Registro `REF105` (linha 106): formato de `ano` inválido (`2022.0`).
- [ERRO] Registro `REF106` (linha 107): formato de `ano` inválido (`2023.0`).
- [ERRO] Registro `REF107` (linha 108): formato de `ano` inválido (`2024.0`).
- [ERRO] Registro `REF108` (linha 109): formato de `ano` inválido (`2024.0`).
- [ERRO] Registro `REF109` (linha 110): formato de `ano` inválido (`2014.0`).
- [ERRO] Registro `REF110` (linha 111): formato de `ano` inválido (`2023.0`).
- [ERRO] Registro `REF111` (linha 112): formato de `ano` inválido (`2025.0`).
- [ERRO] Registro `REF112` (linha 113): formato de `ano` inválido (`2023.0`).
- [ERRO] Registro `REF113` (linha 114): formato de `ano` inválido (`2022.0`).
- [ERRO] Registro `REF114` (linha 115): formato de `ano` inválido (`2020.0`).
- [ERRO] Registro `REF115` (linha 116): formato de `ano` inválido (`2023.0`).
- [ERRO] Registro `REF116` (linha 117): formato de `ano` inválido (`2019.0`).
- [ERRO] Registro `REF117` (linha 118): formato de `ano` inválido (`2022.0`).
- [ERRO] Registro `REF118` (linha 119): formato de `ano` inválido (`2026.0`).
- [ERRO] Registro `REF119` (linha 120): formato de `ano` inválido (`2020.0`).
- [ERRO] Registro `REF120` (linha 121): formato de `ano` inválido (`2015.0`).
- [ERRO] Registro `REF121` (linha 122): formato de `ano` inválido (`2012.0`).
- [ERRO] Registro `REF122` (linha 123): formato de `ano` inválido (`2017.0`).
- [ERRO] Registro `REF123` (linha 124): formato de `ano` inválido (`2021.0`).
- [ERRO] Registro `REF124` (linha 125): formato de `ano` inválido (`2020.0`).
- [ERRO] Registro `REF125` (linha 126): formato de `ano` inválido (`2017.0`).
- [ERRO] Registro `REF126` (linha 127): formato de `ano` inválido (`2016.0`).
- [ERRO] Registro `REF127` (linha 128): formato de `ano` inválido (`2019.0`).
- [ERRO] Registro `REF128` (linha 129): formato de `ano` inválido (`2019.0`).
- [ERRO] Registro `REF129` (linha 130): formato de `ano` inválido (`2022.0`).
- [ERRO] Registro `REF130` (linha 131): formato de `ano` inválido (`2023.0`).
- [ERRO] Registro `REF131` (linha 132): formato de `ano` inválido (`2020.0`).
- [ERRO] Registro `REF132` (linha 133): formato de `ano` inválido (`2018.0`).
- [ERRO] Registro `REF134` (linha 135): formato de `ano` inválido (`2024.0`).
- [ERRO] Registro `REF135` (linha 136): formato de `ano` inválido (`2025.0`).
- [ERRO] Registro `REF136` (linha 137): formato de `ano` inválido (`2017.0`).
- [ERRO] Registro `REF137` (linha 138): formato de `ano` inválido (`2016.0`).
- [ERRO] Registro `REF138` (linha 139): formato de `ano` inválido (`2023.0`).
- [ERRO] Registro `REF139` (linha 140): formato de `ano` inválido (`2024.0`).
- [ERRO] Registro `REF140` (linha 141): formato de `ano` inválido (`2016.0`).
- [ERRO] Registro `REF141` (linha 142): formato de `ano` inválido (`2023.0`).
- [ERRO] Registro `REF142` (linha 143): formato de `ano` inválido (`2024.0`).
- [ERRO] Registro `REF143` (linha 144): formato de `ano` inválido (`2025.0`).
- [ERRO] Registro `REF144` (linha 145): formato de `ano` inválido (`2022.0`).
- [ERRO] Registro `REF145` (linha 146): formato de `ano` inválido (`2021.0`).
- [ERRO] Registro `REF146` (linha 147): formato de `ano` inválido (`2025.0`).
- [ERRO] Registro `REF147` (linha 148): formato de `ano` inválido (`2016.0`).
- [ERRO] Registro `REF148` (linha 149): formato de `ano` inválido (`2017.0`).
- [ERRO] Registro `REF149` (linha 150): formato de `ano` inválido (`2016.0`).
- [ERRO] Registro `REF150` (linha 151): formato de `ano` inválido (`2024.0`).
- [ERRO] Registro `REF151` (linha 152): formato de `ano` inválido (`2019.0`).
- [ERRO] Registro `REF152` (linha 153): formato de `ano` inválido (`2025.0`).
- [ERRO] Registro `REF153` (linha 154): formato de `ano` inválido (`2023.0`).
- [ERRO] Registro `REF154` (linha 155): formato de `ano` inválido (`2025.0`).
- [ERRO] Registro `REF155` (linha 156): formato de `ano` inválido (`2020.0`).
- [ERRO] Registro `REF156` (linha 157): formato de `ano` inválido (`2021.0`).
- [ERRO] Registro `REF157` (linha 158): formato de `ano` inválido (`2019.0`).
- [ERRO] Registro `REF158` (linha 159): formato de `ano` inválido (`2026.0`).
- [ERRO] Registro `REF159` (linha 160): formato de `ano` inválido (`2025.0`).
- [ERRO] Registro `REF160` (linha 161): formato de `ano` inválido (`2025.0`).
- [ERRO] Registro `REF161` (linha 162): formato de `ano` inválido (`2025.0`).
- [ERRO] Registro `REF162` (linha 163): formato de `ano` inválido (`2025.0`).
- [ERRO] Registro `REF163` (linha 164): formato de `ano` inválido (`2025.0`).
- [ERRO] Registro `REF164` (linha 165): formato de `ano` inválido (`2025.0`).
- [ERRO] Registro `REF165` (linha 166): formato de `ano` inválido (`2023.0`).
- [ERRO] Registro `REF166` (linha 167): formato de `ano` inválido (`2024.0`).
- [ERRO] Registro `REF167` (linha 168): formato de `ano` inválido (`2021.0`).
- [ERRO] Registro `REF168` (linha 169): formato de `ano` inválido (`2023.0`).
- [ERRO] Registro `REF169` (linha 170): formato de `ano` inválido (`2026.0`).
- [ERRO] Registro `REF170` (linha 171): formato de `ano` inválido (`2024.0`).
- [ERRO] Registro `REF171` (linha 172): formato de `ano` inválido (`2026.0`).
- [ERRO] Registro `REF172` (linha 173): formato de `ano` inválido (`2024.0`).
- [ERRO] Registro `REF173` (linha 174): formato de `ano` inválido (`2015.0`).
- [ERRO] Registro `REF174` (linha 175): formato de `ano` inválido (`2023.0`).
- [ERRO] Registro `REF175` (linha 176): formato de `ano` inválido (`2025.0`).
- [ERRO] Registro `REF176` (linha 177): formato de `ano` inválido (`2021.0`).
- [ERRO] Registro `REF177` (linha 178): formato de `ano` inválido (`2020.0`).
- [ERRO] Registro `REF178` (linha 179): formato de `ano` inválido (`2019.0`).
- [ERRO] Registro `REF179` (linha 180): formato de `ano` inválido (`2023.0`).
- [ERRO] Registro `REF180` (linha 181): formato de `ano` inválido (`2013.0`).
- [ERRO] Registro `REF181` (linha 182): formato de `ano` inválido (`2013.0`).
- [ERRO] Registro `REF182` (linha 183): formato de `ano` inválido (`2018.0`).
- [ERRO] Registro `REF183` (linha 184): formato de `ano` inválido (`2025.0`).
- [ERRO] Registro `REF184` (linha 185): formato de `ano` inválido (`2025.0`).
- [ERRO] Registro `REF185` (linha 186): formato de `ano` inválido (`2020.0`).
- [ERRO] Registro `REF186` (linha 187): formato de `ano` inválido (`2021.0`).
- [ERRO] Registro `REF187` (linha 188): formato de `ano` inválido (`2026.0`).
- [ERRO] Registro `REF188` (linha 189): formato de `ano` inválido (`2017.0`).
- [ERRO] Registro `REF189` (linha 190): formato de `ano` inválido (`2017.0`).
- [ERRO] Registro `REF190` (linha 191): formato de `ano` inválido (`2026.0`).
- [ERRO] Registro `REF191` (linha 192): formato de `ano` inválido (`2022.0`).
- [ERRO] Registro `REF192` (linha 193): formato de `ano` inválido (`2016.0`).
- [ERRO] Registro `REF193` (linha 194): formato de `ano` inválido (`2023.0`).
- [ERRO] Registro `REF194` (linha 195): formato de `ano` inválido (`2026.0`).
- [ERRO] Registro `REF195` (linha 196): formato de `ano` inválido (`2022.0`).
- [ERRO] Registro `REF196` (linha 197): formato de `ano` inválido (`2021.0`).
- [ERRO] Registro `REF197` (linha 198): formato de `ano` inválido (`2024.0`).
- [ERRO] Registro `REF198` (linha 199): formato de `ano` inválido (`2011.0`).
- [ERRO] Registro `REF199` (linha 200): formato de `ano` inválido (`2026.0`).
- [ERRO] Registro `REF200` (linha 201): formato de `ano` inválido (`2012.0`).
- [ERRO] Registro `REF201` (linha 202): formato de `ano` inválido (`2021.0`).
- [ERRO] Registro `REF202` (linha 203): formato de `ano` inválido (`2022.0`).
- [ERRO] Registro `REF203` (linha 204): formato de `ano` inválido (`2020.0`).
- [ERRO] Registro `REF204` (linha 205): formato de `ano` inválido (`2025.0`).
- [ERRO] Registro `REF205` (linha 206): formato de `ano` inválido (`2013.0`).
- [ERRO] Registro `REF206` (linha 207): formato de `ano` inválido (`2017.0`).
- [ERRO] Registro `REF207` (linha 208): formato de `ano` inválido (`2013.0`).
- [ERRO] Registro `REF208` (linha 209): formato de `ano` inválido (`2017.0`).
- [ERRO] Registro `REF209` (linha 210): formato de `ano` inválido (`2024.0`).
- [ERRO] Registro `REF210` (linha 211): formato de `ano` inválido (`2015.0`).
- [ERRO] Registro `REF211` (linha 212): formato de `ano` inválido (`2019.0`).
- [ERRO] Registro `REF212` (linha 213): formato de `ano` inválido (`2026.0`).
- [ERRO] Registro `REF213` (linha 214): formato de `ano` inválido (`2009.0`).
- [ERRO] Registro `REF214` (linha 215): formato de `ano` inválido (`2026.0`).
- [ERRO] Registro `REF215` (linha 216): formato de `ano` inválido (`2025.0`).
- [ERRO] Registro `REF216` (linha 217): formato de `ano` inválido (`2019.0`).
- [ERRO] Registro `REF217` (linha 218): formato de `ano` inválido (`2024.0`).
- [ERRO] Registro `REF218` (linha 219): formato de `ano` inválido (`2025.0`).
- [ERRO] Registro `REF219` (linha 220): formato de `ano` inválido (`2021.0`).
- [ERRO] Registro `REF220` (linha 221): formato de `ano` inválido (`2025.0`).
- [ERRO] Registro `REF221` (linha 222): formato de `ano` inválido (`2018.0`).
- [ERRO] Registro `REF222` (linha 223): formato de `ano` inválido (`2021.0`).
- [ERRO] Registro `REF223` (linha 224): formato de `ano` inválido (`2020.0`).
- [ERRO] Registro `REF224` (linha 225): formato de `ano` inválido (`2024.0`).
- [ERRO] Registro `REF225` (linha 226): formato de `ano` inválido (`2026.0`).
- [ERRO] Registro `REF226` (linha 227): formato de `ano` inválido (`2024.0`).
- [ERRO] Registro `REF227` (linha 228): formato de `ano` inválido (`2026.0`).
- [ERRO] Registro `REF228` (linha 229): formato de `ano` inválido (`2024.0`).
- [ERRO] Registro `REF229` (linha 230): formato de `ano` inválido (`2026.0`).
- [ERRO] Registro `REF230` (linha 231): formato de `ano` inválido (`2025.0`).
- [ERRO] Registro `REF231` (linha 232): formato de `ano` inválido (`2024.0`).
- [ERRO] Registro `REF232` (linha 233): formato de `ano` inválido (`2023.0`).
- [ERRO] Registro `REF233` (linha 234): formato de `ano` inválido (`2025.0`).
- [ERRO] Registro `REF234` (linha 235): formato de `ano` inválido (`2026.0`).
- [ERRO] Registros duplicados (já removidos na deduplicação) presentes em `02_triagem_decisao.csv`: ['REF130', 'REF167']
- [ERRO] Registros em `02_triagem_decisao` ausentes na base canônica `01`: ['REF130', 'REF167']
- [ERRO] Divergência entre 'Aprovado' em `02_triagem_decisao` (25) e registros em `03_elegibilidade` (186): ['REF002', 'REF003', 'REF006', 'REF007', 'REF009', 'REF010', 'REF011', 'REF012', 'REF013', 'REF014', 'REF016', 'REF017', 'REF018', 'REF019', 'REF020', 'REF021', 'REF022', 'REF023', 'REF026', 'REF027', 'REF028', 'REF029', 'REF030', 'REF031', 'REF032', 'REF033', 'REF034', 'REF037', 'REF038', 'REF039', 'REF040', 'REF042', 'REF043', 'REF044', 'REF046', 'REF047', 'REF048', 'REF049', 'REF050', 'REF051', 'REF054', 'REF056', 'REF058', 'REF059', 'REF060', 'REF061', 'REF062', 'REF063', 'REF064', 'REF065', 'REF066', 'REF067', 'REF068', 'REF069', 'REF070', 'REF071', 'REF072', 'REF074', 'REF075', 'REF077', 'REF078', 'REF079', 'REF080', 'REF081', 'REF082', 'REF083', 'REF084', 'REF085', 'REF086', 'REF087', 'REF088', 'REF089', 'REF090', 'REF091', 'REF092', 'REF093', 'REF094', 'REF095', 'REF096', 'REF098', 'REF099', 'REF104', 'REF107', 'REF115', 'REF124', 'REF130', 'REF135', 'REF141', 'REF142', 'REF152', 'REF153', 'REF154', 'REF158', 'REF159', 'REF160', 'REF161', 'REF162', 'REF163', 'REF164', 'REF165', 'REF166', 'REF167', 'REF169', 'REF170', 'REF171', 'REF172', 'REF173', 'REF174', 'REF175', 'REF176', 'REF177', 'REF178', 'REF179', 'REF180', 'REF181', 'REF182', 'REF183', 'REF184', 'REF185', 'REF186', 'REF187', 'REF188', 'REF189', 'REF190', 'REF191', 'REF192', 'REF193', 'REF194', 'REF195', 'REF196', 'REF197', 'REF198', 'REF199', 'REF200', 'REF201', 'REF202', 'REF203', 'REF204', 'REF205', 'REF206', 'REF207', 'REF208', 'REF209', 'REF210', 'REF211', 'REF212', 'REF213', 'REF214', 'REF215', 'REF216', 'REF217', 'REF218', 'REF219', 'REF220', 'REF221', 'REF222', 'REF223', 'REF225', 'REF226', 'REF227', 'REF228', 'REF229', 'REF230', 'REF231', 'REF232', 'REF233', 'REF234']

### Avisos de Atenção

- [AVISO] 2 ID(s) aguardando sincronização em `01_identificacao_bruta_enriquecido.csv`.
- [AVISO] 2 ID(s) aguardando sincronização em `01_identificacao_completa.csv`.
- [AVISO] DOIs fora do padrão canonicalizado `https://doi.org/10.xxxx/...` em `01_identificacao_bruta_enriquecido.csv`: ['REF004', 'REF026', 'REF041', 'REF076', 'REF085', 'REF087', 'REF089', 'REF129', 'REF136', 'REF144', 'REF156', 'REF163', 'REF172', 'REF176', 'REF179']
- [AVISO] DOIs fora do padrão canonicalizado `https://doi.org/10.xxxx/...` em `01_identificacao_completa.csv`: ['REF004', 'REF026', 'REF041', 'REF076', 'REF085', 'REF087', 'REF089', 'REF129', 'REF136', 'REF144', 'REF156', 'REF163', 'REF172', 'REF176', 'REF179']
