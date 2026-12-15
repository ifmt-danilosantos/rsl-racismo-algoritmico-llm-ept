# Documentação Técnica — `test_normalizar_csv.py`

## 1. Visão Geral e Propósito

O arquivo `test_normalizar_csv.py` reúne testes unitários baseados em `pytest` para validar funções e fluxos de `normalizar_csv.py` (etapa executável do pipeline da RSL responsável por padronizar e higienizar os arquivos CSV das famílias `00` a `04`).

Seu papel na arquitetura do projeto é:

* Importar `normalizar_csv` (como `mod_norm`) e exercitar seu comportamento sem depender de arquivos reais do repositório.

* Utilizar `tmp_path` e `monkeypatch` do `pytest` para criar arquivos CSV temporários, simular falhas de decodificação e interceptar chamadas de gravação atômica (`salvar_csv_atomico`).

* Verificar a formatação de identificadores `id_ref`, o tratamento de erros de decodificação na leitura de CSV e o comportamento de `dry_run` sem persistência em disco.

## 2. Casos de Teste Implementados

* `test_padronizar_id_ref_formatos_esperados`: testa de forma parametrizada (`@pytest.mark.parametrize`) `mod_norm.padronizar_id_ref` para `"ref_7"` -> `"REF007"`, `"REF012"` -> `"REF012"` e `""` -> `""`.

* `test_ler_csv_robusto_encoding_invalido_levanta_value_error`: cria um arquivo temporário em `tmp_path`, simula `UnicodeDecodeError` em `pd.read_csv` via `monkeypatch` e verifica se `mod_norm.ler_csv_robusto` levanta `ValueError` com a mensagem `"Não foi possível decodificar"`.

* `test_normalizar_arquivo_dry_run_nao_persiste_em_disco`: cria `01_identificacao_bruta.csv` temporário, substitui `mod_norm.salvar_csv_atomico` por um *stub* em memória e confere que `mod_norm.normalizar_arquivo(..., dry_run=True)` retorna `res["registros"] == 1` sem acionar persistência em disco.

## 3. Dependências e Integração no Projeto

Com base no código do arquivo e em `CONTEXTO.local_29.md`:

* **Módulos e pacotes utilizados:** utiliza `from __future__ import annotations`, `pathlib.Path`, `pandas`, `pytest` e o módulo `normalizar_csv` (importado como `mod_norm`).

* **Alvo sob teste:** exercita `normalizar_csv.py` (etapa executável do pipeline com `executar` e `main`, que padroniza e higieniza os arquivos CSV das famílias `00` a `04` em conformidade com o `datapackage.json`).

* **Relação com o pipeline:** não consta no inventário de `scripts/` do `CONTEXTO.local_29.md` por ser um arquivo de testes unitários da etapa de normalização de CSVs.