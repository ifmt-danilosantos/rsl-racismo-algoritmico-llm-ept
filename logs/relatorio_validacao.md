# Relatório de Auditoria de Integridade (Portão de Entrada | Escopo: Família all)

- **Data/Hora da Execução:** `2026-12-09 15:45:48 UTC`
- **Escopo Cumulativo:** `['00', '01', '02', '03', '04']`
- **Status Geral:** **REPROVADO**

## 1. Inventário de Datasets Auditados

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

## 2. Resumo do Fluxo PRISMA (Até a Etapa Atual)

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

- [ERRO] Esquema FAIR dessincronizado em `dados/03_elegibilidade_eixos_tematicos.csv`: faltando no datapackage=['aderencia_problema', 'justificativa'], sobrando no datapackage=[].
- [ERRO] Esquema FAIR dessincronizado em `dados/04_corpus_final_extracao.csv`: faltando no datapackage=['citacao_abnt', 'eixo_principal', 'natureza_estudo', 'dim_1_representatividade', 'dim_2_descolonizacao', 'dim_3_vieses_alucinacoes', 'dim_4_mediacao_docente', 'sintese_achados'], sobrando no datapackage=['titulo', 'autores', 'ano', 'veiculo_publicacao', 'doi_ou_url'].
- [ERRO] Registros com `codigo_criterio` vazio em `00_criterios_inclusao_exclusao.csv` (linhas: [2]).
- [ERRO] Registros duplicados (já removidos na deduplicação) presentes em `02_triagem_decisao.csv`: ['REF130', 'REF167']
- [ERRO] Registros em `02_triagem_decisao` ausentes na base canônica `01`: ['REF130', 'REF167']
- [ERRO] Divergência entre 'Aprovado' em `02_triagem_decisao` (25) e registros em `03_elegibilidade` (186): ['REF002', 'REF003', 'REF006', 'REF007', 'REF009', 'REF010', 'REF011', 'REF012', 'REF013', 'REF014', 'REF016', 'REF017', 'REF018', 'REF019', 'REF020', 'REF021', 'REF022', 'REF023', 'REF026', 'REF027', 'REF028', 'REF029', 'REF030', 'REF031', 'REF032', 'REF033', 'REF034', 'REF037', 'REF038', 'REF039', 'REF040', 'REF042', 'REF043', 'REF044', 'REF046', 'REF047', 'REF048', 'REF049', 'REF050', 'REF051', 'REF054', 'REF056', 'REF058', 'REF059', 'REF060', 'REF061', 'REF062', 'REF063', 'REF064', 'REF065', 'REF066', 'REF067', 'REF068', 'REF069', 'REF070', 'REF071', 'REF072', 'REF074', 'REF075', 'REF077', 'REF078', 'REF079', 'REF080', 'REF081', 'REF082', 'REF083', 'REF084', 'REF085', 'REF086', 'REF087', 'REF088', 'REF089', 'REF090', 'REF091', 'REF092', 'REF093', 'REF094', 'REF095', 'REF096', 'REF098', 'REF099', 'REF104', 'REF107', 'REF115', 'REF124', 'REF130', 'REF135', 'REF141', 'REF142', 'REF152', 'REF153', 'REF154', 'REF158', 'REF159', 'REF160', 'REF161', 'REF162', 'REF163', 'REF164', 'REF165', 'REF166', 'REF167', 'REF169', 'REF170', 'REF171', 'REF172', 'REF173', 'REF174', 'REF175', 'REF176', 'REF177', 'REF178', 'REF179', 'REF180', 'REF181', 'REF182', 'REF183', 'REF184', 'REF185', 'REF186', 'REF187', 'REF188', 'REF189', 'REF190', 'REF191', 'REF192', 'REF193', 'REF194', 'REF195', 'REF196', 'REF197', 'REF198', 'REF199', 'REF200', 'REF201', 'REF202', 'REF203', 'REF204', 'REF205', 'REF206', 'REF207', 'REF208', 'REF209', 'REF210', 'REF211', 'REF212', 'REF213', 'REF214', 'REF215', 'REF216', 'REF217', 'REF218', 'REF219', 'REF220', 'REF221', 'REF222', 'REF223', 'REF225', 'REF226', 'REF227', 'REF228', 'REF229', 'REF230', 'REF231', 'REF232', 'REF233', 'REF234']

### Avisos de Atenção

- [AVISO] (Pré-enriquecimento) Esquema FAIR dessincronizado em `dados/01_identificacao_bruta_enriquecido.csv`: faltando no datapackage=[], sobrando no datapackage=['data_coleta', 'resumo', 'origem_dados', 'bases_encontradas', 'ids_duplicados_agrupados'].
- [AVISO] (Pré-enriquecimento) Esquema FAIR dessincronizado em `dados/01_identificacao_completa.csv`: faltando no datapackage=[], sobrando no datapackage=['data_coleta', 'origem_dados', 'bases_encontradas', 'ids_duplicados_agrupados'].
- [AVISO] 228 registro(s) com `ano` em formato decimal (ex: `2026.0`) serão convertidos para inteiro na etapa de normalização.
- [AVISO] 2 ID(s) aguardando sincronização em `01_identificacao_bruta_enriquecido.csv`.
- [AVISO] 2 ID(s) aguardando sincronização em `01_identificacao_completa.csv`.
- [AVISO] DOIs fora do padrão canonicalizado `https://doi.org/10.xxxx/...` em `01_identificacao_bruta_enriquecido.csv`: ['REF004', 'REF026', 'REF041', 'REF076', 'REF085', 'REF087', 'REF089', 'REF129', 'REF136', 'REF144', 'REF156', 'REF163', 'REF172', 'REF176', 'REF179']
- [AVISO] DOIs fora do padrão canonicalizado `https://doi.org/10.xxxx/...` em `01_identificacao_completa.csv`: ['REF004', 'REF026', 'REF041', 'REF076', 'REF085', 'REF087', 'REF089', 'REF129', 'REF136', 'REF144', 'REF156', 'REF163', 'REF172', 'REF176', 'REF179']
