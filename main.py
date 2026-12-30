import os
import json
import time
import random
import asyncio
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.responses import HTMLResponse, JSONResponse
from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import CommandStart, Command
from aiogram.types import WebAppInfo, InlineKeyboardMarkup, InlineKeyboardButton, LabeledPrice
import uvicorn

BOT_TOKEN = os.getenv("BOT_TOKEN", "")
WEBAPP_URL = os.getenv("WEBAPP_URL", "")
ADMIN_ID = 1840933144
MANAGER_USERNAME = "твой_юзернейм_без_собачки"

STAR_TO_UC = 1.5
RUB_TO_UC = 1.5
STAR_TO_RUB = 1.3
UC_TO_RUB = 1 / RUB_TO_UC
REF_BONUS = 5

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()

users_db = {}
active_sessions = {}
live_drops = []
invoices_db = []
withdrawals_db = []
BOT_USERNAME = ""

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

def get_user(user_id: int, username: str = "Игрок", referrer_id: int = None):
    active_sessions[user_id] = time.time()
    is_new = user_id not in users_db
    if is_new:
        users_db[user_id] = {
            "id": user_id,
            "username": username,
            "balance": 20,
            "deposited": 0,
            "withdrawn": 0,
            "referrals": 0,
            "ref_earned": 0,
            "invited_by": None,
            "inventory": []
        }
        if referrer_id and referrer_id != user_id and referrer_id in users_db:
            users_db[user_id]["invited_by"] = referrer_id
            users_db[referrer_id]["balance"] += REF_BONUS
            users_db[referrer_id]["referrals"] += 1
            users_db[referrer_id]["ref_earned"] += REF_BONUS
    elif username and username != "Игрок":
        users_db[user_id]["username"] = username
    return users_db[user_id], is_new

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
    args = message.text.split()
    ref_id = None
    if len(args) > 1 and args[1].startswith("ref_"):
        try:
            ref_id = int(args[1].replace("ref_", ""))
        except ValueError:
            ref_id = None

    user, is_new = get_user(message.from_user.id, uname, ref_id)
    if is_new and user["invited_by"]:
        try:
            await bot.send_message(user["invited_by"], f"🎉 По вашей ссылке зашёл друг (**@{uname}**)! Начислено **+{REF_BONUS} UC**.", parse_mode="Markdown")
        except Exception:
            pass

    ref_link = f"https://t.me{BOT_USERNAME}?start=ref_{message.from_user.id}" if BOT_USERNAME else ""
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔥 ИГРАТЬ В FOUNDER CASE", web_app=WebAppInfo(url=WEBAPP_URL))]
    ])
    await message.answer(
        "🪂 **Добро пожаловать в FOUNDER CASE!**\n\n"
        "Открывай кейсы с **M416 Ледник**, **Костюмами-X** и олд-скинами (**Костлявый капитан**, **Миссия**).\n"
        "🎁 Тебе начислено **20 халявных UC** за вход!\n"
        f"👥 Приглашай друзей и получай **+{REF_BONUS} UC** за каждого:\n`{ref_link}`",
        reply_markup=kb,
        parse_mode="Markdown"
    )

@dp.pre_checkout_query()
async def process_pre_checkout(pre_checkout_query: types.PreCheckoutQuery):
    await bot.answer_pre_checkout_query(pre_checkout_query.id, ok=True)

@dp.message(F.successful_payment)
async def process_successful_payment(message: types.Message):
    payload = message.successful_payment.invoice_payload
    parts = payload.split("_")
    if len(parts) >= 4 and parts[0] == "stars":
        inv_id = int(parts[1])
        user_id = int(parts[2])
        uc_amount = int(parts[3])
        stars_paid = message.successful_payment.total_amount

        u, _ = get_user(user_id)
        u["balance"] += uc_amount
        u["deposited"] += uc_amount

        inv = next((i for i in invoices_db if i["id"] == inv_id), None)
        if inv:
            inv["status"] = "paid"
        else:
            invoices_db.insert(0, {
                "id": inv_id,
                "user_id": user_id,
                "username": u["username"],
                "uc": uc_amount,
                "stars": stars_paid,
                "rub": round(stars_paid * STAR_TO_RUB, 2),
                "status": "paid",
                "time": time.strftime("%H:%M")
            })

        await message.answer(f"⭐️ Оплата **{stars_paid} Stars** прошла успешно!\nНа ваш баланс начислено **{uc_amount} UC**.", parse_mode="Markdown")
        try:
            await bot.send_message(
                ADMIN_ID,
                f"⭐️ **Оплата Stars #{inv_id}**\n"
                f"Игрок: @{u['username']} (ID: `{user_id}`)\n"
                f"Оплачено: **{stars_paid} Stars** (~{round(stars_paid * STAR_TO_RUB, 2)} ₽)\n"
                f"Начислено: **{uc_amount} UC**",
                parse_mode="Markdown"
            )
        except Exception:
            pass

@dp.message(Command("admin"))
async def cmd_admin(message: types.Message):
    if message.from_user.id != ADMIN_ID:
        return
    paid_uc = sum(i["uc"] for i in invoices_db if i["status"] == "paid")
    paid_stars = sum(i.get("stars", 0) for i in invoices_db if i["status"] == "paid")
    paid_rub = sum(i["rub"] for i in invoices_db if i["status"] == "paid")
    wd_uc = sum(w["uc"] for w in withdrawals_db if w["status"] == "done")
    await message.answer(
        f"📊 **Статистика FOUNDER CASE**\n\n"
        f"👥 Игроков: **{len(users_db)}** (онлайн: **{get_online_count()}**)\n"
        f"⭐️ Stars: **{paid_stars} ⭐️** | Рублями: **{round(paid_rub, 2)} ₽**\n"
        f"💎 Выдано депозитами: **{paid_uc} UC**\n"
        f"📤 Выведено игроками: **{wd_uc} UC**\n"
        f"📈 Чистая прибыль: **{round(paid_rub - (wd_uc * UC_TO_RUB), 2)} ₽**",
        parse_mode="Markdown"
    )

async def start_bot():
    global BOT_USERNAME
    me = await bot.get_me()
    BOT_USERNAME = me.username or ""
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
    user, _ = get_user(user_id, username)
    ref_link = f"https://t.me{BOT_USERNAME}?start=ref_{user_id}" if BOT_USERNAME else f"https://t.me_{user_id}"
    return {"user": user, "online": get_online_count(), "drops": live_drops, "ref_link": ref_link, "is_admin": user_id == ADMIN_ID}

@app.post("/api/create_stars_invoice")
async def api_create_stars_invoice(data: dict):
    user_id = int(data.get("user_id", 1))
    stars = int(data.get("stars", 100))
    uc = int(round(stars * STAR_TO_UC))
    user, _ = get_user(user_id)
    inv_id = len(invoices_db) + 1001
    rub_est = round(stars * STAR_TO_RUB, 2)

    inv = {"id": inv_id, "user_id": user_id, "username": user["username"], "uc": uc, "stars": stars, "rub": rub_est, "status": "pending", "time": time.strftime("%H:%M")}
    invoices_db.insert(0, inv)

    try:
                link = await bot.create_invoice_link(
            title=f"Пополнение {uc} UC — FOUNDER CASE",
            description=f"Конвертация {stars} Telegram Stars в {uc} игровых UC",
            payload=f"stars_{inv_id}_{user_id}_{uc}",
                        payload=f"stars_{inv_id}_{user_id}_{uc}",
            currency="XTR",
            prices=[LabeledPrice(label=f"{uc} UC", amount=stars)]
        )
        return {"invoice_link": link, "invoice_id": inv_id}
    except Exception as e:
        return JSONResponse({"error": f"Ошибка создания счёта Stars: {str(e)}"}, status_code=400)

@app.post("/api/create_rub_invoice")
async def api_create_rub_invoice(data: dict):
    user_id = int(data.get("user_id", 1))
    rub = int(data.get("rub", 100))
    uc = int(round(rub * RUB_TO_UC))
    user, _ = get_user(user_id)
    inv_id = len(invoices_db) + 1001

    inv = {
        "id": inv_id,
        "user_id": user_id,
        "username": user["username"],
        "uc": uc,
        "stars": 0,
        "rub": rub,
        "method": "СБП / Карта (Менеджер)",
        "status": "pending",
        "time": time.strftime("%H:%M")
    }
    invoices_db.insert(0, inv)

    try:
        await bot.send_message(
            ADMIN_ID,
            f"💳 **Заявка на оплату по СБП / Карте #{inv_id}**\n"
            f"Игрок: @{user['username']} (ID: `{user_id}`)\n"
            f"Сумма к оплате: **{rub} ₽**\n"
            f"К зачислению: **{uc} UC**\n"
            f"После проверки чека подтверди инвойс в Админ-панели.",
            parse_mode="Markdown"
        )
    except Exception:
        pass

    msg_text = f"Здравствуйте! Хочу оплатить инвойс #{inv_id} на {rub} ₽ ({uc} UC) в FOUNDER CASE."
    return {"invoice": inv, "manager_username": MANAGER_USERNAME, "msg_text": msg_text}

@app.post("/api/open_case")
async def api_open_case(data: dict):
    user_id = int(data.get("user_id", 1))
    case_id = int(data.get("case_id"))
    user, _ = get_user(user_id)
    case = next((c for c in CASES if c["id"] == case_id), None)
    if not case or user["balance"] < case["price"]:
        return JSONResponse({"error": "Недостаточно UC. Пополните звёздами или через менеджера!"}, status_code=400)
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
    user, _ = get_user(user_id)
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
    user, _ = get_user(user_id)
    if 0 <= index < len(user["inventory"]):
        item = user["inventory"].pop(index)
        user["balance"] += item["price"]
        return {"balance": user["balance"], "inventory": user["inventory"]}
    return JSONResponse({"error": "Предмет не найден"}, status_code=400)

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
    req = {"id": req_id, "user_id": user_id, "username": user["username"], "uc": amount_uc, "rub": rub_sum, "method": method, "requisites": requisites, "status": "pending", "time": time.strftime("%H:%M")}
    withdrawals_db.insert(0, req)
    try:
        await bot.send_message(ADMIN_ID, f"📤 **Заявка на вывод #{req_id}**\nИгрок: @{user['username']} (`{user_id}`)\nСумма: **{amount_uc} UC** ({rub_sum} ₽)\nСпособ: **{method}**\nРеквизиты: `{requisites}`", parse_mode="Markdown")
    except Exception:
        pass
    return {"balance": user["balance"], "message": f"Заявка #{req_id} на {amount_uc} UC отправлена!"}

@app.get("/api/admin/{admin_id}")
async def api_admin(admin_id: int):
    if admin_id != ADMIN_ID:
        return JSONResponse({"error": "Нет доступа"}, status_code=403)
    paid_uc = sum(i["uc"] for i in invoices_db if i["status"] == "paid")
    paid_stars = sum(i.get("stars", 0) for i in invoices_db if i["status"] == "paid")
    paid_rub = sum(i["rub"] for i in invoices_db if i["status"] == "paid")
    wd_uc = sum(w["uc"] for w in withdrawals_db if w["status"] == "done")
    profit_rub = round(paid_rub - (wd_uc * UC_TO_RUB))
    return {
        "stats": {"users_count": len(users_db), "paid_uc": paid_uc, "paid_stars": paid_stars, "paid_rub": paid_rub, "wd_uc": wd_uc, "profit_rub": profit_rub},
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
            await bot.send_message(inv["user_id"], f"✅ Оплата по инвойсу **#{inv_id}** ({inv['rub']} ₽) подтверждена! Начислено **{inv['uc']} UC**.", parse_mode="Markdown")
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

