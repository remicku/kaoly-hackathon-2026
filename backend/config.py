"""Configuration, read from environment variables only (see .env.example)."""
import os
from datetime import date
from pathlib import Path


def _load_dotenv(path: Path) -> None:
    """Minimal .env loader (no extra dependency); real env vars take precedence."""
    if not path.is_file():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


_load_dotenv(Path(__file__).parent.parent / ".env")

TODAY: date = date.fromisoformat(os.environ.get("DEMO_TODAY") or "2026-12-01")
MODEL: str = os.environ.get("ANTHROPIC_MODEL") or "claude-opus-5-5"
DEMO_EMAIL: str = os.environ.get("DEMO_EMAIL", "")
DEMO_WHATSAPP: str = os.environ.get("DEMO_WHATSAPP", "")
QUOTE_AUTO_SEND_MAX_HT: float = 1500.0
PUBLIC_URL: str = (os.environ.get("PUBLIC_URL") or "").rstrip("/")  # public URL, for the links sent in messages
DATA_DIR: Path = Path(__file__).parent.parent / "data"
