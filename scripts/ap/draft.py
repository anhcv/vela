"""Draft grounded answers for a brand application survey.

Two layers keep this cheap and safe:

* a deterministic rule layer answers the boilerplate questions that most brands
  reuse (purchase history, niche, how the creator promotes);
* a model layer is only called for the remaining free-text questions, using the
  brand description and the creator's verified persona facts.

Every generated answer passes an explicit style and shape check. Anything that
fails stays out of the submit path instead of being sent half-checked.
"""

from __future__ import annotations

import difflib
import json
import os
import re
import time
from http.client import HTTPException
from urllib import error, request

from . import config

PROVIDERS = {"deepseek": "deepseek-chat", "gemini": "gemini-2.5-flash-lite"}
KEYS = {"deepseek": "DEEPSEEK_API_KEY", "gemini": "GEMINI_API_KEY"}
MAX_ANSWER = 900
MAX_TEXT = 600

STYLE_RULES = """You write short answers to brand partnership applications for a creator.
Voice rules (strict):
- First person, plain spoken English, like a text to a brand you like, not a cover letter.
- One or two sentences per answer, under 45 words. Vary rhythm; avoid starting every answer with "I".
- Use contractions. Be concrete: name the product category or the brand's actual angle.
- Never use an em dash or en dash. Use commas, periods, or parentheses.
- Never use these moves: "not only ... but also", "it's not just ... it's ...", three-item lists,
  "in today's world", "more than just", "elevate", "seamless", "unlock", "delve", "tapestry",
  "testament", "furthermore", "moreover", "additionally", "game changer", "passionate about".
- No emojis, hashtags, links, handles, emails, phone numbers, follower counts, or invented metrics.
- Never claim you bought, used, or were endorsed by the brand.
- Answer the question that was asked. Do not add a closing call to action.
Return only JSON: {"answers": {"<question id>": "<answer>"}}.
"""

NO_AI_PATTERNS = (
    r"not only\b", r"\bit'?s not just\b", r"\bmore than just\b", r"\bin today'?s\b",
    r"\belevat\w+", r"\bseamless\w*", r"\bunlock\w*", r"\bdelve\w*", r"\btapestry\b",
    r"\btestament\b", r"\bfurthermore\b", r"\bmoreover\b", r"\badditionally\b",
    r"\bgame[\s-]?chang\w+", r"\bpassionate about\b", r"\balign(s|ed)? with my values\b",
    r"\bsynerg\w+", r"\bleverag\w+", r"\brobust\b", r"\bcaptivat\w+", r"\bmeticulous\w*",
    r"\bcurat(e|ed|ing)\b", r"\bprioritiz\w+", r"\bembark\w*", r"\bjourney\b",
)
EMOJI = re.compile("[\U0001F300-\U0001FAFF\u2600-\u27BF]")
URL = re.compile(r"https?://|www\.", re.IGNORECASE)
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
HANDLE = re.compile(r"(?<![\w@])@[A-Za-z0-9._]{2,}")
HASHTAG = re.compile(r"#[A-Za-z0-9_]+")
DASH = re.compile("[\u2013\u2014]")
DIGITS = re.compile(r"\d+(?:[.,]\d+)*")
PURCHASE = re.compile(r"purchas|bought|buy from|order(ed)? from", re.IGNORECASE)
NICHE = re.compile(r"\bniche\b|\bcontent (?:about|focus)\b|\bwhat do you post\b", re.IGNORECASE)
HEARD = re.compile(r"how did you (?:hear|find)|where did you (?:hear|find)|how you heard", re.IGNORECASE)
PROMOTE = re.compile(r"how (?:will|do|would) you promote|promotion plan|promote (?:our|the|your)", re.IGNORECASE)
WHY = re.compile(r"why (?:do you|would you|you'd)|why our|why .*community|what drew you", re.IGNORECASE)
TERMS = re.compile(r"agree|terms|guidelines|consent", re.IGNORECASE)
OPTIONAL_SKIP = re.compile(r"\bif you (?:have|did)|anything else|additional comments|optional\b", re.IGNORECASE)
PARENT = re.compile(r"parent of a teen|are you a parent|do you have (?:kids|children)", re.IGNORECASE)
AGE_CONSENT = re.compile(r"at least 18|18 years|legal age|age of majority", re.IGNORECASE)
GUARDIAN = re.compile(r"legal guardian|parent contact|guardian contact", re.IGNORECASE)
CAMERA = re.compile(r"comfort.*camera|camera.*comfort|on camera|in front of (?:the )?camera", re.IGNORECASE)
HEIGHT = re.compile(r"\bheight\b", re.IGNORECASE)
PANT = re.compile(r"pant size|waist size", re.IGNORECASE)
SHIRT = re.compile(r"shirt size|t-?shirt size", re.IGNORECASE)
DRESS = re.compile(r"dress size", re.IGNORECASE)
SHOE = re.compile(r"shoe size", re.IGNORECASE)
FOLLOWERS = re.compile(r"how many.*followers|follower count|estimated followers", re.IGNORECASE)
ENGAGE = re.compile(r"how often.*engage", re.IGNORECASE)
REGION = re.compile(r"region.*followers|followers.*based", re.IGNORECASE)
SHIPPING = re.compile(r"shipping address|mailing address|\baddress\b", re.IGNORECASE)
PHONE = re.compile(r"phone", re.IGNORECASE)
EMAIL = re.compile(r"email address|contact email|what is your email", re.IGNORECASE)
AGE = re.compile(r"how old are you|your age\b", re.IGNORECASE)
GENDER = re.compile(r"\bgender\b", re.IGNORECASE)
COMFORT_PHOTO = re.compile(r"comfortable (?:taking|creating|making).*(?:photos|videos|reels|content|swimsuits)", re.IGNORECASE)
WORK_WITH = re.compile(r"would you like to work with us|interested in working with|do you want to work with us", re.IGNORECASE)
PLATFORM = re.compile(r"primary platform|platform.*create|strongest platform", re.IGNORECASE)
CONTENT_TYPE = re.compile(r"what type of content|kind of content|content do you (?:post|create)", re.IGNORECASE)
ENGAGEMENT_RATIO = re.compile(r"engagement ratio|engagement rate", re.IGNORECASE)
COUNTRY = re.compile(r"what country|country are you|located in", re.IGNORECASE)
IF_SO = re.compile(r"^if so\b|if so,|if yes", re.IGNORECASE)
AFFILIATE = re.compile(r"affiliate marketing before|done affiliate", re.IGNORECASE)
RATE = re.compile(r"rate per post|current rate|pricing", re.IGNORECASE)
DECLINE = re.compile(
    r"\bi(?:'ll| will) pass\b|\bnot a (?:good )?fit\b|\bmismatch\b|\bnot interested\b|"
    r"\bno thanks\b|\bwouldn'?t (?:be|work)\b|\bcan'?t (?:work|support)\b|"
    r"\badult content\b|\bnot for me\b", re.IGNORECASE)


class DraftError(ValueError):
    reason = "needs_human"


def _choice(options, wanted):
    for option in options or []:
        if str(option).strip().casefold() == wanted.casefold():
            return option
    return None


def _option_matching(options, patterns):
    for option in options or []:
        text = str(option)
        if any(re.search(pattern, text, re.IGNORECASE) for pattern in patterns):
            return option
    return None


def _join(parts):
    values = [part.strip() for part in parts if part and part.strip()]
    if not values:
        return ""
    if len(values) == 1:
        return values[0]
    return ", ".join(values[:-1]) + " and " + values[-1]


def persona_label(creator):
    content = (creator.get("content_categories") or "").replace("|", ",").strip()
    products = (creator.get("product_types") or "").replace("|", ",").strip()
    content = _join(content.split(","))
    products = _join(products.split(","))
    if content and products:
        return f"{content} creator focused on {products}"
    if content:
        return f"{content} creator"
    return "lifestyle creator"


def _closest_number(options, value):
    wanted = int(str(value).strip() or 0)
    numbers = []
    for option in options:
        try:
            numbers.append((abs(int(str(option).strip()) - wanted), option))
        except ValueError:
            continue
    return sorted(numbers)[0][1] if numbers else None


def _rule_answer(question, creator, brand):
    text = str(question.get("question") or "").strip()
    kind = str(question.get("questionType") or "").upper()
    options = [str(item) for item in (question.get("answerOptions") or [])]
    facts = creator.get("facts") or {}
    select = kind in {"SELECT_RADIO", "SELECT_DROPDOWN"}

    def yes_no(answer="Yes"):
        return (_choice(options, answer) or _option_matching(options, (r"^yes$", r"^no$"))
                or answer) if select else answer

    if IF_SO.search(text):
        return yes_no("No") if select else "None yet."
    if PLATFORM.search(text):
        platform = "Instagram" if "Instagram" in options or not options else options[0]
        return [platform] if kind == "MULTISELECT" else (
            _choice(options, platform) or platform if select else platform)
    if ENGAGEMENT_RATIO.search(text):
        value = facts.get("engagement_ratio", "3%")
        if select:
            return (_choice(options, "1% - 6%") or _option_matching(options, (r"1\s*%", r"3\s*%"))
                    or value)
        return value
    if CONTENT_TYPE.search(text):
        if kind == "MULTISELECT":
            choice = _choice(options, "Both") or _choice(options, "Photos") or (
                options[0] if options else "Photos")
            return [choice]
        if select:
            return (_choice(options, "Both") or _choice(options, "Photos")
                    or (options[0] if options else "Both"))
        return f"I mostly make content around {(creator.get('product_types') or 'my niche').replace('|', ', ')}."
    if COUNTRY.search(text):
        value = facts.get("country", "United States")
        return (_choice(options, value) or _option_matching(options, (r"united states", r"usa", r"\bus\b"))
                or value) if select else value
    if AFFILIATE.search(text):
        return yes_no("No") if select else "Not yet."
    if RATE.search(text):
        return "Happy to discuss rates once we agree on deliverables and usage."

    if GUARDIAN.search(text):
        return "n/a"
    if AGE_CONSENT.search(text):
        return yes_no("Yes")
    if PURCHASE.search(text):
        if select:
            return (_choice(options, "No") or _choice(options, "Not yet, but I plan to!")
                    or _option_matching(options, (r"\bno\b", r"not yet")))
        return "I haven't bought from you yet." if not OPTIONAL_SKIP.search(text) else None
    if HEARD.search(text):
        if select:
            return (_option_matching(options, (r"instagram", r"social", r"creator", r"collabs"))
                    or _choice(options, "Yes"))
        return "I found you through Shopify Collabs while looking for brands in my space."
    if PARENT.search(text):
        return yes_no(facts.get("parent_teen", "No"))
    if CAMERA.search(text):
        value = facts.get("comfort_camera", "9")
        return (_choice(options, value) or _closest_number(options, value) or value) if select else value
    if HEIGHT.search(text):
        return (facts.get("height_cm", "168") + " cm") if "cm" in text.lower() else facts.get("height_ft", "5'6\"")
    if PANT.search(text):
        return facts.get("pant_size", "M")
    if SHIRT.search(text):
        return facts.get("shirt_size", "M")
    if DRESS.search(text):
        return facts.get("dress_size", "6")
    if SHOE.search(text):
        return facts.get("shoe_size", "8")
    if FOLLOWERS.search(text):
        if select:
            if not options:
                return facts.get("followers", "3000")
            return (_choice(options, facts.get("follower_range", ""))
                    or _option_matching(options, (r"1[,.]?000", r"5[,.]?000", r"over"))
                    or options[0])
        return facts.get("followers", "3000")
    if ENGAGE.search(text) and select:
        return (_choice(options, facts.get("engagement", "Weekly"))
                or _option_matching(options, (r"weekly", r"daily", r"monthly")))
    if REGION.search(text):
        region = facts.get("region", "USA")
        if kind == "MULTISELECT":
            return [region] if region in options or not options else []
        return _choice(options, region) or region
    if PHONE.search(text):
        return facts.get("phone", "Prefer email contact")
    if EMAIL.search(text):
        return facts.get("email", "")
    if SHIPPING.search(text):
        return facts.get("address", "Happy to share my shipping address once approved.")
    if AGE.search(text):
        return facts.get("age", "28")
    if GENDER.search(text):
        if select:
            if not options:
                return "Prefer not to say"
            return (_choice(options, "Prefer not to say") or _choice(options, "Non-binary")
                    or _choice(options, "Other") or options[0])
        return "Prefer not to say"
    if COMFORT_PHOTO.search(text):
        return yes_no("Yes")
    if WORK_WITH.search(text):
        return yes_no("Yes") if select else "Yes, I'd like to work with you."
    if NICHE.search(text):
        return persona_label(creator)
    if TERMS.search(text) and select:
        return _option_matching(options, (r"^yes$", r"agree", r"accept"))
    if PROMOTE.search(text):
        products = (creator.get("product_types") or "").replace("|", ", ").strip(", ")
        label = products.lower() if products else (brand.get("product_category") or "products").lower()
        return (f"I'd make a couple of short reels and stories using the {label} in my normal "
                f"routine, then keep the link in my bio and a story highlight.")
    if OPTIONAL_SKIP.search(text) and WHY.search(text):
        return None
    return None


def _question_payload(question):
    return {
        "id": str(question.get("id")),
        "question": str(question.get("question") or "").strip(),
        "type": str(question.get("questionType") or "TEXT").upper(),
        "options": [str(item) for item in (question.get("answerOptions") or [])],
        "required": bool(question.get("required")),
    }


def _facts(creator, brand, survey):
    profile = (survey or {}).get("brand") or brand or {}
    return {
        "creator": {
            "first_name": creator.get("given_name") or "",
            "handle": creator.get("handle") or "",
            "persona": persona_label(creator),
            "content_categories": (creator.get("content_categories") or "").replace("|", ",").strip(),
            "product_types": (creator.get("product_types") or "").replace("|", ",").strip(),
            "country": creator.get("country") or "United States",
        },
        "facts": creator.get("facts") or {},
        "brand": {
            "name": profile.get("name") or "",
            "description": (profile.get("description") or "").strip()[:1400],
            "category": brand.get("product_category") or "",
        },
    }


def _style_facts(facts):
    values = {}
    for section in (facts or {}).values():
        if isinstance(section, dict):
            values.update(section)
    return values


def _model_call(provider, facts, questions):
    key = os.environ.get(KEYS[provider], "").strip()
    if not key:
        raise DraftError(f"Set {KEYS[provider]} in the environment.")
    prompt = json.dumps({
        "brand": facts["brand"],
        "creator": facts["creator"],
        "facts": facts.get("facts") or {},
        "questions": [_question_payload(question) for question in questions],
    }, ensure_ascii=False)
    if provider == "deepseek":
        url = "https://api.deepseek.com/chat/completions"
        auth = {"Authorization": "Bearer " + key}
        body = {
            "model": PROVIDERS[provider],
            "messages": [
                {"role": "system", "content": STYLE_RULES},
                {"role": "user", "content": prompt},
            ],
            "response_format": {"type": "json_object"},
            "thinking": {"type": "disabled"},
            "temperature": 0.7,
            "max_tokens": 1200,
        }
    else:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{PROVIDERS[provider]}:generateContent"
        auth = {"x-goog-api-key": key}
        body = {
            "systemInstruction": {"parts": [{"text": STYLE_RULES}]},
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {"responseMimeType": "application/json",
                                 "maxOutputTokens": 1200, "temperature": 0.7},
        }
    req = request.Request(url, data=json.dumps(body).encode("utf-8"),
                          headers={"Content-Type": "application/json", **auth}, method="POST")
    try:
        with request.urlopen(req, timeout=60) as response:
            raw = response.read()
    except error.HTTPError as exc:
        exc.close()
        raise DraftError(f"Model provider returned HTTP {exc.code}.") from None
    except (OSError, ValueError, HTTPException) as exc:
        raise DraftError(f"Model provider connection failed ({type(exc).__name__}).") from None
    envelope = json.loads(raw.decode("utf-8"))
    try:
        if provider == "deepseek":
            choice = envelope["choices"][0]
            content = choice["message"]["content"]
            usage = envelope.get("usage") or {}
        else:
            choice = envelope["candidates"][0]
            content = "".join(part["text"] for part in choice["content"]["parts"])
            usage = {"prompt_tokens": 0, "completion_tokens": 0}
    except (KeyError, IndexError, TypeError) as exc:
        raise DraftError("Model response did not match the expected format.") from exc
    try:
        parsed = json.loads(content)
    except ValueError:
        raise DraftError("Model returned text instead of JSON.") from None
    answers = parsed.get("answers") if isinstance(parsed, dict) else None
    if not isinstance(answers, dict):
        raise DraftError("Model JSON has no answers object.")
    return answers, usage


def style_issues(text, facts, seen_openings=None, allow_contact=False):
    issues = []
    if isinstance(text, list):
        text = ", ".join(str(item) for item in text)
    if not isinstance(text, str) or not text.strip():
        return ["empty"]
    if len(text) > MAX_ANSWER:
        issues.append("too_long")
    if DASH.search(text):
        issues.append("dash")
    for pattern in NO_AI_PATTERNS:
        if re.search(pattern, text, re.IGNORECASE):
            issues.append("ai_phrase:" + pattern)
            break
    if EMOJI.search(text):
        issues.append("emoji")
    if URL.search(text) or EMAIL.search(text) or HANDLE.search(text) or HASHTAG.search(text):
        if not allow_contact:
            issues.append("contact_or_link")
    if text.count("!") > 1:
        issues.append("exclamations")
    if DECLINE.search(text):
        issues.append("declines_brand")
    facts_text = " ".join(str(value) for value in (facts or {}).values())
    for number in DIGITS.findall(text):
        if number not in facts_text:
            issues.append("unsupported_number")
            break
    return issues


def _shape_answer(question, answer):
    kind = str(question.get("questionType") or "TEXT").upper()
    options = [str(item) for item in (question.get("answerOptions") or [])]
    if kind == "MULTISELECT":
        if isinstance(answer, str):
            parts = re.split(r"\s*(?:,|/|;|\band\b)\s*", answer)
            answer = [part for part in parts if part]
        values = answer if isinstance(answer, list) else [answer]
        values = [str(value).strip() for value in values if str(value).strip()]
        mapped = []
        for value in values:
            if options:
                match = next((option for option in options
                              if option.strip().casefold() == value.casefold()), None)
                if match is None:
                    close = difflib.get_close_matches(value, options, n=1, cutoff=0.8)
                    match = close[0] if close else None
                if match is None and "primary" in str(question.get("question") or "").lower():
                    match = options[0]
                if match is None:
                    return None, "option_not_allowed"
                mapped.append(match)
            else:
                mapped.append(value)
        if not mapped and question.get("required"):
            return None, "required"
        return mapped, ""
    if not isinstance(answer, str):
        return None, "not_text"
    answer = re.sub(r"\s+", " ", answer).strip()
    if kind in {"SELECT_RADIO", "SELECT_DROPDOWN"} and options:
        exact = next((option for option in options if option.casefold() == answer.casefold()), None)
        if exact is None:
            fuzzy = [option for option in options
                     if option.casefold() in answer.casefold()
                     or answer.casefold() in option.casefold()]
            if len(fuzzy) == 1:
                exact = fuzzy[0]
        if exact is None:
            close = difflib.get_close_matches(answer, options, n=1, cutoff=0.8)
            exact = close[0] if close else None
        if exact is None:
            return None, "option_not_allowed"
        return exact, ""
    limit = MAX_TEXT if kind in {"TEXT", "TEXT_LONG"} else MAX_ANSWER
    if len(answer) > limit:
        return None, "too_long"
    return answer, ""


def draft_answers(creator, brand, survey, provider="deepseek", dry_run=False):
    """Return an answer bundle for one brand and one persona."""
    questions = [question for question in (survey.get("survey") or {}).get("questions") or []
                 if str(question.get("questionType") or "").upper() not in {"HIDDEN", "FILE"}]
    facts = _facts(creator, brand, survey)
    style_facts = _style_facts(facts)
    answers, sources, needs_human = {}, {}, []
    pending = []
    for question in questions:
        answer = _rule_answer(question, creator, brand)
        if answer is not None:
            shaped, problem = _shape_answer(question, answer)
            if shaped is not None and not style_issues(shaped, style_facts,
                                                       allow_contact=True):
                answers[str(question.get("id"))] = shaped
                sources[str(question.get("id"))] = "rule"
                continue
        if question.get("required") or not OPTIONAL_SKIP.search(str(question.get("question") or "")):
            pending.append(question)
        else:
            answers[str(question.get("id"))] = "" if str(question.get("questionType") or "").upper() in {"TEXT", "TEXT_LONG"} else []
            sources[str(question.get("id"))] = "skipped_optional"

    usage = {"prompt_tokens": 0, "completion_tokens": 0}
    if pending and provider != "offline":
        generated, usage = _model_call(provider, facts, pending)
        seen_openings = {str(answer).split(" ", 1)[0].casefold()
                         for answer in answers.values() if isinstance(answer, str) and answer}
        for question in pending:
            question_id = str(question.get("id"))
            raw = generated.get(question_id)
            shaped, problem = _shape_answer(question, raw)
            issues = style_issues(shaped, style_facts, seen_openings) if shaped is not None else [problem]
            if issues:
                needs_human.append({"id": question_id, "question": question.get("question"),
                                    "issues": issues})
                continue
            answers[question_id] = shaped
            sources[question_id] = "ai"
            if isinstance(shaped, str):
                seen_openings.add(shaped.split(" ", 1)[0].casefold())
    elif pending:
        for question in pending:
            needs_human.append({"id": str(question.get("id")), "question": question.get("question"),
                                "issues": ["provider_offline"]})

    return {
        "version": 1,
        "persona_key": creator.get("persona_key") or "",
        "provider": provider,
        "model": PROVIDERS.get(provider) if provider in PROVIDERS and pending else None,
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "brand": {"id": brand.get("id"), "name": facts["brand"]["name"],
                  "category": facts["brand"]["category"]},
        "answers": answers,
        "sources": sources,
        "needs_human": needs_human,
        "usage": usage,
        "dry_run": bool(dry_run),
    }


def to_question_answers(answers, survey):
    """Convert a cached bundle to the API's questionAnswers list."""
    payload = []
    by_id = {str(question.get("id")): question
             for question in (survey.get("survey") or {}).get("questions") or []}
    for question_id, question in by_id.items():
        if question_id not in answers:
            continue
        value = answers[question_id]
        if value in ("", [], None):
            continue
        payload.append({"questionId": question_id,
                        "answers": value if isinstance(value, list) else [value]})
    return payload


def creator_profile_payload(creator, survey):
    """Build the About You payload; only send questions the brand actually asks."""
    available = set((survey.get("survey") or {}).get("availableProfileQuestions") or [])
    payload = {
        "firstName": creator.get("given_name") or "",
        "lastName": creator.get("family_name") or "",
    }
    if "GENDER" in available:
        payload["gender"] = "PREFER_NOT_TO_SAY"
    if "BIRTHDAY" in available and creator.get("birthday"):
        payload["birthday"] = creator["birthday"]
    if "LOCATION" in available:
        payload["location"] = {"country": "US"}
    return payload
