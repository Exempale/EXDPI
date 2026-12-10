# -*- coding: utf-8 -*-
"""Проверка целостности zapret-бандла: каждая стратегия должна ссылаться
только на файлы, которые реально лежат в бандле.

Гоняется в CI перед сборкой: если новая стратегия из апстрима ссылается
на фингерпринт, которого нет в bin/ — сборка падает сразу, а не у
пользователей с загадочным rc=1 (реальный кейс 3.2.0: ACTIVE_DISCORD_UDP.bin).

С 2.0.0 (ядро zapret2/winws2) стратегии кроме %BIN%/%LISTS% ссылаются на
%LUA% (lua-скрипты) и именованные блобы (blob=NAME): имя либо объявлено
инлайн (--blob=NAME:0xHEX), либо присвоено lua-кодом
(--lua-init="NAME=string.rep(...)"), либо замаплено в lua/blobs.lua на файл
в bin/, либо зашито в winws2.exe (fake_default_tls).
"""
import re
import sys
from pathlib import Path

# консоль CI на Windows в cp1252 — кириллический вывод падает UnicodeEncodeError
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

ROOT = Path(__file__).resolve().parent.parent
ZAPRET = ROOT / "resources" / "zapret"

BIN = ZAPRET / "bin"
LUA = ZAPRET / "lua"
LISTS = ZAPRET / "lists"

# Блоб-имена, зашитые в winws2.exe (не файлы и не --blob=... объявления)
BUILTIN_BLOBS = {"fake_default_tls"}

errors: list = []
file_refs: set = set()          # %BIN%/x.bin, %LISTS%/x.txt
lua_refs: set = set()           # %LUA%/x.lua
blob_refs: set = set()          # blob=NAME в lua-desync/payload
blob_inline: set = set()        # --blob=NAME:0x... объявления

for bat in ZAPRET.glob("general*.bat"):
    text = bat.read_text(encoding="utf-8", errors="replace")
    for m in re.findall(r'%BIN%[\\/]*([\w.\-]+\.(?:bin|txt))', text):
        file_refs.add(m)
    for m in re.findall(r'%LUA%[\\/]*([\w.\-]+\.lua)', text):
        lua_refs.add(m)
    for m in re.findall(r'\-\-blob=([\w]+):0x', text):
        blob_inline.add(m)
    # --lua-init="NAME=..." — блоб, созданный lua-кодом (не загрузка файла @)
    for m in re.findall(r'--lua-init="?([\w]+)=', text):
        blob_inline.add(m)
    for m in re.findall(r'(?<!\-)blob=([\w]+)', text):
        blob_refs.add(m)

# blobs.lua: NAME = "file.bin"
lua_blobs: dict = {}
blobs_lua = LUA / "blobs.lua"
if blobs_lua.is_file():
    for m in re.finditer(r'([\w]+)\s*=\s*"([\w.\-]+\.bin)"', blobs_lua.read_text(encoding="utf-8", errors="replace")):
        lua_blobs[m.group(1)] = m.group(2)
else:
    errors.append("lua/blobs.lua отсутствует (стратегии 2.0.0 без него не стартуют)")

have = {p.name for p in BIN.iterdir() if p.is_file()}
have |= {p.name for p in LISTS.iterdir() if p.is_file()}

missing = sorted(n for n in file_refs if n not in have)
if missing:
    for name in missing:
        errors.append(f"файл из стратегии отсутствует: {name}")

missing_lua = sorted(n for n in lua_refs if n not in {p.name for p in LUA.iterdir() if p.is_file()})
if missing_lua:
    for name in missing_lua:
        errors.append(f"lua-скрипт из стратегии отсутствует: {name}")

for name in sorted(blob_refs):
    if name in blob_inline or name in BUILTIN_BLOBS:
        continue
    fname = lua_blobs.get(name)
    if fname is None:
        errors.append(f"блоб '{name}' не объявлен ни инлайн, ни в blobs.lua")
    elif fname not in have:
        errors.append(f"блоб '{name}' → {fname}, файла нет в bin/")

for exe in ("winws.exe", "winws2.exe", "WinDivert.dll", "WinDivert64.sys", "cygwin1.dll"):
    if not (BIN / exe).is_file():
        errors.append(f"ядро/драйвер отсутствует в bin/: {exe}")

if errors:
    print("ОШИБКА: бандл zapret неполный:")
    for e in errors:
        print("  -", e)
    print("Докладите недостающее в resources/zapret/ из бандла апстрима.")
    sys.exit(1)

print(f"bundle OK: {len(file_refs)} файлов, {len(lua_refs)} lua, "
      f"{len(blob_refs)} блобов ({len(lua_blobs)} в blobs.lua), оба ядра на месте")
