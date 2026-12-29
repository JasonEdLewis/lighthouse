"""One client for every provider: retries, and tokens, cost and latency logged to SQLite."""
import os
import sqlite3
import time
from pathlib import Path

from dotenv import load_dotenv
from openai import AuthenticationError, BadRequestError, NotFoundError, OpenAI

load_dotenv()

LEDGER = Path(__file__).resolve().parents[1] / "data" / "cost_ledger.db"

# Prices in USD per 1M tokens. Free tiers are 0. Fill in paid prices from each provider's
# pricing page before trusting cost numbers.
PROVIDERS = {
    "ollama": {"base_url": "http://localhost:11434/v1", "key_env": None,
               "model": "llama3.1:8b", "in": 0.0, "out": 0.0},
    "groq": {"base_url": "https://api.groq.com/openai/v1", "key_env": "GROQ_API_KEY",
             "model": "qwen/qwen3.8-27b", "in": 0.0, "out": 0.0},
    "google": {"base_url": "https://generativelanguage.googleapis.com/v1beta/openai/",
               "key_env": "GOOGLE_API_KEY", "model": "gemini-3.5-flash", "in": 0.0, "out": 0.0},
    "anthropic": {"base_url": "https://api.anthropic.com/v1/", "key_env": "ANTHROPIC_API_KEY",
                  "model": "claude-haiku-5-5", "in": 0.0, "out": 0.0},
}

# Errors a retry can't fix: a wrong key, a wrong model name, a malformed request.
PERMANENT_ERRORS = (AuthenticationError, NotFoundError, BadRequestError)


def _ledger() -> sqlite3.Connection:
    """Open the cost ledger database, creating the file and ``llm_calls`` table if needed.

    Returns:
        A connection to ``data/cost_ledger.db``.
    """
    LEDGER.parent.mkdir(exist_ok=True)
    conn = sqlite3.connect(LEDGER)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS llm_calls (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            ts REAL, provider TEXT, model TEXT, purpose TEXT,
            input_tokens INTEGER, output_tokens INTEGER,
            cost_usd REAL, latency_ms REAL, ok INTEGER
        )""")
    return conn


class LLMClient:
    """Chat client for any provider in ``PROVIDERS`` via its OpenAI-compatible endpoint.

    Retries transient failures with exponential backoff, fails fast on permanent ones,
    and logs every call (tokens, cost, latency, success) to the SQLite cost ledger.

    Attributes:
        provider: Key into ``PROVIDERS``, e.g. ``"groq"``.
        cfg: That provider's config (base URL, key env var, default model, prices).
        model: The model name sent with each request.
        max_retries: Total attempts per ``chat`` call.
        client: The underlying ``openai.OpenAI`` client.
    """

    def __init__(self, provider: str = "groq", model: str | None = None, max_retries: int = 3):
        """Create a client for one provider.

        Args:
            provider: Key into ``PROVIDERS``.
            model: Model name; defaults to the provider's configured model.
            max_retries: Total attempts per ``chat`` call, including the first.

        Raises:
            KeyError: If the provider is unknown, or its API key env var is not set.
        """
        cfg = PROVIDERS[provider]
        key = os.environ[cfg["key_env"]] if cfg["key_env"] else "unused"
        self.provider, self.cfg = provider, cfg
        self.model = model or cfg["model"]
        self.max_retries = max_retries
        self.client = OpenAI(base_url=cfg["base_url"], api_key=key)

    def chat(self, messages: list[dict], temperature: float = 0.2,
             max_tokens: int = 512, purpose: str = "") -> dict:
        """Send a chat completion request, retrying transient errors.

        Permanent errors (bad key, unknown model, malformed request) are raised at once.
        Anything else is retried with a 2s, 4s, ... backoff up to ``max_retries`` attempts.
        Every outcome, success or failure, is written to the ledger.

        Args:
            messages: OpenAI-style message dicts (``role`` and ``content``).
            temperature: Sampling temperature.
            max_tokens: Maximum tokens in the reply.
            purpose: Free-text tag stored in the ledger, e.g. ``"triage"``.

        Returns:
            A dict with ``content`` (reply text), ``input_tokens``, ``output_tokens``,
            ``cost`` (USD) and ``latency_ms``.

        Raises:
            openai.AuthenticationError, openai.NotFoundError, openai.BadRequestError:
                On a permanent error, without retrying.
            Exception: The last transient error once all retries are used up.
        """
        last_error = None
        for attempt in range(1, self.max_retries + 1):
            start = time.perf_counter()
            try:
                r = self.client.chat.completions.create(
                    model=self.model, messages=messages,
                    temperature=temperature, max_tokens=max_tokens,
                )
            except PERMANENT_ERRORS:
                self._log(purpose, 0, 0, 0.0, 0.0, ok=False)
                raise                                   # retrying won't help: fail fast
            except Exception as e:                      # rate limits, timeouts, 5xx: worth a retry
                last_error = e
                if attempt < self.max_retries:
                    wait = 2 ** attempt
                    print(f"  {self.provider} attempt {attempt} failed ({type(e).__name__}), retrying in {wait}s")
                    time.sleep(wait)
                continue

            latency = (time.perf_counter() - start) * 1000
            tin = r.usage.prompt_tokens if r.usage else 0
            tout = r.usage.completion_tokens if r.usage else 0
            cost = (tin * self.cfg["in"] + tout * self.cfg["out"]) / 1_000_000
            self._log(purpose, tin, tout, cost, latency, ok=True)
            return {"content": r.choices[0].message.content or "", "input_tokens": tin,
                    "output_tokens": tout, "cost": cost, "latency_ms": round(latency, 1)}

        self._log(purpose, 0, 0, 0.0, 0.0, ok=False)
        raise last_error

    def _log(self, purpose, tin, tout, cost, latency, ok):
        """Record one call in the ``llm_calls`` ledger table.

        Args:
            purpose: The tag passed to ``chat``.
            tin: Input (prompt) tokens.
            tout: Output (completion) tokens.
            cost: Cost in USD.
            latency: Request latency in milliseconds.
            ok: Whether the call succeeded.
        """
        with _ledger() as conn:
            conn.execute(
                "INSERT INTO llm_calls (ts, provider, model, purpose, input_tokens, output_tokens,"
                " cost_usd, latency_ms, ok) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (time.time(), self.provider, self.model, purpose, tin, tout, cost, latency, int(ok)),
            )


if __name__ == "__main__":
    question = [{"role": "user", "content": "Explain a dead-letter queue in two sentences."}]
    for name in ["ollama", "groq", "google"]:
        try:
            llm = LLMClient(name)
            r = llm.chat(question, purpose="smoke")
            print(f"[{name}] {r['input_tokens']}+{r['output_tokens']} tokens, "
                  f"{r['latency_ms']} ms, ${r['cost']:.6f}\n  {r['content'][:200]}")
        except Exception as e:
            print(f"[{name}] FAILED: {e}")