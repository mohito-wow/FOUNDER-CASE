import os
import json
import random
import sqlite3
import asyncio
from datetime import datetime
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse
from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import CommandStart
from aiogram.types import WebAppInfo, InlineKeyboardMarkup, InlineKeyboardButton, LabeledPrice, PreCheckoutQuery

BOT_TOKEN = os.getenv("BOT_TOKEN", "ВСТАВЬТЕ_ВАШ_ТОКЕН_БОТА")
ADMIN_ID = int(os.getenv("ADMIN_ID", "1840933144"))
MANAGER_USERNAME = os.getenv("MANAGER_USERNAME", "PayBot_support").replace("@", "")
WEBAPP_URL = os.getenv("RENDER_EXTERNAL_URL", "https://onrender.com")

# Курсы валют
UC_RATE_RUB = 1.4      # 1 UC = 1.4 рубля
STAR_RATE_RUB = 1.3    # 1 Star = 1.3 рубля

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()
app = FastAPI()

BOT_USERNAME = ""

# База данных SQLite
conn = sqlite3.connect("founder_case.db", check_same_thread=False)
cursor = conn.cursor()

cursor.execute("""
CREATE TABLE IF NOT EXISTS users (
    user_id INTEGER PRIMARY KEY,
    username TEXT,
    balance REAL DEFAULT 20.0,
    ref_by INTEGER DEFAULT 0,
    ref_count INTEGER DEFAULT 0,
    ref_earned REAL DEFAULT 0.0
)
""")

cursor.execute("""
CREATE TABLE IF NOT EXISTS inventory (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER,
    skin_id TEXT,
    name TEXT,
    rarity TEXT,
    price_uc REAL,
    img TEXT,
    status TEXT DEFAULT 'active'
)
""")
conn.commit()

# База скинов (дорогие и олд вещи PUBG Mobile)
SKINS = [
    {"id": "p250_sand", "name": "P92 «Песчаная буря»", "rarity": "common", "price_uc": 15, "img": "🔫"},
    {"id": "ump_carbon", "name": "UMP45 «Карбон»", "rarity": "common", "price_uc": 35, "img": "🔫"},
    {"id": "kar98_gold", "name": "Kar98K «Золотой дракон»", "rarity": "rare", "price_uc": 120, "img": "🎯"},
    {"id": "akm_hell", "name": "AKM «Адское пламя» (Old)", "rarity": "epic", "price_uc": 450, "img": "🔥"},
    {"id": "m416_tech", "name": "M416 «Техноядро»", "rarity": "epic", "price_uc": 680, "img": "⚡"},
    {"id": "set_mummy", "name": "Костюм «Мумия» (Олд Сет)", "rarity": "mythic", "price_uc": 1850, "img": "🧟"},
    {"id": "m416_glacier", "name": "M416 «Ледник» (Фулл)", "rarity": "mythic", "price_uc": 2400, "img": "❄️"},
    {"id": "m416_fool", "name": "M416 «Шут» (Old 4 Season)", "rarity": "legendary", "price_uc": 3600, "img": "🃏"},
    {"id": "x_raven", "name": "Костюм-X «Кровавый Ворон»", "rarity": "legendary", "price_uc": 4900, "img": "🦅"},
    {"id": "x_poseidon", "name": "Костюм-X «Посейдон»", "rarity": "legendary", "price_uc": 5500, "img": "🔱"},
    {"id": "old_s2_mask", "name": "Маска и сет 2 Сезона (Олд)", "rarity": "legendary", "price_uc": 7200, "img": "👑"}
]

SKINS_MAP = {s["id"]: s for s in SKINS}

# Кейсы на разные шансы
CASES = [
    {
        "id": "starter",
        "name": "СТАРТОВЫЙ ПАК",
        "price_uc": 20,
        "badge": "ХИТ",
        "img": "📦",
        "items": [
            {"skin_id": "p250_sand", "weight": 65},
            {"skin_id": "ump_carbon", "weight": 25},
            {"skin_id": "kar98_gold", "weight": 8},
            {"skin_id": "akm_hell", "weight": 2}
        ]
    },
    {
        "id": "glacier_hunt",
        "name": "ОХОТА ЗА ЛЕДНИКОМ",
        "price_uc": 149,
        "badge": "ТОП ШАНС",
        "img": "❄️",
        "items": [
            {"skin_id": "ump_carbon", "weight": 45},
            {"skin_id": "kar98_gold", "weight": 35},
            {"skin_id": "m416_tech", "weight": 14},
            {"skin_id": "m416_glacier", "weight": 6}
        ]
    },
    {
        "id": "old_seasons",
        "name": "ОЛД ЛЕГЕНДЫ (2–6 СЕЗОН)",
        "price_uc": 390,
        "badge": "OLD RARE",
        "img": "👑",
        "items": [
            {"skin_id": "kar98_gold", "weight": 40},
            {"skin_id": "akm_hell", "weight": 35},
            {"skin_id": "set_mummy", "weight": 15},
            {"skin_id": "m416_fool", "weight": 7},
            {"skin_id": "old_s2_mask", "weight": 3}
        ]
    },
    {
        "id": "x_suits",
        "name": "КОСТЮМЫ-X ЭЛИТА",
        "price_uc": 790,
        "badge": "MYTHIC",
        "img": "🦅",
        "items": [
            {"skin_id": "m416_tech", "weight": 45},
            {"skin_id": "set_mummy", "weight": 30},
            {"skin_id": "m416_glacier", "weight": 15},
            {"skin_id": "x_raven", "weight": 6},
            {"skin_id": "x_poseidon", "weight": 4}
        ]
    },
    {
        "id": "all_in_old",
        "name": "ОЛД ALL-IN (50/50)",
        "price_uc": 1990,
        "badge": "РИСК",
        "img": "💎",
        "items": [
            {"skin_id": "akm_hell", "weight": 50},
            {"skin_id": "m416_fool", "weight": 25},
            {"skin_id": "x_poseidon", "weight": 15},
            {"skin_id": "old_s2_mask", "weight": 10}
        ]
    }
]

live_drops = [
    {"user": "Alex_PUBG", "skin": "M416 «Ледник»", "img": "❄️"},
    {"user": "Killer777", "skin": "Костюм «Мумия»", "img": "🧟"},
    {"user": "Dima_Pro", "skin": "M416 «Шут»", "img": "🃏"}
]

def get_user(user_id: int, username: str = "Игрок", ref_by: int = 0):
    cursor.execute("SELECT user_id, username, balance, ref_by, ref_count, ref_earned FROM users WHERE user_id = ?", (user_id,))
    row = cursor.fetchone()
    is_new = False
    if not row:
        is_new = True
        cursor.execute(
            "INSERT INTO users (user_id, username, balance, ref_by) VALUES (?, ?, 20.0, ?)",
            (user_id, username, ref_by)
        )
        if ref_by and ref_by != user_id:
            cursor.execute("UPDATE users SET balance = balance + 5, ref_count = ref_count + 1, ref_earned = ref_earned + 5 WHERE user_id = ?", (ref_by,))
        conn.commit()
        cursor.execute("SELECT user_id, username, balance, ref_by, ref_count, ref_earned FROM users WHERE user_id = ?", (user_id,))
        row = cursor.fetchone()
    return {
        "user_id": row[0],
        "username": row[1],
        "balance": round(row[2], 2),
        "ref_by": row[3],
        "ref_count": row[4],
        "ref_earned": round(row[5], 2)
    }, is_new

def get_inventory(user_id: int):
    cursor.execute("SELECT id, skin_id, name, rarity, price_uc, img FROM inventory WHERE user_id = ? AND status = 'active' ORDER BY id DESC", (user_id,))
    return [
        {"id": r[0], "skin_id": r[1], "name": r[2], "rarity": r[3], "price_uc": r[4], "img": r[5]}
        for r in cursor.fetchall()
    ]

# Команды Telegram-бота
@dp.message(CommandStart())
async def cmd_start(message: types.Message):
    args = message.text.split()
    ref_by = 0
    if len(args) > 1 and args[1].startswith("ref_"):
        try:
            ref_by = int(args[1].replace("ref_", ""))
        except ValueError:
            ref_by = 0

    user, is_new = get_user(message.from_user.id, message.from_user.first_name or "Игрок", ref_by)
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔥 ОТКРЫТЬ FOUNDER CASE", web_app=WebAppInfo(url=WEBAPP_URL))]
    ])
    welcome = (
        f"👋 Привет, <b>{message.from_user.first_name}</b>!\n\n"
        f"🎁 Тебе начислен стартовый бонус <b>20 UC</b>.\n"
        f"Открывай кейсы PUBG со старыми легендарными скинами, прокачивай дроп в апгрейде и выводи UC на аккаунт или карту!"
    )
    await message.answer(welcome, parse_mode="HTML", reply_markup=kb)

# Подтверждение оплаты Telegram Stars
@dp.pre_checkout_query()
async def on_pre_checkout(pre_checkout_query: PreCheckoutQuery):
    await bot.answer_pre_checkout_query(pre_checkout_query.id, ok=True)

@dp.message(F.successful_payment)
async def on_successful_payment(message: types.Message):
    payload = message.successful_payment.invoice_payload
    stars_paid = message.successful_payment.total_amount
    # Расчёт по курсу: 1 Star = 1.3 RUB, 1 UC = 1.4 RUB
    rub_amount = stars_paid * STAR_RATE_RUB
    uc_to_add = round(rub_amount / UC_RATE_RUB, 2)

    user_id = message.from_user.id
    get_user(user_id, message.from_user.first_name or "Игрок")
    cursor.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?", (uc_to_add, user_id))
    conn.commit()

    await message.answer(
        f"✅ <b>Оплата прошла успешно!</b>\n"
        f"⭐ Оплачено: <b>{stars_paid} Stars</b> ({round(rub_amount, 2)} ₽)\n"
        f"💎 Начислено: <b>+{uc_to_add} UC</b>",
        parse_mode="HTML"
    )

# API для Mini App
@app.get("/", response_class=HTMLResponse)
async def index():
    with open("index.html", "r", encoding="utf-8") as f:
        html = f.read()
    html = html.replace("__SKINS_JSON__", json.dumps(SKINS, ensure_ascii=False))
    html = html.replace("__CASES_JSON__", json.dumps(CASES, ensure_ascii=False))
    html = html.replace("__MANAGER__", MANAGER_USERNAME)
    html = html.replace("__UC_RATE__", str(UC_RATE_RUB))
    html = html.replace("__STAR_RATE__", str(STAR_RATE_RUB))
    return HTMLResponse(content=html)

@app.get("/api/state/{user_id}")
async def api_state(user_id: int, username: str = "Игрок"):
    global BOT_USERNAME
    if not BOT_USERNAME:
        try:
            me = await bot.get_me()
            BOT_USERNAME = me.username
        except Exception:
            BOT_USERNAME = "FounderCaseBot"

    user, _ = get_user(user_id, username)
    inv = get_inventory(user_id)
    ref_link = f"https://t.me{BOT_USERNAME}?start=ref_{user_id}"
    return {
        "user": user,
        "inventory": inv,
        "online": random.randint(42, 89),
        "drops": live_drops[:10],
        "ref_link": ref_link
    }

@app.post("/api/create_stars_invoice")
async def api_create_stars_invoice(data: dict):
    user_id = int(data.get("user_id", 1))
    stars = int(data.get("stars", 100))
    if stars < 1:
        return JSONResponse({"ok": False, "error": "Минимум 1 звезда"})

    rub_amount = round(stars * STAR_RATE_RUB, 2)
    uc_amount = round(rub_amount / UC_RATE_RUB, 2)

    try:
        invoice_link = await bot.create_invoice_link(
            title=f"Пополнение {uc_amount} UC",
            description=f"Зачисление {uc_amount} UC на баланс FOUNDER CASE (1 UC = {cfg['uc_rate']} ₽, 1 ⭐ = {cfg['star_rate']} ₽)",
            payload=f"stars_{user_id}_{stars}",
            provider_token="",
            currency="XTR",
            prices=[LabeledPrice(label=f"{uc_amount} UC", amount=stars)]
        )
        return {"ok": True, "invoice_link": invoice_link, "uc_amount": uc_amount}
    except Exception as e:
        return JSONResponse({"ok": False, "error": str(e)})

@app.post("/api/open_case")
async def api_open_case(data: dict):
    cfg = get_config()
    skins_map = {s["id"]: s for s in cfg["skins"]}
    user_id = int(data.get("user_id", 1))
    case_id = data.get("case_id")
    case = next((c for c in cfg["cases"] if c["id"] == case_id), None)
    if not case or not case.get("items"):
        return JSONResponse({"ok": False, "error": "Кейс пуст или не найден"})

    user = get_user(user_id)
    if user["balance"] < case["price_uc"]:
        return JSONResponse({"ok": False, "error": "Недостаточно UC на балансе"})

    cursor.execute("UPDATE users SET balance = balance - ? WHERE user_id = ?", (case["price_uc"], user_id))

    population = []
    weights = []
    for item in case["items"]:
        sk = skins_map.get(item["skin_id"])
        if sk and float(item["weight"]) > 0:
            population.append(sk)
            weights.append(float(item["weight"]))

    if not population:
        return JSONResponse({"ok": False, "error": "В кейсе нет активных предметов"})

    won_skin = random.choices(population, weights=weights, k=1)[0]
    cursor.execute(
        "INSERT INTO inventory (user_id, skin_id, name, rarity, price_uc, img) VALUES (?, ?, ?, ?, ?, ?)",
        (user_id, won_skin["id"], won_skin["name"], won_skin["rarity"], won_skin["price_uc"], won_skin["img"])
    )
    conn.commit()

    live_drops.insert(0, {"user": user["username"], "skin": won_skin["name"], "img": won_skin["img"]})
    updated_user = get_user(user_id)
    return {"ok": True, "won_skin": won_skin, "balance": updated_user["balance"], "inventory": get_inventory(user_id)}

@app.post("/api/sell_item")
async def api_sell_item(data: dict):
    user_id = int(data.get("user_id", 1))
    item_id = int(data.get("item_id"))
    cursor.execute("SELECT price_uc FROM inventory WHERE id = ? AND user_id = ? AND status = 'active'", (item_id, user_id))
    row = cursor.fetchone()
    if not row:
        return JSONResponse({"ok": False, "error": "Предмет не найден"})

    cursor.execute("UPDATE inventory SET status = 'sold' WHERE id = ?", (item_id,))
    cursor.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?", (row[0], user_id))
    conn.commit()
    return {"ok": True, "balance": get_user(user_id)["balance"], "inventory": get_inventory(user_id)}

@app.post("/api/upgrade")
async def api_upgrade(data: dict):
    cfg = get_config()
    skins_map = {s["id"]: s for s in cfg["skins"]}
    user_id = int(data.get("user_id", 1))
    item_id = int(data.get("item_id"))
    target_skin_id = data.get("target_skin_id")

    cursor.execute("SELECT price_uc FROM inventory WHERE id = ? AND user_id = ? AND status = 'active'", (item_id, user_id))
    row = cursor.fetchone()
    target_skin = skins_map.get(target_skin_id)
    if not row or not target_skin:
        return JSONResponse({"ok": False, "error": "Ошибка выбора предметов"})

    from_price = row[0]
    to_price = target_skin["price_uc"]
    if to_price <= from_price:
        return JSONResponse({"ok": False, "error": "Целевой скин должен быть дороже"})

    chance = min(65.0, max(2.0, round((from_price / to_price) * cfg["upg_mult"], 1)))
    win = random.uniform(0, 100) <= chance

    cursor.execute("UPDATE inventory SET status = 'upgraded' WHERE id = ?", (item_id,))
    if win:
        cursor.execute(
            "INSERT INTO inventory (user_id, skin_id, name, rarity, price_uc, img) VALUES (?, ?, ?, ?, ?, ?)",
            (user_id, target_skin["id"], target_skin["name"], target_skin["rarity"], target_skin["price_uc"], target_skin["img"])
        )
    conn.commit()
    return {"ok": True, "win": win, "chance": chance, "target_skin": target_skin, "inventory": get_inventory(user_id)}

@app.post("/api/withdraw")
async def api_withdraw(data: dict):
    cfg = get_config()
    user_id = int(data.get("user_id", 1))
    details = data.get("details", "").strip()
    user = get_user(user_id)
    if user["balance"] < 660:
        return JSONResponse({"ok": False, "error": "Минимальный вывод — 660 UC"})
    if not details:
        return JSONResponse({"ok": False, "error": "Укажите PUBG ID или номер карты"})

    amount = user["balance"]
    rub_amount = round(amount * cfg["uc_rate"], 2)
    cursor.execute("UPDATE users SET balance = 0 WHERE user_id = ?", (user_id,))
    conn.commit()

    try:
        await bot.send_message(
            ADMIN_ID,
            f"💸 <b>ЗАЯВКА НА ВЫВОД</b>\nИгрок: {user['username']} ({user_id})\nСумма: <b>{amount} UC</b> ({rub_amount} ₽)\nРеквизиты: {details}",
            parse_mode="HTML"
        )
    except Exception:
        pass
    return {"ok": True, "balance": 0}

@app.post("/api/admin/save_config")
async def api_admin_save_config(data: dict):
    if int(data.get("admin_id", 0)) != ADMIN_ID:
        return JSONResponse({"ok": False, "error": "Нет доступа"})
    if "skins" in data:
        set_setting("skins", data["skins"])
    if "cases" in data:
        set_setting("cases", data["cases"])
    if "uc_rate" in data:
        set_setting("uc_rate", float(data["uc_rate"]))
    if "star_rate" in data:
        set_setting("star_rate", float(data["star_rate"]))
    if "upg_mult" in data:
        set_setting("upg_mult", float(data["upg_mult"]))
    return {"ok": True, "config": get_config()}

@app.post("/api/admin/user_balance")
async def api_admin_user_balance(data: dict):
    if int(data.get("admin_id", 0)) != ADMIN_ID:
        return JSONResponse({"ok": False, "error": "Нет доступа"})
    target_id = int(data.get("target_user_id", 0))
    delta = float(data.get("amount", 0))
    if not target_id:
        return JSONResponse({"ok": False, "error": "Укажите ID игрока"})
    get_user(target_id)
    cursor.execute("UPDATE users SET balance = MAX(0, balance + ?) WHERE user_id = ?", (delta, target_id))
    conn.commit()
    return {"ok": True, "user": get_user(target_id)}

@app.on_event("startup")
async def on_startup():
    global BOT_USERNAME
    try:
        me = await bot.get_me()
        BOT_USERNAME = me.username
    except Exception:
        pass
    asyncio.create_task(dp.start_polling(bot))
