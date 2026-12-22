import os
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


@dataclass(frozen=True)
class Settings:
    url: str
    model: str
    key: str = field(repr=False)
    reasoning_effort: str
    db: Path
    speech_model: str = "whisper-large-v3"


def load() -> Settings:
    env = os.environ.get
    return Settings(
        url=env("ADDA_LLM_URL", "https://api.groq.com/openai/v1").rstrip("/"),
        model=env("ADDA_LLM_MODEL", "qwen/qwen3.8-27b"),
        key=env("ADDA_LLM_KEY", "").strip(),
        reasoning_effort=env("ADDA_REASONING_EFFORT", "none"),
        db=Path(env("ADDA_DB") or ROOT / "data" / "adda.db"),
        speech_model=env("ADDA_SPEECH_MODEL") or "whisper-large-v3",
    )
