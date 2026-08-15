"""Supabase-backed store.

Implements the same interface as `LocalStore`. Active when DATA_SOURCE=supabase
(or when SUPABASE_URL + SUPABASE_KEY are set).

Before using: run `supabase/schema.sql` in the Supabase SQL Editor (dashboard)
to create the tables and the public storage bucket.
"""
import os
import uuid

from supabase import create_client

PROJECT_URL = os.environ.get("SUPABASE_URL", "").rstrip("/")
API_KEY = os.environ.get("SUPABASE_KEY", "")
BUCKET = "property-images"


class SupabaseStore:
    def __init__(self):
        self.client = create_client(PROJECT_URL, API_KEY)

    def _t(self, name):
        return self.client.table(name)

    # ------------------------------------------------------------------ users
    def create_user(self, name, email, password, role="user"):
        from werkzeug.security import generate_password_hash

        data = {
            "name": name,
            "email": email.lower(),
            "password_hash": generate_password_hash(password),
            "role": role,
        }
        resp = self._t("users").insert(data).execute()
        return resp.data[0]

    def get_user(self, uid):
        resp = self._t("users").select("*").eq("id", uid).execute()
        return resp.data[0] if resp.data else None

    def get_user_by_email(self, email):
        resp = self._t("users").select("*").eq("email", email.lower()).execute()
        return resp.data[0] if resp.data else None

    def list_users(self):
        resp = self._t("users").select("*").order("created_at").execute()
        return resp.data

    def delete_user(self, uid):
        self._t("users").delete().eq("id", uid).execute()

    def authenticate(self, email, password):
        from werkzeug.security import check_password_hash

        user = self.get_user_by_email(email)
        if user and check_password_hash(user["password_hash"], password):
            return user
        return None

    def login(self, uid):
        token = uuid.uuid4().hex
        self._t("sessions").insert(
            {"token": token, "user_id": uid}
        ).execute()
        return token

    def logout(self, token):
        self._t("sessions").delete().eq("token", token).execute()

    def resolve_session(self, token):
        if not token:
            return None
        resp = self._t("sessions").select("user_id").eq("token", token).execute()
        return resp.data[0]["user_id"] if resp.data else None

    # ------------------------------------------------------------- properties
    def list_properties(self):
        resp = self._t("properties").select("*").order("created_at", desc=True).execute()
        return resp.data

    def get_property(self, pid):
        resp = self._t("properties").select("*").eq("id", pid).execute()
        return resp.data[0] if resp.data else None

    def create_property(self, title, ptype, location, price, rooms, description, image=None):
        data = {
            "title": title,
            "type": ptype,
            "location": location,
            "price": float(price),
            "rooms": int(rooms),
            "description": description,
            "image": image,
        }
        resp = self._t("properties").insert(data).execute()
        return resp.data[0]

    def update_property(self, pid, **fields):
        data = {
            "title": fields.get("title"),
            "location": fields.get("location"),
        }
        if "ptype" in fields:
            data["type"] = fields["ptype"]
        if "price" in fields:
            data["price"] = float(fields["price"])
        if "rooms" in fields:
            data["rooms"] = int(fields["rooms"])
        if "description" in fields:
            data["description"] = fields["description"]
        if "image" in fields:
            data["image"] = fields["image"]
        self._t("properties").update(data).eq("id", pid).execute()

    def delete_property(self, pid):
        self._t("properties").delete().eq("id", pid).execute()

    def save_image(self, file_storage):
        """Upload image to the 'property-images' bucket; returns the object name."""
        import hashlib

        raw = file_storage.filename.rsplit(".", 1)
        ext = raw[1].lower() if len(raw) > 1 else "png"
        name = (
            hashlib.sha256(f"{file_storage.filename}{uuid.uuid4().hex}".encode())
            .hexdigest()[:24]
            + "."
            + ext
        )
        self.client.storage.from_(BUCKET).upload(
            name, file_storage.stream.read(), {"content-type": file_storage.mimetype}
        )
        return name

    def image_url(self, name):
        if not name:
            return None
        return f"{PROJECT_URL}/storage/v1/object/public/{BUCKET}/{name}"

    # ------------------------------------------------------------ requests
    def list_requests(self):
        resp = (
            self._t("requests")
            .select("*, property:properties(*), user:users(*)")
            .order("created_at", desc=True)
            .execute()
        )
        return resp.data

    def create_request(self, property_id, user_id, name, email, phone, message, move_in):
        data = {
            "property_id": property_id,
            "user_id": user_id,
            "name": name,
            "email": email,
            "phone": phone,
            "message": message,
            "move_in": move_in,
        }
        resp = self._t("requests").insert(data).execute()
        return resp.data[0]

    def get_request(self, rid):
        for r in self.list_requests():
            if r["id"] == rid:
                return r
        return None

    def update_request_status(self, rid, status):
        self._t("requests").update({"status": status}).eq("id", rid).execute()

    def delete_request(self, rid):
        self._t("requests").delete().eq("id", rid).execute()