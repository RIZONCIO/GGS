import secrets
import string


def remover_repetidos(s):
    resultado = ""
    for c in s:
        if c not in resultado:
            resultado += c
    return resultado


def generate_password(
    keyword="",
    custom_password=True,
    uppercase_var=True,
    lowercase_var=True,
    numbers_var=True,
    symbols_var=True,
    remove_duplicates=False,
    password_length=12,
):
    if not isinstance(password_length, int) or isinstance(password_length, bool):
        raise ValueError("O comprimento da senha deve ser um número inteiro.")
    if password_length < 1:
        raise ValueError("O comprimento da senha deve ser maior que zero.")

    if custom_password:
        allowed = []
        if uppercase_var:
            allowed.append(string.ascii_uppercase)
        if lowercase_var:
            allowed.append(string.ascii_lowercase)
        if numbers_var:
            allowed.append(string.digits)
        if symbols_var:
            allowed.append(string.punctuation)
        allowed_chars = "".join(allowed)
    else:
        allowed_chars = string.ascii_letters + string.digits + string.punctuation

    if not allowed_chars:
        raise ValueError("Selecione ao menos um conjunto de caracteres.")

    keyword = str(keyword or "")
    if len(keyword) > password_length:
        raise ValueError(
            "A palavra escolhida é maior que o comprimento definido. "
            "Aumente o comprimento ou encurte a palavra."
        )
    if keyword and password_length - len(keyword) < 2:
        raise ValueError(
            "A senha precisa ter ao menos um caractere aleatório antes e depois "
            "da palavra. Aumente o comprimento ou encurte a palavra."
        )

    if remove_duplicates:
        if len(set(keyword)) != len(keyword):
            raise ValueError(
                "A palavra escolhida contém caracteres repetidos. "
                "Escolha outra palavra ou desative a opção de não repetir."
            )
        available = [char for char in remover_repetidos(allowed_chars) if char not in keyword]
        random_length = password_length - len(keyword)
        if random_length > len(available):
            raise ValueError(
                "O comprimento solicitado excede os caracteres únicos disponíveis "
                "com a opção de não repetir caracteres."
            )

        selected = []
        pool = list(available)
        for _ in range(random_length):
            index = secrets.randbelow(len(pool))
            selected.append(pool.pop(index))
        random_part = "".join(selected)
        split_at = random_length // 2
        return f"{random_part[:split_at]}{keyword}{random_part[split_at:]}"

    random_length = password_length - len(keyword)
    random_part = "".join(secrets.choice(allowed_chars) for _ in range(random_length))
    split_at = random_length // 2
    return f"{random_part[:split_at]}{keyword}{random_part[split_at:]}"
