import bcrypt

MIN_PASSWORD_LENGTH = 10
MAX_PASSWORD_BYTES = 72


def validate_password(password: str) -> None:
    password_bytes = password.encode("utf-8")
    if len(password) < MIN_PASSWORD_LENGTH:
        raise ValueError("Пароль должен содержать не менее 10 символов.")
    if len(password_bytes) > MAX_PASSWORD_BYTES:
        raise ValueError("Пароль не должен превышать 72 байта в кодировке UTF-8.")


def hash_password(password: str) -> str:
    validate_password(password)
    password_hash = bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt())
    return password_hash.decode("ascii")


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(
            password.encode("utf-8"), password_hash.encode("ascii")
        )
    except (ValueError, UnicodeEncodeError):
        return False
