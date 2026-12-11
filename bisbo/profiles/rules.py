"""Regras do perfil que não dependem do Discord (fáceis de testar)."""


def can_have_profile(*, is_bot: bool, user_id: int, bot_user_id: int) -> bool:
    """Bots não têm perfil, com exceção do próprio Bisbo Final Boss."""

    return not is_bot or user_id == bot_user_id


def counts_activity(*, is_bot: bool) -> bool:
    """Só membros humanos somam estatísticas (mensagens, tempo em call)."""

    return not is_bot


def is_countable_message(*, content: str, attachment_count: int, is_regular: bool) -> bool:
    """Mensagem válida, como no Bisbo: tem texto ou anexo.

    is_regular deve ser False para mensagens de sistema do Discord
    (entrou no servidor, impulso, fixou mensagem...), que não contam.
    """

    if not is_regular:
        return False

    return bool(content.strip()) or attachment_count > 0


# --- bio ---------------------------------------------------------------------

BIO_MAX_LENGTH = 100


class BioTooLongError(ValueError):
    """Bio acima do limite de caracteres."""


def normalize_bio(text: str) -> str:
    """Limpa espaços nas pontas e valida o tamanho. Vazio = sem bio.

    Quebras de linha, links e formatação do Discord são permitidos.
    """

    bio = text.strip()
    if len(bio) > BIO_MAX_LENGTH:
        raise BioTooLongError(f"A bio pode ter no máximo {BIO_MAX_LENGTH} caracteres.")
    return bio
