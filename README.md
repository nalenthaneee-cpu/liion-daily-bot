# 🔋 LiIon Daily — Telegram Learning Bot

> **200 deeply technical Li-Ion & EV cell manufacturing lessons, delivered daily to Telegram.**
> Interactive Q&A, AI illustrations, engineering quizzes — 100% FREE to run.

---

## ✅ What You Get

| Feature | Detail |
|---|---|
| 📚 **200 Topics** | Fully structured curriculum across 8 manufacturing stages |
| 🤖 **AI Lessons** | Gemini 1.5 Flash generates each lesson (never repeats) |
| 💬 **Interactive Q&A** | Type any question after a lesson — bot answers in context |
| 📐 **Equations** | Rendered as images — Butler-Volmer, DFN, Fick's law, etc. |
| 🖼 **Illustrations** | AI-generated engineering diagrams (Pollinations.ai) |
| 📊 **Technical Diagrams** | Voltage profiles, dQ/dV plots, process flow charts |
| 🏭 **Factory Examples** | Real plant-scale context for every topic |
| 📊 **Engineering Quiz** | Calculation/design problems with AI grading |
| ✅ **Deduplication** | Never repeats a topic until all 200 are done |
| 🔍 **Search & Glossary** | Search 200 topics, look up any technical term |
| 📈 **Progress Tracking** | Streak, completion %, quiz scores by stage |
| 💸 **100% Free** | Gemini + Groq free tiers, Pollinations.ai, SQLite |

---

## 🚀 Setup in 5 Steps

### Step 1 — Get Your Free API Keys

| Key | Where | Free Limit |
|---|---|---|
| **Telegram Bot Token** | Message [@BotFather](https://t.me/BotFather), type `/newbot` | Free forever |
| **Gemini API Key** | [aistudio.google.com](https://aistudio.google.com) → Get API Key | 1,500 req/day |
| **Groq API Key** | [console.groq.com](https://console.groq.com) → Create key | 14,400 req/day |

### Step 2 — Clone / Download & Set Up Python

Requires **Python 3.11+**

```bash
# Navigate to project folder
cd liion-daily-bot

# Create virtual environment
python -m venv venv

# Activate it
# Windows:
venv\Scripts\activate
# Mac/Linux:
source venv/bin/activate

# Install dependencies
pip install -r requirements.txt
```

### Step 3 — Configure Environment

```bash
# Copy the example file
copy .env.example .env     # Windows
cp .env.example .env       # Mac/Linux

# Edit .env and add your keys
notepad .env               # Windows
nano .env                  # Mac/Linux
```

Your `.env` should look like:
```
TELEGRAM_BOT_TOKEN=7123456789:AAFxxxxxxxxxxxxxxxxx
GEMINI_API_KEY=AIzaSyxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx
GROQ_API_KEY=gsk_xxxxxxxxxxxxxxxxxxxxxxxxxxxxxx
```

### Step 4 — Run the Bot

```bash
python bot.py
```

You should see:
```
2026-xx-xx | root | INFO | 🔋 LiIon Daily Bot starting...
2026-xx-xx | root | INFO | Bot initialized ✅
```

### Step 5 — Start Learning!

1. Open Telegram, find your bot by its username
2. Send `/start`
3. Set your name, level, and delivery time
4. Receive your first lesson immediately!

---

## 📱 Bot Commands

```
/today          → Get today's lesson now
/ask <question> → Ask anything about last topic
/quiz           → Engineering problem on current topic
/topics         → Browse all 200 topics by stage
/search <kw>    → Search topics by keyword
/glossary <term>→ Technical definition + equation + values
/progress       → Stats: completion %, quiz scores
/random         → Random lesson from pending topics
/settime HH:MM  → Change daily delivery time
/skip           → Skip today, see next topic
/help           → All commands
```

---

## 📚 Curriculum Stages (200 Total Topics)

| Stage | Topics | Coverage |
|---|---|---|
| 1. Raw Materials & Precursors | 20 | Li extraction, precursors, binders, solvents |
| 2. Electrode Manufacturing | 40 | Slurry → Coating → Drying → Calendering → Slitting |
| 3. Cell Assembly | 30 | Winding/Stacking → Tab welding → Filling → Sealing |
| 4. Formation & Aging | 20 | Formation cycling → Degassing → Grading → Aging |
| 5. Electrochemistry & Physics | 30 | DFN model, EIS, Butler-Volmer, degradation modes |
| 6. Battery Management & Systems | 20 | SOC/SOH, BMS, thermal management, fast charging |
| 7. Quality & Failure Analysis | 20 | XRD, SEM, XPS, CT, post-mortem, SPC |
| 8. Next-Gen Technologies | 20 | Solid-state, Na-ion, Li-S, 4680, ML optimization |

---

## 🏗️ Project Structure

```
liion-daily-bot/
├── bot.py              ← Main bot (all Telegram handlers)
├── config.py           ← Configuration & constants
├── database.py         ← SQLite async database layer
├── lesson_engine.py    ← AI lesson generation (Gemini/Groq)
├── image_gen.py        ← Image generation (Pollinations + matplotlib)
├── curriculum.json     ← 200 topics with metadata
├── verified_facts.json ← 100+ hard-coded correct battery values
├── requirements.txt    ← Python dependencies
├── .env.example        ← API key template
├── .env                ← Your keys (create from .env.example)
├── liion_bot.db        ← SQLite database (auto-created)
└── generated_images/   ← Cached images (auto-created)
```

---

## 🌐 Free Hosting Options

### Option A — Oracle Cloud Always Free (Best)
- Create a free account at [oracle.com/cloud](https://www.oracle.com/cloud/free/)
- Provision an **Always Free** AMD VM (1 OCPU, 1GB RAM)
- Run bot with `nohup python bot.py &` or use `screen`

### Option B — Render.com Free Tier
- Push project to GitHub
- Connect at [render.com](https://render.com) → New Web Service
- Set `python bot.py` as the start command
- Add environment variables in the dashboard

### Option C — Local PC (Easiest)
- Just run `python bot.py` on your computer
- Bot works as long as your PC is on
- Use [ngrok](https://ngrok.com) if you need webhook mode

---

## 🔧 Troubleshooting

**Bot not responding:**
- Check `.env` has correct `TELEGRAM_BOT_TOKEN`
- Make sure the bot is running (`python bot.py`)

**AI not generating lessons:**
- Verify `GEMINI_API_KEY` is correct at [aistudio.google.com](https://aistudio.google.com)
- Check you haven't exceeded 1,500 req/day limit — Groq fallback activates automatically

**Images not generating:**
- Pollinations.ai requires internet access; check your connection
- Matplotlib diagrams are always generated locally (no internet needed)

**Database errors:**
- Delete `liion_bot.db` and restart to reset (all progress lost)

---

## 📄 License

MIT License — Free to use, modify and distribute.

---

## 🙏 Credits

- **LLM:** Google Gemini 1.5 Flash (free tier) + Groq/Llama (free tier)
- **Images:** Pollinations.ai (free) + Matplotlib (open source)
- **Framework:** python-telegram-bot v21
- **Content:** Grounded in JES, Nature Energy, Dahn group publications, Argonne ANL data
