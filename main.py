import asyncio
import logging
from pathlib import Path
from getpass import getpass
from wakeonlan import send_magic_packet

from aiogram import Bot, Dispatcher
from aiogram.filters import Command, CommandStart
from aiogram.types import Message

from findtoken import TokenEncryptor

dp = Dispatcher()
TOKEN_FILE = Path("token.encrypt")

ALLOWED_ID = 5215785810
LAPTOP_MAC = "40:c2:ba:b2:04:d8"  # MAC проводной карты

@dp.message(CommandStart())
async def start(message: Message) -> None:
    await message.answer(f"Дарова {message.from_user.full_name}!")

@dp.message(Command("wol"))
async def wol_command(message: Message) -> None:
    if message.from_user.id != ALLOWED_ID:
        return

    send_magic_packet(LAPTOP_MAC)
    await message.answer("Magic packet отправлен 📡")


@dp.message(Command("help"))
async def help_command(message: Message) -> None:
    if message.from_user.id != ALLOWED_ID:
        return

    await message.answer(
        "/help - помощь по командам\n"
        "/status - статус машины: заряд телефона, температура процессора, пинг до устройства от серверов Telegram\n"
        "/wol - поднять основную машину по LAN\n"
        "/schedule - запустить машину в конкретное время и дату"
    )
async def main() -> None:
    token: str | None = None

    if TOKEN_FILE.exists() and _confirm("Запускать по старому родной?"):
        password = getpass("Пароль для дешифрования токена: ")
        encrypted_token = TOKEN_FILE.read_text(encoding="utf-8")
        token = TokenEncryptor(password).decrypt(encrypted_token)

    if token is None:
        token = getpass("Родной, введи токен бота: ")

    if _confirm("Сохранить родной?"):
        password = getpass("Пароль для шифрования токена: ")
        encrypted_token = TokenEncryptor(password).encrypt(token)
        TOKEN_FILE.write_text(encrypted_token, encoding="utf-8")

    bot = Bot(token)
    await dp.start_polling(bot)


def _confirm(prompt: str) -> bool:
    answer = input(f"{prompt}\nInput:\t").strip().lower()
    return answer in {"y", "yes", "д", "да"}


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    asyncio.run(main())