"""All settings come from environment variables (see .env.example).

Nothing secret has a default here: the API key, database password and JWT
secret must be supplied by the environment on the server.
"""
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent          # backend/
SPECS_DIR = BASE_DIR / "specs"                              # committed process files
PRIVATE_DIR = Path(os.getenv("PRIVATE_DIR", BASE_DIR / "private_assets"))  # company templates (not in git)
STORAGE_DIR = Path(os.getenv("STORAGE_DIR", BASE_DIR.parent / "storage"))  # uploads + generated files
FRONTEND_DIST = Path(os.getenv("FRONTEND_DIST", BASE_DIR.parent / "frontend" / "dist"))

DATABASE_URL = os.getenv("DATABASE_URL", f"sqlite:///{BASE_DIR.parent / 'dev.sqlite'}")
JWT_SECRET = os.getenv("JWT_SECRET", "dev-only-secret-change-me")
SESSION_DAYS = int(os.getenv("SESSION_DAYS", "14"))
COOKIE_SECURE = os.getenv("COOKIE_SECURE", "false").lower() == "true"

# Model access goes through OpenRouter (OpenAI-compatible API).
OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY", "")
OPENROUTER_BASE_URL = os.getenv("OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1")
DEFAULT_MODEL = os.getenv("DEFAULT_MODEL", "openai/gpt-4o-mini")

# First admin account, created on first start if no users exist.
ADMIN_EMAIL = os.getenv("ADMIN_EMAIL", "admin@geoapp.in")
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "")
ACCOUNT_DOMAIN = os.getenv("ACCOUNT_DOMAIN", "geoapp.in")

# Role bots run once a day at this hour (server local time, IST on the VPS).
BOT_HOUR = int(os.getenv("BOT_HOUR", "9"))

STORAGE_DIR.mkdir(parents=True, exist_ok=True)
