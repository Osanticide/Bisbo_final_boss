"""Forja do /camp com bancos falsos em memória."""

import asyncio
from decimal import Decimal as D

import pytest

from bisbo.economy.models import EntryKind
from bisbo.hunting import rules
from bisbo.hunting.camp import CampService
from bisbo.hunting.service import HuntingError, HuntingService
from tests.test_economy_service import FakeRepository as FakeEconomy
from tests.test_hunting import CATALOG, FakeRepository

BOT = 999


def run(coro):
    return asyncio.run(coro)


@pytest.fixture
def setup():
    repo, economy = FakeRepository(), FakeEconomy()
    hunting = HuntingService(CATALOG, repo)
    camp = CampService(hunting, repo, economy, bot_user_id=BOT)
    run(hunting.create(1, "charge_blade"))
    return camp, hunting, repo, economy


def test_receitas_e_custos():
    assert rules.forge_recipe("weapon", 1, upgrade=False) == {1: 7}
    assert rules.forge_recipe("weapon", 3, upgrade=False) == {3: 6, 2: 4}
    assert rules.forge_recipe("armor", 2, upgrade=True) == {2: 9}
    assert [rules.forge_cost(1, r, upgrade=False) for r in (1, 2, 3)] == [850, 1530, 2550]
    assert [rules.forge_cost(1, r, upgrade=True) for r in (2, 3)] == [1150, 1910]  # de 10 em 10
    # O upgrade sempre pede menos material que o rank do zero.
    for kind in ("weapon", "armor"):
        for rank in (2, 3):
            up = sum(rules.forge_recipe(kind, rank, upgrade=True).values())
            assert up < sum(rules.forge_recipe(kind, rank, upgrade=False).values())


def test_so_aparecem_monstros_cacados_ou_com_material(setup):
    camp, hunting, repo, _ = setup
    assert run(camp.forge_monsters(1)) == []
    repo.counts[(1, "wilds", "chatacabra", 1)] = (1, 0)
    run(hunting.give_stock(1, "quematrice_baixo_1", 1))
    monsters = run(camp.forge_monsters(1))
    assert [m.key for m in monsters] == ["chatacabra", "quematrice"]
    assert monsters[0].game_ranks == ("baixo",)


def test_fabricar_paga_e_gasta_material(setup):
    camp, hunting, repo, economy = setup
    economy.set(1, wallet="1000")
    run(hunting.give_stock(1, "chatacabra_baixo_1", 9))
    entries = run(camp.forge_entries(1, "chatacabra", "baixo", "weapon"))
    plan = next(e.plan for e in entries if e.plan.type_key == "charge_blade")
    assert plan.mode == "1" and plan.can_forge and plan.cost == 850
    assert plan.before == (210,) and plan.after == (300,)  # contra a Hope equipada
    assert plan.from_wallet == 850 and plan.modes == ("1", "2", "3")

    result = run(camp.forge(1, "weapon", plan.line_key, "1"))
    assert repo.equipment[result.equipment_id].rank == 1
    assert repo.stocks[1]["chatacabra_baixo_1"] == 2
    assert economy.wallet(1) == 150 and economy.wallet(BOT) == 850
    kinds = {c.kind for c in economy.ledger}
    assert kinds == {EntryKind.FORGE, EntryKind.FORGE_INCOME}
    assert economy.ledger[0].note == "Chata Strongarm I"

    # Agora a linha sugere o upgrade.
    again = run(camp.forge_plan(1, "weapon", plan.line_key))
    assert again.upgrade and again.rank == 2 and "upgrade" in again.modes
    assert again.name == "Chata Strongarm II" and again.old_name == "Chata Strongarm I"
    assert again.cost == 1150 and again.zero_cost == 1530
    assert [(m.level, m.need) for m in again.zero_materials] == [(2, 7), (1, 4)]


def test_upgrade_no_lugar_continua_equipado(setup):
    camp, hunting, repo, economy = setup
    economy.set(1, wallet="100", bank="5000")
    line = "chatacabra_baixo_charge_blade"
    run(hunting.give_equipment(1, f"weapon:{line}", 1))
    equipment_id = next(e.id for e in repo.equipment.values() if e.item_key == line)
    run(hunting.equip(1, equipment_id))
    run(hunting.give_stock(1, "chatacabra_baixo_2", 6))

    plan = run(camp.forge_plan(1, "weapon", line))
    assert plan.upgrade and plan.equipped and plan.before == (300,) and plan.after == (360,)
    assert (plan.from_wallet, plan.from_bank) == (0, 1150)  # a carteira não cobre: sai do banco
    result = run(camp.forge(1, "weapon", line, "upgrade"))
    assert result.equipment_id == equipment_id and repo.equipment[equipment_id].rank == 2
    assert repo.hunters[1]["weapon_id"] == equipment_id
    assert "chatacabra_baixo_2" not in repo.stocks[1]
    assert economy.bank(1) == 5000 - 1150


def test_sem_material_ou_sem_cp_nada_muda(setup):
    camp, hunting, repo, economy = setup
    run(hunting.give_stock(1, "chatacabra_baixo_1", 3))
    economy.set(1, wallet="5000")
    with pytest.raises(HuntingError) as error:
        run(camp.forge(1, "armor", "chatacabra_baixo", "1"))
    assert error.value.key == "forge_no_materials" and error.value.fields["faltam"] == 7

    run(hunting.give_stock(1, "chatacabra_baixo_1", 7))
    economy.set(1, wallet="100", bank="100")
    plan = run(camp.forge_plan(1, "armor", "chatacabra_baixo"))
    assert plan.enough_materials and not plan.enough_cp and plan.missing_cp == 650
    with pytest.raises(HuntingError) as error:
        run(camp.forge(1, "armor", "chatacabra_baixo", "1"))
    assert error.value.key == "forge_no_cp"
    assert repo.stocks[1]["chatacabra_baixo_1"] == 10 and economy.ledger == []


def test_armadura_compara_com_a_equipada(setup):
    camp, hunting, *_ = setup
    run(hunting.give_stock(1, "chatacabra_baixo_1", 10))
    plan = run(camp.forge_plan(1, "armor", "chatacabra_baixo", "1"))
    assert plan.before == (350, 18) and plan.after == (500, 25)
    assert plan.resists == ("água",) and plan.weak == ("trovão",)


def test_upgrade_sem_ter_o_item_nao_existe(setup):
    camp, *_ = setup
    plan = run(camp.forge_plan(1, "weapon", "chatacabra_baixo_hammer", "upgrade"))
    assert plan.mode == "1"  # pediu upgrade sem ter: volta para o rank 1
    with pytest.raises(HuntingError) as error:
        run(camp.forge(1, "weapon", "chatacabra_baixo_hammer", "upgrade"))
    assert error.value.key == "forge_nothing_to_upgrade"
    with pytest.raises(HuntingError):
        run(camp.forge(1, "weapon", "inicial_hammer", "1"))


def test_todo_equipamento_de_monstro_tem_receita(setup):
    """Cada arma e armadura de monstro acha os materiais 1, 2 e 3 do mesmo monstro e rank do jogo."""

    camp, *_ = setup
    lines = [("weapon", w) for w in CATALOG.weapons.values() if w.active and not w.is_starter]
    lines += [("armor", a) for a in CATALOG.armors.values() if a.active and not a.is_starter]
    for kind, line in lines:
        for level in (1, 2, 3):
            assert (line.monster, line.game_rank, level) in camp._materials, (kind, line.key, level)


def test_cartao_e_menus_da_forja(setup):
    from bisbo.ui import camp_text as ct
    from tests.test_hunting import TEXTS, _icons

    camp, hunting, repo, economy = setup
    economy.set(1, wallet="100", bank="2000")
    repo.counts[(1, "wilds", "chatacabra", 1)] = (2, 0)
    run(hunting.give_stock(1, "chatacabra_baixo_2", 7))
    run(hunting.give_stock(1, "chatacabra_baixo_1", 4))
    plan = run(camp.forge_plan(1, "weapon", "chatacabra_baixo_charge_blade", "2"))
    assert plan.can_forge and (plan.from_wallet, plan.from_bank) == (0, 1530)

    es = _icons()
    text = ct.card(TEXTS, CATALOG, plan, es)
    assert "{" not in text and "Chata Strongarm II" in text and "rank 2" in text
    assert "Poder **210** → **360** (+150)" in text and "sai do banco" in text
    assert "<:mh_hud_ui_check:1> <:mh_wilds_chatacabra:1><:mh_hud_mat_2:1> Chatacabra Scale · **7** / 7" in text
    assert "✅" not in text and "❌" not in text
    assert ct.action_label(TEXTS, plan) == "Fabricar · 1.530 CP"

    for monster in run(camp.forge_monsters(1)):
        label, description = ct.monster_option(TEXTS, monster)
        assert len(label) <= 100 and "Rank Baixo" in description
    for entry in run(camp.forge_entries(1, "chatacabra", "baixo", "weapon")):
        label, description = ct.entry_option(TEXTS, CATALOG, entry.plan)
        assert len(label) <= 100 and len(description) <= 100 and "<:" not in label

    result = run(camp.forge(1, "weapon", plan.line_key, "2"))
    assert ct.done_message(TEXTS, result.plan, es) == "<:mh_hud_ui_check:1> Fabricado: **Chata Strongarm II** (rank 2). Está no inventário."
    assert ct.cp(D("12.5")) == "12,50 CP" and ct.cp(850) == "850 CP"


def test_botoes_do_menu_ficam_da_mesma_largura():
    from bisbo.ui import camp_text as ct

    labels = ct.padded(["⚒️ Forja", "🧪 Loja de itens", "Mercado · em breve"])
    assert len({len(label) for label in labels}) == 1 and labels[0].strip("\u2800") == "⚒️ Forja"


# --- MH3c: loja de itens e venda ao bot -------------------------------------------------------------


def test_loja_de_itens_cobra_e_guarda_no_estoque(setup):
    camp, _hunting, repo, economy = setup
    economy.set(1, wallet="100", bank="1000")
    lines = {line.key: line for line in run(camp.shop_lines(1))}
    assert (lines["potion"].price, lines["mega_potion"].price, lines["antidote"].price) == (30, 90, 25)

    result = run(camp.buy_item(1, "potion", 6))
    assert (result.quantity, result.total, result.have_after) == (6, 180, 6)
    assert repo.stocks[1]["potion"] == 6
    assert economy.bank(1) == 820 and economy.wallet(BOT) == 180  # a carteira não cobria: banco
    assert {c.kind for c in economy.ledger} == {EntryKind.CAMP_SHOP, EntryKind.CAMP_SHOP_INCOME}
    assert economy.ledger[0].note == "6× Potion"

    economy.set(1, wallet="20")
    with pytest.raises(HuntingError) as error:
        run(camp.buy_item(1, "mega_potion", 1))
    assert error.value.key == "forge_no_cp" and error.value.fields["faltam"] == 70
    with pytest.raises(HuntingError) as error:
        run(camp.buy_item(1, "potion", 0))
    assert error.value.key == "camp_bad_quantity"
    with pytest.raises(HuntingError):
        run(camp.buy_item(1, "chatacabra_baixo_1", 1))  # material não está na loja


def test_vender_material_cria_cp_e_abastece_a_loja_do_bot(setup):
    camp, hunting, repo, economy = setup
    run(hunting.give_stock(1, "chatacabra_baixo_1", 9))
    run(hunting.give_stock(1, "chatacabra_baixo_3", 1))
    run(hunting.give_stock(1, "potion", 4))  # item não se vende
    lines = run(camp.sell_lines(1, "materials"))
    assert [(l.key, l.unit_price, l.have) for l in lines] == [
        ("chatacabra_baixo_1", 17, 9), ("chatacabra_baixo_3", 51, 1)
    ]

    result = run(camp.sell(1, "chatacabra_baixo_1", 9))
    assert (result.total, result.have_after) == (153, 0)
    assert "chatacabra_baixo_1" not in repo.stocks[1]
    assert economy.wallet(1) == 153 and BOT not in economy.balances  # CP criado: o Bisbo nem entra
    assert economy.ledger[0].kind == EntryKind.CAMP_SALE and economy.ledger[0].note == "9× Chatacabra Shell"
    assert repo.bot_stock == [
        {"kind": "material", "item_key": "chatacabra_baixo_1", "rank": 0, "unit_paid": 17, "quantity": 9, "seller_id": 1}
    ]
    with pytest.raises(HuntingError) as error:
        run(camp.sell(1, "chatacabra_baixo_3", 2))
    assert error.value.key == "camp_not_enough" and error.value.fields["tem"] == 1


def test_vender_equipamento_nao_vende_equipado_nem_inicial(setup):
    camp, hunting, repo, economy = setup
    line = "chatacabra_baixo_charge_blade"
    for _ in range(2):
        run(hunting.give_equipment(1, f"weapon:{line}", 2))
    equipped = next(e.id for e in repo.equipment.values() if e.item_key == line)
    run(hunting.equip(1, equipped))
    run(hunting.give_equipment(1, "armor:chatacabra_baixo", 1))

    lines = run(camp.sell_lines(1, "equipment"))
    assert [(l.key, l.unit_price, l.have) for l in lines] == [
        (f"weapon:{line}:2", 459, 1), ("armor:chatacabra_baixo:1", 255, 1)
    ]  # a Hope inicial, a armadura inicial e a arma equipada ficam de fora

    result = run(camp.sell(1, f"weapon:{line}:2", 1))
    assert result.total == 459 and equipped in repo.equipment
    assert sum(1 for e in repo.equipment.values() if e.item_key == line) == 1
    assert repo.bot_stock[0]["kind"] == "weapon" and repo.bot_stock[0]["rank"] == 2
    assert economy.ledger[0].note == "1× Chata Strongarm II (rank 2)"
    with pytest.raises(HuntingError) as error:
        run(camp.sell(1, f"weapon:{line}:2", 1))  # sobrou só a equipada
    assert error.value.key == "camp_cannot_sell"
    with pytest.raises(HuntingError):
        run(camp.sell(1, "weapon:inicial_charge_blade:1", 1))


def test_textos_da_loja_e_da_venda(setup):
    from bisbo.economy.models import Balance
    from bisbo.ui import camp_text as ct
    from tests.test_hunting import TEXTS, _icons

    camp, hunting, _repo, _economy = setup
    es = _icons()
    shop = {line.key: line for line in run(camp.shop_lines(1))}
    text = ct.shop_summary(TEXTS, shop["potion"], 6, Balance(D(100), D(0)))
    assert "Comprar **6 Potion** · total **180 CP** · você fica com 6" in text and "Faltam **80 CP**" in text
    assert "limite de 4 Potion" in text
    assert "<:mh_hud_item_potion:1> **Potion** · **30 CP**" in ct.shop_list(TEXTS, es, shop.values())

    run(hunting.give_stock(1, "chatacabra_baixo_2", 4))
    run(hunting.give_equipment(1, "armor:chatacabra_baixo", 3))
    material = run(camp.sell_lines(1, "materials"))[0]
    assert ct.sell_option(TEXTS, CATALOG, material) == ("Chatacabra Scale · você tem 4", "31 CP cada · material 2")
    armor = run(camp.sell_lines(1, "equipment"))[0]
    assert ct.sell_option(TEXTS, CATALOG, armor) == ("Chatacabra · rank 3 · você tem 1", "Armadura · 765 CP cada")
    assert "você recebe **124 CP**" in ct.sell_summary(TEXTS, material, 4)
    assert "30% do custo" in ct.sell_summary(TEXTS, armor, 1)


# --- MH3d: Loja do bot ----------------------------------------------------------------------------


def test_semana_da_loja_do_bot_comeca_na_segunda():
    from datetime import datetime, timezone

    from bisbo.rewards.rules import BRASILIA

    # Quinta, 17/12/2026, 15h em Brasília.
    start, reset = rules.bot_shop_week(datetime(2026, 12, 17, 18, 0, tzinfo=timezone.utc))
    assert start == datetime(2026, 12, 14, 0, 0, tzinfo=BRASILIA)
    assert reset == datetime(2026, 12, 21, 0, 0, tzinfo=BRASILIA)
    # Domingo 23h59 de Brasília ainda é a mesma semana; segunda 0h já é a seguinte.
    assert rules.bot_shop_week(datetime(2026, 12, 21, 2, 59, tzinfo=timezone.utc))[0].day == 14
    assert rules.bot_shop_week(datetime(2026, 12, 21, 3, 0, tzinfo=timezone.utc))[0].day == 21


def test_loja_do_bot_revende_por_3x_o_que_foi_vendido(setup):
    camp, hunting, repo, economy = setup
    run(hunting.create(2, "bow"))
    run(hunting.give_stock(2, "chatacabra_baixo_1", 9))
    run(hunting.give_equipment(2, "weapon:chatacabra_baixo_hammer", 1))
    economy.set(2)
    run(camp.sell(2, "chatacabra_baixo_1", 9))
    hammer = run(camp.sell_lines(2, "equipment"))[0]
    run(camp.sell(2, hammer.key, 1))

    assert run(camp.bot_shop_lines(1, "materials"))[0].unit_price == 51  # 17 × 3
    line = run(camp.bot_shop_lines(1, "equipment"))[0]
    assert (line.name, line.rank, line.unit_price, line.available) == ("Chata Clobberer I", 1, 765, 1)

    economy.set(1, wallet="200", bank="1000")
    material = run(camp.bot_shop_lines(1, "materials"))[0]
    result = run(camp.bot_shop_buy(1, material.key, 4))
    assert (result.total, result.have_after) == (204, 4)
    assert repo.stocks[1]["chatacabra_baixo_1"] == 4
    assert run(camp.bot_shop_lines(1, "materials"))[0].available == 5
    assert economy.wallet(BOT) == 204
    assert {c.kind for c in economy.ledger[-2:]} == {EntryKind.BOT_SHOP, EntryKind.BOT_SHOP_INCOME}

    run(camp.bot_shop_buy(1, line.key, 1))
    assert any(e.item_key == "chatacabra_baixo_hammer" and e.user_id == 1 for e in repo.equipment.values())
    assert run(camp.bot_shop_lines(1, "equipment")) == []

    with pytest.raises(HuntingError) as error:
        run(camp.bot_shop_buy(1, material.key, 6))  # só sobraram 5
    assert error.value.key == "bot_shop_not_enough" and error.value.fields["tem"] == 5
    assert run(camp.bot_shop_lines(1, "materials"))[0].available == 5


def test_estoque_da_semana_passada_some(setup):
    from datetime import datetime, timedelta, timezone

    camp, _hunting, repo, _economy = setup
    old = datetime.now(timezone.utc) - timedelta(days=8)
    repo.bot_stock.append(
        {"kind": "material", "item_key": "chatacabra_baixo_2", "rank": 0, "unit_paid": D(31), "quantity": 3,
         "seller_id": 2, "created_at": old}
    )
    assert run(camp.bot_shop_lines(1, "materials")) == []
    assert repo.bot_stock == []
    with pytest.raises(HuntingError) as error:
        run(camp.bot_shop_buy(1, "material:chatacabra_baixo_2:0:31", 1))
    assert error.value.key == "bot_shop_not_enough"
    with pytest.raises(HuntingError):
        run(camp.bot_shop_buy(1, "lixo", 1))


def test_textos_da_loja_do_bot(setup):
    from datetime import datetime, timezone

    from bisbo.economy.models import Balance
    from bisbo.hunting.camp import BotShopLine
    from bisbo.ui import camp_text as ct
    from tests.test_hunting import TEXTS

    line = BotShopLine(
        key="weapon:chatacabra_baixo_hammer:2:459", kind="weapon", item_key="chatacabra_baixo_hammer", rank=2,
        level=0, name="Chata Clobberer II", monster_key="chatacabra", type_key="hammer", unit_paid=D(459),
        unit_price=D(1377), available=2,
    )
    assert ct.bot_option(TEXTS, CATALOG, line) == ("Chata Clobberer II · rank 2 · 2 à venda", "Hammer · 1.377 CP cada")
    text = ct.bot_summary(TEXTS, line, 2, Balance(D(1000), D(0)))
    assert "total **2.754 CP**" in text and "Faltam **1.754 CP**" in text
    reset = datetime(2026, 12, 21, 3, 0, tzinfo=timezone.utc)
    assert "<t:1797822000:R>" in ct.bot_reset_line(TEXTS, reset)
