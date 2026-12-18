"""Textos da tela da caçada: cabeçalho, vida, recursos da arma e o resumo dos turnos."""

from __future__ import annotations

from bisbo.hunting.catalog import HuntingCatalog
from bisbo.hunting.engine.model import Event
from bisbo.hunting.engine.weapons import SHELLING
from bisbo.hunting.hunts import HuntSession
from bisbo.texts import Texts
from bisbo.ui import hunting_text as ht

BAR_SIZE = 10


def hp_bar(hp: int, max_hp: int) -> str:
    filled = 0 if max_hp <= 0 else max(0, min(BAR_SIZE, round(hp * BAR_SIZE / max_hp)))
    if hp > 0 and filled == 0:
        filled = 1
    return "▰" * filled + "▱" * (BAR_SIZE - filled)


def move_name(texts: Texts, weapon_type: str, key: str) -> str:
    return texts.get(f"hunt.moves.{weapon_type}.{key}")


def _hp(texts: Texts, hp: int, max_hp: int) -> str:
    return texts.get("hunt.screen.hp", barra=hp_bar(hp, max_hp), vida=ht.thousands(hp), maxima=ht.thousands(max_hp))


def header(texts: Texts, catalog: HuntingCatalog, s: HuntSession, mention: str) -> str:
    m = s.combat.monster
    return "\n".join([
        texts.get(
            "hunt.screen.header",
            mapa=catalog.maps[s.map_key].name,
            regiao=ht.region_text(texts, s.region),
            tier=ht.tier_text(texts, s.tier),
            mencao=mention,
        ),
        texts.get("hunt.screen.title", monstro=m.name),
        texts.get("hunt.screen.subtitle", estrelas="★" * m.stars, nivel=m.level),
    ])


def monster_block(texts: Texts, s: HuntSession) -> str:
    m = s.combat.monster
    states = []
    if m.fury:
        states.append(texts.get("hunt.screen.fury"))
    if m.tired:
        states.append(texts.get("hunt.screen.tired"))
    if m.status.name:
        states.append(texts.get("hunt.screen.status", status=m.status.name))
    conc = len(m.concussion_next) or len(m.concussion)
    if conc:
        states.append(texts.get("hunt.screen.concussion", n=conc))
    weak = [e for e in (*m.weak_strong, *m.weak) if e in s.known_weak]
    if weak:
        states.append(texts.get("hunt.screen.weak", lista=ht.join_list(texts, weak)))
    lines = [_hp(texts, m.hp, m.max_hp)]
    if states:
        lines.append("-# " + " · ".join(states))
    return "\n".join(lines)


def resources(texts: Texts, s: HuntSession) -> list[str]:
    h = s.combat.hunter
    r = h.res
    t = h.weapon_type
    g = lambda key, **f: texts.get(f"hunt.resources.{key}", **f)  # noqa: E731
    out: list[str] = []
    if t in ("great_sword", "hammer"):
        out.append(g("carga", n=r["carga"]))
    elif t == "long_sword":
        out.append(g("medidor_espiritual", n=r["medidor"], nivel=r["nivel"]))
    elif t == "dual_blades":
        if r["demonio"]:
            out.append(g("demonio", turnos=r["turnos_demonio"]))
        out.append(g("arquidemonio", n=r["arquidemonio"]))
    elif t == "hunting_horn":
        notes = "".join(g(f"nota_{n}") for n in r["notas"])
        out.append(g("partitura", notas=notes) if notes else g("partitura_vazia"))
    elif t == "lance":
        out.append(g("guarda", n=r["guarda"]))
    elif t == "gunlance":
        out.append(g("cartuchos", n=r["cartuchos"], maximo=SHELLING[r["disparo"]][0], tipo=g(f"disparo_{r['disparo']}")))
    elif t == "switch_axe":
        out.append(g("espada") if r["espada"] else g("machado"))
        out.append(g("medidor_troca", n=r["medidor"]))
        out.append(g("amplificada", turnos=r["amplificada"]) if r["amplificada"] else g("amplificacao", n=r["amplificacao"]))
    elif t == "charge_blade":
        out.append(g("machado") if r["machado"] else g("espada_escudo"))
        dots = "●" * r["frascos"] + "○" * (5 - r["frascos"])
        out.append(g("frascos", bolinhas=dots))
        if r["duplos"]:
            out.append(g("duplos", n=r["duplos"]))
        if r.get("troca_livre"):
            out.append(g("troca_livre"))
    elif t == "insect_glaive":
        active = [g("extrato", cor=g(k), turnos=v) for k, v in r["extratos"].items() if v]
        out.append(g("extratos", lista=", ".join(active)) if active else g("extratos_vazio"))
        if r["duplo"]:
            out.append(g("golpe_duplo"))
    elif t == "light_bowgun":
        out.append(g("pente_leve", n=r["pente"]))
    elif t == "heavy_bowgun":
        out.append(g("pente_pesada", n=r["pente"], mira=r["mira"]))
    elif t == "bow":
        out.append(g("carga", n=r["carga"]))
        if r["disparos_revestidos"] > 0:
            out.append(g("revestimento", nome=texts.get(f"hunt.coatings.{r['revestimento']}"), n=r["disparos_revestidos"]))
        if r["critico_esquiva"]:
            out.append(g("critico_esquiva"))
    return out


def hunter_block(texts: Texts, catalog: HuntingCatalog, s: HuntSession, name: str, weapon_name: str) -> str:
    h = s.combat.hunter
    wtype = catalog.weapon_types[h.weapon_type]
    small = resources(texts, s)
    if h.status.name:
        small.append(texts.get("hunt.screen.status", status=h.status.name))
    for buff, turns in h.buffs.items():
        small.append(texts.get("hunt.screen.buff", nome=texts.get(f"hunt.buffs.{buff}"), turnos=turns))
    if h.bag:
        items = [texts.get("hunt.screen.bag_item", quantidade=q, nome=catalog.items[k].name) for k, q in h.bag.items()]
        small.append(texts.get("hunt.screen.bag", itens=", ".join(items)))
    else:
        small.append(texts.get("hunt.screen.bag_empty"))
    lines = [
        texts.get("hunt.screen.hunter", nome=name, arma=weapon_name, tipo=wtype.name),
        _hp(texts, h.hp, h.max_hp),
        "-# " + " · ".join(small),
    ]
    return "\n".join(lines)


# --- resumo dos turnos -------------------------------------------------------------------------


def turn_lines(texts: Texts, catalog: HuntingCatalog, s: HuntSession, events: list[Event]) -> list[str]:
    """Transforma os eventos de um turno em frases: primeiro o caçador, depois o monstro."""

    m = s.combat.monster
    h = s.combat.hunter
    kit = catalog.monsters[m.key].moves
    g = lambda key, **f: texts.get(f"hunt.log.{key}", **f)  # noqa: E731
    hunter: list[str] = []
    monster: list[str] = []
    other: list[str] = []
    monster_move = ""
    hunter_move = ""
    monster_effect_seen = False

    for e in events:
        d = e.data
        k = e.kind
        if k == "monster_move":
            monster_move = d["move"]
            monster_effect_seen = False
            continue
        if k == "hunter_move":
            hunter_move = move_name(texts, h.weapon_type, d["move"])
            continue
        if k == "hit" and e.who == "hunter":
            extra = ""
            if d.get("crits") == 1:
                extra += g("crit")
            elif d.get("crits", 0) > 1:
                extra += g("crits", n=d["crits"])
            if d.get("blocked"):
                extra += g("blocked")
            if d.get("weak"):
                extra += g("weakness")
            hits = g("hits", n=d["hits"]) if d["hits"] > 1 else ""
            hunter.append(g("hunter_hit", golpe=hunter_move, acertos=hits, dano=ht.thousands(d["damage"]), extra=extra))
        elif k == "miss" and e.who == "hunter":
            hunter.append(g("hunter_miss", golpe=hunter_move))
        elif k == "dodge" and e.who == "monster":
            hunter.append(g("monster_dodged", monstro=m.name, golpe=hunter_move))
        elif k == "hit" and e.who == "monster":
            extra = g("blocked") if d.get("blocked") else ""
            monster.append(g("monster_hit", monstro=m.name, golpe=monster_move, dano=ht.thousands(d["damage"]), extra=extra))
            monster_effect_seen = True
        elif k == "miss" and e.who == "monster":
            monster.append(g("monster_miss", monstro=m.name, golpe=monster_move))
            monster_effect_seen = True
        elif k == "dodge" and e.who == "hunter":
            monster.append(g("hunter_dodged", golpe=monster_move))
            monster_effect_seen = True
        elif k == "iai":
            hunter.append(g("iai"))
        elif k == "dodge_fail":
            monster.append(g("dodge_fail"))
        elif k == "block_fail":
            monster.append(g("block_fail"))
        elif k == "monster_defend":
            monster.append(g("monster_defend", monstro=m.name))
        elif k == "effect":
            if not monster_effect_seen:
                monster.append(g("monster_effect_only", monstro=m.name, golpe=monster_move))
                monster_effect_seen = True
            monster.append(g("concussion") if d["effect"] == "concussao" else g("lose_action"))
        elif k == "status":
            if e.who == "monster":
                monster.append(g("status_on_hunter", status=d["status"]))
            else:
                hunter.append(g("status_on_monster", monstro=m.name, status=d["status"]))
        elif k == "status_end":
            other.append(g("status_end_hunter", status=d["status"]) if e.who == "hunter"
                         else g("status_end_monster", monstro=m.name, status=d["status"]))
        elif k == "poison":
            other.append(g("poison_hunter", dano=d["damage"]) if e.who == "hunter"
                         else g("poison_monster", monstro=m.name, dano=d["damage"]))
        elif k == "blast":
            other.append(g("blast_hunter", dano=d["damage"]) if e.who == "hunter"
                         else g("blast_monster", monstro=m.name, dano=d["damage"]))
        elif k == "cure":
            hunter.append(g("cure", status=d["status"]))
        elif k == "item":
            name = catalog.items[d["item"]].name if d["item"] in catalog.items else d["item"]
            hunter.append(g("item_heal", item=name, cura=d["heal"]) if "heal" in d else g("item", item=name))
        elif k == "cannot_act":
            if e.who == "hunter":
                hunter.append(g(f"cannot_{d['reason']}"))
            else:
                monster.append(g("monster_cannot", monstro=m.name))
        elif k == "wake":
            other.append(g("wake_hunter") if e.who == "hunter" else g("wake_monster", monstro=m.name))
        elif k == "knockout":
            hunter.append(g("knockout", monstro=m.name))
        elif k == "last_stand":
            other.append(g("last_stand"))
        elif k == "tired":
            other.append(g("tired", monstro=m.name))
        elif k == "fury":
            other.append(g("fury", monstro=m.name))
        elif k == "reload":
            hunter.append(g("reload"))
        elif k == "exausto":
            other.append(g("exausto"))
        elif k == "heal":
            hunter.append(g("heal", cura=d["amount"]))
        elif k == "melody":
            melody = g(f"melodia_{d['melody']}")
            hunter.append(g("melody_bis" if d.get("bis") else "melody", melodia=melody))
        elif k in ("amplified", "forced_axe", "free_switch", "perfect_block"):
            hunter.append(g(k))
        elif k == "extract":
            if d["color"] == "verde":
                hunter.append(g("extract_green", cura=d.get("heal", 0)))
            else:
                hunter.append(g("extract", cor=texts.get(f"hunt.resources.{d['color']}")))
    del kit
    return hunter + monster + other


def log_block(texts: Texts, catalog: HuntingCatalog, s: HuntSession) -> str:
    lines = [texts.get("hunt.screen.log_title")]
    if not s.log:
        lines.append(texts.get("hunt.screen.log_empty"))
    for entry in reversed(s.log):
        lines.append(texts.get("hunt.screen.log_turn", turno=entry.turn))
        lines.extend(turn_lines(texts, catalog, s, entry.events))
    return "\n".join(lines)


def end_text(texts: Texts, s: HuntSession, kind: str) -> str:
    m = s.combat.monster
    return texts.get(f"hunt.end.{kind}", monstro=m.name, turnos=s.combat.turn)


SUMMARY_TITLES = {"vitoria": "victory", "derrota": "defeat", "desistencia": "gave_up", "expirada": "expired"}


def summary_blocks(
    texts: Texts, catalog: HuntingCatalog, s: HuntSession, outcome, close_at: int
) -> list[str]:
    """Os blocos do resumo do fim da caçada (cada um vira um TextDisplay, com separador entre eles)."""

    t = texts.get
    m = s.combat.monster
    blocks = [
        "\n".join([
            t(f"hunt.summary.title_{SUMMARY_TITLES[outcome.result]}"),
            t(
                "hunt.summary.subtitle",
                monstro=m.name,
                estrelas="★" * m.stars,
                nivel=m.level,
                turnos=t("hunt.summary.turn_one" if outcome.turns == 1 else "hunt.summary.turn_many", n=outcome.turns),
            ),
        ])
    ]
    if outcome.victory:
        drops = sorted(outcome.drops.items(), key=lambda kv: (catalog.materials[kv[0]].level, kv[0]))
        lines = [t("hunt.summary.drops_title")]
        lines += [
            t("hunt.summary.drop", nome=catalog.materials[key].name, quantidade=qty, nivel=catalog.materials[key].level)
            for key, qty in drops
        ] or [t("hunt.summary.no_drops")]
        blocks.append("\n".join(lines))
        xp = [
            t("hunt.summary.hunter_xp", xp=ht.thousands(outcome.hunter_xp)),
            t(
                "hunt.summary.hunter_bar",
                barra=ht.xp_bar(outcome.xp, outcome.xp_needed),
                nivel=outcome.level,
                atual=ht.thousands(outcome.xp),
                proximo=ht.thousands(outcome.xp_needed),
            ),
        ]
        if outcome.levels_gained:
            xp.append(t("hunt.summary.level_up", nivel=outcome.level))
        xp.append(t("hunt.summary.social_xp", xp=ht.thousands(outcome.social_xp)))
        blocks.append("\n".join(xp))
    foot = []
    if outcome.items_used:
        items = ", ".join(
            t("hunt.summary.item", nome=catalog.items[key].name, quantidade=qty)
            for key, qty in sorted(outcome.items_used.items())
            if key in catalog.items
        )
        foot.append(t("hunt.summary.items_used", itens=items))
    if outcome.cooldown_until is not None:
        foot.append(t("hunt.summary.cooldown", quando=f"<t:{int(outcome.cooldown_until.timestamp())}:R>"))
    foot.append(t("hunt.summary.closing", quando=f"<t:{close_at}:R>"))
    blocks.append("\n".join(foot))
    return blocks
