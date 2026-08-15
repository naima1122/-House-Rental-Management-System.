# RentEase — House Rental Management System

A simple house rental management system built with **Flask** and **Tailwind CSS**.

## Features

**User side**
- View the property catalogue with search & type filters
- View full property details
- Send a rental request for a property
- Log in / log out

**Admin side**
- Admin login with a dedicated dashboard
- Add, edit and delete properties
- View user-created rental requests and approve/reject/delete them
- Manage users (create accounts, delete users)

**Property information stored**
- Title, Type, Location, Price, Number of rooms, Description, Image

## Demo accounts

| Role  | Email             | Password  |
|-------|-------------------|-----------|
| Admin | admin@rental.com  | admin123  |
| User  | user@rental.com   | user123   |

## Getting started

```bash
pip install -r requirements.txt
python app.py
```

Then open http://127.0.0.1:5000

Demo data (admin/user accounts + 3 sample properties) is seeded automatically
on first run.

## Project structure

```
app.py               Flask app, routes & auth
storage/             Storage abstraction layer
  __init__.py          chooses local vs supabase backend
  local_store.py       JSON-file storage (default)
  supabase_store.py    Supabase stub for the upcoming migration
  seed.py              seeds demo data
templates/           Jinja templates (base, auth/, user/, admin/)
static/              css, js, uploaded images
```

## Connecting Supabase later

The app talks to a single `db` object, so the frontend is fully decoupled from
the storage backend. To switch to Supabase:

1. `pip install supabase`
2. Create a Supabase project with `users`, `properties` and `requests` tables.
3. Set env vars `SUPABASE_URL`, `SUPABASE_KEY`, and `DATA_SOURCE=supabase`.

An implementation stub ready to fill in lives in `storage/supabase_store.py`.
No views or templates need to change.