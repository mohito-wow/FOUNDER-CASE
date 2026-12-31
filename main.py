import os
import json
import uuid
import random
import sqlite3
import logging
from aiohttp import web
from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import Command
from aiogram.types import WebAppInfo, InlineKeyboardMarkup, InlineKeyboardButton, LabeledPrice, PreCheckoutQuery

logging.basicConfig(level=logging.INFO)

BOT_TOKEN = os.getenv("BOT_TOKEN", "")
WEBAPP_URL = os.getenv("WEBAPP_URL", "")
ADMIN_ID = int(os.getenv("ADMIN_ID", "1840933144"))
MANAGER_USERNAME = os.getenv("MANAGER_USERNAME", "founder_case_support").replace("@", "")

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()

DB_PATH = "founder_case.db"
UPLOAD_DIR = "uploads"
os.makedirs(UPLOAD_DIR, exist_ok=True)

def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_db()
    c = conn.cursor()
    c.execute("""CREATE TABLE IF NOT EXISTS users (
        user_id INTEGER PRIMARY KEY,
        username TEXT,
        balance REAL DEFAULT 0,
        referrer_id INTEGER,
        ref_earnings REAL DEFAULT 0
    )""")
    c.execute("""CREATE TABLE IF NOT EXISTS inventory (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER,
        item_name TEXT,
        item_price REAL,
        item_image TEXT,
        status TEXT DEFAULT 'active'
    )""")
    c.execute("""CREATE TABLE IF NOT EXISTS config (
        key TEXT PRIMARY KEY,
        value TEXT
    )""")
    c.execute("SELECT value FROM config WHERE key = 'cases'")
    if not c.fetchone():
        default_cases = [
            {
                "id": "starter",
                "name": "STARTER CASE",
                "price": 50,
                "image": "https://placeholder.com",
                "items": [
                    {"name": "30 UC", "price": 30, "chance": 55, "image": "https://placeholder.com"},
                    {"name": "60 UC", "price": 60, "chance": 30, "image": "https://placeholder.com"},
                    {"name": "M416 Ледник (Набор)", "price": 180, "chance": 10, "image": "https://placeholder.com"},
                    {"name": "325 UC", "price": 325, "chance": 5, "image": "https://placeholder.com"}
                ]
            },
            {
                "id": "royal",
                "name": "ROYAL PASS CASE",
                "price": 150,
                "image": "https://placeholder.com",
                "items": [
                    {"name": "60 UC", "price": 60, "chance": 50, "image": "https://placeholder.com"},
                    {"name": "180 UC", "price": 180, "chance": 30, "image": "https://placeholder.com"},
                    {"name": "660 UC (Royal Pass)", "price": 660, "chance": 15, "image": "https://placeholder.com"},
                    {"name": "Костюм Ворон", "price": 1500, "chance": 5, "image": "https://placeholder.com"}
                ]
            }
        ]
        c.execute("INSERT INTO config (key, value) VALUES ('cases', ?)", (json.dumps(default_cases, ensure_ascii=False),))
    conn.commit()
    conn.close()

@dp.message(Command("start"))
async def cmd_start(message: types.Message):
    parts = message.text.split()
    ref_id = int(parts[1]) if len(parts) > 1 and parts[1].isdigit() else None
    uid = message.from_user.id
    if ref_id == uid:
        ref_id = None

    conn = get_db()
    c = conn.cursor()
    c.execute("SELECT user_id FROM users WHERE user_id = ?", (uid,))
    if not c.fetchone():
        c.execute("INSERT INTO users (user_id, username, balance, referrer_id) VALUES (?, ?, 0, ?)",
                  (uid, message.from_user.username or "", ref_id))
        conn.commit()
    conn.close()

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="Открыть FOUNDER CASE", web_app=WebAppInfo(url=WEBAPP_URL))],
        [InlineKeyboardButton(text="Пополнить через СБП / Менеджер", url=f"https://t.me{MANAGER_USERNAME}")]
    ])
    await message.answer(
        "Добро пожаловать в **FOUNDER CASE**!\n\n"
        "• Открывай кейсы PUBG Mobile и прокачивай скины\n"
        "• Пополнение Stars (1 Star = 1.5 UC) или через СБП (1 ₽ = 1.5 UC)\n"
        "• Мгновенный вывод UC и скинов по PUBG ID",
        reply_markup=kb,
        parse_mode="Markdown"
    )

@dp.pre_checkout_query()
async def process_pre_checkout(query: PreCheckoutQuery):
    await query.answer(ok=True)

@dp.message(F.successful_payment)
async def process_successful_payment(message: types.Message):
    stars = message.successful_payment.total_amount
    uc_amount = round(stars * 1.5, 2)
    uid = message.from_user.id

    conn = get_db()
    c = conn.cursor()
    c.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?", (uc_amount, uid))
    c.execute("SELECT referrer_id FROM users WHERE user_id = ?", (uid,))
    row = c.fetchone()
    if row and row["referrer_id"]:
        ref_bonus = round(uc_amount * 0.10, 2)
        c.execute("UPDATE users SET balance = balance + ?, ref_earnings = ref_earnings + ? WHERE user_id = ?",
                  (ref_bonus, ref_bonus, row["referrer_id"]))
        try:
            await bot.send_message(row["referrer_id"], f"Реферальный бонус: **+{ref_bonus} UC** за пополнение друга!", parse_mode="Markdown")
        except Exception:
            pass
    conn.commit()
    conn.close()
    await message.answer(f"Оплата прошла успешно! Начислено **{uc_amount} UC**.", parse_mode="Markdown")

async def handle_index(request):
    for path in ["index.html", "templates/index.html", "src/index.html"]:
        if os.path.exists(path):
            return web.FileResponse(path)
    return web.Response(text="index.html not found", status=404)

async def api_user(request):
    data = await request.json()
    uid = int(data.get("user_id", 0))
    username = data.get("username", "")

    conn = get_db()
    c = conn.cursor()
    c.execute("SELECT * FROM users WHERE user_id = ?", (uid,))
    user = c.fetchone()
    if not user and uid > 0:
        c.execute("INSERT INTO users (user_id, username, balance) VALUES (?, ?, 0)", (uid, username))
        conn.commit()
        c.execute("SELECT * FROM users WHERE user_id = ?", (uid,))
        user = c.fetchone()

    balance = round(user["balance"], 2) if user else 0
    ref_earnings = round(user["ref_earnings"], 2) if user else 0

    c.execute("SELECT COUNT(*) as cnt FROM users WHERE referrer_id = ?", (uid,))
    ref_count = c.fetchone()["cnt"]

    c.execute("SELECT id, item_name, item_price, item_image FROM inventory WHERE user_id = ? AND status = 'active' ORDER BY id DESC", (uid,))
    inv = [{"id": r["id"], "name": r["item_name"], "price": r["item_price"], "image": r["item_image"]} for r in c.fetchall()]

    c.execute("SELECT value FROM config WHERE key = 'cases'")
    cases_row = c.fetchone()
    cases = json.loads(cases_row["value"]) if cases_row else []
    conn.close()

    me = await bot.get_me()
    ref_link = f"https://t.me{me.username}?start={uid}"

    return web.json_response({
        "balance": balance,
        "inventory": inv,
        "cases": cases,
        "is_admin": uid == ADMIN_ID,
        "manager": MANAGER_USERNAME,
        "ref_link": ref_link,
        "ref_count": ref_count,
        "ref_earnings": ref_earnings
    })

async def api_open_case(request):
    data = await request.json()
    uid = int(data.get("user_id", 0))
    case_id = str(data.get("case_id", ""))

    conn = get_db()
    c = conn.cursor()
    c.execute("SELECT balance FROM users WHERE user_id = ?", (uid,))
    user = c.fetchone()
    if not user:
        conn.close()
        return web.json_response({"error": "Пользователь не найден"}, status=400)

    c.execute("SELECT value FROM config WHERE key = 'cases'")
    cases = json.loads(c.fetchone()["value"])
    target_case = next((cs for cs in cases if str(cs.get("id")) == case_id), None)
    if not target_case:
        conn.close()
        return web.json_response({"error": "Кейс не найден"}, status=404)

    price = float(target_case.get("price", 0))
    if user["balance"] < price:
        conn.close()
        return web.json_response({"error": "Недостаточно UC"}, status=400)

    items = target_case.get("items", [])
    weights = [float(i.get("chance", 1)) for i in items]
    won = random.choices(items, weights=weights, k=1)[0]

    new_balance = round(user["balance"] - price, 2)
    c.execute("UPDATE users SET balance = ? WHERE user_id = ?", (new_balance, uid))
    c.execute("INSERT INTO inventory (user_id, item_name, item_price, item_image) VALUES (?, ?, ?, ?)",
              (uid, won["name"], won["price"], won["image"]))
    item_db_id = c.lastrowid
    conn.commit()
    conn.close()

    won_copy = dict(won)
    won_copy["id"] = item_db_id
    return web.json_response({"item": won_copy, "balance": new_balance})

async def api_upgrade(request):
    data = await request.json()
    uid = int(data.get("user_id", 0))
    inv_id = int(data.get("inv_id", 0))
    target_name = str(data.get("target_name", ""))
    target_price = float(data.get("target_price", 0))
    target_image = str(data.get("target_image", ""))

    conn = get_db()
    c = conn.cursor()
    c.execute("SELECT * FROM inventory WHERE id = ? AND user_id = ? AND status = 'active'", (inv_id, uid))
    item = c.fetchone()
    if not item or target_price <= item["item_price"]:
        conn.close()
        return web.json_response({"error": "Неверные параметры апгрейда"}, status=400)

    chance = min(75.0, max(5.0, round((item["item_price"] / target_price) * 85.0, 2)))
    win = random.uniform(0, 100) <= chance

    c.execute("UPDATE inventory SET status = 'used' WHERE id = ?", (inv_id,))
    new_item = None
    if win:
        c.execute("INSERT INTO inventory (user_id, item_name, item_price, item_image) VALUES (?, ?, ?, ?)",
                  (uid, target_name, target_price, target_image))
        new_item = {"id": c.lastrowid, "name": target_name, "price": target_price, "image": target_image}

    conn.commit()
    conn.close()
    return web.json_response({"win": win, "chance": chance, "item": new_item})

async def api_sell(request):
    data = await request.json()
    uid = int(data.get("user_id", 0))
    inv_id = int(data.get("inv_id", 0))

    conn = get_db()
    c = conn.cursor()
    c.execute("SELECT * FROM inventory WHERE id = ? AND user_id = ? AND status = 'active'", (inv_id, uid))
    item = c.fetchone()
    if not item:
        conn.close()
        return web.json_response({"error": "Предмет не найден"}, status=404)

    c.execute("UPDATE inventory SET status = 'sold' WHERE id = ?", (inv_id,))
    c.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?", (item["item_price"], uid))
    c.execute("SELECT balance FROM users WHERE user_id = ?", (uid,))
    new_bal = round(c.fetchone()["balance"], 2)
    conn.commit()
    conn.close()
    return web.json_response({"balance": new_bal})

async def api_withdraw(request):
    data = await request.json()
    uid = int(data.get("user_id", 0))
    inv_id = int(data.get("inv_id", 0))
    pubg_id = str(data.get("pubg_id", "")).strip()

    if not pubg_id:
        return web.json_response({"error": "Укажите PUBG ID"}, status=400)

    conn = get_db()
    c = conn.cursor()
    c.execute("SELECT * FROM inventory WHERE id = ? AND user_id = ? AND status = 'active'", (inv_id, uid))
    item = c.fetchone()
    if not item:
        conn.close()
        return web.json_response({"error": "Предмет не найден"}, status=404)

    c.execute("UPDATE inventory SET status = 'withdrawn' WHERE id = ?", (inv_id,))
    conn.commit()
    conn.close()

    msg = (
        f"Заявка на вывод **FOUNDER CASE**\n"
        f"Игрок ID: `{uid}`\n"
        f"Предмет: **{item['item_name']}** ({item['item_price']} UC)\n"
        f"PUBG ID: `{pubg_id}`"
    )
    try:
        await bot.send_message(ADMIN_ID, msg, parse_mode="Markdown")
    except Exception:
        pass
    return web.json_response({"status": "ok"})

async def api_create_invoice(request):
    data = await request.json()
    stars = int(data.get("stars", 10))
    uc = round(stars * 1.5, 2)
    link = await bot.create_invoice_link(
        title=f"Пополнение {uc} UC",
        description=f"Покупка {uc} UC в FOUNDER CASE",
        payload=f"stars_{stars}",
        currency="XTR",
        prices=[LabeledPrice(label=f"{uc} UC", amount=stars)]
    )
    return web.json_response({"invoice_link": link})

async def api_admin_save_cases(request):
    data = await request.json()
    if int(data.get("user_id", 0)) != ADMIN_ID:
        return web.json_response({"error": "Access denied"}, status=403)
    cases = data.get("cases", [])
    conn = get_db()
    c = conn.cursor()
    c.execute("REPLACE INTO config (key, value) VALUES ('cases', ?)", (json.dumps(cases, ensure_ascii=False),))
    conn.commit()
    conn.close()
    return web.json_response({"status": "ok"})

async def api_admin_balance(request):
    data = await request.json()
    if int(data.get("admin_id", 0)) != ADMIN_ID:
        return web.json_response({"error": "Access denied"}, status=403)
    target_uid = int(data.get("target_user_id", 0))
    amount_uc = float(data.get("amount_uc", 0))

    conn = get_db()
    c = conn.cursor()
    c.execute("SELECT user_id FROM users WHERE user_id = ?", (target_uid,))
    if not c.fetchone():
        c.execute("INSERT INTO users (user_id, username, balance) VALUES (?, '', ?)", (target_uid, amount_uc))
    else:
        c.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?", (amount_uc, target_uid))
    conn.commit()
    conn.close()

    try:
        await bot.send_message(target_uid, f"Ваш баланс пополнен на **{amount_uc} UC**!", parse_mode="Markdown")
    except Exception:
        pass
    return web.json_response({"status": "ok"})

async def api_admin_upload(request):
    reader = await request.multipart()
    field = await reader.next()
    if not field:
        return web.json_response({"error": "Файл не передан"}, status=400)
    ext = os.path.splitext(field.filename or "img.png")[1] or ".png"
    filename = f"{uuid.uuid4().hex}{ext}"
    filepath = os.path.join(UPLOAD_DIR, filename)
    with open(filepath, "wb") as f:
        while True:
            chunk = await field.read_chunk()
            if not chunk:
                break
            f.write(chunk)
    base = WEBAPP_URL.rstrip("/")
    return web.json_response({"url": f"{base}/uploads/{filename}"})

async def on_startup(app):
    init_db()
    if WEBAPP_URL:
        await bot.set_webhook(f"{WEBAPP_URL.rstrip('/')}/webhook")

async def handle_webhook(request):
    update = types.Update(**await request.json())
    await dp.feed_update(bot, update)
    return web.Response(text="ok")

def create_app():
    app = web.Application()
    app.router.add_get("/", handle_index)
    app.router.add_static("/uploads", UPLOAD_DIR)
    app.router.add_post("/webhook", handle_webhook)
    app.router.add_post("/api/user", api_user)
    app.router.add_post("/api/open", api_open_case)
    app.router.add_post("/api/upgrade", api_upgrade)
    app.router.add_post("/api/sell", api_sell)
    app.router.add_post("/api/withdraw", api_withdraw)
    app.router.add_post("/api/invoice", api_create_invoice)
    app.router.add_post("/api/admin/cases", api_admin_save_cases)
    app.router.add_post("/api/admin/balance", api_admin_balance)
    app.router.add_post("/api/admin/upload", api_admin_upload)
    app.on_startup.append(on_startup)
    return app

if __name__ == "__main__":
    port = int(os.getenv("PORT", 8080))
    web.run_app(create_app(), host="0.0.0.0", port=port)
