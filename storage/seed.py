"""Seed demo data on first run (works for local and Supabase backends)."""
from storage import db as _active_db


def seed(store=None):
    if store is None:
        store = _active_db

    # Admin account
    if store.get_user_by_email("admin@rental.com") is None:
        store.create_user(
            name="Admin",
            email="admin@rental.com",
            password="admin123",
            role="admin",
        )

    # Demo regular user
    if store.get_user_by_email("user@rental.com") is None:
        store.create_user(
            name="John Doe",
            email="user@rental.com",
            password="user123",
            role="user",
        )

    # Demo properties
    if not store.list_properties():
        demo = [
            {
                "title": "Cozy Downtown Apartment",
                "ptype": "Apartment",
                "location": "Kilimani, Nairobi",
                "price": 450,
                "rooms": 2,
                "description": (
                    "A bright and modern 2-bedroom apartment close to shops, "
                    "cafes and public transport. Fully furnished with a balcony.",
                ),
            },
            {
                "title": "Spacious Family House",
                "ptype": "House",
                "location": "Karen, Nairobi",
                "price": 1200,
                "rooms": 4,
                "description": (
                    "Large family home with a garden, garage and a play area. "
                    "Secure neighborhood with ample parking.",
                ),
            },
            {
                "title": "Modern Studio near Campus",
                "ptype": "Studio",
                "location": "Westlands, Nairobi",
                "price": 280,
                "rooms": 1,
                "description": (
                    "Compact and stylish studio ideal for students and young "
                    "professionals. Utilities included.",
                ),
            },
        ]
        for p in demo:
            store.create_property(**p)


if __name__ == "__main__":
    seed()
    print("Seeded demo data (admin@rental.com / admin123, user@rental.com / user123).")