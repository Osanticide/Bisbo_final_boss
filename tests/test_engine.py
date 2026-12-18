"""Motor de turnos do Monster Hunting (MH2a)."""

from __future__ import annotations

import json
import random

import pytest

from bisbo.hunting import rules
from bisbo.hunting.catalog import load_hunting_catalog
from bisbo.hunting.engine import Combat, EngineError, Loadout, choices, new_combat, resolve_turn
from bisbo.hunting.engine import core
from bisbo.hunting.engine.model import Status
from bisbo.hunting.engine.weapons import WEAPONS

CATALOG = load_hunting_catalog()


def loadout(weapon="charge_blade", tier=1, rank=2, bag=None, attribute=""):
    return Loadout(weapon, tier, rank, False, attribute, tier, 2, False, (), (), bag or {"potion": 4})


def combat(weapon="charge_blade", monster="chatacabra", tier=1, stars=1, **kw):
    return new_combat(CATALOG, loadout(weapon, tier, **kw), monster, tier, rules.TIER_MIN_LEVEL[tier], stars)


class Fixed(random.Random):
    """Sorteio controlado: devolve os valores da fila, depois 0,5."""

    def __init__(self, values):
        super().__init__(1)
        self.values = list(values)

    def random(self):
        return self.values.pop(0) if self.values else 0.5


def test_catalogo_tem_kits_e_mapas():
    for m in CATALOG.monsters.values():
        assert m.moves, m.key
        assert m.maps and all(x in CATALOG.maps for x in m.maps), m.key
        assert any(mv.kind in ("fisico", "elemental") for mv in m.moves)
    assert CATALOG.monsters["rathalos"].resists == ("fogo",)
    assert set(WEAPONS) == set(CATALOG.weapon_types)


def test_estado_vira_json_e_volta():
    c = combat()
    resolve_turn(c, CATALOG, "ataque:corte_rapido", random.Random(3))
    data = json.loads(json.dumps(c.to_dict()))
    assert Combat.from_dict(data).to_dict() == c.to_dict()


def test_dano_de_referencia_do_monstro():
    # Tier 5 não tem vantagem escondida: 100% tira 9,5% da vida da armadura rank 2, após a defesa.
    armor = rules.armor_stats(5, 2)
    hp = rules.BASE_HUNTER_HP + armor.hp
    after_defense = core.monster_damage_unit(5, 0) * (1 - float(rules.defense_reduction(armor.defense)))
    assert after_defense == pytest.approx(0.095 * hp)
    # Tier 1: vantagem Forte, 15% menos dano.
    a1 = rules.armor_stats(1, 2)
    plain = 0.095 * (rules.BASE_HUNTER_HP + a1.hp) / (1 - float(rules.defense_reduction(a1.defense)))
    assert core.monster_damage_unit(1, 0) == pytest.approx(plain * 0.85)
    assert core.monster_damage_unit(1, 10) == pytest.approx(plain * 0.85 * 1.10)


def test_vantagem_escondida_e_leitura():
    assert not combat(tier=1).monster.reads
    assert combat(monster="nerscylla", tier=3, stars=2).monster.reads
    assert combat(monster="nerscylla", tier=3, stars=2).monster.read_weight == 0.15


def test_vida_do_monstro_sobe_com_o_nivel():
    base = core.monster_hp(1, "Comum", 0)
    assert base == 4000
    assert core.monster_hp(1, "Comum", 4) == round(4000 * 1.06)
    assert core.monster_hp(5, "Forte", 0) == round(4000 * 1.48 * 1.12)


def test_alvo_do_kit_ajusta_os_golpes():
    c = combat(monster="rey_dau", tier=3)
    avg = core.kit_average(CATALOG.monsters["rey_dau"].moves)
    assert c.monster.move_scale == pytest.approx(120 / avg)


def test_item_cura_antes_do_golpe():
    c = combat()
    c.hunter.hp = 100
    # monstro ataca (0,1 < 60%), escolhe golpe, acerta; a poção entra antes
    r = resolve_turn(c, CATALOG, "item:potion", Fixed([0.1]))
    kinds = [e.kind for e in r.events]
    assert kinds.index("item") < kinds.index("monster_move")
    assert c.hunter.bag["potion"] == 3


def test_empate_o_cacador_perde():
    c = combat()
    c.hunter.last_stand_used = True
    c.hunter.hp = 1
    c.monster.hp = 1
    c.monster.damage_unit = 10_000
    c.hunter.base_damage = 10_000
    resolve_turn(c, CATALOG, "ataque:corte_elemental", Fixed([0.0] * 60))
    assert c.hunter.hp == 0 and c.monster.hp <= 0
    assert c.result == "derrota"


def test_paralisia_tira_o_proximo_turno():
    c = combat()
    c.hunter.status = Status("paralisia", 1, fresh=True)
    # fim do turno: o status novo não conta ainda
    core._end_status(c.hunter, [], "hunter", random.Random(1))
    assert c.hunter.status.name == "paralisia"
    assert core.can_act(c) == "paralisia"
    r = resolve_turn(c, CATALOG, "ataque:corte_rapido", random.Random(2))
    assert r.events[0].kind == "cannot_act"
    assert c.hunter.status.name == ""
    assert c.hunter.immunity.get("paralisia", 0) == core.IMMUNITY


def test_mesmo_status_nao_renova_e_chance_cai():
    c = combat()
    events = []
    assert core._apply_status(c.hunter, "veneno", events, "monster")
    assert not core._apply_status(c.hunter, "veneno", events, "monster")
    assert core._status_chance(c.hunter, "veneno", 0.5) == pytest.approx(0.35)


def test_chance_de_status_do_especial_divide_entre_acertos():
    assert core._per_hit_chance(0.5, 1) == pytest.approx(0.5)
    p3 = core._per_hit_chance(0.5, 3)
    assert 1 - (1 - p3) ** 3 == pytest.approx(0.5)
    assert round(p3, 2) == 0.21


def test_golpe_indisponivel_e_recusado():
    c = combat(weapon="long_sword")
    with pytest.raises(EngineError):
        resolve_turn(c, CATALOG, "ataque:giro_espiritual", random.Random(1))
    c = combat(weapon="charge_blade")
    c.hunter.res["machado"] = True
    with pytest.raises(EngineError):
        resolve_turn(c, CATALOG, "bloqueio", random.Random(1))


def test_fraqueza_do_monstro():
    c = combat(monster="chatacabra")
    assert core._element_multiplier_on_monster(c.monster, "trovão") == pytest.approx(1.30)
    assert core._element_multiplier_on_monster(c.monster, "dragão") == pytest.approx(0.50)
    assert core._element_multiplier_on_monster(c.monster, "fogo") == 1.0


def test_furia_e_cansaco():
    c = combat()
    c.monster.hp = int(c.monster.max_hp * 0.4) + 1
    rng = random.Random(4)
    seen = set()
    for _ in range(40):
        if c.result:
            break
        r = resolve_turn(c, CATALOG, "esquiva", rng)
        seen |= {e.kind for e in r.events}
        c.hunter.hp = c.hunter.max_hp
    assert "tired" in seen


@pytest.mark.parametrize("weapon", sorted(WEAPONS))
def test_todas_as_armas_lutam_ate_o_fim(weapon):
    rng = random.Random(hash(weapon) & 0xFFFF)
    for monster in ("chatacabra", "rathalos", "gravios", "nerscylla"):
        tier = CATALOG.monsters[monster].tier_low or CATALOG.monsters[monster].tier_high
        attribute = "veneno" if weapon in ("dual_blades", "bow", "light_bowgun") else "fogo"
        c = new_combat(CATALOG, loadout(weapon, tier, attribute=attribute, bag={"potion": 4, "antidote": 2}),
                       monster, tier, rules.TIER_MIN_LEVEL[tier], 3)
        while not c.result and c.turn < 120:
            ok = [x.key for x in choices(c) if x.available]
            resolve_turn(c, CATALOG, rng.choice(ok), rng)
            json.dumps(c.to_dict())
        assert c.result in ("vitoria", "derrota") or c.turn >= 120


def test_detalhes_das_armas_do_mhdb():
    lines = [w for w in CATALOG.weapons.values() if w.type_key == "gunlance" and not w.is_starter]
    assert {w.shelling for w in lines} == {"normal", "longo", "amplo"}
    assert all(w.phial in ("poder", "elemento") for w in CATALOG.weapons.values() if w.type_key == "switch_axe")
    assert all(w.phial in ("impacto", "elemento") for w in CATALOG.weapons.values() if w.type_key == "charge_blade")
    bow = next(w for w in CATALOG.weapons.values() if w.type_key == "bow" and len(w.coatings) >= 3)
    c = new_combat(CATALOG, Loadout("bow", bow.tier, 1, False, bow.attribute, bow.tier, 2, False, (), (), {}, bow.extra),
                   "chatacabra", 1, 1, 1)
    keys = {x.key for x in choices(c)}
    assert {f"ataque:revestir_{r}" for r in bow.coatings} <= keys
    gl = next(w for w in lines if w.shelling == "amplo")
    c = new_combat(CATALOG, Loadout("gunlance", 1, 1, False, "", 1, 2, False, (), (), {}, gl.extra), "chatacabra", 1, 1, 1)
    assert c.hunter.res["cartuchos"] == 2


def test_especial_sem_atributo_e_mais_forte():
    hits = []
    for attribute in ("", "veneno"):
        c = combat(weapon="hammer", attribute=attribute)
        c.monster.hp = 10**9
        c.monster.max_hp = 10**9
        r = resolve_turn(c, CATALOG, "ataque:especial", Fixed([0.99] + [0.0] * 40 + [0.99] * 20))
        hits.append(next(e.data["damage"] for e in r.events if e.kind == "hit" and e.who == "hunter"))
    assert hits[0] == pytest.approx(hits[1] * 1.15, rel=0.02)


def test_por_um_fio_salva_uma_vez():
    c = combat()
    c.hunter.hp = 1
    c.monster.hp = c.monster.max_hp // 5  # monstro com 20% de vida: 40% de chance
    c.monster.damage_unit = 10_000
    r = resolve_turn(c, CATALOG, "esquiva", Fixed([0.0, 0.0, 0.99] + [0.0] * 20))
    assert c.hunter.hp == 1 and c.result == ""
    assert "last_stand" in [e.kind for e in r.events]
    assert c.hunter.buffs["adrenalina"] == 2
    r = resolve_turn(c, CATALOG, "esquiva", Fixed([0.0, 0.0, 0.99] + [0.0] * 20))
    assert c.result == "derrota"


def test_por_um_fio_depende_do_merito():
    from bisbo.hunting.engine.core import last_stand_chance

    c = combat()
    m = c.monster
    assert last_stand_chance(m) == 0  # monstro inteiro: ninguém é salvo
    m.hp = m.max_hp * 0.2
    assert last_stand_chance(m) == pytest.approx(0.40)
    m.hp = m.max_hp * 0.7
    assert last_stand_chance(m) == pytest.approx(0.15)
    # monstro inteiro: o golpe que mata, mata
    c.monster.hp = c.monster.max_hp
    c.hunter.hp = 1
    c.monster.damage_unit = 10_000
    resolve_turn(c, CATALOG, "esquiva", Fixed([0.0, 0.0, 0.99] + [0.0] * 20))
    assert c.result == "derrota"


def test_laminas_duplas_batem_mais_com_pouca_vida():
    from bisbo.hunting.engine.weapons import weapon_for

    c = combat(weapon="dual_blades")
    w = weapon_for("dual_blades")
    full = w.damage_bonus(c.hunter)
    c.hunter.hp = int(c.hunter.max_hp * 0.29)
    assert w.damage_bonus(c.hunter) == pytest.approx(full + 0.15)


def test_especial_das_laminas_nao_enche_o_proprio_arquidemonio():
    c = combat(weapon="dual_blades")
    c.hunter.res["demonio"] = True
    c.hunter.res["arquidemonio"] = 5
    c.monster.hp = c.monster.max_hp = 10**9
    resolve_turn(c, CATALOG, "ataque:especial", Fixed([0.0] * 80))
    assert c.hunter.res["arquidemonio"] == 0
