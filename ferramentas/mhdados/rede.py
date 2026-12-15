"""Acesso a rede com requests: conexao reaproveitada, novas tentativas e pausa por site."""
import time
import urllib.parse

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

USER_AGENT = "BisboFinalBoss-mhdados/0.1 (ferramenta de uso pessoal para um bot de Discord privado)"


class ErroRede(Exception):
    pass


class Rede:
    def __init__(self, log, pausa_padrao=0.5, pausas_por_site=None, tentativas=3, timeout=180):
        self.log = log
        self.pausa_padrao = pausa_padrao
        self.pausas = pausas_por_site or {}
        self.timeout = timeout
        self._ultimo = {}
        self.baixados = 0
        self.bytes = 0
        self.sessao = requests.Session()
        self.sessao.headers.update({"User-Agent": USER_AGENT})
        retry = Retry(total=tentativas, backoff_factor=2,
                      status_forcelist=(429, 500, 502, 503, 504),
                      allowed_methods=("GET",), respect_retry_after_header=True)
        adaptador = HTTPAdapter(max_retries=retry, pool_maxsize=8)
        self.sessao.mount("https://", adaptador)
        self.sessao.mount("http://", adaptador)

    def _esperar(self, host):
        pausa = self.pausas.get(host, self.pausa_padrao)
        ultimo = self._ultimo.get(host)
        if ultimo is not None:
            falta = pausa - (time.monotonic() - ultimo)
            if falta > 0:
                time.sleep(falta)
        self._ultimo[host] = time.monotonic()

    def baixar(self, url):
        """Baixa a URL e devolve os bytes."""
        self._esperar(urllib.parse.urlparse(url).netloc)
        try:
            resp = self.sessao.get(url, timeout=self.timeout)
        except requests.RequestException as e:
            raise ErroRede(f"{url}: {e}") from e
        if resp.status_code != 200:
            raise ErroRede(f"{url}: HTTP {resp.status_code}")
        self.baixados += 1
        self.bytes += len(resp.content)
        return resp.content

    def json(self, url):
        dados = self.baixar(url)
        try:
            import json
            return json.loads(dados.decode("utf-8"))
        except (UnicodeDecodeError, ValueError) as e:
            raise ErroRede(f"{url}: resposta nao e JSON valido ({e})") from e
