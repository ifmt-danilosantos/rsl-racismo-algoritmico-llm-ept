# Documentação Técnica — `base/etapa_protocolo.py`

## 1. Visão Geral e Propósito

O módulo `base/etapa_protocolo.py` define o contrato estrutural (`Protocol`) e as estruturas de retorno padronizadas para as etapas executáveis do pipeline da Revisão Sistemática da Literatura (**RSL / PRISMA**), especialmente para os scripts das famílias `01` a `04`.

Sua finalidade é uniformizar:

1. **Assinatura de execução**: `executar(config: ConfigGlobal, dry_run: bool = False) -> ResultadoEtapa`.
2. **Códigos de saída (`CodigoRetorno`)**: diferenciação explícita entre conclusão limpa, alerta não-bloqueante e erro bloqueante.
3. **Telemetria e serialização (`ResultadoEtapa`)**: consolidação de métricas, alertas, erros, artefatos gerados, duração e resumo formatado para relatórios Markdown e `ManifestoExecucao`.
4. **Execução segura e CLI (`invocar_etapa_segura` e `executar_cli_etapa`)**: medição de tempo, captura de exceções não tratadas, suporte a `--json` sem poluição do `stdout` e encerramento com o código de saída apropriado.

## 2. Códigos de Retorno (`CodigoRetorno`)

A enumeração `CodigoRetorno(IntEnum)` padroniza os códigos numéricos de saída das etapas do pipeline PRISMA:

| Membro | Valor | Significado |
| :--- | :---: | :--- |
| `SUCESSO` | `0` | Etapa concluída sem pendências críticas ou erros bloqueantes. |
| `ERRO_BLOQUEANTE` | `1` | Falha estrutural, exceção não tratada ou violação de contrato que impede o prosseguimento seguro do pipeline. |
| `ERRO` | `1` | Alias retrocompatível para `ERRO_BLOQUEANTE`. |
| `ALERTA_NAO_BLOQUEANTE` | `2` | Etapa concluída com avisos, pendências de revisão humana ou lacunas parciais. |

## 3. Envelope de Resultado (`ResultadoEtapa`)

A `@dataclass` `ResultadoEtapa` encapsula o estado final e os dados de telemetria de uma etapa:

### 3.1. Campos e Padrões

* `etapa: str`: identificador da etapa executada.
* `familia: str = "01"`: família metodológica associada (ex.: `"01"`).
* `codigo_retorno: CodigoRetorno = CodigoRetorno.SUCESSO`: código de saída da etapa.
* `mensagem: str = "Etapa concluída com sucesso."`: descrição resumida do desfecho.
* `dry_run: bool = False`: indica se a execução ocorreu em modo de simulação.
* `duracao_segundos: float = 0.0`: tempo de execução medido em segundos.
* `metricas: dict[str, int | float | str | bool]`: métricas quantitativas ou escalares coletadas.
* `alertas: list[str]`: avisos não-bloqueantes registrados.
* `erros: list[str]`: erros bloqueantes registrados.
* `artefatos_gerados: list[str]`: caminhos de arquivos produzidos ou atualizados.
* `executado_em: str`: carimbo de data/hora em UTC no formato `%Y-%m-%dT%H:%M:%SZ`.

### 3.2. Propriedades e Aliases

* `avisos -> list[str]`: alias retrocompatível para `self.alertas`.
* `artefatos -> list[str]`: alias retrocompatível para `self.artefatos_gerados`.
* `sucesso -> bool`: retorna `True` quando `codigo_retorno` é `SUCESSO` (`0`) ou `ALERTA_NAO_BLOQUEANTE` (`2`), e `False` para `ERRO_BLOQUEANTE` (`1`).
* `status_textual -> str`: converte `codigo_retorno` para `"SUCESSO"`, `"ERRO_BLOQUEANTE"`, `"ALERTA_NAO_BLOQUEANTE"` ou `"DESCONHECIDO"`.

### 3.3. Métodos de Registro, Serialização e Formatação

* `registrar_metrica(chave: str, valor: int | float | str | bool) -> None`: insere ou atualiza uma entrada em `self.metricas`.
* `registrar_alerta(texto: str, promover_codigo: bool = True) -> None`: anexa o alerta em `self.alertas`; quando `promover_codigo=True` e o status atual é `SUCESSO`, promove `codigo_retorno` para `ALERTA_NAO_BLOQUEANTE`.
* `registrar_erro(texto: str) -> None`: anexa o erro em `self.erros` e define `codigo_retorno = CodigoRetorno.ERRO_BLOQUEANTE`.
* `registrar_artefato(caminho: Path | str) -> None`: adiciona `str(caminho)` em `self.artefatos_gerados` evitando duplicatas.
* `to_dict() -> dict[str, Any]`: serializa os campos em um dicionário pronto para JSON ou manifesto, arredondando `duracao_segundos` para 3 casas decimais.
* `formatar_resumo_markdown() -> str`: monta um bloco Markdown com ícone de status (`✅`, `⚠️`, `❌`), indicador opcional `*(DRY-RUN)*`, status, duração, mensagem e listas de métricas, alertas e erros.

## 4. Protocolos Estruturais e Funcionais

* **`EtapaPipeline(Protocol)` (`@runtime_checkable`)**: define o contrato para classes ou objetos de etapa com o método `executar(self, config: ConfigGlobal, dry_run: bool = False) -> ResultadoEtapa`.
* **`FuncaoEtapa(Protocol)`**: define a assinatura funcional equivalente para funções `executar` de módulos com `__call__(self, config: ConfigGlobal, dry_run: bool = False) -> ResultadoEtapa`.

## 5. Funções de Invocação e CLI

### 5.1. `invocar_etapa_segura(...) -> ResultadoEtapa`

Executa `fn_executar(cfg, dry_run=dry_run)` (usando `config` ou o fallback `CONFIG` de `base/constantes.py`) medindo o tempo via `time.perf_counter()`:

* Se a função retornar normalmente, preenche `duracao_segundos` caso seja `<= 0.0` e sincroniza `resultado.dry_run = dry_run`.
* Se ocorrer qualquer `Exception` não tratada, registra o traceback com `obter_logger(etapa, familia=familia).exception(...)` e retorna um `ResultadoEtapa` com `CodigoRetorno.ERRO_BLOQUEANTE`, registrando o erro e a métrica `traceback_resumido` com a última linha do traceback.

### 5.2. `executar_cli_etapa(...) -> None`

Padroniza o encerramento de scripts executáveis via linha de comando:

* Quando `emitir_json=True`, chama `configurar_modo_json(True)` (de `base/logger.py`) para restringir logs de console a `ERROR` e imprime `resultado.to_dict()` em JSON formatado (`ensure_ascii=False, indent=2`).
* Quando `emitir_json=False`, imprime uma linha de resumo textual com status, etapa, código, duração e mensagem.
* Encerra o processo com `sys.exit(int(resultado.codigo_retorno))`.

## 6. Integração no Pipeline

Conforme o mapa do repositório (`CONTEXTO.local_24.md`), `CodigoRetorno`, `ResultadoEtapa`, `EtapaPipeline`, `FuncaoEtapa`, `invocar_etapa_segura` e `executar_cli_etapa` são reexportados em `base/__init__.py` e utilizados por etapas e orquestradores como `analisar_identificacao.py`, `auditar_falsos_positivos.py`, `deduplicar_corpus.py`, `deduplicar_identificacao.py`, `enriquecer_metadados.py`, `extrair_resumos_palavras_chave.py`, `normalizar_csv.py`, `validar_dados.py`, `verificar_links.py` e `exec/executar_pipeline_01.py`.

Exemplo de uso em uma etapa executável:

```python
from base import (
    CodigoRetorno,
    ConfigGlobal,
    ResultadoEtapa,
    executar_cli_etapa,
)


def executar(config: ConfigGlobal, dry_run: bool = False) -> ResultadoEtapa:
    resultado = ResultadoEtapa(
        etapa="minha_etapa",
        familia="01",
        dry_run=dry_run,
    )
    resultado.registrar_metrica("registros_processados", 10)
    resultado.registrar_alerta("Alguns registros sem DOI encontrado.")
    resultado.registrar_artefato("dados/01_identificacao_completa.csv")
    return resultado


def main() -> None:
    executar_cli_etapa(
        executar,
        etapa="minha_etapa",
        familia="01",
    )


if __name__ == "__main__":
    main()
```