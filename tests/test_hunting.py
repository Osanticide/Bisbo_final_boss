"""Monster Hunting — entrega MH1 (catálogo, regras, textos e serviço)."""

import asyncio
import json
import shutil
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from decimal import Decimal as D

import pytest

from bisbo.catalog import CatalogError
from bisbo.hunting import rules
from bisbo.hunting.catalog import HUNTING_DIR, load_hunting_catalog
from bisbo.hunting.models import Equipment, Hunter
from bisbo.hunting.service import HuntingError, HuntingService
from bisbo.texts import load_texts
from bisbo.ui import hunting_text as ht

CATALOG = load_hunting_catalog()
TEXTS = load_texts()


# --- catálogo ----------------------------------------------------------------------------------


def test_catalogo_do_projeto_e_valido():
    assert len(CATALOG.weapon_types) == 14
    assert list(CATALOG.weapon_types)[0] == "great_sword"
    for key in CATALOG.weapon_types:
        starter = CATALOG.starter_weapon(key)
        assert starter.is_starter and starter.max_rank == 1
    assert CATALOG.starter_armor().name == "Hope"
    assert len(CATALOG.monsters) == 32
    assert set(CATALOG.items) == {"potion", "mega_potion", "antidote", "deodorant", "wild_jerky"}


def test_cada_monstro_tem_3_materiais_por_rank():
    for monster in CATALOG.monsters.values():
        for game_rank, tier in (("baixo", monster.tier_low), ("alto", monster.tier_high)):
            levels = sorted(
                m.level for m in CATALOG.materials.values()
                if m.monster == monster.key and m.game_rank == game_rank
            )
            assert levels == ([1, 2, 3] if tier else []), (monster.key, game_rank)


def test_equipamento_segue_o_jogo():
    # Jin Dahaad no Rank Baixo não tem equipamento; Zoh Shia não tem armadura.
    assert not [w for w in CATALOG.weapons.values() if w.monster == "jin_dahaad" and w.game_rank == "baixo"]
    assert "jin_dahaad_baixo" not in CATALOG.armors
    assert not [a for a in CATALOG.armors.values() if a.monster == "zoh_shia"]
    # Toda arma de monstro tem 3 nomes e o tier do monstro naquele rank.
    for weapon in CATALOG.weapons.values():
        if weapon.is_starter:
            continue
        monster = CATALOG.monsters[weapon.monster]
        expected = monster.tier_low if weapon.game_rank == "baixo" else monster.tier_high
        assert weapon.tier == expected and len(weapon.names) == 3


def _copy_catalog(tmp_path):
    target = tmp_path / "mh"
    shutil.copytree(HUNTING_DIR, target)
    return target


def test_arquivo_faltando_vira_erro(tmp_path):
    folder = _copy_catalog(tmp_path)
    (folder / "itens.toml").unlink()
    with pytest.raises(CatalogError, match="itens.toml"):
        load_hunting_catalog(folder)


def test_monstro_inexistente_vira_erro(tmp_path):
    folder = _copy_catalog(tmp_path)
    path = folder / "materiais.toml"
    path.write_text(
        path.read_text(encoding="utf-8") + '\n[materiais.x]\nnome = "X"\nmonstro = "nao_existe"\n'
        'rank_jogo = "baixo"\nnivel = 1\ntier = 1\n',
        encoding="utf-8",
    )
    with pytest.raises(CatalogError, match="nao_existe"):
        load_hunting_catalog(folder)


# --- regras ------------------------------------------------------------------------------------


def test_curva_de_xp_do_cacador():
    assert rules.xp_required(1) == 108
    assert rules.xp_required(100) == rules.xp_required(150)
    progress = rules.apply_xp(1, 100, 120)  # 220 XP: sobe 1 (108) e sobra 112 no nível 2
    assert (progress.level, progress.xp, progress.levels_gained) == (2, 112, 1)
    with pytest.raises(ValueError):
        rules.apply_xp(1, 0, -1)


def test_dano_base_das_armas_segue_o_guia():
    assert rules.weapon_damage(1, 1) == 300
    assert rules.weapon_damage(2, 2) == 403
    assert rules.weapon_damage(5, 3) == 639
    assert rules.weapon_damage(rules.TEMPERED_TIER, 3) == 1015
    assert rules.weapon_damage(1, 1, starter=True) == 210  # 70% do tier 1 rank 1


def test_armadura_e_vida_seguem_o_guia():
    assert rules.armor_stats(1, 1) == rules.ArmorStats(500, 25)
    assert rules.armor_stats(10, 3).defense == 66
    starter = rules.armor_stats(1, 1, starter=True)
    assert (starter.hp, starter.defense) == (350, 18)
    assert rules.hunter_max_hp(starter.hp, 0) == 850  # 850 de vida total, como no Guia
    assert rules.hunter_max_hp(500, 15) == 1150  # Espada Grande: +15%
    assert round(rules.defense_reduction(25) * 100) == 20


def test_precos_seguem_o_guia():
    assert [rules.crafting_cost(1, r) for r in (1, 2, 3)] == [D(850), D(1530), D(2550)]
    assert [rules.crafting_cost(5, r) for r in (1, 2, 3)] == [D(1260), D(2260), D(3770)]
    assert [rules.crafting_cost(10, r) for r in (1, 2, 3)] == [D(1850), D(3340), D(5560)]
    assert [rules.crafting_cost(rules.TEMPERED_TIER, r) for r in (1, 2, 3)] == [D(2000), D(3600), D(5990)]
    assert [rules.material_price(1, n) for n in (1, 2, 3)] == [D(17), D(31), D(51)]


def test_regras_da_bolsa():
    assert rules.bag_add(3, 5, 4) == 4
    assert rules.bag_remove(3, 1) == 2
    assert rules.bag_remove(3, None) == 0
    assert rules.bag_loadout({"potion": 4, "antidote": 2}, {"potion": 1}) == {"potion": 1, "antidote": 0}


# --- textos ------------------------------------------------------------------------------------


def test_textos_auxiliares():
    assert ht.tier_text(TEXTS, rules.TEMPERED_TIER) == "Temperados"
    assert ht.tier_text(TEXTS, 3) == "tier 3"
    assert ht.join_list(TEXTS, ["fogo", "água", "gelo"]) == "fogo, água e gelo"
    assert ht.percent(15) == "+15%" and ht.percent(-10) == "-10%"
    assert ht.page_count(0) == 1 and ht.page_count(21) == 3


def test_descricoes_do_menu_cabem_no_discord():
    for weapon_type in CATALOG.weapon_types.values():
        assert len(ht.weapon_option_description(TEXTS, weapon_type)) <= 100
    assert "Hope Blade I" in ht.chosen_weapon(TEXTS, CATALOG, "great_sword")


# --- serviço com um banco de mentira ------------------------------------------------------------


class FakeRepository:
    def __init__(self):
        self.hunters: dict[int, dict] = {}
        self.equipment: dict[int, Equipment] = {}
        self.stocks: dict[int, dict[str, int]] = {}
        self.bags: dict[int, dict[str, int]] = {}
        self.regions: dict[int, dict[str, int]] = {}
        self.hunts_db: dict[int, dict] = {}
        self.known: dict[tuple, set] = {}
        self.stars: dict[int, list] = {}
        self.cooldowns: dict[int, object] = {}
        self.history: list[dict] = []
        self.counts: dict[tuple, tuple] = {}
        self.closes: dict[int, object] = {}
        self.compact: dict[int, bool] = {}
        self.bot_stock: list[dict] = []
        self.listings: dict[int, dict] = {}
        self.weapons_count: dict = {}
        self.price_moves: list[dict] = []
        self.factors: dict = {}
        self.price_hist: dict = {}
        self.price_runs: set = set()
        self._next_id = 1

    def _hunter(self, user_id):
        data = self.hunters.get(user_id)
        return Hunter(**data) if data else None

    @asynccontextmanager
    async def transaction(self):
        yield None

    async def get_hunter(self, user_id):
        return self._hunter(user_id)

    async def lock_hunter(self, connection, user_id):
        return self._hunter(user_id)

    async def create_hunter(self, connection, user_id, *, weapon_key, armor_key, region):
        if user_id in self.hunters:
            return False
        self.hunters[user_id] = {
            "user_id": user_id, "level": 1, "xp": 0, "weapon_id": None, "armor_id": None,
            "created_at": datetime.now(timezone.utc),
        }
        self.hunters[user_id]["weapon_id"] = await self.add_equipment(None, user_id, "weapon", weapon_key, 1)
        self.hunters[user_id]["armor_id"] = await self.add_equipment(None, user_id, "armor", armor_key, 1)
        self.regions[user_id] = {region: 1}
        return True

    async def delete_hunter(self, user_id):
        if user_id not in self.hunters:
            return False
        del self.hunters[user_id]
        self.equipment = {k: v for k, v in self.equipment.items() if v.user_id != user_id}
        return True

    async def set_progress(self, connection, user_id, *, level, xp):
        self.hunters[user_id].update(level=level, xp=xp)

    async def region_tiers(self, user_id):
        return dict(self.regions.get(user_id, {}))

    async def set_region_tier(self, user_id, region, tier, connection=None):
        self.regions.setdefault(user_id, {})[region] = tier

    async def add_equipment(self, connection, user_id, kind, item_key, rank):
        equipment_id = self._next_id
        self._next_id += 1
        self.equipment[equipment_id] = Equipment(
            equipment_id, user_id, kind, item_key, rank, datetime.now(timezone.utc)
        )
        return equipment_id

    async def get_equipment(self, user_id, equipment_id, connection=None):
        equipment = self.equipment.get(equipment_id)
        return equipment if equipment and equipment.user_id == user_id else None

    async def list_equipment(self, user_id):
        return [e for e in self.equipment.values() if e.user_id == user_id]

    async def delete_equipment(self, connection, user_id, equipment_id):
        self.equipment.pop(equipment_id, None)
        for column in ("weapon_id", "armor_id"):
            if self.hunters[user_id][column] == equipment_id:
                self.hunters[user_id][column] = None

    async def set_equipment_rank(self, connection, user_id, equipment_id, rank):
        old = self.equipment[equipment_id]
        self.equipment[equipment_id] = Equipment(old.id, old.user_id, old.kind, old.item_key, rank, old.obtained_at)

    async def add_bot_stock(self, connection, **row):
        self.bot_stock.append(row)

    def _stock_time(self, row):
        from datetime import datetime, timezone

        return row.get("created_at") or datetime.now(timezone.utc)

    async def purge_bot_stock(self, before):
        kept = [r for r in self.bot_stock if self._stock_time(r) >= before]
        removed, self.bot_stock[:] = len(self.bot_stock) - len(kept), kept
        return removed

    async def bot_stock_totals(self, since):
        groups = {}
        for r in self.bot_stock:
            if self._stock_time(r) >= since:
                key = (r["kind"], r["item_key"], r["rank"], r["unit_paid"])
                groups[key] = groups.get(key, 0) + r["quantity"]
        return [
            {"kind": k, "item_key": i, "rank": rk, "unit_paid": p, "quantity": q}
            for (k, i, rk, p), q in groups.items()
        ]

    async def take_bot_stock(self, connection, *, kind, item_key, rank, unit_paid, quantity, since):
        # Sem transação de verdade aqui: se não há o bastante, não mexe (o banco desfaria).
        rows = [r for r in self.bot_stock if (r["kind"], r["item_key"], r["rank"], r["unit_paid"]) == (kind, item_key, rank, unit_paid)]
        available = sum(r["quantity"] for r in rows if self._stock_time(r) >= since)
        if available < quantity:
            return available
        taken = 0
        for r in list(self.bot_stock):
            same = (r["kind"], r["item_key"], r["rank"], r["unit_paid"]) == (kind, item_key, rank, unit_paid)
            if taken >= quantity or not same or self._stock_time(r) < since:
                continue
            use = min(r["quantity"], quantity - taken)
            r["quantity"] -= use
            if r["quantity"] == 0:
                self.bot_stock.remove(r)
            taken += use
        return taken

    # oferta e demanda
    async def add_price_move(self, connection, **row):
        from datetime import datetime, timezone

        row.setdefault("created_at", getattr(self, "now", None) or datetime.now(timezone.utc))
        self.price_moves.append(row)

    async def price_factors(self):
        return dict(self.factors)

    async def price_moves_since(self, since):
        sums = {}
        for m in self.price_moves:
            if m["created_at"] >= since:
                key = (m["kind"], m["item_key"], m["rank"], m["side"], m["user_id"])
                sums[key] = sums.get(key, 0) + m["quantity"]
        return [
            {"kind": k, "item_key": i, "rank": r, "side": sd, "user_id": u, "quantity": q}
            for (k, i, r, sd, u), q in sums.items()
        ]

    async def price_run_done(self, day):
        return day in self.price_runs

    async def save_price_run(self, day, factors, purge_before):
        if day in self.price_runs:
            return
        self.price_runs.add(day)
        self.factors.update(factors)
        for key, factor in factors.items():
            self.price_hist[(*key, day)] = factor
        self.price_moves[:] = [m for m in self.price_moves if m["created_at"] >= purge_before]

    async def price_history(self, kind, item_key, rank, since):
        return sorted(
            ({"day": d, "factor": f} for (k, i, r, d), f in self.price_hist.items()
             if (k, i, r) == (kind, item_key, rank) and d >= since),
            key=lambda row: row["day"],
        )

    async def market_volume(self, kind, item_key, rank, since):
        from bisbo.rewards.rules import BRASILIA

        days = {}
        for m in self.price_moves:
            if (m["kind"], m["item_key"], m["rank"], m["source"]) == (kind, item_key, rank, "market") and m["created_at"] >= since:
                day = m["created_at"].astimezone(BRASILIA).date()
                days[day] = days.get(day, 0) + m["quantity"]
        return [{"day": d, "quantity": q} for d, q in sorted(days.items())]

    # mercado
    async def add_listing(self, connection, **row):
        row = dict(row, id=self._next_id, created_at=self._next_id)
        self._next_id += 1
        self.listings[row["id"]] = row
        return row["id"]

    async def count_listings(self, connection, seller_id, now):
        return sum(1 for r in self.listings.values() if r["seller_id"] == seller_id and r["expires_at"] > now)

    async def active_listings(self, now):
        return sorted((r for r in self.listings.values() if r["expires_at"] > now), key=lambda r: r["id"])

    async def seller_listings(self, seller_id, now):
        return [r for r in await self.active_listings(now) if r["seller_id"] == seller_id]

    async def lock_listings(self, connection, *, kind, item_key, rank, unit_price, exclude_seller, now):
        return [
            dict(r) for r in await self.active_listings(now)
            if (r["kind"], r["item_key"], r["rank"], r["unit_price"]) == (kind, item_key, rank, unit_price)
            and r["seller_id"] != exclude_seller
        ]

    async def lock_listing(self, connection, listing_id):
        row = self.listings.get(listing_id)
        return dict(row) if row else None

    async def set_listing_quantity(self, connection, listing_id, quantity):
        if quantity <= 0:
            self.listings.pop(listing_id, None)
        else:
            self.listings[listing_id]["quantity"] = quantity

    async def expired_listing_ids(self, now):
        return sorted(i for i, r in self.listings.items() if r["expires_at"] <= now)

    async def hunted_tiers(self, user_id):
        out = {}
        for (uid, _region, monster, tier), (wins, _losses) in self.counts.items():
            if uid == user_id and wins > 0:
                out.setdefault(monster, set()).add(tier)
        return out

    async def stock_quantity(self, connection, user_id, item_key):
        return self.stocks.get(user_id, {}).get(item_key, 0)

    async def set_stock(self, connection, user_id, item_key, quantity):
        stock = self.stocks.setdefault(user_id, {})
        if quantity <= 0:
            stock.pop(item_key, None)
        else:
            stock[item_key] = quantity

    async def equip(self, connection, user_id, equipment):
        column = "weapon_id" if equipment.kind == "weapon" else "armor_id"
        self.hunters[user_id][column] = equipment.id

    async def stock(self, user_id):
        return dict(self.stocks.get(user_id, {}))

    async def add_stock(self, connection, user_id, item_key, quantity):
        stock = self.stocks.setdefault(user_id, {})
        stock[item_key] = stock.get(item_key, 0) + quantity
        return stock[item_key]

    async def bag(self, user_id):
        return dict(self.bags.get(user_id, {}))

    async def bag_quantity(self, connection, user_id, item_key):
        return self.bags.get(user_id, {}).get(item_key, 0)

    async def set_bag(self, connection, user_id, item_key, quantity):
        bag = self.bags.setdefault(user_id, {})
        if quantity <= 0:
            bag.pop(item_key, None)
        else:
            bag[item_key] = quantity

    # --- caçadas (MH2c) ---

    async def save_hunt(self, user_id, state, *, paused, connection=None):
        old = self.hunts_db.get(user_id)
        paused_at = (old["paused_at"] if old and old["paused_at"] else datetime.now(timezone.utc)) if paused else None
        self.hunts_db[user_id] = {"state": json.loads(json.dumps(state)), "paused": paused, "paused_at": paused_at}

    async def delete_hunt(self, connection, user_id):
        self.hunts_db.pop(user_id, None)

    async def active_hunts(self):
        return [json.loads(json.dumps(h["state"])) for h in self.hunts_db.values()]

    async def expired_hunts(self, hours):
        limit = datetime.now(timezone.utc) - timedelta(hours=hours)
        return [u for u, h in self.hunts_db.items() if h["paused"] and h["paused_at"] < limit]

    async def knowledge(self, user_id, monster_key):
        return set(self.known.get((user_id, monster_key), set()))

    async def add_knowledge(self, connection, user_id, monster_key, element):
        self.known.setdefault((user_id, monster_key), set()).add(element)

    async def recent_stars(self, user_id):
        return list(self.stars.get(user_id, []))

    async def set_recent_stars(self, user_id, stars):
        self.stars[user_id] = list(stars)

    async def hunt_compact(self, user_id):
        return self.compact.get(user_id, False)

    async def set_hunt_compact(self, user_id, compact):
        self.compact[user_id] = compact

    async def cooldown_until(self, user_id):
        return self.cooldowns.get(user_id)

    async def set_cooldown(self, connection, user_id, until):
        self.cooldowns[user_id] = until

    async def add_history(self, connection, record):
        self.history.append(dict(record, id=len(self.history) + 1))
        wkey = (record["user_id"], record["weapon_type"])
        w, l = self.weapons_count.get(wkey, (0, 0))
        self.weapons_count[wkey] = (w + (record["result"] == "vitoria"), l + (record["result"] != "vitoria"))
        key = (record["user_id"], record["region"], record["monster_key"], record["tier"])
        wins, losses = self.counts.get(key, (0, 0))
        win = record["result"] == "vitoria"
        self.counts[key] = (wins + win, losses + (not win))

    async def hunt_totals(self, user_id):
        rows = [(k, v) for k, v in self.counts.items() if k[0] == user_id]
        hunts = sum(w + l for _, (w, l) in rows)
        wins = sum(w for _, (w, l) in rows)
        per = {}
        for k, (w, _l) in rows:
            per[k[2]] = per.get(k[2], 0) + w
        best = sorted(((-w, m) for m, w in per.items() if w > 0))
        return hunts, wins, (best[0][1] if best else ""), (-best[0][0] if best else 0)

    async def purge_history(self, keep):
        removed = 0
        for uid in {h["user_id"] for h in self.history}:
            mine = [h for h in self.history if h["user_id"] == uid]
            for old in mine[:-keep]:
                self.history.remove(old)
                removed += 1
        return removed

    async def recent_history(self, user_id, limit):
        return list(reversed([h for h in self.history if h["user_id"] == user_id]))[:limit]

    async def trial_records(self, user_id):
        return {t: dict(row) for (uid, t), row in getattr(self, "trials_db", {}).items() if uid == user_id}

    async def record_trial(self, connection, user_id, trial, grade, turns):
        db = self.__dict__.setdefault("trials_db", {})
        row = db.get((user_id, trial))
        if row is None:
            db[(user_id, trial)] = {"trial": trial, "completions": 1, "best_grade": grade, "best_turns": turns}
            return True
        row["completions"] += 1
        if (grade, -turns) > (row["best_grade"], -row["best_turns"]):
            row["best_grade"], row["best_turns"] = grade, turns
        return False

    async def tier_victories(self, user_id, region=None):
        rows = [
            {"region": r, "monster_key": m, "tier": t, "victories": w}
            for (uid, r, m, t), (w, _l) in self.counts.items()
            if uid == user_id and w > 0 and (region is None or r == region)
        ]
        return sorted(rows, key=lambda x: (x["region"], x["tier"], x["monster_key"]))

    async def victories_in(self, connection, user_id, region, monster_key, tier):
        return self.counts.get((user_id, region, monster_key, tier), (0, 0))[0]

    async def monster_counts(self, user_id):
        out = {}
        for (uid, region, monster, _tier), (w, l) in self.counts.items():
            if uid == user_id:
                a, b = out.get((region, monster), (0, 0))
                out[(region, monster)] = (a + w, b + l)
        rows = [{"region": r, "monster_key": m, "victories": w, "defeats": l} for (r, m), (w, l) in out.items()]
        return sorted(rows, key=lambda x: (-(x["victories"] + x["defeats"]), x["monster_key"]))

    async def weapon_counts(self, user_id):
        rows = [{"weapon_type": t, "victories": w, "defeats": l} for (u, t), (w, l) in self.weapons_count.items() if u == user_id]
        return sorted(rows, key=lambda x: (-(x["victories"] + x["defeats"]), x["weapon_type"]))

    async def schedule_thread_close(self, thread_id, close_at):
        self.closes[thread_id] = close_at

    async def due_thread_closes(self):
        now = datetime.now(timezone.utc)
        return [t for t, at in self.closes.items() if at <= now]

    async def remove_thread_close(self, thread_id):
        self.closes.pop(thread_id, None)


def run(coro):
    return asyncio.run(coro)


@pytest.fixture
def service():
    return HuntingService(CATALOG, FakeRepository())


def test_criar_ficha_da_o_equipamento_inicial(service):
    sheet = run(service.create(1, "great_sword"))
    assert sheet.weapon.name == "Hope Blade I" and sheet.weapon.damage == 210
    assert sheet.armor.name == "Hope" and (sheet.armor.hp, sheet.armor.defense) == (350, 18)
    assert sheet.max_hp == 978  # 850 × 1,15 (vida da Espada Grande)
    assert sheet.region_tiers == {"wilds": 1}
    with pytest.raises(HuntingError) as error:
        run(service.create(1, "bow"))
    assert error.value.key == "already_hunter"


def test_sem_ficha_nada_funciona(service):
    for call in (service.sheet(9), service.bag_lines(9), service.equipment_lines(9)):
        with pytest.raises(HuntingError) as error:
            run(call)
        assert error.value.key == "no_hunter"


def test_tipo_de_arma_invalido(service):
    with pytest.raises(HuntingError) as error:
        run(service.create(1, "lightsaber"))
    assert error.value.key == "unknown_weapon_type"


def test_equipar(service):
    run(service.create(1, "bow"))
    line = run(service.give_equipment(1, "weapon:chatacabra_baixo_sword_and_shield", 2))
    name = CATALOG.weapons["chatacabra_baixo_sword_and_shield"].names[1]
    assert line.name == name and line.monster == "Chatacabra"

    choices = run(service.equip_choices(1))
    assert [c.name for c in choices] == [name]
    result = run(service.equip(1, choices[0].equipment.id))
    assert result.line.equipped and result.line.rank == 2
    assert result.before.weapon.damage == 210 and result.after.weapon.damage == rules.weapon_damage(1, 2)

    message = ht.equip_message(TEXTS, result.line, result.before, result.after)
    assert "(Chatacabra)" in message and "Poder 210 → **360**" in message
    assert "Vida" in message  # o Arco tira 15% da vida; a Espada e Escudo, 5%

    sheet = run(service.sheet(1))
    assert sheet.weapon.name == name and sheet.weapon.damage == rules.weapon_damage(1, 2)

    with pytest.raises(HuntingError) as error:
        run(service.equip(1, choices[0].equipment.id))
    assert error.value.key == "already_equipped"
    with pytest.raises(HuntingError) as error:
        run(service.equip(1, 999))
    assert error.value.key == "unknown_equipment"


def test_nome_do_monstro_entre_parenteses(service):
    assert service.weapon_monster_label("rathalos") == "Rathalos"
    assert service.armor_monster_label("congalala", "Conga") == "Congalala"
    assert service.armor_monster_label("rathalos", "Rathalos α") == ""
    assert service.armor_monster_label("yian_kut_ku", "Kut-Ku") == "Yian Kut-Ku"
    assert ht.display_name(TEXTS, "Red Wing I", "Rathalos") == "**Red Wing I** (Rathalos)"
    assert ht.display_name(TEXTS, "Hope", "") == "**Hope**"
    assert ht.display_name(TEXTS, "X", "Y", "<:mh_y:1>") == "<:mh_y:1> **X** (Y)"
    assert ht.plain_name(TEXTS, "Red Wing I", "Rathalos") == "Red Wing I (Rathalos)"


def test_emoji_aparece_nas_telas(service):
    service.emojis.monsters = {("wilds", "chatacabra"): "<:mh_wilds_chatacabra:1>"}
    run(service.create(1, "lance"))
    line = run(service.give_equipment(1, "weapon:chatacabra_baixo_hammer", 1))
    assert line.emoji == "<:mh_wilds_chatacabra:1>"
    run(service.give_stock(1, "chatacabra_baixo_1", 2))
    entry = ht.stock_entries(TEXTS, run(service.stock_lines(1, materials=True)), materials=True)[0]
    assert entry.text.startswith("<:mh_wilds_chatacabra:1> **")
    option = ht.equip_option(TEXTS, line)
    assert option.emoji == "<:mh_wilds_chatacabra:1>" and "<:" not in option.label


def test_inventario_agrupa_e_ordena(service):
    run(service.create(1, "great_sword"))
    for _ in range(2):
        run(service.give_equipment(1, "weapon:chatacabra_baixo_hammer", 1))
    run(service.give_equipment(1, "weapon:rathalos_alto_great_sword", 3))
    run(service.give_equipment(1, "armor:chatacabra_baixo", 2))

    lines = run(service.equipment_lines(1))
    # Equipados primeiro (arma, armadura), depois armas do mais forte para o mais fraco, depois armaduras.
    assert [line.equipped for line in lines[:2]] == [True, True]
    rest = lines[2:]
    assert [line.is_weapon for line in rest] == [True, True, False]
    assert rest[0].damage > rest[1].damage and rest[1].count == 2

    entries = ht.equipment_entries(TEXTS, lines)
    assert entries[0].option is None and entries[0].text.endswith(" · equipado")
    assert "<:mh_hud_ui_check:1> equipado" in ht.equipment_entries(TEXTS, lines, _icons())[0].text
    assert " ×2 " in entries[3].text and "⚔️ 300" in entries[3].text
    assert "❤️" in entries[4].text and entries[4].option is not None


def test_armadura_de_monstro_mostra_resistencias(service):
    run(service.create(1, "lance"))
    run(service.give_equipment(1, "armor:chatacabra_baixo", 3))
    armor_id = run(service.equip_choices(1))[0].equipment.id
    run(service.equip(1, armor_id))
    sheet = run(service.sheet(1))
    assert (sheet.armor.hp, sheet.armor.defense) == (605, 30)
    parts = ht.sheet_parts(TEXTS, sheet, "Ana", own=True)
    assert "resiste a água" in parts.armor and "fraco a trovão" in parts.armor


def test_ficha_completa(service):
    run(service.create(1, "charge_blade"))
    run(service.set_level(1, 9))
    run(service.give_stock(1, "potion", 4))
    run(service.bag_add(1, "potion", 4))
    sheet = run(service.sheet(1))
    parts = ht.sheet_parts(TEXTS, sheet, "Todo Duro Torres", own=True)
    assert parts.header.startswith("## Todo Duro Torres")  # sem o 🏹
    assert "🏹" not in parts.header
    assert "Caçador nível **9**" in parts.header and "` / " not in parts.header and "XP" in parts.header
    assert "Promoção para o tier 2 liberada" in parts.header
    assert "**Poder 210**" in parts.weapon and "estilo Bloqueio" in parts.weapon
    assert "dano base" not in parts.weapon.casefold()
    assert "Ainda nenhuma caçada" in parts.history
    assert parts.bag == "Bolsa: 4 Potion"
    assert parts.hint == "-# Como a Charge Blade funciona: `/weapon guide`"

    # Ficha de outra pessoa: sem a bolsa.
    assert ht.sheet_parts(TEXTS, sheet, "Ana", own=False).bag == ""


def test_promocao_bloqueada_e_barra_de_xp():
    assert ht.xp_bar(0, 100) == "▱" * 10
    assert ht.xp_bar(160, 255) == "▰" * 6 + "▱" * 4
    assert ht.xp_bar(999, 100) == "▰" * 10


def test_todas_as_armas_tem_guia():
    from bisbo.texts.spec import WEAPON_GUIDE_KEYS

    assert set(WEAPON_GUIDE_KEYS) == set(CATALOG.weapon_types)
    for key, kind in CATALOG.weapon_types.items():
        for tab in ht.GUIDE_TABS:
            header, body = ht.guide_page(TEXTS, kind, tab)
            assert kind.name in header and kind.name_pt in header
            assert body.strip() and len(header) + len(body) < 3800


def test_endereco_da_imagem_do_emoji():
    from bisbo.hunting.emojis import emoji_image_url

    assert emoji_image_url("<:mh_rathalos:123456>") == "https://cdn.discordapp.com/emojis/123456.png"
    assert emoji_image_url("<a:mh_x:42>") == "https://cdn.discordapp.com/emojis/42.png"
    assert emoji_image_url("") is None and emoji_image_url("🐉") is None


def test_bolsa_respeita_o_limite(service):
    run(service.create(1, "hammer"))
    line = run(service.bag_add(1, "potion", 3))
    assert (line.wanted, line.limit, line.in_stock) == (3, 4, 0)
    assert run(service.bag_add(1, "potion", 5)).wanted == 4
    with pytest.raises(HuntingError) as error:
        run(service.bag_add(1, "potion", 1))
    assert error.value.key == "bag_full"

    run(service.give_stock(1, "potion", 2))
    lines = {l.key: l for l in run(service.bag_lines(1))}
    assert set(lines) == {"potion"}  # a bolsa mostra só o que está nela
    assert len(run(service.bag_lines(1, only_filled=False))) == 5
    assert lines["potion"].in_stock == 2
    assert "não cobre" in ht.bag_line(TEXTS, lines["potion"])

    assert run(service.bag_remove(1, "potion", 1)).wanted == 3
    assert run(service.bag_remove(1, "potion", None)).wanted == 0
    with pytest.raises(HuntingError) as error:
        run(service.bag_remove(1, "potion", None))
    assert error.value.key == "not_in_bag"


def test_material_nao_vai_para_a_bolsa(service):
    run(service.create(1, "hammer"))
    with pytest.raises(HuntingError) as error:
        run(service.bag_add(1, "chatacabra_baixo_1", 1))
    assert error.value.key == "unknown_item"


def test_comandos_de_teste(service):
    run(service.create(1, "gunlance"))
    name, total = run(service.give_stock(1, "chatacabra_baixo_1", 5))
    assert name == CATALOG.materials["chatacabra_baixo_1"].name and total == 5
    assert run(service.sheet(1)).material_count == 5

    materials = run(service.stock_lines(1, materials=True))
    assert [m.quantity for m in materials] == [5]
    text = ht.stock_entries(TEXTS, materials, materials=True)[0].text
    assert "Rank Baixo" in text and "material 1" in text

    run(service.set_level(1, 30))
    assert run(service.sheet(1)).hunter.level == 30

    with pytest.raises(HuntingError) as error:
        run(service.give_stock(2, "potion", 1))
    assert error.value.key == "member_no_hunter"

    run(service.reset(1))
    assert run(service.get_hunter(1)) is None


def test_rotulos_de_sugestao_cabem_no_discord(service):
    for choice in service.stock_choices():
        assert len(ht.stock_choice_label(TEXTS, choice)) <= 100
    for _value, name, monster, type_short, tier in service.equipment_catalog():
        assert len(ht.equipment_choice_label(TEXTS, name, monster, type_short, tier)) <= 100


def test_bolsa_pelo_painel(service):
    run(service.create(1, "bow"))
    assert ht.bag_body(TEXTS, run(service.bag_lines(1, only_filled=False))).startswith("A bolsa está vazia")
    assert run(service.bag_set(1, "potion", 99)).wanted == 4  # nunca passa do limite
    assert run(service.bag_set(1, "potion", -3)).wanted == 0
    run(service.bag_set(1, "antidote", 1))
    body = ht.bag_body(TEXTS, run(service.bag_lines(1, only_filled=False)))
    assert "Antidote" in body and "Potion" not in body


def test_comandos_de_remover(service):
    run(service.create(1, "hammer"))
    run(service.give_stock(1, "chatacabra_baixo_1", 5))
    assert run(service.take_stock(1, "chatacabra_baixo_1", 2))[1:] == (2, 3)
    assert run(service.take_stock(1, "chatacabra_baixo_1", None))[1:] == (3, 0)
    with pytest.raises(HuntingError) as error:
        run(service.take_stock(1, "chatacabra_baixo_1", 1))
    assert error.value.key == "not_in_stock"

    owned = run(service.owned_equipment(1))
    weapon = next(line for line in owned if line.is_weapon)
    removed = run(service.take_equipment(1, weapon.equipment.id))
    assert removed.name == weapon.name
    assert run(service.sheet(1)).weapon is None  # estava equipada: a ficha fica sem arma


# --- emojis --------------------------------------------------------------------------------------


def test_todos_os_icones_existem():
    import struct

    from bisbo.hunting.emojis import build_specs

    specs = build_specs({"wilds": list(CATALOG.monsters)}, list(CATALOG.weapon_types))
    families = {}
    for spec in specs:
        families[spec.family] = families.get(spec.family, 0) + 1
        assert spec.path.exists(), spec.path
        data = spec.path.read_bytes()
        assert data[:8] == b"\x89PNG\r\n\x1a\n" and len(data) < 256 * 1024
        assert struct.unpack(">II", data[16:24]) == (128, 128)  # largura e altura do PNG
        assert len(spec.name) <= 32
    assert families == {"monster": len(CATALOG.monsters), "weapon": 14, "hud": 83}
    assert len({spec.name for spec in specs}) == len(specs)  # nomes únicos


def test_sincroniza_emojis(tmp_path):
    from bisbo.hunting.emojis import build_specs, old_emoji_name, sync_emojis

    (tmp_path / "wilds" / "monster_icons").mkdir(parents=True)
    (tmp_path / "wilds" / "monster_icons" / "rathalos.png").write_bytes(b"png")
    (tmp_path / "weapon_icons").mkdir()
    (tmp_path / "weapon_icons" / "bow.png").write_bytes(b"png")
    (tmp_path / "hud_icons").mkdir()
    (tmp_path / "hud_icons" / "phial.png").write_bytes(b"png")

    class Emoji:
        def __init__(self, name, emoji_id, client=None):
            self.name, self.id, self.client = name, emoji_id, client

        def __str__(self):
            return f"<:{self.name}:{self.id}>"

        async def delete(self):
            self.client.deleted.append(self.name)

    class Client:
        created, deleted = [], []

        async def fetch_application_emojis(self):
            return [Emoji("mh_wilds_chatacabra", 1, self), Emoji("mh_rathalos", 9, self)]

        async def create_application_emoji(self, *, name, image):
            self.created.append(name)
            return Emoji(name, 2, self)

    client = Client()
    specs = build_specs({"wilds": ["chatacabra", "rathalos", "gypceros"]}, ["bow", "hammer"], tmp_path)
    result = run(sync_emojis(client, specs, old_names=[old_emoji_name(k) for k in ("chatacabra", "rathalos")]))
    assert result.monster("chatacabra", "wilds") == "<:mh_wilds_chatacabra:1>"
    assert result.monster("rathalos", "wilds") == "<:mh_wilds_rathalos:2>"
    assert result.monster("rathalos", "rise") == ""  # outra região, outro emoji
    assert result.weapon("bow") == "<:mh_wpn_bow:2>" and result.weapon("hammer") == ""
    assert result.icon("phial") == "<:mh_hud_phial:2>" and result.icon("crit", "*") == "*"
    assert client.created == ["mh_wilds_rathalos", "mh_wpn_bow", "mh_hud_phial"]
    assert client.deleted == ["mh_rathalos"]  # o formato antigo sai
    assert set(result.hashes) == {"mh_wilds_rathalos", "mh_wpn_bow", "mh_hud_phial"}


def test_emoji_de_png_trocado_e_recriado(tmp_path):
    from bisbo.hunting.emojis import build_specs, file_hash, sync_emojis

    (tmp_path / "weapon_icons").mkdir()
    for name in ("bow", "lance", "gunlance"):
        (tmp_path / "weapon_icons" / f"{name}.png").write_bytes(f"novo {name}".encode())

    class Emoji:
        def __init__(self, name, client):
            self.name, self.client = name, client

        def __str__(self):
            return f"<:{self.name}:1>"

        async def delete(self):
            self.client.deleted.append(self.name)

    class Client:
        def __init__(self):
            self.created, self.deleted = [], []

        async def fetch_application_emojis(self):
            return [Emoji(f"mh_wpn_{n}", self) for n in ("bow", "lance", "gunlance")]

        async def create_application_emoji(self, *, name, image):
            self.created.append(name)
            return Emoji(name, self)

    specs = build_specs({}, ["bow", "lance", "gunlance"], tmp_path)
    known = {"mh_wpn_bow": file_hash(b"novo bow"), "mh_wpn_lance": "hash velho"}
    client = Client()
    result = run(sync_emojis(client, specs, known=known))
    # bow: mesmo PNG, fica; lance: PNG mudou, recria; gunlance: sem hash, mas está na lista de forçados
    assert client.deleted == ["mh_wpn_lance", "mh_wpn_gunlance"]
    assert client.created == ["mh_wpn_lance", "mh_wpn_gunlance"]
    assert result.hashes["mh_wpn_lance"] == file_hash(b"novo lance")

    # Na próxima vez, com os hashes guardados, nada muda.
    client = Client()
    run(sync_emojis(client, specs, known=result.hashes))
    assert client.deleted == [] and client.created == []


def test_canal_de_cacada_no_env(monkeypatch, tmp_path):
    from bisbo.config import load_config

    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("DISCORD_TOKEN", "t")
    monkeypatch.setenv("DISCORD_GUILD_ID", "1")
    monkeypatch.setenv("DATABASE_URL", "postgresql://u:p@h/db")
    monkeypatch.setenv("HUNT_CHANNEL_ID", "1582530501216968764")
    assert load_config().hunt_channel_id == 1582530501216968764
    monkeypatch.setenv("HUNT_CHANNEL_ID", "")
    assert load_config().hunt_channel_id is None


# --- MH3a: emojis nas telas fora da caçada ---------------------------------------------------------


def _icons():
    """Emojis de mentira para todas as famílias (nome curto, para ler nos testes)."""

    from bisbo.hunting.emojis import EmojiSet, build_specs

    es = EmojiSet()
    for spec in build_specs({"wilds": list(CATALOG.monsters)}, list(CATALOG.weapon_types)):
        tag = f"<:{spec.name}:1>"
        if spec.family == "monster":
            es.monsters[spec.key] = tag
        elif spec.family == "weapon":
            es.weapons[spec.key] = tag
        else:
            es.hud[spec.key] = tag
    return es


def test_barra_de_xp_em_segmentos_azuis():
    from bisbo.ui import icons as ic

    es = _icons()
    full, half, empty = "<:mh_hud_xp_blue:1>", "<:mh_hud_xp_blue_half:1>", "<:mh_hud_hp_empty:1>"
    assert ic.xp_bar(es, 120, 255) == full * 4 + half + empty * 5  # 47%: quatro e meio
    assert ic.xp_bar(es, 0, 255) == empty * 10
    assert ic.xp_bar(es, 999, 255) == full * 10
    assert ic.xp_bar(ic.NO_ICONS, 120, 255) == ""
    assert ht.xp_bar_display(ic.NO_ICONS, 120, 255) == "`▰▰▰▰▱▱▱▱▱▱`"


def test_ficha_com_emojis(service):
    es = _icons()
    service.emojis = es
    run(service.create(1, "charge_blade"))
    run(service.give_equipment(1, "armor:chatacabra_baixo", 1))
    run(service.equip(1, run(service.equip_choices(1))[0].equipment.id))
    run(service.give_stock(1, "potion", 3))
    run(service.bag_add(1, "potion", 3))
    parts = ht.sheet_parts(TEXTS, run(service.sheet(1)), "Ana", own=True, icons=es)
    assert "<:mh_hud_hp_empty:1>" * 10 + " 0 / " in parts.header and "`" not in parts.header
    assert "<:mh_wpn_charge_blade:1> Charge Blade · inicial" in parts.weapon
    assert "<:mh_hud_stat_power:1> **Poder 210**" in parts.weapon
    assert "<:mh_wilds_chatacabra:1> **" in parts.armor
    assert "<:mh_hud_stat_hp:1> **" in parts.armor and "<:mh_hud_stat_def:1> **" in parts.armor
    assert "resiste a <:mh_hud_el_water:1> água" in parts.armor
    assert parts.stats.startswith("<:mh_hud_stat_hp:1> Vida total")
    assert parts.bag == "<:mh_hud_act_item:1> Bolsa: <:mh_hud_item_potion:1> 3"
    assert parts.hint.startswith("-# <:mh_hud_ui_book:1> Como a")

    # Sem os emojis, a reserva do [icons] e a barra de texto.
    plain = ht.sheet_parts(TEXTS, run(service.sheet(1)), "Ana", own=True)
    assert "⚔️ **Poder 210**" in plain.weapon and "❤️ **" in plain.armor and "`▱" in plain.header


def test_inventario_com_emojis(service):
    es = _icons()
    service.emojis = es
    run(service.create(1, "lance"))
    run(service.give_equipment(1, "weapon:quematrice_baixo_long_sword", 1))
    run(service.give_stock(1, "chatacabra_baixo_1", 9))
    run(service.give_stock(1, "chatacabra_baixo_3", 1))
    run(service.give_stock(1, "potion", 6))

    lines = run(service.equipment_lines(1))
    entries = ht.equipment_entries(TEXTS, lines, es)
    sword = next(e for e, l in zip(entries, lines) if l.type_key == "long_sword")
    assert sword.text.startswith("<:mh_wpn_long_sword:1><:mh_wilds_quematrice:1> **")
    assert "Long Sword" not in sword.text  # o tipo vira ícone
    assert "· tier 1 · rank 1 · <:mh_hud_stat_power:1> 300 · <:mh_hud_el_fire:1> fogo" in sword.text
    assert sword.option.emoji == "<:mh_wpn_long_sword:1>" and "<:" not in sword.option.description
    hope = next(e for e, l in zip(entries, lines) if l.starter and l.is_weapon)
    assert hope.text.startswith("<:mh_wpn_lance:1> **") and "· inicial ·" in hope.text

    materials = ht.stock_entries(TEXTS, run(service.stock_lines(1, materials=True)), materials=True, icons=es)
    assert materials[0].text.startswith("<:mh_wilds_chatacabra:1><:mh_hud_mat_1:1> **")
    assert materials[0].text.endswith("×9 · Rank Baixo")
    assert "<:mh_hud_mat_3:1>" in materials[1].text
    assert "mat_2" in ht.materials_legend(TEXTS, es) and ht.materials_legend(TEXTS, ht.NO_ICONS) == ""

    items = ht.stock_entries(TEXTS, run(service.stock_lines(1, materials=False)), materials=False, icons=es)
    assert items[0].text == "<:mh_hud_item_potion:1> **Potion** ×6"


def test_bolsa_com_marcadores(service):
    es = _icons()
    run(service.create(1, "bow"))
    run(service.give_stock(1, "potion", 6))
    run(service.bag_set(1, "potion", 3))
    body = ht.bag_body(TEXTS, run(service.bag_lines(1, only_filled=False)), es)
    amber, empty = "<:mh_hud_gauge_amber:1>", "<:mh_hud_gauge_empty:1>"
    assert body == f"<:mh_hud_item_potion:1> **Potion** {amber * 3}{empty} 3/4 · estoque 6"
    assert ht.bag_body(TEXTS, run(service.bag_lines(1, only_filled=False))) == "**Potion** 3/4 · estoque 6"


def test_equipar_mostra_os_icones(service):
    es = _icons()
    run(service.create(1, "bow"))
    run(service.give_equipment(1, "weapon:chatacabra_baixo_sword_and_shield", 2))
    result = run(service.equip(1, run(service.equip_choices(1))[0].equipment.id))
    message = ht.equip_message(TEXTS, result.line, result.before, result.after, es)
    assert "<:mh_hud_stat_power:1> Poder 210 → **360**" in message


def test_guia_e_criacao_com_o_icone_da_arma():
    es = _icons()
    header, _ = ht.guide_page(TEXTS, CATALOG.weapon_types["hammer"], "overview", es)
    assert header.startswith("## <:mh_wpn_hammer:1> Hammer")
    _, body = ht.guide_page(TEXTS, CATALOG.weapon_types["hammer"], "overview", es)
    assert "✅" not in body and "❌" not in body and "<:mh_hud_ui_check:1>" in body
    _, plain = ht.guide_page(TEXTS, CATALOG.weapon_types["hammer"], "overview")
    assert "✅" not in plain and "• " in plain
    assert ht.chosen_weapon(TEXTS, CATALOG, "hammer", es).strip().startswith("<:mh_wpn_hammer:1> **")
