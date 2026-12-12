# Documentação Técnica: Workflow CI/CD Pipeline Família 01

0 fluxo operacional da Família 01 fica estruturado em quatro fases bem definidas:

* Portão de Entrada e Saneamento Inicial:
	* `scripts/validar_dados.py` (verificação inicial de esquema e integridade antes do processamento)
	* `scripts/normalizar_csv.py` (padronização estrutural, codificação UTF-8, chaves REFXXX e limpeza de `01_identificacao_bruta.csv`)
	
* Deduplicação Pré-Triagem:
	* `scripts/deduplicar_identificacao.py` (consolidação de `01_identificacao_bruta.csv` em `01_identificacao_unica.csv` e registro de log PRISMA)

* Enriquecimento Multi-Fonte e Verificação de Acesso:
	* `scripts/enriquecer_metadados.py` (preenchimento de veículo, DOI/URL e ano gerando `01_identificacao_bruta_enriquecido.csv`)
	* `scripts/verificar_links.py` (auditoria HTTP/DOI de acessibilidade e detecção de soft-404)
	* `scripts/extrair_resumos_palavras_chave.py` (recuperação textual gerando `01_identificacao_completa.csv`)

* Auditoria Pós-Enriquecimento e Diagnóstico Bibliométrico:
	* `scripts/auditar_falsos_positivos.py` (checagem semântica título $\times$ resumo e retroalimentação da blacklist)
	* `scripts/deduplicar_corpus.py` (auditoria de duplicatas remanescentes pós-enriquecimento)
	* `scripts/analisar_identificacao.py` (consolidação estatística, gráficos e relatório final `report/analise_familia_01.md`)
