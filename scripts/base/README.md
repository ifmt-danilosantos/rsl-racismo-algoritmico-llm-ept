# `scripts/base` — Núcleo Compartilhado do Pipeline PRISMA (RSL)

Este pacote centraliza as primitivas de infraestrutura, contratos de dados FAIR, normalização bibliográfica, *matching* lexical e persistência de cache negativo consumidas pelos scripts das famílias `00` a `04` da Revisão Sistemática da Literatura (RSL).

Seu objetivo é eliminar duplicação de código entre etapas, garantir determinismo na higienização e deduplicação de registros e assegurar gravações atômicas em disco.

---

## Estrutura do Pacote

```text
scripts/base/
├── __init__.py                  # Fachada pública (re-exporta símbolos via __all__)
├── constantes.py                # Caminhos canônicos do repositório e esquemas de colunas
├── io_datapackage.py            # Resolução de recursos Frictionless Data e E/S atômica
├── normalizacao_campos.py       # Higienização textual, anos, DOIs e URLs
├── matching_bibliografico.py    # Remoção de acentos, sobrenomes e similaridade de títulos
├── cache_negativo.py            # Cache persistente de consultas sem resultado em APIs
└── README.md                    # Documentação técnica do pacote


## **Referência dos Módulos**

### **1\. `constantes.py`**

Define os caminhos padrão relativos à raiz do repositório e os esquemas ordenados de colunas utilizados como *fallback* caso `datapackage.json` não esteja presente.

* **Diretórios e Arquivos:**  
  * `DIRETORIO_RAIZ`, `DATAPACKAGE_PATH`, `PASTA_DADOS`, `PASTA_LOGS`, `PASTA_PROTOCOLO`  
  * `ARQUIVO_IDENTIFICACAO_BRUTA_PADRAO` (`dados/01_identificacao_bruta.csv`)  
  * `ARQUIVO_IDENTIFICACAO_UNICA_PADRAO` (`dados/01_identificacao_unica.csv`)  
  * `ARQUIVO_IDENTIFICACAO_ENRIQUECIDA_PADRAO` (`dados/01_identificacao_bruta_enriquecido.csv`)  
  * `ARQUIVO_IDENTIFICACAO_COMPLETA_PADRAO` (`dados/01_identificacao_completa.csv`)  
  * `ARQUIVO_TRIAGEM_DECISAO_PADRAO` (`dados/02_triagem_decisao.csv`)  
  * `ARQUIVO_BLACKLIST_ENRIQUECIMENTO` (`protocolo/blacklist_enriquecimento.json`)  
* **Esquemas de Colunas (`tuple[str, ...]`):**  
  * `COLUNAS_IDENTIFICACAO_BRUTA`  
  * `COLUNAS_IDENTIFICACAO_UNICA`  
  * `COLUNAS_IDENTIFICACAO_ENRIQUECIDA`  
  * `COLUNAS_IDENTIFICACAO_COMPLETA`

### **2\. `io_datapackage.py`**

Gerencia a interoperabilidade com o descritor Frictionless Data (`datapackage.json`) e fornece escrita atômica via arquivos temporários (`os.replace`) para evitar corrupção parcial em caso de interrupção.

| Função | Assinatura | Descrição |
| :---- | :---- | :---- |
| resolver\_recurso\_datapackage | (nome\_recurso: str, fallback: Path) \-\> Path | Resolve o caminho físico de um recurso declarado em datapackage.json, retornando fallback se ausente. |
| obter\_esquema\_datapackage | (nome\_recurso: str) \-\> list\[str\] | Extrai a lista ordenada de nomes de campos (schema.fields) de um recurso FAIR. |
| salvar\_csv\_atomico | (df: pd.DataFrame, destino: Path) \-\> None | Persiste um DataFrame em CSV UTF-8 (separador ,) via arquivo .tmp atômico. |
| salvar\_texto\_atomico | (conteudo: str, destino: Path) \-\> None | Grava relatórios Markdown ou arquivos textuais em UTF-8 de forma atômica. |

### **3\. `normalizacao_campos.py`**

Aplica limpeza sintática e padronização semântica sobre metadados extraídos de bases bibliográficas e APIs externas.

| Símbolo | Assinatura / Tipo | Descrição |
| :---- | :---- | :---- |
| PADRAO\_DOI\_CRU | re.Pattern\[str\] | Expressão regular para identificação de identificadores DOI (10.xxxx/...) com ou sem prefixo. |
| limpar\_texto\_bibliografico | (texto: str \| None) \-\> str | Repara *mojibake*, decodifica entidades HTML, remove tags HTML/JATS e colapsa espaços múltiplos. |
| normalizar\_ano | (valor: str \| None) \-\> str | Extrai ano válido de 4 dígitos (YYYY) ou retorna "XXXX" quando indeterminado. |
| extrair\_doi\_puro | (valor: str \| None) \-\> str | Extrai o identificador DOI canônico puro em minúsculas (ex.: 10.1145/...). |
| normalizar\_doi\_ou\_url | (valor: str \| None) \-\> str | Converte DOIs para o formato canônico https\://doi.org/10.xxxx/... ou preserva URLs HTTP/HTTPS válidas. |

### **4\. `matching_bibliografico.py`**

Fornece primitivas determinísticas para comparação de obras científicas nas etapas de deduplicação, enriquecimento e auditoria de falsos positivos.

| Função | Assinatura | Descrição |
| :---- | :---- | :---- |
| remover\_acentos | (texto: str) \-\> str | Remove marcas diacríticas Unicode via normalização NFKD. |
| extrair\_sobrenomes | (autores\_str: str \| None) \-\> set\[str\] | Extrai o conjunto de sobrenomes normalizados (\>= 3 caracteres) a partir de formatos diretos ou invertidos (Sobrenome, Nome). |
| calcular\_similaridade\_titulos | (titulo\_a: str, titulo\_b: str) \-\> float | Calcula a razão de similaridade (\[0.0, 1.0\]) entre dois títulos após normalização lexical. |

### **5\. `cache_negativo.py`**

Evita reconsultas redundantes a APIs externas (OpenAlex, Crossref, Semantic Scholar, CORE) quando um registro já foi pesquisado sem sucesso e seus metadados de entrada não sofreram alteração.

* **`gerar_assinatura_registro(campos: dict[str, str]) -> str`**: Gera um hash determinístico (SHA-256) a partir dos campos bibliográficos relevantes do registro.  
* **`CacheNegativo(etapa: str, ativo: bool = True, caminho_arquivo: Path | None = None)`**:  
  * `deve_pular(id_ref: str, assinatura: str) -> bool`: Indica se o registro possui falha registrada para a mesma assinatura atual.  
  * `registrar_falha(id_ref: str, assinatura: str, motivo: str = "") -> None`: Registra uma tentativa sem sucesso no cache em memória.  
  * `limpar_registro(id_ref: str) -> None`: Remove a entrada do cache quando o registro passa a ser enriquecido com sucesso.  
  * `salvar() -> None`: Persiste o estado do cache em disco de forma atômica.

## **Como Utilizar nos Scripts do Pipeline**

Os scripts localizados em `scripts/` devem adicionar o diretório pai ao `sys.path` e importar diretamente da fachada `base`:

from pathlib import Path  
import sys

sys.path.insert(0, str(Path(\_\_file\_\_).resolve().parent))  
from base import (  
    ARQUIVO\_IDENTIFICACAO\_UNICA\_PADRAO,  
    CacheNegativo,  
    extrair\_doi\_puro,  
    extrair\_sobrenomes,  
    gerar\_assinatura\_registro,  
    limpar\_texto\_bibliografico,  
    normalizar\_ano,  
    normalizar\_doi\_ou\_url,  
    obter\_esquema\_datapackage,  
    resolver\_recurso\_datapackage,  
    salvar\_csv\_atomico,  
    salvar\_texto\_atomico,  
)

## **Diretrizes de Manutenção**

1. **Pureza e Ausência de Efeitos Colaterais:** Módulos dentro de `scripts/base/` não devem executar lógica de CLI (`argparse`) nem disparar chamadas HTTP na importação.  
2. **Compatibilidade de Assinaturas:** Qualquer alteração de assinatura em funções exportadas em `__init__.py` deve ser validada contra a suíte de testes em `tests/test_pipeline_familia_01.py`:  
   python \-m unittest discover \-s tests \-v  
3. **3\. Alinhamento FAIR:** Novas tabelas ou colunas devem ser declaradas primeiramente em `datapackage.json` e espelhadas em `constantes.py`.
