"""Local JSON-file backed store (default). Drop-in for Supabase later."""
import errno
import hashlib
import json
import uuid
from datetime import datetime, timezone
from pathlib import Path

from werkzeug.security import check_password_hash, generate_password_hash

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "storage" / "data"

USERS_PATH = DATA_DIR / "users.json"
PROPERTIES_PATH = DATA_DIR / "properties.json"
REQUESTS_PATH = DATA_DIR / "requests.json"
SESSIONS_PATH = DATA_DIR / "sessions.json"
UPLOADS_DIR = BASE_DIR / "static" / "uploads"

# IMPORTANT: nothing below runs at import time.
# Serverless platforms (Vercel) mount a read-only filesystem, so creating
# storage/data while this module was being imported crashed the whole app with
# OSError: [Errno 30] Read-only file system - even when DATA_SOURCE=supabase.
# Directories are now created lazily, and only by LocalStore itself.

# errno values that simply mean "this filesystem is not writable".
_READ_ONLY_ERRNOS = {errno.EROFS, errno.EACCES, errno.EPERM}


def _ensure_dir(path):
    """Best-effort mkdir. Returns True on success.

    Read-only / permission errors are swallowed so a read-only filesystem can
    never crash the app; any other OSError is still raised.
    """
    try:
        Path(path).mkdir(parents=True, exist_ok=True)
        return True
    except OSError as exc:
        if exc.errno in _READ_ONLY_ERRNOS:
            return False
        raise


def _read(path, default):
    if not path.exists():
        return default()
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except (json.JSONDecodeError, OSError):
        return default()


def _write(path, data):
    _ensure_dir(path.parent)
    tmp = path.with_suffix(".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
    tmp.replace(path)


def _now():
    return datetime.now(timezone.utc).isoformat()


def _hash(value):
    return hashlib.sha256(value.encode()).hexdigest()


class LocalStore:
    def __init__(self):
        # Every local-disk side effect of this module lives here, so merely
        # importing storage.local_store touches nothing on disk.
        _ensure_dir(DATA_DIR)
        _ensure_dir(UPLOADS_DIR)

    # ------------------------------------------------------------------ users
    def create_user(self, name, email, password, role="user"):
        users = _read(USERS_PATH, list)
        user = {
            "id": uuid.uuid4().int % 10_000_000,
            "name": name,
            "email": email.lower(),
            "password_hash": generate_password_hash(password),
            "role": role,
            "created_at": _now(),
        }
        while any(u["id"] == user["id"] for u in users):
            user["id"] = uuid.uuid4().int % 10_000_000
        users.append(user)
        _write(USERS_PATH, users)
        return self.get_user(user["id"])

    def get_user(self, uid):
        users = _read(USERS_PATH, list)
        return next((u for u in users if u["id"] == uid), None)

    def get_user_by_email(self, email):
        users = _read(USERS_PATH, list)
        return next((u for u in users if u["email"] == email.lower()), None)

    def list_users(self):
        return _read(USERS_PATH, list)

    def delete_user(self, uid):
        users = [u for u in _read(USERS_PATH, list) if u["id"] != uid]
        _write(USERS_PATH, users)

    def authenticate(self, email, password):
        user = self.get_user_by_email(email)
        if user and check_password_hash(user["password_hash"], password):
            return user
        return None

    def login(self, uid):
        sessions = _read(SESSIONS_PATH, list)
        token = uuid.uuid4().hex
        sessions.append({"token": token, "user_id": uid, "created_at": _now()})
        _write(SESSIONS_PATH, sessions)
        return token

    def logout(self, token):
        sessions = [s for s in _read(SESSIONS_PATH, list) if s["token"] != token]
        _write(SESSIONS_PATH, sessions)

    def resolve_session(self, token):
        """Return the user_id for a valid session token, or None."""
        if not token:
            return None
        sessions = _read(SESSIONS_PATH, list)
        for s in sessions:
            if s["token"] == token:
                return s["user_id"]
        return None

    # ------------------------------------------------------------- properties
    def list_properties(self):
        return _read(PROPERTIES_PATH, list)

    def get_property(self, pid):
        props = _read(PROPERTIES_PATH, list)
        return next((p for p in props if p["id"] == pid), None)

    def create_property(self, title, ptype, location, price, rooms, description, image=None):
        props = _read(PROPERTIES_PATH, list)
        prop = {
            "id": max([p["id"] for p in props], default=0) + 1,
            "title": title,
            "type": ptype,
            "location": location,
            "price": float(price),
            "rooms": int(rooms),
            "description": description,
            "image": image,
            "created_at": _now(),
        }
        props.append(prop)
        _write(PROPERTIES_PATH, props)
        return prop

    def update_property(self, pid, **fields):
        props = _read(PROPERTIES_PATH, list)
        for p in props:
            if p["id"] == pid:
                if "title" in fields:
                    p["title"] = fields["title"]
                if "ptype" in fields:
                    p["type"] = fields["ptype"]
                if "location" in fields:
                    p["location"] = fields["location"]
                if "price" in fields:
                    p["price"] = float(fields["price"])
                if "rooms" in fields:
                    p["rooms"] = int(fields["rooms"])
                if "description" in fields:
                    p["description"] = fields["description"]
                if "image" in fields:
                    p["image"] = fields["image"]
                break
        _write(PROPERTIES_PATH, props)

    def delete_property(self, pid):
        props = [p for p in _read(PROPERTIES_PATH, list) if p["id"] != pid]
        _write(PROPERTIES_PATH, props)

    def save_image(self, file_storage):
        raw, ext = file_storage.filename.rsplit(".", 1)
        name = _hash(datetime.utcnow().isoformat() + raw)[:24] + "." + ext.lower()
        _ensure_dir(UPLOADS_DIR)
        file_storage.save(str(UPLOADS_DIR / name))
        return name

    # ------------------------------------------------------------ requests
    def list_requests(self):
        reqs = _read(REQUESTS_PATH, list)
        props = self.list_properties()
        users = self.list_users()
        prop_map = {p["id"]: p for p in props}
        user_map = {u["id"]: u for u in users}
        for r in reqs:
            r["property"] = prop_map.get(r["property_id"])
            r["user"] = user_map.get(r.get("user_id"))
        reqs.sort(key=lambda r: r.get("created_at", ""), reverse=True)
        return reqs

    def create_request(self, property_id, user_id, name, email, phone, message, move_in):
        reqs = _read(REQUESTS_PATH, list)
        req = {
            "id": max([r["id"] for r in reqs], default=0) + 1,
            "property_id": property_id,
            "user_id": user_id,
            "name": name,
            "email": email,
            "phone": phone,
            "message": message,
            "move_in": move_in,
            "status": "pending",
            "created_at": _now(),
        }
        reqs.append(req)
        _write(REQUESTS_PATH, reqs)
        return req

    def get_request(self, rid):
        for r in self.list_requests():
            if r["id"] == rid:
                return r
        return None

    def update_request_status(self, rid, status):
        reqs = _read(REQUESTS_PATH, list)
        for r in reqs:
            if r["id"] == rid:
                r["status"] = status
                break
        _write(REQUESTS_PATH, reqs)

    def delete_request(self, rid):
        reqs = [r for r in _read(REQUESTS_PATH, list) if r["id"] != rid]
        _write(REQUESTS_PATH, reqs)
