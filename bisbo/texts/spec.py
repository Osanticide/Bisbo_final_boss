"""Lista de todos os textos que o bot usa e os campos que cada um aceita.

A chave é "arquivo.seção.nome" (ex.: "profile.view.title" é o campo
title da seção [view] do profile.toml).

Ao criar um texto novo num .toml, acrescente a chave aqui também.
Ao ligar, o bot confere se todos existem e se os campos {…} são válidos.
"""

_VIEW = frozenset(
    {
        "membro", "nome", "nivel", "xp", "necessario", "faltam", "barra",
        "carteira", "banco", "patrimonio", "titulo",
        "emprego", "emprego_emoji", "emprego_nivel", "emprego_xp",
        "emprego_necessario", "emprego_faltam", "emprego_barra",
    }
)
_LEVEL_UP = frozenset({"membro", "nome", "nivel", "niveis", "faltam", "proximo"})
_NONE: frozenset[str] = frozenset()

_ECO_WHO = frozenset({"membro", "nome"})
_ECO_MOVE = frozenset({"valor", "liquido", "taxa"})
_ECO_TRANSFER = frozenset({"membro", "nome", "valor", "liquido", "taxa", "conta"})
_ECO_STATEMENT = frozenset({"nome", "pagina", "paginas"})
_ECO_LINE = frozenset({"data", "emoji", "tipo", "valor", "conta"})
_ECO_KIND = frozenset({"outro", "item"})
_ECO_ERROR = frozenset({"valor", "saldo", "conta"})
_ECO_ADMIN = frozenset({"membro", "nome", "valor"})

_TITLE_LINE = frozenset({"nome", "descricao", "preco", "nivel"})
_PAGES = frozenset({"pagina", "paginas"})
_CONFIRM = frozenset({"nome", "preco"})
_PURCHASED = frozenset({"membro", "nome"})
_LIST_LINE = frozenset({"numero", "titulo"})
_TITLE_ERROR = frozenset({"numero", "preco", "carteira", "banco"})
_TITLE_ERRORS = ("invalid_number", "title_gone", "already_owned", "not_for_sale", "insufficient")

_COLOR_LINE = frozenset({"nome", "codigo", "preco"})
_COLOR_CONFIRM = frozenset({"nome", "codigo", "preco"})
_COLOR_PURCHASED = frozenset({"membro", "nome", "codigo"})
_COLOR_LIST_LINE = frozenset({"numero", "cor", "codigo"})
_COLOR_EQUIP = frozenset({"cor", "codigo"})
_COLOR_ERROR = frozenset({"numero", "codigo", "preco", "carteira", "banco"})
_JOB_LINE = frozenset({"emoji", "nome", "descricao", "coeficiente", "nivel", "salario"})
_JOB_JOIN = frozenset({"emoji", "nome", "nivel"})
_JOB_WORK = frozenset(
    {"emoji", "nome", "salario", "xp_profissao", "xp_perfil", "nivel", "xp", "necessario",
     "barra", "proximo"}
)
_JOB_HISTORY = frozenset(
    {"nome", "emoji", "emprego", "status", "contratado", "encerrado", "trabalhos", "ganho",
     "nivel", "xp", "necessario", "barra", "pagina", "paginas"}
)
_JOB_ERROR = frozenset({"emprego", "disponivel"})
_JOB_ERRORS = ("unemployed", "already_employed", "unknown_job", "inactive_job", "cooldown", "too_soon")

_REWARD_CLAIM = frozenset(
    {"nome", "sorteado", "bonus", "bonus_pct", "total", "xp", "carteira", "proxima"}
)
_REWARD_LINE = frozenset({"nome", "minimo", "maximo", "xp", "estado"})
_REWARD_ERROR = frozenset({"nome", "proxima"})

_CASINO_PLAY = frozenset(
    {"membro", "nome", "jogo", "aposta", "premio", "carteira", "parte_jackpot", "lado",
     "escolha", "rolos", "dado1", "dado2", "soma", "aposta_tipo"}
)
_CASINO_ANNOUNCE = frozenset({"membro", "nome", "jogo", "aposta", "premio", "multiplicador"})
_JACKPOT_VALUE = frozenset({"valor", "proximo", "quando", "concorrentes"})
_JACKPOT_DRAW = frozenset({"membro", "nome", "valor", "concorrentes", "proximo", "quando"})
_PAGES = frozenset({"pagina", "paginas"})
_GUIDE = frozenset({"canal", "multiplicador"})
_CASINO_ADMIN = frozenset(
    {"membro", "nome", "lucro_24h", "fator", "jogos", "jogo", "restantes", "ate",
     "lucro_total", "apostado", "jogadas", "fase", "jogadas_fase", "lucro_sessao", "pico",
     "sessoes"}
)

_CRASH = frozenset(
    {"membro", "nome", "aposta", "multiplicador", "explosao", "premio", "carteira",
     "parte_jackpot"}
)
_PARTY = frozenset(
    {"membro", "nome", "quando", "lista", "multiplicador", "explosao", "aposta", "premio",
     "participantes"}
)
_MINES = frozenset(
    {"membro", "nome", "minas", "encontrados", "aposta", "premio", "multiplicador", "proximo",
     "carteira", "parte_jackpot"}
)
_SCRATCH = frozenset({"membro", "nome", "bilhete", "aposta"})
_TABLE = frozenset(
    {"membro", "nome", "quando", "lista", "numero", "cor", "aposta_tipo", "aposta", "premio",
     "participantes", "pista", "caracol", "pote"}
)
_POOL = frozenset(
    {"id", "pergunta", "criador", "membro", "opcoes", "total", "opcao", "aposta", "premio",
     "apostadores", "lista", "vencedora", "quando"}
)
_BLACKJACK = frozenset(
    {"membro", "nome", "aposta", "premio", "carteira", "parte_jackpot", "cartas", "valor"}
)

_COLOR_ERRORS = (
    "invalid_number", "invalid_hex", "invalid_name", "already_owned", "not_for_sale", "insufficient",
)
_ECO_KINDS = (
    "deposit", "withdraw", "transfer_out", "transfer_in", "fee", "admin_grant", "purchase",
    "sale", "job_pay", "reward", "casino", "casino_house", "jackpot",
    "casino_refund", "forge", "forge_income", "camp_shop", "camp_shop_income", "camp_sale", "bot_shop",
    "bot_shop_income",
)
_ECO_ERRORS = (
    "invalid_amount", "below_minimum", "empty_account", "insufficient",
    "fee_too_high", "self_transfer", "bot_transfer",
)

SPEC: dict[str, frozenset[str]] = {
    # common.toml
    "common.bot_name": _NONE,
    "common.footer": frozenset({"bot", "secao"}),
    "common.warning_title": _NONE,
    "common.errors.generic_title": _NONE,
    "common.errors.generic": _NONE,
    # profile.toml — /perfil ver
    "profile.view.title": _VIEW,
    "profile.view.title_with_title": _VIEW,
    "profile.view.identity_name": _VIEW,
    "profile.view.identity_value": _VIEW,
    "profile.view.xp_name": _VIEW,
    "profile.view.xp_value": _VIEW,
    "profile.view.economy_name": _VIEW,
    "profile.view.economy_value": _VIEW,
    "profile.view.profession_name": _VIEW,
    "profile.view.profession_value": _VIEW,
    "profile.view.profession_none": _VIEW,
    "profile.view.footer": _NONE,
    # profile.toml — bots não têm perfil
    "profile.no_profile.title": _NONE,
    "profile.no_profile.description": _NONE,
    # profile.toml — aviso de nível novo
    "profile.level_up.content": _LEVEL_UP,
    "profile.level_up.title": _LEVEL_UP,
    "profile.level_up.description_single": _LEVEL_UP,
    "profile.level_up.description_multiple": _LEVEL_UP,
    "profile.level_up.next_level": _LEVEL_UP,
    "profile.level_up.footer": _NONE,
    "profile.level_up.new_titles": frozenset({"titulos"}),
    # profile.toml — /perfil bio
    "profile.bio.modal_title": _NONE,
    "profile.bio.input_label": _NONE,
    "profile.bio.input_placeholder": _NONE,
    "profile.bio.saved_title": _NONE,
    "profile.bio.saved_description": frozenset({"bio"}),
    "profile.bio.cleared_title": _NONE,
    "profile.bio.cleared_description": _NONE,
    # economy.toml — contas
    "economy.accounts.wallet": _NONE,
    "economy.accounts.bank": _NONE,
    "economy.accounts.wallet_in": _NONE,
    "economy.accounts.bank_in": _NONE,
    # economy.toml — /saldo
    "economy.balance.title": _ECO_WHO,
    "economy.balance.wallet_name": _NONE,
    "economy.balance.bank_name": _NONE,
    "economy.balance.total_name": _NONE,
    "economy.balance.footer": _NONE,
    # economy.toml — /depositar, /sacar, /transferir
    "economy.deposit.title": _ECO_MOVE,
    "economy.deposit.description": _ECO_MOVE,
    "economy.withdraw.title": _ECO_MOVE,
    "economy.withdraw.description": _ECO_MOVE,
    "economy.transfer.title": _ECO_TRANSFER,
    "economy.transfer.description": _ECO_TRANSFER,
    # economy.toml — /extrato
    "economy.statement.title": _ECO_STATEMENT,
    "economy.statement.empty": _NONE,
    "economy.statement.footer": _ECO_STATEMENT,
    "economy.statement.line": _ECO_LINE,
    **{f"economy.statement.kinds.{kind}": _ECO_KIND for kind in _ECO_KINDS},
    **{f"economy.statement.emojis.{kind}": _NONE for kind in _ECO_KINDS},
    # economy.toml — erros
    "economy.errors.title": _NONE,
    **{f"economy.errors.{key}": _ECO_ERROR for key in _ECO_ERRORS},
    # economy.toml — /admin dar-cp (temporário)
    "economy.admin.not_owner": _NONE,
    "economy.admin.grant_title": _ECO_ADMIN,
    "economy.admin.grant_description": _ECO_ADMIN,
    # shop.toml — tela inicial da loja
    "shop.home.title": _NONE,
    "shop.home.description": _NONE,
    "shop.home.footer": _NONE,
    "shop.home.back": _NONE,
    # titles.toml — loja de títulos
    "titles.shop.category": _NONE,
    "titles.shop.title": _PAGES,
    "titles.shop.footer": _PAGES,
    "titles.shop.line_buyable": _TITLE_LINE,
    "titles.shop.line_owned": _TITLE_LINE,
    "titles.shop.line_locked": _TITLE_LINE,
    "titles.shop.select_placeholder": _NONE,
    "titles.shop.select_empty": _NONE,
    "titles.confirm.title": _CONFIRM,
    "titles.confirm.description": _CONFIRM,
    "titles.confirm.confirm": _NONE,
    "titles.confirm.cancel": _NONE,
    "titles.purchased.title": _PURCHASED,
    "titles.purchased.description": _PURCHASED,
    "titles.purchased.announce_title": _PURCHASED,
    "titles.purchased.announce": _PURCHASED,
    # titles.toml — /perfil titulo
    "titles.list.title": frozenset({"nome"}),
    "titles.list.empty": _NONE,
    "titles.list.line": _LIST_LINE,
    "titles.list.line_equipped": _LIST_LINE,
    "titles.list.unknown": _NONE,
    "titles.list.footer": _PAGES,
    "titles.equip.equipped_title": frozenset({"titulo"}),
    "titles.equip.equipped_description": frozenset({"titulo"}),
    "titles.equip.removed_title": _NONE,
    "titles.equip.removed_description": _NONE,
    "titles.errors.title": _NONE,
    **{f"titles.errors.{key}": _TITLE_ERROR for key in _TITLE_ERRORS},
    # colors.toml — loja de cores
    "colors.shop.category": _NONE,
    "colors.shop.title": _PAGES,
    "colors.shop.footer": _PAGES,
    "colors.shop.custom_line": frozenset({"preco"}),
    "colors.shop.line_buyable": _COLOR_LINE,
    "colors.shop.line_owned": _COLOR_LINE,
    "colors.shop.custom_button": _NONE,
    "colors.shop.select_placeholder": _NONE,
    "colors.shop.select_empty": _NONE,
    "colors.custom_modal.title": _NONE,
    "colors.custom_modal.code_label": _NONE,
    "colors.custom_modal.code_placeholder": _NONE,
    "colors.custom_modal.name_label": _NONE,
    "colors.custom_modal.name_placeholder": _NONE,
    "colors.confirm.title": _COLOR_CONFIRM,
    "colors.confirm.description": _COLOR_CONFIRM,
    "colors.confirm.confirm": _NONE,
    "colors.confirm.cancel": _NONE,
    "colors.purchased.title": _COLOR_PURCHASED,
    "colors.purchased.description": _COLOR_PURCHASED,
    "colors.purchased.announce_title": _COLOR_PURCHASED,
    "colors.purchased.announce": _COLOR_PURCHASED,
    # colors.toml — /perfil cor
    "colors.list.title": frozenset({"nome"}),
    "colors.list.empty": _NONE,
    "colors.list.line": _COLOR_LIST_LINE,
    "colors.list.line_equipped": _COLOR_LIST_LINE,
    "colors.list.footer": _PAGES,
    "colors.equip.equipped_title": _COLOR_EQUIP,
    "colors.equip.equipped_description": _COLOR_EQUIP,
    "colors.equip.removed_title": _NONE,
    "colors.equip.removed_description": _NONE,
    "colors.errors.title": _NONE,
    **{f"colors.errors.{key}": _COLOR_ERROR for key in _COLOR_ERRORS},
    # jobs.toml — /trabalho
    "jobs.list.title": _NONE,
    "jobs.list.description": _NONE,
    "jobs.list.field_name": _JOB_LINE,
    "jobs.list.field_name_current": _JOB_LINE,
    "jobs.list.field_description": _JOB_LINE,
    "jobs.list.field_value": _JOB_LINE,
    "jobs.list.footer": _NONE,
    "jobs.list.footer_pages": frozenset({"pagina", "paginas"}),
    "jobs.info.title": _NONE,
    "jobs.info.description": _NONE,
    "jobs.info.footer": _NONE,
    "jobs.join.title": _JOB_JOIN,
    "jobs.join.description": _JOB_JOIN,
    "jobs.quit.title": _JOB_JOIN,
    "jobs.quit.description": _JOB_JOIN,
    **{
        f"jobs.work.{key}": _JOB_WORK
        for key in (
            "title", "description", "level_up", "profession_name", "profession_value",
            "social_name", "social_value", "next_name", "next_value",
        )
    },
    **{
        f"jobs.history.{key}": _JOB_HISTORY
        for key in (
            "title", "empty", "job_name", "job_value", "status_name", "status_active",
            "status_ended", "hired_name", "hired_value", "ended_name", "ended_value",
            "works_name", "works_value", "level_name", "level_value", "footer",
        )
    },
    "jobs.errors.title": _NONE,
    **{f"jobs.errors.{key}": _JOB_ERROR for key in _JOB_ERRORS},
    # rewards.toml — /reward
    "rewards.names.daily": _NONE,
    "rewards.names.weekly": _NONE,
    "rewards.names.monthly": _NONE,
    **{
        f"rewards.claim.{key}": _REWARD_CLAIM
        for key in (
            "title", "description", "rolled_name", "rolled_value", "bonus_name", "bonus_value",
            "xp_name", "xp_value", "wallet_name", "wallet_value", "next_name", "next_value",
        )
    },
    "rewards.info.title": _NONE,
    "rewards.info.description": frozenset({"bonus_pct"}),
    "rewards.info.line": _REWARD_LINE,
    "rewards.info.ready": _NONE,
    "rewards.info.waiting": frozenset({"proxima"}),
    "rewards.info.footer": _NONE,
    "rewards.errors.title": _NONE,
    "rewards.errors.already_claimed": _REWARD_ERROR,
    # casino.toml — /cassino e /jackpot
    "casino.games.coinflip": _NONE,
    "casino.games.slots": _NONE,
    "casino.games.dice": _NONE,
    "casino.coin.heads": _NONE,
    "casino.coin.tails": _NONE,
    "casino.games.crash": _NONE,
    "casino.games.crashparty": _NONE,
    "casino.games.mines": _NONE,
    "casino.games.scratch": _NONE,
    "casino.games.blackjack": _NONE,
    "casino.games.roulette": _NONE,
    "casino.games.roulettemaster": _NONE,
    "casino.games.race": _NONE,
    "casino.games.pool": _NONE,
    **{
        f"casino.amount.{key}": frozenset({"aposta_tipo"})
        for key in ("choose", "choose_number", "number_low", "number_high", "all_in")
    },
    **{
        f"casino.roulette.{key}": _TABLE
        for key in (
            "title_roulette", "title_roulettemaster", "lobby_roulette", "lobby_roulettemaster",
            "empty", "bet_line", "spinning", "result", "win_line", "lose_line", "cancelled",
            "placed", "bet_red", "bet_black", "bet_green", "bet_even", "bet_odd", "bet_number",
            "number_label", "footer",
        )
    },
    **{
        f"casino.race.{key}": _TABLE
        for key in (
            "title", "lobby", "empty", "bet_line", "running", "finished", "nobody_won", "win_line",
            "lose_line", "cancelled", "placed", "snail", "footer",
        )
    },
    **{
        f"casino.pool.{key}": _POOL
        for key in (
            "modal_title", "question_label", "question_placeholder", "options_label",
            "options_placeholder", "title", "open", "closed", "resolved", "resolved_nobody",
            "cancelled", "option_line", "win_line", "button_close", "button_result",
            "button_cancel", "result_placeholder", "placed", "created", "footer",
        )
    },
    **{
        f"casino.blackjack.{key}": _BLACKJACK
        for key in (
            "title", "dealer_line", "player_line", "playing", "playing_no_double", "blackjack",
            "win", "dealer_bust", "bust", "lose", "push", "dealer_blackjack", "abandoned",
            "button_hit", "button_stand", "button_double", "footer", "footer_loss",
        )
    },
    "casino.tickets.bronze": _NONE,
    "casino.tickets.silver": _NONE,
    "casino.tickets.gold": _NONE,
    **{
        f"casino.crash.{key}": _CRASH
        for key in ("title", "flying", "cashed", "exploded", "button_cashout", "footer", "footer_loss")
    },
    **{
        f"casino.party.{key}": _PARTY
        for key in (
            "title", "lobby", "lobby_empty", "button_all_in", "cancelled", "flying", "exploded",
            "player_flying", "player_cashed", "player_lost", "button_cashout", "joined", "footer",
        )
    },
    **{
        f"casino.mines.{key}": _MINES
        for key in (
            "title", "playing", "start", "cashed", "cleared", "exploded", "abandoned",
            "button_cashout", "footer", "footer_loss",
        )
    },
    **{f"casino.scratch.{key}": _SCRATCH for key in ("title", "scratching", "button_all")},
    "casino.dice_bets.high": _NONE,
    "casino.dice_bets.low": _NONE,
    "casino.dice_bets.seven": _NONE,
    "casino.dice_bets.double": _NONE,
    **{
        f"casino.play.{key}": _CASINO_PLAY
        for key in (
            "title_coinflip", "title_slots", "title_dice", "title_scratch", "coinflip_line",
            "slots_line",
            "dice_line", "win", "loss", "near_miss", "bet_name", "bet_value", "prize_name",
            "prize_value", "wallet_name", "wallet_value", "footer_loss", "footer",
        )
    },
    "casino.announce.content": _CASINO_ANNOUNCE,
    "casino.announce.title": _CASINO_ANNOUNCE,
    "casino.announce.description": _CASINO_ANNOUNCE,
    "casino.jackpot.value_title": _JACKPOT_VALUE,
    "casino.jackpot.value_description": _JACKPOT_VALUE,
    "casino.jackpot.competitors_title": _NONE,
    "casino.jackpot.competitors_line": frozenset({"posicao", "membro", "jogadas"}),
    "casino.jackpot.competitors_empty": _NONE,
    "casino.jackpot.competitors_footer": _PAGES,
    "casino.jackpot.draw_content": _JACKPOT_DRAW,
    "casino.jackpot.draw_title": _JACKPOT_DRAW,
    "casino.jackpot.draw_description": _JACKPOT_DRAW,
    "casino.jackpot.draw_nobody_title": _JACKPOT_DRAW,
    "casino.jackpot.draw_nobody": _JACKPOT_DRAW,
    "casino.ranking.title": _NONE,
    "casino.ranking.description": _NONE,
    "casino.ranking.line": frozenset({"posicao", "medalha", "membro", "lucro", "jogadas"}),
    "casino.ranking.empty": _NONE,
    "casino.ranking.footer": _PAGES,
    **{
        f"casino.guide.{key}": _GUIDE
        for key in (
            "overview_title", "overview", "jackpot_title", "jackpot", "coinflip_title",
            "coinflip", "slots_title", "slots", "slots_note", "dice_title", "dice",
            "crash_title", "crash", "crashparty_title", "crashparty", "mines_title", "mines",
            "scratch_title", "scratch", "blackjack_title", "blackjack", "roulette_title",
            "roulette", "roulettemaster_title", "roulettemaster", "race_title", "race",
            "pool_title", "pool",
        )
    },
    "casino.guide.mines_line": frozenset({"minas", "m1", "m2", "m3"}),
    "casino.guide.roulette_line": frozenset({"aposta_tipo", "multiplicador"}),
    "casino.guide.scratch_ticket": frozenset({"bilhete", "preco"}),
    "casino.guide.scratch_line": frozenset({"simbolo", "premio"}),
    "casino.guide.slots_line": frozenset({"simbolos", "multiplicador"}),
    "casino.guide.dice_line": frozenset({"aposta_tipo", "multiplicador"}),
    "casino.guide.footer": _PAGES,
    **{
        f"casino.admin.{key}": _CASINO_ADMIN
        for key in (
            "title", "heat_name", "heat_value", "tide_name", "tide_value", "tide_none",
            "phase_warmup", "phase_drop", "phase_rebound", "phase_abyss", "streak_name",
            "streak_line", "streak_none", "hangover_name", "hangover_line", "hangover_none",
            "totals_name", "totals_value", "not_admin",
        )
    },
    "casino.errors.title": _NONE,
    "casino.errors.wrong_channel": frozenset({"canal"}),
    "casino.errors.no_channel": _NONE,
    "casino.errors.already_open": _NONE,
    "casino.errors.party_running": _NONE,
    "casino.errors.party_closed": _NONE,
    "casino.errors.party_joined": _NONE,
    "casino.errors.party_not_in": _NONE,
    "casino.errors.not_yours": _NONE,
    **{
        f"casino.errors.{key}": _NONE
        for key in (
            "table_running", "table_closed", "table_one_bet", "table_group_bet", "race_one_bet",
            "pool_question", "pool_options", "pool_option_size", "pool_options_repeated",
            "pool_not_open", "pool_creator_bet", "pool_already_bet", "pool_not_owner",
            "pool_not_admin", "pool_finished",
        )
    },
}

# --- hunting.toml: Monster Hunting --------------------------------------------------------
_HUNT_TIER = frozenset({"tier"})
_HUNT_NAME = frozenset({"nome", "monstro"})
_HUNT_DETAIL = frozenset({"tipo", "tier", "rank"})
_HUNT_CHOSEN = frozenset({"icone", "arma", "tipo", "nome_pt", "estilo", "vida", "dano"})
_HUNT_STAT_ICONS = frozenset({"icone_poder", "icone_vida", "icone_defesa"})
_HUNT_LINE_EQUIP = frozenset(
    {"nome", "quantidade", "detalhe", "dano", "atributo", "vida", "defesa", "equipado"}
) | _HUNT_STAT_ICONS
_HUNT_LINE_MATERIAL = frozenset({"nome", "quantidade", "monstro", "rank", "nivel"})
_HUNT_OPTION = frozenset({"detalhe", "dano", "vida", "defesa"})
_HUNT_COMPARE = frozenset({"antes", "depois", "icone"})
_HUNT_BAG = frozenset({"nome", "quantidade", "limite", "estoque"})
_HUNT_CHOICE = frozenset({"nome", "monstro", "rank", "nivel", "tipo", "tier", "quantidade"})
_HUNT_STYLES = ("Bloqueio", "Esquiva", "Equilibrado")
# Tipos de arma com guia em weapon_guide.toml (as chaves de tipos_de_arma.toml).
WEAPON_GUIDE_KEYS = (
    "sword_and_shield", "great_sword", "long_sword", "dual_blades", "hammer", "hunting_horn",
    "lance", "gunlance", "switch_axe", "charge_blade", "insect_glaive", "light_bowgun",
    "heavy_bowgun", "bow",
)
_HUNT_ERRORS_FIELDS = frozenset({"nome", "limite"})
_HUNT_ERRORS = (
    "no_hunter", "member_no_hunter", "invalid_tier", "already_hunter", "unknown_weapon_type",
    "unknown_equipment", "already_equipped", "unknown_item", "inactive_item", "bag_full",
    "not_in_bag", "not_in_stock", "invalid_quantity", "invalid_level", "not_yours",
)

SPEC.update(
    {
        "hunting.common.footer": _NONE,
        "hunting.common.rank_baixo": _NONE,
        "hunting.common.rank_alto": _NONE,
        "hunting.common.tier": _HUNT_TIER,
        "hunting.common.tier_tempered": _NONE,
        "hunting.common.region_wilds": _NONE,
        "hunting.common.list_and": _NONE,
        "hunting.common.name": _HUNT_NAME,
        "hunting.common.name_monster": _HUNT_NAME,
        "hunting.common.name_plain_monster": _HUNT_NAME,
        "hunting.channel.wrong": frozenset({"canal"}),
        "hunting.channel.unset": _NONE,
        "hunting.detail.weapon": _HUNT_DETAIL,
        "hunting.detail.weapon_starter": _HUNT_DETAIL,
        "hunting.detail.armor": _HUNT_DETAIL,
        "hunting.detail.armor_starter": _HUNT_DETAIL,
        "hunting.detail.weapon_short": _HUNT_DETAIL,
        "hunting.detail.weapon_short_starter": _HUNT_DETAIL,
        "hunting.icons.power": _NONE,
        "hunting.icons.hp": _NONE,
        "hunting.icons.defense": _NONE,
        "hunting.create.title": _NONE,
        "hunting.create.description": frozenset({"armadura"}),
        "hunting.create.select_placeholder": _NONE,
        "hunting.create.option_description": frozenset({"nome_pt", "estilo", "vida"}),
        "hunting.create.chosen": _HUNT_CHOSEN,
        "hunting.create.choose_first": _NONE,
        "hunting.create.confirm": _NONE,
        "hunting.create.cancel": _NONE,
        "hunting.create.cancelled": _NONE,
        "hunting.create.expired": _NONE,
        "hunting.create.created": frozenset({"membro", "nome", "arma"}),
        **{f"hunting.create.style_{style}": _NONE for style in _HUNT_STYLES},
        "hunting.sheet.title": frozenset({"nome"}),
        "hunting.sheet.level": frozenset({"nivel", "regioes"}),
        "hunting.sheet.region": frozenset({"regiao", "tier"}),
        "hunting.sheet.region_separator": _NONE,
        "hunting.sheet.xp": frozenset({"barra", "xp", "necessario"}),
        "hunting.sheet.promotion_locked": frozenset({"regiao", "tier", "nivel"}),
        "hunting.sheet.promotion_open": frozenset({"regiao", "tier", "nivel"}),
        "hunting.sheet.weapon_label": _NONE,
        "hunting.sheet.armor_label": _NONE,
        "hunting.sheet.history_label": _NONE,
        "hunting.sheet.weapon": frozenset({"arma", "detalhe", "poder", "estilo", "atributo"}) | _HUNT_STAT_ICONS,
        "hunting.sheet.no_attribute": _NONE,
        "hunting.sheet.weapon_none": _NONE,
        "hunting.sheet.armor": frozenset({"armadura", "detalhe", "vida", "defesa", "resistencias"}) | _HUNT_STAT_ICONS,
        "hunting.sheet.armor_none": _NONE,
        "hunting.sheet.resists": frozenset({"lista"}),
        "hunting.sheet.weak": frozenset({"lista"}),
        "hunting.sheet.resists_separator": _NONE,
        "hunting.sheet.no_resists": _NONE,
        "hunting.sheet.stats": frozenset({"vida", "reducao"}) | _HUNT_STAT_ICONS,
        "hunting.sheet.history_empty": _NONE,
        "hunting.sheet.history_line": frozenset({"cacadas", "vitorias"}),
        "hunting.sheet.history_top": frozenset({"icone", "monstro", "n"}),
        "hunting.sheet.bag": frozenset({"icone", "itens"}),
        "hunting.sheet.bag_empty": frozenset({"icone"}),
        "hunting.sheet.bag_item": frozenset({"quantidade", "nome"}),
        "hunting.sheet.bag_item_icon": frozenset({"icone", "quantidade"}),
        "hunting.sheet.bag_separator": _NONE,
        "hunting.sheet.guide_hint": frozenset({"icone", "arma"}),
        "hunting.sheet.button_inventory": _NONE,
        "hunting.sheet.button_bag": _NONE,
        "hunting.sheet.button_guide": _NONE,
        "hunting.inventory.title": frozenset({"icone"}),
        "hunting.inventory.tab_weapons": frozenset({"quantidade"}),
        "hunting.inventory.tab_armors": frozenset({"quantidade"}),
        "hunting.inventory.tab_materials": frozenset({"quantidade"}),
        "hunting.inventory.tab_items": frozenset({"quantidade"}),
        "hunting.inventory.line_weapon": _HUNT_LINE_EQUIP,
        "hunting.inventory.line_armor": _HUNT_LINE_EQUIP,
        "hunting.inventory.count": frozenset({"quantidade"}),
        "hunting.inventory.equipped_mark": frozenset({"icone"}),
        "hunting.inventory.attribute": frozenset({"atributo"}),
        "hunting.inventory.line_material": _HUNT_LINE_MATERIAL,
        "hunting.inventory.line_material_icons": frozenset({"icones", "nome", "quantidade", "rank"}),
        "hunting.inventory.materials_legend": frozenset({"m1", "m2", "m3"}),
        "hunting.inventory.line_item": frozenset({"icone", "nome", "quantidade"}),
        "hunting.inventory.empty_weapons": _NONE,
        "hunting.inventory.empty_armors": _NONE,
        "hunting.inventory.empty_materials": _NONE,
        "hunting.inventory.empty_items": _NONE,
        "hunting.inventory.page": _PAGES,
        "hunting.inventory.equip_placeholder": _NONE,
        "hunting.inventory.option_weapon": _HUNT_OPTION,
        "hunting.inventory.option_armor": _HUNT_OPTION,
        "hunting.equip.done": frozenset({"icone", "nome", "detalhe"}),
        "hunting.equip.compare_damage": _HUNT_COMPARE,
        "hunting.equip.compare_hp": _HUNT_COMPARE,
        "hunting.equip.compare_defense": _HUNT_COMPARE,
        "hunting.bag.title": frozenset({"icone"}),
        "hunting.bag.description": _NONE,
        "hunting.bag.empty": _NONE,
        "hunting.bag.line": _HUNT_BAG | {"icone", "marcas", "aviso"},
        "hunting.bag.line_short": _HUNT_BAG | {"icone", "marcas", "aviso"},
        "hunting.bag.added": _HUNT_BAG | {"icone"},
        "hunting.bag.removed": _HUNT_BAG | {"icone"},
        "hunting.bag.choice": frozenset({"nome", "limite"}),
        "hunting.bag.select_placeholder": _NONE,
        "hunting.bag.option_description": _HUNT_BAG,
        "hunting.bag.selected": _HUNT_BAG,
        "hunting.bag.button_minus": _NONE,
        "hunting.bag.button_plus": _NONE,
        "hunting.bag.button_max": _NONE,
        "hunting.bag.button_clear": _NONE,
        "hunting.guide.title": frozenset({"icone", "arma"}),
        "hunting.guide.subtitle": frozenset({"nome_pt", "estilo", "vida", "resumo"}),
        "hunting.guide.tab_overview": _NONE,
        "hunting.guide.tab_moves": _NONE,
        "hunting.guide.tab_special": _NONE,
        "hunting.guide.select_placeholder": _NONE,
        "hunting.guide.footer": _NONE,
        **{
            f"weapon_guide.{weapon}.{part}": _NONE
            for weapon in WEAPON_GUIDE_KEYS
            for part in ("summary", "overview", "moves", "special")
        },
        "hunting.test.not_owner": _NONE,
        "hunting.test.cp": frozenset({"membro", "nome", "valor"}),
        "hunting.test.item": frozenset({"membro", "nome", "quantidade", "item", "total"}),
        "hunting.test.item_removed": frozenset({"membro", "nome", "quantidade", "item", "total"}),
        "hunting.test.equipment": frozenset({"membro", "nome", "equipamento"}),
        "hunting.test.equipment_removed": frozenset({"membro", "nome", "equipamento"}),
        "hunting.test.level": frozenset({"membro", "nome", "nivel"}),
        "hunting.test.reset": frozenset({"membro", "nome"}),
        "hunting.test.choice_item": _HUNT_CHOICE,
        "hunting.test.choice_material": _HUNT_CHOICE,
        "hunting.test.choice_weapon": _HUNT_CHOICE,
        "hunting.test.choice_armor": _HUNT_CHOICE,
        "hunting.test.choice_owned": _HUNT_CHOICE,
        "hunting.errors.title": _NONE,
        "hunting.errors.no_hunter_button": _NONE,
        **{f"hunting.errors.{key}": _HUNT_ERRORS_FIELDS for key in _HUNT_ERRORS},
    }
)

# Tamanho máximo (em caracteres) que o Discord aceita em alguns textos.

# --- Monster Hunting: caçada (hunt.toml) ---------------------------------------------
SPEC.update(
    {
        "hunt.start.started": frozenset({"thread"}),
        "hunt.start.thread": frozenset({"monstro", "nome"}),
        "hunt.start.tier_set": frozenset({"membro", "regiao", "tier"}),
        "hunt.screen.header": frozenset({"mapa", "mencao", "regiao", "tier"}),
        "hunt.screen.title": frozenset({"icone", "monstro"}),
        "hunt.screen.subtitle": frozenset({"estrelas", "nivel"}),
        "hunt.screen.hp": frozenset({"barra", "maxima", "vida"}),
        "hunt.screen.hp_icons": frozenset({"barra", "vida", "maxima"}),
        "hunt.screen.bag_compact": frozenset({"itens"}),
        "hunt.buttons.compact": _NONE,
        "hunt.buttons.expand": _NONE,
        "hunt.log.compact_hunter_hit": frozenset({"golpe", "acertos", "dano", "extra"}),
        "hunt.log.compact_monster_hit": frozenset({"golpe", "dano", "extra"}),
        **{f"hunt.resources.lbl_{k}": _NONE for k in ("carga", "medidor", "lamina", "arquidemonio", "guarda", "cartuchos", "amplificacao", "pente", "mira")},
        "hunt.screen.fury": _NONE,
        "hunt.screen.tired": _NONE,
        "hunt.screen.status": frozenset({"status"}),
        "hunt.screen.concussion": frozenset({"n"}),
        "hunt.screen.weak": frozenset({"lista"}),
        "hunt.screen.hunter": frozenset({"arma", "nome", "tipo"}),
        "hunt.screen.bag": frozenset({"itens"}),
        "hunt.screen.bag_empty": _NONE,
        "hunt.screen.bag_item": frozenset({"nome", "quantidade"}),
        "hunt.screen.buff": frozenset({"nome", "turnos"}),
        "hunt.screen.log_title": _NONE,
        "hunt.screen.log_turn": frozenset({"turno"}),
        "hunt.screen.log_empty": _NONE,
        "hunt.screen.footer": frozenset({"prazo", "turno"}),
        "hunt.screen.attack_title": _NONE,
        "hunt.screen.item_title": _NONE,
        "hunt.screen.giveup_confirm": _NONE,
        "hunt.buttons.attack": _NONE,
        "hunt.buttons.block": _NONE,
        "hunt.buttons.dodge": _NONE,
        "hunt.buttons.item": _NONE,
        "hunt.buttons.pause": _NONE,
        "hunt.buttons.giveup": _NONE,
        "hunt.buttons.giveup_confirm": _NONE,
        "hunt.buttons.back": _NONE,
        "hunt.buttons.special": frozenset({"nome", "usos"}),
        "hunt.buttons.item_button": frozenset({"nome", "quantidade"}),
        "hunt.buffs.adrenalina": _NONE,
        "hunt.buffs.melodia_ataque": _NONE,
        "hunt.buffs.melodia_defesa": _NONE,
        "hunt.buffs.melodia_ataque_meia": _NONE,
        "hunt.buffs.melodia_defesa_meia": _NONE,
        "hunt.buffs.bolha_de_eco": _NONE,
        "hunt.resources.carga": frozenset({"n"}),
        "hunt.resources.medidor_espiritual": frozenset({"n", "nivel"}),
        "hunt.resources.demonio": frozenset({"turnos"}),
        "hunt.resources.arquidemonio": frozenset({"n"}),
        "hunt.resources.partitura": frozenset({"notas"}),
        "hunt.resources.partitura_vazia": _NONE,
        "hunt.resources.nota_branca": _NONE,
        "hunt.resources.nota_vermelha": _NONE,
        "hunt.resources.nota_azul": _NONE,
        "hunt.resources.guarda": frozenset({"n"}),
        "hunt.resources.cartuchos": frozenset({"maximo", "n", "tipo"}),
        "hunt.resources.disparo_normal": _NONE,
        "hunt.resources.disparo_longo": _NONE,
        "hunt.resources.disparo_amplo": _NONE,
        "hunt.resources.machado": _NONE,
        "hunt.resources.espada": _NONE,
        "hunt.resources.medidor_troca": frozenset({"n"}),
        "hunt.resources.amplificacao": frozenset({"n"}),
        "hunt.resources.amplificada": frozenset({"turnos"}),
        "hunt.resources.espada_escudo": _NONE,
        "hunt.resources.frascos": frozenset({"bolinhas"}),
        "hunt.resources.duplos": frozenset({"n"}),
        "hunt.resources.troca_livre": _NONE,
        "hunt.resources.extratos": frozenset({"lista"}),
        "hunt.resources.extratos_vazio": _NONE,
        "hunt.resources.extrato": frozenset({"cor", "turnos"}),
        "hunt.resources.golpe_duplo": _NONE,
        "hunt.resources.pente_leve": frozenset({"n"}),
        "hunt.resources.pente_pesada": frozenset({"mira", "n"}),
        "hunt.resources.revestimento": frozenset({"n", "nome"}),
        "hunt.resources.critico_esquiva": _NONE,
        "hunt.resources.vermelho": _NONE,
        "hunt.resources.branco": _NONE,
        "hunt.resources.laranja": _NONE,
        "hunt.resources.verde": _NONE,
        "hunt.log.hunter_hit": frozenset({"acertos", "dano", "extra", "golpe"}),
        "hunt.log.hits": frozenset({"n"}),
        "hunt.log.crit": _NONE,
        "hunt.log.crits": frozenset({"n"}),
        "hunt.log.blocked": _NONE,
        "hunt.log.weakness": _NONE,
        "hunt.log.hunter_miss": frozenset({"golpe"}),
        "hunt.log.monster_dodged": frozenset({"golpe", "monstro"}),
        "hunt.log.monster_hit": frozenset({"dano", "extra", "golpe", "monstro"}),
        "hunt.log.monster_miss": frozenset({"golpe", "monstro"}),
        "hunt.log.monster_effect_only": frozenset({"golpe", "monstro"}),
        "hunt.log.hunter_dodged": frozenset({"golpe"}),
        "hunt.log.iai": _NONE,
        "hunt.log.dodge_fail": _NONE,
        "hunt.log.block_fail": _NONE,
        "hunt.log.monster_defend": frozenset({"monstro"}),
        "hunt.log.concussion": _NONE,
        "hunt.log.lose_action": _NONE,
        "hunt.log.status_on_hunter": frozenset({"status"}),
        "hunt.log.status_on_monster": frozenset({"monstro", "status"}),
        "hunt.log.status_end_hunter": frozenset({"status"}),
        "hunt.log.status_end_monster": frozenset({"monstro", "status"}),
        "hunt.log.poison_hunter": frozenset({"dano"}),
        "hunt.log.poison_monster": frozenset({"dano", "monstro"}),
        "hunt.log.blast_hunter": frozenset({"dano"}),
        "hunt.log.blast_monster": frozenset({"dano", "monstro"}),
        "hunt.log.cure": frozenset({"status"}),
        "hunt.log.item_heal": frozenset({"cura", "item"}),
        "hunt.log.item": frozenset({"item"}),
        "hunt.log.cannot_sono": _NONE,
        "hunt.log.cannot_paralisia": _NONE,
        "hunt.log.cannot_perder_acao": _NONE,
        "hunt.log.cannot_exausto": _NONE,
        "hunt.log.monster_cannot": frozenset({"monstro"}),
        "hunt.log.wake_hunter": _NONE,
        "hunt.log.wake_monster": frozenset({"monstro"}),
        "hunt.log.knockout": frozenset({"monstro"}),
        "hunt.log.last_stand": _NONE,
        "hunt.log.tired": frozenset({"monstro"}),
        "hunt.log.fury": frozenset({"monstro"}),
        "hunt.log.reload": _NONE,
        "hunt.log.exausto": _NONE,
        "hunt.log.heal": frozenset({"cura"}),
        "hunt.log.melody": frozenset({"melodia"}),
        "hunt.log.melody_bis": frozenset({"melodia"}),
        "hunt.log.melodia_ataque": _NONE,
        "hunt.log.melodia_defesa": _NONE,
        "hunt.log.melodia_cura": _NONE,
        "hunt.log.melodia_triplice": _NONE,
        "hunt.log.amplified": _NONE,
        "hunt.log.forced_axe": _NONE,
        "hunt.log.free_switch": _NONE,
        "hunt.log.perfect_block": _NONE,
        "hunt.log.extract": frozenset({"cor"}),
        "hunt.log.extract_green": frozenset({"cura"}),
        "hunt.end.victory": frozenset({"monstro", "turnos"}),
        "hunt.end.defeat": frozenset({"monstro"}),
        "hunt.end.gave_up": frozenset({"monstro"}),
        "hunt.end.paused": frozenset({"monstro"}),
        "hunt.end.expired": frozenset({"monstro"}),
        "hunt.summary.title_victory": _NONE,
        "hunt.summary.title_defeat": _NONE,
        "hunt.summary.title_gave_up": _NONE,
        "hunt.summary.title_expired": _NONE,
        "hunt.summary.subtitle": frozenset({"monstro", "estrelas", "nivel", "turnos"}),
        "hunt.summary.turn_one": frozenset({"n"}),
        "hunt.summary.turn_many": frozenset({"n"}),
        "hunt.summary.drops_title": _NONE,
        "hunt.summary.drop": frozenset({"nome", "quantidade", "nivel"}),
        "hunt.summary.drop_icons": frozenset({"icones", "nome", "quantidade"}),
        "hunt.summary.no_drops": _NONE,
        "hunt.summary.hunter_xp": frozenset({"xp"}),
        "hunt.summary.hunter_bar": frozenset({"barra", "nivel", "atual", "proximo"}),
        "hunt.summary.level_up": frozenset({"icone", "nivel"}),
        "hunt.summary.social_xp": frozenset({"xp"}),
        "hunt.summary.item": frozenset({"nome", "quantidade"}),
        "hunt.summary.item_icon": frozenset({"icone", "quantidade"}),
        "hunt.summary.items_used": frozenset({"itens"}),
        "hunt.summary.cooldown": frozenset({"quando"}),
        "hunt.summary.closing": frozenset({"quando"}),
        "hunt.errors.hunt_active": _NONE,
        "hunt.errors.tier_locked": frozenset({"tier"}),
        "hunt.errors.level_low": frozenset({"nivel"}),
        "hunt.errors.no_monsters": _NONE,
        "hunt.errors.no_gear": _NONE,
        "hunt.errors.hunt_over": _NONE,
        "hunt.errors.no_hunt": _NONE,
        "hunt.errors.unknown_region": _NONE,
        "hunt.errors.cooldown": frozenset({"quando"}),
        "hunt.errors.invalid_tier": _NONE,
        "hunt.errors.not_your_hunt": _NONE,
        "hunt.errors.action_invalid": _NONE,
        # camp.toml
        "camp.menu.title": _NONE,
        "camp.menu.subtitle": frozenset({"nivel", "regioes"}),
        "camp.menu.balance": frozenset({"moeda", "carteira", "banco"}),
        "camp.menu.prompt": _NONE,
        "camp.menu.button_forge": _NONE,
        "camp.menu.button_shop": _NONE,
        "camp.menu.button_sell": _NONE,
        "camp.menu.button_bot_shop": _NONE,
        "camp.menu.button_market": _NONE,
        "camp.menu.button_palicos": _NONE,
        "camp.menu.soon": frozenset({"nome"}),
        "camp.menu.button_back": _NONE,
        "camp.menu.expired": _NONE,
        "camp.forge.title": frozenset({"icone"}),
        "camp.forge.monster_placeholder": _NONE,
        "camp.forge.monster_option": frozenset({"tier", "ranks"}),
        "camp.forge.item_placeholder": _NONE,
        "camp.forge.weapons": _NONE,
        "camp.forge.armor": _NONE,
        "camp.forge.pick_monster": _NONE,
        "camp.forge.none": _NONE,
        "camp.forge.pick_item": _NONE,
        "camp.forge.none_kind": _NONE,
        "camp.forge.option_craft": frozenset({"marca", "nome", "rank"}),
        "camp.forge.option_upgrade": frozenset({"marca", "antes", "depois"}),
        "camp.forge.option_description": frozenset({"tipo", "custo", "pronto"}),
        "camp.forge.ready": _NONE,
        "camp.forge.armor_type": _NONE,
        "camp.forge.card_craft": frozenset({"icone", "nome", "tipo", "rank", "rank_jogo"}),
        "camp.forge.card_upgrade": frozenset({"icone", "antes", "depois", "tipo", "estado"}),
        "camp.forge.equipped_weapon": _NONE,
        "camp.forge.equipped_armor": _NONE,
        "camp.forge.power": frozenset({"icone", "antes", "depois", "diferenca"}),
        "camp.forge.hp": frozenset({"icone", "antes", "depois", "diferenca"}),
        "camp.forge.defense": frozenset({"icone", "antes", "depois", "diferenca"}),
        "camp.forge.power_new": frozenset({"icone", "depois"}),
        "camp.forge.attribute": frozenset({"atributo"}),
        "camp.forge.no_attribute": _NONE,
        "camp.forge.resists": frozenset({"lista"}),
        "camp.forge.weak": frozenset({"lista"}),
        "camp.forge.no_resists": _NONE,
        "camp.forge.material_ok": frozenset({"marca", "icones", "nome", "tem", "precisa", "faltam"}),
        "camp.forge.material_missing": frozenset({"marca", "icones", "nome", "tem", "precisa", "faltam"}),
        "camp.forge.cost_wallet": frozenset({"custo", "faltam"}),
        "camp.forge.cost_bank": frozenset({"custo", "faltam"}),
        "camp.forge.cost_both": frozenset({"custo", "faltam"}),
        "camp.forge.cost_missing": frozenset({"custo", "faltam", "marca"}),
        "camp.forge.upgrade_note": frozenset({"rank", "receita", "custo"}),
        "camp.forge.recipe_item": frozenset({"quantidade", "nome"}),
        "camp.forge.recipe_and": _NONE,
        "camp.forge.craft_note": _NONE,
        "camp.forge.mode_rank": frozenset({"rank"}),
        "camp.forge.mode_upgrade": _NONE,
        "camp.forge.button_craft": frozenset({"custo"}),
        "camp.forge.button_upgrade": frozenset({"custo"}),
        "camp.forge.done_craft": frozenset({"icone", "nome", "rank"}),
        "camp.forge.done_upgrade": frozenset({"icone", "antes", "depois"}),
        "camp.forge.page": frozenset({"pagina", "paginas"}),
        "camp.quantity.plus_1": _NONE,
        "camp.quantity.plus_5": _NONE,
        "camp.quantity.plus_10": _NONE,
        "camp.quantity.all": _NONE,
        "camp.quantity.clear": _NONE,
        "camp.shop.title": frozenset({"icone"}),
        "camp.shop.line": frozenset({"icone", "nome", "preco", "tem"}),
        "camp.shop.placeholder": _NONE,
        "camp.shop.option": frozenset({"nome", "preco"}),
        "camp.shop.option_description": frozenset({"tem", "limite"}),
        "camp.shop.pick": _NONE,
        "camp.shop.pick_quantity": _NONE,
        "camp.shop.summary": frozenset({"quantidade", "nome", "total", "fica"}),
        "camp.shop.missing": frozenset({"icone", "faltam"}),
        "camp.shop.note": frozenset({"limite", "nome"}),
        "camp.shop.button": frozenset({"total"}),
        "camp.shop.done": frozenset({"icone", "quantidade", "nome", "total", "tem"}),
        "camp.sell.title": frozenset({"icone"}),
        "camp.sell.materials": _NONE,
        "camp.sell.equipment": _NONE,
        "camp.sell.placeholder": _NONE,
        "camp.sell.pick": _NONE,
        "camp.sell.pick_quantity": _NONE,
        "camp.sell.empty_materials": _NONE,
        "camp.sell.empty_equipment": _NONE,
        "camp.sell.note": _NONE,
        "camp.sell.note_equipment": _NONE,
        "camp.sell.option_material": frozenset({"nome", "tem", "rank"}),
        "camp.sell.option_equipment": frozenset({"nome", "tem", "rank"}),
        "camp.sell.option_material_description": frozenset({"preco", "nivel", "tipo"}),
        "camp.sell.option_equipment_description": frozenset({"preco", "nivel", "tipo"}),
        "camp.sell.summary": frozenset({"quantidade", "nome", "total"}),
        "camp.sell.button": frozenset({"total"}),
        "camp.sell.done": frozenset({"icone", "quantidade", "nome", "total"}),
        "camp.sell.page": frozenset({"pagina", "paginas"}),
        "camp.errors.camp_bad_quantity": frozenset({"maximo"}),
        "camp.errors.camp_not_enough": frozenset({"nome", "tem"}),
        "camp.errors.camp_cannot_sell": _NONE,
        "camp.bot_shop.title": frozenset({"icone"}),
        "camp.bot_shop.reset": frozenset({"quando"}),
        "camp.bot_shop.materials": _NONE,
        "camp.bot_shop.equipment": _NONE,
        "camp.bot_shop.placeholder": _NONE,
        "camp.bot_shop.pick": _NONE,
        "camp.bot_shop.pick_quantity": _NONE,
        "camp.bot_shop.empty": _NONE,
        "camp.bot_shop.note": _NONE,
        "camp.bot_shop.option_material": frozenset({"nome", "disponivel", "rank"}),
        "camp.bot_shop.option_equipment": frozenset({"nome", "disponivel", "rank"}),
        "camp.bot_shop.option_material_description": frozenset({"preco", "nivel", "tipo"}),
        "camp.bot_shop.option_equipment_description": frozenset({"preco", "nivel", "tipo"}),
        "camp.bot_shop.summary": frozenset({"quantidade", "nome", "total"}),
        "camp.bot_shop.missing": frozenset({"icone", "faltam"}),
        "camp.bot_shop.button": frozenset({"total"}),
        "camp.bot_shop.done": frozenset({"icone", "quantidade", "nome", "total"}),
        "camp.bot_shop.page": frozenset({"pagina", "paginas"}),
        "camp.errors.bot_shop_gone": _NONE,
        "camp.errors.bot_shop_not_enough": frozenset({"nome", "tem"}),
        "camp.errors.title": _NONE,
        "camp.errors.forge_unknown": _NONE,
        "camp.errors.forge_nothing_to_upgrade": _NONE,
        "camp.errors.forge_no_materials": frozenset({"nome", "faltam"}),
        "camp.errors.forge_no_cp": frozenset({"preco", "faltam"}),
        "hunt.moves.sword_and_shield.corte_rapido": _NONE,
        "hunt.moves.sword_and_shield.golpe_de_escudo": _NONE,
        "hunt.moves.sword_and_shield.corte_elemental": _NONE,
        "hunt.moves.sword_and_shield.salto_cortante": _NONE,
        "hunt.moves.sword_and_shield.especial": _NONE,
        "hunt.moves.great_sword.corte_vertical": _NONE,
        "hunt.moves.great_sword.investida_de_ombro": _NONE,
        "hunt.moves.great_sword.corte_largo": _NONE,
        "hunt.moves.great_sword.corte_carregado": _NONE,
        "hunt.moves.great_sword.especial": _NONE,
        "hunt.moves.long_sword.corte_vertical": _NONE,
        "hunt.moves.long_sword.estocada": _NONE,
        "hunt.moves.long_sword.corte_espiritual": _NONE,
        "hunt.moves.long_sword.giro_espiritual": _NONE,
        "hunt.moves.long_sword.especial": _NONE,
        "hunt.moves.dual_blades.corte_duplo": _NONE,
        "hunt.moves.dual_blades.giro_de_laminas": _NONE,
        "hunt.moves.dual_blades.modo_demonio": _NONE,
        "hunt.moves.dual_blades.danca_das_laminas": _NONE,
        "hunt.moves.dual_blades.especial": _NONE,
        "hunt.moves.hammer.pancada": _NONE,
        "hunt.moves.hammer.carregar": _NONE,
        "hunt.moves.hammer.golpe_carregado": _NONE,
        "hunt.moves.hammer.giro_do_martelo": _NONE,
        "hunt.moves.hammer.especial": _NONE,
        "hunt.moves.hunting_horn.golpe_esquerdo": _NONE,
        "hunt.moves.hunting_horn.golpe_direito": _NONE,
        "hunt.moves.hunting_horn.batida_dupla": _NONE,
        "hunt.moves.hunting_horn.bolha_de_eco": _NONE,
        "hunt.moves.hunting_horn.recital_ataque": _NONE,
        "hunt.moves.hunting_horn.recital_defesa": _NONE,
        "hunt.moves.hunting_horn.recital_cura": _NONE,
        "hunt.moves.hunting_horn.recital_triplice": _NONE,
        "hunt.moves.lance.estocada_tripla": _NONE,
        "hunt.moves.lance.estocada_elemental": _NONE,
        "hunt.moves.lance.guarda_poderosa": _NONE,
        "hunt.moves.lance.investida": _NONE,
        "hunt.moves.lance.especial": _NONE,
        "hunt.moves.gunlance.estocada_com_disparo": _NONE,
        "hunt.moves.gunlance.disparo_carregado": _NONE,
        "hunt.moves.gunlance.rajada_total": _NONE,
        "hunt.moves.gunlance.recarga_com_guarda": _NONE,
        "hunt.moves.gunlance.especial": _NONE,
        "hunt.moves.switch_axe.corte_vertical": _NONE,
        "hunt.moves.switch_axe.golpe_largo": _NONE,
        "hunt.moves.switch_axe.giro_selvagem": _NONE,
        "hunt.moves.switch_axe.transformacao_espada": _NONE,
        "hunt.moves.switch_axe.corte_duplo": _NONE,
        "hunt.moves.switch_axe.corte_do_frasco": _NONE,
        "hunt.moves.switch_axe.corte_ascendente": _NONE,
        "hunt.moves.switch_axe.transformacao_machado": _NONE,
        "hunt.moves.switch_axe.trocar_modo": _NONE,
        "hunt.moves.switch_axe.especial": _NONE,
        "hunt.moves.charge_blade.corte_rapido": _NONE,
        "hunt.moves.charge_blade.corte_elemental": _NONE,
        "hunt.moves.charge_blade.golpe_de_escudo": _NONE,
        "hunt.moves.charge_blade.corte_descendente": _NONE,
        "hunt.moves.charge_blade.golpe_de_machado": _NONE,
        "hunt.moves.charge_blade.golpe_duplo": _NONE,
        "hunt.moves.charge_blade.golpe_elemental": _NONE,
        "hunt.moves.charge_blade.investida_de_machado": _NONE,
        "hunt.moves.charge_blade.trocar_modo": _NONE,
        "hunt.moves.charge_blade.especial_espada": _NONE,
        "hunt.moves.charge_blade.especial_machado": _NONE,
        "hunt.moves.insect_glaive.corte_duplo": _NONE,
        "hunt.moves.insect_glaive.lancar_kinsect": _NONE,
        "hunt.moves.insect_glaive.salto_aereo": _NONE,
        "hunt.moves.insect_glaive.corte_elemental": _NONE,
        "hunt.moves.insect_glaive.especial": _NONE,
        "hunt.moves.light_bowgun.municao_normal": _NONE,
        "hunt.moves.light_bowgun.municao_perfurante": _NONE,
        "hunt.moves.light_bowgun.municao_elemental": _NONE,
        "hunt.moves.light_bowgun.recarga_evasiva": _NONE,
        "hunt.moves.light_bowgun.especial": _NONE,
        "hunt.moves.heavy_bowgun.municao_pesada": _NONE,
        "hunt.moves.heavy_bowgun.municao_perfurante": _NONE,
        "hunt.moves.heavy_bowgun.municao_fragmentacao": _NONE,
        "hunt.moves.heavy_bowgun.apoiar": _NONE,
        "hunt.moves.heavy_bowgun.especial": _NONE,
        "hunt.moves.bow.disparo_carregado": _NONE,
        "hunt.moves.bow.chuva_de_flechas": _NONE,
        "hunt.moves.bow.disparo_rapido": _NONE,
        "hunt.moves.bow.revestir_poder": _NONE,
        "hunt.moves.bow.revestir_curto_alcance": _NONE,
        "hunt.moves.bow.revestir_veneno": _NONE,
        "hunt.moves.bow.revestir_paralisia": _NONE,
        "hunt.moves.bow.revestir_sono": _NONE,
        "hunt.moves.bow.revestir_explosão": _NONE,
        "hunt.moves.bow.especial": _NONE,
        "hunt.coatings.poder": _NONE,
        "hunt.coatings.curto_alcance": _NONE,
        "hunt.coatings.veneno": _NONE,
        "hunt.coatings.paralisia": _NONE,
        "hunt.coatings.sono": _NONE,
        "hunt.coatings.explosão": _NONE,
    }
)

LIMITS: dict[str, int] = {
    "profile.bio.modal_title": 45,
    "profile.bio.input_label": 45,
    "profile.bio.input_placeholder": 100,
    # Botões: até 80. Menus: até 150.
    "shop.home.back": 80,
    "titles.shop.category": 80,
    "titles.confirm.confirm": 80,
    "titles.confirm.cancel": 80,
    "titles.shop.select_placeholder": 150,
    "titles.shop.select_empty": 150,
    "colors.shop.category": 80,
    "colors.shop.custom_button": 80,
    "colors.confirm.confirm": 80,
    "colors.confirm.cancel": 80,
    "colors.shop.select_placeholder": 150,
    "colors.shop.select_empty": 150,
    "colors.custom_modal.title": 45,
    "colors.custom_modal.code_label": 45,
    "colors.custom_modal.name_label": 45,
    "colors.custom_modal.code_placeholder": 100,
    "colors.custom_modal.name_placeholder": 100,
    "casino.pool.modal_title": 45,
    "casino.pool.question_label": 45,
    "casino.pool.options_label": 45,
    "casino.pool.question_placeholder": 100,
    "casino.pool.options_placeholder": 100,
    "casino.pool.button_close": 80,
    "casino.pool.button_result": 80,
    "casino.pool.button_cancel": 80,
    "casino.pool.result_placeholder": 150,
    "casino.amount.number_low": 150,
    "casino.amount.number_high": 150,
    # Monster Hunting: botões até 80, menus até 150, descrição de opção até 100.
    "hunting.create.select_placeholder": 150,
    "hunting.create.option_description": 100,
    "hunting.create.confirm": 80,
    "hunting.create.cancel": 80,
    "hunting.sheet.button_inventory": 80,
    "hunting.sheet.button_bag": 80,
    "hunting.sheet.button_guide": 80,
    "hunting.guide.tab_overview": 80,
    "hunting.guide.tab_moves": 80,
    "hunting.guide.tab_special": 80,
    "hunting.guide.select_placeholder": 150,
    **{key: 80 for key in (
        "hunt.buttons.attack", "hunt.buttons.block", "hunt.buttons.dodge", "hunt.buttons.item",
        "hunt.buttons.pause", "hunt.buttons.giveup", "hunt.buttons.giveup_confirm", "hunt.buttons.back",
    )},
    "hunting.inventory.equip_placeholder": 150,
    "hunting.bag.select_placeholder": 150,
    "hunting.bag.button_minus": 80,
    "hunting.bag.button_plus": 80,
    "hunting.bag.button_max": 80,
    "hunting.bag.button_clear": 80,
    "hunting.errors.no_hunter_button": 80,
}
