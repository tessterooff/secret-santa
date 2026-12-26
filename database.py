import aiosqlite

DB_PATH = "/data/santa.db"

async def init_db():
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("""
            CREATE TABLE IF NOT EXISTS users (
                tg_id INTEGER PRIMARY KEY,
                first_name TEXT,
                last_name TEXT,
                username TEXT,
                photo_url TEXT,
                wishlist TEXT,
                blocked INTEGER DEFAULT 0,
                assigned_to INTEGER DEFAULT NULL,   -- кому дарит этот юзер
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        await db.commit()

async def get_user(tg_id):
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute("SELECT * FROM users WHERE tg_id=?", (tg_id,))
        row = await cur.fetchone()
        return dict(row) if row else None

async def upsert_profile(tg_id, first_name, last_name, username, photo_url):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("""
            INSERT INTO users (tg_id, first_name, last_name, username, photo_url)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(tg_id) DO UPDATE SET
                first_name=excluded.first_name,
                last_name=excluded.last_name,
                username=excluded.username,
                photo_url=excluded.photo_url
        """, (tg_id, first_name, last_name, username, photo_url))
        await db.commit()

async def update_wishlist(tg_id, wishlist):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("UPDATE users SET wishlist=? WHERE tg_id=?", (wishlist, tg_id))
        await db.commit()

async def get_all_users(include_blocked=False):
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        q = "SELECT * FROM users"
        if not include_blocked:
            q += " WHERE blocked=0"
        cur = await db.execute(q)
        return [dict(r) for r in await cur.fetchall()]

async def get_candidates(tg_id):
    """Участники, которым ещё никто не назначен и это не сам юзер."""
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute("""
            SELECT * FROM users
            WHERE blocked=0
              AND tg_id != ?
              AND tg_id NOT IN (
                  SELECT assigned_to FROM users WHERE assigned_to IS NOT NULL
              )
              AND wishlist IS NOT NULL AND wishlist != ''
        """, (tg_id,))
        return [dict(r) for r in await cur.fetchall()]

async def assign(target_tg_id, santa_tg_id):
    """Атомарно назначить: проверяем что цель ещё свободна."""
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute(
            "SELECT 1 FROM users WHERE assigned_to=? LIMIT 1", (target_tg_id,)
        )
        if await cur.fetchone():
            return False
        await db.execute(
            "UPDATE users SET assigned_to=? WHERE tg_id=?",
            (target_tg_id, santa_tg_id)
        )
        await db.commit()
        return True

async def set_blocked(tg_id, blocked):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("UPDATE users SET blocked=? WHERE tg_id=?", (1 if blocked else 0, tg_id))
        await db.commit()

async def delete_user(tg_id):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("DELETE FROM users WHERE tg_id=?", (tg_id,))
        await db.commit()

async def reset_assignments():
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("UPDATE users SET assigned_to=NULL")
        await db.commit()

async def edit_name(tg_id, first_name, last_name):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "UPDATE users SET first_name=?, last_name=? WHERE tg_id=?",
            (first_name, last_name, tg_id)
        )
        await db.commit()