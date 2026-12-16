import os
import json
import logging
from typing import Dict, Any
from app.config import settings

logger = logging.getLogger(__name__)

NICHE_INSTRUCTIONS = {
    "story": (
        "Style: Facto Madhu / Dylan Anderson / Zack D. Films mystery-commentary style. "
        "Start with a SHOCKING or SUSPICIOUS hook that creates a MASSIVE curiosity gap. "
        "Use phrases like 'Nobody knew what was about to happen...', 'What they didn't realize was...', 'The moment that changed everything was...'. "
        "Build tension through the middle, then deliver a satisfying climax. Keep it punchy, fast-paced."
    ),
    "gaming": (
        "Style: Esports/gaming highlight commentary - high energy, hype and adrenaline. "
        "Open with the PEAK moment teaser: 'This player just did the IMPOSSIBLE...', 'What happened in the last 5 seconds will break your brain...'. "
        "Use gaming slang: clutch, goated, insane, cracked, no way. React like a shocked commentator."
    ),
    "motivation": (
        "Style: Stoic philosopher meets modern hustle culture. Hard-hitting truth bombs. "
        "Open with a PAINFUL truth: 'Most people are one decision away from changing their life, but they choose comfort instead...'. "
        "Reference real struggles, contrast mediocrity vs greatness. Close with a powerful actionable line."
    ),
    "money": (
        "Style: Financial secrets revealed, psychology of wealth, shocking money facts. "
        "Hook: 'The 1% don't want you to know this...', 'This one financial habit separates the rich from everyone else...'. "
        "Keep it factual but dramatic - make the viewer feel they are learning a secret the mainstream hides."
    ),
    "cartoon": (
        "Style: Witty animated storytelling. Playful, expressive, uses exaggeration and humor. "
        "Hook should be fun and surprising: 'What if I told you the villain was actually RIGHT?', 'Nobody noticed this detail for 20 years...'. "
        "Keep tone light, use irony, and deliver a clever punchline at the end."
    ),
    "general": (
        "Style: Mind-blowing viral fact / shocking reveal / pattern interrupt content. "
        "Hook: 'This should NOT be possible...', 'In [YEAR], something happened that science still can't explain...'. "
        "Build suspense, deliver a WOW payoff. Make the viewer say 'wait, WHAT?' and share it."
    ),
}


def generate_dual_language_scripts(visual_summary: str, niche: str = "story", target_duration: int = 30) -> Dict[str, Any]:
    """
    Generates high-quality synchronized English (US audience) and Hindi (Indian audience) scripts
    tailored specifically to the analyzed video content and chosen niche.
    Scripts are engineered for maximum retention and virality.
    """
    niche_style = NICHE_INSTRUCTIONS.get(niche, NICHE_INSTRUCTIONS["story"])
    # Accurate word target: ~2.8 words/second for natural energetic speech
    word_target = int(target_duration * 2.8)

    system_prompt = f"""You are a world-class viral short-form video copywriter. Your scripts have generated 100M+ views on TikTok and YouTube Shorts.

MISSION: Write TWO high-converting narration scripts for the EXACT video described below:
1. English Script — Target: US American audience. Natural, punchy, curiosity-driven. Sounds like Dylan Anderson or Zack D. Films.
2. Hindi Script — Target: Indian audience. Engaging, conversational, Facto Madhu or MrBeast-Hindi viral style.

NICHE: {niche}
STYLE GUIDE: {niche_style}

STRICT RULES:
- LENGTH: Each script must be between {max(35, word_target - 15)} and {word_target} words. NO SHORTER. NO LONGER.
- HOOK (first 1-2 sentences): Create an IMMEDIATE curiosity gap or shock. The viewer MUST keep watching.
  Good examples: "Nobody was ready for what came next...", "For 10 years, no one noticed this...", "This is the moment everything changed..."
- STORY (middle): Follow the ACTUAL visual events from the video summary. NO FABRICATION. NO GENERIC FILLER.
- PAYOFF (last sentence): Emotional climax + lingering thought that makes them comment/share.
- LANGUAGE: US English must sound natural and conversational, not robotic. Use contractions (they're, didn't, what's).
- RHYTHM: Write for speech, not reading. Short punchy sentences. Vary length for drama.
- NO filler: Never use "In conclusion", "To summarize", "In this video we will see".

Return ONLY a valid JSON object (no markdown, no code block):
{{
  "hook_text_en": "ALL-CAPS 2-5 WORD HOOK FOR TEXT OVERLAY (creates curiosity)",
  "hook_text_hi": "ALL-CAPS 2-5 WORD HOOK IN HINDI/HINGLISH",
  "title_en": "Viral US YouTube Title with 1 emoji — max 60 chars",
  "title_hi": "Viral Hindi YouTube Title with 1 emoji — max 60 chars",
  "script_en": "Full English narration text — {max(35, word_target - 15)} to {word_target} words",
  "script_hi": "Full Hindi narration text in Devanagari script — same word count range",
  "tags": ["#shorts", "#viral", "#trending", "#{niche}"]
}}"""

    user_content = f"VIDEO CONTENT TO WRITE ABOUT:\n{visual_summary}"

    # Try Groq first (primary - fastest)
    if settings.GROQ_API_KEY:
        result = _try_groq(system_prompt, user_content)
        if result:
            return result

    # Fallback to Gemini
    if settings.GEMINI_API_KEY:
        result = _try_gemini(system_prompt, user_content)
        if result:
            return result

    # Static fallback (should rarely hit this)
    return _default_fallback(niche)


def _try_groq(system_prompt: str, user_content: str) -> Dict[str, Any] | None:
    """Attempts to generate script using Groq API."""
    try:
        from groq import Groq
        client = Groq(api_key=settings.GROQ_API_KEY)

        # Try models in preference order
        models_to_try = [
            "llama-3.3-70b-versatile",
            "llama-3.1-70b-versatile",
            "mixtral-8x7b-32768",
            "qwen/qwen3.8-27b",
            "llama3-70b-8192",
        ]

        for model_id in models_to_try:
            try:
                response = client.chat.completions.create(
                    model=model_id,
                    messages=[
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_content}
                    ],
                    response_format={"type": "json_object"},
                    temperature=0.75,
                    max_tokens=800,
                )
                raw = response.choices[0].message.content
                data = json.loads(raw)
                # Validate required fields
                if all(k in data for k in ["script_en", "script_hi", "hook_text_en"]):
                    logger.info(f"Script generated via Groq model: {model_id}")
                    return data
            except json.JSONDecodeError as je:
                logger.warning(f"Groq {model_id} returned invalid JSON: {je}")
                continue
            except Exception as model_err:
                logger.warning(f"Groq model {model_id} failed: {model_err}")
                continue
    except Exception as e:
        logger.warning(f"Groq initialization failed: {e}")
    return None


def _try_gemini(system_prompt: str, user_content: str) -> Dict[str, Any] | None:
    """Attempts to generate script using Gemini API."""
    try:
        from google import genai
        client = genai.Client(api_key=settings.GEMINI_API_KEY)
        full_prompt = f"{system_prompt}\n\n{user_content}"

        res = client.models.generate_content(
            model="gemini-2.5-flash",
            contents=full_prompt,
            config={"response_mime_type": "application/json"}
        )
        if res.text:
            data = json.loads(res.text)
            if all(k in data for k in ["script_en", "script_hi", "hook_text_en"]):
                logger.info("Script generated via Gemini 2.5 Flash")
                return data
    except Exception as e:
        logger.warning(f"Gemini script generation failed: {e}")
    return None


def _default_fallback(niche: str) -> Dict[str, Any]:
    """Returns a high-quality static fallback script when AI is unavailable."""
    fallbacks = {
        "story": {
            "hook_text_en": "NOBODY SAW THIS COMING",
            "hook_text_hi": "किसी ने नहीं सोचा था",
            "title_en": "Nobody Expected What Happened Next... 😱 #shorts",
            "title_hi": "इसके बाद जो हुआ किसी ने नहीं सोचा था 😱 #shorts",
            "script_en": "For a split second, nobody moved. They couldn't believe what they were seeing. This wasn't supposed to happen — not here, not like this. But when it did, everything changed in an instant. The moment the camera caught it, the world stopped. What would you have done?",
            "script_hi": "एक पल के लिए सब थम गए। वो जो देख रहे थे, उस पर किसी को यकीन नहीं हुआ। ऐसा तो होना ही नहीं चाहिए था। लेकिन जब हुआ, सब कुछ पल भर में बदल गया। कैमरे ने जो पकड़ा वो दुनिया ने देखा। आप उस जगह होते तो क्या करते?",
        },
        "gaming": {
            "hook_text_en": "THIS SHOULD BE IMPOSSIBLE",
            "hook_text_hi": "ये कैसे पॉसिबल है",
            "title_en": "This Gaming Moment BROKE the Internet 🔥 #shorts",
            "title_hi": "इस गेमिंग पल ने इंटरनेट तोड़ दिया 🔥 #shorts",
            "script_en": "No one had ever done this before. Not at this level, not under this pressure. With the clock ticking and everything on the line, they pulled off the most insane play anyone had ever seen. The chat was going absolutely insane. Pro players watching live couldn't even believe it.",
            "script_hi": "इससे पहले किसी ने ऐसा नहीं किया था। इस प्रेशर में, इस लेवल पर। टाइमर चल रहा था और सब कुछ दांव पर था — और उन्होंने वो कर दिखाया जो किसी ने सोचा भी नहीं था। चैट पागल हो गई। प्रो प्लेयर्स भी विश्वास नहीं कर पाए।",
        },
        "motivation": {
            "hook_text_en": "MOST PEOPLE NEVER LEARN THIS",
            "hook_text_hi": "ज़्यादातर लोग ये नहीं जानते",
            "title_en": "The Truth About Success Nobody Tells You 💡 #shorts",
            "title_hi": "सफलता की वो सच्चाई जो कोई नहीं बताता 💡 #shorts",
            "script_en": "Most people are one decision away from changing everything. But they wait. They overthink. They tell themselves tomorrow. What they don't realize is that tomorrow never comes for those who aren't ready today. The people who win didn't have more time. They made better choices.",
            "script_hi": "ज़्यादातर लोग एक फैसले से अपनी ज़िंदगी बदल सकते हैं। लेकिन वो इंतज़ार करते हैं। सोचते रहते हैं। कल का इरादा बनाते हैं। जो वो नहीं समझते वो ये है कि उनके लिए कल कभी नहीं आता। जो जीतते हैं उनके पास वक्त ज़्यादा नहीं था — वो बेहतर चुनाव करते थे।",
        },
        "money": {
            "hook_text_en": "THE RICH HIDE THIS SECRET",
            "hook_text_hi": "अमीर लोग ये छुपाते हैं",
            "title_en": "The Financial Secret the 1% Hide From You 💰 #shorts",
            "title_hi": "वो financial secret जो अमीर लोग छुपाते हैं 💰 #shorts",
            "script_en": "The ultra-wealthy don't earn money the way you think. While most people trade time for money, the rich have engineered systems that make money while they sleep. It's not about working harder — it's about owning assets that work for you around the clock.",
            "script_hi": "सुपर अमीर लोग वैसे पैसे नहीं कमाते जैसा आप सोचते हैं। जबकि ज़्यादातर लोग समय के बदले पैसे लेते हैं, अमीरों ने ऐसी system बनाई है जो उनके सोते वक्त भी कमाती है। ये मेहनत के बारे में नहीं — ये ऐसी assets के बारे में है जो चौबीसों घंटे आपके लिए काम करें।",
        },
        "cartoon": {
            "hook_text_en": "WAIT THAT ACTUALLY HAPPENED",
            "hook_text_hi": "ये सच में हुआ था",
            "title_en": "This Cartoon Detail Will Break Your Brain 🧠 #shorts",
            "title_hi": "इस कार्टून डिटेल से दिमाग चकरा जाएगा 🧠 #shorts",
            "script_en": "Twenty years. Millions of viewers. And nobody noticed this one detail hidden in plain sight. The creators put it there on purpose — a little joke for the adults, hiding beneath something kids would see every single day. Once you see it, you can't unsee it.",
            "script_hi": "बीस साल। लाखों दर्शक। और किसी ने ये एक डिटेल नहीं देखी जो सबके सामने छुपी थी। क्रिएटर्स ने इसे जानबूझकर रखा था — बड़ों के लिए एक छोटा सा मज़ाक, जो बच्चे रोज़ देखते थे। एक बार देखने के बाद आप इसे कभी अनदेखा नहीं कर सकते।",
        },
        "general": {
            "hook_text_en": "THIS DEFIES ALL LOGIC",
            "hook_text_hi": "ये समझ से बाहर है",
            "title_en": "This Moment DEFIES All Logic 🤯 #shorts",
            "title_hi": "ये पल किसी के भी समझ से बाहर है 🤯 #shorts",
            "script_en": "Scientists have been studying this for years and they still can't fully explain what happened. By every known law of physics, this should have been impossible. But it happened — on camera, in front of witnesses, with no explanation anyone could agree on. What do you think caused this?",
            "script_hi": "वैज्ञानिक सालों से इसका अध्ययन कर रहे हैं और अभी तक पूरी तरह समझ नहीं पाए कि क्या हुआ। भौतिकी के हर ज्ञात नियम के हिसाब से ये असंभव होना चाहिए था। लेकिन ये हुआ — कैमरे पर, गवाहों के सामने, बिना किसी स्पष्टीकरण के। आपको क्या लगता है इसकी वजह क्या थी?",
        },
    }
    return fallbacks.get(niche, fallbacks["story"])
