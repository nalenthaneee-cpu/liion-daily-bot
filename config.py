"""
LiIon Daily Bot - Configuration
"""
import os
from dotenv import load_dotenv

load_dotenv()

# ─── API Keys ─────────────────────────────────────────────────────────────────
TELEGRAM_TOKEN    = os.getenv("TELEGRAM_BOT_TOKEN", "")
GEMINI_API_KEY    = os.getenv("GEMINI_API_KEY", "")
GROQ_API_KEY      = os.getenv("GROQ_API_KEY", "")

# ─── File Paths ───────────────────────────────────────────────────────────────
DB_PATH             = "liion_bot.db"
CURRICULUM_PATH     = "curriculum.json"
VERIFIED_FACTS_PATH = "verified_facts.json"
IMAGES_DIR          = "generated_images"

# ─── Gemini & Groq Models ─────────────────────────────────────────────────────
GEMINI_MODEL        = "gemini-3.8-flash"
GROQ_MODEL          = "openai/gpt-oss-120b"

# ─── User Levels ──────────────────────────────────────────────────────────────
LEVELS = {
    "1": "Advanced Process/Design Engineer",
    "2": "PhD Researcher / Scientist",
    "3": "Senior Manufacturing Technician",
}

DEFAULT_LEVEL       = "1"
DEFAULT_TIME        = "07:00"
MAX_MESSAGE_LENGTH  = 4000   # Telegram limit is 4096

# ─── Conversation States ──────────────────────────────────────────────────────
ONBOARD_NAME  = 0
ONBOARD_LEVEL = 1
ONBOARD_TIME  = 2

# ─── Callback Prefixes ────────────────────────────────────────────────────────
CB_DEEPER       = "deeper"
CB_EQUATIONS    = "equations"
CB_FACTORY      = "factory"
CB_QUIZ         = "quiz"
CB_IMAGE        = "image"
CB_NEXT         = "nexttopic"
CB_LEVEL        = "level"
CB_STAGE        = "stage"
CB_SELECT_TOPIC = "pick"
CB_RECALL       = "recall"
