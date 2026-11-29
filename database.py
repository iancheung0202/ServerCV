import os
import time
import uuid

import firebase_admin
from firebase_admin import credentials, db
from flask import g, has_request_context


def reference(path):
    if not firebase_admin._apps:
        firebase_admin.initialize_app(
            credentials.Certificate(os.environ["FIREBASE_CRED"]),
            {"databaseURL": os.environ["DATABASE_URL"]},
        )
    return db.reference(path)


def find(node, child, value):
    return reference(node).order_by_child(child).equal_to(value).get() or {}


def get_user(user_id):
    if not user_id:
        return None
    cache = g.setdefault("users", {}) if has_request_context() else {}
    if user_id not in cache:
        cache[user_id] = reference(f"Dashboard Users/{user_id}").get()
    return cache[user_id]


def save_user(user):
    reference(f"Dashboard Users/{user['id']}").update(
        {
            "username": user["username"],
            "global_name": user.get("global_name"),
            "avatar": user.get("avatar") or "",
            "banner": user.get("banner"),
            "banner_color": user.get("banner_color"),
        }
    )


def update_user(user_id, fields):
    reference(f"Dashboard Users/{user_id}").update(fields)
    if has_request_context():
        g.get("users", {}).pop(user_id, None)


def find_user_id(slug):
    if slug.isdigit():
        return slug
    return next(iter(find("Dashboard Users", "vanity_url", slug)), None)


def find_server_id(slug):
    if slug.isdigit():
        return slug
    return next(iter(find("Dashboard Servers", "vanity_url", slug)), None)


def get_server_slug(server_id):
    server = reference(f"Dashboard Servers/{server_id}").get() or {}
    return server.get("vanity_url") or server_id


def update_server(server_id, fields):
    reference(f"Dashboard Servers/{server_id}").update(fields)


def get_notification_config(server_id):
    return reference(f"Request Notification Config/{server_id}").get() or {}


def set_notification_config(server_id, config):
    reference(f"Request Notification Config/{server_id}").update(config)


def get_experience(exp_id):
    return reference(f"Experiences/{exp_id}").get()


def get_user_experiences(user_id):
    return find("Experiences", "user_id", user_id)


def get_server_experiences(server_id):
    return find("Experiences", "server_id", server_id)


def update_experience(exp_id, fields):
    reference(f"Experiences/{exp_id}").update(fields)


def create_experience(fields):
    exp_id = str(uuid.uuid4())
    reference(f"Experiences/{exp_id}").set(fields)
    return exp_id


def delete_experience(exp_id):
    reference(f"Experiences/{exp_id}").delete()


def add_history(exp_id, action, user_id, details=None):
    reference(f"Experiences/{exp_id}/history").push(
        {
            "action": action,
            "user_id": user_id,
            "timestamp": time.time(),
            "details": details or {},
        }
    )
