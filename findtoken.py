import base64
from os import getenv

from cryptography.fernet import Fernet
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC


class TokenEncryptor:
    def __init__(self, password: str, salt: bytes = b"telegram-bots") -> None:
        kdf = PBKDF2HMAC(
            algorithm=hashes.SHA256(),
            length=32,
            iterations=480000,
            salt=salt,
        )
        key = base64.urlsafe_b64encode(kdf.derive(password.encode()))
        self._cipher = Fernet(key)

    def encrypt(self, token: str) -> str:
        return self._cipher.encrypt(token.encode()).decode()

    def decrypt(self, lock_token: str) -> str:
        return self._cipher.decrypt(lock_token.encode()).decode()

def main() -> None:
    password = getenv("FOR_BOT_TOKEN")
    token = getenv("BOT_TOKEN")

    if password is None or token is None:
        password = input("Пароль для токена: "); token = input("Сам токен: ")
    
    encrypted_token = TokenEncryptor(password).encrypt(token)
    print("Токен:", encrypted_token)

    decrypted_token = TokenEncryptor(password).decrypt(encrypted_token)
    print("Токен:", decrypted_token)


if __name__ == "__main__":
    main()
