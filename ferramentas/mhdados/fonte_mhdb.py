"""Fonte 1: MHDB Wilds (https://docs.wilds.mhdb.io). API em JSON, fonte principal."""
from .arquivos import gravar_json
from .rede import ErroRede

BASE = "https://wilds.mhdb.io"
ENDPOINTS = [
    "monsters",
    "armor",
    "armor/sets",
    "weapons",
    "items",
    "skills",
    "locations",
    "ailments",
    "charms",
    "decorations",
]


def importar(rede, pasta, log, idioma="en"):
    destino = pasta / "bruto" / "mhdb"
    resumo = {"idioma": idioma, "versao_da_fonte": None, "endpoints": {}, "erros": []}

    try:
        resumo["versao_da_fonte"] = rede.json(f"{BASE}/version").get("version")
        log(f"MHDB: versao da base {resumo['versao_da_fonte']}")
    except ErroRede as e:
        resumo["erros"].append(str(e))
        log(f"MHDB: nao consegui ler a versao ({e})")

    for ep in ENDPOINTS:
        nome = ep.replace("/", "_")
        url = f"{BASE}/{idioma}/{ep}"
        log(f"MHDB: baixando {ep} (as maiores podem demorar)...")
        try:
            dados = rede.json(url)
        except ErroRede as e:
            resumo["erros"].append(str(e))
            log(f"MHDB: ERRO em {ep}: {e}")
            continue
        gravar_json(destino / f"{nome}.json", dados)
        qtd = len(dados) if isinstance(dados, list) else 1
        resumo["endpoints"][ep] = qtd
        log(f"MHDB: {ep} -> {qtd} registros")
    return resumo
