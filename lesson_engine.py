"""
LiIon Daily Bot - Lesson Engine
Uses Gemini 1.5 Flash (primary) and Groq/Llama (fallback) — both free tier.
"""
import json
import re
import os
import logging
from pathlib import Path
from config import (GEMINI_API_KEY, GROQ_API_KEY, GEMINI_MODEL,
                    GROQ_MODEL, CURRICULUM_PATH, VERIFIED_FACTS_PATH, LEVELS)

logger = logging.getLogger(__name__)

# ─── Load Static Data ─────────────────────────────────────────────────────────

def _load_json(path):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)

_curriculum = _load_json(CURRICULUM_PATH)
_facts      = _load_json(VERIFIED_FACTS_PATH)

# Flat topic list: [{slug, title, stage, keywords, order}]
ALL_TOPICS: list[dict] = []
for stage_obj in _curriculum["stages"]:
    for t in stage_obj["topics"]:
        ALL_TOPICS.append({
            "slug":     t["slug"],
            "title":    t["title"],
            "stage":    stage_obj["name"],
            "stage_id": stage_obj["id"],
            "keywords": t.get("keywords", []),
            "order":    t["order"],
        })

TOTAL_TOPICS = len(ALL_TOPICS)

# ─── LLM Clients ──────────────────────────────────────────────────────────────

def _gemini_generate(prompt: str) -> str:
    import google.generativeai as genai
    genai.configure(api_key=GEMINI_API_KEY)
    model = genai.GenerativeModel(GEMINI_MODEL)
    resp = model.generate_content(prompt)
    return resp.text.strip()


def _groq_generate(prompt: str) -> str:
    from groq import Groq
    client = Groq(api_key=GROQ_API_KEY)
    resp = client.chat.completions.create(
        model=GROQ_MODEL,
        messages=[{"role": "user", "content": prompt}],
        temperature=0.3,
        max_tokens=2500,
    )
    return resp.choices[0].message.content.strip()


def llm_call(prompt: str) -> str:
    """Try Gemini first; fall back to Groq on error."""
    if GEMINI_API_KEY:
        try:
            return _gemini_generate(prompt)
        except Exception as e:
            logger.warning(f"Gemini failed: {e}. Falling back to Groq.")
    if GROQ_API_KEY:
        try:
            return _groq_generate(prompt)
        except Exception as e:
            logger.error(f"Groq also failed: {e}")
    return "⚠️ AI service temporarily unavailable. Please try again in a minute."


# ─── Topic Selection ──────────────────────────────────────────────────────────

def get_next_topic(delivered_slugs: set) -> dict | None:
    """Return the next undelivered topic in curriculum order."""
    for topic in sorted(ALL_TOPICS, key=lambda t: t["order"]):
        if topic["slug"] not in delivered_slugs:
            return topic
    return None  # All 200 delivered — trigger revisit mode


def search_topics(keyword: str) -> list[dict]:
    kw = keyword.lower()
    results = []
    for t in ALL_TOPICS:
        if (kw in t["title"].lower() or
                any(kw in k.lower() for k in t["keywords"])):
            results.append(t)
    return results[:10]


def get_topic_by_slug(slug: str) -> dict | None:
    for t in ALL_TOPICS:
        if t["slug"] == slug:
            return t
    return None


# ─── Facts Grounding String ───────────────────────────────────────────────────

def _facts_context() -> str:
    """Flatten verified_facts.json into a compact grounding string."""
    lines = ["=== VERIFIED TECHNICAL FACTS (use exactly, do not change) ==="]
    def walk(d, prefix=""):
        for k, v in d.items():
            full_key = f"{prefix}.{k}" if prefix else k
            if isinstance(v, dict):
                walk(v, full_key)
            else:
                lines.append(f"  {full_key}: {v}")
    walk(_facts)
    lines.append("=== END VERIFIED FACTS ===")
    return "\n".join(lines)

_FACTS_CTX = _facts_context()


# ─── Lesson Generation ────────────────────────────────────────────────────────

def generate_lesson(topic: dict, level_key: str) -> dict:
    """
    Generate a full technical lesson for the topic.
    Returns dict with keys: overview, mechanics, equations, plant_context,
    failure_modes, further_reading, raw_text
    """
    level_name = LEVELS.get(level_key, LEVELS["1"])

    prompt = f"""You are a world-class expert in Li-Ion and EV battery cell manufacturing.
You are writing a highly technical daily lesson for an audience of: {level_name}.

TOPIC: {topic['title']}
STAGE: {topic['stage']}

{_FACTS_CTX}

CRITICAL RULES:
1. Be crystal clear, structured, and deeply technical — no fluff, no hand-waving.
2. Explain the physical/electrochemical CAUSE -> EFFECT clearly in every section.
3. All numerical values MUST be from the verified facts above or stated as a
   RANGE with explanation of what drives variation (never invent single numbers).
4. Use correct SI units and Unicode symbols (², ³, ⁺, ⁻, Δ, η, τ, ε, →, ≥, ≤, ×).
5. FORMATTING RULE: Do NOT use Markdown symbols (no **, no ##, no ```, no $...$).
   Use plain text with • bullets and numbered lists so it reads cleanly in Telegram.

Write the lesson in this EXACT format (use these exact section headers):

📖 CONCEPT OVERVIEW
[2-3 crisp paragraphs:
 - Paragraph 1: What this is and why it is critical to cell performance/yield/safety.
 - Paragraph 2: The underlying physics, chemistry, or transport mechanism (cause -> effect).
 - Paragraph 3: Key trade-offs engineers must balance.]

⚗️ PROCESS MECHANICS
[Step-by-step engineering breakdown using • bullets:
 • Process parameters and typical industrial ranges
 • Equipment & tooling specifications
 • Critical control variables and parameter interactions]

📐 KEY EQUATIONS
[List 2-4 governing equations in clean Unicode text, each with:
 • Equation name and formula
 • Variable definitions with SI units and typical values]

🏭 PLANT-SCALE CONTEXT
[How this runs in a GWh-scale production line:
 • Line speed, throughput, and inline metrology/QC
 • Cost/yield impact and Cp/Cpk control targets]

⚠️ FAILURE MODES
[List 3 distinct failure modes in this exact format:
 1. [Defect Name]: Root Cause -> Cell Impact -> Detection Method -> Corrective Action]

📚 FURTHER READING
[2 specific peer-reviewed paper or handbook references (Author, Journal, Year)]

Keep each section clear, scannable, and substantive. Total length: 650-900 words."""

    raw = llm_call(prompt)
    # Strip stray markdown bold/header markers if model still emitted any
    raw = re.sub(r"\*\*(.*?)\*\*", r"\1", raw)
    raw = re.sub(r"^#{1,4}\s*", "", raw, flags=re.MULTILINE)

    # Parse sections
    sections = {
        "overview": "", "mechanics": "", "equations": "",
        "plant_context": "", "failure_modes": "", "further_reading": ""
    }
    patterns = {
        "overview":       r"📖\s*CONCEPT OVERVIEW\s*(.*?)(?=⚗️|$)",
        "mechanics":      r"⚗️\s*PROCESS MECHANICS\s*(.*?)(?=📐|$)",
        "equations":      r"📐\s*KEY EQUATIONS\s*(.*?)(?=🏭|$)",
        "plant_context":  r"🏭\s*PLANT-SCALE CONTEXT\s*(.*?)(?=⚠️|$)",
        "failure_modes":  r"⚠️\s*FAILURE MODES\s*(.*?)(?=📚|$)",
        "further_reading":r"📚\s*FURTHER READING\s*(.*?)$",
    }
    for key, pat in patterns.items():
        m = re.search(pat, raw, re.DOTALL)
        sections[key] = m.group(1).strip() if m else ""

    sections["raw_text"] = raw
    return sections


# ─── Q&A (Interactive Topic Chat) ────────────────────────────────────────────

def _clean_text(text: str) -> str:
    """Strip stray Markdown markers so text renders cleanly in Telegram."""
    text = re.sub(r"\*\*(.*?)\*\*", r"\1", text)
    text = re.sub(r"^#{1,4}\s*", "", text, flags=re.MULTILINE)
    return text.strip()


def answer_question(topic: dict, lesson_content: str,
                    question: str, level_key: str) -> str:
    level_name = LEVELS.get(level_key, LEVELS["1"])
    prompt = f"""You are an expert engineer specializing in Li-Ion cell manufacturing.
The user (level: {level_name}) just studied this lesson:

TOPIC: {topic['title']} | STAGE: {topic['stage']}

LESSON CONTENT (summary):
{lesson_content[:1500]}

{_FACTS_CTX}

USER'S QUESTION: {question}

INSTRUCTIONS:
- Answer clearly with engineering depth appropriate for {level_name}
- Use specific numbers, equations, and physical mechanisms (cause -> effect)
- If the question connects to other topics, note the connection and explain it
- If the question involves a value from verified facts, use those exact values
- If unsure of a specific value, give a typical industry range and explain variation
- Do NOT use Markdown symbols (no **, no ##, no $...$). Use • bullets and Unicode symbols.
- Keep answer focused and under 400 words
- End with one follow-up question to deepen understanding"""

    return _clean_text(llm_call(prompt))


# ─── Go Deeper ────────────────────────────────────────────────────────────────

def go_deeper(topic: dict, lesson_content: str, level_key: str) -> str:
    level_name = LEVELS.get(level_key, LEVELS["1"])
    prompt = f"""You are an expert in Li-Ion battery engineering.

The user has read the basic lesson on: {topic['title']}
They want to GO DEEPER into the most advanced/nuanced aspects.

LESSON ALREADY COVERED:
{lesson_content[:800]}

{_FACTS_CTX}

Write a 300-400 word ADVANCED EXTENSION covering:
1. The most non-obvious or counterintuitive aspect of this topic
2. Current research frontiers or unresolved challenges
3. How this topic interacts with adjacent manufacturing steps or phenomena
4. A specific calculation example or numerical case study

Target level: {level_name}. No repetition of what was already covered.
Do NOT use Markdown symbols (no **, no ##, no $...$). Use • bullets and Unicode symbols."""

    return _clean_text(llm_call(prompt))


# ─── Factory Example ──────────────────────────────────────────────────────────

def factory_example(topic: dict, level_key: str) -> str:
    prompt = f"""You are a process engineer at a 10 GWh/year Li-Ion cell gigafactory.

Provide a REAL PLANT-SCALE EXAMPLE for: {topic['title']}

Include:
• Specific equipment type/OEM category (e.g., Hirano slot-die coater)
• Actual process parameters used in production (ranges acceptable)
• A real problem that occurred on the line related to this topic
• How the team diagnosed and resolved it (root cause + corrective action)
• The production KPI impact (yield loss %, downtime, rework cost category)

{_FACTS_CTX}

Keep it concrete and specific. 250-350 words. No theoretical generalities.
Do NOT use Markdown symbols (no **, no ##, no $...$). Use • bullets and Unicode symbols."""

    return _clean_text(llm_call(prompt))


# ─── Quiz ─────────────────────────────────────────────────────────────────────

def generate_quiz(topic: dict, level_key: str) -> dict:
    level_name = LEVELS.get(level_key, LEVELS["1"])
    prompt = f"""Generate ONE advanced engineering quiz question on: {topic['title']}
Target level: {level_name}

The question should:
- Require calculation, design reasoning, or failure analysis (NOT simple recall)
- Include all necessary data/parameters in the question
- Have a unique correct answer or well-defined correct reasoning

Return in this EXACT format:
QUESTION: [the full question with all data needed]
HINT: [a 1-line hint without giving the answer]
ANSWER: [complete worked solution with equations and reasoning]
SCORING_CRITERIA: [3 bullet points describing what a full-mark answer must include]"""

    raw = llm_call(prompt)
    result = {"question": "", "hint": "", "answer": "", "criteria": ""}
    for key, pat in [
        ("question", r"QUESTION:\s*(.*?)(?=HINT:|$)"),
        ("hint",     r"HINT:\s*(.*?)(?=ANSWER:|$)"),
        ("answer",   r"ANSWER:\s*(.*?)(?=SCORING_CRITERIA:|$)"),
        ("criteria", r"SCORING_CRITERIA:\s*(.*?)$"),
    ]:
        m = re.search(pat, raw, re.DOTALL)
        result[key] = m.group(1).strip() if m else ""
    return result


def evaluate_quiz_answer(question: str, correct_answer: str,
                          criteria: str, user_answer: str) -> dict:
    prompt = f"""You are grading a battery engineering exam question.

QUESTION: {question}

CORRECT ANSWER (key points): {correct_answer}

SCORING CRITERIA:
{criteria}

STUDENT'S ANSWER: {user_answer}

Grade the answer 0-10 and provide detailed feedback.
Return in this EXACT format:
SCORE: [integer 0-10]
FEEDBACK: [specific feedback: what was correct, what was missing, what was wrong]
CORRECT_APPROACH: [the ideal answer approach in 2-3 sentences]"""

    raw = llm_call(prompt)
    score = 0
    m = re.search(r"SCORE:\s*(\d+)", raw)
    if m:
        score = min(10, max(0, int(m.group(1))))
    feedback = ""
    m = re.search(r"FEEDBACK:\s*(.*?)(?=CORRECT_APPROACH:|$)", raw, re.DOTALL)
    if m:
        feedback = m.group(1).strip()
    approach = ""
    m = re.search(r"CORRECT_APPROACH:\s*(.*?)$", raw, re.DOTALL)
    if m:
        approach = m.group(1).strip()
    return {"score": score, "feedback": feedback, "approach": approach}


# ─── Glossary ─────────────────────────────────────────────────────────────────

def generate_glossary(term: str) -> str:
    prompt = f"""You are a Li-Ion battery engineering expert.
Provide a rigorous technical glossary entry for: "{term}"

{_FACTS_CTX}

Format:
DEFINITION: [precise technical definition, 2-3 sentences]
GOVERNING EQUATION: [most relevant equation with variable definitions, or "N/A"]
TYPICAL VALUES: [numerical ranges from verified facts or literature, with units]
MEASUREMENT METHOD: [how this parameter is measured in a cell lab or factory]
RELEVANCE: [why this matters in cell manufacturing or electrochemistry, 1-2 sentences]"""

    return llm_call(prompt)


# ─── Equations for a topic ────────────────────────────────────────────────────

def get_topic_equations(topic: dict, level_key: str) -> list[dict]:
    prompt = f"""List the 4-6 most important equations for the topic: {topic['title']}

For each equation provide:
LABEL: [name of equation or parameter]
LATEX: [equation in LaTeX notation]
VARS: [define each variable with units and typical values]

Format as a numbered list 1. LABEL: ... LATEX: ... VARS: ...
Keep LaTeX clean and correct."""

    raw = llm_call(prompt)
    equations = []
    # Try to extract label + latex pairs
    items = re.findall(r'\d+\.\s+LABEL:\s*(.*?)\s+LATEX:\s*(.*?)\s+VARS:(.*?)(?=\d+\.|$)',
                       raw, re.DOTALL)
    for label, latex, vars_text in items:
        equations.append({
            "label": label.strip(),
            "latex": latex.strip(),
            "vars": vars_text.strip()
        })
    # Fallback: return at least label/latex if parsing is imperfect
    if not equations:
        for line in raw.split("\n"):
            if "=" in line and len(line) > 5:
                equations.append({"label": "Equation", "latex": line.strip(), "vars": ""})
    return equations[:6]
