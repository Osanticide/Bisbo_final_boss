"""Gera os catálogos TOML do Monster Hunting que o bot lê.

Entrada:
    - o JSON exportado do Estúdio de monstros (botão "Exportar JSON"), com os
      monstros, os nomes revisados e os itens e iniciais;
    - os conjuntos de armadura do MHDB (bruto/mhdb/armor_sets.json), para as
      resistências elementais.

Saída (pasta bisbo/catalog/monster_hunting/ do bot):
    tipos_de_arma.toml, monstros.toml, armas.toml, armaduras.toml,
    materiais.toml, itens.toml

Os arquivos gerados nunca são editados à mão: mudou um dado, muda na origem
(Estúdio ou as tabelas deste arquivo) e gera de novo.
"""
from __future__ import annotations

from pathlib import Path

from .arquivos import ler_json

# --- decisões fixas (doc "Armas (decisões)" e Guia) --------------------------------------

# chave: (abreviação no Estúdio, nome, nome em português, estilo, vida %, fator de potência)
TIPOS_DE_ARMA = {
    "great_sword": ("GS", "Great Sword", "Espada Grande", "Bloqueio", 15, 0.88),
    "long_sword": ("LS", "Long Sword", "Espada Longa", "Esquiva", -10, 1.38),
    "sword_and_shield": ("SnS", "Sword and Shield", "Espada e Escudo", "Equilibrado", -5, 1.31),
    "dual_blades": ("DB", "Dual Blades", "Lâminas Duplas", "Esquiva", -20, 1.13),
    "hammer": ("Hammer", "Hammer", "Martelo", "Esquiva", 0, 0.83),
    "hunting_horn": ("HH", "Hunting Horn", "Berrante", "Equilibrado", 10, 1.88),
    "lance": ("Lance", "Lance", "Lança", "Bloqueio", 0, 1.50),
    "gunlance": ("GL", "Gunlance", "Lançarma", "Bloqueio", -10, 1.15),
    "switch_axe": ("SA", "Switch Axe", "Machado-Espada", "Esquiva", 0, 1.18),
    "charge_blade": ("CB", "Charge Blade", "Lâmina Carregada", "Bloqueio", 0, 1.08),
    "insect_glaive": ("IG", "Insect Glaive", "Glaive Inseto", "Esquiva", -10, 2.00),
    "light_bowgun": ("LBG", "Light Bowgun", "Besta Leve", "Esquiva", 0, 2.02),
    "heavy_bowgun": ("HBG", "Heavy Bowgun", "Besta Pesada", "Bloqueio", 0, 1.39),
    "bow": ("Bow", "Bow", "Arco", "Esquiva", -15, 1.69),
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


def montar(estudio, armor_sets):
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

    monstros, armas, armaduras, materiais = {}, {}, {}, {}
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
                    "nomes": ns, "ativo": True}

    # Equipamento inicial: grátis, rank único, sem atributo nem resistências.
    for chave, (abrev, *_resto) in TIPOS_DE_ARMA.items():
        armas[f"inicial_{chave}"] = {"monstro": "", "rank_jogo": "inicial", "tipo": chave, "tier": 1,
                                    "atributo": "", "nomes": [armas_iniciais.get(abrev, f"Hope {abrev}")],
                                    "ativo": True}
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
            "materiais": ("materiais", materiais), "itens": ("itens", itens)}


def gerar(caminho_estudio, pasta_dados, saida, log=print):
    estudio = ler_json(Path(caminho_estudio))
    if not estudio or "monstros" not in estudio:
        raise ErroCatalogo(f"{caminho_estudio}: não parece um JSON exportado do Estúdio")
    armor_sets = ler_json(Path(pasta_dados) / "bruto" / "mhdb" / "armor_sets.json")
    if not armor_sets:
        raise ErroCatalogo("falta bruto/mhdb/armor_sets.json (rode 'importar --so mhdb')")
    tudo = montar(estudio, armor_sets)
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
