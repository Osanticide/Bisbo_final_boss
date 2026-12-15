"""Fonte: Monster Hunter Stories 2 no Kiranico (mhst.kiranico.com/mhs2).

Guarda o HTML das listas (habilidades, genes, monstros, monsties) e das paginas
individuais de monstros e monsties. A leitura dos golpes e feita depois, na analise.
"""
import urllib.parse

from bs4 import BeautifulSoup

from .arquivos import gravar_bytes, gravar_json, slug
from .rede import ErroRede

BASE = "https://mhst.kiranico.com"
LISTAS = {
    "skills": "/mhs2/data/skills",
    "genes": "/mhs2/data/genes",
    "monsters": "/mhs2/data/monsters",
    "monsties": "/mhs2/data/monsties",
}
SEGUIR = ("monsters", "monsties")
LIMITE_POR_LISTA = 400


def _links(html_bytes, base, prefixo):
    sopa = BeautifulSoup(html_bytes, "html.parser")
    saida = []
    for a in sopa.find_all("a", href=True):
        url = urllib.parse.urljoin(base, a["href"].split("#")[0])
        caminho = urllib.parse.urlparse(url).path.rstrip("/")
        if url.startswith(BASE) and caminho.startswith(prefixo + "/"):
            saida.append(url)
    return list(dict.fromkeys(saida))


def importar(rede, pasta, log):
    destino = pasta / "bruto" / "mhst2"
    resumo = {"listas": {}, "paginas": {}, "erros": []}
    for nome, caminho in LISTAS.items():
        url = BASE + caminho
        log(f"MHST2: lista {nome}")
        try:
            html = rede.baixar(url)
        except ErroRede as e:
            resumo["erros"].append(str(e))
            log(f"MHST2: falhou {nome} ({e})")
            continue
        gravar_bytes(destino / f"{nome}.html", html)
        resumo["listas"][nome] = len(html)
        if nome not in SEGUIR:
            continue
        paginas = _links(html, url, caminho)[:LIMITE_POR_LISTA]
        indice = {}
        for i, pagina in enumerate(paginas, 1):
            arquivo = slug(urllib.parse.urlparse(pagina).path.rsplit("/", 1)[-1])
            if i == 1 or i % 20 == 0:
                log(f"MHST2: {nome} {i}/{len(paginas)}")
            try:
                gravar_bytes(destino / nome / f"{arquivo}.html", rede.baixar(pagina))
                indice[arquivo] = pagina
            except ErroRede as e:
                resumo["erros"].append(str(e))
        gravar_json(destino / nome / "_indice.json", indice)
        resumo["paginas"][nome] = len(indice)
    return resumo
