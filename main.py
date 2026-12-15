import asyncio
import logging
import platform
import re
import time
from datetime import timedelta
from pathlib import Path
from getpass import getpass

import psutil
from aiogram import Bot, Dispatcher
from aiogram.filters import Command, CommandStart
from aiogram.types import Message
from wakeonlan import send_magic_packet

from findtoken import TokenEncryptor

dp = Dispatcher()
TOKEN_FILE = Path("token.encrypt")
START_TIME = time.monotonic()

ALLOWED_ID = 5215785810
LAPTOP_MAC = "40:c2:ba:b2:04:d8"
# Укажи IP или hostname машины/телефона для замера пинга (None — если пинговать не нужно)
TARGET_HOST: str | None = None


def _format_battery() -> str:
    bat = psutil.sensors_battery()
    if bat is None:
        return "н/д (нет датчика)"
    plug = "зарядка" if bat.power_plugged else "батарея"
    pct = f"{bat.percent:.0f}%" if bat.percent is not None else "н/д"
    if not bat.power_plugged and bat.secsleft not in (
        psutil.POWER_TIME_UNLIMITED,
        psutil.POWER_TIME_UNKNOWN,
        None,
    ):
        return f"{pct} ({plug}, ~{timedelta(seconds=int(bat.secsleft))})"
    return f"{pct} ({plug})"


def _format_cpu_temps() -> str:
    if not hasattr(psutil, "sensors_temperatures"):
        return "н/д"
    temps = psutil.sensors_temperatures() or {}
    if not temps:
        return "н/д"

    priority_keys = ("coretemp", "k10temp", "zenpower", "cpu_thermal", "acpitz")
    selected: list[str] = []

    for key in priority_keys:
        if key in temps and temps[key]:
            for entry in temps[key][:4]:
                if entry.current is not None:
                    label = entry.label or key
                    selected.append(f"{label}: {entry.current:.1f}°C")
            if selected:
                break

    if not selected:
        for name, entries in temps.items():
            for entry in entries[:3]:
                if entry.current is not None:
                    label = entry.label or name
                    selected.append(f"{label}: {entry.current:.1f}°C")
            if selected:
                break

    return ", ".join(selected) if selected else "н/д"


def _format_per_core_cpu() -> tuple[float, str]:
    per_core = psutil.cpu_percent(interval=0.2, percpu=True)
    if not per_core:
        return 0.0, "н/д"
    avg_load = sum(per_core) / len(per_core)
    cores_str = " | ".join(f"C{i}:{val:.0f}%" for i, val in enumerate(per_core))
    return avg_load, cores_str


async def _measure_ping(host: str | None) -> str:
    if not host:
        return "не задан (TARGET_HOST)"

    system = platform.system().lower()
    if system == "windows":
        cmd = ["ping", "-n", "2", "-w", "1500", host]
    else:
        cmd = ["ping", "-c", "2", "-W", "2", host]

    try:
        proc = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        stdout, _ = await asyncio.wait_for(proc.communicate(), timeout=5.0)
    except asyncio.TimeoutError:
        return f"{host} — таймаут"
    except OSError as err:
        return f"{host} — ошибка ({err})"

    out = stdout.decode("utf-8", errors="ignore")
    if proc.returncode != 0:
        return f"{host} — недоступен"

    # Linux/macOS: rtt min/avg/max/mdev = 12.1/14.5/18.0/2.1 ms
    m_nix = re.search(r"=\s*[\d.]+/([\d.]+)/[\d.]+", out)
    if m_nix:
        return f"{host} — ~{m_nix.group(1)} мс"

    # Windows: Среднее = 14мсек или Average = 14ms
    m_win = re.search(r"(?:Среднее|Average)\s*=\s*(\d+)", out, re.IGNORECASE)
    if m_win:
        return f"{host} — ~{m_win.group(1)} мс"

    return f"{host} — доступен"


def _collect_system_stats() -> str:
    total_cpu, cores_line = _format_per_core_cpu()
    vm = psutil.virtual_memory()
    disk = psutil.disk_usage("/")
    uptime = str(timedelta(seconds=int(time.monotonic() - START_TIME)))
    temps_str = _format_cpu_temps()

    load_avg_str = ""
    if hasattr(psutil, "getloadavg"):
        l1, l5, l15 = psutil.getloadavg()
        load_avg_str = f" (LA: {l1:.2f} / {l5:.2f} / {l15:.2f})"

    lines = [
        f"🖥 <b>Хост:</b> {platform.node()} ({platform.system()} {platform.release()})",
        f"⏱ <b>Аптайм бота:</b> {uptime}",
        f"🔋 <b>Батарея:</b> {_format_battery()}",
        f"🌡 <b>Темп. CPU:</b> {temps_str}",
        f"⚙️ <b>CPU всего:</b> {total_cpu:.1f}%{load_avg_str}",
        f"🧩 <b>Ядра:</b> <code>{cores_line}</code>",
        f"🧠 <b>RAM:</b> {vm.used / (1024**3):.1f}/{vm.total / (1024**3):.1f} ГБ ({vm.percent:.0f}%)",
        f"💾 <b>Диск (/):</b> {disk.used / (1024**3):.1f}/{disk.total / (1024**3):.1f} ГБ ({disk.percent:.0f}%)",
    ]
    return "\n".join(lines)


@dp.message(CommandStart())
async def start(message: Message) -> None:
    await message.answer(f"Дарова {message.from_user.full_name}!")


@dp.message(Command("wol"))
async def wol_command(message: Message) -> None:
    if message.from_user.id != ALLOWED_ID:
        return

    send_magic_packet(LAPTOP_MAC)
    await message.answer("Magic packet отправлен 📡")


@dp.message(Command("status"))
async def status_command(message: Message) -> None:
    if not message.from_user or message.from_user.id != ALLOWED_ID:
        return

    stats_text, ping_text = await asyncio.gather(
        asyncio.to_thread(_collect_system_stats),
        _measure_ping(TARGET_HOST),
    )
    await message.answer(
        f"{stats_text}\n📡 <b>Пинг:</b> {ping_text}",
        parse_mode="HTML",
    )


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