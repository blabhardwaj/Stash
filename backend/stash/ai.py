import base64
import logging
from functools import cache

from pydantic import BaseModel, ConfigDict

from stash.card import Upload
from stash.config import get_settings
from stash.models import EMBED_DIMS

log = logging.getLogger("stash.ai")

GEMINI_MAX_CHARS = 400_000
EMBED_MAX_CHARS = 6_000
TIMEOUT_SECONDS = 60


class Song(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str
    artist: str | None


class Notes(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str
    summary: str
    points: list[str]
    songs: list[Song]


class Unavailable(Exception):
    pass


@cache
def _groq():
    from groq import AsyncGroq

    return AsyncGroq(api_key=get_settings().groq_api_key, timeout=TIMEOUT_SECONDS, max_retries=1)


@cache
def _gemini():
    from google import genai
    from google.genai import types

    return genai.Client(api_key=get_settings().gemini_api_key,
                        http_options=types.HttpOptions(timeout=TIMEOUT_SECONDS * 1000))


async def ask_groq(prompt: str, text: str, image: Upload | None) -> str:
    content = [{"type": "text", "text": f"{prompt}\n\n{text[: get_settings().groq_max_chars]}"}]
    if image:
        data = base64.b64encode(image.body).decode()
        content.append({"type": "image_url", "image_url": {"url": f"data:{image.media_type};base64,{data}"}})
    r = await _groq().chat.completions.create(
        model=get_settings().groq_model,
        messages=[{"role": "user", "content": content}],
        response_format={"type": "json_schema",
                         "json_schema": {"name": "notes", "schema": Notes.model_json_schema(), "strict": True}})
    return r.choices[0].message.content or ""


async def ask_gemini(prompt: str, text: str, image: Upload | None) -> str:
    from google.genai import types

    parts = [f"{prompt}\n\n{text[:GEMINI_MAX_CHARS]}"]
    if image:
        parts.insert(0, types.Part.from_bytes(data=image.body, mime_type=image.media_type))
    r = await _gemini().aio.models.generate_content(
        model=get_settings().gemini_model, contents=parts,
        config=types.GenerateContentConfig(response_mime_type="application/json",
                                           response_json_schema=Notes.model_json_schema()))
    return r.text or ""


def route(text: str) -> list:
    s = get_settings()
    groq = [ask_groq] if s.groq_api_key and s.groq_model else []
    gemini = [ask_gemini] if s.gemini_api_key and s.gemini_model else []
    return gemini + groq if len(text) > s.groq_max_chars else groq + gemini


async def take_notes(text: str, image: Upload | None = None) -> Notes | None:
    prompt, models = get_settings().notes_prompt, route(text)
    if not prompt or not models or not (text.strip() or image):
        return None
    for ask in models:
        try:
            return Notes.model_validate_json(await ask(prompt, text, image))
        except Exception as e:
            log.warning("%s failed: %s", ask.__name__, e)
    raise Unavailable("No model answered")


async def transcribe(audio: Upload) -> str | None:
    s = get_settings()
    if not (s.groq_api_key and s.groq_speech_model):
        return None
    r = await _groq().audio.transcriptions.create(model=s.groq_speech_model, file=(audio.name, audio.body))
    return r.text


async def embed(text: str, task: str) -> list[float] | None:
    s = get_settings()
    if not (s.gemini_api_key and s.gemini_embed_model and text.strip()):
        return None
    from google.genai import types

    try:
        r = await _gemini().aio.models.embed_content(
            model=s.gemini_embed_model, contents=text[:EMBED_MAX_CHARS],
            config=types.EmbedContentConfig(task_type=task, output_dimensionality=EMBED_DIMS))
        return list(r.embeddings[0].values)
    except Exception as e:
        log.warning("embedding failed: %s", e)
        return None
