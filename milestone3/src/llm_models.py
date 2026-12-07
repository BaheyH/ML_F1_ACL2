"""Fixed model IDs for controlled, provider-specific comparisons."""

OPENROUTER_MODEL_IDS = (
    "liquid/lfm-3-1.7b:free",
    "baidu/ernie-5.5-flash-preview:free",
    "nvidia/nemotron-3-ultra-550b-a55b:free",
)

GROQ_MODEL_IDS = (
    "openai/gpt-oss-120b",
    "openai/gpt-oss-20b",
    "qwen/qwen3.8-27b",
)

# The Groq lineup completed a live six-call pilot against a real graph row.
DEFAULT_PROVIDER = "groq"
DEFAULT_MODEL_IDS = GROQ_MODEL_IDS

MODEL_IDS_BY_PROVIDER = {
    "openrouter": OPENROUTER_MODEL_IDS,
    "groq": GROQ_MODEL_IDS,
}


def model_ids_for(provider: str) -> tuple[str, str, str]:
    try:
        return MODEL_IDS_BY_PROVIDER[provider]
    except KeyError as exc:
        raise ValueError(f"Unknown LLM provider: {provider}") from exc
