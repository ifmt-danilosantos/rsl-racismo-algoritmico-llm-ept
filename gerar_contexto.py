#!/usr/bin/env python3
"""Gerador de mapa arquitetônico (`CONTEXTO.md`) a partir da análise estática via AST.

Varre recursivamente o diretório de scripts da RSL (excluindo caches, ambientes
virtuais e pastas de testes por padrão), extrai metadados estruturais de cada
arquivo `.py` usando `ast` (sem executar o código-alvo), coleta opcionalmente um
resumo da pasta `dados/` (metadados, schemas e amostras seguras) e consolida um
arquivo `CONTEXTO.md` otimizado para ser injetado como contexto em conversas
técnicas.
"""

from __future__ import annotations

import argparse
import ast
from collections import defaultdict
import csv
from dataclasses import dataclass, field
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile


PASTAS_IGNORADAS_PADRAO: frozenset[str] = frozenset(
    {
        "__pycache__",
        ".git",
        ".venv",
        "venv",
        ".mypy_cache",
        ".pytest_cache",
        ".ruff_cache",
        "build",
        "dist",
        "node_modules",
    }
)

PREFIXOS_INTERNOS_PADRAO: frozenset[str] = frozenset(
    {
        "base",
        "familia_02",
        "exec",
        "utilitarios",
        "scripts",
    }
)

EXTENSOES_DADOS_PADRAO: frozenset[str] = frozenset(
    {
        ".csv",
        ".tsv",
        ".json",
        ".jsonl",
        ".md",
        ".txt",
        ".parquet",
        ".xlsx",
        ".xls",
        ".yaml",
        ".yml",
    }
)


@dataclass
class InfoImport:
    modulo: str
    nomes: list[str] = field(default_factory=list)
    categoria: str = "stdlib"  # "stdlib" | "terceiro" | "interno"
    nivel: int = 0


@dataclass
class InfoConstante:
    nome: str
    tipo_anotado: str
    valor_resumo: str
    linha: int


@dataclass
class InfoFuncao:
    nome: str
    assinatura: str
    retorno_anotado: str
    retorno_inferido: str
    descricao: str
    e_async: bool = False
    e_metodo: bool = False
    decoradores: list[str] = field(default_factory=list)
    linha: int = 0


@dataclass
class InfoClasse:
    nome: str
    bases: list[str]
    descricao: str
    atributos: list[str]
    metodos: list[InfoFuncao]
    decoradores: list[str] = field(default_factory=list)
    linha: int = 0


@dataclass
class InfoArquivo:
    caminho_relativo: str
    caminho_absoluto: Path
    sha256_curto: str
    total_linhas: int
    docstring_modulo: str
    papel_arquitetonico: str
    imports: list[InfoImport] = field(default_factory=list)
    constantes: list[InfoConstante] = field(default_factory=list)
    classes: list[InfoClasse] = field(default_factory=list)
    funcoes: list[InfoFuncao] = field(default_factory=list)
    erro_parse: str | None = None


@dataclass
class InfoDado:
    caminho_relativo: str
    extensao: str
    tamanho_bytes: int
    sha256_curto: str
    linhas_ou_registros: str
    colunas_ou_chaves: list[str] = field(default_factory=list)
    observacao: str = ""


_STDLIB_MODULOS: frozenset[str] = frozenset(getattr(sys, "stdlib_module_names", ()))


def _classificar_import(modulo_raiz: str, nivel: int, nomes_locais: set[str]) -> str:
    if (
        nivel > 0
        or modulo_raiz in PREFIXOS_INTERNOS_PADRAO
        or modulo_raiz in nomes_locais
    ):
        return "interno"
    if modulo_raiz in _STDLIB_MODULOS:
        return "stdlib"
    return "terceiro"


def _primeira_linha_limpa(doc: str | None) -> str:
    if not doc:
        return ""
    for linha in doc.strip().splitlines():
        limpa = linha.strip()
        if limpa:
            return limpa.rstrip(".")
    return ""


def _unparse_seguro(node: ast.AST | None) -> str:
    if node is None:
        return ""
    try:
        return ast.unparse(node)
    except Exception:
        return ""


def _resumir_valor_constante(node: ast.AST | None) -> str:
    if node is None:
        return ""
    texto = " ".join(_unparse_seguro(node).splitlines())
    if len(texto) > 70:
        return texto[:67] + "..."
    return texto


def _formatar_tamanho(tamanho_bytes: int) -> str:
    if tamanho_bytes < 1024:
        return f"{tamanho_bytes} B"
    if tamanho_bytes < 1024 * 1024:
        return f"{tamanho_bytes / 1024:.1f} KB"
    return f"{tamanho_bytes / (1024 * 1024):.1f} MB"


def _sha256_arquivo(caminho: Path) -> str:
    hasher = hashlib.sha256()
    with caminho.open("rb") as fh:
        for bloco in iter(lambda: fh.read(65536), b""):
            hasher.update(bloco)
    return hasher.hexdigest()[:12]


def _formatar_assinatura(
    args: ast.arguments, e_async: bool = False, e_metodo: bool = False
) -> str:
    partes: list[str] = []

    pos_args = list(args.posonlyargs) + list(args.args)
    if e_metodo and pos_args and pos_args[0].arg in {"self", "cls"}:
        pos_args = pos_args[1:]

    num_defaults = len(args.defaults)
    primeiro_default_idx = len(pos_args) - num_defaults

    for idx, arg in enumerate(pos_args):
        item = arg.arg
        if arg.annotation is not None:
            item += f": {_unparse_seguro(arg.annotation)}"
        if num_defaults > 0 and idx >= primeiro_default_idx:
            default_node = args.defaults[idx - primeiro_default_idx]
            item += f" = {_resumir_valor_constante(default_node)}"
        partes.append(item)

    if args.vararg is not None:
        var_item = f"*{args.vararg.arg}"
        if args.vararg.annotation is not None:
            var_item += f": {_unparse_seguro(args.vararg.annotation)}"
        partes.append(var_item)
    elif args.kwonlyargs:
        partes.append("*")

    for idx, kw_arg in enumerate(args.kwonlyargs):
        kw_item = kw_arg.arg
        if kw_arg.annotation is not None:
            kw_item += f": {_unparse_seguro(kw_arg.annotation)}"
        if idx < len(args.kw_defaults) and args.kw_defaults[idx] is not None:
            kw_item += f" = {_resumir_valor_constante(args.kw_defaults[idx])}"
        partes.append(kw_item)

    if args.kwarg is not None:
        kwarg_item = f"**{args.kwarg.arg}"
        if args.kwarg.annotation is not None:
            kwarg_item += f": {_unparse_seguro(args.kwarg.annotation)}"
        partes.append(kwarg_item)

    prefixo = "async def " if e_async else ""
    return f"{prefixo}({', '.join(partes)})"


def _inferir_retorno_por_ast(
    func_node: ast.FunctionDef | ast.AsyncFunctionDef,
) -> str:
    """Infere padrões de retorno a partir de instruções `return` / `yield`."""
    valores_retorno: list[str] = []
    tem_return_valor = False
    tem_return_vazio = False
    tem_yield = False

    for sub in ast.walk(func_node):
        if sub is not func_node and isinstance(
            sub, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
        ):
            continue
        if isinstance(sub, (ast.Yield, ast.YieldFrom)):
            tem_yield = True
        elif isinstance(sub, ast.Return):
            if sub.value is None:
                tem_return_vazio = True
            else:
                tem_return_valor = True
                expr = _unparse_seguro(sub.value)
                if isinstance(sub.value, ast.Constant):
                    if sub.value.value is None:
                        valores_retorno.append("None")
                    elif isinstance(sub.value.value, bool):
                        valores_retorno.append("bool")
                    elif isinstance(sub.value.value, int):
                        valores_retorno.append("int")
                    elif isinstance(sub.value.value, float):
                        valores_retorno.append("float")
                    elif isinstance(sub.value.value, str):
                        valores_retorno.append("str")
                elif isinstance(sub.value, ast.Dict):
                    valores_retorno.append("dict")
                elif isinstance(sub.value, ast.List):
                    valores_retorno.append("list")
                elif isinstance(sub.value, ast.Set):
                    valores_retorno.append("set")
                elif isinstance(sub.value, ast.Tuple):
                    valores_retorno.append(f"tuple ({len(sub.value.elts)} itens)")
                elif isinstance(sub.value, ast.Call):
                    nome_chamada = _unparse_seguro(sub.value.func)
                    if nome_chamada:
                        valores_retorno.append(f"{nome_chamada}(...)")
                elif expr:
                    valores_retorno.append(expr[:40])

    if tem_yield and not tem_return_valor:
        return "Iterator / Generator (yield)"
    if not tem_return_valor:
        return "None (efeito colateral / sem retorno explícito)"

    unicos: list[str] = []
    for item in valores_retorno:
        if item not in unicos:
            unicos.append(item)
    if tem_return_vazio and "None" not in unicos:
        unicos.append("None")

    if len(unicos) <= 3:
        return " | ".join(unicos) if unicos else "valor computado"
    return f"{', '.join(unicos[:2])} ... (+{len(unicos) - 2} expressões)"


def _inferir_descricao_funcao(
    func_node: ast.FunctionDef | ast.AsyncFunctionDef,
) -> str:
    """Usa a docstring se existir; caso contrário, sintetiza o comportamento."""
    doc = _primeira_linha_limpa(ast.get_docstring(func_node))
    if doc:
        return doc

    chamadas: list[str] = []
    for sub in ast.walk(func_node):
        if isinstance(sub, ast.Call):
            alvo = _unparse_seguro(sub.func)
            if alvo and not alvo.startswith("_"):
                chamadas.append(alvo.split(".")[-1])

    ignoradas = {"len", "str", "int", "float", "dict", "list", "set", "tuple"}
    chamadas_relevantes = [c for c in dict.fromkeys(chamadas) if c not in ignoradas][:4]

    if chamadas_relevantes:
        return "Coordena lógica delegando para " + ", ".join(
            f"`{c}`" for c in chamadas_relevantes
        )
    return "Função auxiliar sem docstring documentada"


def _extrair_funcoes_e_classes(
    body: list[ast.stmt],
) -> tuple[list[InfoConstante], list[InfoClasse], list[InfoFuncao]]:
    constantes: list[InfoConstante] = []
    classes: list[InfoClasse] = []
    funcoes: list[InfoFuncao] = []

    for node in body:
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name) and target.id.isupper():
                    constantes.append(
                        InfoConstante(
                            nome=target.id,
                            tipo_anotado="",
                            valor_resumo=_resumir_valor_constante(node.value),
                            linha=node.lineno,
                        )
                    )
        elif isinstance(node, ast.AnnAssign):
            if isinstance(node.target, ast.Name) and node.target.id.isupper():
                constantes.append(
                    InfoConstante(
                        nome=node.target.id,
                        tipo_anotado=_unparse_seguro(node.annotation),
                        valor_resumo=_resumir_valor_constante(node.value),
                        linha=node.lineno,
                    )
                )
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            e_async = isinstance(node, ast.AsyncFunctionDef)
            ret_anot = _unparse_seguro(node.returns) or "não anotado"
            ret_inf = _inferir_retorno_por_ast(node)
            funcoes.append(
                InfoFuncao(
                    nome=node.name,
                    assinatura=_formatar_assinatura(node.args, e_async=e_async),
                    retorno_anotado=ret_anot,
                    retorno_inferido=ret_inf,
                    descricao=_inferir_descricao_funcao(node),
                    e_async=e_async,
                    e_metodo=False,
                    decoradores=[_unparse_seguro(d) for d in node.decorator_list],
                    linha=node.lineno,
                )
            )
        elif isinstance(node, ast.ClassDef):
            atributos: list[str] = []
            metodos: list[InfoFuncao] = []

            for item in node.body:
                if isinstance(item, ast.AnnAssign) and isinstance(
                    item.target, ast.Name
                ):
                    anot = _unparse_seguro(item.annotation)
                    atributos.append(
                        f"{item.target.id}: {anot}" if anot else item.target.id
                    )
                elif isinstance(item, ast.Assign):
                    for t in item.targets:
                        if isinstance(t, ast.Name) and not t.id.startswith("__"):
                            atributos.append(t.id)
                elif isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    e_async_m = isinstance(item, ast.AsyncFunctionDef)
                    ret_m_anot = _unparse_seguro(item.returns) or "não anotado"
                    ret_m_inf = _inferir_retorno_por_ast(item)
                    metodos.append(
                        InfoFuncao(
                            nome=item.name,
                            assinatura=_formatar_assinatura(
                                item.args, e_async=e_async_m, e_metodo=True
                            ),
                            retorno_anotado=ret_m_anot,
                            retorno_inferido=ret_m_inf,
                            descricao=_inferir_descricao_funcao(item),
                            e_async=e_async_m,
                            e_metodo=True,
                            decoradores=[
                                _unparse_seguro(d) for d in item.decorator_list
                            ],
                            linha=item.lineno,
                        )
                    )

            classes.append(
                InfoClasse(
                    nome=node.name,
                    bases=[
                        _unparse_seguro(b) for b in node.bases if _unparse_seguro(b)
                    ],
                    descricao=_primeira_linha_limpa(ast.get_docstring(node))
                    or "Classe sem docstring documentada",
                    atributos=atributos,
                    metodos=metodos,
                    decoradores=[_unparse_seguro(d) for d in node.decorator_list],
                    linha=node.lineno,
                )
            )

    return constantes, classes, funcoes


def _eh_arquivo_de_teste(caminho: Path, partes_rel: set[str]) -> bool:
    return (
        "tests" in partes_rel
        or caminho.name.startswith("test_")
        or caminho.name.endswith("_test.py")
    )


def _inferir_papel_arquitetonico(
    caminho_relativo: str,
    funcoes: list[InfoFuncao],
    classes: list[InfoClasse],
    imports: list[InfoImport],
) -> str:
    caminho_obj = Path(caminho_relativo)
    partes = set(caminho_obj.parts[:-1])
    nome_arq = caminho_obj.name.lower()
    nomes_funcoes = {f.nome for f in funcoes}
    nomes_imports = {i.modulo for i in imports}

    if "executar_pipeline" in nome_arq or "orquestr" in nome_arq:
        return "Orquestrador de pipeline"
    if _eh_arquivo_de_teste(caminho_obj, partes):
        return "Suíte de testes automatizados"
    if "base" in partes or nome_arq == "base.py":
        return "Infraestrutura compartilhada (`base/`)"
    if "executar" in nomes_funcoes and "main" in nomes_funcoes:
        return "Etapa executável do pipeline (`executar` + `main`)"
    if any("argparse" in m or "click" in m or "typer" in m for m in nomes_imports):
        return "Script utilitário / CLI"
    if classes and not funcoes:
        return "Módulo orientado a objetos / modelos"
    return "Módulo utilitário / funções"


def analisar_arquivo_python(
    caminho_arquivo: Path,
    pasta_base: Path,
    nomes_locais: set[str],
) -> InfoArquivo:
    """Analisa um arquivo `.py` via `ast` e retorna sua estrutura completa."""
    rel = caminho_arquivo.relative_to(pasta_base).as_posix()
    conteudo = caminho_arquivo.read_text(encoding="utf-8", errors="replace")
    sha256_curto = hashlib.sha256(conteudo.encode("utf-8")).hexdigest()[:12]
    total_linhas = len(conteudo.splitlines())

    try:
        arvore = ast.parse(conteudo, filename=rel)
    except SyntaxError as exc:
        return InfoArquivo(
            caminho_relativo=rel,
            caminho_absoluto=caminho_arquivo,
            sha256_curto=sha256_curto,
            total_linhas=total_linhas,
            docstring_modulo="",
            papel_arquitetonico="Erro de sintaxe (AST)",
            erro_parse=f"Linha {exc.lineno}: {exc.msg}",
        )

    imports_agrupados: dict[tuple[str, int], list[str]] = defaultdict(list)

    for node in arvore.body:
        if isinstance(node, ast.Import):
            for alias in node.names:
                chave = (alias.name, 0)
                rotulo = (
                    f"{alias.name} as {alias.asname}" if alias.asname else alias.name
                )
                if rotulo not in imports_agrupados[chave]:
                    imports_agrupados[chave].append(rotulo)
        elif isinstance(node, ast.ImportFrom):
            modulo_origem = node.module or ""
            nivel = node.level or 0
            chave = (modulo_origem, nivel)
            for alias in node.names:
                rotulo = (
                    f"{alias.name} as {alias.asname}" if alias.asname else alias.name
                )
                if rotulo not in imports_agrupados[chave]:
                    imports_agrupados[chave].append(rotulo)

    imports_info: list[InfoImport] = []
    for (modulo_origem, nivel), nomes in sorted(imports_agrupados.items()):
        raiz_mod = modulo_origem.split(".")[0] if modulo_origem else ""
        categoria = _classificar_import(raiz_mod, nivel, nomes_locais)
        prefixo_rel = ("." * nivel) + modulo_origem if nivel > 0 else modulo_origem
        imports_info.append(
            InfoImport(
                modulo=prefixo_rel or "(relativo)",
                nomes=nomes,
                categoria=categoria,
                nivel=nivel,
            )
        )

    constantes, classes, funcoes = _extrair_funcoes_e_classes(arvore.body)
    docstring_mod = _primeira_linha_limpa(ast.get_docstring(arvore))
    papel = _inferir_papel_arquitetonico(rel, funcoes, classes, imports_info)

    return InfoArquivo(
        caminho_relativo=rel,
        caminho_absoluto=caminho_arquivo,
        sha256_curto=sha256_curto,
        total_linhas=total_linhas,
        docstring_modulo=docstring_mod,
        papel_arquitetonico=papel,
        imports=imports_info,
        constantes=constantes,
        classes=classes,
        funcoes=funcoes,
    )


def _inspecionar_csv_tsv(caminho: Path, delimitador: str) -> tuple[str, list[str], str]:
    total_linhas = 0
    cabecalho: list[str] = []
    try:
        with caminho.open("r", encoding="utf-8", errors="replace", newline="") as fh:
            leitor = csv.reader(fh, delimiter=delimitador)
            for idx, linha in enumerate(leitor):
                total_linhas += 1
                if idx == 0:
                    cabecalho = [c.strip() for c in linha[:12]]
        registros = max(total_linhas - 1, 0)
        return (f"{registros} linhas", cabecalho, "schema extraído sem valores")
    except Exception as exc:
        return ("—", [], f"falha ao ler CSV/TSV: {exc}")


def _inspecionar_json(caminho: Path) -> tuple[str, list[str], str]:
    try:
        dados = json.loads(caminho.read_text(encoding="utf-8", errors="replace"))
        if isinstance(dados, dict):
            chaves = sorted(str(k) for k in dados.keys())[:12]
            return ("objeto JSON", chaves, "chaves de topo")
        if isinstance(dados, list):
            chaves: list[str] = []
            if dados and isinstance(dados[0], dict):
                chaves = sorted(str(k) for k in dados[0].keys())[:12]
            return (f"{len(dados)} itens", chaves, "lista JSON")
        return ("escalar JSON", [], type(dados).__name__)
    except Exception as exc:
        return ("—", [], f"falha ao ler JSON: {exc}")


def resumir_arquivo_dado(caminho: Path, pasta_dados: Path) -> InfoDado:
    """Extrai metadados e schema leve de um arquivo de dados (sem vazar conteúdo)."""
    rel = caminho.relative_to(pasta_dados).as_posix()
    ext = caminho.suffix.lower()
    tamanho = caminho.stat().st_size
    sha = _sha256_arquivo(caminho)

    if ext in {".csv", ".tsv"}:
        delimitador = "\t" if ext == ".tsv" else ","
        linhas_str, colunas, obs = _inspecionar_csv_tsv(caminho, delimitador)
    elif ext == ".json":
        linhas_str, colunas, obs = _inspecionar_json(caminho)
    elif ext in {".jsonl", ".md", ".txt"}:
        try:
            with caminho.open("r", encoding="utf-8", errors="replace") as fh:
                total = sum(1 for _ in fh)
            linhas_str = f"{total} linhas"
            colunas = []
            obs = "contagem de linhas"
        except Exception as exc:
            linhas_str, colunas, obs = ("—", [], f"falha de leitura: {exc}")
    else:
        linhas_str = "binário/tabular"
        colunas = []
        obs = "inspeção de schema não habilitada"

    return InfoDado(
        caminho_relativo=rel,
        extensao=ext or "(sem ext)",
        tamanho_bytes=tamanho,
        sha256_curto=sha,
        linhas_ou_registros=linhas_str,
        colunas_ou_chaves=colunas,
        observacao=obs,
    )


def descobrir_arquivos_dados(
    pasta_dados: Path,
    pastas_ignoradas: set[str] | frozenset[str] = PASTAS_IGNORADAS_PADRAO,
    max_arquivos: int = 100,
) -> tuple[list[InfoDado], int]:
    """Varre `dados/` e retorna resumo leve dos arquivos encontrados."""
    if not pasta_dados.exists() or not pasta_dados.is_dir():
        return [], 0

    candidatos: list[Path] = []
    for caminho in sorted(pasta_dados.rglob("*")):
        if not caminho.is_file():
            continue
        partes_rel = set(caminho.relative_to(pasta_dados).parts[:-1])
        if partes_rel & set(pastas_ignoradas):
            continue
        if caminho.suffix.lower() in EXTENSOES_DADOS_PADRAO:
            candidatos.append(caminho)

    total_encontrados = len(candidatos)
    selecionados = candidatos[:max_arquivos]
    resumos = [resumir_arquivo_dado(p, pasta_dados) for p in selecionados]
    return resumos, total_encontrados


def descobrir_arquivos_python(
    pasta_scripts: Path,
    pastas_ignoradas: set[str] | frozenset[str] = PASTAS_IGNORADAS_PADRAO,
    incluir_testes: bool = False,
    apenas_familia: str | None = None,
) -> list[Path]:
    """Lista arquivos `.py` ordenados deterministicamente respeitando filtros."""
    encontrados: list[Path] = []
    for caminho in sorted(pasta_scripts.rglob("*.py")):
        partes_rel = set(caminho.relative_to(pasta_scripts).parts[:-1])
        if partes_rel & set(pastas_ignoradas):
            continue
        if not incluir_testes and _eh_arquivo_de_teste(caminho, partes_rel):
            continue
        if apenas_familia:
            alvo = apenas_familia.strip().lower()
            if alvo not in partes_rel and alvo not in caminho.name.lower():
                continue
        encontrados.append(caminho)
    return encontrados


def _salvar_texto_atomico(conteudo: str, destino: Path) -> None:
    """Grava arquivo de forma atômica evitando truncamento em falhas de I/O."""
    destino.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_nome = tempfile.mkstemp(
        prefix=f".{destino.name}.",
        suffix=".tmp",
        dir=str(destino.parent),
    )
    tmp_path = Path(tmp_nome)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(conteudo)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp_path, destino)
    except Exception:
        if tmp_path.exists():
            tmp_path.unlink(missing_ok=True)
        raise


def _renderizar_secao_dados(
    pasta_dados: Path | None,
    dados_info: list[InfoDado],
    total_dados: int,
) -> list[str]:
    if pasta_dados is None:
        return []

    linhas = [
        "",
        "## 5. Resumo da Pasta `dados/` (Metadados e Schemas)",
        "",
        f"- **Diretório de dados:** `{pasta_dados}`",
        f"- **Arquivos resumidos:** `{len(dados_info)}` de `{total_dados}`",
        "",
    ]

    if not dados_info:
        linhas.append("_Nenhum arquivo de dados encontrado ou diretório inexistente._")
        return linhas

    linhas.extend(
        [
            "| Arquivo | Tipo | Tamanho | Registros/Linhas | Colunas/Chaves (até 12) | SHA-256 |",
            "| :--- | :---: | :---: | :---: | :--- | :---: |",
        ]
    )
    for item in dados_info:
        cols = ", ".join(f"`{c}`" for c in item.colunas_ou_chaves) or "—"
        linhas.append(
            f"| `{item.caminho_relativo}` | `{item.extensao}` | "
            f"{_formatar_tamanho(item.tamanho_bytes)} | {item.linhas_ou_registros} | "
            f"{cols} | `{item.sha256_curto}` |"
        )
    return linhas


def gerar_markdown_contexto(
    pasta_scripts: Path,
    arquivos_info: list[InfoArquivo],
    incluir_imports_stdlib: bool = True,
    deterministico: bool = False,
    pasta_dados: Path | None = None,
    dados_info: list[InfoDado] | None = None,
    total_dados: int = 0,
) -> str:
    """Constrói o conteúdo completo de `CONTEXTO.md` otimizado para LLM."""
    timestamp_str = (
        "determinístico (sem timestamp)"
        if deterministico
        else datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    )

    total_linhas = sum(a.total_linhas for a in arquivos_info)
    total_classes = sum(len(a.classes) for a in arquivos_info)
    total_funcoes = sum(
        len(a.funcoes) + sum(len(c.metodos) for c in a.classes)
        for a in arquivos_info
    )
    total_constantes = sum(len(a.constantes) for a in arquivos_info)

    linhas: list[str] = [
        "# Mapa Arquitetônico e de Contexto — Pasta `scripts/`",
        "",
        "> Documento gerado automaticamente por análise estática (`ast`) para fornecer",
        "> contexto rápido, preciso e enxuto em conversas sobre o código do projeto.",
        "",
        "## 1. Resumo Executivo",
        "",
        f"- **Gerado em:** `{timestamp_str}`",
        f"- **Diretório analisado:** `{pasta_scripts}`",
        f"- **Arquivos Python mapeados:** `{len(arquivos_info)}`",
        f"- **Total de linhas de código:** `{total_linhas}`",
        f"- **Classes / Dataclasses:** `{total_classes}`",
        f"- **Funções e métodos:** `{total_funcoes}`",
        f"- **Constantes de nível de módulo:** `{total_constantes}`",
        "",
        "## 2. Inventário Geral de Arquivos",
        "",
        "| Arquivo | Papel | Linhas | Funções | Classes | Constantes | Resumo |",
        "| :--- | :--- | :---: | :---: | :---: | :---: | :--- |",
    ]

    for arq in arquivos_info:
        resumo = (arq.docstring_modulo or arq.erro_parse or "—").replace("|", "\\|")
        linhas.append(
            f"| `{arq.caminho_relativo}` | {arq.papel_arquitetonico} | "
            f"{arq.total_linhas} | {len(arq.funcoes)} | {len(arq.classes)} | "
            f"{len(arq.constantes)} | {resumo} |"
        )

    linhas.extend(
        [
            "",
            "## 3. Índice Rápido de Símbolos (Busca em Conversas)",
            "",
        ]
    )

    for arq in arquivos_info:
        itens_simbolos: list[str] = []
        for c in arq.classes:
            itens_simbolos.append(f"`class {c.nome}`")
            for m in c.metodos:
                itens_simbolos.append(f"`{c.nome}.{m.nome}()`")
        for f in arq.funcoes:
            itens_simbolos.append(f"`{f.nome}()`")
        if itens_simbolos:
            linhas.append(
                f"- **`{arq.caminho_relativo}`:** {', '.join(itens_simbolos)}"
            )

    linhas.extend(
        [
            "",
            "## 4. Detalhamento por Arquivo",
            "",
        ]
    )

    for arq in arquivos_info:
        linhas.append(f"### `{arq.caminho_relativo}`")
        linhas.append("")
        linhas.append(
            f"- **Papel:** {arq.papel_arquitetonico} | "
            f"**Linhas:** `{arq.total_linhas}` | "
            f"**SHA-256:** `{arq.sha256_curto}`"
        )
        if arq.docstring_modulo:
            linhas.append(f"- **Finalidade:** {arq.docstring_modulo}")
        if arq.erro_parse:
            linhas.append(f"- **Erro de parse AST:** `{arq.erro_parse}`")

        imports_filtrados = [
            imp
            for imp in arq.imports
            if incluir_imports_stdlib or imp.categoria != "stdlib"
        ]
        if imports_filtrados:
            linhas.append("- **Imports:**")
            internos = [i for i in imports_filtrados if i.categoria == "interno"]
            terceiros = [i for i in imports_filtrados if i.categoria == "terceiro"]
            stdlib = [i for i in imports_filtrados if i.categoria == "stdlib"]

            if internos:
                desc_int = "; ".join(
                    f"`{i.modulo}` ({', '.join(i.nomes)})" for i in internos
                )
                linhas.append(f"  - *Internos:* {desc_int}")
            if terceiros:
                desc_ter = "; ".join(
                    f"`{i.modulo}` ({', '.join(i.nomes)})" for i in terceiros
                )
                linhas.append(f"  - *Terceiros:* {desc_ter}")
            if stdlib:
                desc_std = "; ".join(
                    f"`{i.modulo}`"
                    if not i.nomes
                    else f"`{i.modulo}` [{', '.join(i.nomes[:4])}{'...' if len(i.nomes) > 4 else ''}]"
                    for i in stdlib
                )
                linhas.append(f"  - *Biblioteca padrão:* {desc_std}")

        if arq.constantes:
            linhas.append("- **Constantes:**")
            for cte in arq.constantes:
                tipo_str = f": `{cte.tipo_anotado}`" if cte.tipo_anotado else ""
                val_str = f" = `{cte.valor_resumo}`" if cte.valor_resumo else ""
                linhas.append(
                    f"  - `{cte.nome}`{tipo_str}{val_str} *(L{cte.linha})*"
                )

        if arq.classes:
            linhas.append("- **Classes:**")
            for cls in arq.classes:
                heranca = f"({', '.join(cls.bases)})" if cls.bases else ""
                linhas.append(
                    f"  - **`class {cls.nome}{heranca}`** *(L{cls.linha})* — {cls.descricao}"
                )
                if cls.atributos:
                    linhas.append(
                        "    - *Atributos:* "
                        + ", ".join(f"`{a}`" for a in cls.atributos[:12])
                        + (" ..." if len(cls.atributos) > 12 else "")
                    )
                for met in cls.metodos:
                    ret_exib = (
                        met.retorno_anotado
                        if met.retorno_anotado != "não anotado"
                        else f"inferido: {met.retorno_inferido}"
                    )
                    linhas.append(
                        f"    - `{met.nome}{met.assinatura}` -> `{ret_exib}` *(L{met.linha})*: {met.descricao}"
                    )

        if arq.funcoes:
            linhas.append("- **Funções:**")
            for fn in arq.funcoes:
                ret_exib = (
                    fn.retorno_anotado
                    if fn.retorno_anotado != "não anotado"
                    else f"inferido: {fn.retorno_inferido}"
                )
                extra_ret = (
                    f" *(inferido: {fn.retorno_inferido})*"
                    if fn.retorno_anotado != "não anotado"
                    and fn.retorno_inferido
                    and fn.retorno_anotado.lower() not in fn.retorno_inferido.lower()
                    else ""
                )
                linhas.append(
                    f"  - **`{fn.nome}{fn.assinatura}`** -> `{ret_exib}`{extra_ret} *(L{fn.linha})*: {fn.descricao}"
                )

        linhas.append("")
        linhas.append("---")
        linhas.append("")

    linhas.extend(_renderizar_secao_dados(pasta_dados, dados_info or [], total_dados))
    return "\n".join(linhas).rstrip() + "\n"


def gerar_contexto_md(
    pasta_scripts: Path,
    saida_md: Path | None = None,
    *,
    incluir_testes: bool = False,
    incluir_imports_stdlib: bool = True,
    pastas_ignoradas: set[str] | frozenset[str] | None = None,
    apenas_familia: str | None = None,
    deterministico: bool = False,
    pasta_dados: Path | None = None,
    max_arquivos_dados: int = 100,
) -> Path:
    """Executa a varredura e grava o arquivo `CONTEXTO.md` atomicamente."""
    if not pasta_scripts.exists() or not pasta_scripts.is_dir():
        raise FileNotFoundError(f"Diretório de scripts não encontrado: {pasta_scripts}")

    destino = saida_md or (pasta_scripts.parent / "CONTEXTO.md")
    ignoradas = (
        pastas_ignoradas if pastas_ignoradas is not None else PASTAS_IGNORADAS_PADRAO
    )

    caminhos_py = descobrir_arquivos_python(
        pasta_scripts,
        pastas_ignoradas=ignoradas,
        incluir_testes=incluir_testes,
        apenas_familia=apenas_familia,
    )

    nomes_locais: set[str] = {p.stem for p in caminhos_py}
    for p in caminhos_py:
        if p.name == "__init__.py":
            nomes_locais.add(p.parent.name)

    arquivos_info = [
        analisar_arquivo_python(p, pasta_scripts, nomes_locais) for p in caminhos_py
    ]

    dados_info: list[InfoDado] = []
    total_dados = 0
    if pasta_dados is not None:
        dados_info, total_dados = descobrir_arquivos_dados(
            pasta_dados,
            pastas_ignoradas=ignoradas,
            max_arquivos=max_arquivos_dados,
        )

    conteudo_md = gerar_markdown_contexto(
        pasta_scripts=pasta_scripts,
        arquivos_info=arquivos_info,
        incluir_imports_stdlib=incluir_imports_stdlib,
        deterministico=deterministico,
        pasta_dados=pasta_dados,
        dados_info=dados_info,
        total_dados=total_dados,
    )

    _salvar_texto_atomico(conteudo_md, destino)
    return destino


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Gera CONTEXTO.md a partir da análise estática (AST) da pasta de scripts."
    )
    parser.add_argument(
        "pasta_scripts",
        nargs="?",
        default="scripts",
        help="Caminho para a pasta de scripts (padrão: scripts).",
    )
    parser.add_argument(
        "-o",
        "--saida",
        default=None,
        help="Caminho do arquivo CONTEXTO.md de saída (padrão: <raiz>/CONTEXTO.md).",
    )
    parser.add_argument(
        "--incluir-testes",
        action="store_true",
        help="Inclui arquivos de teste (pasta tests/ ou arquivos test_*.py).",
    )
    parser.add_argument(
        "--sem-stdlib",
        action="store_true",
        help="Omite imports da biblioteca padrão do Python para deixar o contexto mais enxuto.",
    )
    parser.add_argument(
        "--apenas-familia",
        default=None,
        help="Filtra arquivos relacionados a uma família/subpasta (ex.: familia_02).",
    )
    parser.add_argument(
        "--deterministico",
        action="store_true",
        help="Omite o timestamp variável para diffs estáveis em Git/CI.",
    )
    parser.add_argument(
        "--pasta-dados",
        default=None,
        help="Diretório de dados para anexar resumo de arquivos e schemas (ex.: dados).",
    )
    parser.add_argument(
        "--max-arquivos-dados",
        type=int,
        default=100,
        help="Limite máximo de arquivos de dados resumidos (padrão: 100).",
    )
    args = parser.parse_args(argv)

    pasta_scripts = Path(args.pasta_scripts).resolve()
    pasta_dados = (
        Path(args.pasta_dados).resolve()
        if args.pasta_dados
        else (pasta_scripts.parent / "dados" if (pasta_scripts.parent / "dados").is_dir() else None)
    )

    try:
        destino = gerar_contexto_md(
            pasta_scripts=pasta_scripts,
            saida_md=Path(args.saida).resolve() if args.saida else None,
            incluir_testes=args.incluir_testes,
            incluir_imports_stdlib=not args.sem_stdlib,
            apenas_familia=args.apenas_familia,
            deterministico=args.deterministico,
            pasta_dados=pasta_dados,
            max_arquivos_dados=args.max_arquivos_dados,
        )
    except FileNotFoundError as exc:
        print(f"Erro: {exc}", file=sys.stderr)
        return 1

    print(f"CONTEXTO.md gerado com sucesso em: {destino}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
