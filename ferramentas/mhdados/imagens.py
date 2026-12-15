"""Imagens da wiki: icones e renders dos monstros (com armaduras e armas que levam o nome
do monstro) e os renders de armas listados no modulo RendersDict."""
import urllib.parse

from .arquivos import gravar_bytes, gravar_json, ler_json, slug
from .rede import ErroRede

API = "https://monsterhunterwiki.org/api.php"
EXTENSOES = (".webp", ".png", ".jpg", ".jpeg")
PREFIXOS = ("MHWA-", "MHWilds-")


def _arquivos_em(obj, achados):
    """Varre um JSON qualquer e junta os nomes de arquivo de imagem."""
    if isinstance(obj, dict):
        for v in obj.values():
            _arquivos_em(v, achados)
    elif isinstance(obj, list):
        for v in obj:
            _arquivos_em(v, achados)
    elif isinstance(obj, str) and obj.lower().endswith(EXTENSOES):
        achados.add(obj.removeprefix("File:").strip())


def _por_prefixo(rede, prefixo):
    params = {"action": "query", "list": "allimages", "aiprefix": prefixo,
              "aiprop": "url|size", "ailimit": "100", "format": "json"}
    achados = []
    while True:
        dados = rede.json(f"{API}?{urllib.parse.urlencode(params)}")
        achados += dados.get("query", {}).get("allimages", [])
        cont = dados.get("continue", {}).get("aicontinue")
        if not cont:
            return achados
        params["aicontinue"] = cont


def _urls_por_nome(rede, nomes):
    """Pega a URL direta de varios arquivos de uma vez (ate 50 por pedido)."""
    urls = {}
    nomes = sorted(nomes)
    for i in range(0, len(nomes), 50):
        lote = nomes[i:i + 50]
        params = {"action": "query", "prop": "imageinfo", "iiprop": "url|size", "format": "json",
                  "titles": "|".join("File:" + n for n in lote)}
        dados = rede.json(f"{API}?{urllib.parse.urlencode(params)}")
        for pagina in dados.get("query", {}).get("pages", {}).values():
            info = (pagina.get("imageinfo") or [{}])[0]
            if info.get("url"):
                urls[pagina["title"].removeprefix("File:")] = info["url"]
    return urls


def _baixar(rede, url, caminho, resumo):
    if caminho.exists():
        resumo["ja_existiam"] += 1
        return True
    try:
        gravar_bytes(caminho, rede.baixar(url))
        resumo["baixadas"] += 1
        return True
    except ErroRede as e:
        resumo["erros"].append(str(e))
        return False


def importar(rede, pasta, log):
    destino = pasta / "imagens"
    resumo = {"baixadas": 0, "ja_existiam": 0, "erros": [], "monstros_sem_icone": [], "monstros_sem_render": []}
    indice = {"monstros": {}, "armas": {}}

    # 1) monstros: nomes vindos do MHDB
    monstros = ler_json(pasta / "bruto" / "mhdb" / "monsters.json", []) or []
    nomes = [m.get("name") for m in monstros if m.get("name")]
    for nome in nomes:
        arquivos = {}
        for pre in PREFIXOS:
            try:
                for img in _por_prefixo(rede, pre + nome):
                    titulo = img["name"].replace("_", " ")
                    if "Icon" in titulo or "Render" in titulo:
                        arquivos[img["name"]] = img["url"]
            except ErroRede as e:
                resumo["erros"].append(str(e))
        pasta_m = destino / "monstros" / slug(nome)
        salvos = []
        for arq, url in sorted(arquivos.items()):
            if _baixar(rede, url, pasta_m / arq, resumo):
                salvos.append(arq)
        indice["monstros"][nome] = salvos
        so_dele = [a for a in salvos if "Armor" not in a and "Render" in a]
        if not any("Icon" in a for a in salvos):
            resumo["monstros_sem_icone"].append(nome)
        if not so_dele:
            resumo["monstros_sem_render"].append(nome)
        log(f"Imagens: {nome} -> {len(salvos)} arquivos")

    # 2) renders das armas (modulo RendersDict da wiki)
    renders = ler_json(pasta / "bruto" / "wiki" / "MHWilds" / "data" / "Weapons" / "RendersDict.json")
    if renders:
        achados = set()
        _arquivos_em(renders, achados)
        log(f"Imagens: {len(achados)} renders de armas listados")
        try:
            urls = _urls_por_nome(rede, achados)
        except ErroRede as e:
            urls = {}
            resumo["erros"].append(str(e))
        for arq, url in sorted(urls.items()):
            if _baixar(rede, url, destino / "armas" / arq.replace(" ", "_"), resumo):
                indice["armas"][arq] = url
        faltando = sorted(achados - set(urls))
        if faltando:
            resumo["erros"].append(f"{len(faltando)} renders de armas sem URL na wiki")
    else:
        resumo["erros"].append("RendersDict.json nao encontrado; renders de armas pulados")

    gravar_json(destino / "indice.json", indice)
    log(f"Imagens: {resumo['baixadas']} novas, {resumo['ja_existiam']} ja existiam, {len(resumo['erros'])} erros")
    return resumo
