import os
import random
import asyncio
import os
import json
import random
import asyncio
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.templating import Jinja2Templates
from aiogram import Bot, Dispatcher, types
from aiogram.filters import CommandStart
from aiogram.types import WebAppInfo, InlineKeyboardMarkup, InlineKeyboardButton
import uvicorn

BOT_TOKEN = os.getenv("BOT_TOKEN", "")
WEBAPP_URL = os.getenv("WEBAPP_URL", "")

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()
templates = Jinja2Templates(directory=".")

users_db = {}

SKINS = [
    {"id": 1, "name": "M416 Ледник", "price": 15000, "rarity": "MYTHIC", "img": "❄️"},
    {"id": 2, "name": "Костюм Ворон", "price": 12000, "rarity": "MYTHIC", "img": "🦅"},
    {"id": 3, "name": "AKM Адское пламя", "price": 4500, "rarity": "LEGENDARY", "img": "🔥"},
    {"id": 4, "name": "AWM Полевой командир", "price": 3200, "rarity": "LEGENDARY", "img": "🎯"},
    {"id": 5, "name": "Сковорода Граффити", "price": 850, "rarity": "EPIC", "img": "🍳"},
    {"id": 6, "name": "Шлем Спецназ (Ур. 3)", "price": 400, "rarity": "RARE", "img": "🪖"},
    {"id": 7, "name": "Рюкзак Выжившего", "price": 150, "rarity": "COMMON", "img": "🎒"},
]

CASES = [
    {"id": 1, "name": "Ящик Аирдропа", "sub": "5 КАРТ • ОРУЖИЕ", "price": 500, "tag": "ХИТ", "img": "📦", "items": [4, 5, 6, 7]},
    {"id": 2, "name": "Ледяной Шторм", "sub": "5 КАРТ • ЛЕДНИК", "price": 1500, "tag": "NEW", "img": "🧊", "items": [1, 3, 5, 6]},
    {"id": 3, "name": "Королевская Битва", "sub": "5 КАРТ • МИФИЧЕСКИЙ", "price": 3000, "tag": "TOP", "img": "👑", "items": [1, 2, 3, 4]},
    {"id": 4, "name": "Секретный груз", "sub": "5 КАРТ • ЛЕГЕНДАРНЫЙ", "price": 2500, "tag": "HOT", "img": "☢️", "items": [1, 2, 3, 4, 5]},
]

def get_user(user_id: int):
    if user_id not in users_db:
        users_db[user_id] = {"balance": 1000, "inventory": []}
    return users_db[user_id]

@dp.message(CommandStart())
async def cmd_start(message: types.Message):
    get_user(message.from_user.id)
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔥 ИГРАТЬ В FOUNDER CASE", web_app=WebAppInfo(url=WEBAPP_URL))]
    ])
    await message.answer(
        "🪂 **Добро пожаловать в FOUNDER CASE!**\n\n"
        "Открывай сезонные аирдропы, делай апгрейды до **M416 Ледник** и собирай топовый инвентарь PUBG.\n"
        "🎁 Тебе начислено **1 000 UC** на первый дроп!",
        reply_markup=kb,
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
    html = html.replace("{{ skins | tojson }}", json.dumps(SKINS, ensure_ascii=False))
    html = html.replace("{{ cases | tojson }}", json.dumps(CASES, ensure_ascii=False))
    return HTMLResponse(content=html)


@app.get("/api/user/{user_id}")
async def api_user(user_id: int):
    return get_user(user_id)

@app.post("/api/open_case")
async def api_open_case(data: dict):
    user_id = int(data.get("user_id", 1))
    case_id = int(data.get("case_id"))
    user = get_user(user_id)
    case = next((c for c in CASES if c["id"] == case_id), None)
    if not case or user["balance"] < case["price"]:
        return JSONResponse({"error": "Недостаточно UC на балансе"}, status_code=400)
    user["balance"] -= case["price"]
    available_skins = [s for s in SKINS if s["id"] in case["items"]]
    weights = [10000 / s["price"] for s in available_skins]
    won_skin = random.choices(available_skins, weights=weights, k=1)[0]
    user["inventory"].append(won_skin)
    return {"skin": won_skin, "balance": user["balance"], "inventory": user["inventory"]}

@app.post("/api/upgrade")
async def api_upgrade(data: dict):
    user_id = int(data.get("user_id", 1))
    bet_amount = float(data.get("bet_amount", 0))
    target_skin_id = int(data.get("target_skin_id"))
    user = get_user(user_id)
    target_skin = next((s for s in SKINS if s["id"] == target_skin_id), None)
    if not target_skin or bet_amount <= 0 or user["balance"] < bet_amount:
        return JSONResponse({"error": "Неверная сумма ставки или не хватает UC"}, status_code=400)
    chance = min(80.0, round((bet_amount / target_skin["price"]) * 92, 2))
    user["balance"] -= bet_amount
    roll = random.uniform(0, 100)
    win = roll <= chance
    if win:
        user["inventory"].append(target_skin)
    return {"win": win, "roll": round(roll, 2), "chance": chance, "target_skin": target_skin, "balance": user["balance"], "inventory": user["inventory"]}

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

if __name__ == "__main__":
    port = int(os.getenv("PORT", 8000))
    uvicorn.run(app, host="0.0.0.0", port=port)
