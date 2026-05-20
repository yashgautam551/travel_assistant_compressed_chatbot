"""
Central configuration for the Context Compression AI Agent System.
Supports Groq (free) and OpenAI providers.
"""

import os
from dotenv import load_dotenv

load_dotenv()

# ─── AI Provider ───────────────────────────────────────────────────────────────
AI_PROVIDER = os.getenv("AI_PROVIDER", "groq").lower()

# OpenAI settings
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-4o-mini")

# Groq settings
import os

GROQ_API_KEY = os.getenv("GROQ_API_KEY")
GROQ_MODEL = os.getenv("GROQ_MODEL", "llama3-70b-8192")

# ─── Context Window Settings ───────────────────────────────────────────────────
MAX_CONTEXT_TOKENS = int(os.getenv("MAX_CONTEXT_TOKENS", "6000"))
COMPRESSION_THRESHOLD = int(os.getenv("COMPRESSION_THRESHOLD", "4000"))
EPISODIC_BUFFER_SIZE = int(os.getenv("EPISODIC_BUFFER_SIZE", "8"))
SEMANTIC_TOP_K = int(os.getenv("SEMANTIC_TOP_K", "3"))

# ─── Memory Settings ───────────────────────────────────────────────────────────
MEMORY_PERSIST_PATH = "memory_store.json"

STALE_INVALIDATION_KEYWORDS = [
    "scratch that",
    "forget",
    "actually",
    "instead",
    "cancel",
    "change",
    "never mind",
    "ignore",
    "not anymore",
    "switch to",
    "let's do",
    "let me change",
    "scrap that",
    "drop that",
    "remove that",
    "start over",
    "new plan",
]

# ─── Tool Settings ─────────────────────────────────────────────────────────────
TOOL_TRACE_MAX_TOKENS = 800
TOOL_SUMMARY_TARGET   = 200

# ─── Evaluation ────────────────────────────────────────────────────────────────
EVAL_OUTPUT_PATH = "evaluation_results.json"

# ─── Logging ───────────────────────────────────────────────────────────────────
LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO")
SHOW_COMPRESSION_STATS = True
SHOW_MEMORY_UPDATES = True


# ─── Helper Functions ──────────────────────────────────────────────────────────

def get_active_model() -> str:
    """Return the model name for the active provider."""
    if AI_PROVIDER == "openai":
        return OPENAI_MODEL
    return GROQ_MODEL


def get_active_api_key() -> str:
    """Return the API key for the active provider."""
    if AI_PROVIDER == "openai":
        return OPENAI_API_KEY
    return GROQ_API_KEY


def validate_config() -> tuple:
    """
    Validate that all required config values are present.
    Returns (is_valid, list_of_errors)
    """
    errors = []

    # Read directly from os.environ to avoid scope issues
    provider = os.getenv("AI_PROVIDER", "groq").lower()
    groq_key = os.getenv("GROQ_API_KEY", "")
    openai_key = os.getenv("OPENAI_API_KEY", "")
    max_tokens = int(os.getenv("MAX_CONTEXT_TOKENS", "6000"))
    buffer_size = int(os.getenv("EPISODIC_BUFFER_SIZE", "8"))

    if provider not in ("openai", "groq"):
        errors.append(
            f"AI_PROVIDER must be 'openai' or 'groq', got: '{provider}'"
        )

    if provider == "groq" and not groq_key:
        errors.append(
            "GROQ_API_KEY is missing in .env file"
        )

    if provider == "openai" and not openai_key:
        errors.append(
            "OPENAI_API_KEY is missing in .env file"
        )

    if max_tokens < 1000:
        errors.append(
            f"MAX_CONTEXT_TOKENS too low: {max_tokens}"
        )

    if buffer_size < 2:
        errors.append(
            f"EPISODIC_BUFFER_SIZE too low: {buffer_size}"
        )

    return len(errors) == 0, errors


def print_config_summary():
    """Print a summary of current config."""
    is_valid, errors = validate_config()

    provider    = os.getenv("AI_PROVIDER", "groq").lower()
    groq_key    = os.getenv("GROQ_API_KEY", "")
    openai_key  = os.getenv("OPENAI_API_KEY", "")
    active_key  = groq_key if provider == "groq" else openai_key
    active_model = GROQ_MODEL if provider == "groq" else OPENAI_MODEL

    print("=" * 50)
    print("CONFIGURATION SUMMARY")
    print("=" * 50)
    print(f"Provider:          {provider.upper()}")
    print(f"Model:             {active_model}")
    print(f"API Key:           {'✓ Set' if active_key else '✗ MISSING'}")
    print(f"Max Tokens:        {MAX_CONTEXT_TOKENS}")
    print(f"Compression At:    {COMPRESSION_THRESHOLD}")
    print(f"Buffer Size:       {EPISODIC_BUFFER_SIZE} turns")
    print(f"Semantic Top-K:    {SEMANTIC_TOP_K}")
    print(f"Tool Max Tokens:   {TOOL_TRACE_MAX_TOKENS}")
    print(f"Tool Target:       {TOOL_SUMMARY_TARGET}")
    print(f"Valid Config:      {'✓ YES' if is_valid else '✗ NO'}")
    if errors:
        for err in errors:
            print(f"  ERROR: {err}")
    print("=" * 50)


# ─── Run directly ──────────────────────────────────────────────────────────────
if __name__ == "__main__":
    print_config_summary()