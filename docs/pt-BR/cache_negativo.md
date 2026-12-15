# Documentação Técnica: `base/cache_negativo.py`

## 1. Visão Geral e Papel na Arquitetura

O módulo `scripts/base/cache_negativo.py` pertence à camada de infraestrutura compartilhada (`scripts/base/`) do pipeline de Revisão Sistemática da Literatura (RSL / protocolo PRISMA). Ele fornece o mecanismo de **cache negativo persistente com expiração baseada em TTL (*Time-To-Live*)** para evitar reconsultas repetitivas a APIs acadêmicas externas em registros que já não retornaram metadados em execuções anteriores.

Na arquitetura do projeto, o módulo é importado pelo pacote `base` (`base/__init__.py`) e consumido principalmente por etapas de enriquecimento e recuperação bibliográfica (como `enriquecer_metadados.py` e `extrair_resumos_palavras_chave.py`), reduzindo latência, consumo de rede e exposição a *rate limits* em execuções iterativas.

## 2. Assinatura Determinística de Registros

Para que correções nos metadados de um registro não permaneçam mascaradas por uma falha antiga, a validação do cache combina o identificador do registro (`id_ref`) a uma assinatura criptográfica calculada a partir dos campos informados:

* `_valor_canonico_assinatura(valor)`: trata `None` e `NaN` (`valor != valor`) como string vazia `""`; caso contrário, converte para `str`, aplica `.strip()` e `.lower()`.

* `gerar_assinatura_registro(campos)`: ordena as chaves de `campos` em ordem lexicográfica, normaliza cada valor via `_valor_canonico_assinatura()`, serializa em JSON determinístico (`json.dumps(..., ensure_ascii=False, sort_keys=True)`) e retorna o *digest* hexadecimal `SHA-256` completo (64 caracteres em letras minúsculas) codificado em `UTF-8`.

* **Invalidação por alteração de metadados:** sempre que o valor normalizado de qualquer campo incluído em `campos` muda, a assinatura `SHA-256` muda e `deve_pular()` passa a retornar `False`, forçando nova consulta.

## 3. Classe `CacheNegativo` e Regras de Funcionamento

A classe `CacheNegativo` gerencia um dicionário de falhas em memória (`self._registros`), controlado por uma flag de modificação (`self._sujo`) e persistido em disco como arquivo JSON.

### 3.1. Inicialização e Carregamento (`__init__` e `_carregar`)

* **Parâmetros do construtor:**
  * `etapa: str`: nome da etapa associada ao cache (`.strip()`).
  * `ativo: bool = True`: habilita ou suspende a supressão de reconsultas em `deve_pular()`.
  * `ttl_dias: int | None = None`: período de validade em dias; quando `None`, consulta `config.get_int("CACHE_NEGATIVO_TTL_DIAS", CACHE_NEGATIVO_TTL_DIAS)` (padrão `30` dias em `base/constantes.py`).
  * `arquivo_cache: Path | None = None`: caminho do JSON de persistência; quando `None`, utiliza `PASTA_LOGS / f".cache_negativo_{self.etapa}.json"`.
  * `config: ConfigGlobal | None = None`: instância de configuração; quando `None`, utiliza `CONFIG`.

* **Carregamento compatível (`_carregar`):** lê o JSON em `UTF-8`. Se o objeto raiz contiver a chave `"registros"`, extrai esse mapeamento; caso contrário, ignora as chaves de cabeçalho (`_CHAVES_CABECALHO_CACHE`: `{"etapa", "ttl_dias", "atualizado_em", "registros"}`) para suportar estruturas planas legadas. Entradas não-dict são convertidas para `{"assinatura": str(v), "timestamp": ""}`. Em qualquer exceção na leitura ou decodificação, inicia `self._registros` vazio (`{}`).

### 3.2. Expiração por TTL e Consulta (`_esta_expirado` e `deve_pular`)

* **Cálculo de expiração (`_esta_expirado`):**
  * Se `self.ttl_dias <= 0`, a entrada não expira (`False`).
  * Interpreta `entrada.get("timestamp")` via `_interpretar_timestamp_utc()`, que aceita strings ISO-8601 (incluindo sufixo `Z`, convertido para `+00:00`, e timestamps *naive*, assumidos como `timezone.utc`).
  * Se o timestamp estiver ausente ou inválido (`None`), retorna `True` para que a entrada seja reavaliada e receba carimbo UTC válido.
  * Quando há `datetime` válido, compara `(agora - dt_registro) >= timedelta(days=self.ttl_dias)`, onde `agora` é `referencia` ou `_agora_utc()` (`datetime.now(timezone.utc)`).

* **Decisão de pular (`deve_pular(id_ref, assinatura)`):**
  1. Se `not self.ativo`, retorna `False`.
  2. Busca `entrada = self._registros.get(id_ref)`; se ausente ou vazia, retorna `False`.
  3. Se `str(entrada.get("assinatura", "")) != assinatura`, retorna `False`.
  4. Se `self._esta_expirado(entrada)`, retorna `False`.
  5. Caso contrário, retorna `True`.

### 3.3. Registro, Limpeza, Purga e Salvamento Atômico

* `registrar_falha(id_ref, assinatura, motivo="nao_encontrado", timestamp_utc=None)`: grava em `self._registros[id_ref]` um dicionário com `"assinatura"`, `"motivo"` e `"timestamp"` formatado como `%Y-%m-%dT%H:%M:%SZ` em UTC, marcando `self._sujo = True`.

* `limpar_registro(id_ref)`: remove `id_ref` de `self._registros` se presente e marca `self._sujo = True`.

* `purgar_expirados()`: quando `self.ttl_dias > 0`, remove todas as entradas de `self._registros` para as quais `_esta_expirado(..., referencia=agora)` é `True`, marca `self._sujo = True` se houver remoção e retorna a quantidade removida.

* `salvar()`: executa `self.purgar_expirados()`. Se `not self._sujo`, encerra sem gravar. Se `not self._registros` e `not self.arquivo_cache.exists()`, limpa `self._sujo = False` sem criar arquivo vazio. Caso contrário, monta o payload com `"etapa"`, `"ttl_dias"`, `"atualizado_em"` (`%Y-%m-%dT%H:%M:%SZ`) e `"registros"` ordenados por chave, persiste via `salvar_texto_atomico(..., self.arquivo_cache)` e redefine `self._sujo = False`.

## 4. Estrutura do Arquivo Persistido

Por padrão (`arquivo_cache=None`), cada etapa grava seu próprio arquivo em `logs/.cache_negativo_<etapa>.json` (por exemplo, `logs/.cache_negativo_enriquecer_metadados.json`):

```json
{
  "etapa": "enriquecer_metadados",
  "ttl_dias": 30,
  "atualizado_em": "2026-12-14T20:50:11Z",
  "registros": {
    "REF042": {
      "assinatura": "6b86b273ff34fce19d6b804eff5a3f5747ada4eaa22f1d49c01e52ddb7875b4b",
      "motivo": "nao_encontrado",
      "timestamp": "2026-12-14T20:45:00Z"
    }
  }
}
```