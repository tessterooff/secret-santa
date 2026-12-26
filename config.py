import os
from dotenv import load_dotenv
from datetime import datetime, timezone

load_dotenv()

BOT_TOKEN = os.getenv("BOT_TOKEN")
ADMIN_IDS = [int(x) for x in os.getenv("ADMIN_IDS", "").split(",") if x.strip()]
WEBAPP_URL = os.getenv("WEBAPP_URL", "https://example.com/webapp")
PORT = int(os.getenv("PORT", 8080))

# 🎄 Время старта рулетки: 27.12.2026 18:00 по Москве = 15:00 UTC
SPIN_START_UTC = datetime(2026, 12, 27, 15, 0, 0, tzinfo=timezone.utc)

def can_spin_now() -> bool:
    return datetime.now(timezone.utc) >= SPIN_START_UTC