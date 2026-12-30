import os
import json
import time
import random
import asyncio
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.responses import HTMLResponse, JSONResponse
from aiogram import Bot, Dispatcher, types
from aiogram.filters import CommandStart, Command
from aiogram.types import WebAppInfo, InlineKeyboardMarkup, InlineKeyboardButton
import uvicorn

BOT_TOKEN = os.getenv("BOT_TOKEN", "")
WEBAPP_URL = os.getenv("WEBAPP_URL", "")
ADMIN_ID = 1840933144
UC_TO_RUB = 1.25  # Курс вывода 1 UC = 1.25 ₽ (660 UC = 825 ₽)

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()

users_db = {}
active_sessions = {}
live_drops = []
invoices_db = []
withdrawals_db = []

SKINS = [
    {"id": 1, "name": "M416 Ледник (Glacier)", "price": 18000, "rarity": "MYTHIC", "img": "❄️"},
    {"id": 2, "name": "M416 Шут (The Fool)", "price": 16500, "rarity": "MYTHIC", "img": "🃏"},
    {"id": 3, "name": "M416 Рёв ящера", "price": 14000, "rarity": "MYTHIC", "img": "🦖"},
    {"id": 4, "name": "M416 Техноядро", "price": 11500, "rarity": "MYTHIC", "img": "⚡"},
    {"id": 5, "name": "Костюм-X Ворон", "price": 22000, "rarity": "MYTHIC", "img": "🦅"},
    {"id": 6, "name": "Костюм-X Посейдон", "price": 20000, "rarity": "MYTHIC", "img": "🔱"},
    {"id": 7, "name": "Костюм-X Фараон", "price": 25000, "rarity": "MYTHIC", "img": "👑"},
    {"id": 8, "name": "Костюм-X Лавина", "price": 19000, "rarity": "MYTHIC", "img": "🏔️"},
    {"id": 9, "name": "Костлявый капитан (Old)", "price": 8500, "rarity": "LEGENDARY", "img": "☠️"},
    {"id": 10, "name": "Костюм Миссия (Old)", "price": 7200, "rarity": "LEGENDARY", "img": "🕵️"},
    {"id": 11, "name": "AKM Ледник", "price": 6500, "rarity": "LEGENDARY", "img": "🧊"},
    {"id": 12, "name": "AWM Полевой командир", "price": 3800, "rarity": "LEGENDARY", "img": "🎯"},
    {"id": 13, "name": "Маска Шута (Old)", "price": 2400, "rarity": "EPIC", "img": "🎭"},
    {"id": 14, "name": "Сковорода Граффити", "price": 850, "rarity": "EPIC", "img": "🍳"},
    {"id": 15, "name": "Шлем Спецназ (Ур. 3)", "price": 320, "rarity": "RARE", "img": "🪖"},
    {"id": 16, "name": "Рюкзак Выжившего", "price": 60, "rarity": "COMMON", "img": "🎒"},
]

CASES = [
    {"id": 1, "name": "Стартовый Аирдроп", "sub": "ШАНС НА ОКУП", "price": 20, "tag": "FREE", "img": "📦", "items": [12, 13, 14, 15, 16]},
    {"id": 2, "name": "Ледяной Шторм M416", "sub": "ЛЕДНИК • ШУТ • ЯЩЕР", "price": 660, "tag": "ХИТ", "img": "❄️", "items": [1, 2, 3, 4, 11, 14, 15]},
    {"id": 3, "name": "Олд Скул Легенды", "sub": "КОСТЛЯВЫЙ КАПИТАН • МИССИЯ", "price": 1200, "tag": "OLD", "img": "☠️", "items": [9, 10, 11, 13, 14, 15]},
    {"id": 4, "name": "Костюмы X-Suit", "sub": "ФАРАОН • ВОРОН • ПОСЕЙДОН", "price": 2500, "tag": "TOP", "img": "👑", "items": [5, 6, 7, 8, 9, 12]},
]

def get_user(user_id: int, username: str = "Игрок"):
    active_sessions[user_id] = time.time()
    if user_id not in users_db:
        users_db[user_id] = {
            "id": user_id,
            "username": username,
            "balance": 20,  # 20 халявных UC за вход
            "deposited": 0,
            "withdrawn": 0,
            "inventory": []
        }
    elif username and username != "Игрок":
        users_db[user_id]["username"] = username
    return users_db[user_id]

def get_online_count():
    now = time.time()
    active = [uid for uid, ts in active_sessions.items() if now - ts < 300]
    return max(1, len(active))

def add_live_drop(username: str, skin: dict, spent: float):
    profit = round(skin["price"] - spent)
    live_drops.insert(0, {
        "user": username[:12],
        "skin": skin["name"],
        "img": skin["img"],
        "rarity": skin["rarity"],
        "profit": profit
    })
    if len(live_drops) > 15:
        live_drops.pop()

@dp.message(CommandStart())
async def cmd_start(message: types.Message):
    uname = message.from_user.username or message.from_user.first_name or "Игрок"
    get_user(message.from_user.id, uname)
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔥 ИГРАТЬ В FOUNDER CASE", web_app=WebAppInfo(url=WEBAPP_URL))]
    ])
    await message.answer(
        "🪂 **Добро пожаловать в FOUNDER CASE!**\n\n"
        "Открывай кейсы с **M416 Ледник**, **Костюмами-X** и олд-скинами (**Костлявый капитан**, **Миссия**).\n"
        "🎁 Тебе начислено **20 халявных UC** за вход!\n"
        "💸 Вывод от **660 UC** на аккаунт PUBG или на карту в рублях.",
        reply_markup=kb,
        parse_mode="Markdown"
    )

@dp.message(Command("admin"))
async def cmd_admin(message: types.Message):
    if message.from_user.id != ADMIN_ID:
        return
    total_dep = sum(i["uc"] for i in invoices_db if i["status"] == "paid")
    total_rub = sum(i["rub"] for i in invoices_db if i["status"] == "paid")
    total_wd = sum(w["uc"] for w in withdrawals_db if w["status"] == "done")
    await message.answer(
        f"📊 **Статистика FOUNDER CASE**\n\n"
        f"👥 Игроков в базе: **{len(users_db)}** (онлайн: **{get_online_count()}**)\n"
        f"💰 Пополнено: **{total_dep} UC** ({total_rub} ₽)\n"
        f"📤 Выведено: **{total_wd} UC**\n"
        f"📈 Чистая прибыль: **{round((total_dep - total_wd) * UC_TO_RUB, 2)} ₽**\n"
        f"🧾 Инвойсов: **{len(invoices_db)}** | Заявок на вывод: **{len(withdrawals_db)}**",
        parse_mode="Markdown"
    )

async def start_bot():
    await bot.delete_webhook(drop_pending_updates=True)
    await dp.start_polling(bot)

@asynccontextmanager
async def lifespan(app: FastAPI):
    task = asyncio.create_task(start_bot())
    yield
    task.cancel()

app = FastAPI(lifespan=lifespan)

@app.get("/", response_class=HTMLResponse)
async def index():
    with open("index.html", "r", encoding="utf-8") as f:
        html = f.read()
    html = html.replace("__SKINS_JSON__", json.dumps(SKINS, ensure_ascii=False))
    html = html.replace("__CASES_JSON__", json.dumps(CASES, ensure_ascii=False))
    return HTMLResponse(content=html)

@app.get("/api/state/{user_id}")
async def api_state(user_id: int, username: str = "Игрок"):
    user = get_user(user_id, username)
    return {
        "user": user,
        "online": get_online_count(),
        "drops": live_drops,
        "is_admin": user_id == ADMIN_ID
    }

@app.post("/api/open_case")
async def api_open_case(data: dict):
    user_id = int(data.get("user_id", 1))
    case_id = int(data.get("case_id"))
    user = get_user(user_id)
    case = next((c for c in CASES if c["id"] == case_id), None)
    if not case or user["balance"] < case["price"]:
        return JSONResponse({"error": "Недостаточно UC. Пополните баланс!"}, status_code=400)
    user["balance"] -= case["price"]
    available_skins = [s for s in SKINS if s["id"] in case["items"]]
    weights = [15000 / s["price"] for s in available_skins]
    won_skin = random.choices(available_skins, weights=weights, k=1)[0]
    user["inventory"].append(won_skin)
    add_live_drop(user["username"], won_skin, case["price"])
    return {"skin": won_skin, "balance": user["balance"], "inventory": user["inventory"], "drops": live_drops}

@app.post("/api/upgrade")
async def api_upgrade(data: dict):
    user_id = int(data.get("user_id", 1))
    bet_amount = float(data.get("bet_amount", 0))
    target_skin_id = int(data.get("target_skin_id"))
    user = get_user(user_id)
    target_skin = next((s for s in SKINS if s["id"] == target_skin_id), None)
    if not target_skin or bet_amount <= 0 or user["balance"] < bet_amount:
        return JSONResponse({"error": "Неверная сумма ставки или мало UC"}, status_code=400)
    chance = min(80.0, round((bet_amount / target_skin["price"]) * 90, 2))
    user["balance"] -= bet_amount
    roll = random.uniform(0, 100)
    win = roll <= chance
    if win:
        user["inventory"].append(target_skin)
        add_live_drop(user["username"], target_skin, bet_amount)
    return {"win": win, "roll": round(roll, 2), "chance": chance, "target_skin": target_skin, "balance": user["balance"], "inventory": user["inventory"], "drops": live_drops}

@app.post("/api/sell")
async def api_sell(data: dict):
    user_id = int(data.get("user_id", 1))
    index = int(data.get("index"))
    user = get_user(user_id)
    if 0 <= index < len(user["inventory"]):
        item = user["inventory"].pop(index)
        user["balance"] += item["price"]
        return {"balance": user["balance"], "inventory": user["inventory"]}
    return JSONResponse({"error": "Предмет не найден"}, status_code=400)

@app.post("/api/create_invoice")
async def api_create_invoice(data: dict):
    user_id = int(data.get("user_id", 1))
    uc = int(data.get("uc", 60))
    rub = int(data.get("rub", 85))
    user = get_user(user_id)
    inv_id = len(invoices_db) + 1001
    inv = {
        "id": inv_id,
        "user_id": user_id,
        "username": user["username"],
        "uc": uc,
        "rub": rub,
        "status": "pending",
        "time": time.strftime("%H:%M")
    }
    invoices_db.insert(0, inv)
    try:
        await bot.send_message(
            ADMIN_ID,
            f"🧾 **Новый инвойс #{inv_id}**\n"
            f"Игрок: @{user['username']} (ID: `{user_id}`)\n"
            f"Пакет: **{uc} UC** на сумму **{rub} ₽**\n"
            f"Подтвердить оплату можно в Админ-панели приложения.",
            parse_mode="Markdown"
        )
    except Exception:
        pass
    return {"invoice": inv}

@app.post("/api/withdraw")
async def api_withdraw(data: dict):
    user_id = int(data.get("user_id", 1))
    amount_uc = int(data.get("amount_uc", 0))
    method = data.get("method", "PUBG ID")
    requisites = str(data.get("requisites", "")).strip()
        user, _ = get_user(user_id)
    if amount_uc < 660:
        return JSONResponse({"error": "Минимальный вывод — от 660 UC"}, status_code=400)
    if user["balance"] < amount_uc or not requisites:
        return JSONResponse({"error": "Недостаточно UC или не указаны реквизиты"}, status_code=400)
    user["balance"] -= amount_uc
    user["withdrawn"] += amount_uc
    rub_sum = round(amount_uc * UC_TO_RUB)
    req_id = len(withdrawals_db) + 501
    req = {
        "id": req_id,
        "user_id": user_id,
        "username": user["username"],
        "uc": amount_uc,
        "rub": rub_sum,
        "method": method,
        "requisites": requisites,
        "status": "pending",
        "time": time.strftime("%H:%M")
    }
    withdrawals_db.insert(0, req)
    try:
        await bot.send_message(
            ADMIN_ID,
            f"📤 **Заявка на вывод #{req_id}**\n"
            f"Игрок: @{user['username']} (ID: `{user_id}`)\n"
            f"Сумма: **{amount_uc} UC** ({rub_sum} ₽)\n"
            f"Способ: **{method}**\n"
            f"Реквизиты: `{requisites}`",
            parse_mode="Markdown"
        )
    except Exception:
        pass
    return {"balance": user["balance"], "message": f"Заявка #{req_id} на {amount_uc} UC отправлена!"}

@app.get("/api/admin/{admin_id}")
async def api_admin(admin_id: int):
    if admin_id != ADMIN_ID:
        return JSONResponse({"error": "Нет доступа"}, status_code=403)
    paid_uc = sum(i["uc"] for i in invoices_db if i["status"] == "paid")
    paid_rub = sum(i["rub"] for i in invoices_db if i["status"] == "paid")
    wd_uc = sum(w["uc"] for w in withdrawals_db if w["status"] == "done")
    profit_rub = round(paid_rub - (wd_uc * UC_TO_RUB))
    return {
        "stats": {
            "users_count": len(users_db),
            "paid_uc": paid_uc,
            "paid_rub": paid_rub,
            "wd_uc": wd_uc,
            "profit_rub": profit_rub
        },
        "invoices": invoices_db[:30],
        "withdrawals": withdrawals_db[:30]
    }

@app.post("/api/admin/approve_invoice")
async def api_approve_invoice(data: dict):
    if int(data.get("admin_id", 0)) != ADMIN_ID:
        return JSONResponse({"error": "Нет доступа"}, status_code=403)
    inv_id = int(data.get("inv_id"))
    inv = next((i for i in invoices_db if i["id"] == inv_id), None)
    if inv and inv["status"] == "pending":
        inv["status"] = "paid"
        u, _ = get_user(inv["user_id"])
        u["balance"] += inv["uc"]
        u["deposited"] += inv["uc"]
        try:
            await bot.send_message(inv["user_id"], f"✅ Оплата по инвойсу #{inv_id} подтверждена! Начислено **{inv['uc']} UC**.", parse_mode="Markdown")
        except Exception:
            pass
    return {"ok": True}

@app.post("/api/admin/complete_withdraw")
async def api_complete_withdraw(data: dict):
    if int(data.get("admin_id", 0)) != ADMIN_ID:
        return JSONResponse({"error": "Нет доступа"}, status_code=403)
    req_id = int(data.get("req_id"))
    req = next((w for w in withdrawals_db if w["id"] == req_id), None)
    if req and req["status"] == "pending":
        req["status"] = "done"
        try:
            await bot.send_message(req["user_id"], f"✅ Ваша заявка на вывод **#{req_id}** ({req['uc']} UC) выполнена!", parse_mode="Markdown")
        except Exception:
            pass
    return {"ok": True}

if __name__ == "__main__":
    port = int(os.getenv("PORT", 8000))
    uvicorn.run(app, host="0.0.0.0", port=port)
