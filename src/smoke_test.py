"""Ask every provider the same question and list the models each one offers."""
import os

from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()

PROVIDERS = {
    "ollama": ("http://localhost:11434/v1", "unused", "llama3.1:8b"),
    "groq": ("https://api.groq.com/openai/v1", os.getenv("GROQ_API_KEY"), "qwen/qwen3.8-27b"),
    "google": ("https://generativelanguage.googleapis.com/v1beta/openai/",
               os.getenv("GOOGLE_API_KEY"), "gemini-3.5-flash"),
}

QUESTION = "In one sentence: what should a property manager do first about a burst pipe?"

for name, (base_url, key, model) in PROVIDERS.items():
    client = OpenAI(base_url=base_url, api_key=key)
    try:
        models = [m.id for m in client.models.list()][:5]
        r = client.chat.completions.create(
            # Thinking models (e.g. Gemini 3.5) spend part of max_tokens on hidden
            # reasoning, so a small budget can leave no room for the answer.
            model=model, messages=[{"role": "user", "content": QUESTION}], max_tokens=1024,
        )
        choice = r.choices[0]
        text = (choice.message.content or "").strip()
        if not text:
            raise RuntimeError(f"empty reply (finish_reason={choice.finish_reason})")
        print(f"{name:7} OK   {text[:90]}")
        print(f"        models: {models}")
    except Exception as e:
        print(f"{name:7} FAIL {type(e).__name__}: {str(e)[:120]}")

## groq models: ['canopylabs/orpheus-v1-english', 'openai/gpt-oss-safeguard-20b', 'meta-llama/llama-prompt-guard-2-22m', 'allam-2-7b', 'whisper-large-v3-turbo']
## google models: ['models/gemini-2.5-flash-preview-tts', 'models/gemini-2.5-pro-preview-tts', 'models/gemma-4-26b-a4b-it', 'models/gemma-4-31b-it', 'models/gemini-flash-latest']