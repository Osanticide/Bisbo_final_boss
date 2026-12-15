"""Etapa 1 (lote 2): armaduras do MHDB no formato do nosso jogo + vida base do cacador.

Le bruto/mhdb/armor_sets.json e regras/etapa1_armaduras.json; grava provisorio.sqlite
e relatorios/etapa1_armaduras.json.
"""
import collections
import datetime as dt
import shutil
from pathlib import Path

from . import base
from .arquivos import gravar_json, ler_json

ELEMENTOS = {"fire": "fogo", "water": "agua", "ice": "gelo", "thunder": "trovao", "dragon": "dragao"}
REGRAS = "etapa1_armaduras.json"


def carregar_regras(pasta, log):
    destino = Path(pasta) / "regras" / REGRAS
    if not destino.exists():
        destino.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(Path(__file__).parent / "regras_padrao" / REGRAS, destino)
        log(f"Regras padrao copiadas para {destino} (pode editar e rodar de novo).")
    return ler_json(destino)


def resist_jogo(conjunto):
    soma = collections.Counter({k: 0 for k in ELEMENTOS})
    for peca in conjunto["pieces"]:
        for k, v in (peca.get("resistances") or {}).items():
            soma[k] += v
    return dict(soma)


def perfil(soma, limiar):
    out = {}
    for en, pt in ELEMENTOS.items():
        v = soma.get(en, 0)
        out[pt] = "resiste" if v >= limiar else ("fraco" if v <= -limiar else "neutro")
    return out


def arredonda(x, passo):
    return int(round(x / passo) * passo)


def stats(curva, tier, rank, fracao=1.0):
    k = curva["multiplicador_tier"][str(tier)] * curva["multiplicador_rank"][str(rank)] * fracao
    vida = arredonda(curva["vida_t1r1"] * k, curva["arredondar_vida"])
    defesa = arredonda(curva["defesa_t1r1"] * k, curva["arredondar_defesa"])
    return vida, defesa


def adaptar(pasta, log):
    pasta = Path(pasta)
    regras = carregar_regras(pasta, log)
    sets_jogo = ler_json(pasta / "bruto" / "mhdb" / "armor_sets.json")
    if not sets_jogo:
        raise SystemExit("Nao achei bruto/mhdb/armor_sets.json. Rode 'importar --so mhdb' antes.")
    por_nome = {s["name"]: s for s in sets_jogo}
    curva, res = regras["curva"], regras["resistencia"]
    limiar = res["limiar"]
    linhas, revisar, usados = [], [], set()

    mapa = {t: l for t, l in regras["mapa"].items() if not t.startswith("_")}
    for tier, lista in mapa.items():
        rank_jogo = "baixo" if int(tier) <= 5 else "alto"
        for monstro, nome_set in lista:
            conj = por_nome.get(nome_set) if nome_set else None
            if conj is None:
                motivo = "o jogo nao tem armadura deste monstro neste rank" if nome_set is None \
                    else f"set '{nome_set}' nao encontrado no MHDB"
                revisar.append({"monstro": monstro, "tier": tier, "motivo": motivo})
                continue
            usados.add(nome_set)
            soma = resist_jogo(conj)
            prf = perfil(soma, limiar)
            ranks_jogo = sorted({p["rank"] for p in conj["pieces"]})
            alerta = None
            if ranks_jogo != (["low"] if rank_jogo == "baixo" else ["high"]):
                alerta = f"rank do jogo {ranks_jogo} nao bate com o tier {tier}"
                revisar.append({"monstro": monstro, "tier": tier, "motivo": alerta})
            for r in (1, 2, 3):
                vida, defesa = stats(curva, tier, r)
                linhas.append({
                    "monstro": monstro, "rank_jogo": rank_jogo, "tier": tier, "set_jogo": nome_set,
                    "rank": r, "vida": vida, "defesa": defesa,
                    "reducao_defesa": round(defesa / (100 + defesa), 4),
                    **prf, "jogo_resist": soma,
                    "origem": {
                        "vida": f"curva: {curva['vida_t1r1']} x tier {tier} x rank {r}",
                        "defesa": f"curva: {curva['defesa_t1r1']} x tier {tier} x rank {r}",
                        "resistencias": f"MHDB armor_sets '{nome_set}', soma das pecas, limiar {limiar}",
                    },
                    "revisar": alerta,
                })

    ini = regras["inicial"]
    conj = por_nome.get(ini["set_jogo"])
    vida, defesa = stats(curva, 1, 1, ini["fracao_do_t1r1"])
    prf = {pt: "neutro" for pt in ELEMENTOS.values()} if ini["resistencias_neutras"] \
        else perfil(resist_jogo(conj), limiar)
    linhas.append({
        "monstro": None, "rank_jogo": "inicial", "tier": "0", "set_jogo": ini["set_jogo"], "rank": 1,
        "vida": vida, "defesa": defesa, "reducao_defesa": round(defesa / (100 + defesa), 4), **prf,
        "jogo_resist": resist_jogo(conj) if conj else {},
        "origem": {"vida": f"{ini['fracao_do_t1r1']} do tier 1 rank 1", "defesa": "idem",
                   "resistencias": "neutras por regra" if ini["resistencias_neutras"] else "jogo"},
        "revisar": None if conj else f"set inicial '{ini['set_jogo']}' nao encontrado",
    })
    if conj:
        usados.add(ini["set_jogo"])

    # o que ficou de fora, por motivo
    fora = collections.defaultdict(list)
    reservados = set(regras.get("reservados_temperados", []))
    for s in sets_jogo:
        n = s["name"]
        if n in usados:
            continue
        if n in reservados:
            fora["reservado para os Temperados (gama)"].append(n)
        elif n.endswith("β") and n[:-1] + "α" in usados:
            fora["beta igual ao alfa sem skills"].append(n)
        elif len(s["pieces"]) < 5:
            fora["peca avulsa, nao e set completo"].append(n)
        else:
            fora["set generico ou de monstro fora dos tiers"].append(n)

    vida_base = regras["cacador"]["vida_base"]
    con = base.abrir(pasta)
    base.gravar_armaduras(con, linhas, {"vida_base": (vida_base, "chute da etapa 1")})
    con.close()

    tiers = list(mapa.keys()) + ["Temperados"]
    curva_tabela = []
    for t in tiers:
        row = {"tier": t}
        for r in (1, 2, 3):
            v, d = stats(curva, t, r)
            row[f"r{r}"] = {"vida_armadura": v, "vida_total": v + vida_base, "defesa": d,
                            "reducao": round(d / (100 + d), 3)}
        curva_tabela.append(row)

    relatorio = {
        "gerado_em": dt.datetime.now().isoformat(timespec="seconds"),
        "regras": regras,
        "armaduras": len([ln for ln in linhas if ln["rank"] == 1]),
        "linhas": len(linhas),
        "curva": curva_tabela,
        "perfis": [{k: ln[k] for k in ("monstro", "tier", "set_jogo", *ELEMENTOS.values(), "jogo_resist")}
                   for ln in linhas if ln["rank"] == 1],
        "revisar": revisar,
        "fora": {k: sorted(v) for k, v in fora.items()},
    }
    gravar_json(pasta / "relatorios" / "etapa1_armaduras.json", relatorio)
    log(f"Etapa 1: {relatorio['armaduras']} armaduras ({len(linhas)} linhas com os 3 ranks), "
        f"{len(revisar)} para revisar, {sum(len(v) for v in fora.values())} sets do jogo fora.")
    for item in revisar:
        log(f"  revisar: {item['monstro']} (tier {item['tier']}): {item['motivo']}")
    return relatorio
