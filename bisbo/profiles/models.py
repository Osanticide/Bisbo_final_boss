"""Estrutura de dados do perfil."""

from dataclasses import dataclass, fields
from datetime import datetime
from decimal import Decimal
from typing import Any, Mapping


@dataclass(frozen=True, slots=True)
class Profile:
    user_id: int
    level: int
    xp: int
    bio: str
    color: int | None
    total_messages: int
    voice_seconds: int
    in_guild: bool
    wallet: Decimal
    bank: Decimal
    equipped_title: str | None
    created_at: datetime
    updated_at: datetime

    @classmethod
    def from_record(cls, record: Mapping[str, Any]) -> "Profile":
        return cls(**{field.name: record[field.name] for field in fields(cls)})
