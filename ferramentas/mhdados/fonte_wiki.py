"""Fonte 2: monsterhunterwiki.org. Modulos de dados em JSON do Wilds (ataques, drops, status...)."""
import json
import urllib.parse

from .arquivos import gravar_bytes, gravar_json
from .rede import ErroRede

BASE = "https://monsterhunterwiki.org"
API = f"{BASE}/api.php"
NAMESPACE_MODULO = 828

# Lista conhecida em 15/12/2026, usada se a descoberta automatica falhar.
MODULOS_CONHECIDOS = [
    "MHWilds/data/Armor.json",
    "MHWilds/data/DecorationRates.json",
    "MHWilds/data/Decorations.json",
    "MHWilds/data/Items.json",
    "MHWilds/data/ItemsIconInfo.json",
    "MHWilds/data/Monsters/Attacks.json",
    "MHWilds/data/Monsters/DamageEffectiveness.json",
    "MHWilds/data/Monsters/DropRates.json",
    "MHWilds/data/Monsters/Enrage.json",
    "MHWilds/data/Monsters/Equipment.json",
    "MHWilds/data/Monsters/HuntersNotes.json",
    "MHWilds/data/Monsters/InfoBox.json",
    "MHWilds/data/Monsters/ItemEffectiveness.json",
    "MHWilds/data/Monsters/PartsTable.json",
    "MHWilds/data/Monsters/Quests.json",
    "MHWilds/data/Monsters/Stamina.json",
    "MHWilds/data/Monsters/StatusEffectiveness.json",
    "MHWilds/data/Quests.json",
    "MHWilds/data/Skills.json",
    "MHWilds/data/Weapons.json",
    "MHWilds/data/Weapons/Ammo.json",
    "MHWilds/data/Weapons/HighFreqNames.json",
    "MHWilds/data/Weapons/MelodyDescs.json",
    "MHWilds/data/Weapons/MelodyIcons.json",
    "MHWilds/data/Weapons/RendersDict.json",
]
MODULOS_EXTRAS = ["Utilities/data/MonsterRenders.json"]


def descobrir_modulos(rede, log):
    """Pergunta a wiki quais modulos de dados do Wilds existem hoje."""
    modulos = []
    params = {
        "action": "query", "list": "allpages", "apnamespace": NAMESPACE_MODULO,
        "apprefix": "MHWilds/data/", "aplimit": "500", "format": "json",
    }
    while True:
        dados = rede.json(f"{API}?{urllib.parse.urlencode(params)}")
        for p in dados.get("query", {}).get("allpages", []):
            titulo = p["title"].split(":", 1)[-1]
            if titulo.endswith(".json"):
                modulos.append(titulo)
        cont = dados.get("continue", {}).get("apcontinue")
        if not cont:
            break
        params["apcontinue"] = cont
    log(f"Wiki: {len(modulos)} modulos de dados encontrados")
    return modulos


def url_bruta(titulo_modulo):
    titulo = "Module:" + titulo_modulo
    return f"{BASE}/index.php?title={urllib.parse.quote(titulo)}&action=raw"


def importar(rede, pasta, log):
    destino = pasta / "bruto" / "wiki"
    resumo = {"modulos": {}, "erros": [], "descoberta": "automatica"}
    try:
        modulos = descobrir_modulos(rede, log)
        if not modulos:
            raise ErroRede("nenhum modulo encontrado")
    except ErroRede as e:
        log(f"Wiki: descoberta falhou ({e}); usando a lista conhecida")
        modulos = list(MODULOS_CONHECIDOS)
        resumo["descoberta"] = "lista conhecida"
    modulos = sorted(set(modulos)) + MODULOS_EXTRAS

    for titulo in modulos:
        caminho = destino / titulo
        log(f"Wiki: baixando {titulo}")
        try:
            bruto = rede.baixar(url_bruta(titulo))
        except ErroRede as e:
            resumo["erros"].append(str(e))
            log(f"Wiki: ERRO em {titulo}: {e}")
            continue
        try:
            dados = json.loads(bruto.decode("utf-8"))
            gravar_json(caminho, dados)
            qtd = len(dados) if isinstance(dados, (list, dict)) else 1
            resumo["modulos"][titulo] = qtd
        except (UnicodeDecodeError, json.JSONDecodeError):
            gravar_bytes(caminho.with_suffix(".txt"), bruto)
            resumo["erros"].append(f"{titulo}: nao e JSON valido; salvo como .txt para revisar")
            resumo["modulos"][titulo] = "invalido"
    log(f"Wiki: {len(resumo['modulos'])} modulos gravados, {len(resumo['erros'])} erros")
    return resumo
