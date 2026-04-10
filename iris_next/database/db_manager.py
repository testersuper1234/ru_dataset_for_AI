import aiosqlite
import os

DB_PATH = "iris_bot.db"

async def init_db():
    async with aiosqlite.connect(DB_PATH) as db:
        # Таблица пользователей (карма, предупреждения)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY,
                username TEXT,
                karma INTEGER DEFAULT 0,
                warns INTEGER DEFAULT 0,
                banned INTEGER DEFAULT 0
            )
        """)
        # Таблица настроек чата
        await db.execute("""
            CREATE TABLE IF NOT EXISTS chat_settings (
                chat_id INTEGER PRIMARY KEY,
                welcome_text TEXT,
                anti_spam_enabled INTEGER DEFAULT 1,
                captcha_enabled INTEGER DEFAULT 0
            )
        """)
        # Таблица черного списка ссылок
        await db.execute("""
            CREATE TABLE IF NOT EXISTS blacklisted_links (
                chat_id INTEGER,
                link_pattern TEXT,
                PRIMARY KEY (chat_id, link_pattern)
            )
        """)
        await db.commit()

async def get_user(user_id):
    async with aiosqlite.connect(DB_PATH) as db:
        cursor = await db.execute("SELECT * FROM users WHERE user_id = ?", (user_id,))
        return await cursor.fetchone()

async def add_user(user_id, username):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "INSERT OR IGNORE INTO users (user_id, username) VALUES (?, ?)",
            (user_id, username)
        )
        await db.commit()

async def update_karma(user_id, delta):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("UPDATE users SET karma = karma + ? WHERE user_id = ?", (delta, user_id))
        await db.commit()

async def add_warn(user_id):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("UPDATE users SET warns = warns + 1 WHERE user_id = ?", (user_id,))
        result = await db.execute("SELECT warns FROM users WHERE user_id = ?", (user_id,))
        row = await result.fetchone()
        await db.commit()
        return row[0] if row else 0

async def reset_warns(user_id):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("UPDATE users SET warns = 0 WHERE user_id = ?", (user_id,))
        await db.commit()

async def get_chat_settings(chat_id):
    async with aiosqlite.connect(DB_PATH) as db:
        cursor = await db.execute("SELECT * FROM chat_settings WHERE chat_id = ?", (chat_id,))
        return await cursor.fetchone()

async def set_welcome_text(chat_id, text):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "INSERT OR REPLACE INTO chat_settings (chat_id, welcome_text) VALUES (?, ?)",
            (chat_id, text)
        )
        await db.commit()

async def toggle_anti_spam(chat_id, enabled):
    async with aiosqlite.connect(DB_PATH) as db:
        val = 1 if enabled else 0
        await db.execute(
            "INSERT OR REPLACE INTO chat_settings (chat_id, anti_spam_enabled) VALUES (?, ?)",
            (chat_id, val)
        )
        await db.commit()

async def add_blacklist_link(chat_id, pattern):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "INSERT OR IGNORE INTO blacklisted_links (chat_id, link_pattern) VALUES (?, ?)",
            (chat_id, pattern)
        )
        await db.commit()

async def get_blacklist_links(chat_id):
    async with aiosqlite.connect(DB_PATH) as db:
        cursor = await db.execute("SELECT link_pattern FROM blacklisted_links WHERE chat_id = ?", (chat_id,))
        return [row[0] for row in await cursor.fetchall()]
