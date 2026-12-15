"""Fonte 3 (reserva): mhwilds.kiranico.com. Nao tem API, entao guardamos o HTML das paginas.

So e consultada quando faltar algum dado nas outras duas fontes. Pausa maior entre
paginas para nao sobrecarregar o site.
"""
import re
import urllib.parse

from bs4 import BeautifulSoup

from .arquivos import gravar_bytes, gravar_json, slug
from .rede import ErroRede

BASE = "https://mhwilds.kiranico.com"
LIMITE_PAGINAS = 300


def _links(html_bytes, base):
    sopa = BeautifulSoup(html_bytes, "html.parser")
    saida = []
    for a in sopa.find_all("a", href=True):
        url = urllib.parse.urljoin(base, a["href"].split("#")[0])
        if url.startswith(BASE):
            saida.append(url)
    return list(dict.fromkeys(saida))


def _achar_lista(links, palavra):
    """Acha a pagina de lista de uma secao (ex.: monstros) pelos links do menu."""
    candidatos = [u for u in links if re.search(rf"/{palavra}s?/?$", urllib.parse.urlparse(u).path, re.I)]
    return candidatos[0] if candidatos else None


def importar(rede, pasta, log, secoes=("monster",)):
    destino = pasta / "bruto" / "kiranico"
    resumo = {"secoes": {}, "erros": [], "observacao": "HTML bruto, so para consulta de reserva"}
    try:
        inicio = rede.baixar(BASE + "/")
    except ErroRede as e:
        resumo["erros"].append(str(e))
        log(f"Kiranico: site indisponivel ({e}); seguindo sem ele")
        return resumo
    gravar_bytes(destino / "inicio.html", inicio)
    menu = _links(inicio, BASE + "/")

    for secao in secoes:
        lista_url = _achar_lista(menu, secao)
        if not lista_url:
            resumo["erros"].append(f"secao '{secao}' nao encontrada no menu")
            log(f"Kiranico: nao achei a secao '{secao}' no menu")
            continue
        log(f"Kiranico: lendo a lista de {secao} ({lista_url})")
        try:
            lista = rede.baixar(lista_url)
        except ErroRede as e:
            resumo["erros"].append(str(e))
            continue
        gravar_bytes(destino / secao / "_lista.html", lista)
        caminho_lista = urllib.parse.urlparse(lista_url).path.rstrip("/")
        paginas = [u for u in _links(lista, lista_url)
                   if urllib.parse.urlparse(u).path.startswith(caminho_lista + "/")]
        paginas = paginas[:LIMITE_PAGINAS]
        indice = {}
        for i, url in enumerate(paginas, 1):
            nome = slug(urllib.parse.urlparse(url).path.rsplit("/", 1)[-1])
            log(f"Kiranico: {secao} {i}/{len(paginas)}")
            try:
                gravar_bytes(destino / secao / f"{nome}.html", rede.baixar(url))
                indice[nome] = url
            except ErroRede as e:
                resumo["erros"].append(str(e))
        gravar_json(destino / secao / "_indice.json", indice)
        resumo["secoes"][secao] = len(indice)
    return resumo
