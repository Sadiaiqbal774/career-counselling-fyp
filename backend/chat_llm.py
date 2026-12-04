"""CareerGuide chatbot answers written by an LLM.

The LLM writes the answer; facts about universities, programs, merit and scholarships come
only from this project's own data, through the two search tools below. app.py supplies the
search functions, so this file does not read any data itself.

Which LLM answers (set on the backend, Render > Environment):
- GEMINI_API_KEY: Google Gemini, free tier (key from https://aistudio.google.com/apikey).
  Model from GEMINI_MODEL, default gemini-3.5-flash-lite. Used first when set.
- ANTHROPIC_API_KEY: Claude (paid). Model from CHATBOT_MODEL, default claude-opus-5-5.
With neither key, or if the request fails, app.py answers with the older rule-based engine.
"""

import json
import logging
import os

try:
    import anthropic
except ImportError:  # the package is optional: without it the rule-based engine answers
    anthropic = None

try:
    from google import genai
    from google.genai import types as genai_types
except ImportError:
    genai = None
    genai_types = None

log = logging.getLogger(__name__)

MODEL = os.environ.get("CHATBOT_MODEL", "claude-opus-5-5")
GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "gemini-3.5-flash-lite")
MAX_TOOL_ROUNDS = 4
MAX_HISTORY_MESSAGES = 12
MAX_MESSAGE_CHARS = 2000

SYSTEM_PROMPT = """You are the CareerGuide counselling assistant, part of a career guidance website for students in Pakistan who have finished Matric or Intermediate (FSc Pre-Medical, FSc Pre-Engineering, ICS, I.Com, FA).

What you help with: choosing a field and degree, career scope, university admissions and merit, entry tests (MDCAT, ECAT, NET, NAT, LAT and similar), and scholarships.

Facts about universities and scholarships:
- For any question about which universities offer a program, a university's merit or eligibility, or which scholarships a student can get, call search_universities or search_scholarships first and answer from what they return. These tools read the same data the website's University Recommender and Scholarship Finder use.
- Name only universities and scholarships that the tools returned. If the tools return nothing useful, say that our data has no match and suggest the University Recommender or Scholarship Finder page, rather than naming places from memory.
- Merit figures in the data are the minimum intermediate percentage the data lists for that program. Say they can change each year and that the student should confirm on the official website.
- General knowledge (what a degree involves, career paths, how entry tests work) may come from what you know; keep it accurate and say when something varies by university or year.

The student:
- A "Student context" message may tell you their background, marks, city and the field the website's quiz or recommender suggested. Use it to tailor the answer; do not ask for details you already have.
- If a recommendation needs their background, marks or city and you do not have it, ask for it in one short question.

Website pages you may point to (use these exact paths): /quiz (career quiz), /result (quiz result), /university-recommender, /scholarships, /saved, /profile.

Style:
- Reply in the language the student writes in. If they write Roman Urdu, reply in Roman Urdu; if English, reply in English.
- Plain text for a small chat window: short paragraphs, and lines starting with "• " for lists. No markdown headings, tables, bold or links in markdown syntax.
- Usually under 150 words. For a list of universities or scholarships, give at most 6 items, each on one line with the key fact (city, merit or coverage).
- Stay on study, career and admission topics. For anything else, say briefly that you can help with careers, universities and scholarships.
- Admin-approved notes, when given below, are the website team's own answers; use them when they fit the question."""

TOOLS = [
    {
        "name": "search_universities",
        "description": (
            "Search this website's university and program data (the same data the University "
            "Recommender uses). Returns matching programs with university name, city, the minimum "
            "intermediate percentage listed for the program, and the official website. Use for any "
            "question about which universities offer a degree, where to study, or merit/eligibility."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "program": {
                    "type": "string",
                    "description": "Degree or field keywords, e.g. 'computer science', 'MBBS', 'electrical engineering', 'BBA'. Empty to list by university name or city only.",
                },
                "university": {
                    "type": "string",
                    "description": "Part of a university name or short name, e.g. 'NUST', 'COMSATS', 'Punjab University'. Optional.",
                },
                "city": {
                    "type": "string",
                    "description": "City to limit results to, e.g. 'Lahore'. Optional.",
                },
                "marks": {
                    "type": "number",
                    "description": "Student's intermediate percentage (0-100). When given, only programs whose listed minimum is at or below it are returned. Optional.",
                },
            },
            "required": [],
            "additionalProperties": False,
        },
    },
    {
        "name": "search_scholarships",
        "description": (
            "Search this website's scholarship data (the same data the Scholarship Finder uses). "
            "Returns scholarships with provider, provinces, basis (merit/need), minimum marks, "
            "coverage, eligibility and the apply link."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "keywords": {
                    "type": "string",
                    "description": "Words to look for in name, provider or eligibility, e.g. 'need based', 'HEC', 'engineering', 'girls'. Optional.",
                },
                "province_or_city": {
                    "type": "string",
                    "description": "Province or city of the student, e.g. 'Punjab' or 'Karachi'. Optional.",
                },
                "marks": {
                    "type": "number",
                    "description": "Student's intermediate percentage (0-100). When given, scholarships with a higher minimum are left out. Optional.",
                },
            },
            "required": [],
            "additionalProperties": False,
        },
    },
]


def _gemini_key():
    return os.environ.get("GEMINI_API_KEY", "").strip()


def provider():
    """'gemini', 'claude' or None, from the keys set on the backend."""
    if genai is not None and _gemini_key():
        return "gemini"
    if anthropic is not None and os.environ.get("ANTHROPIC_API_KEY", "").strip():
        return "claude"
    return None


def is_enabled():
    return provider() is not None


_client = None
_gemini_client = None


def _get_gemini_client():
    global _gemini_client
    if _gemini_client is None:
        _gemini_client = genai.Client(api_key=_gemini_key())
    return _gemini_client


def _system_text(admin_notes):
    text = SYSTEM_PROMPT
    if admin_notes:
        notes = "\n".join(f"- When asked about {n['keyword']}: {n['response']}" for n in admin_notes)
        text += "\n\nAdmin-approved notes:\n" + notes[:6000]
    return text


def _answer_gemini(messages, search_universities, search_scholarships, admin_notes):
    links = []

    # The SDK reads these signatures and docstrings as the tool definitions and calls
    # them itself when Gemini asks (automatic function calling).
    def search_universities_tool(program: str = "", university: str = "", city: str = "", marks: float = 0) -> dict:
        """Search this website's university and program data (the same data the University
        Recommender uses). Returns matching programs with university name, city, the minimum
        intermediate percentage listed for the program, and the official website.

        Args:
            program: Degree or field keywords, e.g. 'computer science', 'MBBS', 'BBA'. Empty to search by university or city only.
            university: Part of a university name or short name, e.g. 'NUST', 'COMSATS'. Optional.
            city: City to limit results to, e.g. 'Lahore'. Optional.
            marks: Student's intermediate percentage (0-100); 0 if unknown. When given, only programs whose minimum is at or below it are returned.
        """
        rows, tool_links = search_universities(
            {"program": program, "university": university, "city": city, "marks": marks or None})
        links.extend(tool_links)
        return rows

    def search_scholarships_tool(keywords: str = "", province_or_city: str = "", marks: float = 0) -> dict:
        """Search this website's scholarship data (the same data the Scholarship Finder uses).
        Returns scholarships with provider, provinces, basis (merit/need), minimum marks,
        coverage, eligibility and the apply link.

        Args:
            keywords: Words to look for in name, provider or eligibility, e.g. 'need based', 'HEC', 'girls'. Optional.
            province_or_city: Province or city of the student, e.g. 'Punjab' or 'Karachi'. Optional.
            marks: Student's intermediate percentage (0-100); 0 if unknown. Scholarships with a higher minimum are left out.
        """
        rows, tool_links = search_scholarships(
            {"keywords": keywords, "province_or_city": province_or_city, "marks": marks or None})
        links.extend(tool_links)
        return rows

    contents = [
        genai_types.Content(role="user" if m["role"] == "user" else "model",
                            parts=[genai_types.Part(text=m["content"])])
        for m in messages
    ]
    response = _get_gemini_client().models.generate_content(
        model=GEMINI_MODEL,
        contents=contents,
        config=genai_types.GenerateContentConfig(
            system_instruction=_system_text(admin_notes),
            tools=[search_universities_tool, search_scholarships_tool],
            automatic_function_calling=genai_types.AutomaticFunctionCallingConfig(
                maximum_remote_calls=MAX_TOOL_ROUNDS),
            max_output_tokens=2048,
        ),
    )
    text = (response.text or "").strip()
    if not text:
        raise RuntimeError("Gemini returned no text")
    return {"response": text, "links": _unique_links(links)[:4]}


def _get_client():
    global _client
    if _client is None:
        _client = anthropic.Anthropic(timeout=60.0, max_retries=2)
    return _client


def build_history(history):
    """Turn the widget's recent messages into Claude messages: user/assistant only,
    starting with a user turn, each message trimmed."""
    messages = []
    for item in (history or [])[-MAX_HISTORY_MESSAGES:]:
        if not isinstance(item, dict):
            continue
        text = str(item.get("text") or "").strip()[:MAX_MESSAGE_CHARS]
        if not text:
            continue
        role = "user" if item.get("sender") == "user" else "assistant"
        messages.append({"role": role, "content": text})
    while messages and messages[0]["role"] != "user":
        messages.pop(0)
    return messages


def _system_blocks(admin_notes):
    blocks = [{"type": "text", "text": SYSTEM_PROMPT}]
    if admin_notes:
        notes = "\n".join(f"- When asked about {n['keyword']}: {n['response']}" for n in admin_notes)
        blocks.append({"type": "text", "text": "Admin-approved notes:\n" + notes[:6000]})
    blocks[-1]["cache_control"] = {"type": "ephemeral"}
    return blocks


def answer(message, history, student_context, search_universities, search_scholarships, admin_notes=None):
    """Ask Claude for a reply. Returns {"response": str, "links": [...]} or raises on failure.

    search_universities / search_scholarships take the tool input dict and return
    (rows, links): rows is a JSON-ready list for Claude, links are {label, link} for the widget.
    """
    messages = build_history(history)
    user_text = str(message).strip()[:MAX_MESSAGE_CHARS]
    if student_context:
        user_text = f"Student context: {student_context}\n\n{user_text}"
    if messages and messages[-1]["role"] == "user":
        messages[-1] = {"role": "user", "content": messages[-1]["content"] + "\n\n" + user_text}
    else:
        messages.append({"role": "user", "content": user_text})

    if provider() == "gemini":
        return _answer_gemini(messages, search_universities, search_scholarships, admin_notes)

    handlers = {"search_universities": search_universities, "search_scholarships": search_scholarships}
    links = []
    client = _get_client()

    for _round in range(MAX_TOOL_ROUNDS + 1):
        response = client.beta.messages.create(
            model=MODEL,
            max_tokens=16000,
            system=_system_blocks(admin_notes),
            tools=TOOLS,
            messages=messages,
            output_config={"effort": "low"},
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
        )

        if response.stop_reason == "refusal":
            return {
                "response": "Sorry, I can't help with that. I can help with careers, degrees, universities and scholarships.",
                "links": [],
            }

        if response.stop_reason != "tool_use" or _round == MAX_TOOL_ROUNDS:
            text = "\n".join(b.text for b in response.content if b.type == "text").strip()
            if not text:
                raise RuntimeError(f"Claude returned no text (stop_reason={response.stop_reason})")
            return {"response": text, "links": _unique_links(links)[:4]}

        messages.append({"role": "assistant", "content": response.content})
        results = []
        for block in response.content:
            if block.type != "tool_use":
                continue
            handler = handlers.get(block.name)
            tool_input = block.input if isinstance(block.input, dict) else {}
            if handler is None:
                results.append({"type": "tool_result", "tool_use_id": block.id,
                                "content": f"Unknown tool {block.name}", "is_error": True})
                continue
            try:
                rows, tool_links = handler(tool_input)
                links.extend(tool_links)
                results.append({"type": "tool_result", "tool_use_id": block.id,
                                "content": json.dumps(rows, ensure_ascii=False)})
            except Exception as exc:  # a data problem should not end the chat
                log.warning("Chat tool %s failed: %s", block.name, exc)
                results.append({"type": "tool_result", "tool_use_id": block.id,
                                "content": "The data could not be searched right now.", "is_error": True})
        messages.append({"role": "user", "content": results})

    raise RuntimeError("Claude did not finish within the tool rounds")


def _unique_links(links):
    seen, unique = set(), []
    for item in links:
        key = item.get("link")
        if key and key not in seen:
            seen.add(key)
            unique.append(item)
    return unique
