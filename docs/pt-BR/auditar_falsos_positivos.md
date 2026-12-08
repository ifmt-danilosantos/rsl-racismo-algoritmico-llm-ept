# Documentação Técnica: `auditar_falsos_positivos.py`

## 1. Visão Geral e Papel na Arquitetura

O script `scripts/auditar_falsos_positivos.py` é o **auditor pós-enriquecimento de coerência semântica e lexical** do pipeline RSL/PRISMA.

Mesmo com travas rigorosas de título, ano e autoria durante o enriquecimento (`enriquecer_metadados.py` e `extrair_resumos_palavras_chave.py`), portais OJS, repositórios institucionais e agregadores podem associar um DOI ou URL de **número completo da revista, apresentação de dossiê, expediente ou obra homônima** a um registro legítimo. Este script atua sobre `dados/01_identificacao_completa.csv` (`01c`) cruzado com `dados/02_triagem_decisao.csv` (`02`) para detectar essas discrepâncias antes da triagem e leitura na íntegra.

## 2. Regras de Negócio e Lógica de Detecção

### 2.1. Higienização Prévia Unificada

Antes de avaliar qualquer registro, tanto `titulo` quanto `resumo` passam por `limpar_texto_bibliografico()` (de `normalizacao_campos.py`), garantindo remoção de tags HTML/JATS residuais, decodificação de entidades e reparo de *mojibake*. Registros sem resumo válido (`""`) são ignorados na auditoria.

### 2.2. Detecção de Padrões Genéricos de Periódicos e Coletâneas (`PADROES_GENERICOS`)

O resumo normalizado é verificado contra expressões regulares que identificam textos não-artigo típicos de *scraping* em portais acadêmicos (atribuindo imediatamente `score = 0.0`):

* Apresentações de dossiês, revistas ou coletâneas (`"apresentação do dossiê"`, `"apresentação da revista"`, `"esta coletânea"`);

* Resumos institucionais de e-books e biografias de organizadores (`"e-book ... reúne um conjunto"`, `"biografia dos organizadores"`);

* Metadados administrativos de periódicos OJS (`"ficha catalográfica"`, `"diretrizes para autores"`, `"expediente editorial"`, `"table of contents"`, `"editorial team"`).

### 2.3. Filtro de Extensão Mínima

Resumos recuperados com menos de `100` caracteres são sinalizados com `score = 0.10` (`"Resumo excessivamente curto (< 100 caracteres)"`), pois costumam representar *snippets* truncados, avisos de acesso restrito ou legendas de metadados.

### 2.4. Sobreposição de Radicais Lexicais Trilíngues (`extrair_radicais`)

Para comparar o tema do título com o conteúdo do resumo sem depender de flexões morfológicas:

1. Remove acentuação (`NFKD`), pontuação e *stopwords* trilíngues (Português, Inglês e Espanhol), incluindo termos metodológicos genéricos (`"artigo"`, `"estudo"`, `"pesquisa"`, `"análise"`, `"study"`, `"paper"`, `"estudio"`).

2. Reduz tokens significativos ($\ge 3$ caracteres) ao seu **radical de 5 caracteres** (`token[:5]`), preservando números inteiros (ex.: anos ou versões de modelos) na íntegra.

3. Calcula o índice de compatibilidade:
   $$\text{Score} = \frac{|R_{\text{título}} \cap R_{\text{resumo}}|}{|R_{\text{título}}|}$$
   onde $R_{\text{título}}$ e $R_{\text{resumo}}$ são os conjuntos de radicais extraídos. Por padrão, registros com $\text{Score} < 0.25$ (`LIMIAR_COMPATIBILIDADE_PADRAO = 0.25`, configurável via `--limiar`) são sinalizados.

### 2.5. Salvaguarda para Obras Bilíngues (`detectar_idioma_predominante`)

Em revistas ibero-americanas (SciELO/OJS), é comum o registro coletado possuir título em **Português/Espanhol** enquanto o resumo recuperado via Crossref/OpenAlex está em **Inglês** (ou vice-versa), resultando em baixa interseção lexical mesmo quando o artigo é autêntico.

* O script classifica o idioma predominante do título e do resumo com base na frequência de *stopwords* exclusivas (`STOPWORDS_PT_ES` vs. `STOPWORDS_EN`).

* Quando o score fica abaixo do limiar mas os idiomas detectados são opostos (`pt_es` $\leftrightarrow$ `en`), o diagnóstico emite um aviso específico (`"Possível obra bilíngue (título e resumo em idiomas distintos — conferir antes de bloquear)"`) e **omite automaticamente** o ID do bloco JSON sugerido para bloqueio imediato na *blacklist*.

## 3. Priorização PRISMA e Curadoria da Blacklist

Os registros sinalizados são ordenados na tabela de auditoria por **criticidade operacional**:

1. **Status na Triagem (`02_triagem_decisao.csv`):** Estudos marcados como `"Aprovado"` (`prioridade = 0`) aparecem no topo, seguidos de `"Pendente"` e `"Excluído"` (`prioridade = 1`).

2. **Natureza da Divergência:** Colisões temáticas reais (`bilingue = False`) antecedem possíveis obras bilíngues (`bilingue = True`).

3. **Menor Compatibilidade (`score`):** Ordenação crescente do índice de sobreposição lexical.

## 4. Artefato Gerado e Persistência Atômica

O relatório `logs/relatorio_falsos_positivos.md` é gravado de forma atômica (`.md.tmp` $\rightarrow$ `os.replace()`) e contém:

* **Seção 1 — Tabela de Diagnóstico:** Lista completa com `id_ref`, status na triagem, indicador se o ID já consta em `protocolo/blacklist_enriquecimento.json`, percentual de compatibilidade, diagnóstico, trecho do título/resumo, termos ausentes e link direto para conferência.

* **Seção 2 — Bloco JSON Pronto para `blacklist_enriquecimento.json`:** Gera um objeto JSON válido contendo apenas os novos candidatos críticos (excluindo IDs já bloqueados e possíveis obras bilíngues), pronto para ser revisado e colado em `"ids_bloqueados"` antes de reexecutar o enriquecimento.

## 5. Exemplos de Uso via CLI

```bash
# Executa auditoria padrão em dados/01_identificacao_completa.csv
python scripts/auditar_falsos_positivos.py

# Ajusta o limiar mínimo de compatibilidade lexical para 30%
python scripts/auditar_falsos_positivos.py --limiar 0.30

# Audita um arquivo CSV alternativo
python scripts/auditar_falsos_positivos.py --entrada dados/01_identificacao_bruta_enriquecido.csv
```