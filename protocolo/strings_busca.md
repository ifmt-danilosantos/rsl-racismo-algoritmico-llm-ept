# Protocolo de Busca e Estratégia de Recuperação (PRISMA)

Este documento registra os descritores, as expressões booleanas (*strings*), os filtros aplicados e os resultados brutos recuperados em cada base de dados científica, visando assegurar a reprodutibilidade e a auditabilidade da Revisão Sistemática da Literatura (RSL).

---

## 1. Parâmetros Gerais do Levantamento

* **Questão norteadora:** Como a gestão pedagógica na Educação Profissional e Tecnológica (EPT) pode orientar os docentes na avaliação crítica de conteúdos gerados por Grandes Modelos de Linguagem (LLMs), de modo a mitigar vieses raciais e assegurar a efetividade das políticas afirmativas?
* **Período de execução das buscas:** Novembro de 2026.
* **Recorte temporal das publicações:** 2016 a 2026.
* **Idiomas contemplados:** Português e Inglês.
* **Bases de dados consultadas:**
  1. Portal de Periódicos da CAPES (acesso institucional via Comunidade Acadêmica Federada — CAFe).
  2. *Scientific Electronic Library Online* (SciELO).
  3. Google Scholar.

---

## 2. Grupos Semânticos de Descritores

Os termos de busca foram estruturados em três eixos conceituais combinados por operadores booleanos (`AND` e `OR`):

* **Grupo 1 — Inteligência Artificial e Vieses:**
  `"racismo algorítmico"`, `"viés algorítmico"`, `"vieses algorítmicos"`, `"inteligência artificial"`, `"modelos de linguagem"`, `LLM`, `"IA generativa"`, `ChatGPT`, `Gemini`.
* **Grupo 2 — Educação, Currículo e Relações Étnico-Raciais:**
  `educação`, `ensino`, `"prática pedagógica"`, `"material didático"`, `"formação docente"`, `currículo`, `"educação antirracista"`, `"relações étnico-raciais"`, `"Lei 10.639"`, `"Lei 11.645"`.
* **Grupo 3 — Educação Profissional e Tecnológica (EPT):**
  `"educação profissional"`, `"educação tecnológica"`, `EPT`, `"instituto federal"`, `"ensino técnico"`, `"curso técnico"`.

---

## 3. Expressões Booleanas (*Strings*) e Filtros Aplicados

Como a busca combinada inicial no Portal de Periódicos da CAPES retornou resultado nulo e a *string* consolidada no Google Scholar (*String 4 Original*) apresentou elevado volume de ruído informacional, a estratégia no Google Scholar foi desmembrada em três subexpressões específicas (*String 4a*, *String 4b* e *String 4c*), aplicando comandos de refinamento (`intitle:`, `filetype:pdf` e exclusão por `-` para teses, dissertações e anexos, sem citações e patentes).

| ID | Escopo e Idioma | Expressão Booleana Exata | Bases Aplicadas |
| :--- | :--- | :--- | :--- |
| **String 1** | Intersecção direta na EPT (Português) | `("racismo algorítmico" OR "viés algorítmico" OR "inteligência artificial" OR "modelos de linguagem" OR "IA generativa") AND ("educação profissional" OR "educação tecnológica" OR "EPT" OR "instituto federal") AND ("relações étnico-raciais" OR "antirracista" OR "diversidade" OR "inclusão" OR "Lei 10.639")` | CAPES, SciELO, Google Scholar |
| **String 2** | IA, vieses e educação/currículo (Português) | `("racismo algorítmico" OR "viés algorítmico" OR "vieses algorítmicos") AND ("inteligência artificial" OR "modelos de linguagem" OR "IA generativa" OR "ChatGPT" OR "Gemini") AND ("educação" OR "ensino" OR "material didático" OR "formação docente" OR "currículo")` | CAPES, SciELO, Google Scholar |
| **String 3** | Literatura internacional sobre vieses em LLMs na educação (Inglês) | `("algorithmic racism" OR "racial bias" OR "algorithmic bias") AND ("large language models" OR "LLM" OR "generative AI" OR "ChatGPT") AND ("education" OR "teaching" OR "curriculum" OR "educational materials")` | CAPES, SciELO, Google Scholar |
| **String 4 (Original)** | Refinada geral — substituída pelo desmembramento 4a/4b/4c (Português) | `intitle:("racismo algorítmico" OR "viés algorítmico" OR "inteligência artificial" OR "IA generativa") ("educação" OR "ensino" OR "educação profissional" OR "instituto federal") AND ("étnico-raciais" OR "antirracista" OR "diversidade" OR "viés") "ISSN" -"apresentado ao" -"dissertação" -"tese" -"anexo" filetype:pdf` | Google Scholar |
| **String 4a** | Racismo/viés algorítmico e educação (Português) | `intitle:("racismo algorítmico" OR "viés algorítmico" OR "vieses algorítmicos") intitle:("educação" OR "ensino" OR "escola" OR "currículo" OR "docente" OR "pedagógica") "ISSN" -"apresentado ao" -"dissertação" -"tese" -"anexo" filetype:pdf` | Google Scholar |
| **String 4b** | IA generativa/LLM, viés racial e educação (Português) | `intitle:("inteligência artificial" OR "IA generativa" OR "modelos de linguagem" OR "ChatGPT") intitle:("educação" OR "ensino" OR "educação profissional" OR "instituto federal") ("racismo" OR "étnico-raciais" OR "antirracista" OR "viés racial") "ISSN" -"apresentado ao" -"dissertação" -"tese" -"anexo" filetype:pdf` | Google Scholar |
| **String 4c** | Educação antirracista e EPT/Institutos Federais (Português) | `intitle:("educação antirracista" OR "relações étnico-raciais" OR "10.639") intitle:("educação profissional" OR "instituto federal" OR "ensino técnico" OR "EPT") "ISSN" -"apresentado ao" -"dissertação" -"tese" -"anexo" filetype:pdf` | Google Scholar |

---

## 4. Quantitativo Recuperado por Base e *String* (v1.0.0)

Os 234 registros brutos exportados para o arquivo `dados/01_identificacao_bruta.csv` distribuem-se da seguinte forma:

| Base de Dados | String Aplicada | Registros Recuperados ($n$) | Faixa de IDs (`id_ref`) |
| :--- | :--- | :---: | :--- |
| **Google Scholar** | String 4a | 82 | Consultar `01_identificacao_bruta.csv` |
| **Google Scholar** | String 4b | 22 | Consultar `01_identificacao_bruta.csv` |
| **Google Scholar** | String 4c | 124 | Consultar `01_identificacao_bruta.csv` |
| **SciELO** | String 2 | 5 | Consultar `01_identificacao_bruta.csv` |
| **SciELO** | String 3 | 1 | Consultar `01_identificacao_bruta.csv` |
| **Portal CAPES (CAFe)** | Strings 1, 2 e 3 | 0 | — |
| **TOTAL** | — | **234** | **`REF-001` a `REF-234`** |

---

## 5. Critérios de Elegibilidade (Inclusão e Exclusão)

* **Critérios de Inclusão (CI):**
  * **CI1:** Artigos publicados em periódicos revisados por pares ou trabalhos completos publicados em anais de eventos científicos das áreas de Educação ou Computação e Sociedade.
  * **CI2:** Publicações divulgadas entre 2016 e 2026.
  * **CI3:** Textos redigidos em português ou inglês, disponíveis na íntegra (*open access* ou via Portal CAPES/CAFe).
  * **CI4:** Estudos que analisem impactos de vieses algorítmicos ou raciais na educação, critérios de avaliação de recursos didáticos gerados por IA ou políticas de inclusão étnico-racial mediadas por tecnologias digitais na EPT.

* **Critérios de Exclusão (CE):**
  * **CE1:** Registros duplicados entre as bases ou com falha/corrupção de arquivo.
  * **CE2:** Resumos simples ou expandidos, resenhas, editoriais, matérias jornalísticas, textos opinativos sem revisão por pares e monografias/trabalhos de conclusão de curso.
  * **CE3:** Publicações anteriores a 2016.
  * **CE4:** Estudos exclusivamente técnicos de Engenharia de Software ou treinamento de redes neurais sem interface com educação, ética ou gestão pedagógica.
