#!/bin/bash
set -e  # Interrompe o script se o teste de arquivos obrigatórios falhar

[ -f .env ] && export $(grep -v '^#' .env | xargs)

if [ "$1" == "--instalar" ]; then
    python -m pip install --upgrade pip
    [ -f requirements.txt ] && pip install -r requirements.txt
fi

for file in \
	scripts/analisar_identificacao.py \
    scripts/analise_bibliometrica_bruta.py \
    scripts/analise_palavras_chave.py \
    scripts/auditar_falsos_positivos.py  \
    scripts/deduplicar_corpus.py \
    scripts/deduplicar_identificacao.py \
    scripts/enriquecer_metadados.py \
    scripts/executar_pipeline.py \
    scripts/exportar_matriz_sintese.py \
    scripts/extrair_resumos_palavras_chave.py \
    scripts/gerar_bibtex.py \
    scripts/gerar_graficos.py \
    scripts/gerar_relatorio_analise_dados_brutos.py \
    scripts/gerar_relatorio_resumo.py \
    scripts/gerar_relatorio_resumo.py \
    scripts/migrar_estrutura_dados.py \
    scripts/normalizar_csv.py \
    scripts/sincronizar_metadados_derivados.py \
    scripts/validar_dados.py \
    scripts/verificar_links.py \
    scripts/utilitarios/buscar_apis_abertas.py \
    scripts/utilitarios/gerar_relatorio_busca.py \
    scripts/utilitarios/importar_bibliografia.py \
    scripts/utilitarios/mesclar_planilhas_busca.py \
    scripts/exec/executar_pipeline_01.py \
    scripts/tests/__init__.py \
    scripts/tests/test_enriquecer_metadados.py \
    scripts/tests/test_pipeline_familia_01.py \
    scripts/base/__init__.py \
    scripts/base/matching_bibliografico.py \
    scripts/base/io_datapackage.py \
    scripts/base/constantes.py \
    scripts/base/normalizacao_campos.py \
    scripts/base/cache_negativo.py \
    scripts/base/config_global.py \
    scripts/base/manifesto_execucao.py \
    scripts/base/http_client.py \
    scripts/base/etapa_protocolo.py \
    scripts/base/logger.py; do
    python -m py_compile "$file"
done
