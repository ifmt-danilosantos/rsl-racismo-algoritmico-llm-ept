"""Gerenciador de configurações globais baseado em dados (``00_config_global.csv``).

Carrega parâmetros operacionais e limiares metodológicos da Família 00 com
cache em memória (padrão Singleton com invalidação opcional por carimbo de
modificação de arquivo) e métodos de acesso tipados com fallback seguro.
"""

from __future__ import annotations

from collections.abc import Mapping
import csv
import os
from pathlib import Path
from threading import Lock
from typing import Any, ClassVar


class ConfigGlobal:
    """Leitor com cache em memória para ``dados/00_config_global.csv``.

    A primeira chamada a qualquer método ``get_*`` carrega o arquivo CSV para
    um dicionário interno indexado por ``cfg_key``. Chamadas subsequentes
    respondem diretamente da memória sem I/O de disco, a menos que o arquivo
    tenha sido modificado no sistema de arquivos ou ``recarregar()`` seja
    invocado explicitamente.
    """

    _instancia: ClassVar[ConfigGlobal | None] = None
    _lock: ClassVar[Lock] = Lock()

    def __init__(
        self,
        caminho_csv: Path,
        *,
        respeitar_env: bool = True,
    ) -> None:
        """Inicializa o leitor de configuração global.

        Args:
            caminho_csv: Caminho para o arquivo ``00_config_global.csv``.
            respeitar_env: Se ``True``, prioriza variáveis de ambiente não
                vazias com o mesmo nome da chave antes de consultar o CSV.
        """
        self._caminho_csv: Path = caminho_csv
        self._respeitar_env: bool = respeitar_env
        self._cache: dict[str, str] | None = None
        self._mtime_carregado: float | None = None
        self._somente_memoria: bool = False

    @classmethod
    def obter_instancia(cls, caminho_csv: Path) -> ConfigGlobal:
        """Retorna a instância compartilhada vinculada ao caminho informado.

        Args:
            caminho_csv: Caminho do arquivo CSV de configuração alvo.

        Returns:
            Instância de ``ConfigGlobal`` associada a ``caminho_csv``.
        """
        with cls._lock:
            if (
                cls._instancia is None
                or cls._instancia._caminho_csv != caminho_csv
            ):
                cls._instancia = cls(caminho_csv)
            return cls._instancia

    @classmethod
    def de_dicionario(
        cls,
        dados: Mapping[str, Any],
        *,
        respeitar_env: bool = False,
    ) -> ConfigGlobal:
        """Cria uma instância isolada em memória a partir de um dicionário.

        Args:
            dados: Mapeamento de chaves de configuração para seus valores.
            respeitar_env: Se ``True``, permite sobrescrita via variáveis de
                ambiente.

        Returns:
            Instância de ``ConfigGlobal`` configurada em modo somente memória.
        """
        inst = cls(Path(":memory:"), respeitar_env=respeitar_env)
        inst._somente_memoria = True
        inst._cache = {
            str(k).strip(): str(v).strip()
            for k, v in dados.items()
            if str(k).strip()
        }
        return inst

    def _garantir_cache(self) -> dict[str, str]:
        """Carrega o CSV para o cache caso esteja vazio ou desatualizado.

        Returns:
            Dicionário interno de pares ``cfg_key`` e ``cfg_value`` em cache.
        """
        with self._lock:
            if self._somente_memoria:
                if self._cache is None:
                    self._cache = {}
                return self._cache

            if not self._caminho_csv.exists():
                if self._cache is None:
                    self._cache = {}
                return self._cache

            mtime_atual = self._caminho_csv.stat().st_mtime
            if self._cache is not None and self._mtime_carregado == mtime_atual:
                return self._cache

            dados: dict[str, str] = {}
            with self._caminho_csv.open(
                mode="r", encoding="utf-8-sig", newline=""
            ) as f:
                leitor = csv.DictReader(f)
                for linha in leitor:
                    chave = str(linha.get("cfg_key") or "").strip()
                    valor = str(linha.get("cfg_value") or "").strip()
                    if chave:
                        dados[chave] = valor

            self._cache = dados
            self._mtime_carregado = mtime_atual
            return self._cache

    def recarregar(self) -> None:
        """Invalida o cache em memória e força nova leitura do disco."""
        with self._lock:
            if not self._somente_memoria:
                self._cache = None
                self._mtime_carregado = None
        self._garantir_cache()

    def limpar_cache(self) -> None:
        """Esvazia o cache em memória (útil para isolamento em testes)."""
        with self._lock:
            if not self._somente_memoria:
                self._cache = None
                self._mtime_carregado = None

    def get_str(self, chave: str, padrao: str = "") -> str:
        """Obtém uma configuração textual ou retorna ``padrao`` se ausente.

        Args:
            chave: Nome da chave de configuração (``cfg_key`` ou variável de
                ambiente).
            padrao: Valor de fallback retornado quando a chave não existe ou
                está vazia.

        Returns:
            Valor textual normalizado ou ``padrao``.
        """
        if self._respeitar_env:
            env_val = os.getenv(chave)
            if env_val is not None and env_val.strip() != "":
                return env_val.strip()

        cache = self._garantir_cache()
        valor = cache.get(chave)
        return valor if valor not in (None, "") else padrao

    def get_int(self, chave: str, padrao: int) -> int:
        """Obtém uma configuração inteira com conversão segura.

        Args:
            chave: Nome da chave de configuração.
            padrao: Valor inteiro de fallback quando ausente ou inválido.

        Returns:
            Valor convertido para ``int`` ou ``padrao``.
        """
        bruto = self.get_str(chave, "")
        if not bruto:
            return padrao
        try:
            return int(float(bruto))
        except ValueError:
            return padrao

    def get_float(self, chave: str, padrao: float) -> float:
        """Obtém uma configuração decimal (``float``) com conversão segura.

        Args:
            chave: Nome da chave de configuração.
            padrao: Valor decimal de fallback quando ausente ou inválido.

        Returns:
            Valor convertido para ``float`` ou ``padrao``.
        """
        bruto = self.get_str(chave, "")
        if not bruto:
            return padrao
        try:
            return float(bruto.replace(",", "."))
        except ValueError:
            return padrao

    def get_bool(self, chave: str, padrao: bool) -> bool:
        """Obtém uma configuração booleana com fallback seguro.

        Aceita representações como ``Sim``/``Não``, ``True``/``False``,
        ``Yes``/``No`` e ``1``/``0`` (sem distinção de maiúsculas/minúsculas).

        Args:
            chave: Nome da chave de configuração.
            padrao: Valor booleano de fallback quando ausente ou não
                reconhecido.

        Returns:
            Valor booleano interpretado ou ``padrao``.
        """
        bruto = self.get_str(chave, "").lower()
        if not bruto:
            return padrao
        if bruto in {"sim", "s", "true", "1", "yes", "y"}:
            return True
        if bruto in {"nao", "não", "n", "false", "0", "no"}:
            return False
        return padrao

    def get_tuple(
        self,
        chave: str,
        padrao: tuple[str, ...],
        separador: str = "|",
    ) -> tuple[str, ...]:
        """Obtém uma sequência imutável de strings separadas por ``separador``.

        Args:
            chave: Nome da chave de configuração.
            padrao: Tupla de fallback quando a chave não existe ou não produz
                itens não vazios.
            separador: Delimitador textual usado para dividir o valor bruto.

        Returns:
            Tupla de strings aparadas ou ``padrao``.
        """
        bruto = self.get_str(chave, "")
        if not bruto:
            return padrao
        itens = tuple(
            item.strip() for item in bruto.split(separador) if item.strip()
        )
        return itens if itens else padrao

    def get_list(
        self,
        chave: str,
        padrao: tuple[str, ...],
        separador: str = "|",
    ) -> tuple[str, ...]:
        """Obtém uma sequência mutável de strings separadas por ``separador``.

        Args:
            chave: Nome da chave de configuração.
            padrao: Valor de fallback retornado quando a chave não existe ou
                não produz itens não vazios.
            separador: Delimitador textual usado para dividir o valor bruto.

        Returns:
            Lista de strings aparadas quando o valor é não vazio, ou
            ``padrao`` caso contrário.
        """
        bruto = self.get_str(chave, "")
        if not bruto:
            return padrao
        itens = list(
            item.strip() for item in bruto.split(separador) if item.strip()
        )
        return itens if itens else padrao

    def get(self, chave: str, padrao: str = "") -> str:
        """Alias de ``get_str`` para compatibilidade com dicionários.

        Args:
            chave: Nome da chave de configuração.
            padrao: Valor textual de fallback quando ausente ou vazio.

        Returns:
            Valor textual obtido por ``get_str``.
        """
        return self.get_str(chave, padrao)

    def todas(self) -> dict[str, str]:
        """Retorna uma cópia rasa do dicionário de configurações em cache.

        Returns:
            Novo dicionário contendo as entradas atualmente em cache.
        """
        return dict(self._garantir_cache())
