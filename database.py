"""
LiIon Daily Bot - Database Layer (SQLite + aiosqlite)
"""
import aiosqlite
import json
import os
from datetime import datetime, date
from config import DB_PATH


async def init_db():
    """Initialize all database tables."""
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("""
            CREATE TABLE IF NOT EXISTS users (
                user_id     INTEGER PRIMARY KEY,
                username    TEXT,
                first_name  TEXT,
                level       TEXT DEFAULT '1',
                delivery_time TEXT DEFAULT '07:00',
                timezone    TEXT DEFAULT 'Asia/Kolkata',
                streak      INTEGER DEFAULT 0,
                total_lessons INTEGER DEFAULT 0,
                joined_date TEXT,
                last_active TEXT
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS delivered_lessons (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id     INTEGER,
                topic_slug  TEXT,
                topic_title TEXT,
                stage       TEXT,
                lesson_content TEXT,
                delivered_date TEXT,
                UNIQUE(user_id, topic_slug)
            )
        """)
        # Safe migration for existing databases
        try:
            await db.execute("ALTER TABLE delivered_lessons ADD COLUMN lesson_content TEXT")
        except Exception:
            pass
        await db.execute("""
            CREATE TABLE IF NOT EXISTS user_sessions (
                user_id         INTEGER PRIMARY KEY,
                current_topic_slug  TEXT,
                current_topic_title TEXT,
                current_stage   TEXT,
                lesson_content  TEXT,
                last_active     TEXT
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS quiz_results (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id     INTEGER,
                topic_slug  TEXT,
                question    TEXT,
                user_answer TEXT,
                score       INTEGER,
                feedback    TEXT,
                date        TEXT
            )
        """)
        await db.commit()


# ─── User Operations ──────────────────────────────────────────────────────────

async def get_user(user_id: int) -> dict | None:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT * FROM users WHERE user_id = ?", (user_id,)
        ) as cur:
            row = await cur.fetchone()
            return dict(row) if row else None


async def create_user(user_id: int, username: str, first_name: str):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("""
            INSERT OR IGNORE INTO users 
            (user_id, username, first_name, joined_date, last_active)
            VALUES (?, ?, ?, ?, ?)
        """, (user_id, username, first_name,
              date.today().isoformat(), datetime.now().isoformat()))
        await db.commit()


async def update_user(user_id: int, **kwargs):
    if not kwargs:
        return
    fields = ", ".join(f"{k} = ?" for k in kwargs)
    values = list(kwargs.values()) + [user_id]
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(f"UPDATE users SET {fields} WHERE user_id = ?", values)
        await db.commit()


# ─── Lesson Deduplication ─────────────────────────────────────────────────────

async def add_delivered_lesson(user_id: int, topic_slug: str,
                               topic_title: str, stage: str,
                               lesson_content: str = ""):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("""
            INSERT INTO delivered_lessons
            (user_id, topic_slug, topic_title, stage, lesson_content, delivered_date)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(user_id, topic_slug) DO UPDATE SET
                lesson_content = COALESCE(NULLIF(excluded.lesson_content, ''), delivered_lessons.lesson_content),
                delivered_date = excluded.delivered_date
        """, (user_id, topic_slug, topic_title, stage, lesson_content, date.today().isoformat()))
        await db.execute("""
            UPDATE users SET 
                total_lessons = (SELECT COUNT(*) FROM delivered_lessons WHERE user_id = ?),
                last_active = ?
            WHERE user_id = ?
        """, (user_id, datetime.now().isoformat(), user_id))
        await db.commit()


async def get_delivered_lessons(user_id: int, limit: int = 30) -> list[dict]:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("""
            SELECT topic_slug, topic_title, stage, lesson_content, delivered_date
            FROM delivered_lessons
            WHERE user_id = ?
            ORDER BY id DESC
            LIMIT ?
        """, (user_id, limit)) as cur:
            return [dict(r) for r in await cur.fetchall()]


async def get_delivered_lesson(user_id: int, topic_slug: str) -> dict | None:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("""
            SELECT topic_slug, topic_title, stage, lesson_content, delivered_date
            FROM delivered_lessons
            WHERE user_id = ? AND topic_slug = ?
        """, (user_id, topic_slug)) as cur:
            row = await cur.fetchone()
            return dict(row) if row else None


async def get_delivered_slugs(user_id: int) -> set:
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute(
            "SELECT topic_slug FROM delivered_lessons WHERE user_id = ?",
            (user_id,)
        ) as cur:
            rows = await cur.fetchall()
            return {row[0] for row in rows}


async def was_delivered_today(user_id: int) -> bool:
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute(
            "SELECT id FROM delivered_lessons WHERE user_id = ? AND delivered_date = ?",
            (user_id, date.today().isoformat())
        ) as cur:
            return (await cur.fetchone()) is not None


# ─── Session Management ───────────────────────────────────────────────────────

async def get_session(user_id: int) -> dict | None:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT * FROM user_sessions WHERE user_id = ?", (user_id,)
        ) as cur:
            row = await cur.fetchone()
            return dict(row) if row else None


async def update_session(user_id: int, topic_slug: str, topic_title: str,
                          stage: str, lesson_content: str):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("""
            INSERT OR REPLACE INTO user_sessions
            (user_id, current_topic_slug, current_topic_title, current_stage,
             lesson_content, last_active)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (user_id, topic_slug, topic_title, stage,
              lesson_content, datetime.now().isoformat()))
        await db.commit()


# ─── Progress ─────────────────────────────────────────────────────────────────

async def get_progress(user_id: int) -> dict:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT * FROM users WHERE user_id = ?", (user_id,)
        ) as cur:
            user = dict(await cur.fetchone() or {})

        async with db.execute("""
            SELECT stage, COUNT(*) as cnt
            FROM delivered_lessons WHERE user_id = ?
            GROUP BY stage
        """, (user_id,)) as cur:
            by_stage = {row[0]: row[1] for row in await cur.fetchall()}

        async with db.execute("""
            SELECT COUNT(*) FROM quiz_results WHERE user_id = ?
        """, (user_id,)) as cur:
            quiz_count = (await cur.fetchone())[0]

        async with db.execute("""
            SELECT AVG(score) FROM quiz_results WHERE user_id = ?
        """, (user_id,)) as cur:
            avg_score = (await cur.fetchone())[0] or 0

    return {
        "user": user,
        "by_stage": by_stage,
        "quiz_count": quiz_count,
        "avg_score": round(avg_score, 1),
        "total_delivered": sum(by_stage.values()),
    }


# ─── Quiz ─────────────────────────────────────────────────────────────────────

async def add_quiz_result(user_id: int, topic_slug: str,
                           question: str, user_answer: str,
                           score: int, feedback: str):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("""
            INSERT INTO quiz_results
            (user_id, topic_slug, question, user_answer, score, feedback, date)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (user_id, topic_slug, question, user_answer,
              score, feedback, date.today().isoformat()))
        await db.commit()


async def get_all_users() -> list[dict]:
    """Return all users (for scheduler)."""
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM users") as cur:
            return [dict(r) for r in await cur.fetchall()]
