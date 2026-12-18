"""Textos da tela da caçada: cabeçalho, vida, recursos da arma e o resumo dos turnos."""

from __future__ import annotations

from bisbo.hunting import rules
from bisbo.hunting.catalog import HuntingCatalog
from bisbo.hunting.emojis import EmojiSet
from bisbo.hunting.engine.model import Event
from bisbo.hunting.engine.weapons import SHELLING
from bisbo.hunting.hunts import HuntSession
from bisbo.texts import Texts
from bisbo.ui import hunting_text as ht
from bisbo.ui import icons as ic
from bisbo.ui.icons import ELEMENT_ICONS, ITEM_ICONS, NO_ICONS, STATUS_ICONS  # noqa: F401 (usados abaixo e nos testes)

BAR_SIZE = 10
LOW_HP = 0.30  # abaixo disso a barra do caçador fica âmbar

COATING_ICONS = {"veneno": "st_poison", "paralisia": "st_paralysis", "sono": "st_sleep", "explosão": "st_blast"}
NOTE_ICONS = {"branca": "note_white", "vermelha": "note_red", "azul": "note_blue"}
EXTRACT_ICONS = {"vermelho": "gauge_red", "branco": "gauge_white", "laranja": "gauge_orange", "verde": "gauge_blue"}
BLADE_LEVELS = ("gauge_empty", "gauge_white", "gauge_yellow", "gauge_red")  # lâmina da Long Sword, nível 0 a 3


def hp_bar(hp: int, max_hp: int) -> str:
    filled = 0 if max_hp <= 0 else max(0, min(BAR_SIZE, round(hp * BAR_SIZE / max_hp)))
    if hp > 0 and filled == 0:
        filled = 1
    return "▰" * filled + "▱" * (BAR_SIZE - filled)


def hp_segments(hp: int, max_hp: int) -> tuple[int, int, int]:
    """Barra de emojis: (cheios, meio, vazios), somando 10. Vida acima de zero mostra pelo menos meio."""

    tenths = 0.0 if max_hp <= 0 else max(0.0, min(BAR_SIZE, hp * BAR_SIZE / max_hp))
    full = int(tenths)
    half = 1 if full < BAR_SIZE and (tenths - full >= 0.5 or (hp > 0 and full == 0)) else 0
    return full, half, BAR_SIZE - full - half


def _tag(icons: EmojiSet, name: str, text: str, fallback: str = "") -> str:
    """Texto com o ícone do HUD na frente (ou o emoji comum de reserva, ou nada)."""

    icon = icons.icon(name, fallback)
    return f"{icon} {text}" if icon else text


def pips(icons: EmojiSet, n: int, total: int, color: str, fallback: str) -> str:
    """Marcadores de um medidor (n cheios de total). Sem os emojis, volta ao texto ("2/3")."""

    full, empty = icons.icon(f"gauge_{color}"), icons.icon("gauge_empty")
    if not (full and empty):
        return fallback
    n = max(0, min(n, total))
    return full * n + empty * (total - n)


def move_name(texts: Texts, weapon_type: str, key: str) -> str:
    return texts.get(f"hunt.moves.{weapon_type}.{key}")


def _hp(texts: Texts, hp: int, max_hp: int, icons: EmojiSet = NO_ICONS, side: str = "hunter") -> str:
    vida, maxima = ht.thousands(hp), ht.thousands(max_hp)
    color = "red" if side == "monster" else ("amber" if max_hp and hp / max_hp < LOW_HP else "green")
    cheio, meio, vazio = icons.icon(f"hp_{color}"), icons.icon(f"hp_{color}_half"), icons.icon("hp_empty")
    if not (cheio and meio and vazio):
        return texts.get("hunt.screen.hp", barra=hp_bar(hp, max_hp), vida=vida, maxima=maxima)
    full, half, empty = hp_segments(hp, max_hp)
    return texts.get("hunt.screen.hp_icons", barra=cheio * full + meio * half + vazio * empty, vida=vida, maxima=maxima)


def header_lines(texts: Texts, catalog: HuntingCatalog, s: HuntSession, mention: str, icons: EmojiSet = NO_ICONS) -> str:
    m = s.combat.monster
    emoji = icons.monster(m.key, s.region)
    trial = [texts.get("hunt.trial.fight", n=s.trial.number, luta=s.trial.stage + 1)] if s.trial else []
    return "\n".join([
        *trial,
        texts.get(
            "hunt.screen.header",
            mapa=catalog.maps[s.map_key].name,
            regiao=ht.region_text(texts, s.region),
            tier=ht.tier_text(texts, s.tier),
            mencao=mention,
        ),
        texts.get("hunt.screen.title", icone=f"{emoji} " if emoji else "", monstro=m.name),
        texts.get("hunt.screen.subtitle", estrelas="★" * m.stars, nivel=m.level),
    ])


header = header_lines  # nome antigo


def status_text(texts: Texts, icons: EmojiSet, name: str) -> str:
    return _tag(icons, STATUS_ICONS.get(name, ""), texts.get("hunt.screen.status", status=name))


def element_text(icons: EmojiSet, name: str) -> str:
    return _tag(icons, ELEMENT_ICONS.get(name, ""), name)


def monster_block(texts: Texts, s: HuntSession, icons: EmojiSet = NO_ICONS) -> str:
    m = s.combat.monster
    states = []
    if m.fury:
        states.append(_tag(icons, "fury", texts.get("hunt.screen.fury"), "😡"))
    if m.tired:
        states.append(_tag(icons, "tired", texts.get("hunt.screen.tired"), "😮‍💨"))
    if m.status.name:
        states.append(status_text(texts, icons, m.status.name))
    conc = len(m.concussion_next) or len(m.concussion)
    if conc:
        states.append(_tag(icons, "concussion", texts.get("hunt.screen.concussion", n=conc)))
    weak = [e for e in (*m.weak_strong, *m.weak) if e in s.known_weak]
    if weak:
        states.append(texts.get("hunt.screen.weak", lista=ht.join_list(texts, [element_text(icons, e) for e in weak])))
    lines = [_hp(texts, m.hp, m.max_hp, icons, "monster")]
    if states:
        lines.append("-# " + " · ".join(states))
    return "\n".join(lines)


def resources(texts: Texts, s: HuntSession, icons: EmojiSet = NO_ICONS) -> list[str]:
    h = s.combat.hunter
    r = h.res
    t = h.weapon_type
    g = lambda key, **f: texts.get(f"hunt.resources.{key}", **f)  # noqa: E731
    lbl = lambda key: g(f"lbl_{key}")  # noqa: E731
    has = bool(icons.icon("gauge_empty"))  # a tela tem os emojis do HUD?

    def gauge(key: str, n: int, total: int, color: str, fallback: str) -> str:
        return f"{lbl(key)} {pips(icons, n, total, color, '')}" if has else fallback

    out: list[str] = []
    if t in ("great_sword", "hammer"):
        out.append(gauge("carga", r["carga"], 3, "amber", g("carga", n=r["carga"])))
    elif t == "long_sword":
        if has:
            out.append(f"{gauge('medidor', r['medidor'], 3, 'white', '')} · {lbl('lamina')} {icons.icon(BLADE_LEVELS[min(r['nivel'], 3)])}")
        else:
            out.append(g("medidor_espiritual", n=r["medidor"], nivel=r["nivel"]))
    elif t == "dual_blades":
        if r["demonio"]:
            out.append(_tag(icons, "demon", g("demonio", turnos=r["turnos_demonio"])))
        out.append(gauge("arquidemonio", r["arquidemonio"], 5, "purple", g("arquidemonio", n=r["arquidemonio"])))
    elif t == "hunting_horn":
        notes = "".join(icons.icon(NOTE_ICONS.get(n, ""), g(f"nota_{n}")) for n in r["notas"])
        out.append(g("partitura", notas=notes) if notes else g("partitura_vazia"))
    elif t == "lance":
        out.append(gauge("guarda", r["guarda"], 3, "blue", g("guarda", n=r["guarda"])))
    elif t == "gunlance":
        total, tipo = SHELLING[r["disparo"]][0], g(f"disparo_{r['disparo']}")
        full, empty = icons.icon("shell"), icons.icon("shell_empty")
        if full and empty:
            out.append(f"{lbl('cartuchos')} {full * r['cartuchos']}{empty * (total - r['cartuchos'])} ({tipo})")
        else:
            out.append(g("cartuchos", n=r["cartuchos"], maximo=total, tipo=tipo))
    elif t == "switch_axe":
        out.append(_tag(icons, "act_attack", g("espada")) if r["espada"] else _tag(icons, "mode_axe", g("machado")))
        out.append(gauge("medidor", r["medidor"], 5, "blue", g("medidor_troca", n=r["medidor"])))
        if r["amplificada"]:
            out.append(_tag(icons, "phial_double", g("amplificada", turnos=r["amplificada"])))
        else:
            out.append(gauge("amplificacao", r["amplificacao"], 3, "orange", g("amplificacao", n=r["amplificacao"])))
    elif t == "charge_blade":
        out.append(_tag(icons, "mode_axe", g("machado")) if r["machado"] else _tag(icons, "mode_sword_shield", g("espada_escudo")))
        normal, double, empty = icons.icon("phial"), icons.icon("phial_double"), icons.icon("phial_empty")
        f, d = r["frascos"], min(r["duplos"], r["frascos"])
        if normal and double and empty:
            out.append(double * d + normal * (f - d) + empty * (5 - f))
        else:
            out.append(g("frascos", bolinhas="●" * f + "○" * (5 - f)))
            if d:
                out.append(g("duplos", n=d))
        if r.get("troca_livre"):
            out.append(g("troca_livre"))
    elif t == "insect_glaive":
        active = [
            f"{icons.icon(EXTRACT_ICONS[k])}{v}" if has else g("extrato", cor=g(k), turnos=v)
            for k, v in r["extratos"].items() if v
        ]
        joined = (" ".join(active) if has else ", ".join(active))
        out.append(g("extratos", lista=joined) if active else g("extratos_vazio"))
        if r["duplo"]:
            out.append(g("golpe_duplo"))
    elif t in ("light_bowgun", "heavy_bowgun"):
        total = 4 if t == "light_bowgun" else 3
        full, empty = icons.icon("shell"), icons.icon("shell_empty")
        if full and empty:
            text = f"{lbl('pente')} {full * r['pente']}{empty * (total - r['pente'])}"
            if t == "heavy_bowgun":
                text += f" · {gauge('mira', r['mira'], 2, 'yellow', '')}"
            out.append(text)
        elif t == "light_bowgun":
            out.append(g("pente_leve", n=r["pente"]))
        else:
            out.append(g("pente_pesada", n=r["pente"], mira=r["mira"]))
    elif t == "bow":
        out.append(gauge("carga", r["carga"], 3, "amber", g("carga", n=r["carga"])))
        if r["disparos_revestidos"] > 0:
            name = texts.get(f"hunt.coatings.{r['revestimento']}")
            out.append(_tag(icons, COATING_ICONS.get(r["revestimento"], ""), g("revestimento", nome=name, n=r["disparos_revestidos"])))
        if r["critico_esquiva"]:
            out.append(_tag(icons, "crit", g("critico_esquiva")))
    return out


def bag_text(texts: Texts, catalog: HuntingCatalog, s: HuntSession, icons: EmojiSet = NO_ICONS, *, compact: bool = False) -> str:
    h = s.combat.hunter
    if not h.bag:
        return texts.get("hunt.screen.bag_empty")
    parts = []
    for k, q in h.bag.items():
        icon = icons.icon(ITEM_ICONS.get(k, ""))
        parts.append(f"{icon} {q}" if icon else texts.get("hunt.screen.bag_item", quantidade=q, nome=catalog.items[k].name))
    sep = " " if all(icons.icon(ITEM_ICONS.get(k, "")) for k in h.bag) else ", "
    return texts.get("hunt.screen.bag_compact" if compact else "hunt.screen.bag", itens=sep.join(parts))


def hunter_block(
    texts: Texts,
    catalog: HuntingCatalog,
    s: HuntSession,
    name: str,
    weapon_name: str,
    icons: EmojiSet = NO_ICONS,
    *,
    compact: bool = False,
) -> str:
    h = s.combat.hunter
    wtype = catalog.weapon_types[h.weapon_type]
    small = resources(texts, s, icons)
    if h.status.name:
        small.append(status_text(texts, icons, h.status.name))
    for buff, turns in h.buffs.items():
        small.append(_tag(icons, "buff_up", texts.get("hunt.screen.buff", nome=texts.get(f"hunt.buffs.{buff}"), turnos=turns)))
    weapon_emoji = icons.weapon(h.weapon_type)
    title = texts.get("hunt.screen.hunter", nome=name, arma=weapon_name, tipo=wtype.name)
    lines = [f"{weapon_emoji} {title}" if weapon_emoji else title, _hp(texts, h.hp, h.max_hp, icons, "hunter")]
    bag = bag_text(texts, catalog, s, icons, compact=compact)
    if compact:
        lines.append("-# " + " · ".join([*small, bag]))
    else:
        lines.append("-# " + " · ".join(small) if small else "")
        lines.append("-# " + bag)
    return "\n".join(line for line in lines if line)


# --- resumo dos turnos -------------------------------------------------------------------------


def turn_lines(
    texts: Texts,
    catalog: HuntingCatalog,
    s: HuntSession,
    events: list[Event],
    icons: EmojiSet = NO_ICONS,
    *,
    compact: bool = False,
) -> list[str]:
    """Transforma os eventos de um turno em frases: primeiro o caçador, depois o monstro.

    Com os emojis, as frases do caçador começam com o ícone da arma e as do monstro com
    o do monstro. No modo compacto, os golpes viram frases curtas.
    """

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
            if d.get("crits") and icons.icon("crit"):
                extra += " " + icons.icon("crit")
            if d.get("blocked"):
                extra += g("blocked")
            if d.get("weak"):
                extra += g("weakness")
            hits = g("hits", n=d["hits"]) if d["hits"] > 1 else ""
            key = "compact_hunter_hit" if compact else "hunter_hit"
            hunter.append(g(key, golpe=hunter_move, acertos=hits, dano=ht.thousands(d["damage"]), extra=extra))
        elif k == "miss" and e.who == "hunter":
            hunter.append(g("hunter_miss", golpe=hunter_move))
        elif k == "dodge" and e.who == "monster":
            hunter.append(g("monster_dodged", monstro=m.name, golpe=hunter_move))
        elif k == "hit" and e.who == "monster":
            extra = g("blocked") if d.get("blocked") else ""
            if compact:
                monster.append(g("compact_monster_hit", golpe=monster_move, dano=ht.thousands(d["damage"]), extra=extra))
            else:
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
    weapon_emoji = icons.weapon(h.weapon_type)
    monster_emoji = icons.monster(m.key, s.region)
    if weapon_emoji:
        hunter = [f"{weapon_emoji} {line}" for line in hunter]
    if monster_emoji:
        monster = [f"{monster_emoji} {line}" for line in monster]
    return hunter + monster + other


def log_block(
    texts: Texts, catalog: HuntingCatalog, s: HuntSession, icons: EmojiSet = NO_ICONS, *, compact: bool = False
) -> str:
    """Os últimos turnos (3 na tela inteira; só o último, resumido, no modo compacto)."""

    lines = [] if compact else [texts.get("hunt.screen.log_title")]
    if not s.log:
        lines.append(texts.get("hunt.screen.log_empty"))
    entries = list(reversed(s.log))[:1] if compact else list(reversed(s.log))
    for entry in entries:
        lines.append(texts.get("hunt.screen.log_turn", turno=entry.turn))
        lines.extend(turn_lines(texts, catalog, s, entry.events, icons, compact=compact))
    return "\n".join(lines)


def end_text(texts: Texts, s: HuntSession, kind: str) -> str:
    m = s.combat.monster
    return texts.get(f"hunt.end.{kind}", monstro=m.name, turnos=s.combat.turn)


SUMMARY_TITLES = {"vitoria": "victory", "derrota": "defeat", "desistencia": "gave_up", "expirada": "expired"}


def summary_drop(texts: Texts, catalog: HuntingCatalog, region: str, key: str, qty: int, icons: EmojiSet) -> str:
    material = catalog.materials[key]
    mark = ic.material_icon(icons, material.level)
    emoji = icons.monster(material.monster, region)
    if mark and emoji:
        return texts.get("hunt.summary.drop_icons", icones=emoji + mark, nome=material.name, quantidade=qty)
    return texts.get("hunt.summary.drop", nome=material.name, quantidade=qty, nivel=material.level)


def summary_item(texts: Texts, catalog: HuntingCatalog, key: str, qty: int, icons: EmojiSet) -> str:
    icon = ic.item_icon(icons, key)
    if icon:
        return texts.get("hunt.summary.item_icon", icone=icon, quantidade=qty)
    return texts.get("hunt.summary.item", nome=catalog.items[key].name, quantidade=qty)


def summary_blocks(
    texts: Texts, catalog: HuntingCatalog, s: HuntSession, outcome, close_at: int, icons: EmojiSet = NO_ICONS
) -> list[str]:
    """Os blocos do resumo do fim da caçada (cada um vira um TextDisplay, com separador entre eles)."""

    t = texts.get
    m = s.combat.monster
    blocks = [
        "\n".join([
            t(f"hunt.summary.title_{SUMMARY_TITLES[outcome.result]}"),
            t(
                "hunt.summary.subtitle",
                monstro=ic.with_icon(icons.monster(m.key, s.region), m.name),
                estrelas="★" * m.stars,
                nivel=m.level,
                turnos=t("hunt.summary.turn_one" if outcome.turns == 1 else "hunt.summary.turn_many", n=outcome.turns),
            ),
        ])
    ]
    if getattr(outcome, "promoted_to", 0):
        blocks[0] += "\n" + t(
            "hunt.promotion.won", icone=ht.icon_prefix(icons.icon(ic.UPGRADE)), tier=ht.tier_text(texts, outcome.promoted_to)
        )
    elif getattr(outcome, "refund", 0):
        blocks[0] += "\n" + t(
            "hunt.promotion.lost", icone=ht.icon_prefix(icons.icon(ic.SELL)), devolvido=f"{ht.thousands(outcome.refund)} CP"
        )
    trial = getattr(outcome, "trial", None)
    if trial is not None and trial.grade is not None:
        blocks[0] += "\n" + t(
            "hunt.trial.fight_grade", icone=ht.icon_prefix(icons.icon(ic.badge(rules.TRIALS[trial.number].badge))),
            n=trial.number, luta=trial.stage + 1, nota=ic.grade_stars(icons, trial.grade),
        )
    elif trial is not None and trial.state == "perdida":
        blocks[0] += "\n" + t("hunt.trial.lost", n=trial.number, luta=trial.stage + 1)
    if getattr(outcome, "investigation_unlocked", False):
        blocks[0] += "\n" + t(
            "hunt.investigation.unlocked_now",
            icone=ht.icon_prefix(icons.icon(ic.INVESTIGATION)),
            monstro=s.combat.monster.name,
            tier=ht.tier_text(texts, s.tier),
        )
    if outcome.victory:
        drops = sorted(outcome.drops.items(), key=lambda kv: (catalog.materials[kv[0]].level, kv[0]))
        lines = [t("hunt.summary.drops_title")]
        lines += [summary_drop(texts, catalog, s.region, key, qty, icons) for key, qty in drops] or [
            t("hunt.summary.no_drops")
        ]
        blocks.append("\n".join(lines))
        xp = [
            t("hunt.summary.hunter_xp", xp=ht.thousands(outcome.hunter_xp)),
            t(
                "hunt.summary.hunter_bar",
                barra=ht.xp_bar_display(icons, outcome.xp, outcome.xp_needed),
                nivel=outcome.level,
                atual=ht.thousands(outcome.xp),
                proximo=ht.thousands(outcome.xp_needed),
            ),
        ]
        if outcome.levels_gained:
            xp.append(t("hunt.summary.level_up", nivel=outcome.level, icone=ht.icon_prefix(icons.icon(ic.UPGRADE))))
        bonus_profile = trial.bonus_profile_xp if trial is not None else 0
        xp.append(t("hunt.summary.social_xp", xp=ht.thousands(outcome.social_xp - bonus_profile)))
        blocks.append("\n".join(xp))
    if trial is not None and trial.state == "completa":
        blocks.append(trial_complete_block(texts, catalog, s, trial, icons))
    foot = []
    if outcome.items_used:
        used = [(key, qty) for key, qty in sorted(outcome.items_used.items()) if key in catalog.items]
        sep = " · " if all(ic.item_icon(icons, key) for key, _ in used) else ", "
        items = sep.join(summary_item(texts, catalog, key, qty, icons) for key, qty in used)
        foot.append(t("hunt.summary.items_used", itens=items))
    if outcome.cooldown_until is not None:
        foot.append(t("hunt.summary.cooldown", quando=f"<t:{int(outcome.cooldown_until.timestamp())}:R>"))
    if close_at:  # no intervalo da trial a thread não fecha
        foot.append(t("hunt.summary.closing", quando=f"<t:{close_at}:R>"))
    if foot:
        blocks.append("\n".join(foot))
    return blocks


def trial_complete_block(texts: Texts, catalog: HuntingCatalog, s: HuntSession, trial, icons: EmojiSet = NO_ICONS) -> str:
    """O bloco da Hunter Trial completada: nota, notas por luta, recompensas e a insígnia."""

    t = texts.get
    spec = rules.TRIALS[trial.number]
    badge = icons.icon(ic.badge(spec.badge))
    lines = [
        t("hunt.trial.complete_title", icone=ht.icon_prefix(badge), n=trial.number),
        t("hunt.trial.complete_grade", nota=ic.grade_stars(icons, trial.final_grade), turnos=trial.turns_total),
    ]
    for i, (key, grade) in enumerate(zip(spec.monsters, trial.grades, strict=False)):
        lines.append(t("hunt.trial.complete_fight", luta=i + 1, monstro=catalog.monsters[key].name,
                       nota=ic.grade_stars(icons, grade)))
    if trial.record:
        lines.append(t("hunt.trial.record"))
    if trial.first:
        lines.append(t("hunt.trial.badge", insignia=badge or f"Trial {trial.number}"))
    lines.append(t("hunt.trial.rewards_title"))
    if trial.cp:
        lines.append(t("hunt.trial.reward_cp", cp=f"{ht.thousands(trial.cp)} CP"))
    if trial.bonus_hunter_xp:
        lines.append(t("hunt.trial.reward_hunter_xp", xp=ht.thousands(trial.bonus_hunter_xp)))
    if trial.bonus_profile_xp:
        lines.append(t("hunt.trial.reward_profile_xp", xp=ht.thousands(trial.bonus_profile_xp)))
    if trial.bonus_drops:
        lines.append(t("hunt.trial.reward_drops"))
        drops = sorted(trial.bonus_drops.items(), key=lambda kv: (catalog.materials[kv[0]].level, kv[0]))
        lines += [summary_drop(texts, catalog, s.region, key, qty, icons) for key, qty in drops]
    return "\n".join(lines)
