"""
LiIon Daily Bot — Main Bot Entry Point
python-telegram-bot v21 (async)
"""
import html
import logging
import os
import random
from datetime import time as dtime, datetime

from telegram import (
    Update, InlineKeyboardButton, InlineKeyboardMarkup, BotCommand
)
from telegram.ext import (
    Application, CommandHandler, MessageHandler,
    CallbackQueryHandler, ConversationHandler,
    filters, ContextTypes, JobQueue
)
from telegram.constants import ParseMode

import database as db
import lesson_engine as engine
import image_gen as img
from config import (
    TELEGRAM_TOKEN, GEMINI_API_KEY, GROQ_API_KEY,
    LEVELS, DEFAULT_LEVEL, DEFAULT_TIME,
    ONBOARD_NAME, ONBOARD_LEVEL, ONBOARD_TIME,
    CB_DEEPER, CB_EQUATIONS, CB_FACTORY, CB_QUIZ,
    CB_IMAGE, CB_NEXT, CB_LEVEL, CB_STAGE, CB_SELECT_TOPIC,
    CB_RECALL, MAX_MESSAGE_LENGTH
)

logging.basicConfig(
    format="%(asctime)s | %(name)s | %(levelname)s | %(message)s",
    level=logging.INFO
)
logger = logging.getLogger(__name__)


# ─── Helpers ──────────────────────────────────────────────────────────────────

def esc(text: str) -> str:
    return html.escape(text or "", quote=False)


def split_message(text: str, limit: int = MAX_MESSAGE_LENGTH) -> list[str]:
    """Split text cleanly on paragraph/line boundaries under Telegram's limit."""
    if len(text) <= limit:
        return [text]
    chunks = []
    current = ""
    for line in text.split("\n"):
        if len(current) + len(line) + 1 > limit:
            if current:
                chunks.append(current.strip())
                current = ""
            while len(line) > limit:
                chunks.append(line[:limit])
                line = line[limit:]
        current += line + "\n"
    if current.strip():
        chunks.append(current.strip())
    return chunks


def lesson_keyboard(topic_slug: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton("🔬 Go Deeper",      callback_data=f"{CB_DEEPER}:{topic_slug}"),
            InlineKeyboardButton("📐 Equations",       callback_data=f"{CB_EQUATIONS}:{topic_slug}"),
        ],
        [
            InlineKeyboardButton("🏭 Factory Example", callback_data=f"{CB_FACTORY}:{topic_slug}"),
            InlineKeyboardButton("🖼 AI Illustration",  callback_data=f"{CB_IMAGE}:{topic_slug}"),
        ],
        [
            InlineKeyboardButton("📊 Quiz Me",         callback_data=f"{CB_QUIZ}:{topic_slug}"),
            InlineKeyboardButton("⏭ Next Topic",      callback_data=f"{CB_NEXT}:now"),
        ],
    ])


async def send_long(target, text: str, parse_mode=ParseMode.HTML, **kwargs):
    """Send text, splitting cleanly on newlines if needed. Accepts Update or Message."""
    msg = target.effective_message if hasattr(target, "effective_message") else target
    chunks = split_message(text)
    reply_markup = kwargs.pop("reply_markup", None)
    for i, chunk in enumerate(chunks):
        rm = reply_markup if i == len(chunks) - 1 else None
        await msg.reply_text(chunk, parse_mode=parse_mode, reply_markup=rm, **kwargs)


def _format_lesson_html(topic: dict, sections: dict, recalled: bool = False) -> str:
    tag = "🔁 <i>Recalled Lesson</i>\n" if recalled else ""
    header = (
        f"🔋 <b>LiIon Daily — Topic #{topic['order']} of {engine.TOTAL_TOPICS}</b>\n"
        f"{tag}"
        f"━━━━━━━━━━━━━━━━━━━━━━━━\n"
        f"📌 <b>{esc(topic['title'])}</b>\n"
        f"🏷 Stage: <i>{esc(topic['stage'])}</i>\n"
        f"━━━━━━━━━━━━━━━━━━━━━━━━\n\n"
    )

    if sections.get("overview"):
        body = (
            f"📖 <b>CONCEPT OVERVIEW</b>\n{esc(sections['overview'])}\n\n"
            f"⚗️ <b>PROCESS MECHANICS</b>\n{esc(sections['mechanics'])}\n\n"
            f"📐 <b>KEY EQUATIONS</b>\n{esc(sections['equations'])}\n\n"
            f"🏭 <b>PLANT-SCALE CONTEXT</b>\n{esc(sections['plant_context'])}\n\n"
            f"⚠️ <b>FAILURE MODES</b>\n{esc(sections['failure_modes'])}\n\n"
            f"📚 <b>FURTHER READING</b>\n{esc(sections['further_reading'])}\n"
        )
    else:
        body = esc(sections.get("raw_text", ""))

    footer = (
        f"\n━━━━━━━━━━━━━━━━━━━━━━━━\n"
        f"💬 <b>Ask me anything about this topic!</b> Just type your question.\n"
        f"Use the buttons below to go deeper, see equations, or move to the next topic:"
    )
    return header + body + footer


async def send_lesson(target, user_id: int, topic: dict,
                      is_scheduled: bool = False,
                      context: ContextTypes.DEFAULT_TYPE = None,
                      cached_content: str = None,
                      recalled: bool = False):
    """Generate (or load cached) and deliver a lesson, updating active session."""
    bot = context.bot if is_scheduled else target._bot

    user = await db.get_user(user_id)
    level_key = user["level"] if user else DEFAULT_LEVEL

    if cached_content:
        # Re-parse cached raw_text into sections
        import re
        raw = cached_content
        sections = {"raw_text": raw}
        patterns = {
            "overview":        r"📖\s*CONCEPT OVERVIEW\s*(.*?)(?=⚗️|$)",
            "mechanics":       r"⚗️\s*PROCESS MECHANICS\s*(.*?)(?=📐|$)",
            "equations":       r"📐\s*KEY EQUATIONS\s*(.*?)(?=🏭|$)",
            "plant_context":   r"🏭\s*PLANT-SCALE CONTEXT\s*(.*?)(?=⚠️|$)",
            "failure_modes":   r"⚠️\s*FAILURE MODES\s*(.*?)(?=📚|$)",
            "further_reading": r"📚\s*FURTHER READING\s*(.*?)$",
        }
        for key, pat in patterns.items():
            m = re.search(pat, raw, re.DOTALL)
            sections[key] = m.group(1).strip() if m else ""
    else:
        sections = engine.generate_lesson(topic, level_key)

    lesson_text = sections["raw_text"]
    full_msg = _format_lesson_html(topic, sections, recalled=recalled)

    # Save to session & delivered history
    await db.update_session(user_id, topic["slug"], topic["title"],
                            topic["stage"], lesson_text)
    if not recalled:
        await db.add_delivered_lesson(user_id, topic["slug"],
                                      topic["title"], topic["stage"], lesson_text)

    keyboard = lesson_keyboard(topic["slug"])
    chunks = split_message(full_msg)

    if is_scheduled:
        for i, chunk in enumerate(chunks):
            await bot.send_message(
                chat_id=user_id,
                text=chunk,
                parse_mode=ParseMode.HTML,
                reply_markup=keyboard if i == len(chunks) - 1 else None
            )
    else:
        msg = target.effective_message if hasattr(target, "effective_message") else target
        for i, chunk in enumerate(chunks):
            await msg.reply_text(
                chunk,
                parse_mode=ParseMode.HTML,
                reply_markup=keyboard if i == len(chunks) - 1 else None
            )

    # Send local technical diagram if applicable (skip on recall to avoid spam)
    if not recalled:
        try:
            diag = img.get_diagram_for_topic(topic["slug"], topic["stage"])
            if diag and os.path.exists(diag):
                with open(diag, "rb") as f:
                    if is_scheduled:
                        await bot.send_photo(
                            chat_id=user_id, photo=f,
                            caption=f"📊 Technical diagram: {topic['title']}"
                        )
                    else:
                        msg = target.effective_message if hasattr(target, "effective_message") else target
                        await msg.reply_photo(
                            photo=f,
                            caption=f"📊 Technical diagram: {topic['title']}"
                        )
        except Exception as e:
            logger.warning(f"Diagram send failed: {e}")


# ─── Onboarding ───────────────────────────────────────────────────────────────

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    existing = await db.get_user(user_id)

    if existing:
        await update.message.reply_text(
            f"👋 Welcome back, <b>{esc(existing['first_name'])}</b>!\n\n"
            f"• /today — Today's lesson\n"
            f"• /next — Get the next topic now\n"
            f"• /topics — Pick any topic from 200\n"
            f"• /recall — Re-read a past topic\n"
            f"• /help — All commands",
            parse_mode=ParseMode.HTML
        )
        return ConversationHandler.END

    await update.message.reply_text(
        "🔋 <b>Welcome to LiIon Daily!</b>\n\n"
        "Your personal advanced learning bot for Li-Ion and EV cell manufacturing.\n\n"
        "📚 <b>200 deeply technical topics</b> across 8 stages.\n\n"
        "Let's set you up! First — <b>what's your name?</b>",
        parse_mode=ParseMode.HTML
    )
    return ONBOARD_NAME


async def onboard_name(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data["name"] = update.message.text.strip()[:50]
    keyboard = InlineKeyboardMarkup([
        [InlineKeyboardButton("🔧 Advanced Engineer", callback_data=f"{CB_LEVEL}:1")],
        [InlineKeyboardButton("🔬 PhD Researcher",    callback_data=f"{CB_LEVEL}:2")],
        [InlineKeyboardButton("🏭 Senior Technician", callback_data=f"{CB_LEVEL}:3")],
    ])
    await update.message.reply_text(
        f"Great, <b>{esc(context.user_data['name'])}</b>! 🎉\n\n"
        f"Select your <b>expertise level</b>:",
        parse_mode=ParseMode.HTML,
        reply_markup=keyboard
    )
    return ONBOARD_LEVEL


async def onboard_level(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    level = query.data.split(":")[1]
    context.user_data["level"] = level
    level_name = LEVELS[level]
    await query.edit_message_text(
        f"✅ Level set: <b>{esc(level_name)}</b>\n\n"
        f"⏰ What time should I send your <b>daily lesson</b>?\n"
        f"Reply with time in <b>HH:MM</b> (24hr) format (e.g., <code>07:00</code> or <code>20:30</code>).",
        parse_mode=ParseMode.HTML
    )
    return ONBOARD_TIME


async def onboard_time(update: Update, context: ContextTypes.DEFAULT_TYPE):
    time_str = update.message.text.strip()
    try:
        hour, minute = map(int, time_str.split(":"))
        assert 0 <= hour < 24 and 0 <= minute < 60
        delivery_time = f"{hour:02d}:{minute:02d}"
    except Exception:
        await update.message.reply_text(
            "❌ Invalid format. Please use HH:MM (e.g., <code>07:30</code>)",
            parse_mode=ParseMode.HTML
        )
        return ONBOARD_TIME

    user = update.effective_user
    name = context.user_data.get("name", user.first_name)
    level = context.user_data.get("level", DEFAULT_LEVEL)

    await db.create_user(user.id, user.username or "", name)
    await db.update_user(user.id, level=level, delivery_time=delivery_time,
                         first_name=name)

    _schedule_user(context.application, user.id, delivery_time)

    await update.message.reply_text(
        f"🚀 <b>You're all set, {esc(name)}!</b>\n\n"
        f"📅 Daily lesson time: <b>{delivery_time}</b>\n"
        f"🧠 Level: <b>{esc(LEVELS[level])}</b>\n\n"
        f"Generating your first lesson now...",
        parse_mode=ParseMode.HTML
    )

    delivered = await db.get_delivered_slugs(user.id)
    next_topic = engine.get_next_topic(delivered)
    if next_topic:
        await send_lesson(update, user.id, next_topic)

    return ConversationHandler.END


# ─── Commands ─────────────────────────────────────────────────────────────────

async def cmd_today(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    user = await db.get_user(user_id)
    if not user:
        await update.message.reply_text("Please /start first to set up your account.")
        return

    delivered_today = await db.was_delivered_today(user_id)
    if delivered_today:
        session = await db.get_session(user_id)
        slug = session["current_topic_slug"] if session else None
        topic_title = session["current_topic_title"] if session else "today's topic"
        kb = InlineKeyboardMarkup([
            [InlineKeyboardButton("🔄 Re-read Today's Lesson", callback_data=f"{CB_RECALL}:{slug}")] if slug else [],
            [InlineKeyboardButton("⏭ Get Next Topic Now", callback_data=f"{CB_NEXT}:now")],
            [InlineKeyboardButton("📚 Browse / Pick Any Topic", callback_data=f"{CB_STAGE}:menu")],
        ])
        await update.message.reply_text(
            f"✅ Today's lesson was already delivered:\n"
            f"<b>{esc(topic_title)}</b>\n\n"
            f"💬 Type any question to ask about it, or tap a button below:",
            parse_mode=ParseMode.HTML,
            reply_markup=kb
        )
        return

    delivered = await db.get_delivered_slugs(user_id)
    next_topic = engine.get_next_topic(delivered)
    if not next_topic:
        await update.message.reply_text(
            "🏆 <b>You've completed all 200 topics!</b>\n"
            "Use /random or /topics to revisit any topic.",
            parse_mode=ParseMode.HTML
        )
        return

    await update.message.reply_text(
        f"⏳ Generating today's lesson:\n<b>{esc(next_topic['title'])}</b>...",
        parse_mode=ParseMode.HTML
    )
    await send_lesson(update, user_id, next_topic)


async def cmd_next(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Deliver the next undelivered topic anytime on demand."""
    user_id = update.effective_user.id
    user = await db.get_user(user_id)
    if not user:
        await update.message.reply_text("Please /start first to set up your account.")
        return

    delivered = await db.get_delivered_slugs(user_id)
    next_topic = engine.get_next_topic(delivered)
    if not next_topic:
        await update.message.reply_text(
            "🏆 <b>You've completed all 200 topics!</b>\n"
            "Use /topics or /recall to revisit any topic.",
            parse_mode=ParseMode.HTML
        )
        return

    await update.message.reply_text(
        f"⏳ Generating next topic (#{next_topic['order']}):\n<b>{esc(next_topic['title'])}</b>...",
        parse_mode=ParseMode.HTML
    )
    await send_lesson(update, user_id, next_topic)


async def cmd_ask(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    question = " ".join(context.args) if context.args else ""

    if not question:
        await update.message.reply_text(
            "Usage: <code>/ask your question</code>\n\n"
            "Or simply type your question directly without any command!",
            parse_mode=ParseMode.HTML
        )
        return

    session = await db.get_session(user_id)
    if not session:
        await update.message.reply_text("No active topic. Use /today or /topics first!")
        return

    topic = engine.get_topic_by_slug(session["current_topic_slug"])
    if not topic:
        await update.message.reply_text("Session expired. Use /today for a lesson.")
        return

    user = await db.get_user(user_id)
    level_key = user["level"] if user else DEFAULT_LEVEL

    await update.message.reply_chat_action("typing")
    answer = engine.answer_question(
        topic, session["lesson_content"], question, level_key
    )
    await send_long(
        update,
        f"💬 <b>Q:</b> <i>{esc(question)}</i>\n"
        f"━━━━━━━━━━━━━━━━━━━━━━━━\n\n"
        f"{esc(answer)}\n\n"
        f"━━━━━━━━━━━━━━━━━━━━━━━━\n"
        f"<i>Ask another question, or use /next for the next topic.</i>",
    )


async def _build_stage_menu(user_id: int) -> tuple[str, InlineKeyboardMarkup]:
    delivered = await db.get_delivered_slugs(user_id)
    buttons = []
    for idx, stage_obj in enumerate(engine._curriculum["stages"], 1):
        done = sum(1 for t in stage_obj["topics"] if t["slug"] in delivered)
        total = len(stage_obj["topics"])
        buttons.append([InlineKeyboardButton(
            f"{idx}. {stage_obj['name']} ({done}/{total})",
            callback_data=f"{CB_STAGE}:{stage_obj['id']}:0"
        )])
    text = (
        f"📚 <b>Curriculum Browser ({len(delivered)}/{engine.TOTAL_TOPICS} completed)</b>\n\n"
        f"Select a manufacturing stage to pick or recall any topic:"
    )
    return text, InlineKeyboardMarkup(buttons)


async def _build_topic_list(user_id: int, stage_id: str, page: int = 0) -> tuple[str, InlineKeyboardMarkup]:
    delivered = await db.get_delivered_slugs(user_id)
    stage_obj = next((s for s in engine._curriculum["stages"] if s["id"] == stage_id), None)
    if not stage_obj:
        return "Stage not found.", InlineKeyboardMarkup([])

    topics = stage_obj["topics"]
    per_page = 8
    start_idx = page * per_page
    end_idx = start_idx + per_page
    slice_topics = topics[start_idx:end_idx]

    buttons = []
    for t in slice_topics:
        mark = "✅" if t["slug"] in delivered else "⬜"
        short_title = t["title"][:42] + ("…" if len(t["title"]) > 42 else "")
        buttons.append([InlineKeyboardButton(
            f"{mark} {t['order']}. {short_title}",
            callback_data=f"{CB_SELECT_TOPIC}:{t['slug']}"
        )])

    nav_row = []
    if page > 0:
        nav_row.append(InlineKeyboardButton("⬅️ Prev", callback_data=f"{CB_STAGE}:{stage_id}:{page-1}"))
    if end_idx < len(topics):
        nav_row.append(InlineKeyboardButton("➡️ Next", callback_data=f"{CB_STAGE}:{stage_id}:{page+1}"))
    if nav_row:
        buttons.append(nav_row)
    buttons.append([InlineKeyboardButton("🔙 All Stages", callback_data=f"{CB_STAGE}:menu")])

    text = (
        f"📂 <b>{esc(stage_obj['name'])}</b> (Page {page+1}/{(len(topics)-1)//per_page + 1})\n"
        f"Tap any topic to study or recall it:"
    )
    return text, InlineKeyboardMarkup(buttons)


async def cmd_topics(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Interactive browser for all 200 topics."""
    text, kb = await _build_stage_menu(update.effective_user.id)
    await update.message.reply_text(text, parse_mode=ParseMode.HTML, reply_markup=kb)


async def cmd_recall(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """List recently studied topics so user can recall any of them."""
    user_id = update.effective_user.id
    history = await db.get_delivered_lessons(user_id, limit=15)
    if not history:
        await update.message.reply_text(
            "You haven't studied any topics yet. Use /today or /topics to start!"
        )
        return

    buttons = []
    for item in history:
        short = item["topic_title"][:42] + ("…" if len(item["topic_title"]) > 42 else "")
        buttons.append([InlineKeyboardButton(
            f"🔁 {short} ({item['delivered_date']})",
            callback_data=f"{CB_RECALL}:{item['topic_slug']}"
        )])

    await update.message.reply_text(
        "🔁 <b>Recall a Past Topic</b>\n"
        "Tap any topic below to re-read it and ask questions about it:",
        parse_mode=ParseMode.HTML,
        reply_markup=InlineKeyboardMarkup(buttons)
    )


async def cmd_search(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await update.message.reply_text(
            "Usage: <code>/search keyword</code>\nExample: <code>/search SEI layer</code>",
            parse_mode=ParseMode.HTML
        )
        return

    keyword = " ".join(context.args)
    results = engine.search_topics(keyword)

    if not results:
        await update.message.reply_text(
            f"❌ No topics found for: <code>{esc(keyword)}</code>\n"
            f"Try different keywords or use /topics to browse all.",
            parse_mode=ParseMode.HTML
        )
        return

    buttons = []
    for t in results:
        short = t["title"][:44] + ("…" if len(t["title"]) > 44 else "")
        buttons.append([InlineKeyboardButton(
            f"📌 {t['order']}. {short}",
            callback_data=f"{CB_SELECT_TOPIC}:{t['slug']}"
        )])

    await update.message.reply_text(
        f"🔍 <b>Search results for:</b> <code>{esc(keyword)}</code>\nTap a topic to open it:",
        parse_mode=ParseMode.HTML,
        reply_markup=InlineKeyboardMarkup(buttons)
    )


async def cmd_glossary(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await update.message.reply_text(
            "Usage: <code>/glossary term</code>\nExample: <code>/glossary tortuosity</code>",
            parse_mode=ParseMode.HTML
        )
        return

    term = " ".join(context.args)
    await update.message.reply_text(
        f"📖 Looking up: <b>{esc(term)}</b>...", parse_mode=ParseMode.HTML
    )
    result = engine.generate_glossary(term)
    await send_long(
        update,
        f"📖 <b>Glossary: {esc(term)}</b>\n"
        f"━━━━━━━━━━━━━━━━━━━━━━━━\n\n"
        f"{esc(result)}"
    )


async def cmd_progress(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    prog = await db.get_progress(user_id)
    user = prog["user"]
    if not user:
        await update.message.reply_text("Please /start first!")
        return

    total = prog["total_delivered"]
    pct = round(total / engine.TOTAL_TOPICS * 100, 1)
    bar_filled = int(pct / 5)
    bar = "█" * bar_filled + "░" * (20 - bar_filled)

    stage_lines = []
    for stage_obj in engine._curriculum["stages"]:
        stage_name = stage_obj["name"]
        stage_total = len(stage_obj["topics"])
        stage_done = prog["by_stage"].get(stage_name, 0)
        stage_lines.append(f"  • {esc(stage_name)}: {stage_done}/{stage_total}")

    msg = (
        f"📊 <b>Learning Progress — {esc(user.get('first_name', 'You'))}</b>\n"
        f"━━━━━━━━━━━━━━━━━━━━━━━━\n\n"
        f"📚 <b>Topics Completed:</b> {total} / {engine.TOTAL_TOPICS}\n"
        f"<code>[{bar}]</code> {pct}%\n\n"
        f"<b>By Stage:</b>\n" + "\n".join(stage_lines) + "\n\n"
        f"🎯 <b>Quiz Stats:</b>\n"
        f"  Quizzes taken: {prog['quiz_count']}\n"
        f"  Average score: {prog['avg_score']}/10\n\n"
        f"🔥 <b>Level:</b> {esc(LEVELS.get(user.get('level', '1'), 'Engineer'))}\n"
        f"⏰ <b>Daily time:</b> {esc(user.get('delivery_time', '07:00'))}\n"
    )
    await update.message.reply_text(msg, parse_mode=ParseMode.HTML)


async def cmd_settime(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await update.message.reply_text(
            "Usage: <code>/settime HH:MM</code>\nExample: <code>/settime 08:30</code>",
            parse_mode=ParseMode.HTML
        )
        return

    time_str = context.args[0].strip()
    try:
        hour, minute = map(int, time_str.split(":"))
        assert 0 <= hour < 24 and 0 <= minute < 60
        delivery_time = f"{hour:02d}:{minute:02d}"
    except Exception:
        await update.message.reply_text(
            "❌ Invalid format. Use HH:MM (e.g., <code>/settime 20:00</code>)",
            parse_mode=ParseMode.HTML
        )
        return

    user_id = update.effective_user.id
    await db.update_user(user_id, delivery_time=delivery_time)
    _schedule_user(context.application, user_id, delivery_time)
    await update.message.reply_text(
        f"✅ Daily lesson time updated to <b>{delivery_time}</b>",
        parse_mode=ParseMode.HTML
    )


async def cmd_quiz(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    session = await db.get_session(user_id)
    if not session:
        await update.message.reply_text("No active topic. Use /today or /topics first!")
        return

    topic = engine.get_topic_by_slug(session["current_topic_slug"])
    if not topic:
        await update.message.reply_text("Session expired. Use /today first.")
        return

    user = await db.get_user(user_id)
    level_key = user["level"] if user else DEFAULT_LEVEL

    await update.message.reply_text("📊 Generating your quiz question...")
    quiz = engine.generate_quiz(topic, level_key)

    if not quiz["question"]:
        await update.message.reply_text("⚠️ Could not generate quiz. Try again.")
        return

    context.user_data["pending_quiz"] = quiz
    context.user_data["quiz_topic"] = topic
    context.user_data["awaiting_quiz_answer"] = True

    await update.message.reply_text(
        f"📊 <b>Quiz: {esc(topic['title'])}</b>\n"
        f"━━━━━━━━━━━━━━━━━━━━━━━━\n\n"
        f"❓ <b>Question:</b>\n{esc(quiz['question'])}\n\n"
        f"💡 <b>Hint:</b> <i>{esc(quiz['hint'])}</i>\n\n"
        f"━━━━━━━━━━━━━━━━━━━━━━━━\n"
        f"📝 <b>Type your answer below</b> (or /skip_quiz to see solution):",
        parse_mode=ParseMode.HTML
    )


async def cmd_skip_quiz(update: Update, context: ContextTypes.DEFAULT_TYPE):
    quiz = context.user_data.pop("pending_quiz", None)
    context.user_data.pop("awaiting_quiz_answer", None)
    if not quiz:
        await update.message.reply_text("No active quiz. Use /quiz first.")
        return
    await send_long(update, f"📋 <b>Solution:</b>\n\n{esc(quiz['answer'])}")


async def cmd_random(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    delivered = await db.get_delivered_slugs(user_id)
    pending = [t for t in engine.ALL_TOPICS if t["slug"] not in delivered]
    topic = random.choice(pending) if pending else random.choice(engine.ALL_TOPICS)

    await update.message.reply_text(
        f"🎲 <b>Random Topic:</b> {esc(topic['title'])}\n\nGenerating lesson...",
        parse_mode=ParseMode.HTML
    )
    await send_lesson(update, user_id, topic)


async def cmd_skip(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    delivered = await db.get_delivered_slugs(user_id)
    current_session = await db.get_session(user_id)
    if current_session:
        delivered.add(current_session["current_topic_slug"])

    next_topic = engine.get_next_topic(delivered)
    if not next_topic:
        await update.message.reply_text("🏆 You've completed all topics!")
        return
    await update.message.reply_text(
        f"⏭ Next topic in queue:\n<b>{esc(next_topic['title'])}</b>\n\n"
        f"Use /next to study it now.",
        parse_mode=ParseMode.HTML
    )


async def cmd_help(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "🔋 <b>LiIon Daily — Command Reference</b>\n"
        "━━━━━━━━━━━━━━━━━━━━━━━━\n\n"
        "📚 <b>Learning</b>\n"
        "/today — Get today's lesson (or re-read)\n"
        "/next — Get the next topic right now\n"
        "/topics — Browse &amp; select any of 200 topics\n"
        "/recall — Re-read any previously studied topic\n"
        "/random — Random pending topic\n"
        "/skip — Preview next topic\n\n"
        "💬 <b>Interactive</b>\n"
        "Just <b>type any question</b> after a lesson!\n"
        "/ask <code>question</code> — Ask about active topic\n"
        "/quiz — Engineering problem on active topic\n"
        "/skip_quiz — Show quiz solution\n\n"
        "🔍 <b>Discovery &amp; Stats</b>\n"
        "/search <code>keyword</code> — Search &amp; open topics\n"
        "/glossary <code>term</code> — Technical definition\n"
        "/progress — Your stats &amp; completion\n"
        "/settime <code>HH:MM</code> — Change daily time\n"
        "/help — This message",
        parse_mode=ParseMode.HTML
    )


# ─── Callback Query Handler ────────────────────────────────────────────────────

async def callback_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    data = query.data
    parts = data.split(":", 2)
    cb_type = parts[0]
    arg1 = parts[1] if len(parts) > 1 else ""
    arg2 = parts[2] if len(parts) > 2 else "0"

    user_id = update.effective_user.id
    user = await db.get_user(user_id)
    level_key = user["level"] if user else DEFAULT_LEVEL
    session = await db.get_session(user_id)

    # ── Stage Browser ──
    if cb_type == CB_STAGE:
        if arg1 == "menu":
            text, kb = await _build_stage_menu(user_id)
            await query.edit_message_text(text, parse_mode=ParseMode.HTML, reply_markup=kb)
        else:
            page = int(arg2) if arg2.isdigit() else 0
            text, kb = await _build_topic_list(user_id, arg1, page)
            await query.edit_message_text(text, parse_mode=ParseMode.HTML, reply_markup=kb)
        return

    # ── Next Topic Now ──
    if cb_type == CB_NEXT:
        delivered = await db.get_delivered_slugs(user_id)
        next_topic = engine.get_next_topic(delivered)
        if not next_topic:
            await query.message.reply_text("🏆 You've completed all 200 topics! Use /topics to revisit any.")
            return
        await query.message.reply_text(
            f"⏳ Generating topic #{next_topic['order']}:\n<b>{esc(next_topic['title'])}</b>...",
            parse_mode=ParseMode.HTML
        )
        await send_lesson(query.message, user_id, next_topic)
        return

    # ── Select or Recall Topic ──
    if cb_type in (CB_SELECT_TOPIC, CB_RECALL):
        topic = engine.get_topic_by_slug(arg1)
        if not topic:
            await query.message.reply_text("⚠️ Topic not found.")
            return
        existing = await db.get_delivered_lesson(user_id, arg1)
        if existing and existing.get("lesson_content"):
            await send_lesson(query.message, user_id, topic,
                              cached_content=existing["lesson_content"],
                              recalled=True)
        else:
            await query.message.reply_text(
                f"⏳ Generating lesson:\n<b>{esc(topic['title'])}</b>...",
                parse_mode=ParseMode.HTML
            )
            await send_lesson(query.message, user_id, topic)
        return

    # ── Lesson Action Buttons ──
    topic = engine.get_topic_by_slug(arg1)
    if not topic:
        await query.message.reply_text("⚠️ Topic not found. Use /today for a fresh lesson.")
        return

    lesson_content = session["lesson_content"] if session else ""

    if cb_type == CB_DEEPER:
        await query.message.reply_text("🔬 <b>Diving deeper...</b>", parse_mode=ParseMode.HTML)
        result = engine.go_deeper(topic, lesson_content, level_key)
        await send_long(
            query.message,
            f"🔬 <b>Deep Dive: {esc(topic['title'])}</b>\n"
            f"━━━━━━━━━━━━━━━━━━━━━━━━\n\n{esc(result)}"
        )

    elif cb_type == CB_EQUATIONS:
        await query.message.reply_text("📐 <b>Fetching equations...</b>", parse_mode=ParseMode.HTML)
        equations = engine.get_topic_equations(topic, level_key)
        if equations:
            eq_path = img.render_equations(equations)
            if eq_path and os.path.exists(eq_path):
                with open(eq_path, "rb") as f:
                    await query.message.reply_photo(
                        photo=f,
                        caption=f"📐 Equations for: {topic['title']}"
                    )
            text_lines = [f"📐 <b>Key Equations: {esc(topic['title'])}</b>\n"]
            for eq in equations:
                text_lines.append(
                    f"▸ <b>{esc(eq['label'])}</b>\n"
                    f"<code>{esc(eq['latex'])}</code>\n"
                    f"<i>{esc(eq.get('vars', ''))}</i>\n"
                )
            await send_long(query.message, "\n".join(text_lines))
        else:
            await query.message.reply_text("⚠️ Could not generate equations. Try again.")

    elif cb_type == CB_FACTORY:
        await query.message.reply_text("🏭 <b>Loading factory example...</b>", parse_mode=ParseMode.HTML)
        result = engine.factory_example(topic, level_key)
        await send_long(
            query.message,
            f"🏭 <b>Plant-Scale Example: {esc(topic['title'])}</b>\n"
            f"━━━━━━━━━━━━━━━━━━━━━━━━\n\n{esc(result)}"
        )

    elif cb_type == CB_IMAGE:
        await query.message.reply_text("🖼 <b>Generating illustration...</b>", parse_mode=ParseMode.HTML)
        img_path = img.generate_illustration(topic["title"])
        if img_path and os.path.exists(img_path):
            with open(img_path, "rb") as f:
                await query.message.reply_photo(
                    photo=f,
                    caption=f"🖼 AI Engineering Illustration: {topic['title']}"
                )
        diag = img.get_diagram_for_topic(topic["slug"], topic["stage"])
        if diag and os.path.exists(diag):
            with open(diag, "rb") as f:
                await query.message.reply_photo(
                    photo=f,
                    caption=f"📊 Technical Diagram: {topic['title']}"
                )
        if not img_path and not diag:
            await query.message.reply_text("⚠️ Image generation temporarily unavailable. Try again.")

    elif cb_type == CB_QUIZ:
        await query.message.reply_text("📊 <b>Generating quiz question...</b>", parse_mode=ParseMode.HTML)
        quiz = engine.generate_quiz(topic, level_key)
        if not quiz["question"]:
            await query.message.reply_text("⚠️ Could not generate quiz. Try again.")
            return
        context.user_data["pending_quiz"] = quiz
        context.user_data["quiz_topic"] = topic
        context.user_data["awaiting_quiz_answer"] = True
        await query.message.reply_text(
            f"📊 <b>Quiz: {esc(topic['title'])}</b>\n"
            f"━━━━━━━━━━━━━━━━━━━━━━━━\n\n"
            f"❓ <b>Question:</b>\n{esc(quiz['question'])}\n\n"
            f"💡 <b>Hint:</b> <i>{esc(quiz['hint'])}</i>\n\n"
            f"📝 <b>Type your answer below</b> (or /skip_quiz to see solution):",
            parse_mode=ParseMode.HTML
        )


# ─── Free-Text Message Handler (Q&A Mode + Quiz Answer) ───────────────────────

async def message_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    text = update.message.text.strip()

    if context.user_data.get("awaiting_quiz_answer"):
        quiz = context.user_data.pop("pending_quiz", {})
        topic = context.user_data.pop("quiz_topic", None)
        context.user_data["awaiting_quiz_answer"] = False

        if not quiz or not topic:
            await update.message.reply_text("No active quiz. Use /quiz first.")
            return

        await update.message.reply_text("⏳ Evaluating your answer...")
        result = engine.evaluate_quiz_answer(
            quiz["question"], quiz["answer"], quiz["criteria"], text
        )
        score = result["score"]
        emoji = "🏆" if score >= 8 else "✅" if score >= 5 else "❌"

        await db.add_quiz_result(
            user_id, topic["slug"], quiz["question"],
            text, score, result["feedback"]
        )
        await send_long(
            update,
            f"{emoji} <b>Quiz Result: {score}/10</b>\n"
            f"━━━━━━━━━━━━━━━━━━━━━━━━\n\n"
            f"📝 <b>Your answer:</b> {esc(text[:200])}\n\n"
            f"💬 <b>Feedback:</b>\n{esc(result['feedback'])}\n\n"
            f"✅ <b>Ideal Approach:</b>\n{esc(result['approach'])}\n\n"
            f"━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"Use /quiz for another question or /next for the next topic."
        )
        return

    session = await db.get_session(user_id)
    if not session:
        await update.message.reply_text(
            "👋 Use /today or /topics to pick a lesson, then ask me anything about it!"
        )
        return

    topic = engine.get_topic_by_slug(session["current_topic_slug"])
    if not topic:
        await update.message.reply_text("Session not found. Use /today to get a lesson.")
        return

    user = await db.get_user(user_id)
    level_key = user["level"] if user else DEFAULT_LEVEL

    await update.message.reply_chat_action("typing")
    answer = engine.answer_question(
        topic, session["lesson_content"], text, level_key
    )
    await send_long(
        update,
        f"💬 <b>Re: {esc(topic['title'])}</b>\n\n"
        f"<b>Q:</b> <i>{esc(text[:120])}</i>\n"
        f"━━━━━━━━━━━━━━━━━━━━━━━━\n\n"
        f"{esc(answer)}\n\n"
        f"━━━━━━━━━━━━━━━━━━━━━━━━\n"
        f"<i>Ask another question, or use /next for the next topic.</i>"
    )


# ─── Scheduler & Missed-Lesson Catch-Up ───────────────────────────────────────

def _schedule_user(app: Application, user_id: int, delivery_time: str):
    """Schedule or reschedule daily lesson for a user."""
    jq: JobQueue = app.job_queue
    for job in jq.get_jobs_by_name(f"daily_{user_id}"):
        job.schedule_removal()

    hour, minute = map(int, delivery_time.split(":"))
    jq.run_daily(
        callback=_daily_job,
        time=dtime(hour, minute, 0),
        name=f"daily_{user_id}",
        data={"user_id": user_id},
    )
    logger.info(f"Scheduled daily lesson for user {user_id} at {delivery_time}")


async def _deliver_for_user(context: ContextTypes.DEFAULT_TYPE, user_id: int):
    delivered = await db.get_delivered_slugs(user_id)
    next_topic = engine.get_next_topic(delivered)
    if next_topic:
        await send_lesson(None, user_id, next_topic, is_scheduled=True, context=context)
    else:
        await context.bot.send_message(
            chat_id=user_id,
            text=(
                "🏆 <b>Congratulations!</b> You've completed all 200 topics!\n"
                "Use /topics or /recall to revisit any topic."
            ),
            parse_mode=ParseMode.HTML
        )


async def _daily_job(context: ContextTypes.DEFAULT_TYPE):
    user_id = context.job.data["user_id"]
    try:
        if not await db.was_delivered_today(user_id):
            await _deliver_for_user(context, user_id)
    except Exception as e:
        logger.error(f"Daily job failed for user {user_id}: {e}")


async def _catchup_missed_lessons(context: ContextTypes.DEFAULT_TYPE):
    """Deliver today's lesson if the laptop was asleep at the scheduled time."""
    now_hhmm = datetime.now().strftime("%H:%M")
    users = await db.get_all_users()
    for user in users:
        user_id = user["user_id"]
        target_time = user.get("delivery_time", DEFAULT_TIME)
        try:
            if now_hhmm >= target_time and not await db.was_delivered_today(user_id):
                logger.info(f"Catching up missed daily lesson for user {user_id}")
                await _deliver_for_user(context, user_id)
        except Exception as e:
            logger.error(f"Catch-up failed for user {user_id}: {e}")


async def restore_schedules(app: Application):
    users = await db.get_all_users()
    for user in users:
        _schedule_user(app, user["user_id"], user.get("delivery_time", DEFAULT_TIME))
    # Run catch-up 10s after boot and every 15 minutes (handles laptop sleep/wake)
    app.job_queue.run_repeating(_catchup_missed_lessons, interval=900, first=10)
    logger.info(f"Restored schedules for {len(users)} users (catch-up enabled)")


# ─── Application Setup ────────────────────────────────────────────────────────

async def post_init(app: Application):
    await app.bot.set_my_commands([
        BotCommand("today",    "Get today's lesson"),
        BotCommand("next",     "Get the next topic now"),
        BotCommand("topics",   "Browse & pick any of 200 topics"),
        BotCommand("recall",   "Re-read a past topic"),
        BotCommand("ask",      "Ask about active topic"),
        BotCommand("quiz",     "Quiz on active topic"),
        BotCommand("search",   "Search topics by keyword"),
        BotCommand("glossary", "Technical term definition"),
        BotCommand("progress", "Your learning stats"),
        BotCommand("random",   "Random lesson"),
        BotCommand("settime",  "Change daily lesson time"),
        BotCommand("help",     "All commands"),
    ])
    await db.init_db()
    await restore_schedules(app)
    logger.info("Bot initialized ✅")


def _start_health_server():
    """Start a tiny HTTP health server when PORT is set (for Render/cloud hosting)."""
    port = os.getenv("PORT")
    if not port:
        return
    import threading
    from http.server import BaseHTTPRequestHandler, HTTPServer

    class _Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"LiIon Daily Bot OK")
        def log_message(self, format, *args):
            pass

    server = HTTPServer(("0.0.0.0", int(port)), _Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    logger.info(f"Health server listening on port {port}")


def main():
    if not TELEGRAM_TOKEN:
        raise ValueError("TELEGRAM_BOT_TOKEN is not set in .env file!")
    if not GEMINI_API_KEY and not GROQ_API_KEY:
        raise ValueError("Set GEMINI_API_KEY and/or GROQ_API_KEY in .env file!")

    _start_health_server()

    app = (
        Application.builder()
        .token(TELEGRAM_TOKEN)
        .post_init(post_init)
        .build()
    )

    conv = ConversationHandler(
        entry_points=[CommandHandler("start", start)],
        states={
            ONBOARD_NAME:  [MessageHandler(filters.TEXT & ~filters.COMMAND, onboard_name)],
            ONBOARD_LEVEL: [CallbackQueryHandler(onboard_level, pattern=f"^{CB_LEVEL}:")],
            ONBOARD_TIME:  [MessageHandler(filters.TEXT & ~filters.COMMAND, onboard_time)],
        },
        fallbacks=[CommandHandler("start", start)],
        allow_reentry=True,
    )
    app.add_handler(conv)

    app.add_handler(CommandHandler("today",     cmd_today))
    app.add_handler(CommandHandler("next",      cmd_next))
    app.add_handler(CommandHandler("topics",    cmd_topics))
    app.add_handler(CommandHandler("recall",    cmd_recall))
    app.add_handler(CommandHandler("ask",       cmd_ask))
    app.add_handler(CommandHandler("search",    cmd_search))
    app.add_handler(CommandHandler("glossary",  cmd_glossary))
    app.add_handler(CommandHandler("progress",  cmd_progress))
    app.add_handler(CommandHandler("settime",   cmd_settime))
    app.add_handler(CommandHandler("quiz",      cmd_quiz))
    app.add_handler(CommandHandler("skip_quiz", cmd_skip_quiz))
    app.add_handler(CommandHandler("random",    cmd_random))
    app.add_handler(CommandHandler("skip",      cmd_skip))
    app.add_handler(CommandHandler("help",      cmd_help))

    app.add_handler(CallbackQueryHandler(callback_handler))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, message_handler))

    logger.info("🔋 LiIon Daily Bot starting...")
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
