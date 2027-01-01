import os
import json
import time
import random
import sqlite3
import asyncio
import logging
from aiohttp import web
from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import Command
from aiogram.types import WebAppInfo, InlineKeyboardMarkup, InlineKeyboardButton, LabeledPrice, PreCheckoutQuery

logging.basicConfig(level=logging.INFO)

BOT_TOKEN = os.getenv("BOT_TOKEN", "ВСТАВЬТЕ_ВАШ_ТОКЕН_БОТА")
WEBAPP_URL = os.getenv("WEBAPP_URL", "https://onrender.com")
ADMIN_IDS = [1840933144]
MANAGER_USERNAME = os.getenv("MANAGER_USERNAME", "founder_case_support").replace("@", "")

DB_PATH = "founder_case.db"

DEFAULT_CASES = [
    {
        "id": "starter",
        "name": "STARTER CASE",
        "price": 50,
        "badge": "ХИТ",
        "image": "",
        "items": [
            {"name": "35 UC", "price": 35, "chance": 58.0, "rarity": "common", "image": ""},
            {"name": "60 UC", "price": 60, "chance": 25.0, "rarity": "rare", "image": ""},
            {"name": "Сковорода «Шут» (Lv.1)", "price": 180, "chance": 9.0, "rarity": "epic", "image": ""},
            {"name": "AKM «Ледник» (Lv.1)", "price": 450, "chance": 4.5, "rarity": "mythic", "image": ""},
            {"name": "Маска «Безумный Шут» (Old)", "price": 900, "chance": 2.5, "rarity": "mythic", "image": ""},
            {"name": "M416 «Ледник» (Lv.1)", "price": 2200, "chance": 1.0, "rarity": "legendary", "image": ""}
        ]
    },
    {
        "id": "old_school",
        "name": "OLD SCHOOL VAULT",
        "price": 250,
        "badge": "OLD",
        "image": "",
        "items": [
            {"name": "150 UC", "price": 150, "chance": 55.0, "rarity": "common", "image": ""},
            {"name": "260 UC", "price": 260, "chance": 24.0, "rarity": "rare", "image": ""},
            {"name": "Шлем «Инферно» (Old)", "price": 850, "chance": 11.0, "rarity": "epic", "image": ""},
            {"name": "Костюм «Капитан» (S2 Old)", "price": 1900, "chance": 6.0, "rarity": "mythic", "image": ""},
            {"name": "Костюм «Мумия» (Белая)", "price": 4500, "chance": 3.0, "rarity": "legendary", "image": ""},
            {"name": "BAPE x PUBG Худи (2018)", "price": 9500, "chance": 1.0, "rarity": "legendary", "image": ""}
        ]
    },
    {
        "id": "upgrade_arsenal",
        "name": "UPGRADE ARSENAL",
        "price": 450,
        "badge": "PRO",
        "image": "",
        "items": [
            {"name": "280 UC", "price": 280, "chance": 56.0, "rarity": "common", "image": ""},
            {"name": "460 UC", "price": 460, "chance": 23.0, "rarity": "rare", "image": ""},
            {"name": "UMP45 «Ледник» (Lv.3)", "price": 1400, "chance": 11.0, "rarity": "epic", "image": ""},
            {"name": "AWM «Полевой командир» (Lv.4)", "price": 3200, "chance": 6.0, "rarity": "mythic", "image": ""},
            {"name": "M416 «Шут» (Lv.5 Килл-чат)", "price": 7500, "chance": 3.0, "rarity": "legendary", "image": ""},
            {"name": "M416 «Ледник» (Lv.7 MAX)", "price": 18000, "chance": 1.0, "rarity": "legendary", "image": ""}
        ]
    },
    {
        "id": "x_suit_royal",
        "name": "X-SUIT & SUPERCARS",
        "price": 990,
        "badge": "X-SUIT",
        "image": "",
        "items": [
            {"name": "600 UC", "price": 600, "chance": 57.0, "rarity": "common", "image": ""},
            {"name": "1050 UC", "price": 1050, "chance": 23.0, "rarity": "rare", "image": ""},
            {"name": "X-Костюм «Ворон» (1★)", "price": 3500, "chance": 10.5, "rarity": "epic", "image": ""},
            {"name": "X-Костюм «Фараон» (3★)", "price": 8200, "chance": 5.5, "rarity": "mythic", "image": ""},
            {"name": "McLaren 570S (Розовый)", "price": 16500, "chance": 2.8, "rarity": "legendary", "image": ""},
            {"name": "X-Костюм «Посейдон» (6★ MAX)", "price": 35000, "chance": 1.2, "rarity": "legendary", "image": ""}
        ]
    }
]


def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_db()
    c = conn.cursor()
    c.execute("""
        CREATE TABLE IF NOT EXISTS users (
            user_id INTEGER PRIMARY KEY,
            username TEXT,
            full_name TEXT,
            balance REAL DEFAULT 0,
            last_bonus INTEGER DEFAULT 0,
            ref_by INTEGER DEFAULT 0,
            ref_count INTEGER DEFAULT 0
        )
    """)
    c.execute("""
        CREATE TABLE IF NOT EXISTS inventory (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            name TEXT,
            price REAL,
            rarity TEXT,
            image TEXT DEFAULT '',
            created_at INTEGER
        )
    """)
    c.execute("""
        CREATE TABLE IF NOT EXISTS settings (
            key TEXT PRIMARY KEY,
            value TEXT
        )
    """)
    c.execute("""
        CREATE TABLE IF NOT EXISTS live_drops (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT,
            item_name TEXT,
            rarity TEXT,
            created_at INTEGER
        )
    """)
    try:
        c.execute("ALTER TABLE inventory ADD COLUMN image TEXT DEFAULT ''")
    except Exception:
        pass

    c.execute("SELECT value FROM settings WHERE key = 'cases'")
    if not c.fetchone():
        c.execute(
            "INSERT INTO settings (key, value) VALUES ('cases', ?)",
            (json.dumps(DEFAULT_CASES, ensure_ascii=False),)
        )
    conn.commit()
    conn.close()


def get_cases():
    conn = get_db()
    row = conn.execute("SELECT value FROM settings WHERE key = 'cases'").fetchone()
    conn.close()
    if row:
        return json.loads(row["value"])
    return DEFAULT_CASES


def save_cases(cases_list):
    conn = get_db()
    conn.execute(
        "INSERT OR REPLACE INTO settings (key, value) VALUES ('cases', ?)",
        (json.dumps(cases_list, ensure_ascii=False),)
    )
    conn.commit()
    conn.close()


def ensure_user(user_id: int, username: str = "", full_name: str = "", ref_by: int = 0):
    conn = get_db()
    user = conn.execute("SELECT * FROM users WHERE user_id = ?", (user_id,)).fetchone()
    if not user:
        conn.execute(
            "INSERT INTO users (user_id, username, full_name, balance, ref_by) VALUES (?, ?, ?, ?, ?)",
            (user_id, username or f"user_{user_id}", full_name or "Игрок", 50.0, ref_by)
        )
        if ref_by and ref_by != user_id:
            conn.execute(
                "UPDATE users SET ref_count = ref_count + 1, balance = balance + 25 WHERE user_id = ?",
                (ref_by,)
            )
        conn.commit()
        user = conn.execute("SELECT * FROM users WHERE user_id = ?", (user_id,)).fetchone()
    else:
        if username or full_name:
            conn.execute(
                "UPDATE users SET username = ?, full_name = ? WHERE user_id = ?",
                (username or user["username"], full_name or user["full_name"], user_id)
            )
            conn.commit()
    conn.close()
    return dict(user)


bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()


@dp.message(Command("start"))
async def cmd_start(message: types.Message):
    args = message.text.split()
    ref_by = int(args[1]) if len(args) > 1 and args[1].isdigit() else 0
    ensure_user(message.from_user.id, message.from_user.username, message.from_user.full_name, ref_by)

        kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🎰 Открыть FOUNDER CASE", web_app=WebAppInfo(url=WEBAPP_URL.strip()))],
        [InlineKeyboardButton(text="💳 Пополнить через СБП / Менеджер", url="https://t.me/founder_case_support")]
    ])

    await message.answer(
        "🔥 <b>Добро пожаловать в FOUNDER CASE!</b>\n\n"
        "Открывай кейсы PUBG Mobile с X-костюмами, Ледниками и редкими Old-скинами.\n"
        "🎁 Бонус <b>50 UC</b> уже на балансе!",
        parse_mode="HTML",
        reply_markup=kb
    )


@dp.message(Command("admin"))
async def cmd_admin(message: types.Message):
    if message.from_user.id not in ADMIN_IDS:
        return
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="⚙️ Открыть Админ-панель", web_app=WebAppInfo(url=WEBAPP_URL))]
    ])
    await message.answer(
        "👑 <b>Панель управления FOUNDER CASE</b>\n\n"
        "Откройте приложение и нажмите вкладку <b>«Админ»</b> внизу.\n"
        "Быстрая выдача UC: <code>/give ID СУММА</code>",
        parse_mode="HTML",
        reply_markup=kb
    )


@dp.message(Command("give"))
async def cmd_give(message: types.Message):
    if message.from_user.id not in ADMIN_IDS:
        return
    parts = message.text.split()
    if len(parts) != 3:
        await message.answer("Формат: <code>/give USER_ID СУММА</code>", parse_mode="HTML")
        return
    try:
        uid = int(parts[1])
        amount = float(parts[2])
        ensure_user(uid)
        conn = get_db()
        conn.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?", (amount, uid))
        conn.commit()
        conn.close()
        await message.answer(f"✅ Начислено <b>{amount} UC</b> игроку <code>{uid}</code>", parse_mode="HTML")
    except Exception as e:
        await message.answer(f"Ошибка: {e}")


@dp.pre_checkout_query()
async def pre_checkout(query: PreCheckoutQuery):
    await query.answer(ok=True)


@dp.message(F.successful_payment)
async def on_successful_payment(message: types.Message):
    stars = message.successful_payment.total_amount
    uc_amount = round(stars * 1.5, 1)
    uid = message.from_user.id
    ensure_user(uid)
    conn = get_db()
    conn.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?", (uc_amount, uid))
    conn.commit()
    conn.close()
    await message.answer(
        f"⭐ Оплата <b>{stars} Stars</b> прошла успешно!\nНачислено: <b>+{uc_amount} UC</b>",
        parse_mode="HTML"
    )
async def index_handler(request):
    base_dir = os.path.dirname(os.path.abspath(__file__))
    html_path = os.path.join(base_dir, "templates", "index.html")
    if not os.path.exists(html_path):
        html_path = os.path.join(base_dir, "index.html")
    return web.FileResponse(html_path)


async def api_init(request):
    data = await request.json()
    uid = int(data.get("user_id", 0))
    username = data.get("username", "")
    full_name = data.get("full_name", "")
    user = ensure_user(uid, username, full_name)

    conn = get_db()
    inv = [dict(r) for r in conn.execute("SELECT * FROM inventory WHERE user_id = ? ORDER BY id DESC", (uid,)).fetchall()]
    drops = [dict(r) for r in conn.execute("SELECT * FROM live_drops ORDER BY id DESC LIMIT 15").fetchall()]
    conn.close()

    if not drops:
        drops = [
            {"username": "mohito_wow", "item_name": "M416 «Ледник» (Lv.7)", "rarity": "legendary"},
            {"username": "pubg_king", "item_name": "X-Костюм «Фараон»", "rarity": "mythic"},
            {"username": "sniper_pro", "item_name": "Костюм «Мумия»", "rarity": "legendary"}
        ]

    me = await bot.get_me()
    return web.json_response({
        "user": user,
        "is_admin": uid in ADMIN_IDS,
        "cases": get_cases(),
        "inventory": inv,
        "live_drops": drops,
        "manager": MANAGER_USERNAME,
        "bot_username": me.username
    })


async def api_open_case(request):
    data = await request.json()
    uid = int(data.get("user_id", 0))
    case_id = data.get("case_id")

    user = ensure_user(uid)
    cases = get_cases()
    case = next((c for c in cases if c["id"] == case_id), None)
    if not case:
        return web.json_response({"error": "Кейс не найден"}, status=400)

    price = float(case["price"])
    if user["balance"] < price:
        return web.json_response({"error": "Недостаточно UC на балансе"}, status=400)

    items = case["items"]
    weights = [max(float(i.get("chance", 1)), 0.01) for i in items]
    won_item = random.choices(items, weights=weights, k=1)[0]

    conn = get_db()
    conn.execute("UPDATE users SET balance = balance - ? WHERE user_id = ?", (price, uid))
    conn.execute(
        "INSERT INTO inventory (user_id, name, price, rarity, image, created_at) VALUES (?, ?, ?, ?, ?, ?)",
        (uid, won_item["name"], float(won_item["price"]), won_item.get("rarity", "common"), won_item.get("image", ""), int(time.time()))
    )
    conn.execute(
        "INSERT INTO live_drops (username, item_name, rarity, created_at) VALUES (?, ?, ?, ?)",
        (user["username"] or "Игрок", won_item["name"], won_item.get("rarity", "common"), int(time.time()))
    )
    conn.commit()
    new_bal = conn.execute("SELECT balance FROM users WHERE user_id = ?", (uid,)).fetchone()["balance"]
    conn.close()

    return web.json_response({
        "win_item": won_item,
        "balance": round(new_bal, 1)
    })


async def api_sell_item(request):
    data = await request.json()
    uid = int(data.get("user_id", 0))
    item_id = int(data.get("item_id", 0))

    conn = get_db()
    item = conn.execute("SELECT * FROM inventory WHERE id = ? AND user_id = ?", (item_id, uid)).fetchone()
    if not item:
        conn.close()
        return web.json_response({"error": "Предмет не найден"}, status=400)

    price = float(item["price"])
    conn.execute("DELETE FROM inventory WHERE id = ?", (item_id,))
    conn.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?", (price, uid))
    conn.commit()
    new_bal = conn.execute("SELECT balance FROM users WHERE user_id = ?", (uid,)).fetchone()["balance"]
    conn.close()

    return web.json_response({"balance": round(new_bal, 1)})


async def api_upgrade(request):
    data = await request.json()
    uid = int(data.get("user_id", 0))
    item_id = int(data.get("item_id", 0))
    target_name = data.get("target_name")

    conn = get_db()
    item = conn.execute("SELECT * FROM inventory WHERE id = ? AND user_id = ?", (item_id, uid)).fetchone()
    if not item:
        conn.close()
        return web.json_response({"error": "Предмет не найден в инвентаре"}, status=400)

    all_items = []
    for c in get_cases():
        all_items.extend(c["items"])
    target = next((i for i in all_items if i["name"] == target_name), None)
    if not target:
        conn.close()
        return web.json_response({"error": "Целевой скин не найден"}, status=400)

    from_price = float(item["price"])
    to_price = float(target["price"])
    if to_price <= from_price:
        conn.close()
        return web.json_response({"error": "Выберите скин дороже вашего"}, status=400)

    raw_chance = (from_price / to_price) * 100 * 0.90
    chance = round(min(max(raw_chance, 1.0), 75.0), 1)
    win = random.uniform(0, 100) <= chance

    conn.execute("DELETE FROM inventory WHERE id = ?", (item_id,))
    if win:
        conn.execute(
            "INSERT INTO inventory (user_id, name, price, rarity, image, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            (uid, target["name"], to_price, target.get("rarity", "mythic"), target.get("image", ""), int(time.time()))
        )
        user = conn.execute("SELECT username FROM users WHERE user_id = ?", (uid,)).fetchone()
        conn.execute(
            "INSERT INTO live_drops (username, item_name, rarity, created_at) VALUES (?, ?, ?, ?)",
            (user["username"] if user else "Игрок", target["name"], target.get("rarity", "mythic"), int(time.time()))
        )
    conn.commit()
    conn.close()

    return web.json_response({
        "win": win,
        "chance": chance,
        "item": target
    })


async def api_bonus(request):
    data = await request.json()
    uid = int(data.get("user_id", 0))
    user = ensure_user(uid)
    now = int(time.time())
    if now - user["last_bonus"] < 86400:
        return web.json_response({"error": "Бонус уже получен сегодня!"}, status=400)

    bonus_uc = random.choice([15, 20, 25, 30, 50])
    conn = get_db()
    conn.execute("UPDATE users SET balance = balance + ?, last_bonus = ? WHERE user_id = ?", (bonus_uc, now, uid))
    conn.commit()
    new_bal = conn.execute("SELECT balance FROM users WHERE user_id = ?", (uid,)).fetchone()["balance"]
    conn.close()

    return web.json_response({"bonus": bonus_uc, "balance": round(new_bal, 1)})


async def api_create_stars_invoice(request):
    data = await request.json()
    stars = int(data.get("stars", 100))
    if stars < 1:
        return web.json_response({"error": "Минимум 1 Star"}, status=400)
    uc = round(stars * 1.5, 1)
    link = await bot.create_invoice_link(
        title=f"Пополнение {uc} UC",
        description=f"Зачисление {uc} UC в FOUNDER CASE",
        payload=f"stars_{stars}",
        currency="XTR",
        prices=[LabeledPrice(label=f"{uc} UC", amount=stars)]
    )
    return web.json_response({"invoice_link": link})


async def api_admin_save_cases(request):
    data = await request.json()
    uid = int(data.get("user_id", 0))
    if uid not in ADMIN_IDS:
        return web.json_response({"error": "Нет доступа"}, status=403)
    cases = data.get("cases", [])
    save_cases(cases)
    return web.json_response({"status": "ok"})


async def api_admin_give_uc(request):
    data = await request.json()
    uid = int(data.get("user_id", 0))
    if uid not in ADMIN_IDS:
        return web.json_response({"error": "Нет доступа"}, status=403)
    target_id = int(data.get("target_id", 0))
    amount = float(data.get("amount", 0))
    ensure_user(target_id)
    conn = get_db()
    conn.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?", (amount, target_id))
    conn.commit()
    conn.close()
    return web.json_response({"status": "ok"})


async def on_startup(app):
    init_db()
    await bot.delete_webhook(drop_pending_updates=True)
    asyncio.create_task(dp.start_polling(bot, handle_signals=False))

def create_app():
    app = web.Application(client_max_size=15 * 1024 * 1024)
    app.on_startup.append(on_startup)
    app.router.add_get("/", index_handler)
    app.router.add_post("/api/init", api_init)
    app.router.add_post("/api/open_case", api_open_case)
    app.router.add_post("/api/sell_item", api_sell_item)
    app.router.add_post("/api/upgrade", api_upgrade)
    app.router.add_post("/api/bonus", api_bonus)
    app.router.add_post("/api/stars_invoice", api_create_stars_invoice)
    app.router.add_post("/api/admin/save_cases", api_admin_save_cases)
    app.router.add_post("/api/admin/give_uc", api_admin_give_uc)
    return app


if __name__ == "__main__":
    port = int(os.getenv("PORT", 10000))
    web.run_app(create_app(), host="0.0.0.0", port=port)
