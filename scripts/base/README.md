# `scripts/base` — Núcleo Compartilhado do Pipeline PRISMA (RSL)

Este pacote centraliza as primitivas de infraestrutura, configurações orientadas a dados, contratos de execução de etapas, *logging* estruturado, manifesto de reprodutibilidade (FAIR), cliente HTTP resiliente, resolução de recursos Frictionless Data, normalização bibliográfica, *matching* lexical e persistência de cache negativo consumidas pelos scripts das famílias `00` a `04` da Revisão Sistemática da Literatura (RSL).

Seu objetivo é eliminar duplicação de código entre etapas, garantir determinismo na higienização e deduplicação de registros e assegurar gravações atômicas em disco.

---

## Estrutura do Pacote (11 Arquivos)

```text
scripts/base/
├── __init__.py                  # Fachada pública do pacote compartilhado
├── constantes.py                # Caminhos canônicos, parâmetros e esquemas de colunas
├── config_global.py             # Leitor com cache para dados/00_config_global.csv
├── etapa_protocolo.py           # Protocolos, CodigoRetorno, ResultadoEtapa e helpers CLI
├── io_datapackage.py            # Leitura de datapackage.json, snapshots e escrita atômica
├── http_client.py               # ClienteHTTPResiliente com rate limit e backoff
├── cache_negativo.py            # CacheNegativo persistente em JSON com expiração (TTL)
├── logger.py                    # Logging estruturado em console e arquivo (logs/pipeline.log)
├── manifesto_execucao.py        # ManifestoExecucao com hashes SHA-256 e ambiente (FAIR)
├── matching_bibliografico.py    # Normalização comparativa, similaridade e matching
└── normalizacao_campos.py       # Higienização textual, anos, DOIs e URLs
```

## **Referência dos Módulos**

### **1\. constantes.py**

Define os caminhos padrão relativos à raiz do repositório (DIRETORIO\_RAIZ), a instância CONFIG de ConfigGlobal, os esquemas ordenados de colunas e os limiares/parâmetros padrão do pipeline.

* **Diretórios e Arquivos:**  
  * DIRETORIO\_RAIZ, DATAPACKAGE\_PATH, PASTA\_DADOS, PASTA\_LOGS, PASTA\_PROTOCOLO, PASTA\_FIGURAS, PASTA\_REPORT, PASTA\_HISTORICO\_DADOS  
  * ARQUIVO\_CONFIG\_GLOBAL (dados/00\_config\_global.csv) e CONFIG  
  * ARQUIVO\_IDENTIFICACAO\_BRUTA\_PADRAO (dados/01\_identificacao\_bruta.csv)  
  * ARQUIVO\_IDENTIFICACAO\_UNICA\_PADRAO (dados/01\_identificacao\_unica.csv)  
  * ARQUIVO\_IDENTIFICACAO\_ENRIQUECIDA\_PADRAO (dados/01\_identificacao\_bruta\_enriquecido.csv)  
  * ARQUIVO\_IDENTIFICACAO\_COMPLETA\_PADRAO (dados/01\_identificacao\_completa.csv)  
  * ARQUIVO\_DEDUP\_LOG\_PADRAO (logs/01\_deduplicacao\_log.csv)  
  * ARQUIVO\_TRIAGEM\_DECISAO\_PADRAO (dados/02\_triagem\_decisao.csv)  
  * ARQUIVO\_BLACKLIST\_ENRIQUECIMENTO (protocolo/blacklist\_enriquecimento.json)  
* **Esquemas de Colunas (tuple\[str, ...\]):**  
  * COLUNAS\_IDENTIFICACAO\_BRUTA  
  * COLUNAS\_IDENTIFICACAO\_UNICA  
  * COLUNAS\_IDENTIFICACAO\_ENRIQUECIDA  
  * COLUNAS\_IDENTIFICACAO\_COMPLETA  
* **Parâmetros, Padrões e Conjuntos:**  
  * Limiares e tamanhos: LIMIAR\_SIMILARIDADE\_TITULO\_AUTOR, LIMIAR\_SIMILARIDADE\_TITULO\_ESTRITO, LIMIAR\_SIMILARIDADE\_ENRIQUECIMENTO, LIMIAR\_SIMILARIDADE\_DEDUP\_TITULO\_AUTOR, LIMIAR\_SIMILARIDADE\_DEDUP\_ESTRITO, LIMIAR\_SIMILARIDADE\_AUDITORIA, LIMIAR\_COMPATIBILIDADE\_RESUMO, EXTENSAO\_MINIMA\_RESUMO\_VALIDO, EXTENSAO\_MINIMA\_RESUMO\_AUDITORIA, DIFERENCA\_MAXIMA\_ANOS\_DUPLICATA  
  * Execução, backup e cache: BATCH\_SALVAMENTO\_ENRIQUECIMENTO, TIMEOUT\_REQUISICAO\_HTTP\_SEGUNDOS, MAX\_WORKERS\_VERIFICACAO\_LINKS, CACHE\_NEGATIVO\_ATIVO, CACHE\_NEGATIVO\_TTL\_DIAS, BACKUP\_PRE\_ESCRITA\_ATIVO, BACKUP\_PRE\_ESCRITA\_MAX\_VERSOES, BACKUP\_PRE\_ESCRITA\_ARQUIVOS  
  * Léxicos e sentinelas: PADROES\_MARCADORES\_SERIADOS, PADROES\_RESUMOS\_GENERICOS, STOPWORDS\_PT\_ES, STOPWORDS\_EN, STOPWORDS\_TRILINGUES, SENTINELAS\_NULAS, VEICULOS\_GENERICOS, VEICULOS\_INSUFICIENTES

### **2\. config\_global.py**

Implementa ConfigGlobal, leitor com cache em memória (e *thread lock*) para 00\_config\_global.csv com suporte a criação isolada via de\_dicionario(...) e conversão tipada (get\_str, get\_int, get\_float, get\_bool, get\_tuple, get\_list, get, todas, recarregar, limpar\_cache).

### **3\. etapa\_protocolo.py**

Define o contrato padrão das etapas do pipeline e utilitários de execução:

* **CodigoRetorno(IntEnum)**: SUCESSO, ERRO\_BLOQUEANTE, ERRO, ALERTA\_NAO\_BLOQUEANTE.  
* **ResultadoEtapa**: envelope estruturado com etapa, familia, codigo\_retorno, mensagem, dry\_run, duracao\_segundos, metricas, alertas, erros, artefatos\_gerados, executado\_em e métodos como registrar\_metrica, registrar\_alerta, registrar\_erro, registrar\_artefato, to\_dict e formatar\_resumo\_markdown.  
* **EtapaPipeline e FuncaoEtapa (Protocol)**: definem a assinatura executar(config: ConfigGlobal, dry\_run: bool \= False) \-\> ResultadoEtapa.  
* **invocar\_etapa\_segura e executar\_cli\_etapa**: executam etapas com medição de duração, captura de falhas e saída padronizada via CLI.

### **4\. io\_datapackage.py**

Gerencia a interoperabilidade com o descritor Frictionless Data (datapackage.json), *snapshots* históricos e escrita atômica via arquivos temporários.

| Símbolo | Assinatura | Descrição |
| :---- | :---- | :---- |
| carregar\_datapackage | (datapackage\_path: Path \| None \= None) \-\> dict\[str, Any\] | Carrega e interpreta o arquivo datapackage.json. |
| obter\_recurso\_datapackage | (nome\_recurso: str, datapackage\_path: Path \| None \= None) \-\> dict\[str, Any\] \| None | Retorna o bloco de definição de um recurso específico em datapackage.json. |
| resolver\_recurso\_datapackage | (nome\_recurso: str, fallback: Path \| None \= None, datapackage\_path: Path \| None \= None, diretorio\_raiz: Path \| None \= None) \-\> Path | Resolve o caminho no sistema de arquivos para um recurso declarado em datapackage.json. |
| obter\_esquema\_datapackage | (nome\_recurso: str, datapackage\_path: Path \| None \= None) \-\> list\[str\] | Extrai a lista ordenada de nomes de colunas (schema.fields) de um recurso. |
| obter\_restricoes\_recurso | (nome\_recurso: str, datapackage\_path: Path \| None \= None) \-\> dict\[str, dict\[str, Any\]\] | Extrai constraints e metadados de schema de cada campo do recurso. |
| normalizar\_valor\_por\_enum | (valor: str \| None, valores\_permitidos: list\[str\] \| tuple\[str, ...\], aliases: dict\[str, str\] \| None \= None) \-\> str | Converte um valor bruto para o item canônico de constraints.enum. |
| salvar\_csv\_atomico | (df: pd.DataFrame, destino: Path, criar\_backup: bool \= True) \-\> None | Persiste DataFrame em CSV UTF-8 de forma atômica, com *snapshot* pré-escrita opcional. |
| salvar\_texto\_atomico | (conteudo: str, destino: Path, encoding: str \= 'utf-8') \-\> None | Grava relatórios Markdown, JSON ou logs em UTF-8 de forma atômica. |
| criar\_snapshot\_pre\_escrita, listar\_snapshots, restaurar\_ultimo\_snapshot | helpers de histórico em dados/.historico/ | Criam, listam e restauram *snapshots* datados evitando duplicatas sem alteração de hash. |

### **5\. http\_client.py**

Implementa ClienteHTTPResiliente (com suporte a obter\_instancia() e *context manager* with), aplicando *rate limiting* adaptativo por *host*, leitura de Retry-After e retentativas em status transitórios (429, 500, 502, 503, 504) via requisitar, get, head, get\_json, obter\_taxas\_atuais e fechar.

### **6\. normalizacao\_campos.py**

Aplica limpeza sintática e padronização semântica sobre metadados extraídos de bases bibliográficas e APIs externas.

| Símbolo | Assinatura / Tipo | Descrição |
| :---- | :---- | :---- |
| PADRAO\_DOI\_CRU, PADRAO\_MOJIBAKE, PADRAO\_CONTROLE\_ASCII, SENTINELAS\_NULAS | constantes/padrões de limpeza | Expressões regulares e sentinelas usadas na higienização de campos. |
| reparar\_mojibake | (texto: str) \-\> str | Reverte dupla codificação UTF-8 interpretada como Latin-1/CP1252. |
| limpar\_texto\_bibliografico | (texto: Any) \-\> str | Sanitiza metadados textuais removendo HTML/JATS, *mojibake* e ruídos. |
| reconstruir\_abstract\_openalex | (inverted\_index: dict\[str, list\[int\]\] \| None) \-\> str | Reconstrói o texto contínuo do resumo a partir do índice invertido do OpenAlex. |
| extrair\_doi\_puro | (valor: Any) \-\> str | Extrai o identificador DOI canônico em letras minúsculas. |
| normalizar\_doi\_ou\_url | (valor: Any) \-\> str | Converte DOIs para https\://doi.org/... preservando URLs comuns. |
| normalizar\_ano | (valor: Any) \-\> str | Padroniza o ano de publicação no formato YYYY ou XXXX. |

### **7\. matching\_bibliografico.py**

Fornece primitivas determinísticas para comparação de obras científicas nas etapas de deduplicação, enriquecimento e auditoria de falsos positivos.

| Função | Assinatura | Descrição |
| :---- | :---- | :---- |
| remover\_acentos | (texto: Any) \-\> str | Remove marcas diacríticas Unicode via normalização NFKD. |
| normalizar\_texto\_comparacao | (texto: Any) \-\> str | Normaliza texto removendo HTML/*mojibake*, acentos, pontuação e caixa alta. |
| normalizar\_titulo\_para\_match | (texto: Any) \-\> str | Normaliza um título bibliográfico para comparação e blocagem. |
| chave\_prefixo\_titulo | (titulo: str, tamanho: int \= 18\) \-\> str | Gera chave de blocagem removendo artigos iniciais comuns. |
| extrair\_marcadores\_seriados | (titulo: str) \-\> set\[str\] | Detecta indicadores de partes, volumes, edições ou anos no título. |
| extrair\_sobrenomes | (autores\_str: Any) \-\> set\[str\] | Extrai o conjunto de sobrenomes normalizados de uma string de autores. |
| calcular\_similaridade\_titulos e similaridade\_titulos | (t1: str, t2: str, tamanho\_minimo: int \= 1\) \-\> float | Calcula a similaridade lexical normalizada entre dois títulos. |
| validar\_match\_bibliografico | (titulo\_local: str, titulo\_api: str, sim\_titulo: float, ano\_local: str \= '', ano\_api: int \| str \| None \= None, autores\_local: str \= '', autores\_api: list\[str\] \| str \= '', limiar\_base: float \= 0.8, limiar\_sem\_autor: float \= 0.92, tolerancia\_anos: int \= 1\) \-\> bool | Valida correspondência bibliográfica bloqueando falsos positivos. |
| normalizar\_url\_canonica | (valor: Any) \-\> str | Converte uma URL HTTP(S) em forma canônica comparável. |
| detectar\_idioma\_predominante | (texto: str) \-\> str | Identifica o idioma predominante do texto por contagem de *stopwords*. |
| extrair\_radicais\_lexicais | (texto: str) \-\> set\[str\] | Extrai radicais lexicais significativos truncados aos 5 primeiros caracteres. |

### **8\. cache\_negativo.py**

Evita reconsultas redundantes a APIs externas quando um registro já falhou dentro da janela de expiração (ttl\_dias) e manteve a mesma assinatura de metadados\[cite: 14, 15\].

* **gerar\_assinatura\_registro(campos: dict\[str, Any\]) \-\> str**: gera *hash* SHA-256 determinístico a partir dos campos do registro.  
* **CacheNegativo(etapa: str, ativo: bool \= True, ttl\_dias: int \| None \= None, arquivo\_cache: Path \| None \= None, config: ConfigGlobal \| None \= None)**:  
  * deve\_pular(id\_ref: str, assinatura: str) \-\> bool: indica se há falha válida para id\_ref e assinatura dentro do TTL.  
  * registrar\_falha(id\_ref: str, assinatura: str, motivo: str \= 'nao\_encontrado', timestamp\_utc: datetime \| None \= None) \-\> None: registra ou renova uma falha em UTC.  
  * limpar\_registro(id\_ref: str) \-\> None: remove a entrada após recuperação bem-sucedida.  
  * purgar\_expirados() \-\> int: remove registros vencidos pelo TTL.  
  * salvar() \-\> None: persiste o cache atomicamente em disco se houver alterações.

### **9\. logger.py**

Configura de forma idempotente o *logging* estruturado do pipeline em UTC para console e arquivo (logs/pipeline.log com rotação), incluindo inicializar\_logging, obter\_logger, configurar\_modo\_json e registrar\_separador\_etapa.

### **10\. manifesto\_execucao.py**

Implementa ManifestoExecucao e funções auxiliares (calcular\_sha256\_arquivo, coletar\_inventario\_arquivos, coletar\_ambiente\_execucao) para registrar *hashes* SHA-256 de entradas e saídas, histórico de etapas, ambiente de execução e *snapshot* de configuração em logs/manifesto\_execucao.json.

## **Como Utilizar nos Scripts do Pipeline**

Os scripts localizados em scripts/ devem adicionar o diretório de scripts/ ao sys.path e importar diretamente da fachada base:

```
from pathlib import Path  
import sys

sys.path.insert(0, str(Path(\_\_file\_\_).resolve().parent))  
from base import (  
    ARQUIVO\_IDENTIFICACAO\_UNICA\_PADRAO,  
    CacheNegativo,  
    ClienteHTTPResiliente,  
    CodigoRetorno,  
    ConfigGlobal,  
    ResultadoEtapa,  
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
```

## **Diretrizes de Manutenção**

1. **Pureza e Ausência de Efeitos Colaterais:** módulos dentro de `scripts/base/` não devem executar lógica de CLI (`argparse`) nem disparar chamadas HTTP na importação.  
2. **Compatibilidade de Assinaturas e Testes:** qualquer alteração em símbolos exportados em `base/__init__.py` deve ser validada com a suíte em `scripts/tests/`:

```bash
    pytest scripts/tests
```

3. **Alinhamento FAIR e Resolução em Tempo de Execução:** novas tabelas ou colunas devem ser declaradas em `datapackage.json` e espelhadas em `constantes.py`, evitando capturar valores globais mutáveis como *default* de assinatura de função.
