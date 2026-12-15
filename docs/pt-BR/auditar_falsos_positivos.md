# Documentação Técnica: `auditar_falsos_positivos.py`

## 1. Visão Geral e Papel na Arquitetura

O script `scripts/auditar_falsos_positivos.py` atua como o **auditor pós-enriquecimento de coerência semântica e lexical** da Família 01 no pipeline RSL/PRISMA.

Mesmo com travas de título, autoria e ano durante o enriquecimento e a extração (`enriquecer_metadados.py` e `extrair_resumos_palavras_chave.py`), portais OJS, repositórios institucionais e agregadores podem associar um DOI ou URL de **número completo da revista, apresentação de dossiê, expediente, biografia de organizadores ou obra homônima** a um registro legítimo. Este script avalia `dados/01_identificacao_completa.csv` (`01_identificacao_completa` via `datapackage.json`) cruzado com `dados/02_triagem_decisao.csv` (`02_triagem_decisao`) e `protocolo/blacklist_enriquecimento.json` para identificar essas discrepâncias antes da triagem e da leitura na íntegra.

O módulo implementa o contrato `EtapaPipeline` (`executar(config, dry_run) -> ResultadoEtapa`) e o padrão CLI unificado (`executar_cli_etapa`), integrando-se à infraestrutura compartilhada em `scripts/base/` (`ConfigGlobal`, `ResultadoEtapa`, `CodigoRetorno`, `obter_logger`, `registrar_separador_etapa`, `resolver_recurso_datapackage`, `salvar_texto_atomico`, `limpar_texto_bibliografico`, `remover_acentos`, `extrair_radicais_lexicais` e `detectar_idioma_predominante`).

### 1.1. Parâmetros Governáveis (`ParametrosAuditoriaFP`)

Os parâmetros de execução são encapsulados em `ParametrosAuditoriaFP.a_partir_config(config, limiar_override)`:

- `limiar_compatibilidade` (`float`): lido de `FP_LIMIAR_COMPATIBILIDADE` em `ConfigGlobal`, com fallback para `LIMIAR_COMPATIBILIDADE_PADRAO` (que por sua vez reflete `LIMIAR_COMPATIBILIDADE_RESUMO`, padrão `0.25`). Pode ser sobrescrito via argumento `--limiar` ou parâmetro `limiar` em `executar()`.
- `min_chars_resumo` (`int`): lido de `FP_MIN_CHARS_RESUMO` em `ConfigGlobal`, com fallback para `EXTENSAO_MINIMA_RESUMO_AUDITORIA` (padrão `100`).

### 1.2. Resolução de Caminhos e Entradas

A função `resolver_caminhos(entrada_cli, triagem_cli)` resolve os arquivos de entrada usando `resolver_recurso_datapackage()` com fallbacks em `base/constantes.py`, permitindo sobrescritas relativas ou absolutas ancoradas em `DIRETORIO_RAIZ`:

- **Base de identificação completa:** recurso `01_identificacao_completa` (padrão `dados/01_identificacao_completa.csv`), configurável via `--entrada` ou `entrada`.
- **Base de triagem:** recurso `02_triagem_decisao` (padrão `dados/02_triagem_decisao.csv`), configurável via `arquivo_triagem` em `executar()`.
- **Blacklist de enriquecimento:** `protocolo/blacklist_enriquecimento.json` (`ARQUIVO_BLACKLIST_ENRIQUECIMENTO`), lida por `carregar_blacklist()` suportando `"ids_bloqueados"` como `dict` ou `list`.

---

## 2. Regras de Negócio e Lógica de Detecção

### 2.1. Higienização Prévia e Filtro de Resumo Vazio

Antes de avaliar cada linha, `titulo` e `resumo` são higienizados com `limpar_texto_bibliografico()`, removendo tags HTML/JATS residuais, decodificando entidades e reparando *mojibake*. Registros com `resumo` vazio após a limpeza são ignorados (`total_com_resumo` contabiliza apenas obras com resumo não vazio).

### 2.2. Detecção de Padrões Genéricos (`PADROES_GENERICOS` e `avaliar_compatibilidade`)

Após normalização (`normalizar()`, que remove acentos via `remover_acentos()` e substitui caracteres não alfanuméricos por espaço), o resumo higienizado é testado contra `_PADROES_GENERICOS_COMPILADOS` (`PADROES_GENERICOS`):

- Apresentações de dossiês, revistas ou coletâneas (`"apresentação do dossiê"`, `"apresentação da revista"`, `"esta coletânea"`, `"conheça o vol\."`);
- Descrições institucionais de e-books e biografias (`"e-book ... reúne um conjunto"`, `"biografia dos organizadores"`);
- Metadados administrativos e editoriais (`"ficha catalográfica"`, `"diretrizes para autores"`, `"expediente editorial"`, `"table of contents"`, `"editorial team"`).

Quando há correspondência, `avaliar_compatibilidade()` retorna `score = 0.0` e o diagnóstico `"Resumo genérico de coletânea/dossiê/e-book/expediente"`.

### 2.3. Filtro de Extensão Mínima

Resumos higienizados com comprimento estritamente menor que `min_chars_resumo` (padrão `100` caracteres) recebem `score = 0.10` e o alerta `"Resumo excessivamente curto (< <min_chars_resumo> caracteres)"`, sinalizando trechos truncados, avisos de acesso restrito ou legendas incompletas.

### 2.4. Sobreposição de Radicais Lexicais (`extrair_radicais`)

Para comparar a aderência lexical entre `titulo` e `resumo` sem depender de flexões:

1. `extrair_radicais()` normaliza o texto e percorre os tokens resultantes, descartando tokens com menos de `3` caracteres ou presentes em `STOPWORDS` (`STOPWORDS_PT_ES | STOPWORDS_EN`, incluindo termos genéricos como `"artigo"`, `"estudo"`, `"pesquisa"`, `"análise"`, `"study"`, `"paper"`, `"article"`, `"estudio"`).
2. Tokens numéricos puros (`token.isdigit()`) são mantidos na íntegra; demais tokens são truncados aos `5` primeiros caracteres (`token[:5]`). Caso nenhum radical seja obtido diretamente, há fallback para `extrair_radicais_lexicais(limpo)` da camada `base`.
3. O índice de compatibilidade é calculado por:

   $$\text{Score} = \frac{|R_{\text{título}} \cap R_{\text{resumo}}|}{|R_{\text{título}}|}$$

   onde $R_{\text{título}}$ e $R_{\text{resumo}}$ são os conjuntos de radicais extraídos. Se $R_{\text{título}}$ estiver vazio, `avaliar_compatibilidade()` retorna `(1.0, [], "")`.

4. Quando `score < limiar`, `_coletar_tokens_ausentes()` identifica tokens do título com tamanho $\ge 4$ (fora de `STOPWORDS`) cujo radical de 5 caracteres (ou número) não aparece em `radicais_resumo`, preservando a ordem da primeira ocorrência.

### 2.5. Salvaguarda para Obras Bilíngues (`detectar_idioma_predominante`)

Em bases com publicações em português, espanhol e inglês, títulos e resumos em idiomas distintos podem reduzir a interseção lexical mesmo em registros legítimos:

- `detectar_idioma_predominante()` conta ocorrências de `STOPWORDS_PT_ES` e `STOPWORDS_EN` (exigindo ao menos `2` ocorrências para classificar como `"en"` ou `"pt_es"`, com fallback para `base.detectar_idioma_predominante()` mapeando `"pt"` e `"es"` para `"pt_es"`).
- Em `_classificar_alerta_baixa_compatibilidade()`, quando os idiomas predominantes de `titulo` e `resumo_limpo` pertencem a `{"en", "pt_es"}` e diferem entre si, o alerta passa a ser `"Possível obra bilíngue (título e resumo em idiomas distintos — conferir antes de bloquear)"` (marcando `bilingue = True`). Caso contrário, utiliza `"Baixa correspondência temática entre título e resumo"`.

---

## 3. Priorização, Classificação e Retorno da Etapa

Em `auditar_registros()`, são sinalizados os registros com resumo cujo `score < limiar` ou que produziram `alerta` não vazio. A lista `suspeitos` é ordenada pela chave:

1. `prioridade`: `0` quando `status_triagem == "Aprovado"` (consultando `mapa_triagem` por `id_ref`, depois `row["status_triagem"]`, com padrão `"Pendente"`), e `1` para os demais status;
2. `bilingue`: `False` antes de `True`, priorizando colisões lexicais diretas sobre possíveis obras bilíngues;
3. `score`: menor compatibilidade primeiro;
4. `id_ref`: ordenação alfabética como critério de desempate.

A lista `novos_suspeitos` filtra `suspeitos` mantendo apenas registros com `not na_blacklist` e `not bilingue`.

### 3.1. Métricas, Alertas e Códigos de Retorno (`ResultadoEtapa`)

A função `executar()` retorna um `ResultadoEtapa` (`etapa="auditar_falsos_positivos"`, `familia="01"`) com:

- **Métricas registradas:** `obras_totais`, `obras_com_resumo`, `registros_sinalizados`, `novos_candidatos_blacklist`, `aprovados_sinalizados` e `possiveis_bilingues`.
- **Alerta e código de retorno:** quando `novos_suspeitos` não está vazio ou `aprovados_suspeitos > 0`, `executar()` registra um alerta via `resultado.registrar_alerta()` e define `resultado.codigo_retorno = CodigoRetorno.ALERTA_NAO_BLOQUEANTE` (`2`). Ausência de arquivo de entrada ou falha de leitura em CSV registra erro e mantém `CodigoRetorno.ERRO_BLOQUEANTE` (`1`).
- **Modo `dry_run`:** quando `dry_run=True`, executa a auditoria em memória e preenche métricas/alertas sem gravar o arquivo de relatório nem registrá-lo em `artefatos_gerados`.

---

## 4. Artefato Gerado e Persistência Atômica

Quando `dry_run=False`, `renderizar_relatorio_markdown()` gera `logs/relatorio_falsos_positivos.md` (`ARQUIVO_RELATORIO`), persistido de forma atômica por `salvar_texto_atomico()` (arquivo temporário + `os.replace()`). O relatório contém:

- **Cabeçalho de execução:** carimbo UTC, bases auditadas (caminhos relativos a `DIRETORIO_RAIZ` em POSIX quando aplicável), total de obras, obras com resumo avaliado, limiar percentual, total sinalizado e contagem de novos candidatos para blacklist.
- **Seção 1 — Registros Sinalizados (Ordenados por Criticidade):** tabela com `ID`, `Status`, `Blacklist?` (`Sim` ou `**Não**`), `Compat.` (`score * 100:.0f%`), `Diagnóstico`, `Título Original` (até 120 caracteres), `Início do Resumo Recuperado` (até 180 caracteres), `Termos Ausentes` (até 6 termos) e `Link / DOI` (formatado como `[Link](...)` quando inicia com `http`).
- **Seção 2 — Bloco JSON Pronto para `protocolo/blacklist_enriquecimento.json`:** objeto JSON com `novos_suspeitos` (excluindo IDs já presentes na blacklist e possíveis obras bilíngues), mapeando cada `id_ref` para uma descrição contendo diagnóstico, percentual de compatibilidade e início do resumo, pronto para revisão e inclusão em `"ids_bloqueados"`.

---

## 5. Exemplos de Uso via CLI

```bash
# Executa a auditoria padrão em dados/01_identificacao_completa.csv
python scripts/auditar_falsos_positivos.py

# Ajusta o limiar mínimo de compatibilidade lexical para 30%
python scripts/auditar_falsos_positivos.py --limiar 0.30

# Audita um arquivo CSV alternativo
python scripts/auditar_falsos_positivos.py --entrada dados/01_identificacao_bruta_enriquecido.csv

# Simula em memória sem gravar relatório e emite saída estruturada em JSON
python scripts/auditar_falsos_positivos.py --dry-run --json
```