# Documentação Técnica: `cache_negativo.py`

## 1. Visão Geral e Papel na Arquitetura

O módulo `scripts/cache_negativo.py` é o **componente compartilhado de otimização de chamadas externas e controle de estado negativo** utilizado pelos scripts de enriquecimento bibliográfico (`enriquecer_metadados.py` e `extrair_resumos_palavras_chave.py`).

Em execuções iterativas do pipeline RSL/PRISMA, registros pertencentes à literatura cinzenta, anais locais ou documentos sem DOI frequentemente não retornam metadados nas APIs públicas (Crossref, OpenAlex, Semantic Scholar, CORE). Sem um mecanismo de memória persistente, cada nova execução do pipeline repetiria dezenas de requisições HTTP infrutíferas, aumentando o tempo de processamento e o risco de bloqueio por limite de taxa (*rate-limit HTTP 429*).

O módulo centraliza esse controle no arquivo JSON `logs/.cache_consultas_sem_retorno.json`, isolando o histórico por etapa (`etapa`).

## 2. Regras de Negócio e Lógica de Funcionamento

### 2.1. Assinatura Criptográfica Determinística (`gerar_assinatura_registro`)

Para evitar que um registro fique permanentemente bloqueado mesmo após o pesquisador corrigir manualmente seu título, ano, autores ou DOI na planilha, o cache negativo **não se baseia apenas no `id_ref`**.

* A função `gerar_assinatura_registro(campos)` ordena alfabeticamente as chaves relevantes da busca, normaliza os valores (`strip().lower()`), concatena no formato `chave:valor` separado por `|` e gera um *hash* `SHA-256` truncado em `16` caracteres.

* **Regra de Invalidação Automática:** Se qualquer metadado usado como chave de busca for editado pelo pesquisador (ex.: correção de ortografia no título ou inserção manual de DOI), a assinatura muda, `deve_pular()` retorna `False` e o registro é automaticamente reconsultado nas APIs.

### 2.2. Ciclo de Vida da Entrada no Cache (`CacheNegativo`)

1. **Verificação (`deve_pular(id_ref, assinatura)`):**

   * Retorna `False` imediatamente se o cache estiver desativado (`ativo=False`, acionado via flag `--forcar-reconsulta` nos scripts consumidores).

   * Consulta a entrada da etapa atual (`enriquecer_metadados` ou `extrair_resumos`). Caso o `id_ref` exista com a mesma `assinatura` e não tenha expirado (`_expirou()`), retorna `True` para pular as requisições HTTP.

2. **Registro de Falha (`registrar_falha(id_ref, assinatura, motivo)`):**

   * Armazena a `assinatura`, o `motivo` técnico da ausência (ex.: `"sem_novos_metadados"`, `"sem_resumo_ou_kw_nas_fontes"`), o carimbo temporal em UTC (`%Y-%m-%d %H:%M:%S UTC`) e o contador incremental de `tentativas` para aquela assinatura.

3. **Promoção / Limpeza (`limpar_registro(id_ref)`):**

   * Caso uma nova consulta (por alteração de metadados, expiração de TTL ou `--forcar-reconsulta`) recupere com sucesso os dados faltantes, o registro é removido imediatamente do cache negativo.

### 2.3. Suporte Opcional a TTL (Expiração Temporal)

* O construtor `CacheNegativo(etapa, ativo=True, ttl_dias=None)` aceita um prazo opcional de validade em dias (`ttl_dias`).

* Quando configurado, `_expirou()` calcula a diferença em dias entre `ultima_tentativa` e o horário atual em UTC. Se $\text{idade} \ge \text{ttl\_dias}$, o registro volta a ser elegível para consulta, permitindo capturar obras *Online First* ou *preprints* indexados posteriormente pelas bases.

### 2.4. Persistência Atômica e Preservação entre Etapas (`salvar`)

* **Escrita Preguiçosa (*Dirty Flag*):** A flag interna `self._alterado` evita operações de I/O em disco caso nenhuma entrada tenha sido adicionada, atualizada ou removida durante a execução, sendo redefinida para `False` logo após o salvamento.

* **Isolamento Multi-Etapa:** Antes de gravar, relê o arquivo `logs/.cache_consultas_sem_retorno.json` para preservar os dicionários das demais etapas e ordena as chaves por `id_ref` para manter o arquivo legível e auditável.

* **Escrita Atômica (`os.replace` via `.tmp`):** Grava o conteúdo JSON primeiro em `.cache_consultas_sem_retorno.json.tmp` em `UTF-8` e realiza a substituição atômica via `os.replace()`, garantindo que interrupções (`Ctrl+C` dentro de blocos `try ... finally`) não corrompam o histórico acumulado.

## 3. Estrutura do Arquivo Persistido (`logs/.cache_consultas_sem_retorno.json`)

```json
{
  "enriquecer_metadados": {
    "REF_042": {
      "assinatura": "a1b2c3d4e5f60718",
      "motivo": "sem_novos_metadados",
      "tentativas": 1,
      "ultima_tentativa": "2026-12-07 23:45:10 UTC"
    }
  },
  "extrair_resumos": {
    "REF_042": {
      "assinatura": "9f8e7d6c5b4a3210",
      "motivo": "sem_resumo_ou_kw_nas_fontes",
      "tentativas": 1,
      "ultima_tentativa": "2026-12-07 23:46:02 UTC"
    }
  }
}
```