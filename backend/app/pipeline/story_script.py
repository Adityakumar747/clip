import os
import json
import logging
from typing import Dict, Any, Tuple
from app.config import settings

logger = logging.getLogger(__name__)

NICHE_INSTRUCTIONS = {
    "story": "Style: Facto Madhu / Dylan Anderson mystery & commentary. Fast, suspenseful, builds anticipation for what the viewer is about to see.",
    "gaming": "Style: High adrenaline, epic clutch moment, funny fail, or impossible maneuver. Energetic and hype.",
    "motivation": "Style: Stoic, hard-hitting truth, underdog triumph, discipline vs excuses.",
    "money": "Style: Wealth secrets, psychological trick, business power move, high-stakes curiosity.",
    "cartoon": "Style: Witty, playful, comical twist, expressive and humorous.",
    "general": "Style: Viral curiosity gap, shocking reveal, mind-blowing fact."
}


def generate_dual_language_scripts(visual_summary: str, niche: str = "story", target_duration: int = 30) -> Dict[str, Any]:
    """
    Generates synchronized English (US audience) and Hindi (Indian audience) scripts
    tailored specifically to the analyzed video content and chosen niche.
    """
    niche_style = NICHE_INSTRUCTIONS.get(niche, NICHE_INSTRUCTIONS["story"])
    word_target = int(target_duration * 2.4)  # ~70 words for 30s at normal speech rate

    system_prompt = (
        "You are an elite short-form video copywriter specializing in viral TikTok & YouTube Shorts. "
        "Write TWO viral narration scripts for the exact video described below: "
        "1. English Script (Target: US American audience - natural, punchy, curiosity-driven). "
        "2. Hindi Script (Target: Indian audience - engaging, conversational, Facto Madhu viral style). "
        f"Niche: {niche}. {niche_style}\n"
        f"Length: Strictly between 40 and {word_target} words each.\n"
        "Structure:\n"
        "- Hook (First sentence): Instant curiosity gap / shock.\n"
        "- Story: Follows the actual visual events.\n"
        "- Payoff: Climax and final thought.\n"
        "Return ONLY a valid JSON object:\n"
        "{\n"
        '  "hook_text_en": "ALL-CAPS 2-4 WORD HOOK FOR OVERLAY",\n'
        '  "hook_text_hi": "ALL-CAPS 2-4 WORD HOOK IN HINDI/HINGLISH",\n'
        '  "title_en": "Viral US YouTube Title with 1 emoji",\n'
        '  "title_hi": "Viral Hindi YouTube Title with 1 emoji",\n'
        '  "script_en": "Full English narration text",\n'
        '  "script_hi": "Full Hindi narration text (in Devanagari script)",\n'
        '  "tags": ["#shorts", "#viral", "#niche"]\n'
        "}"
    )

    user_content = f"Visual Video Summary:\n{visual_summary}"

    # Use Groq (primary) or Gemini (secondary)
    if settings.GROQ_API_KEY:
        try:
            from groq import Groq
            client = Groq(api_key=settings.GROQ_API_KEY)
            models_to_try = ["qwen/qwen3.8-27b", "qwen/qwen3.6-27b", "openai/gpt-oss-120b"]
            for model_id in models_to_try:
                try:
                    response = client.chat.completions.create(
                        model=model_id,
                        messages=[
                            {"role": "system", "content": system_prompt},
                            {"role": "user", "content": user_content}
                        ],
                        response_format={"type": "json_object"},
                        temperature=0.7,
                        max_tokens=500
                    )
                    data = json.loads(response.choices[0].message.content)
                    return data
                except Exception as model_err:
                    logger.warning(f"Groq model {model_id} failed: {model_err}")
                    continue
        except Exception as e:
            logger.warning(f"Groq dual script generation error: {e}")

    # Fallback to Gemini
    if settings.GEMINI_API_KEY:
        try:
            from google import genai
            client = genai.Client(api_key=settings.GEMINI_API_KEY)
            res = client.models.generate_content(
                model="gemini-2.5-flash",
                contents=f"{system_prompt}\n\n{user_content}",
                config={"response_mime_type": "application/json"}
            )
            return json.loads(res.text)
        except Exception as e:
            logger.warning(f"Gemini script generation fallback error: {e}")

    # Default fallback
    return {
        "hook_text_en": "LOOK CLOSER",
        "hook_text_hi": "ध्यान से देखो",
        "title_en": "Nobody Expected What Happened Next! 😱 #shorts",
        "title_hi": "इसके बाद जो हुआ किसी ने नहीं सोचा था! 😱 #shorts",
        "script_en": f"Wait until you see what happens in this clip. Nobody expected this to take such a crazy turn. Look closely at the exact moment everything changes. Would you have reacted the same way?",
        "script_hi": f"इस वीडियो को ध्यान से देखिए, क्योंकि जो आगे होने वाला है उस पर आपको यकीन नहीं होगा। जैसे ही यह हुआ सब हैरान रह गए। अगर आप यहाँ होते तो क्या करते?",
        "tags": ["#shorts", "#viral", f"#{niche}", "#trending"]
    }
