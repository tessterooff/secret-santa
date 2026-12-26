import asyncio
import config
import json
from contextlib import asynccontextmanager

from aiogram import Bot, Dispatcher, F
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.filters import CommandStart, Command
from aiogram.types import (
    Message, WebAppInfo, InlineKeyboardMarkup, InlineKeyboardButton,
    KeyboardButton, ReplyKeyboardMarkup
)
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
import uvicorn

import config
import database as db

bot = Bot(token=config.BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
dp = Dispatcher()

# ---------- Telegram handlers ----------

@dp.message(CommandStart())
async def start(msg: Message):
    user = await db.get_user(msg.from_user.id)
    if user and user["blocked"]:
        await msg.answer("⛔ Вы заблокированы в боте.")
        return

    # Сохраняем базовый профиль (вишлист заполняется в webapp)
    photo = None
    try:
        photos = await bot.get_user_profile_photos(msg.from_user.id, limit=1)
        if photos.total_count > 0:
            file_id = photos.photos[0][-1].file_id
            file = await bot.get_file(file_id)
            photo = f"https://api.telegram.org/file/bot{config.BOT_TOKEN}/{file.file_path}"
    except Exception:
        pass

    await db.upsert_profile(
        msg.from_user.id,
        msg.from_user.first_name or "",
        msg.from_user.last_name or "",
        msg.from_user.username or "",
        photo or "",
    )

    kb = ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(
            text="🎄 Открыть Тайного Санту",
            web_app=WebAppInfo(url=f"{config.WEBAPP_URL}/?tg_id={msg.from_user.id}")
        )]],
        resize_keyboard=True
    )
    await msg.answer(
        "🎅 <b>Добро пожаловать в Тайного Санту!</b>\n\n"
        "Нажми кнопку ниже, чтобы открыть приложение:\n"
        "• Заполни свой вишлист\n"
        "• Крути рулетку и узнай, кому даришь\n"
        "• Смотри свой вишлист в любой момент",
        reply_markup=kb
    )

@dp.message(Command("admin"))
async def admin_cmd(msg: Message):
    if msg.from_user.id not in config.ADMIN_IDS:
        await msg.answer("⛔ Нет доступа.")
        return
    kb = ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(
            text="🛠 Админ-панель",
            web_app=WebAppInfo(url=f"{config.WEBAPP_URL}/admin.html")
        )]],
        resize_keyboard=True
    )
    await msg.answer("🛠 Открой админ-панель:", reply_markup=kb)

# ---------- FastAPI ----------

@asynccontextmanager
async def lifespan(app: FastAPI):
    await db.init_db()
    yield

app = FastAPI(lifespan=lifespan)
app.add_middleware(
    CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"]
)

def check_admin(tg_id: int):
    return tg_id in config.ADMIN_IDS

# --- API для мини-приложения ---

@app.post("/api/register")
async def api_register(request: Request):
    data = await request.json()
    tg_id = int(data["tg_id"])
    user = await db.get_user(tg_id)
    if user and user["blocked"]:
        return JSONResponse({"error": "blocked"}, status_code=403)

    photo = ""
    try:
        photos = await bot.get_user_profile_photos(tg_id, limit=1)
        if photos.total_count > 0:
            file_id = photos.photos[0][-1].file_id
            file = await bot.get_file(file_id)
            photo = f"https://api.telegram.org/file/bot{config.BOT_TOKEN}/{file.file_path}"
    except Exception:
        pass

    await db.upsert_profile(
        tg_id,
        data.get("first_name", ""),
        data.get("last_name", ""),
        data.get("username", ""),
        photo
    )
    u = await db.get_user(tg_id)
    return {"user": u}

@app.post("/api/profile")
async def api_profile(request: Request):
    data = await request.json()
    tg_id = int(data["tg_id"])
    await db.upsert_profile(
        tg_id,
        data.get("first_name", ""),
        data.get("last_name", ""),
        data.get("username", ""),
        data.get("photo_url", "")
    )
    return {"ok": True}

@app.get("/api/user/{tg_id}")
async def api_user(tg_id: int):
    u = await db.get_user(tg_id)
    if not u:
        return JSONResponse({"error": "not_found"}, status_code=404)
    if u["blocked"]:
        return JSONResponse({"error": "blocked"}, status_code=403)
    return {"user": u}

@app.post("/api/wishlist")
async def api_wishlist(request: Request):
    data = await request.json()
    tg_id = int(data["tg_id"])
    u = await db.get_user(tg_id)
    if not u:
        return JSONResponse({"error": "not_found"}, status_code=404)
    if u["blocked"]:
        return JSONResponse({"error": "blocked"}, status_code=403)
    if u["assigned_to"] is not None:
        return JSONResponse({"error": "locked", "message": "Рулетка уже крутилась — вишлист изменить нельзя"}, status_code=400)

    await db.update_wishlist(tg_id, data.get("wishlist", ""))
    return {"ok": True}

@app.get("/api/candidates/{tg_id}")
async def api_candidates(tg_id: int):
    if not config.can_spin_now():
        return JSONResponse(
            {"error": "not_started", "start_utc": config.SPIN_START_UTC.isoformat()},
            status_code=403
        )
    u = await db.get_user(tg_id)
    if not u:
        return JSONResponse({"error": "not_found"}, status_code=404)
    if u["blocked"]:
        return JSONResponse({"error": "blocked"}, status_code=403)
    if u["assigned_to"] is not None:
        return JSONResponse({"error": "already_assigned"}, status_code=400)

    # Получаем цели, которым ещё никто не назначен
    cands = await db.get_candidates(tg_id)
    return {"candidates": cands}

@app.post("/api/spin")
async def api_spin(request: Request):
    if not config.can_spin_now():
        return JSONResponse(
            {"error": "not_started", "start_utc": config.SPIN_START_UTC.isoformat()},
            status_code=403
        )
    data = await request.json()
    tg_id = int(data["tg_id"])
    target_id = int(data["target_id"])

    u = await db.get_user(tg_id)
    if not u or u["blocked"]:
        return JSONResponse({"error": "blocked"}, status_code=403)
    if u["assigned_to"] is not None:
        return JSONResponse({"error": "already_assigned"}, status_code=400)

    target = await db.get_user(target_id)
    if not target or target["blocked"]:
        return JSONResponse({"error": "invalid_target"}, status_code=400)
    if target_id == tg_id:
        return JSONResponse({"error": "self_target"}, status_code=400)

    ok = await db.assign(target_id, tg_id)
    if not ok:
        return JSONResponse({"error": "target_taken"}, status_code=400)

    return {"target": target}

# --- Админ API ---

@app.get("/api/admin/users")
async def admin_users(tg_id: int):
    if not check_admin(tg_id):
        return JSONResponse({"error": "forbidden"}, status_code=403)
    users = await db.get_all_users(include_blocked=True)
    # Обогащаем именем того, кому назначен
    mapping = {u["tg_id"]: u for u in users}
    for u in users:
        if u.get("assigned_to") and u["assigned_to"] in mapping:
            t = mapping[u["assigned_to"]]
            u["assigned_name"] = f'{t["first_name"]} {t["last_name"]}'.strip()
        else:
            u["assigned_name"] = None
    return {"users": users}

@app.post("/api/admin/block")
async def admin_block(request: Request):
    data = await request.json()
    if not check_admin(int(data["tg_id"])):
        return JSONResponse({"error": "forbidden"}, status_code=403)
    await db.set_blocked(int(data["target_id"]), bool(data["blocked"]))
    return {"ok": True}

@app.post("/api/admin/delete")
async def admin_delete(request: Request):
    data = await request.json()
    if not check_admin(int(data["tg_id"])):
        return JSONResponse({"error": "forbidden"}, status_code=403)
    await db.delete_user(int(data["target_id"]))
    return {"ok": True}

@app.post("/api/admin/edit_name")
async def admin_edit_name(request: Request):
    data = await request.json()
    if not check_admin(int(data["tg_id"])):
        return JSONResponse({"error": "forbidden"}, status_code=403)
    await db.edit_name(int(data["target_id"]), data["first_name"], data["last_name"])
    return {"ok": True}

@app.post("/api/admin/edit_wishlist")
async def admin_edit_wishlist(request: Request):
    data = await request.json()
    if not check_admin(int(data["tg_id"])):
        return JSONResponse({"error": "forbidden"}, status_code=403)
    await db.update_wishlist(int(data["target_id"]), data["wishlist"])
    return {"ok": True}

@app.post("/api/admin/reset")
async def admin_reset(request: Request):
    data = await request.json()
    if not check_admin(int(data["tg_id"])):
        return JSONResponse({"error": "forbidden"}, status_code=403)
    await db.reset_assignments()
    return {"ok": True}

# --- Статика WebApp ---
app.mount("/webapp", StaticFiles(directory="webapp", html=True), name="webapp")

@app.get("/")
async def root():
    return {"status": "ok", "webapp": "/webapp/"}

# ---------- запуск ----------

async def run_bot():
    await db.init_db()
    await dp.start_polling(bot)

async def main():
    asyncio.create_task(run_bot())
    config_uv = uvicorn.Config(app, host="0.0.0.0", port=config.PORT, log_level="info")
    server = uvicorn.Server(config_uv)
    await server.serve()

if __name__ == "__main__":
    asyncio.run(main())