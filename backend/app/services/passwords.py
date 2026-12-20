"""Password policy."""

from __future__ import annotations

from app.core.config import Settings
from app.core.errors import AppError

_MAX_LENGTH = 128


def validate_password(password: str, username: str, settings: Settings) -> None:
    """Raise a friendly error if the password is too weak."""
    problems: list[str] = []
    if len(password) < settings.password_min_length:
        problems.append(f"at least {settings.password_min_length} characters")
    if len(password) > _MAX_LENGTH:
        problems.append(f"no more than {_MAX_LENGTH} characters")
    if password.isdigit():
        problems.append("more than just numbers")
    if len(set(password)) < 4:
        problems.append("a bit more variety")
    if username and username.lower() in password.lower():
        problems.append("not to contain the username")
    if problems:
        raise AppError(
            "Please choose a stronger password: " + ", ".join(problems) + ".",
            code="weak_password",
            status_code=422,
        )
