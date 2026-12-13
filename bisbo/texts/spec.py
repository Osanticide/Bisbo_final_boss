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

_COLOR_ERRORS = (
    "invalid_number", "invalid_hex", "invalid_name", "already_owned", "not_for_sale", "insufficient",
)
_ECO_KINDS = (
    "deposit", "withdraw", "transfer_out", "transfer_in", "fee", "admin_grant", "purchase",
    "sale", "job_pay", "reward",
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
}

# Tamanho máximo (em caracteres) que o Discord aceita em alguns textos.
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
}
