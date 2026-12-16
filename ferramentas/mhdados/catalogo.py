"""Gera os catálogos TOML do Monster Hunting que o bot lê.

Entrada:
    - o JSON exportado do Estúdio de monstros (botão "Exportar JSON"), com os
      monstros, os nomes revisados e os itens e iniciais;
    - os conjuntos de armadura do MHDB (bruto/mhdb/armor_sets.json), para as
      resistências elementais;
    - os monstros do MHDB (bruto/mhdb/monsters.json), para fraquezas,
      resistências e mapas de cada monstro.

Saída (pasta bisbo/catalog/monster_hunting/ do bot):
    tipos_de_arma.toml, monstros.toml, armas.toml, armaduras.toml,
    materiais.toml, itens.toml, golpes.toml (kits dos monstros), mapas.toml

Os arquivos gerados nunca são editados à mão: mudou um dado, muda na origem
(Estúdio ou as tabelas deste arquivo) e gera de novo.
"""
from __future__ import annotations

from pathlib import Path

from .arquivos import ler_json

# --- decisões fixas (doc "Armas (decisões)" e Guia) --------------------------------------

# chave: (abreviação no Estúdio, nome, nome em português, estilo, vida %, fator de potência)
# Fatores calibrados no motor de verdade (bisbo/hunting/engine) em 16/12/2026: monstros do
# tier 1, arma rank 2 sem atributo, alvo de 16 turnos, com um jogador automático "mediano".
TIPOS_DE_ARMA = {
    "great_sword": ("GS", "Great Sword", "Espada Grande", "Bloqueio", 15, 0.90),
    "long_sword": ("LS", "Long Sword", "Espada Longa", "Esquiva", -10, 1.23),
    "sword_and_shield": ("SnS", "Sword and Shield", "Espada e Escudo", "Equilibrado", -5, 1.20),
    "dual_blades": ("DB", "Dual Blades", "Lâminas Duplas", "Esquiva", -20, 1.05),
    "hammer": ("Hammer", "Hammer", "Martelo", "Esquiva", 0, 0.75),
    "hunting_horn": ("HH", "Hunting Horn", "Berrante", "Equilibrado", 10, 1.70),
    "lance": ("Lance", "Lance", "Lança", "Bloqueio", 0, 1.57),
    "gunlance": ("GL", "Gunlance", "Lançarma", "Bloqueio", -10, 1.14),
    "switch_axe": ("SA", "Switch Axe", "Machado-Espada", "Esquiva", 0, 1.11),
    "charge_blade": ("CB", "Charge Blade", "Lâmina Carregada", "Bloqueio", 0, 1.24),
    "insect_glaive": ("IG", "Insect Glaive", "Glaive Inseto", "Esquiva", -10, 1.80),
    "light_bowgun": ("LBG", "Light Bowgun", "Besta Leve", "Esquiva", 0, 1.86),
    "heavy_bowgun": ("HBG", "Heavy Bowgun", "Besta Pesada", "Bloqueio", 0, 1.20),
    "bow": ("Bow", "Bow", "Arco", "Esquiva", -15, 1.43),
}
POR_ABREVIACAO = {v[0]: k for k, v in TIPOS_DE_ARMA.items()}

# Itens da bolsa: efeito, valor, limite por caçada e preço na loja do /camp.
ITENS = {
    "potion": {"efeito": "cura", "valor": 30, "limite_bolsa": 4, "preco": 30},
    "mega_potion": {"efeito": "cura", "valor": 60, "limite_bolsa": 1, "preco": 90},
    "antidote": {"efeito": "remove_status", "status": ["veneno"], "limite_bolsa": 2, "preco": 25},
    "deodorant": {"efeito": "remove_status", "status": ["paralisia", "explosão"],
                  "limite_bolsa": 2, "preco": 25},
    "wild_jerky": {"efeito": "remove_status", "status": ["sangramento"], "limite_bolsa": 2,
                   "preco": 25},
}

ELEMENTOS_MHDB = {"fire": "fogo", "water": "água", "ice": "gelo", "thunder": "trovão",
                  "dragon": "dragão"}
# Atributos que podem chegar em inglês do MHDB (o Estúdio já deveria trazer em português).
ATRIBUTOS = {**ELEMENTOS_MHDB, "poison": "veneno", "sleep": "sono", "paralysis": "paralisia",
             "blastblight": "explosão", "blast": "explosão"}
LIMIAR_RESISTENCIA = 10  # soma das 5 peças: >= 10 resiste, <= -10 fraco

# Mapas do Wilds (nome no MHDB -> chave e nome no bot).
MAPAS = {
    "Windward Plains": ("planicies_ventosas", "Planícies Ventosas"),
    "Scarlet Forest": ("floresta_escarlate", "Floresta Escarlate"),
    "Oilwell Basin": ("bacia_petrolifera", "Bacia Petrolífera"),
    "Iceshard Cliffs": ("penhascos_gelidos", "Penhascos Gélidos"),
    "Ruins of Wyveria": ("ruinas_de_wyveria", "Ruínas de Wyveria"),
}
# Detalhes de arma que vêm do MHDB (tipo de disparo, frasco, revestimentos).
DISPAROS = {"normal": "normal", "long": "longo", "wide": "amplo"}
FRASCO_SA = {"power": "poder"}  # os outros frascos do jogo viram "elemento"
FRASCO_CB = {"impact": "impacto", "element": "elemento"}
REVESTIMENTOS = {"power": "poder", "close-range": "curto_alcance", "poison": "veneno",
                 "paralysis": "paralisia", "sleep": "sono", "blast": "explosão"}
PADRAO_ARMA = {"gunlance": {"disparo": "normal"}, "switch_axe": {"frasco": "poder"},
               "charge_blade": {"frasco": "impacto"}, "bow": {"revestimentos": ["poder", "curto_alcance"]}}
TIPOS_DE_GOLPE = {"Físico": "fisico", "Elemental": "elemental", "Especial": "especial", "Efeito": "efeito"}
EFEITOS = {"": "", "Concussão": "concussao", "Perder a ação": "perder_acao"}
STATUS = ("", "veneno", "sono", "paralisia", "sangramento", "explosão")


class ErroCatalogo(Exception):
    pass


# --- TOML ------------------------------------------------------------------------------------

def _valor(v):
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (int, float)):
        return repr(v)
    if isinstance(v, str):
        return '"' + v.replace("\\", "\\\\").replace('"', '\\"') + '"'
    if isinstance(v, list):
        return "[" + ", ".join(_valor(x) for x in v) + "]"
    raise TypeError(f"valor sem formato TOML: {v!r}")


def _toml(cabecalho, secao, entradas):
    linhas = [f"# {linha}" if linha else "#" for linha in cabecalho.splitlines()]
    for chave, campos in entradas.items():
        linhas.append("")
        linhas.append(f"[{secao}.{chave}]")
        for nome, v in campos.items():
            linhas.append(f"{nome} = {_valor(v)}")
    return "\n".join(linhas) + "\n"


def _chave(texto):
    return texto.replace("-", "_").lower()


# --- montagem --------------------------------------------------------------------------------

def _resistencias(sets, nome_set):
    """Soma as resistências das peças do set do jogo e aplica o limiar."""
    if nome_set is None:
        return [], []
    s = sets.get(nome_set)
    if s is None:
        raise ErroCatalogo(f"conjunto de armadura '{nome_set}' não existe no MHDB")
    soma = {k: 0 for k in ELEMENTOS_MHDB}
    for peca in s["pieces"]:
        for k, v in (peca.get("resistances") or {}).items():
            if k in soma:
                soma[k] += v
    resiste = [ELEMENTOS_MHDB[k] for k, v in soma.items() if v >= LIMIAR_RESISTENCIA]
    fraco = [ELEMENTOS_MHDB[k] for k, v in soma.items() if v <= -LIMIAR_RESISTENCIA]
    return resiste, fraco


def _dados_mhdb(monstros_mhdb, nome):
    """Fraquezas, resistências e mapas de um monstro no MHDB."""
    m = next((x for x in monstros_mhdb if x.get("name") == nome), None)
    if m is None:
        raise ErroCatalogo(f"{nome}: não existe no MHDB (bruto/mhdb/monsters.json)")
    fraco, fraco_forte = [], []
    for w in m.get("weaknesses") or []:
        if w.get("kind") != "element" or w.get("condition") or w.get("element") not in ELEMENTOS_MHDB:
            continue
        (fraco_forte if (w.get("level") or 1) >= 2 else fraco).append(ELEMENTOS_MHDB[w["element"]])
    resiste = [ELEMENTOS_MHDB[r["element"]] for r in m.get("resistances") or []
               if r.get("kind") == "element" and not r.get("condition") and r.get("element") in ELEMENTOS_MHDB]
    mapas = [MAPAS[loc["name"]][0] for loc in m.get("locations") or [] if loc.get("name") in MAPAS]
    return fraco, fraco_forte, resiste, mapas


def _detalhes_arma(tipo, nomes, armas_mhdb):
    """Disparo, frasco ou revestimentos da arma, pelo nome real no MHDB."""
    if tipo not in PADRAO_ARMA:
        return {}
    w = next((x for x in armas_mhdb if x.get("name") in nomes), None)
    if w is None:
        return dict(PADRAO_ARMA[tipo])
    if tipo == "gunlance":
        return {"disparo": DISPAROS.get(w.get("shell") or "", "normal")}
    if tipo == "switch_axe":
        kind = (w.get("phial") or {}).get("kind", "power") if isinstance(w.get("phial"), dict) else w.get("phial")
        return {"frasco": FRASCO_SA.get(kind, "elemento")}
    if tipo == "charge_blade":
        return {"frasco": FRASCO_CB.get(w.get("phial") or "", "impacto")}
    rev = [REVESTIMENTOS[c] for c in w.get("coatings") or [] if c in REVESTIMENTOS]
    return {"revestimentos": rev or list(PADRAO_ARMA["bow"]["revestimentos"])}


def _golpes(m, erros):
    saida = []
    for i, g in enumerate(m.get("golpes") or [], 1):
        tipo = TIPOS_DE_GOLPE.get(g.get("tipo"))
        efeito = EFEITOS.get(g.get("efeito") or "")
        status = g.get("status") or ""
        if tipo is None or efeito is None or status not in STATUS:
            erros.append(f"{m['nome']}: golpe {g.get('nome')!r} com tipo, efeito ou status desconhecido")
            continue
        saida.append({
            "nome": g["nome"].strip(), "tipo": tipo, "potencia": int(g.get("potencia") or 0),
            "acertos": int(g.get("acertos") or 1), "peso": int(g.get("peso") or 1),
            "usos": int(g.get("usos") or 0) if tipo == "especial" else 0,
            "elemental": bool(g.get("elemental")) or tipo == "elemental",
            "status": status, "chance": int(g.get("chance") or 0), "efeito": efeito,
            "so_na_furia": (g.get("condicao") or "") == "Só na Fúria",
        })
    if not saida:
        erros.append(f"{m['nome']}: kit de golpes vazio (monte no Estúdio)")
    elif not m.get("kit_revisado"):
        erros.append(f"{m['nome']}: kit de golpes ainda não revisado no Estúdio")
    return saida


def montar(estudio, armor_sets, monstros_mhdb=(), armas_mhdb=()):
    erros = []
    sets = {s["name"]: s for s in armor_sets}
    gerais = estudio.get("itens_e_iniciais") or {}
    iniciais = (gerais.get("iniciais") or {})
    armas_iniciais = iniciais.get("armas") or {}

    tipos = {}
    for ordem, (chave, (abrev, nome, nome_pt, estilo, vida, fator)) in enumerate(TIPOS_DE_ARMA.items(), 1):
        inicial = armas_iniciais.get(abrev)
        if not inicial:
            erros.append(f"falta o nome da arma inicial de {nome}")
        tipos[chave] = {"nome": nome, "nome_pt": nome_pt, "abreviacao": abrev, "estilo": estilo,
                        "vida": vida, "fator": fator, "ordem": ordem}

    monstros, armas, armaduras, materiais, golpes = {}, {}, {}, {}, {}
    for m in sorted(estudio["monstros"], key=lambda x: x.get("ordem", 0)):
        mid = _chave(m["id"])
        nomes = m.get("nomes")
        if not nomes:
            erros.append(f"{m['nome']}: sem nomes (revise no Estúdio)")
            continue
        monstros[mid] = {"nome": m["nome"], "regiao": "wilds", "tier_baixo": m.get("tier_baixo") or 0,
                         "tier_alto": m.get("tier_alto") or 0, "classe": m.get("classe", "Comum"),
                         "elemento": m.get("elemento") or "", "especie": m.get("especie", ""),
                         "tendencia": m.get("tendencia", ""), "chefe_do_tier": m.get("chefe_do_tier") or 0,
                         "nomes_revisados": bool(m.get("nomes_revisados")), "ativo": True}
        try:
            fraco, fraco_forte, resiste, mapas = _dados_mhdb(monstros_mhdb, m["nome"])
        except ErroCatalogo as e:
            erros.append(str(e))
            fraco, fraco_forte, resiste, mapas = [], [], [], []
        if not mapas:
            erros.append(f"{m['nome']}: sem mapa no MHDB")
        monstros[mid].update({
            "alvo_dano": int(m.get("alvo_dano") or 0), "fraco": fraco, "fraco_forte": fraco_forte,
            "resiste": resiste, "mapas": mapas})
        for i, g in enumerate(_golpes(m, erros), 1):
            golpes[f"{mid}_{i}"] = {"monstro": mid, "ordem": i, **g}
        for rank_jogo in ("baixo", "alto"):
            r = nomes.get(rank_jogo)
            if not r:
                continue
            tier = r["tier"]
            for i, nome in enumerate(r["materiais"], 1):
                materiais[f"{mid}_{rank_jogo}_{i}"] = {
                    "nome": nome, "monstro": mid, "rank_jogo": rank_jogo, "nivel": i, "tier": tier,
                    "ativo": True}
            if r.get("armadura"):
                try:
                    resiste, fraco = _resistencias(sets, r["armadura"])
                except ErroCatalogo as e:
                    erros.append(f"{m['nome']} ({rank_jogo}): {e}")
                    resiste, fraco = [], []
                armaduras[f"{mid}_{rank_jogo}"] = {
                    "nome": r["armadura"], "monstro": mid, "rank_jogo": rank_jogo, "tier": tier,
                    "resiste": resiste, "fraco": fraco, "ativo": True}
            for a in r["armas"]:
                tipo = POR_ABREVIACAO.get(a["tipo"])
                if tipo is None:
                    erros.append(f"{m['nome']}: tipo de arma desconhecido {a['tipo']}")
                    continue
                ns = [x["nome"].strip() for x in a["ranks"]]
                if len(ns) != 3 or not all(ns):
                    erros.append(f"{m['nome']} ({rank_jogo}, {a['tipo']}): precisa de 3 nomes")
                    continue
                armas[f"{mid}_{rank_jogo}_{tipo}"] = {
                    "monstro": mid, "rank_jogo": rank_jogo, "tipo": tipo, "tier": tier,
                    "atributo": ATRIBUTOS.get(a.get("atributo") or "", a.get("atributo") or ""),
                    "nomes": ns, "ativo": True, **_detalhes_arma(tipo, ns, armas_mhdb)}

    # Equipamento inicial: grátis, rank único, sem atributo nem resistências.
    for chave, (abrev, *_resto) in TIPOS_DE_ARMA.items():
        nome = armas_iniciais.get(abrev, f"Hope {abrev}")
        armas[f"inicial_{chave}"] = {"monstro": "", "rank_jogo": "inicial", "tipo": chave, "tier": 1,
                                    "atributo": "", "nomes": [nome], "ativo": True,
                                    **_detalhes_arma(chave, [nome, f"{nome} I"], armas_mhdb)}
    armaduras["inicial"] = {"nome": iniciais.get("armadura") or "Hope", "monstro": "",
                            "rank_jogo": "inicial", "tier": 1, "resiste": [], "fraco": [], "ativo": True}

    itens = {}
    nomes_itens = {x["id"]: x["nome"] for x in gerais.get("itens", [])}
    for chave, campos in ITENS.items():
        if chave not in nomes_itens:
            erros.append(f"falta o nome do item {chave}")
        itens[chave] = {"nome": nomes_itens.get(chave, chave), **campos, "ativo": True}

    if erros:
        raise ErroCatalogo("Problemas para gerar o catálogo:\n- " + "\n- ".join(erros))
    return {"tipos_de_arma": ("tipos", tipos), "monstros": ("monstros", monstros),
            "armas": ("armas", armas), "armaduras": ("armaduras", armaduras),
            "materiais": ("materiais", materiais), "itens": ("itens", itens),
            "golpes": ("golpes", golpes),
            "mapas": ("mapas", {k: {"nome": n, "regiao": "wilds"} for k, n in MAPAS.values()})}


def gerar(caminho_estudio, pasta_dados, saida, log=print):
    estudio = ler_json(Path(caminho_estudio))
    if not estudio or "monstros" not in estudio:
        raise ErroCatalogo(f"{caminho_estudio}: não parece um JSON exportado do Estúdio")
    armor_sets = ler_json(Path(pasta_dados) / "bruto" / "mhdb" / "armor_sets.json")
    if not armor_sets:
        raise ErroCatalogo("falta bruto/mhdb/armor_sets.json (rode 'importar --so mhdb')")
    monstros_mhdb = ler_json(Path(pasta_dados) / "bruto" / "mhdb" / "monsters.json")
    if not monstros_mhdb:
        raise ErroCatalogo("falta bruto/mhdb/monsters.json (rode 'importar --so mhdb')")
    armas_mhdb = ler_json(Path(pasta_dados) / "bruto" / "mhdb" / "weapons.json") or []
    tudo = montar(estudio, armor_sets, monstros_mhdb, armas_mhdb)
    saida = Path(saida)
    saida.mkdir(parents=True, exist_ok=True)
    sem_revisao = [v["nome"] for v in tudo["monstros"][1].values() if not v["nomes_revisados"]]
    for arquivo, (secao, entradas) in tudo.items():
        cabecalho = ("GERADO por 'python -m mhdados catalogo'.\n"
                     "Não edite à mão: mude no Estúdio de monstros e gere de novo.")
        (saida / f"{arquivo}.toml").write_text(_toml(cabecalho, secao, entradas), encoding="utf-8")
        log(f"{arquivo}.toml: {len(entradas)} entradas")
    if sem_revisao:
        log(f"Aviso: nomes ainda não revisados no Estúdio: {', '.join(sem_revisao)}")
    return tudo
