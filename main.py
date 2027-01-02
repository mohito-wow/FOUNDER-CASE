import os
import sqlite3
import random
import asyncio
import logging
from datetime import datetime, timedelta
from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.middleware.cors import CORSMiddleware
import uvicorn
from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import CommandStart
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton, WebAppInfo, LabeledPrice, PreCheckoutQuery

logging.basicConfig(level=logging.INFO)

BOT_TOKEN = os.getenv("BOT_TOKEN", "YOUR_BOT_TOKEN_HERE")
WEBAPP_URL = os.getenv("WEBAPP_URL", "https://onrender.com").rstrip("/")
ADMIN_ID = int(os.getenv("ADMIN_ID", "1840933144"))
MANAGER_USERNAME = os.getenv("MANAGER_USERNAME", "founder_case_support").lstrip("@")

DB_PATH = "founder_case.db"

app = FastAPI()
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()

def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_db()
    cur = conn.cursor()

    cur.execute("""
        CREATE TABLE IF NOT EXISTS users (
            user_id INTEGER PRIMARY KEY,
            username TEXT,
            first_name TEXT,
            balance REAL DEFAULT 0,
            weekly_donated REAL DEFAULT 0,
            referrer_id INTEGER DEFAULT NULL,
            ref_earned REAL DEFAULT 0
        )
    """)

    try:
        cur.execute("ALTER TABLE users ADD COLUMN weekly_donated REAL DEFAULT 0")
    except Exception:
        pass

    cur.execute("""
        CREATE TABLE IF NOT EXISTS inventory (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            item_name TEXT,
            item_price REAL,
            item_image TEXT,
            rarity TEXT
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS cases (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT,
            badge TEXT DEFAULT '',
            price REAL,
            image TEXT
        )
    """)

    try:
        cur.execute("ALTER TABLE cases ADD COLUMN badge TEXT DEFAULT ''")
    except Exception:
        pass

    cur.execute("""
        CREATE TABLE IF NOT EXISTS items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            case_id INTEGER,
            name TEXT,
            price REAL,
            image TEXT,
            rarity TEXT,
            weight REAL,
            is_uc INTEGER DEFAULT 0
        )
    """)

    cur.execute("SELECT COUNT(*) as cnt FROM cases")
    if cur.fetchone()["cnt"] == 0:
        seed_cases = [
            ("PHARAOH & POSEIDON", "VIP", 1490, "👑", [
                ("900 UC", 900, "💵", "blue", 55.0, 1),
                ("1800 UC", 1800, "💰", "purple", 32.0, 1),
                ("Х-Костюм «Лавина» (2★)", 5500, "❄️", "pink", 8.0, 0),
                ("Х-Костюм «Фараон» (4★)", 14500, "👑", "red", 3.5, 0),
                ("Х-Костюм «Посейдон» (6★ MAX)", 38000, "🔱", "gold", 1.5, 0),
            ]),
            ("SUPERCARS GARAGE", "ХИТ", 990, "🏎️", [
                ("600 UC", 600, "💵", "blue", 58.0, 1),
                ("1050 UC", 1050, "💰", "purple", 30.0, 1),
                ("Ducati Panigale V4", 4200, "🏍️", "pink", 7.5, 0),
                ("Lamborghini Aventador", 11000, "⚡", "red", 3.2, 0),
                ("McLaren 570S (Розовый)", 24000, "🏎️", "gold", 1.3, 0),
            ]),
            ("ЛЕДНИК & ШУТ MAX", "ТОП", 690, "🧊", [
                ("400 UC", 400, "💵", "blue", 60.0, 1),
                ("750 UC", 750, "💰", "purple", 28.0, 1),
                ("AWM «Полевой командир» (Lv.4)", 3200, "🎯", "pink", 7.5, 0),
                ("M416 «Шут» (Lv.5)", 7800, "🃏", "red", 3.2, 0),
                ("M416 «Ледник» (Lv.7 MAX)", 19500, "🧊", "gold", 1.3, 0),
            ]),
            ("МУМИЯ & ОЛД СКУЛ", "OLD", 490, "🧟", [
                ("300 UC", 300, "💵", "blue", 62.0, 1),
                ("600 UC", 600, "💰", "purple", 26.0, 1),
                ("Шлем «Инферно» (Old)", 2600, "⛑️", "pink", 7.5, 0),
                ("Маска «Джокер» (2 сезон)", 5900, "🎭", "red", 3.2, 0),
                ("Костюм «Мумия» (Белая)", 14000, "🧟", "gold", 1.3, 0),
            ]),
            ("УЛУЧШАЕМЫЕ ПУШКИ", "GUNS", 350, "🔫", [
                ("200 UC", 200, "💵", "blue", 64.0, 1),
                ("420 UC", 420, "💰", "purple", 25.0, 1),
                ("UMP45 «ЭМИ» (Lv.3)", 1900, "⚡", "pink", 7.0, 0),
                ("AKM «Ледник» (Lv.5)", 5400, "🔫", "red", 2.8, 0),
                ("SCAR-L «Водяной» (Lv.7)", 11500, "🐉", "gold", 1.2, 0),
            ]),
            ("СТАРТОВЫЙ ФАРТ", "NEW", 149, "🍀", [
                ("90 UC", 90, "💵", "blue", 66.0, 1),
                ("180 UC", 180, "💰", "purple", 24.0, 1),
                ("Сет «Ворон» (Базовый)", 950, "🦅", "pink", 6.5, 0),
                ("Мифик «Кибер-Самурай»", 2400, "🥷", "red", 2.5, 0),
                ("600 UC Джекпот", 600, "💎", "gold", 1.0, 1),
            ]),
        ]

        for c_name, c_badge, c_price, c_img, items_list in seed_cases:
            cur.execute(
                "INSERT INTO cases (name, badge, price, image) VALUES (?, ?, ?, ?)",
                (c_name, c_badge, c_price, c_img)
            )
            case_id = cur.lastrowid
            for it in items_list:
                cur.execute(
                    "INSERT INTO items (case_id, name, price, image, rarity, weight, is_uc) VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (case_id, *it)
                )

    conn.commit()
    conn.close()

init_db()
def get_or_create_user(user_id: int, username: str = "", first_name: str = "", ref_id: int = None):
    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT * FROM users WHERE user_id = ?", (user_id,))
    user = cur.fetchone()
    if not user:
        valid_ref = ref_id if (ref_id and ref_id != user_id) else None
        cur.execute(
            "INSERT INTO users (user_id, username, first_name, balance, weekly_donated, referrer_id) VALUES (?, ?, ?, ?, ?, ?)",
            (user_id, username or "", first_name or "Игрок", 50.0, 0.0, valid_ref)
        )
        conn.commit()
        cur.execute("SELECT * FROM users WHERE user_id = ?", (user_id,))
        user = cur.fetchone()
    else:
        if username or first_name:
            cur.execute(
                "UPDATE users SET username = ?, first_name = ? WHERE user_id = ?",
                (username or user["username"], first_name or user["first_name"], user_id)
            )
            conn.commit()
    conn.close()
    return dict(user)

def get_seconds_until_monday():
    now = datetime.now()
    days_ahead = 7 - now.weekday()
    next_monday = (now + timedelta(days=days_ahead)).replace(hour=0, minute=0, second=0, microsecond=0)
    return max(0, int((next_monday - now).total_seconds()))

@dp.message(CommandStart())
async def cmd_start(message: types.Message):
    args = message.text.split()
    ref_id = int(args[1]) if (len(args) > 1 and args[1].isdigit()) else None

    get_or_create_user(
        message.from_user.id,
        message.from_user.username,
        message.from_user.first_name,
        ref_id
    )

    manager_url = "https://" + "t.me/" + MANAGER_USERNAME
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🎰 ОТКРЫТЬ FOUNDER CASE", web_app=WebAppInfo(url=WEBAPP_URL))],
        [InlineKeyboardButton(text="👨‍💻 Менеджер / Пополнение", url=manager_url)]
    ])

    await message.answer(
        "🔥 <b>Добро пожаловать в FOUNDER CASE!</b>\n\n"
        "Открывай кейсы PUBG Mobile, выбивай <b>Х-Костюмы</b>, <b>Ледники</b> и прокачивай скины в Апгрейде!\n"
        "🏆 Участвуй в <b>Еженедельном Топе Донатеров</b> и забирай до <b>5 000 UC</b>!\n"
        "🎁 Бонус <b>50 UC</b> уже на твоем балансе.",
        parse_mode="HTML",
        reply_markup=kb
    )

@dp.pre_checkout_query()
async def process_pre_checkout(pre_checkout_query: PreCheckoutQuery):
    await bot.answer_pre_checkout_query(pre_checkout_query.id, ok=True)

@dp.message(F.successful_payment)
async def process_successful_payment(message: types.Message):
    payload = message.successful_payment.invoice_payload
    if payload.startswith("stars_"):
        parts = payload.split("_")
        user_id = int(parts[1])
        uc_amount = float(parts[2])

        conn = get_db()
        cur = conn.cursor()
        cur.execute(
            "UPDATE users SET balance = balance + ?, weekly_donated = COALESCE(weekly_donated, 0) + ? WHERE user_id = ?",
            (uc_amount, uc_amount, user_id)
        )

        cur.execute("SELECT referrer_id FROM users WHERE user_id = ?", (user_id,))
        row = cur.fetchone()
        if row and row["referrer_id"]:
            bonus = round(uc_amount * 0.05, 1)
            cur.execute(
                "UPDATE users SET balance = balance + ?, ref_earned = ref_earned + ? WHERE user_id = ?",
                (bonus, bonus, row["referrer_id"])
            )

        conn.commit()
        conn.close()

        await message.answer(f"✅ Оплата прошла успешно! Начислено <b>{uc_amount} UC</b>.", parse_mode="HTML")

@app.get("/", response_class=HTMLResponse)
async def serve_index():
    with open("index.html", "r", encoding="utf-8") as f:
        return HTMLResponse(content=f.read())

@app.post("/api/init")
async def api_init(request: Request):
    data = await request.json()
    user_id = int(data.get("user_id", 0))
    username = data.get("username", "")
    first_name = data.get("first_name", "Игрок")

    if not user_id:
        raise HTTPException(status_code=400, detail="No user_id")

    user = get_or_create_user(user_id, username, first_name)

    conn = get_db()
    cur = conn.cursor()

    cur.execute("SELECT * FROM cases ORDER BY id ASC")
    cases_rows = cur.fetchall()
    cases_list = []
    for c in cases_rows:
        cur.execute("SELECT * FROM items WHERE case_id = ? ORDER BY price ASC", (c["id"],))
        c_items = [dict(i) for i in cur.fetchall()]
        cases_list.append({
            "id": c["id"],
            "name": c["name"],
            "badge": c["badge"] or "",
            "price": c["price"],
            "image": c["image"],
            "items": c_items
        })

    cur.execute("SELECT * FROM inventory WHERE user_id = ? ORDER BY id DESC", (user_id,))
    inv = [dict(r) for r in cur.fetchall()]

    cur.execute("SELECT * FROM items WHERE is_uc = 0 ORDER BY price ASC")
    all_skins = [dict(r) for r in cur.fetchall()]

    cur.execute("SELECT COUNT(*) as cnt FROM users WHERE referrer_id = ?", (user_id,))
    ref_count = cur.fetchone()["cnt"]

    cur.execute("""
        SELECT user_id, username, first_name, COALESCE(weekly_donated, 0) as donated
        FROM users
        WHERE COALESCE(weekly_donated, 0) > 0
        ORDER BY donated DESC
        LIMIT 10
    """)
    top_donors = [dict(r) for r in cur.fetchall()]

    conn.close()

    bot_info = await bot.get_me()

    return {
        "user": user,
        "is_admin": user_id == ADMIN_ID,
        "manager_username": MANAGER_USERNAME,
        "bot_username": bot_info.username,
        "cases": cases_list,
        "inventory": inv,
        "all_skins": all_skins,
        "ref_count": ref_count,
        "top_donors": top_donors,
        "seconds_left": get_seconds_until_monday()
    }
@app.post("/api/open_case")
async def api_open_case(request: Request):
    data = await request.json()
    user_id = int(data.get("user_id", 0))
    case_id = int(data.get("case_id", 0))

    conn = get_db()
    cur = conn.cursor()

    cur.execute("SELECT * FROM users WHERE user_id = ?", (user_id,))
    user = cur.fetchone()
    cur.execute("SELECT * FROM cases WHERE id = ?", (case_id,))
    case = cur.fetchone()

    if not user or not case:
        conn.close()
        return JSONResponse(status_code=404, content={"error": "Не найдено"})

    if user["balance"] < case["price"]:
        conn.close()
        return JSONResponse(status_code=400, content={"error": "Недостаточно UC на балансе"})

    cur.execute("SELECT * FROM items WHERE case_id = ?", (case_id,))
    items = [dict(r) for r in cur.fetchall()]
    if not items:
        conn.close()
        return JSONResponse(status_code=400, content={"error": "Кейс пуст"})

    weights = [max(float(it["weight"]), 0.01) for it in items]
    won_item = random.choices(items, weights=weights, k=1)[0]

    new_balance = round(user["balance"] - case["price"], 2)
    if won_item["is_uc"] == 1:
        new_balance = round(new_balance + float(won_item["price"]), 2)
    else:
        cur.execute(
            "INSERT INTO inventory (user_id, item_name, item_price, item_image, rarity) VALUES (?, ?, ?, ?, ?)",
            (user_id, won_item["name"], won_item["price"], won_item["image"], won_item["rarity"])
        )

    cur.execute("UPDATE users SET balance = ? WHERE user_id = ?", (new_balance, user_id))
    conn.commit()

    cur.execute("SELECT * FROM inventory WHERE user_id = ? ORDER BY id DESC", (user_id,))
    inv = [dict(r) for r in cur.fetchall()]
    conn.close()

    return {
        "won_item": won_item,
        "balance": new_balance,
        "inventory": inv
    }

@app.post("/api/sell_item")
async def api_sell_item(request: Request):
    data = await request.json()
    user_id = int(data.get("user_id", 0))
    inv_id = int(data.get("inv_id", 0))

    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT * FROM inventory WHERE id = ? AND user_id = ?", (inv_id, user_id))
    item = cur.fetchone()
    if not item:
        conn.close()
        return JSONResponse(status_code=404, content={"error": "Предмет не найден"})

    cur.execute("DELETE FROM inventory WHERE id = ?", (inv_id,))
    cur.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?", (item["item_price"], user_id))
    conn.commit()

    cur.execute("SELECT balance FROM users WHERE user_id = ?", (user_id,))
    new_bal = cur.fetchone()["balance"]
    cur.execute("SELECT * FROM inventory WHERE user_id = ? ORDER BY id DESC", (user_id,))
    inv = [dict(r) for r in cur.fetchall()]
    conn.close()

    return {"balance": new_bal, "inventory": inv}

@app.post("/api/withdraw_item")
async def api_withdraw_item(request: Request):
    data = await request.json()
    user_id = int(data.get("user_id", 0))
    inv_id = int(data.get("inv_id", 0))
    pubg_id = str(data.get("pubg_id", "")).strip()

    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT * FROM inventory WHERE id = ? AND user_id = ?", (inv_id, user_id))
    item = cur.fetchone()
    cur.execute("SELECT * FROM users WHERE user_id = ?", (user_id,))
    user = cur.fetchone()

    if not item or not user:
        conn.close()
        return JSONResponse(status_code=404, content={"error": "Предмет не найден"})

    cur.execute("DELETE FROM inventory WHERE id = ?", (inv_id,))
    conn.commit()

    cur.execute("SELECT * FROM inventory WHERE user_id = ? ORDER BY id DESC", (user_id,))
    inv = [dict(r) for r in cur.fetchall()]
    conn.close()

    try:
        uname = f"@{user['username']}" if user["username"] else f"ID {user_id}"
        await bot.send_message(
            ADMIN_ID,
            f"📤 <b>Заявка на вывод скина!</b>\n"
            f"Игрок: {uname}\n"
            f"Предмет: <b>{item['item_name']}</b> ({item['item_price']} UC)\n"
            f"PUBG ID: <code>{pubg_id or 'Не указан'}</code>",
            parse_mode="HTML"
        )
    except Exception:
        pass

    return {"inventory": inv}

@app.post("/api/upgrade")
async def api_upgrade(request: Request):
    data = await request.json()
    user_id = int(data.get("user_id", 0))
    inv_id = int(data.get("inv_id", 0))
    target_item_id = int(data.get("target_item_id", 0))

    conn = get_db()
    cur = conn.cursor()

    cur.execute("SELECT * FROM inventory WHERE id = ? AND user_id = ?", (inv_id, user_id))
    source = cur.fetchone()
    cur.execute("SELECT * FROM items WHERE id = ?", (target_item_id,))
    target = cur.fetchone()

    if not source or not target:
        conn.close()
        return JSONResponse(status_code=404, content={"error": "Выберите оба скина"})

    if float(target["price"]) <= float(source["item_price"]):
        conn.close()
        return JSONResponse(status_code=400, content={"error": "Целевой скин должен быть дороже вашего"})

    raw_chance = (float(source["item_price"]) / float(target["price"])) * 100.0 * 0.72
    chance = round(min(max(raw_chance, 1.0), 75.0), 1)

    roll = round(random.uniform(0.0, 100.0), 2)
    success = roll <= chance

    cur.execute("DELETE FROM inventory WHERE id = ?", (inv_id,))
    if success:
        cur.execute(
            "INSERT INTO inventory (user_id, item_name, item_price, item_image, rarity) VALUES (?, ?, ?, ?, ?)",
            (user_id, target["name"], target["price"], target["image"], target["rarity"])
        )

    conn.commit()
    cur.execute("SELECT * FROM inventory WHERE user_id = ? ORDER BY id DESC", (user_id,))
    inv = [dict(r) for r in cur.fetchall()]
    conn.close()

    return {
        "success": success,
        "chance": chance,
        "roll": roll,
        "target": dict(target),
        "inventory": inv
    }

@app.post("/api/create_stars_invoice")
async def api_create_stars_invoice(request: Request):
    data = await request.json()
    user_id = int(data.get("user_id", 0))
    uc_amount = float(data.get("uc_amount", 0))

    if uc_amount < 10:
        return JSONResponse(status_code=400, content={"error": "Минимум 10 UC"})

    stars_amount = max(1, round(uc_amount * 1.5))

    link = await bot.create_invoice_link(
        title=f"Пополнение {int(uc_amount)} UC",
        description=f"Зачисление {int(uc_amount)} UC в FOUNDER CASE (Курс: 1.5 Stars = 1 UC)",
        payload=f"stars_{user_id}_{int(uc_amount)}",
        currency="XTR",
        prices=[LabeledPrice(label=f"{int(uc_amount)} UC", amount=stars_amount)]
    )
    return {"invoice_link": link, "stars_amount": stars_amount}

@app.post("/api/admin/give_uc")
async def api_admin_give_uc(request: Request):
    data = await request.json()
    if int(data.get("admin_id", 0)) != ADMIN_ID:
        raise HTTPException(status_code=403)

    target_id = int(data.get("target_id", 0))
    amount = float(data.get("amount", 0))
    count_in_top = bool(data.get("count_in_top", True))

    conn = get_db()
    cur = conn.cursor()
    if count_in_top and amount > 0:
        cur.execute(
            "UPDATE users SET balance = balance + ?, weekly_donated = COALESCE(weekly_donated, 0) + ? WHERE user_id = ?",
            (amount, amount, target_id)
        )
    else:
        cur.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?", (amount, target_id))
    conn.commit()
    conn.close()
    return {"ok": True}

@app.post("/api/admin/create_full_case")
async def api_admin_create_full_case(request: Request):
    data = await request.json()
    if int(data.get("admin_id", 0)) != ADMIN_ID:
        raise HTTPException(status_code=403)

    name = str(data.get("name", "НОВЫЙ КЕЙС")).strip()
    badge = str(data.get("badge", "NEW")).strip()
    price = float(data.get("price", 100))
    image = str(data.get("image", "🎁")).strip() or "🎁"
    items_list = data.get("items", [])

    conn = get_db()
    cur = conn.cursor()
    cur.execute(
        "INSERT INTO cases (name, badge, price, image) VALUES (?, ?, ?, ?)",
        (name, badge, price, image)
    )
    case_id = cur.lastrowid

    for it in items_list:
        cur.execute(
            "INSERT INTO items (case_id, name, price, image, rarity, weight, is_uc) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                case_id,
                str(it.get("name", "Скин")),
                float(it.get("price", 100)),
                str(it.get("image", "🔫")) or "🔫",
                str(it.get("rarity", "purple")),
                float(it.get("weight", 10.0)),
                int(it.get("is_uc", 0))
            )
        )

    conn.commit()
    conn.close()
    return {"ok": True, "case_id": case_id}

@app.post("/api/admin/delete_case")
async def api_admin_delete_case(request: Request):
    data = await request.json()
    if int(data.get("admin_id", 0)) != ADMIN_ID:
        raise HTTPException(status_code=403)

    case_id = int(data.get("case_id", 0))
    conn = get_db()
    cur = conn.cursor()
    cur.execute("DELETE FROM items WHERE case_id = ?", (case_id,))
    cur.execute("DELETE FROM cases WHERE id = ?", (case_id,))
    conn.commit()
    conn.close()
    return {"ok": True}

@app.post("/api/admin/reward_top")
async def api_admin_reward_top(request: Request):
    data = await request.json()
    if int(data.get("admin_id", 0)) != ADMIN_ID:
        raise HTTPException(status_code=403, detail="Access denied")

    prizes = [5000.0, 2500.0, 1000.0]
    conn = get_db()
    cur = conn.cursor()
    cur.execute("""
        SELECT user_id, username, first_name, COALESCE(weekly_donated, 0) AS w_don
        FROM users
        WHERE COALESCE(weekly_donated, 0) > 0
        ORDER BY w_don DESC
        LIMIT 3
    """)
    winners = cur.fetchall()
    rewarded = []

    for idx, w in enumerate(winners):
        prize = prizes[idx]
        uid = w["user_id"] if isinstance(w, dict) or hasattr(w, "keys") else w[0]
        uname = (w["username"] if isinstance(w, dict) or hasattr(w, "keys") else w[1]) or ""
        fname = (w["first_name"] if isinstance(w, dict) or hasattr(w, "keys") else w[2]) or "Игрок"

        cur.execute("UPDATE users SET balance = COALESCE(balance, 0) + ? WHERE user_id = ?", (prize, uid))
        rewarded.append({
            "place": idx + 1,
            "user_id": uid,
            "username": uname,
            "first_name": fname,
            "prize": prize
        })

        try:
            await bot.send_message(
                uid,
                f"🏆 <b>Поздравляем!</b> Вы заняли <b>{idx + 1}-е место</b> в топе донатеров недели FOUNDER CASE!\n"
                f"🎁 Ваш приз: <b>{int(prize)} UC</b> уже зачислен на баланс.",
                parse_mode="HTML"
            )
        except Exception:
            pass

    cur.execute("UPDATE users SET weekly_donated = 0")
    conn.commit()
    conn.close()

    return {"ok": True, "rewarded": rewarded}


async def main():
    init_db()
    await bot.delete_webhook(drop_pending_updates=True)

    port = int(os.environ.get("PORT", 10000))
    config = uvicorn.Config(app, host="0.0.0.0", port=port, log_level="info")
    server = uvicorn.Server(config)

    await asyncio.gather(
        server.serve(),
        dp.start_polling(bot)
    )


if __name__ == "__main__":
    asyncio.run(main())
