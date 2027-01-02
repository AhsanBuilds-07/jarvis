import re

from backend.config.settings import ROOT
from .ai_config import Preferences

SYSTEM = (ROOT / "backend/prompts/system_prompt.txt").read_text(encoding="utf-8").strip()


def system_prompt(options: Preferences, voice: bool, educational: bool) -> str:
    instructions = [SYSTEM, f"Tone: {options.personality}."]
    if options.language != "Auto":
        instructions.append(f"Answer in {options.language}.")
    if options.length == "Brief":
        instructions.append("Be brief, ideally three sentences.")
    elif options.length == "Detailed":
        instructions.append("Give a detailed answer with examples.")
    elif voice:
        instructions.append("For speech, start with a short plain answer. Be concise unless asked for detail.")
    else:
        instructions.append("Keep answers concise unless the user asks for detail.")
    if educational:
        instructions.append("Teach the concept step by step, at an MCA student's level.")
    return " ".join(instructions)


# A style example with no subject of its own helps when switching from English.
HINGLISH_STYLE = (
    {"role": "user", "content": "Kya tum Hinglish mein baat kar sakte ho?"},
    {"role": "assistant", "content": "Bilkul! Main tumhe har concept simple shabdon mein samjha sakta hoon. "
     "Saare technical terms English mein rahenge, baaki baat aise hi hogi."},
)
HINGLISH_START = "Bilkul! Jab hum"


def response_language(question: str, language: str) -> str:
    if language == "Auto":
        if re.search(r"\b(hinglish|mujhe|samjhao|batao|kaise|kya|hai|mein|karo|samjha)\b", question, re.I):
            language = "Hinglish"
        if re.search(r"[\u0900-\u097f]|\bhindi\b", question, re.I) and "hinglish" not in question.lower():
            language = "Hindi"
        if language == "Auto" and re.search(r"\b(what|how|write|explain|give|show|when|why|tell|where|generate|create)\b", question, re.I):
            language = "English"
    return language


def language_cue(question: str, language: str, previous: list[str]) -> str:
    """Anchor short follow-ups to an earlier question for small models."""
    language = response_language(question, language)
    reminder = ""
    followup = r"\b(ye|ise|isko|this|that|previous|again|its|it|last question)\b"
    if re.search(followup, question, re.I) or question.lower().startswith("give me an example"):
        for earlier in reversed(previous):
            if not re.search(followup, earlier, re.I):
                reminder = f"\n[Continue the earlier topic: {earlier[:160]}]"
                break
    return reminder + {
        "Hinglish": "\n[Use Roman Hinglish, English letters only.]",
        "Hindi": "\n[उत्तर सरल हिंदी में देवनागरी में लिखें।]",
        "English": "\n[Answer in simple English.]",
    }.get(language, "")
