"""Cryptographically secure Qt password generation and entropy estimates."""

import math
import secrets
import string


CHARACTER_SETS = {
    "uppercase": string.ascii_uppercase,
    "lowercase": string.ascii_lowercase,
    "numbers": string.digits,
    "symbols": string.punctuation,
}

MIN_PASSWORD_LENGTH = 8
MAX_PASSWORD_LENGTH = 128


def _character_pool(
    uppercase: bool,
    lowercase: bool,
    numbers: bool,
    symbols: bool,
    custom_password: bool = True,
) -> str:
    if not custom_password:
        return "".join(CHARACTER_SETS.values())
    return "".join(
        characters
        for enabled, characters in zip(
            (uppercase, lowercase, numbers, symbols),
            CHARACTER_SETS.values(),
        )
        if enabled
    )


def generate_password(
    length: int,
    *,
    keyword: str = "",
    uppercase: bool = True,
    lowercase: bool = True,
    numbers: bool = True,
    symbols: bool = True,
    custom_password: bool = True,
) -> str:
    """Generate an unbiased password using secrets.choice."""
    if isinstance(length, bool) or not isinstance(length, int):
        raise ValueError("O comprimento deve ser um número inteiro.")
    if not MIN_PASSWORD_LENGTH <= length <= MAX_PASSWORD_LENGTH:
        raise ValueError(
            f"O comprimento deve estar entre {MIN_PASSWORD_LENGTH} e "
            f"{MAX_PASSWORD_LENGTH} caracteres."
        )

    keyword = str(keyword or "")
    if len(keyword) > length:
        raise ValueError(
            "A palavra personalizada é maior que o comprimento definido."
        )
    random_length = length - len(keyword)
    if keyword and random_length < 2:
        raise ValueError(
            "A palavra personalizada precisa ter ao menos um caractere aleatório "
            "antes e depois dela."
        )

    pool = _character_pool(
        uppercase, lowercase, numbers, symbols, custom_password
    )
    if not pool:
        raise ValueError("Selecione ao menos um conjunto de caracteres.")

    random_part = "".join(secrets.choice(pool) for _ in range(random_length))
    if not keyword:
        return random_part

    split_at = secrets.randbelow(random_length - 1) + 1
    return f"{random_part[:split_at]}{keyword}{random_part[split_at:]}"


def estimate_entropy(
    length: int,
    *,
    keyword_length: int = 0,
    uppercase: bool = True,
    lowercase: bool = True,
    numbers: bool = True,
    symbols: bool = True,
    custom_password: bool = True,
) -> float | None:
    """Estimate only independent random characters; predictable words add 0 bits."""
    pool_size = len(
        _character_pool(
            uppercase, lowercase, numbers, symbols, custom_password
        )
    )
    random_length = length - keyword_length
    if pool_size < 1 or random_length < 0:
        return None
    if random_length == 0:
        return 0.0
    return random_length * math.log2(pool_size)


def strength_label(entropy_bits: float | None) -> str:
    """Return transparent heuristic bands; these are not NIST classifications."""
    if entropy_bits is None or entropy_bits < 40:
        return "Fraca"
    if entropy_bits < 60:
        return "Razoável"
    if entropy_bits < 80:
        return "Forte"
    return "Muito Forte"
