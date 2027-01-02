import os
import sqlite3
import asyncio
import logging
import random
from datetime import datetime

from fastapi import FastAPI, Request, UploadFile, File, HTTPException
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
import uvicorn

from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import CommandStart, Command
from aiogram.types import (
    InlineKeyboardMarkup, InlineKeyboardButton, WebAppInfo,
    LabeledPrice, PreCheckoutQuery, BotCommand
)

logging.basicConfig(level=logging.INFO)

BOT_TOKEN = os.getenv("BOT_TOKEN", "ВСТАВЬ_СЮДА_ТОКЕН_БОТА")
WEBAPP_URL = os.getenv("WEBAPP_URL", "https://ТВОЙ_https://onrender.com")
ADMIN_ID = int(os.getenv("ADMIN_ID", "1840933144"))
MANAGER_USERNAME = "founder_case_support"

os.makedirs("uploads", exist_ok=True)

app = FastAPI()
app.mount("/uploads", StaticFiles(directory="uploads"), name="uploads")

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()

DB_PATH = "founder_case.db"

def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def get_setting(key: str, default: str = "") -> str:
    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT value FROM settings WHERE key = ?", (key,))
    row = cur.fetchone()
    conn.close()
    return row["value"] if row else default

def set_setting(key: str, value: str):
    conn = get_db()
    cur = conn.cursor()
    cur.execute("INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)", (key, str(value)))
    conn.commit()
    conn.close()

def init_db():
    conn = get_db()
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS settings (
            key TEXT PRIMARY KEY,
            value TEXT
        )
    """)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS users (
            user_id INTEGER PRIMARY KEY,
            username TEXT,
            first_name TEXT,
            balance REAL DEFAULT 50.0,
            donated_week REAL DEFAULT 0.0,
            ref_by INTEGER,
            last_bonus TEXT
        )
    """)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS cases (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            price REAL NOT NULL,
            glow_color TEXT DEFAULT '#7c5cff',
            image_url TEXT NOT NULL
        )
    """)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            case_id INTEGER NOT NULL,
            name TEXT NOT NULL,
            price REAL NOT NULL,
            rarity TEXT DEFAULT 'purple',
            chance REAL DEFAULT 10.0,
            image_url TEXT NOT NULL
        )
    """)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS inventory (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            name TEXT NOT NULL,
            price REAL NOT NULL,
            rarity TEXT DEFAULT 'purple',
            image_url TEXT NOT NULL
        )
    """)

    # Базовые настройки, если еще не заданы
    defaults = {
        "rtp_percent": "75",  # 75% возврат игрокам = стабильный плюс владельцу
        "welcome_photo": "https://unsplash.com",
        "welcome_text": (
            "🔥 <b>FOUNDER CASE — ТВОЙ ПУТЬ К ТОП-СКИНАМ PUBG MOBILE!</b>\n\n"
            "<blockquote>🎰 Открывай эксклюзивные кейсы с Х-Костюмами и Ледниками\n"
            "🚀 Запускай <b>Ракетку (Crash)</b> и умножай баланс в реальном времени\n"
            "🎯 Прокачивай дешевые скины в <b>Апгрейде</b></blockquote>\n\n"
            "🏆 <b>Еженедельный Топ Донатеров:</b> призовой фонд до <b>5 000 UC</b>!\n"
            "🎁 Стартовый бонус <b>50 UC</b> уже ждет тебя в приложении 👇"
        )
    }
    for k, v in defaults.items():
        cur.execute("INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)", (k, v))

    # Начальные кейсы
    cur.execute("SELECT COUNT(*) FROM cases")
    if cur.fetchone()[0] == 0:
        cur.execute(
            "INSERT INTO cases (name, price, glow_color, image_url) VALUES (?, ?, ?, ?)",
            ("Ледниковый", 45, "#00e5ff", "https://flaticon.com")
        )
        c1 = cur.lastrowid
        cur.executemany(
            "INSERT INTO items (case_id, name, price, rarity, chance, image_url) VALUES (?, ?, ?, ?, ?, ?)",
            [
                (c1, "Купон Классики", 15, "common", 68, "https://flaticon.com"),
                (c1, "AKM Ледник", 120, "purple", 26, "https://flaticon.com"),
                (c1, "M416 Ледник", 660, "gold", 6, "https://flaticon.com"),
            ]
        )

        cur.execute(
            "INSERT INTO cases (name, price, glow_color, image_url) VALUES (?, ?, ?, ?)",
            ("X-Костюм", 90, "#ffb800", "https://flaticon.com")
        )
        c2 = cur.lastrowid
        cur.executemany(
            "INSERT INTO items (case_id, name, price, rarity, chance, image_url) VALUES (?, ?, ?, ?, ?, ?)",
            [
                (c2, "Серебро x50", 30, "common", 68, "https://flaticon.com"),
                (c2, "Шлем Инферно", 240, "purple", 26, "https://flaticon.com"),
                (c2, "X-Костюм Посейдон", 1800, "gold", 6, "https://flaticon.com"),
            ]
        )
    conn.commit()
    conn.close()

init_db()

def main_webapp_kb(tab: str = "home"):
    url = f"{WEBAPP_URL}?tab={tab}"
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🎰 ОТКРЫТЬ MINI APP", web_app=WebAppInfo(url=url))],
        [
            InlineKeyboardButton(text="🚀 Ракетка", web_app=WebAppInfo(url=f"{WEBAPP_URL}?tab=rocket")),
            InlineKeyboardButton(text="🎯 Апгрейд", web_app=WebAppInfo(url=f"{WEBAPP_URL}?tab=upgrade"))
        ],
        [InlineKeyboardButton(text="👨‍💼 Менеджер / Пополнение", url=f"https://t.me{MANAGER_USERNAME}")]
    ])

# --- КОМАНДЫ БОТА ДЛЯ ВСЕХ КЛИЕНТОВ ---
@dp.message(CommandStart())
async def cmd_start(message: types.Message):
    user = message.from_user
    args = message.text.split()
    ref_by = int(args[1]) if len(args) > 1 and args[1].isdigit() else None

    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT user_id FROM users WHERE user_id = ?", (user.id,))
    if not cur.fetchone():
        cur.execute(
            "INSERT INTO users (user_id, username, first_name, balance, ref_by) VALUES (?, ?, ?, 50.0, ?)",
            (user.id, user.username or "", user.first_name or "Игрок", ref_by)
        )
        if ref_by and ref_by != user.id:
            cur.execute("UPDATE users SET balance = balance + 25 WHERE user_id = ?", (ref_by,))
        conn.commit()
    conn.close()

    photo = get_setting("welcome_photo")
    caption = get_setting("welcome_text")
    if photo.startswith("/uploads/"):
        photo = f"{WEBAPP_URL}{photo}"

    try:
        await message.answer_photo(
            photo=photo,
            caption=caption,
            parse_mode="HTML",
            reply_markup=main_webapp_kb("home")
        )
    except Exception:
        await message.answer(caption, parse_mode="HTML", reply_markup=main_webapp_kb("home"))

@dp.message(Command("cases"))
async def cmd_cases(message: types.Message):
    await message.answer(
        "🎁 <b>Кейсы PUBG Mobile</b>\n\nВыбирай кейс, крути рулетку и выбивай топовые мифики прямо в Mini App!",
        parse_mode="HTML",
        reply_markup=main_webapp_kb("home")
    )

@dp.message(Command("rocket"))
async def cmd_rocket(message: types.Message):
    await message.answer(
        "🚀 <b>Режим РАКЕТКА (Crash)</b>\n\nДелай ставку в UC, следи за ростом коэффициента и успей забрать выигрыш до взрыва!",
        parse_mode="HTML",
        reply_markup=main_webapp_kb("rocket")
    )

@dp.message(Command("bonus"))
async def cmd_bonus(message: types.Message):
    await message.answer(
        "❄️ <b>Ежедневный бонус и реферальная программа</b>\n\n"
        "• Забирай <b>+15 UC</b> каждые 24 часа в приложении\n"
        "• Приглашай друзей и получай <b>10%</b> с их депозитов + <b>25 UC</b> за каждого друга!",
        parse_mode="HTML",
        reply_markup=main_webapp_kb("invite")
    )

@dp.message(Command("projects"))
async def cmd_projects(message: types.Message):
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="⚡ Юси бот 24/7 (@uc_mohito_bot)", url="https://t.me")],
        [InlineKeyboardButton(text="🎮 Аренда аккаунтов (@founder_rent)", url="https://t.me")],
        [InlineKeyboardButton(text="🛒 Продажа аккаунтов (@founder_store)", url="https://t.me")],
        [InlineKeyboardButton(text="👨‍💼 Поддержка (@founder_case_support)", url="https://t.me")]
    ])
    await message.answer("🚀 <b>Наши официальные проекты 24/7:</b>", parse_mode="HTML", reply_markup=kb)

@dp.message(Command("support"))
async def cmd_support(message: types.Message):
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="💬 Написать менеджеру", url=f"https://t.me{MANAGER_USERNAME}")]
    ])
    await message.answer(
        "👨‍💼 По вопросам вывода скинов, пополнения картой/СБП и сотрудничества пиши нашему менеджеру:",
        reply_markup=kb
    )

# --- ОПЛАТА STARS ---
@dp.pre_checkout_query()
async def process_pre_checkout(pre_checkout_query: PreCheckoutQuery):
    await bot.answer_pre_checkout_query(pre_checkout_query.id, ok=True)

@dp.message(F.successful_payment)
async def process_successful_payment(message: types.Message):
    payload = message.successful_payment.invoice_payload
    if payload.startswith("uc_"):
        uc_amount = float(payload.split("_")[1])
        user_id = message.from_user.id
        conn = get_db()
        cur = conn.cursor()
        cur.execute(
            "UPDATE users SET balance = balance + ?, donated_week = donated_week + ? WHERE user_id = ?",
            (uc_amount, uc_amount, user_id)
        )
        cur.execute("SELECT ref_by FROM users WHERE user_id = ?", (user_id,))
        row = cur.fetchone()
        if row and row["ref_by"]:
            bonus_ref = round(uc_amount * 0.10, 1)
            cur.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?", (bonus_ref, row["ref_by"]))
        conn.commit()
        conn.close()
        await message.answer(
            f"✅ <b>Оплата прошла успешно!</b>\n"
            f"На твой баланс зачислено <b>+{int(uc_amount)} UC</b>.",
            parse_mode="HTML"
        )

@app.get("/", response_class=HTMLResponse)
async def index():
    with open("index.html", "r", encoding="utf-8") as f:
        return f.read()

@app.get("/api/init")
async def api_init(user_id: int, username: str = "", first_name: str = "Игрок"):
    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT * FROM users WHERE user_id = ?", (user_id,))
    user = cur.fetchone()
    if not user:
        cur.execute(
            "INSERT INTO users (user_id, username, first_name, balance) VALUES (?, ?, ?, 50.0)",
            (user_id, username, first_name)
        )
        conn.commit()
        cur.execute("SELECT * FROM users WHERE user_id = ?", (user_id,))
        user = cur.fetchone()

    cur.execute("SELECT * FROM cases")
    cases = []
    for c in cur.fetchall():
        c_dict = dict(c)
        cur.execute("SELECT * FROM items WHERE case_id = ?", (c["id"],))
        c_dict["items"] = [dict(i) for i in cur.fetchall()]
        cases.append(c_dict)

    cur.execute("SELECT * FROM inventory WHERE user_id = ? ORDER BY id DESC", (user_id,))
    inventory = [dict(i) for i in cur.fetchall()]

    cur.execute("SELECT user_id, first_name, donated_week FROM users ORDER BY donated_week DESC LIMIT 10")
    leaders = [dict(l) for l in cur.fetchall()]

    cur.execute("SELECT COUNT(*) FROM users WHERE ref_by = ?", (user_id,))
    ref_count = cur.fetchone()[0]

    house_edge = float(get_setting("house_edge", "15"))
    conn.close()

    return {
        "user": dict(user),
        "is_admin": (user_id == ADMIN_ID),
        "cases": cases,
        "inventory": inventory,
        "leaders": leaders,
        "ref_count": ref_count,
        "house_edge": house_edge,
        "welcome_photo": get_setting("welcome_photo", ""),
        "welcome_text": get_setting("welcome_text", ""),
        "bot_username": BOT_USERNAME
    }

@app.post("/api/rocket/bet")
async def api_rocket_bet(request: Request):
    data = await request.json()
    user_id = int(data["user_id"])
    bet = float(data["bet"])
    if bet < 5:
        raise HTTPException(status_code=400, detail="Минимальная ставка 5 UC")

    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT balance FROM users WHERE user_id = ?", (user_id,))
    row = cur.fetchone()
    if not row or row["balance"] < bet:
        conn.close()
        raise HTTPException(status_code=400, detail="Недостаточно UC")

    cur.execute("UPDATE users SET balance = balance - ? WHERE user_id = ?", (bet, user_id))
    conn.commit()
    conn.close()

    edge = float(get_setting("house_edge", "15")) / 100.0
    r = random.random()
    if r < max(0.05, edge):
        crash_point = round(random.uniform(1.00, 1.15), 2)
    else:
        raw = (1.0 - edge) / max(0.01, (1.0 - r))
        crash_point = round(min(25.0, max(1.16, raw)), 2)

    return {"ok": True, "crash_point": crash_point}

@app.post("/api/rocket/cashout")
async def api_rocket_cashout(request: Request):
    data = await request.json()
    user_id = int(data["user_id"])
    win_amount = round(float(data["win_amount"]), 2)

    conn = get_db()
    cur = conn.cursor()
    cur.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?", (win_amount, user_id))
    conn.commit()
    cur.execute("SELECT balance FROM users WHERE user_id = ?", (user_id,))
    new_bal = cur.fetchone()["balance"]
    conn.close()
    return {"ok": True, "balance": new_bal}

@app.post("/api/create_invoice")
async def api_create_invoice(request: Request):
    data = await request.json()
    uc_amount = int(data.get("uc", 60))
    if uc_amount < 10:
        raise HTTPException(status_code=400, detail="Минимум 10 UC")

    rub_amount = uc_amount * 1.2
    stars_amount = max(1, round(rub_amount / 1.3))

    link = await bot.create_invoice_link(
        title=f"Пополнение {uc_amount} UC",
        description=f"Зачисление {uc_amount} UC на баланс FOUNDER CASE",
        payload=f"uc_{uc_amount}",
        currency="XTR",
        prices=[LabeledPrice(label=f"{uc_amount} UC", amount=stars_amount)]
    )
    return {"invoice_link": link, "stars": stars_amount}

@app.post("/api/sync_state")
async def api_sync_state(request: Request):
    data = await request.json()
    user_id = int(data["user_id"])
    balance = float(data["balance"])
    inventory = data.get("inventory", [])

    conn = get_db()
    cur = conn.cursor()
    cur.execute("UPDATE users SET balance = ? WHERE user_id = ?", (balance, user_id))
    cur.execute("DELETE FROM inventory WHERE user_id = ?", (user_id,))
    for it in inventory:
        cur.execute(
            "INSERT INTO inventory (user_id, name, price, rarity, image_url) VALUES (?, ?, ?, ?, ?)",
            (user_id, it["name"], it["price"], it.get("rarity", "purple"), it["image_url"])
        )
    conn.commit()
    conn.close()
    return {"ok": True}

@app.post("/api/daily_bonus")
async def api_daily_bonus(request: Request):
    data = await request.json()
    user_id = int(data["user_id"])
    today = datetime.utcnow().strftime("%Y-%m-%d")

    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT last_bonus FROM users WHERE user_id = ?", (user_id,))
    row = cur.fetchone()
    if row and row["last_bonus"] == today:
        conn.close()
        return {"ok": False, "message": "Бонус уже получен сегодня! Приходи завтра."}

    cur.execute("UPDATE users SET balance = balance + 15, last_bonus = ? WHERE user_id = ?", (today, user_id))
    conn.commit()
    conn.close()
    return {"ok": True, "bonus": 15}

@app.post("/api/admin/upload")
async def admin_upload(file: UploadFile = File(...)):
    ext = os.path.splitext(file.filename)[1] or ".png"
    filename = f"{int(datetime.now().timestamp() * 1000)}{ext}"
    filepath = os.path.join("uploads", filename)
    with open(filepath, "wb") as buffer:
        buffer.write(await file.read())
    return {"url": f"/uploads/{filename}"}

@app.post("/api/admin/settings")
async def admin_save_settings(request: Request):
    data = await request.json()
    if int(data.get("admin_id", 0)) != ADMIN_ID:
        raise HTTPException(status_code=403, detail="Нет доступа")
    if "house_edge" in data:
        set_setting("house_edge", str(data["house_edge"]))
    if "welcome_photo" in data and data["welcome_photo"]:
        set_setting("welcome_photo", str(data["welcome_photo"]))
    if "welcome_text" in data and data["welcome_text"]:
        set_setting("welcome_text", str(data["welcome_text"]))
    return {"ok": True}

@app.post("/api/admin/add_case")
async def admin_add_case(request: Request):
    data = await request.json()
    if int(data.get("admin_id", 0)) != ADMIN_ID:
        raise HTTPException(status_code=403, detail="Нет доступа")

    conn = get_db()
    cur = conn.cursor()
    cur.execute(
        "INSERT INTO cases (name, price, glow_color, image_url) VALUES (?, ?, ?, ?)",
        (data["name"], float(data["price"]), data.get("glow_color", "#7c5cff"), data["image_url"])
    )
    case_id = cur.lastrowid
    for item in data.get("items", []):
        cur.execute(
            "INSERT INTO items (case_id, name, price, rarity, chance, image_url) VALUES (?, ?, ?, ?, ?, ?)",
            (case_id, item["name"], float(item["price"]), item.get("rarity", "purple"), float(item.get("chance", 10)), item["image_url"])
        )
    conn.commit()
    conn.close()
    return {"ok": True}

@app.post("/api/admin/delete_case")
async def admin_delete_case(request: Request):
    data = await request.json()
    if int(data.get("admin_id", 0)) != ADMIN_ID:
        raise HTTPException(status_code=403, detail="Нет доступа")
    conn = get_db()
    cur = conn.cursor()
    cur.execute("DELETE FROM items WHERE case_id = ?", (data["case_id"],))
    cur.execute("DELETE FROM cases WHERE id = ?", (data["case_id"],))
    conn.commit()
    conn.close()
    return {"ok": True}

@app.post("/api/admin/give_uc")
async def admin_give_uc(request: Request):
    data = await request.json()
    if int(data.get("admin_id", 0)) != ADMIN_ID:
        raise HTTPException(status_code=403, detail="Нет доступа")
    conn = get_db()
    cur = conn.cursor()
    cur.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?", (float(data["amount"]), int(data["target_id"])))
    conn.commit()
    conn.close()
    return {"ok": True}

@app.on_event("startup")
async def on_startup():
    await bot.delete_webhook(drop_pending_updates=True)
    asyncio.create_task(dp.start_polling(bot))

if __name__ == "__main__":
    port = int(os.getenv("PORT", 8000))
    uvicorn.run(app, host="0.0.0.0", port=port)

