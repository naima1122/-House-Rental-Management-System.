"""Storage layer.

The rest of the app talks to a single `db` object. Two backends share the same
interface so the frontend never has to change:

- "local"    -> JSON files on disk (storage/data/*.json), zero setup
- "supabase" -> the cloud Supabase project

Which backend is used is decided by `configure_inf()` in this module.
"""
import os
from pathlib import Path

# Try loading .env (already gitignored) if python-dotenv is available.
_here = Path(__file__).resolve().parent.parent
_envfile = _here / ".env"
if _envfile.exists():
    with open(_envfile, "r", encoding="utf-8") as _f:
        for _line in _f:
            _line = _line.strip()
            if _line and not _line.startswith("#") and "=" in _line:
                _k, _v = _line.split("=", 1)
                _v = _v.strip().strip('"').strip("'")
                # Prefer real environment variables over .env values.
                os.environ.setdefault(_k.strip(), _v)

DATA_SOURCE = os.environ.get("DATA_SOURCE", "").lower()


def _backend():
    """Decide which backend to use.

    Explicit DATA_SOURCE=supabase OR the presence of both SUPABASE_URL and
    SUPABASE_KEY switches to Supabase. Otherwise fall back to local files.
    """
    if DATA_SOURCE == "supabase":
        return "supabase"
    if os.environ.get("SUPABASE_URL") and os.environ.get("SUPABASE_KEY"):
        return "supabase"
    return "local"


BACKEND = _backend()


def _build():
    """Instantiate the active backend.

    Only the selected backend's module is imported. The local JSON store
    creates directories on disk when it is constructed, and importing it on a
    read-only serverless filesystem (Vercel) crashed the whole app even when
    DATA_SOURCE=supabase. Choosing Supabase now skips the JSON store entirely.
    """
    if BACKEND == "supabase":
        from storage.supabase_store import SupabaseStore

        return SupabaseStore()

    from storage.local_store import LocalStore

    return LocalStore()


db = _build()

# Tell the rest of the app which backend is active.
USING_SUPABASE = BACKEND == "supabase"
