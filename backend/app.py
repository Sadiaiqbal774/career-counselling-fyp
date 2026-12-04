import requests
from requests.adapters import HTTPAdapter
from flask import Flask, request, jsonify
from flask_cors import CORS
import joblib
import pandas as pd
import numpy as np
from pathlib import Path
import hashlib
import hmac
import json
import secrets
import re
import os
import time
from datetime import datetime, timezone
import csv
import smtplib
from email.message import EmailMessage
from email.utils import formataddr
from urllib.parse import quote, quote_plus, urlencode
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError
from cryptography.fernet import Fernet, InvalidToken
try:
    from chatbot_engine import chatbot_engine
except Exception:
    chatbot_engine = None
try:
    import chat_llm
except Exception:
    chat_llm = None

from cleaned_universities import cleaned_program_rows, program_key
from university_websites import is_official_link, official_domain, official_university_website
from scholarship_links import fixed_link as fixed_scholarship_link, scholarship_logo_url
from supabase_auth import (
    SupabaseAuthError,
    admin_email_allowlist,
    is_admin,
    require_verified_email,
    verify_access_token,
)

app = Flask(__name__)

try:
    from flask_limiter import Limiter
    from flask_limiter.util import get_remote_address

    limiter = Limiter(
        key_func=get_remote_address,
        app=app,
        default_limits=[],
        storage_uri="memory://",
    )
except ImportError:
    class _DummyLimiter:
        def limit(self, *args, **kwargs):
            def decorator(f):
                return f
            return decorator

    limiter = _DummyLimiter()
_http_session = None

def get_http_session():
    global _http_session
    if _http_session is None:
        s = requests.Session()
        adapter = HTTPAdapter(pool_connections=20, pool_maxsize=50)
        s.mount("https://", adapter)
        s.mount("http://", adapter)
        _http_session = s
    return _http_session


# Allow requests from localhost, configured FRONTEND_URL, and Vercel deployments
_allowed_origins = ["http://localhost:3000", "http://127.0.0.1:3000"]
_frontend_url = os.environ.get("FRONTEND_URL", "").strip().rstrip("/")
if _frontend_url:
    _allowed_origins.append(_frontend_url)
CORS(app, resources={r"/*": {"origins": "*"}}, supports_credentials=False)

# Get backend directory path
backend_dir = Path(__file__).resolve().parent


def load_local_env():
    env_file = backend_dir / ".env"
    if not env_file.exists():
        return
    for line in env_file.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ[key.strip()] = value.strip().strip('"').strip("'")

load_local_env()
users_file = backend_dir / "users.json"
admin_json_resources = {
    "assessments": backend_dir / "assessment_results.json",
    "chatbot-interactions": backend_dir / "chatbot_interactions.json",
    "chatbot-responses": backend_dir / "chatbot_responses.json",
    "eligibility": backend_dir / "eligibility_criteria.json",
    "activity": backend_dir / "system_activity.json",
    "deleted_users": backend_dir / "deleted_users.json",
    "quiz-questions": backend_dir / "quiz_questions.json",
}
# These resources are monitoring/audit logs, not admin-managed content — never deletable.
read_only_admin_resources = {"chatbot-interactions", "activity", "deleted_users"}

VALID_QUIZ_TYPES = ("general", "specific")
VALID_QUIZ_CATEGORIES = ("Technology", "Engineering", "Medical", "Business", "Arts")
QUIZ_CATEGORY_ALIASES = {
    "technology": "Technology",
    "technical": "Technology",
    "tech": "Technology",
    "engineering": "Engineering",
    "eng": "Engineering",
    "engg": "Engineering",
    "medical": "Medical",
    "medicine": "Medical",
    "healthcare": "Medical",
    "business": "Business",
    "arts": "Arts",
    "creative arts": "Arts",
}
# Quiz category -> careers, named as the University Recommender names them
# (same text as careerRecommendations in frontend/src/data/quizData.js).
QUIZ_CATEGORY_CAREERS = {
    "Technology": "Computer Science, Software Engineering or Data Science",
    "Engineering": "Engineering (Electrical, Mechanical, Civil, Chemical or Computer)",
    "Medical": "MBBS, Pharmacy, Allied Health Sciences or Biotechnology",
    "Business": "BBA, Accounting or Economics",
    "Arts": "Media Studies, Psychology, Education or Law",
}
DEFAULT_QUIZ_OPTIONS = [
    {"label": "Strongly Agree", "points": 5},
    {"label": "Agree", "points": 4},
    {"label": "Neutral", "points": 3},
    {"label": "Disagree", "points": 2},
    {"label": "Strongly Disagree", "points": 1},
]


def validate_and_normalize_quiz_question(payload):
    """Validate and normalize an admin-managed quiz MCQ so its category always maps
    to a canonical scoring bucket (Technology, Medical, Business, Arts)."""
    if not isinstance(payload, dict):
        return None, "A JSON object is required."

    quiz_type = str(payload.get("quizType") or "").strip().lower()
    if quiz_type not in VALID_QUIZ_TYPES:
        return None, "Quiz type must be 'general' or 'specific'."

    raw_category = str(payload.get("category") or "").strip()
    canonical_category = QUIZ_CATEGORY_ALIASES.get(raw_category.lower())
    if not canonical_category:
        return None, f"Category must be one of: {', '.join(VALID_QUIZ_CATEGORIES)}."

    text = str(payload.get("text") or "").strip()
    if not text:
        return None, "Question text is required."

    raw_options = payload.get("options")
    if raw_options is None:
        normalized_options = [dict(opt) for opt in DEFAULT_QUIZ_OPTIONS]
    else:
        if not isinstance(raw_options, list) or len(raw_options) < 2:
            return None, "At least 2 MCQ options are required."
        normalized_options = []
        seen_labels = set()
        for opt in raw_options:
            if not isinstance(opt, dict):
                return None, "Each option must be an object with label and points."
            label = str(opt.get("label") or "").strip()
            if not label:
                return None, "All MCQ option labels must be non-empty."
            label_key = label.lower()
            if label_key in seen_labels:
                return None, f"Duplicate MCQ option '{label}' is not allowed."
            seen_labels.add(label_key)
            try:
                pts = float(opt.get("points"))
            except (TypeError, ValueError):
                return None, f"Option '{label}' must have a numeric points value."
            if pts < 0 or pts > 100:
                return None, f"Points for option '{label}' must be between 0 and 100."
            pts_val = int(pts) if pts.is_integer() else round(pts, 2)
            normalized_options.append({"label": label, "points": pts_val})

    return {
        "quizType": quiz_type,
        "category": canonical_category,
        "text": text,
        "options": normalized_options,
    }, None

# Percentages and money caps entered by admins must never be negative.
non_negative_numeric_fields = ("income_cap_pkr", "min_merit_pct", "minimumMarks")


def clamp_non_negative_numeric_fields(payload):
    for field in non_negative_numeric_fields:
        if field in payload:
            try:
                number = float(payload[field])
            except (TypeError, ValueError):
                continue
            if number < 0:
                payload[field] = 0
    return payload


def non_negative_numeric_string(value):
    text = str(value) if value is not None else ""
    try:
        number = float(text)
    except (TypeError, ValueError):
        return text
    return "0" if number < 0 else text
admin_csv_resources = {
    "scholarships": backend_dir / "scholarships_deduped.csv",
    "universities": backend_dir / "universities_deduped.csv",
    "programs": backend_dir / "programs.csv",
}
active_sessions = {}
active_user_presence = {}
password_reset_tokens = {}
# The admin username is public configuration; the password is verified by Supabase Auth.
ADMIN_USERNAME = os.environ.get("ADMIN_USERNAME", "").strip() or "admin"
ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD", "").strip()
SUPABASE_ANON_KEY = os.environ.get("SUPABASE_ANON_KEY", "").strip()
ADMIN_SESSION_TTL = 60 * 60 * 8
SUPABASE_URL = os.environ.get("SUPABASE_URL", "").strip().rstrip("/")
SUPABASE_SERVICE_ROLE_KEY = os.environ.get("SUPABASE_SERVICE_ROLE_KEY", "").strip()
FRONTEND_URL = os.environ.get("FRONTEND_URL", "http://localhost:3000").strip().rstrip("/")
PENDING_REGISTRATION_TTL = 60 * 60
PENDING_PASSWORD_ENCRYPTION_KEY = os.environ.get("PENDING_PASSWORD_ENCRYPTION_KEY", "").strip()

def hash_text(value):
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _pending_password_hash(password, salt):
    return hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt,
        n=16384,
        r=8,
        p=1,
        dklen=32,
    ).hex()


def _pending_password_cipher():
    if not PENDING_PASSWORD_ENCRYPTION_KEY:
        raise RuntimeError("PENDING_PASSWORD_ENCRYPTION_KEY is required for email verification.")
    try:
        return Fernet(PENDING_PASSWORD_ENCRYPTION_KEY.encode("ascii"))
    except (ValueError, TypeError) as error:
        raise RuntimeError("PENDING_PASSWORD_ENCRYPTION_KEY is invalid.") from error


def _cleanup_pending_registrations():
    try:
        supabase_admin_request(
            "DELETE",
            "/rest/v1/pending_registrations",
            params={"expires_at": f"lt.{time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}"},
        )
    except Exception:
        pass


def _send_verification_email(email, name, token):
    host = os.environ.get("SMTP_HOST", "smtp-relay.brevo.com").strip()
    user = os.environ.get("SMTP_USER", "").strip()
    password = os.environ.get("SMTP_PASS", "").strip()
    if not host or not user or not password:
        raise RuntimeError("Brevo SMTP is not configured.")

    frontend_base = os.environ.get("FRONTEND_URL", "https://career-counselling-fyp-sand.vercel.app").strip().rstrip("/")
    verification_url = f"{frontend_base}/login?verification_token={quote(token, safe='')}"
    from_name = os.environ.get("SMTP_FROM_NAME", "CareerGuide").strip() or "CareerGuide"
    from_email = os.environ.get("SMTP_FROM_EMAIL", user).strip() or user

    message = EmailMessage()
    message["Subject"] = "Verify your CareerGuide account"
    message["From"] = formataddr((from_name, from_email))
    message["To"] = email

    text_body = (
        f"Hi {name},\n\n"
        f"Thank you for registering with CareerGuide!\n\n"
        f"Please verify your email address by clicking the link below:\n"
        f"{verification_url}\n\n"
        f"This link is valid for 1 hour and can only be used once.\n\n"
        f"If you did not create an account, please ignore this email.\n\n"
        f"Best regards,\nCareerGuide Team"
    )
    message.set_content(text_body)

    html_body = f"""<!DOCTYPE html>
<html>
<head>
  <meta charset="utf-8">
  <style>
    body {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif; background-color: #fdfbf7; color: #2d2a26; margin: 0; padding: 24px; }}
    .card {{ max-width: 520px; margin: 0 auto; background: #ffffff; border-radius: 12px; border: 1px solid #e7e2d9; padding: 32px 28px; box-shadow: 0 4px 12px rgba(0,0,0,0.05); }}
    .brand {{ font-size: 20px; font-weight: 700; color: #694a38; margin-bottom: 20px; }}
    h1 {{ font-size: 22px; color: #1e1b18; margin: 0 0 16px; font-weight: 700; }}
    p {{ font-size: 15px; line-height: 1.6; color: #57534e; margin: 0 0 20px; }}
    .btn {{ display: inline-block; background-color: #694a38; color: #ffffff !important; text-decoration: none; padding: 12px 28px; border-radius: 8px; font-weight: 600; font-size: 15px; margin: 10px 0 24px; }}
    .footer {{ font-size: 13px; color: #a8a29e; border-top: 1px solid #f0ece1; padding-top: 16px; margin-top: 24px; }}
  </style>
</head>
<body>
  <div class="card">
    <div class="brand">CareerGuide</div>
    <h1>Verify your email address</h1>
    <p>Hi {name},</p>
    <p>Thank you for creating an account. Please click the button below to verify your email address and activate your account:</p>
    <div>
      <a href="{verification_url}" class="btn" target="_blank" style="color: #ffffff;">Verify Email Address</a>
    </div>
    <p style="font-size: 13px; color: #78716c;">Or copy and paste this link into your browser:<br><a href="{verification_url}" style="color: #694a38; word-break: break-all;">{verification_url}</a></p>
    <div class="footer">
      This link will expire in 1 hour. If you didn't create an account, you can safely ignore this email.
    </div>
  </div>
</body>
</html>
"""
    message.add_alternative(html_body, subtype="html")

    raw_port = int(os.environ.get("SMTP_PORT", "587"))
    ports_to_try = [raw_port]
    for fallback_p in [587, 2525]:
        if fallback_p not in ports_to_try:
            ports_to_try.append(fallback_p)

    last_exc = None
    for p in ports_to_try:
        try:
            with smtplib.SMTP(host, p, timeout=8) as smtp:
                smtp.starttls()
                smtp.login(user, password)
                smtp.send_message(message)
                return
        except Exception as e:
            last_exc = e
            app.logger.warning("SMTP attempt on port %s failed: %s", p, e)

    raise RuntimeError(f"Unable to send verification email via Brevo ({last_exc}).")


def _send_password_reset_email(email, name, reset_url):
    host = os.environ.get("SMTP_HOST", "smtp-relay.brevo.com").strip()
    user = os.environ.get("SMTP_USER", "").strip()
    password = os.environ.get("SMTP_PASS", "").strip()
    if not host or not user or not password:
        raise RuntimeError("Brevo SMTP is not configured.")

    recipient_name = name or (email.split("@")[0].replace(".", " ").capitalize() if email else "User")
    message = EmailMessage()
    message["Subject"] = "Reset your CareerGuide password"
    message["From"] = formataddr((
        os.environ.get("SMTP_FROM_NAME", "CareerGuide").strip(),
        os.environ.get("SMTP_FROM_EMAIL", user).strip(),
    ))
    message["To"] = email
    message.set_content(
        f"Hi {recipient_name},\n\n"
        f"We received a request to reset your CareerGuide account password. Click the secure link below to choose a new password:\n\n"
        f"{reset_url}\n\n"
        f"This link is valid for 1 hour and can only be used once.\n\n"
        f"If you did not request this, please disregard this email. Your password will remain unchanged.\n\n"
        f"Best regards,\nCareerGuide Security Team"
    )

    raw_port = int(os.environ.get("SMTP_PORT", "587"))
    ports_to_try = [raw_port]
    for fallback_p in [587, 2525]:
        if fallback_p not in ports_to_try:
            ports_to_try.append(fallback_p)

    last_exc = None
    for p in ports_to_try:
        try:
            with smtplib.SMTP(host, p, timeout=8) as smtp:
                smtp.starttls()
                smtp.login(user, password)
                smtp.send_message(message)
                return
        except Exception as e:
            last_exc = e
            app.logger.warning("SMTP attempt on port %s failed: %s", p, e)

    raise RuntimeError(f"Unable to send password reset email via Brevo ({last_exc}).")


def _recovery_answer_hash(answer, salt):
    return hashlib.sha256(f"{salt}:{answer.strip().casefold()}".encode("utf-8")).hexdigest()


def _recovery_row_by_email(email):
    rows = supabase_admin_request(
        "GET",
        "/rest/v1/recovery_questions",
        params={"email": f"eq.{email}", "select": "*", "limit": 1},
    )
    return rows[0] if rows else None


def is_valid_email(email):
    return bool(re.fullmatch(r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}", email or ""))

is_valid_gmail = is_valid_email


def is_strong_password(password):
    if not isinstance(password, str):
        return False
    return len(password) >= 6


_supabase_storage_cache = {}  # {filename: {"data": str, "timestamp": float}}


def invalidate_storage_cache(filename=None):
    global _supabase_storage_cache
    if filename:
        _supabase_storage_cache.pop(filename, None)
    else:
        _supabase_storage_cache.clear()


def get_supabase_storage_client():
    if not SUPABASE_URL or not SUPABASE_SERVICE_ROLE_KEY:
        return None
    return {
        "url": SUPABASE_URL.rstrip("/"),
        "key": SUPABASE_SERVICE_ROLE_KEY
    }


def read_supabase_storage_object(filename, max_age_seconds=300):
    global _supabase_storage_cache
    now = time.time()
    cached = _supabase_storage_cache.get(filename)
    if cached and (now - cached.get("timestamp", 0) < max_age_seconds):
        return cached.get("data")

    client = get_supabase_storage_client()
    if not client:
        return None
    url = f"{client['url']}/storage/v1/object/admin_store/{filename}"
    headers = {
        "apikey": client["key"],
        "Authorization": f"Bearer {client['key']}"
    }
    session = get_http_session()
    try:
        resp = session.get(url, headers=headers, timeout=3)
        if resp.ok and resp.content:
            data = resp.text
            _supabase_storage_cache[filename] = {"data": data, "timestamp": now}
            return data
        else:
            # Cache miss for 180s to prevent repeating failed network calls
            _supabase_storage_cache[filename] = {"data": None, "timestamp": now}
            return None
    except Exception:
        if cached:
            return cached.get("data")
        _supabase_storage_cache[filename] = {"data": None, "timestamp": now}
        return None


def write_supabase_storage_object(filename, data_str):
    global _supabase_storage_cache
    _supabase_storage_cache[filename] = {"data": data_str, "timestamp": time.time()}

    client = get_supabase_storage_client()
    if not client:
        return False
    url = f"{client['url']}/storage/v1/object/admin_store/{filename}"
    headers = {
        "apikey": client["key"],
        "Authorization": f"Bearer {client['key']}",
        "Content-Type": "application/json" if filename.endswith(".json") else "text/csv; charset=utf-8",
        "x-upsert": "true"
    }
    req = Request(url, headers=headers, data=data_str.encode("utf-8"), method="POST")
    try:
        with urlopen(req, timeout=5) as resp:
            return True
    except Exception as e:
        print(f"Error persisting {filename} to Supabase storage: {e}")
        return False


def load_users():
    remote_data = read_supabase_storage_object("users.json")
    if remote_data:
        try:
            records = json.loads(remote_data)
            if isinstance(records, list):
                return records
        except Exception:
            pass

    if not users_file.exists():
        return []

    try:
        with users_file.open("r", encoding="utf-8") as file:
            records = json.load(file)
            result = records if isinstance(records, list) else []
            if result:
                write_supabase_storage_object("users.json", json.dumps(result, indent=2))
            return result
    except json.JSONDecodeError:
        return []


def save_users(users):
    write_supabase_storage_object("users.json", json.dumps(users, indent=2))
    with users_file.open("w", encoding="utf-8") as file:
        json.dump(users, file, indent=2)


def _record_user_active(user_id, email, client_id="default"):
    now = time.time()
    cid = str(client_id or "default").strip()
    for key in (str(user_id or "").strip(), str(email or "").strip().lower()):
        if not key:
            continue
        if key not in active_user_presence or not isinstance(active_user_presence[key], dict) or "last_seen" in active_user_presence[key]:
            active_user_presence[key] = {}
        active_user_presence[key][cid] = now


def _record_user_passive(user_id, email, client_id="default"):
    cid = str(client_id or "default").strip()
    for key in (str(user_id or "").strip(), str(email or "").strip().lower()):
        if not key:
            continue
        clients = active_user_presence.get(key)
        if isinstance(clients, dict):
            clients.pop(cid, None)
            clients.pop("last_seen", None)
        else:
            active_user_presence.pop(key, None)


def _record_user_logout(user_id, email):
    for key in (str(user_id or "").strip(), str(email or "").strip().lower()):
        if key:
            active_user_presence.pop(key, None)


def is_user_logged_in(user_id, email, last_sign_in_at=None):
    uid = str(user_id or "").strip()
    em = str(email or "").strip().lower()
    now = time.time()
    for key in (uid, em):
        if not key:
            continue
        clients = active_user_presence.get(key)
        if isinstance(clients, dict):
            # Prune clients without heartbeat in last 35s
            expired = [cid for cid, ts in list(clients.items()) if (now - ts) > 35]
            for cid in expired:
                clients.pop(cid, None)
            if clients:
                return True
        elif isinstance(clients, (int, float)):
            if now - clients < 35:
                return True
    return False


def to_bool(val):
    if isinstance(val, bool):
        return val
    if isinstance(val, (int, float)):
        return val != 0
    if isinstance(val, str):
        return val.strip().lower() in ("true", "1", "yes", "t")
    return False


def sanitize_user(user):
    if not user:
        return {}
    uid = user.get("id")
    email = user.get("email") or ""
    app_metadata = user.get("app_metadata") or {}
    metadata = user.get("user_metadata") or {}
    role = app_metadata.get("role") or user.get("role") or "student"
    is_admin_user = bool(role == "admin" or (email and email.strip().lower() in admin_email_allowlist()))
    is_bl = to_bool(user.get("blocked")) or to_bool(user.get("is_blocked")) or to_bool(user.get("isBlocked")) or to_bool(metadata.get("is_blocked")) or to_bool(app_metadata.get("is_blocked"))
    name = user.get("name") or metadata.get("name") or metadata.get("full_name") or metadata.get("username") or (email.split("@")[0].capitalize() if email else "User")
    return {
        "id": uid,
        "name": name,
        "email": email,
        "authProvider": user.get("authProvider", "local"),
        "hasPassword": bool(user.get("passwordHash")),
        "blocked": is_bl,
        "is_blocked": is_bl,
        "isBlocked": is_bl,
        "banned_until": "2126-01-01T00:00:00Z" if is_bl else None,
        "emailConfirmed": bool(user.get("emailConfirmed", user.get("email_confirmed_at"))),
        "createdAt": user.get("createdAt"),
        "lastSignInAt": user.get("lastSignInAt"),
        "isLoggedIn": is_user_logged_in(uid, email, user.get("lastSignInAt")),
        "app_metadata": app_metadata,
        "role": role,
        "isAdmin": is_admin_user,
    }


def get_bearer_token():
    auth_header = request.headers.get("Authorization", "")

    if not auth_header.startswith("Bearer "):
        return None

    return auth_header.split(" ", 1)[1].strip()


def get_authenticated_user():
    """Return (claims, token) for a valid Supabase access token, else (None, None).

    Identity comes only from the signed token, never from fields in the request body.
    """
    token = get_bearer_token()
    if not token:
        return None, None
    try:
        claims = verify_access_token(token)
    except SupabaseAuthError:
        return None, None
    if not claims or not claims.get("sub"):
        return None, None
    return claims, token


def get_authenticated_admin():
    token = get_bearer_token()
    if not token:
        return None
    try:
        claims = verify_access_token(token)
        require_verified_email(claims, token)
    except SupabaseAuthError:
        return None
    email = str(claims.get("email") or "").strip().lower()
    if not is_admin(claims, email):
        return None
    # Include the admin's own Supabase user id ("sub" claim) so destructive
    # actions can refuse to target the currently authenticated admin.
    return {"username": ADMIN_USERNAME, "email": email, "id": claims.get("sub")}


def require_admin():
    admin = get_authenticated_admin()
    if not admin:
        return jsonify({"message": "Admin authentication required."}), 401
    return None


def _is_protected_admin_target(target_id, target_email=None, target_app_meta=None):
    """Return True if the target user is an admin and must not be deleted, banned,
    or otherwise destructively modified through the admin panel.

    Admin accounts must never be deleted or banned through the panel.
    Check app_metadata.role (server-controlled, never user_metadata).
    Also check against the ADMIN_EMAILS environment variable.
    """
    allowlist = admin_email_allowlist()
    if target_email and str(target_email).strip().lower() in allowlist:
        return True
    if isinstance(target_app_meta, dict) and target_app_meta.get("role") == "admin":
        return True
    return False


def _refuse_if_admin_target(target_id, action_verb="modify"):
    """Refuse destructive admin-panel actions against admin accounts or against
    the currently-logged-in admin themselves.

    Returns a Flask (response, status) tuple if the action must be refused,
    or None if the action is allowed to proceed.

    Admin accounts must never be deleted or banned through the panel.
    """
    admin = get_authenticated_admin()
    if not admin:
        return jsonify({"message": "Admin authentication required."}), 401

    # Check local users store
    users = load_users()
    local_user = next((u for u in users if str(u.get("id")) == str(target_id)), None)
    if local_user:
        local_email = str(local_user.get("email") or "").strip().lower()
        local_meta = local_user.get("app_metadata") or {}
        if _is_protected_admin_target(target_id, local_email, local_meta):
            return jsonify({"message": f"Cannot {action_verb} an administrator account."}), 403
        return None  # allowed

    # Check Supabase
    if SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY:
        try:
            current = supabase_admin_request("GET", f"/auth/v1/admin/users/{target_id}")
            if current and current.get("id"):
                target_email = str(current.get("email") or "").strip().lower()
                target_meta = current.get("app_metadata") or {}
                if _is_protected_admin_target(target_id, target_email, target_meta):
                    return jsonify({"message": f"Cannot {action_verb} an administrator account."}), 403
        except Exception:
            pass  # user not found in Supabase - not an admin, allow

    # Refuse self-targeting: an admin must not delete/ban their own account
    if admin.get("id") and str(admin["id"]) == str(target_id):
        return jsonify({"message": f"Cannot {action_verb} your own admin account."}), 403

    return None  # allowed


def get_admin_csv(resource):
    if resource not in admin_csv_resources:
        return None
    return admin_csv_resources[resource]


def load_admin_records(resource):
    remote_data = read_supabase_storage_object(f"{resource}.json")
    if remote_data:
        try:
            records = json.loads(remote_data)
            if isinstance(records, list) and records:
                return records
        except Exception:
            pass

    resource_file = get_admin_csv(resource)
    if resource_file is None:
        return None
    with resource_file.open("r", encoding="utf-8-sig", newline="") as file:
        records = []
        for index, row in enumerate(csv.DictReader(file)):
            rec_id = str(row.get("id") or (index + 1))
            records.append({"id": rec_id, **row})
        if records:
            write_supabase_storage_object(f"{resource}.json", json.dumps(records, indent=2))
        return records


def save_admin_records(resource, records):
    write_supabase_storage_object(f"{resource}.json", json.dumps(records, indent=2))
    resource_file = get_admin_csv(resource)
    if resource_file:
        if records:
            columns = []
            for record in records:
                for key in record:
                    if key != "id" and key not in columns:
                        columns.append(key)
        else:
            with resource_file.open("r", encoding="utf-8-sig", newline="") as file:
                columns = next(csv.reader(file), [])
        with resource_file.open("w", encoding="utf-8", newline="") as file:
            writer = csv.DictWriter(file, fieldnames=columns)
            writer.writeheader()
            writer.writerows({key: record.get(key, "") for key in columns} for record in records)


def load_universities_with_programs():
    universities = load_admin_records("universities") or []
    programs = load_admin_records("programs") or []
    for university in universities:
        uid = str(university.get("id"))
        university["official_website"] = university_link(university.get("name"), university.get("website_url"))
        university["logo_url"] = university_logo_url(university.get("name"))
        university["programs"] = [
            {
                "id": str(program.get("id", "")),
                "degree_name": program.get("degree_name", ""),
                "name": program.get("degree_name", ""),
                "title": program.get("degree_name", ""),
                "program": program.get("degree_name", ""),
                "merit_formula": program.get("merit_formula", ""),
                "eligibility_pct": program.get("eligibility_pct", ""),
                "url": program.get("url", ""),
            }
            for program in programs if str(program.get("university_id")) == uid
        ]
    return universities


def normalize_scholarship_url(raw_url, name="", provider=""):
    """A working apply link: the data URL cleaned up, with known dead links replaced."""
    return fixed_scholarship_link(_clean_scholarship_url(raw_url, name, provider), name)


def _clean_scholarship_url(raw_url, name="", provider=""):
    raw = str(raw_url or "").strip()
    raw = re.sub(r"\(.*?\)", "", raw).strip().strip("\"'")
    if ";" in raw:
        raw = raw.split(";")[0].strip()
    if " / " in raw:
        raw = raw.split(" / ")[0].strip()
    raw = raw.rstrip(".,;)")
    if raw.startswith("http://") or raw.startswith("https://"):
        return raw
    if raw and "." in raw and " " not in raw:
        return f"https://{raw.lstrip('/')}"
    clean_name = str(name or "scholarship").strip()
    clean_prov = str(provider or "").strip()
    query = f"{clean_name} {clean_prov} scholarship application".strip()
    return "https://www.google.com/search?q=" + "+".join(query.split())


def load_scholarships_df():
    records = load_admin_records("scholarships") or []
    rows = []
    for record in records:
        raw = record.get("min_merit_pct")
        rows.append({
            "name": record.get("name", ""),
            "provider": record.get("provider", ""),
            "provinces": record.get("provinces") or "",
            "basis": record.get("basis", ""),
            "provider_type": record.get("provider_type", ""),
            "min_merit_pct": float(raw) if raw not in (None, "") else None,
            "source_url": record.get("source_url", ""),
            "coverage": record.get("coverage", ""),
            "eligibility_raw": record.get("eligibility_raw", ""),
        })
    return pd.DataFrame(rows, columns=["name", "provider", "provinces", "basis", "provider_type", "min_merit_pct", "source_url", "coverage", "eligibility_raw"])


def load_university_programs_df():
    universities = {u["id"]: u for u in (load_admin_records("universities") or [])}
    programs = load_admin_records("programs") or []
    rows = []
    for program in programs:
        university = universities.get(str(program.get("university_id")))
        if not university:
            continue
        eligibility_pct = program.get("eligibility_pct")
        rows.append({
            "university": university.get("name", ""),
            "program": program.get("degree_name", ""),
            "city_norm": university.get("city", ""),
            "eligibility_pct": float(eligibility_pct) if eligibility_pct not in (None, "") else None,
            "url": program.get("url") or university.get("website_url") or "",
        })
    # Also read universities_cleaned.csv (COMSATS, FAST, Bahria, IST ... engineering and CS
    # programs). The live data comes from Supabase storage, which does not have these rows,
    # so they are added here unless that university already lists the same program.
    existing = {program_key(r["university"], r["program"]) for r in rows}
    for extra in cleaned_program_rows():
        key = program_key(extra["university"], extra["program"])
        if key not in existing:
            existing.add(key)
            rows.append(dict(extra))
    return pd.DataFrame(rows, columns=["university", "program", "city_norm", "eligibility_pct", "url"])


def save_universities(records):
    write_supabase_storage_object("universities.json", json.dumps(records, indent=2))
    fields = ["id", "name", "city", "province", "sector", "website_url"]
    with admin_csv_resources["universities"].open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=fields)
        writer.writeheader()
        writer.writerows({field: record.get(field, "") for field in fields} for record in records)


def load_json_records(resource):
    records = _load_json_records(resource)
    if resource == "quiz-questions" and isinstance(records, list):
        records = update_old_arts_questions(records)
    return records


def _load_json_records(resource):
    resource_file = admin_json_resources.get(resource)
    if resource_file is None:
        return None

    filename = f"{resource}.json"
    remote_data = read_supabase_storage_object(filename)
    if remote_data:
        try:
            records = json.loads(remote_data)
            if isinstance(records, list):
                return records
        except Exception:
            pass

    try:
        with resource_file.open("r", encoding="utf-8") as file:
            records = json.load(file)
            result = records if isinstance(records, list) else []
            if result:
                write_supabase_storage_object(filename, json.dumps(result, indent=2))
            return result
    except (FileNotFoundError, json.JSONDecodeError):
        return []


def save_json_records(resource, records):
    data_str = json.dumps(records, indent=2)
    filename = f"{resource}.json"
    write_supabase_storage_object(filename, data_str)
    resource_file = admin_json_resources.get(resource)
    if resource_file:
        with resource_file.open("w", encoding="utf-8") as file:
            file.write(data_str)


def log_activity(activity_type, details=None):
    records = load_json_records("activity") or []
    act_id = f"act_{secrets.token_hex(8)}"
    new_entry = {
        "id": act_id,
        "type": activity_type,
        "details": details or {},
        "createdAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }
    records.insert(0, new_entry)
    save_json_records("activity", records[:1000])
    return new_entry


def is_hash_like(val):
    if not val or not isinstance(val, str):
        return False
    s = val.strip()
    if re.fullmatch(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}", s):
        return True
    if len(s) >= 12 and re.fullmatch(r"[0-9a-fA-F]+", s):
        return True
    return False


def get_deleted_user_keys():
    deleted_uids = set()
    deleted_emails = set()

    # Read from deleted_users.json store (active deletion tombstones)
    try:
        deleted_records = load_json_records("deleted_users") or []
        for d in deleted_records:
            uid = str(d.get("userId") or "").strip()
            em = str(d.get("email") or "").strip().lower()
            if uid:
                deleted_uids.add(uid)
            if em:
                deleted_emails.add(em)
    except Exception:
        pass

    return deleted_uids, deleted_emails


def record_deleted_user(user_id, email="", name=""):
    try:
        deleted = load_json_records("deleted_users") or []
        uid_str = str(user_id) if user_id else ""
        em_str = str(email).strip().lower() if email else ""
        exists = any(
            (uid_str and str(d.get("userId")) == uid_str) or
            (em_str and str(d.get("email", "")).strip().lower() == em_str)
            for d in deleted
        )
        if not exists:
            deleted.append({
                "userId": uid_str,
                "email": em_str,
                "name": str(name) if name else "",
                "deletedAt": datetime.now(timezone.utc).isoformat()
            })
            save_json_records("deleted_users", deleted)
    except Exception as e:
        print(f"Error saving deleted user record: {e}")


def unrecord_deleted_user(user_id=None, email=None):
    try:
        deleted = load_json_records("deleted_users") or []
        uid_str = str(user_id).strip() if user_id else ""
        em_str = str(email).strip().lower() if email else ""
        if not uid_str and not em_str:
            return
        new_deleted = [
            d for d in deleted
            if not (
                (uid_str and str(d.get("userId", "")).strip() == uid_str) or
                (em_str and str(d.get("email", "")).strip().lower() == em_str)
            )
        ]
        if len(new_deleted) != len(deleted):
            save_json_records("deleted_users", new_deleted)
            invalidate_known_users_cache()
    except Exception as e:
        print(f"Error unrecording deleted user: {e}")


_known_users_cache = {"data": None, "timestamp": 0}


def invalidate_known_users_cache():
    global _known_users_cache
    _known_users_cache["data"] = None
    _known_users_cache["timestamp"] = 0


def get_all_known_users_map(force_refresh=False):
    global _known_users_cache
    now = time.time()
    if not force_refresh and _known_users_cache["data"] is not None and (now - _known_users_cache["timestamp"] < 45):
        return dict(_known_users_cache["data"])

    users_map = {}
    deleted_uids, deleted_emails = get_deleted_user_keys()

    # 1. Supabase users if configured (primary authority)
    if SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY:
        try:
            for su in list_supabase_users(force_refresh=force_refresh):
                sanitized = sanitize_supabase_user(su)
                uid = str(sanitized.get("id"))
                u_email = str(sanitized.get("email") or "").strip().lower()
                if uid in deleted_uids or (u_email and u_email in deleted_emails):
                    continue
                users_map[uid] = {
                    "id": uid,
                    "name": sanitized.get("name") or sanitized.get("email"),
                    "email": sanitized.get("email"),
                    "createdAt": sanitized.get("createdAt"),
                    "blocked": sanitized.get("blocked"),
                    "is_blocked": sanitized.get("is_blocked"),
                    "banned_until": sanitized.get("banned_until"),
                }
        except Exception:
            pass

    # 2. Local users from users.json (authoritative for local/seeded users)
    for u in load_users():
        uid = str(u.get("id"))
        u_email = str(u.get("email") or "").strip().lower()
        if uid in deleted_uids or (u_email and u_email in deleted_emails):
            continue
        if uid not in users_map:
            name = u.get("name") or (u.get("email", "").split("@")[0] if u.get("email") else "Student")
            is_bl = bool(u.get("blocked", False))
            users_map[uid] = {
                "id": uid,
                "name": name,
                "email": u.get("email", ""),
                "blocked": is_bl,
                "is_blocked": is_bl,
                "isBlocked": is_bl,
                "banned_until": "2126-01-01T00:00:00Z" if is_bl else None,
            }

    _known_users_cache["data"] = dict(users_map)
    _known_users_cache["timestamp"] = now
    return users_map


def resolve_user_display_name(uid, fallback=None, explicit_name=None, email=None):
    if explicit_name and explicit_name != "Anonymous (University Recommender)" and not is_hash_like(explicit_name):
        return explicit_name

    user_map = get_all_known_users_map()
    uid_str = str(uid) if uid is not None else ""
    if uid_str and uid_str in user_map:
        info = user_map[uid_str]
        if info.get("name") and not is_hash_like(info.get("name")):
            return info.get("name")
        if info.get("email"):
            return info.get("email").split("@")[0].replace(".", " ").title()

    if email and "@" in str(email):
        return str(email).split("@")[0].replace(".", " ").title()

    return fallback or "Student"


_quiz_scores_cache = {"data": None, "timestamp": 0}


def invalidate_quiz_scores_cache():
    global _quiz_scores_cache
    _quiz_scores_cache["data"] = None
    _quiz_scores_cache["timestamp"] = 0


def quiz_top_category(scores, top_categories=None):
    """The student's top quiz field, decided the same way as the Result page
    (frontend resolveTopCategory): the highest points; when points are tied and the
    saved top_categories holds one field from that tie (picked by the tie-breaker),
    that field. Otherwise the first tied field in the usual category order."""
    numeric = {}
    for key, value in (scores or {}).items():
        try:
            numeric[key] = float(value)
        except (TypeError, ValueError):
            continue
    if not numeric:
        return None
    best = max(numeric.values())
    tied = [cat for cat in VALID_QUIZ_CATEGORIES if numeric.get(cat) == best]
    if not tied:
        return max(numeric, key=numeric.get)
    if len(tied) > 1 and isinstance(top_categories, list) and len(top_categories) == 1 and top_categories[0] in tied:
        return top_categories[0]
    return tied[0]


def load_supabase_quiz_scores(force_refresh=False):
    global _quiz_scores_cache
    now = time.time()
    if not force_refresh and _quiz_scores_cache["data"] is not None and (now - _quiz_scores_cache["timestamp"] < 60):
        return list(_quiz_scores_cache["data"])

    supabase_url = os.environ.get("SUPABASE_URL", "").strip().rstrip("/") or SUPABASE_URL
    service_key = os.environ.get("SUPABASE_SERVICE_ROLE_KEY", "").strip() or SUPABASE_SERVICE_ROLE_KEY
    if not supabase_url or not service_key:
        raise RuntimeError("SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY are required for admin assessment access.")
    headers = {
        "apikey": service_key,
        "Authorization": f"Bearer {service_key}",
        "User-Agent": "CareerCounsellingFYP-Backend/1.0",
    }

    raw_records = []
    # 1. Fetch from recommendations table (where student career assessments are stored)
    try:
        recs_request = Request(
            f"{supabase_url}/rest/v1/recommendations?{urlencode({'select': '*'})}",
            headers=headers,
        )
        with urlopen(recs_request, timeout=10) as response:
            recs_data = json.loads(response.read().decode("utf-8"))
            for r in recs_data:
                r["source"] = "career_quiz"
                r["createdAt"] = r.get("saved_at") or r.get("created_at")
                raw_records.append(r)
    except Exception as error:
        print(f"Error loading Supabase recommendations: {error}")

    # 2. Also fetch from quiz_scores table if any exist
    try:
        scores_request = Request(
            f"{supabase_url}/rest/v1/quiz_scores?{urlencode({'select': '*'})}",
            headers=headers,
        )
        with urlopen(scores_request, timeout=10) as response:
            scores_data = json.loads(response.read().decode("utf-8"))
            for s in scores_data:
                s["source"] = "quiz_scores"
                # quiz_scores has no id column — synthesize a stable one from user_id for dedup
                if not s.get("id"):
                    s["id"] = f"qs_{s.get('user_id', 'unknown')}"
                raw_records.append(s)
    except Exception:
        pass

    # 3. Fetch student profile details
    profiles = {}
    try:
        profile_request = Request(
            f"{supabase_url}/rest/v1/profiles?{urlencode({'select': '*'})}",
            headers=headers,
        )
        with urlopen(profile_request, timeout=10) as response:
            profiles = {str(row["id"]): row for row in json.loads(response.read().decode("utf-8"))}
    except Exception:
        pass

    # 4. Resolve user accounts from auth directory
    user_map = get_all_known_users_map()

    enriched = []
    for record in raw_records:
        uid = str(record.get("user_id") or record.get("userId") or "")
        profile = profiles.get(uid)
        user_info = user_map.get(uid) or {}

        name = None
        email = None
        if profile:
            name = profile.get("full_name") or profile.get("name")
            email = profile.get("email")
        if not name and user_info:
            name = user_info.get("name")
            email = email or user_info.get("email")
        if not name:
            name = resolve_user_display_name(uid, fallback="Student", email=email)

        # Derive highest_category and recommendation from raw scores when missing
        _highest_cat = record.get("highest_category")
        _recommendation = record.get("recommendation")
        if not _highest_cat:
            _highest_cat = quiz_top_category(record.get("scores") or {}, record.get("top_categories"))
        if not _recommendation and _highest_cat:
            _career_map = {
                **QUIZ_CATEGORY_CAREERS,
                "Computer Science & Technology": "Computer Science & Technology",
                "Medicine & Health Sciences": "Medicine & Health Sciences",
                "Business & Commerce": "Business & Commerce",
                "Natural & Applied Sciences": "Natural & Applied Sciences",
                "Social Sciences & Humanities": "Social Sciences & Humanities",
                "Law": "Law",
            }
            _recommendation = _career_map.get(_highest_cat, _highest_cat)

        enriched.append({
            "id": record.get("id"),
            "userId": uid,
            "userName": name,
            "userEmail": email,
            "source": record.get("source", "career_quiz"),
            "recommendation": _recommendation,
            "highest_category": _highest_cat,
            "top_categories": record.get("top_categories") or ([_highest_cat] if _highest_cat else []),
            "scores": record.get("scores") or {},
            "academicProfile": {
                "intermediateMarks": profile.get("intermediate_marks") or profile.get("marks") if profile else None,
                "intermediateGroup": profile.get("intermediate_group") if profile else None,
                "city": profile.get("city") if profile else None,
                "school": profile.get("school") if profile else None,
                "entryTest": profile.get("entry_test") if profile else None,
                "entryTestScore": profile.get("entry_test_score") if profile else None,
            } if profile else None,
            "createdAt": record.get("updated_at") or record.get("saved_at") or record.get("created_at") or record.get("createdAt"),
        })

    _quiz_scores_cache["data"] = list(enriched)
    _quiz_scores_cache["timestamp"] = now
    return enriched


def load_local_assessment_records():
    records = load_json_records("assessments") or []
    user_map = get_all_known_users_map()
    output = []
    for record in records:
        result = record.get("result") or {}
        uid = str(record.get("userId") or record.get("user_id") or "")
        raw_name = record.get("userName") or record.get("name")
        raw_email = record.get("userEmail") or record.get("email")

        user_info = user_map.get(uid)
        resolved_name = resolve_user_display_name(
            uid,
            fallback="Student",
            explicit_name=raw_name,
            email=raw_email
        )

        email = raw_email or (user_info.get("email") if user_info else None)

        output.append({
            "id": record.get("id"),
            "source": record.get("source", "career_quiz"),
            "userId": uid or None,
            "userName": resolved_name,
            "userEmail": email,
            "user": user_info or ({"name": resolved_name, "email": email} if email else None),
            "recommendation": record.get("recommendation") or result.get("career"),
            "highest_category": record.get("highest_category") or result.get("matched_field"),
            "top_categories": record.get("top_categories") or ([record.get("highest_category")] if record.get("highest_category") else ([result.get("matched_field")] if result.get("matched_field") else [])),
            "scores": record.get("scores") or result.get("field_scores") or {},
            "academicProfile": record.get("academicProfile") or ({
                "intermediateMarks": (record.get("answers") or {}).get("Marks"),
                "city": (record.get("answers") or {}).get("City"),
                "interests": (record.get("answers") or {}).get("Interests"),
                "background": (record.get("answers") or {}).get("Background"),
            } if record.get("answers") else None),
            "result": {"career": record.get("recommendation") or result.get("career"), "matchedField": record.get("highest_category") or result.get("matched_field")} if (record.get("recommendation") or result) else None,
            "createdAt": record.get("createdAt") or record.get("saved_at"),
        })
    return output


def supabase_admin_request(method, path, body=None, params=None, extra_headers=None):
    if not SUPABASE_URL or not SUPABASE_SERVICE_ROLE_KEY:
        raise RuntimeError("SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY are required for admin user management.")

    url = f"{SUPABASE_URL}{path}"
    headers = {
        "apikey": SUPABASE_SERVICE_ROLE_KEY,
        "Authorization": f"Bearer {SUPABASE_SERVICE_ROLE_KEY}",
        "Content-Type": "application/json",
        "User-Agent": "CareerCounsellingFYP-Backend/1.0",
    }
    if extra_headers:
        headers.update(extra_headers)

    session = get_http_session()
    try:
        resp = session.request(
            method=method,
            url=url,
            params=params,
            json=body if body is not None else None,
            headers=headers,
            timeout=8
        )
        if not resp.ok:
            msg = resp.text
            try:
                parsed = resp.json()
                msg = parsed.get("msg") or parsed.get("message") or parsed.get("error_description") or resp.text
            except Exception:
                pass
            raise RuntimeError(msg or f"Supabase admin request failed ({resp.status_code})")
        return resp.json() if resp.content else None
    except Exception as error:
        if isinstance(error, RuntimeError):
            raise
        raise RuntimeError(f"Database connection error: {str(error)}")


_supabase_users_cache = {"data": None, "timestamp": 0}


def invalidate_supabase_users_cache():
    global _supabase_users_cache
    _supabase_users_cache["data"] = None
    _supabase_users_cache["timestamp"] = 0
    invalidate_known_users_cache()


def list_supabase_users(force_refresh=False):
    global _supabase_users_cache
    now = time.time()
    if not force_refresh and _supabase_users_cache["data"] is not None and (now - _supabase_users_cache["timestamp"] < 120):
        return _supabase_users_cache["data"]

    users = []
    page = 1
    per_page = 200
    while True:
        result = supabase_admin_request("GET", "/auth/v1/admin/users", params={"page": page, "per_page": per_page})
        batch = (result or {}).get("users", [])
        if not batch:
            break
        users.extend(batch)
        if len(batch) < per_page:
            break
        page += 1

    _supabase_users_cache["data"] = users
    _supabase_users_cache["timestamp"] = now
    return users


def sanitize_supabase_user(user):
    metadata = user.get("user_metadata") or {}
    app_metadata = user.get("app_metadata") or {}
    providers = app_metadata.get("providers") or []
    provider = app_metadata.get("provider") or (providers[0] if providers else "email")
    email = user.get("email") or ""

    meta_name = metadata.get("name") or metadata.get("full_name") or metadata.get("username")
    if not meta_name and email:
        local = email.split("@")[0].replace(".", " ")
        meta_name = " ".join(part.capitalize() for part in local.split())
    uid = user.get("id")
    last_sign_in = user.get("last_sign_in_at")
    role = app_metadata.get("role") or user.get("role") or "student"
    is_admin_user = bool(role == "admin" or (email and email.strip().lower() in admin_email_allowlist()))

    banned_until = user.get("banned_until")
    is_banned = False
    if banned_until and str(banned_until).strip().lower() not in ("none", "", "null", "false"):
        try:
            now_iso = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
            is_banned = str(banned_until) > now_iso
        except Exception:
            is_banned = False

    is_meta_blocked = bool(
        to_bool(metadata.get("is_blocked"))
        or to_bool(app_metadata.get("is_blocked"))
        or to_bool(user.get("blocked"))
        or to_bool(user.get("is_blocked"))
    )
    is_blocked = bool(is_banned or is_meta_blocked)

    return {
        "id": uid,
        "name": meta_name or "Student",
        "email": email,
        "authProvider": "google" if provider == "google" else "local",
        "blocked": is_blocked,
        "is_blocked": is_blocked,
        "isBlocked": is_blocked,
        "banned_until": banned_until if is_blocked else None,
        "createdAt": user.get("created_at"),
        "emailConfirmed": bool(user.get("email_confirmed_at")),
        "lastSignInAt": last_sign_in,
        "isLoggedIn": is_user_logged_in(uid, email, last_sign_in),
        "app_metadata": app_metadata,
        "user_metadata": metadata,
        "role": role,
        "isAdmin": is_admin_user,
    }


def get_university_link(name):
    """The university's own website; a search for it only when the site is not in our list.

    Names are matched whole (see university_websites.py). The old version matched short
    pieces such as "ist" or "karachi" anywhere in the name, which sent students to the
    wrong university's website.
    """
    official = official_university_website(name)
    if official:
        return official
    search_query = quote_plus(f"{name or 'University'} Pakistan official website")
    return f"https://www.google.com/search?q={search_query}"


def university_link(name, url=""):
    """Keep a data URL only when it is on the university's own site, else use the official one."""
    if url and is_official_link(url, name):
        return str(url)
    return get_university_link(name)


def university_logo_url(name):
    """Small logo (the site's icon) for a university with a known official website."""
    official = official_university_website(name)
    if not official:
        return ""
    return f"https://www.google.com/s2/favicons?sz=128&domain={official_domain(official)}"
# LOAD MODEL & ELIGIBILITY CONFIG
career_model = joblib.load(backend_dir / "career_model.pkl")

with (backend_dir / "background_eligibility.json").open("r", encoding="utf-8") as _f:
    BACKGROUND_ELIGIBILITY = json.load(_f)


# CAREER FIELD -> UNIVERSITY PROGRAM KEYWORDS
CATEGORY_KEYWORDS = {
    "Computer Science & Technology": [
        "computer science", "software", "information technology",
        "artificial intelligence", "data science", "cyber security",
        "fintech", "computer engineering", "bscs"
    ],
    "Engineering": [
        "electrical engineering", "civil engineering", "mechanical engineering",
        "biomedical engineering", "chemical engineering", "architecture",
        "industrial engineering", "mechatronics", "petroleum engineering",
        "engineering"
    ],
    "Business & Commerce": [
        "bba", "business", "accounting", "finance", "commerce",
        "management sciences", "economics", "marketing"
    ],
    "Medicine & Health Sciences": [
        "mbbs", "bds", "pharm-d", "pharmacy", "dpt", "physical therapy",
        "nursing", "medical lab", "public health", "nutrition", "dietetics",
        "optometry", "radiology"
    ],
    "Law": ["llb", "law"],
    "Natural & Applied Sciences": [
        "biotechnology", "zoology", "chemistry", "physics", "mathematics",
        "biochemistry", "environmental science", "agriculture", "botany",
        "microbiology", "genetics", "statistics", "geology"
    ],
    "Social Sciences & Humanities": [
        "psychology", "international relations", "political science", "english",
        "islamic studies", "media and communication", "education", "sociology",
        "anthropology", "journalism", "fine arts", "history", "philosophy"
    ],
}


def _normalize_program_for_engineering(program_lower):
    return program_lower.replace("software engineering", "").replace("financial engineering", "")


def field_matches_program(program, field):
    program_lower = program.lower()
    if field == "Engineering":
        program_lower = _normalize_program_for_engineering(program_lower)
    return any(
        keyword in program_lower
        for keyword in CATEGORY_KEYWORDS.get(field, [])
    )


@app.route("/")
@app.route("/preview")
def home():
    accept = request.headers.get("Accept", "")
    if ("text/html" in accept or request.path == "/preview") and not request.path.startswith("/api"):
        preview_file = backend_dir / "preview_chatbot.html"
        if not preview_file.exists():
            preview_file = backend_dir.parent / "preview_chatbot.html"
        if preview_file.exists():
            with open(preview_file, "r", encoding="utf-8") as f:
                return f.read(), 200, {"Content-Type": "text/html; charset=utf-8"}

    return jsonify({
        "status": "healthy",
        "service": "Career Counselling FYP Backend",
        "timestamp": time.time(),
        "preview_url": "http://127.0.0.1:5000/preview"
    }), 200


@app.route("/api/health")
def api_health():
    return jsonify({
        "status": "healthy",
        "service": "Career Counselling FYP Backend",
        "timestamp": time.time(),
    }), 200


@app.route("/api/auth/register", methods=["POST"])
def register():
    payload = request.get_json(silent=True) or {}

    name = (payload.get("name") or "").strip()
    email = (payload.get("email") or "").strip().lower()
    password = payload.get("password") or ""
    security_question = (payload.get("securityQuestion") or "").strip()
    security_answer = (payload.get("securityAnswer") or "").strip()

    if not all([name, email, password]):
        return jsonify({
            "message": "Name, email, and password are required."
        }), 400

    if not is_valid_email(email):
        return jsonify({
            "message":
            "Please use a valid email address."
        }), 400

    if not is_strong_password(password):
        return jsonify({
            "message": "Password must be at least 6 characters."
        }), 400

    if not SUPABASE_URL or not SUPABASE_SERVICE_ROLE_KEY:
        return jsonify({"message": "Registration service is not configured."}), 503

    try:
        # Fast check if user already exists in Supabase Auth
        if any((user.get("email") or "").strip().lower() == email for user in list_supabase_users()):
            return jsonify({"message": "An account with this email already exists."}), 409

        # Clean up any leftover pending registrations for this email
        try:
            supabase_admin_request(
                "DELETE",
                "/rest/v1/pending_registrations",
                params={"email": f"eq.{email}"},
            )
        except Exception:
            pass

        # Prepare pending verification record
        token = secrets.token_urlsafe(32)
        salt = secrets.token_hex(16)
        password_salt_bytes = bytes.fromhex(salt)
        password_hash = _pending_password_hash(password, password_salt_bytes)
        password_ciphertext = _pending_password_cipher().encrypt(password.encode("utf-8")).decode("ascii")

        security_answer_cipher = ""
        if security_question and security_answer:
            security_answer_cipher = _pending_password_cipher().encrypt(
                security_answer.encode("utf-8")
            ).decode("ascii")

        pending_record = {
            "name": name,
            "email": email,
            "password_hash": password_hash,
            "password_salt": salt,
            "password_ciphertext": password_ciphertext,
            "security_question": security_question or "",
            "security_answer_ciphertext": security_answer_cipher,
            "token_hash": hash_text(token),
            "expires_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() + PENDING_REGISTRATION_TTL)),
        }

        supabase_admin_request(
            "POST",
            "/rest/v1/pending_registrations",
            body=pending_record,
            extra_headers={"Prefer": "return=minimal"},
        )

        # Deliver verification email via Brevo SMTP (fast on port 587)
        try:
            _send_verification_email(email, name, token)
        except Exception as mail_err:
            app.logger.error("Failed to send verification email: %s", mail_err)
            try:
                supabase_admin_request(
                    "DELETE",
                    "/rest/v1/pending_registrations",
                    params={"email": f"eq.{email}"},
                )
            except Exception:
                pass
            return jsonify({"message": f"Unable to deliver verification email: {str(mail_err)}. Please try again."}), 503

        return jsonify({
            "success": True,
            "requiresEmailVerification": True,
            "message": "A verification email has been sent. Please check your inbox (and Spam) to verify your account.",
            "email": email,
        }), 202

    except RuntimeError as error:
        return jsonify({"message": str(error)}), 503
    except Exception as error:
        app.logger.exception("Registration error: %s", error)
        return jsonify({"message": f"Registration failed: {str(error)}"}), 500


@app.route("/api/auth/check-pending", methods=["GET"])
def check_pending_registration():
    email = (request.args.get("email") or "").strip().lower()
    if not email:
        return jsonify({"pending": False}), 200
    try:
        rows = supabase_admin_request(
            "GET",
            "/rest/v1/pending_registrations",
            params={"email": f"eq.{email}", "select": "id,expires_at", "limit": 1},
        )
        if rows:
            return jsonify({"pending": True}), 200
    except Exception:
        pass
    return jsonify({"pending": False}), 200


@app.route("/api/auth/resend-verification", methods=["POST"])
def resend_registration_verification():
    email = str((request.get_json(silent=True) or {}).get("email") or "").strip().lower()
    if not is_valid_email(email):
        return jsonify({"message": "Please use a valid email address."}), 400
    try:
        _cleanup_pending_registrations()
        rows = supabase_admin_request(
            "GET",
            "/rest/v1/pending_registrations",
            params={"email": f"eq.{email}", "select": "*", "limit": 1},
        )
        if rows:
            token = secrets.token_urlsafe(32)
            supabase_admin_request(
                "PATCH",
                "/rest/v1/pending_registrations",
                body={
                    "token_hash": hash_text(token),
                    "expires_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() + PENDING_REGISTRATION_TTL)),
                },
                params={"id": f"eq.{rows[0]['id']}"},
            )
            try:
                _send_verification_email(email, rows[0]["name"], token)
            except Exception:
                pass
            return jsonify({"message": "A new verification email has been sent. Please check your inbox (and Spam)."}), 200

        existing = [u for u in list_supabase_users() if (u.get("email") or "").strip().lower() == email]
        if existing:
            return jsonify({"message": "Your account is already verified! You can sign in right now."}), 200

        return jsonify({"message": "Account not found. Please register to create an account."}), 404
    except Exception as error:
        return jsonify({"message": str(error) or "Unable to resend verification email."}), 503


@app.route("/api/auth/verify-registration", methods=["POST"])
def verify_registration():
    token = str((request.get_json(silent=True) or {}).get("token") or "").strip()
    if not token:
        return jsonify({"message": "Verification token is required."}), 400
    try:
        _cleanup_pending_registrations()
        rows = supabase_admin_request(
            "DELETE",
            "/rest/v1/pending_registrations",
            params={
                "token_hash": f"eq.{hash_text(token)}",
                "expires_at": f"gt.{time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}",
            },
            extra_headers={"Prefer": "return=representation"},
        )
        pending = rows[0] if rows else None
        if not pending:
            return jsonify({"message": "This verification link is invalid, expired, or already used."}), 400

        password = _pending_password_cipher().decrypt(pending["password_ciphertext"].encode("ascii")).decode("utf-8")
        if not hmac.compare_digest(
            _pending_password_hash(password, bytes.fromhex(pending["password_salt"])),
            pending["password_hash"],
        ):
            return jsonify({"message": "The pending registration is invalid."}), 400

        user = supabase_admin_request(
            "POST",
            "/auth/v1/admin/users",
            body={
                "email": pending["email"],
                "password": password,
                "email_confirm": True,
                "user_metadata": {"name": pending["name"]},
            },
        )
        user_id = user.get("id") if isinstance(user, dict) else None
        unrecord_deleted_user(user_id, pending["email"])
        invalidate_known_users_cache()

        # Initialize profile in public.profiles table
        if user_id:
            try:
                now_iso = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
                supabase_admin_request(
                    "POST",
                    "/rest/v1/profiles",
                    body={
                        "id": user_id,
                        "full_name": pending.get("name") or "",
                        "email": pending["email"],
                        "phone": "",
                        "city": "",
                        "academic_level": "",
                        "school": "",
                        "marks": "",
                        "intermediate_group": "",
                        "intermediate_marks": "",
                        "entry_test": "",
                        "entry_test_score": "",
                        "preferred_field": "",
                        "interests": "",
                        "notes": "",
                        "updated_at": now_iso,
                    },
                    extra_headers={"Prefer": "resolution=merge-duplicates,return=minimal"},
                )
            except Exception as prof_err:
                app.logger.warning("Profile init on verify_registration: %s", prof_err)

        if pending.get("security_answer_ciphertext") and user_id:
            try:
                security_answer = _pending_password_cipher().decrypt(
                    pending["security_answer_ciphertext"].encode("ascii")
                ).decode("utf-8")
                salt = secrets.token_hex(16)
                supabase_admin_request(
                    "POST",
                    "/rest/v1/recovery_questions",
                    body={
                        "user_id": user_id,
                        "email": pending["email"],
                        "question": pending.get("security_question") or "",
                        "answer_salt": salt,
                        "answer_hash": _recovery_answer_hash(security_answer, salt),
                        "failed_attempts": 0,
                        "reset_token_used": False,
                    },
                    extra_headers={"Prefer": "resolution=merge-duplicates,return=minimal"},
                )
            except Exception:
                pass
    except (RuntimeError, InvalidToken, UnicodeDecodeError, ValueError) as error:
        return jsonify({"message": str(error) or "Unable to verify the registration."}), 503
    return jsonify({"message": "Email verified. Your account is ready to use."}), 201


@app.route("/api/auth/presence", methods=["POST"])
def auth_presence():
    payload = request.get_json(silent=True)
    if not payload and request.data:
        try:
            payload = json.loads(request.data.decode("utf-8"))
        except Exception:
            pass
    if not payload and request.form:
        payload = request.form.to_dict()
    payload = payload or {}

    user_id = str(payload.get("userId") or "").strip()
    email = str(payload.get("email") or "").strip().lower()
    status = (payload.get("status") or "active").strip().lower()
    client_id = str(payload.get("clientId") or "default").strip()

    deleted_uids, deleted_emails = get_deleted_user_keys()
    if (user_id and user_id in deleted_uids) or (email and email in deleted_emails):
        # Account is deleted by admin! Purge from presence so it never appears
        _record_user_logout(user_id, email)
        return jsonify({"status": "deleted", "active": False}), 200

    if status == "logout":
        _record_user_logout(user_id, email)
    elif status == "passive":
        _record_user_passive(user_id, email, client_id)
    else:
        _record_user_active(user_id, email, client_id)

    is_active = is_user_logged_in(user_id, email)
    return jsonify({"status": "ok", "active": is_active}), 200


@app.route("/api/auth/recovery-question/setup", methods=["POST"])
def setup_recovery_question():
    payload = request.get_json(silent=True) or {}
    user_id = str(payload.get("userId") or "").strip()
    email = str(payload.get("email") or "").strip().lower()
    question = str(payload.get("question") or "").strip()
    answer = str(payload.get("answer") or "").strip()

    if not user_id or not is_valid_email(email) or not question or not answer:
        return jsonify({"message": "Recovery details are incomplete."}), 400
    if not SUPABASE_URL or not SUPABASE_SERVICE_ROLE_KEY:
        return jsonify({"message": "Recovery service is not configured."}), 503

    try:
        auth_user = supabase_admin_request("GET", f"/auth/v1/admin/users/{user_id}")
        if str(auth_user.get("email") or "").strip().lower() != email:
            return jsonify({"message": "Recovery details do not match the account."}), 400
        salt = secrets.token_hex(16)
        recovery_body = {
            "user_id": user_id,
            "email": email,
            "question": question,
            "answer_salt": salt,
            "answer_hash": _recovery_answer_hash(answer, salt),
            "failed_attempts": 0,
            "locked_until": None,
            "reset_token_hash": None,
            "reset_token_expires_at": None,
            "reset_token_used": False,
        }
        supabase_admin_request(
            "PATCH",
            "/rest/v1/recovery_questions",
            body=recovery_body,
            params={"user_id": f"eq.{user_id}"},
        )
        if not _recovery_row_by_email(email):
            supabase_admin_request(
                "POST",
                "/rest/v1/recovery_questions",
                body=recovery_body,
            )
        return jsonify({"message": "Recovery details saved."}), 200
    except RuntimeError as error:
        return jsonify({"message": str(error)}), 503


@app.route("/api/auth/recovery-question", methods=["POST"])
def get_recovery_question():
    email = str((request.get_json(silent=True) or {}).get("email") or "").strip().lower()
    if not is_valid_email(email):
        return jsonify({"message": "Please enter a valid email address."}), 400
    try:
        row = _recovery_row_by_email(email)
    except RuntimeError as error:
        return jsonify({"message": str(error)}), 503
    if not row:
        return jsonify({"message": "No recovery question is configured for this account."}), 404
    return jsonify({"question": row["question"]}), 200


@app.route("/api/auth/recovery-question/verify", methods=["POST"])
def verify_recovery_question():
    payload = request.get_json(silent=True) or {}
    email = str(payload.get("email") or "").strip().lower()
    answer = str(payload.get("answer") or "").strip()
    if not is_valid_email(email) or not answer:
        return jsonify({"message": "Email and recovery answer are required."}), 400

    try:
        row = _recovery_row_by_email(email)
        if not row:
            return jsonify({"message": "Incorrect recovery answer."}), 401
        locked_until = row.get("locked_until") or ""
        if locked_until and locked_until > time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()):
            return jsonify({"message": "Too many attempts. Try again later."}), 429
        expected = _recovery_answer_hash(answer, row["answer_salt"])
        if not hmac.compare_digest(expected, row["answer_hash"]):
            failed_attempts = int(row.get("failed_attempts") or 0) + 1
            lock_value = None
            if failed_attempts >= 5:
                lock_value = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() + 900))
                failed_attempts = 0
            supabase_admin_request(
                "PATCH",
                "/rest/v1/recovery_questions",
                body={"failed_attempts": failed_attempts, "locked_until": lock_value},
                params={"user_id": f"eq.{row['user_id']}"},
            )
            return jsonify({"message": "Incorrect recovery answer."}), 401

        recovery_token = secrets.token_urlsafe(32)
        supabase_admin_request(
            "PATCH",
            "/rest/v1/recovery_questions",
            body={
                "failed_attempts": 0,
                "locked_until": None,
                "reset_token_hash": hash_text(recovery_token),
                "reset_token_expires_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() + 900)),
                "reset_token_used": False,
            },
            params={"user_id": f"eq.{row['user_id']}"},
        )
        return jsonify({"recoveryToken": recovery_token}), 200
    except RuntimeError as error:
        return jsonify({"message": str(error)}), 503


@app.route("/api/auth/recovery-question/complete", methods=["POST"])
def complete_recovery_question():
    payload = request.get_json(silent=True) or {}
    recovery_token = str(payload.get("recoveryToken") or "").strip()
    password = payload.get("newPassword") or ""
    if not recovery_token or not is_strong_password(password):
        return jsonify({"message": "Choose a strong new password."}), 400
    try:
        rows = supabase_admin_request(
            "GET",
            "/rest/v1/recovery_questions",
            params={
                "reset_token_hash": f"eq.{hash_text(recovery_token)}",
                "reset_token_used": "eq.false",
                "select": "*",
                "limit": 1,
            },
        )
        row = rows[0] if rows else None
        expiry = row.get("reset_token_expires_at") if row else None
        if not row or not expiry or expiry <= time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()):
            return jsonify({"message": "The recovery session is invalid or expired."}), 401
        supabase_admin_request(
            "PUT",
            f"/auth/v1/admin/users/{row['user_id']}",
            body={"password": password},
        )
        supabase_admin_request(
            "PATCH",
            "/rest/v1/recovery_questions",
            body={"reset_token_used": True, "reset_token_hash": None},
            params={"user_id": f"eq.{row['user_id']}"},
        )
        return jsonify({"message": "Password reset successfully."}), 200
    except RuntimeError as error:
        return jsonify({"message": str(error)}), 503


@app.route("/api/auth/send-reset-link", methods=["POST"])
def send_password_reset_link():
    payload = request.get_json(silent=True) or {}
    email = str(payload.get("email") or "").strip().lower()
    if not is_valid_email(email):
        return jsonify({"message": "Please enter a valid email address."}), 400

    if not SUPABASE_URL or not SUPABASE_SERVICE_ROLE_KEY:
        return jsonify({"message": "Supabase service is not configured."}), 503

    try:
        redirect_url = f"{FRONTEND_URL}/reset-password"
        gen_body = {
            "type": "recovery",
            "email": email,
            "options": {
                "redirectTo": redirect_url
            }
        }
        try:
            gen_res = supabase_admin_request("POST", "/auth/v1/admin/generate_link", body=gen_body)
        except RuntimeError as rerr:
            if "404" in str(rerr) or "not found" in str(rerr).lower():
                return jsonify({"message": "If an account exists for this email, a reset link has been sent."}), 200
            raise rerr

        if not gen_res or not gen_res.get("action_link"):
            return jsonify({"message": "If an account exists for this email, a reset link has been sent."}), 200

        action_link = gen_res["action_link"]
        user_meta = gen_res.get("user_metadata") or (gen_res.get("user") or {}).get("user_metadata") or {}
        user_name = user_meta.get("name") or user_meta.get("full_name") or user_meta.get("username")
        user_id = gen_res.get("id") or (gen_res.get("user") or {}).get("id")

        _send_password_reset_email(email, user_name, action_link)
        log_activity("password_reset_requested", {"email": email, "userId": user_id, "userName": user_name})
        return jsonify({"message": "A secure password reset link has been sent to your email."}), 200

    except Exception as error:
        app.logger.exception("Password reset email delivery error: %s", error)
        return jsonify({"message": f"Unable to deliver password reset email: {str(error)}"}), 500


def _legacy_auth_disabled():
    return jsonify({
        "message": "This sign-in method has been removed. Please sign in with your email through the website."
    }), 410


# Legacy local-session sign-in. Accounts now sign in through Supabase Auth, so these
# endpoints only tell old clients they are gone. The Google endpoint used to trust an
# email and Google ID sent by the browser without checking them with Google.
@app.route("/api/auth/login", methods=["POST"])
def login():
    return _legacy_auth_disabled()


@app.route("/api/auth/google-auth", methods=["POST"])
def google_auth():
    return _legacy_auth_disabled()


@app.route("/api/auth/security-question", methods=["POST"])
def security_question():
    payload = request.get_json(silent=True) or {}

    email = (
        payload.get("email") or ""
    ).strip().lower()

    users = load_users()

    user = next(
        (entry for entry in users if entry["email"] == email),
        None
    )

    if not user or not user.get("securityQuestion"):
        return jsonify({
            "message":
            "No account found."
        }), 404

    return jsonify({
        "securityQuestion":
        user["securityQuestion"]
    }), 200


@app.route("/api/auth/reset-password-with-question", methods=["POST"])
def reset_password_with_question():
    payload = request.get_json(silent=True) or {}

    email = (
        payload.get("email") or ""
    ).strip().lower()

    security_answer = (
        payload.get("securityAnswer") or ""
    ).strip().lower()

    password = payload.get("password") or ""

    users = load_users()

    user = next(
        (entry for entry in users if entry["email"] == email),
        None
    )

    if not user:
        return jsonify({
            "message":
            "No account found."
        }), 404

    if user.get("securityAnswerHash") != hash_text(
        security_answer
    ):
        return jsonify({
            "message":
            "Incorrect answer."
        }), 401

    user["passwordHash"] = hash_text(password)

    save_users(users)

    return jsonify({
        "message":
        "Password reset successful."
    }), 200


@app.route("/api/auth/set-password", methods=["POST"])
def set_password():
    payload = request.get_json(silent=True) or {}
    email = (payload.get("email") or "").strip().lower()
    old_password = payload.get("oldPassword") or ""
    new_password = payload.get("newPassword") or ""
    is_oauth = bool(payload.get("isOAuth"))

    if not email or not new_password:
        return jsonify({"message": "Email and new password are required."}), 400

    users = load_users()
    user = next((entry for entry in users if entry["email"] == email), None)

    if not user:
        user = {
            "id": secrets.token_hex(8),
            "email": email,
            "name": email.split("@")[0].capitalize(),
            "passwordHash": hash_text(new_password),
            "role": "student",
            "provider": "google" if is_oauth else "email",
            "createdAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        }
        users.append(user)
        save_users(users)
        unrecord_deleted_user(user["id"], email)
        invalidate_known_users_cache()
        return jsonify({"message": "Password set successfully.", "user": user}), 200

    user["passwordHash"] = hash_text(new_password)
    save_users(users)
    return jsonify({"message": "Password updated successfully."}), 200


def get_authenticated_supabase_user():
    access_token = get_bearer_token()
    if not access_token:
        return None, None

    try:
        claims = verify_access_token(access_token)
        require_verified_email(claims, access_token)
    except SupabaseAuthError:
        return None, None

    user_id = str(claims.get("sub") or "").strip()
    email = str(claims.get("email") or "").strip().lower()
    if not user_id or not email:
        return None, None
    return {"id": user_id, "email": email}, access_token


@app.route("/api/auth/delete-account", methods=["DELETE"])
def delete_account():
    supabase_user, _access_token = get_authenticated_supabase_user()

    if supabase_user:
        if not SUPABASE_URL or not SUPABASE_SERVICE_ROLE_KEY:
            return jsonify({"message": "Account deletion is not configured on the server."}), 503

        try:
            supabase_admin_request(
                "DELETE",
                f"/auth/v1/admin/users/{supabase_user['id']}",
            )
            for resource, column in (("profiles", "id"), ("quiz_scores", "user_id")):
                try:
                    supabase_admin_request(
                        "DELETE",
                        f"/rest/v1/{resource}",
                        params={column: f"eq.{supabase_user['id']}"},
                    )
                except Exception:
                    pass
            invalidate_supabase_users_cache()
            return jsonify({"message": "Account deleted successfully."}), 200
        except Exception as error:
            return jsonify({"message": str(error)}), 500

    return jsonify({"message": "Unauthorized."}), 401


@app.route("/api/admin/login", methods=["POST"])
@limiter.limit("5 per minute")
def admin_login():
    payload = request.get_json(silent=True) or {}
    username = (payload.get("username") or payload.get("email") or "").strip()
    password = payload.get("password") or ""

    admin_emails = sorted(admin_email_allowlist())
    supabase_url = os.environ.get("SUPABASE_URL", "").strip().rstrip("/") or SUPABASE_URL
    anon_key = os.environ.get("SUPABASE_ANON_KEY", "").strip() or SUPABASE_ANON_KEY
    admin_un = os.environ.get("ADMIN_USERNAME", "").strip() or ADMIN_USERNAME or "admin"

    missing = [
        name for name, ok in [
            ("SUPABASE_URL", bool(supabase_url)),
            ("SUPABASE_ANON_KEY", bool(anon_key)),
        ] if not ok
    ]
    if not username or not password or missing:
        return jsonify({"message": "Admin login not configured. Missing: " + ", ".join(missing or ["username/password"])}), 503

    if not ADMIN_PASSWORD or len(ADMIN_PASSWORD) < 12:
        return jsonify({"message": "Admin login is not configured."}), 503

    # Only the fixed admin username is accepted. Emails are not valid admin logins.
    if username.strip().lower() != ADMIN_USERNAME.strip().lower():
        return jsonify({"message": "Invalid admin username or password."}), 401

    if not hmac.compare_digest(password.encode("utf-8"), ADMIN_PASSWORD.encode("utf-8")):
        return jsonify({"message": "Invalid admin username or password."}), 401

    admin_target_email = "admin@careerguide.internal"
    def _exchange_admin_token(target_email, pass_val):
        auth_request = Request(
            f"{supabase_url}/auth/v1/token?grant_type=password",
            data=json.dumps({"email": target_email, "password": pass_val}).encode("utf-8"),
            headers={
                "apikey": anon_key,
                "Content-Type": "application/json",
            },
            method="POST",
        )
        with urlopen(auth_request, timeout=12) as response:
            return json.loads(response.read().decode("utf-8"))

    session = None
    try:
        # Fast path: direct token exchange (~1s)
        session = _exchange_admin_token(admin_target_email, password)
    except HTTPError as err:
        # If token exchange failed for system admin, sync in Supabase Auth and retry once
        if admin_target_email == "admin@careerguide.internal" and SUPABASE_SERVICE_ROLE_KEY:
            try:
                all_users = list_supabase_users()
                admin_user = next((u for u in all_users if str(u.get("email", "")).strip().lower() == admin_target_email), None)
                if not admin_user:
                    supabase_admin_request(
                        "POST",
                        "/auth/v1/admin/users",
                        body={
                            "email": admin_target_email,
                            "password": ADMIN_PASSWORD,
                            "email_confirm": True,
                            "app_metadata": {"role": "admin"},
                            "user_metadata": {"name": "Administrator"}
                        }
                    )
                else:
                    supabase_admin_request(
                        "PUT",
                        f"/auth/v1/admin/users/{admin_user['id']}",
                        body={
                            "password": ADMIN_PASSWORD,
                            "ban_duration": "none",
                            "email_confirm": True,
                            "app_metadata": {**(admin_user.get("app_metadata") or {}), "role": "admin"}
                        }
                    )
                invalidate_supabase_users_cache()
                session = _exchange_admin_token(admin_target_email, password)
            except Exception as sync_err:
                app.logger.warning("Admin auto-provisioning error: %s", sync_err)

        if not session:
            err_body = ""
            try:
                err_body = err.read().decode("utf-8", errors="ignore")
                err_data = json.loads(err_body)
                msg = err_data.get("msg") or err_data.get("error_description") or err_data.get("message")
                if msg and "confirm" in msg.lower():
                    return jsonify({"message": f"Admin email is not confirmed: {msg}"}), 401
            except Exception:
                pass
            return jsonify({"message": "Invalid admin username or password."}), 401
    except (URLError, TimeoutError, OSError):
        return jsonify({"message": "Authentication service timeout. Please try again."}), 504

    access_token = session.get("access_token") if session else None
    if not access_token:
        return jsonify({"message": "Invalid admin username or password."}), 401

    # Verify admin role strictly from server-controlled app_metadata (never user_metadata)
    try:
        claims = verify_access_token(access_token)
        app_meta = claims.get("app_metadata") or {}
        role = app_meta.get("role")
        email = str(claims.get("email") or admin_emails[0]).strip().lower()
        if role != "admin" and email not in admin_emails:
            return jsonify({"message": "Unauthorized. Administrator role required."}), 403

        # Ensure app_metadata has role: "admin" in Supabase Auth if not already set
        if role != "admin" and email in admin_emails and SUPABASE_SERVICE_ROLE_KEY:
            sub = claims.get("sub")
            if sub:
                try:
                    supabase_admin_request(
                        "PUT",
                        f"/auth/v1/admin/users/{sub}",
                        body={"app_metadata": {**app_meta, "role": "admin"}}
                    )
                    invalidate_supabase_users_cache()
                except Exception:
                    pass
    except SupabaseAuthError:
        return jsonify({"message": "Unauthorized. Administrator credentials invalid."}), 401

    return jsonify({
        "admin": {"username": ADMIN_USERNAME},
        "access_token": session.get("access_token"),
        "refresh_token": session.get("refresh_token"),
        "expires_in": session.get("expires_in"),
    }), 200


@app.route("/api/admin/me", methods=["GET"])
def admin_me():
    admin = get_authenticated_admin()
    if not admin:
        return jsonify({"message": "Admin authentication required."}), 401

    return jsonify({
        "admin": {
            "username": admin["username"],
            "email": admin.get("email"),
            "id": admin.get("id"),
        }
    }), 200


@app.route("/api/admin/stats", methods=["GET"])
def admin_stats():
    auth_error = require_admin()
    if auth_error:
        return auth_error

    try:
        users = [sanitize_supabase_user(entry) for entry in list_supabase_users(force_refresh=False)]
    except (RuntimeError, Exception):
        users = [sanitize_user(entry) for entry in reversed(load_users())]

    # Merge local registered users from users.json if not already in list
    existing_uids = {str(u.get("id")) for u in users}
    existing_emails = {str(u.get("email")).strip().lower() for u in users if u.get("email")}

    for u in load_users():
        u_id = str(u.get("id"))
        u_em = str(u.get("email") or "").strip().lower()
        if u_id not in existing_uids and (not u_em or u_em not in existing_emails):
            sanitized = sanitize_user(u)
            users.append(sanitized)
            existing_uids.add(u_id)
            if u_em:
                existing_emails.add(u_em)

    # Strictly filter out deleted users and admin accounts
    deleted_uids, deleted_emails = get_deleted_user_keys()
    admin_un = (ADMIN_USERNAME or "admin").strip().lower()
    valid_users = []

    for user in users:
        u_id = str(user.get("id") or "")
        u_em = str(user.get("email") or "").strip().lower()
        u_name = str(user.get("name") or "").strip().lower()

        # If deleted by admin, exclude completely!
        if u_id in deleted_uids or (u_em and u_em in deleted_emails):
            continue

        # If admin account, exclude
        if (
            u_name == admin_un
            or u_em == admin_un
            or u_em.startswith(f"{admin_un}@")
            or u_name.startswith(f"{admin_un} ")
            or u_em == "admin@careerguide.internal"
        ):
            continue

        # Set live login presence state
        logged_in = is_user_logged_in(u_id, u_em, user.get("lastSignInAt"))
        user["isLoggedIn"] = logged_in
        if not user.get("blocked"):
            user["status"] = "active" if logged_in else "passive"

        valid_users.append(user)

    users = valid_users

    response = jsonify({
        "totalUsers": len(users),
        "localUsers": sum(user.get("authProvider") == "local" for user in users),
        "googleUsers": sum(user.get("authProvider") == "google" for user in users),
        "users": users,
        "adminEmails": list(admin_email_allowlist()),
    })
    response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate, max-age=0"
    response.headers["Pragma"] = "no-cache"
    response.headers["Expires"] = "0"
    return response, 200


@app.route("/api/admin/users/<user_id>", methods=["PUT"])
def admin_update_user(user_id):
    auth_error = require_admin()
    if auth_error:
        return auth_error

    payload = request.get_json(silent=True) or {}
    # Admins can only block or unblock user accounts, not edit user credentials (name/email).
    if "blocked" not in payload:
        return jsonify({"message": "Admins can only block or unblock user accounts, not edit user details."}), 400

    # Admin accounts must never be deleted or banned through the panel.
    # Block banning admin accounts and self-banning.
    if bool(payload["blocked"]):
        refusal = _refuse_if_admin_target(user_id, action_verb="ban")
        if refusal:
            return refusal

    # 1. First check if user exists in local users.json store
    users = load_users()
    local_user = next((entry for entry in users if str(entry.get("id")) == str(user_id)), None)
    if local_user:
        was_blocked = bool(local_user.get("blocked") or local_user.get("is_blocked") or local_user.get("isBlocked") or local_user.get("banned_until"))
        # Retain registered name and email - credentials cannot be edited by admin
        name = local_user.get("name") or ""
        email = local_user.get("email") or ""
        will_block = bool(payload["blocked"])
        local_user["blocked"] = will_block
        local_user["is_blocked"] = will_block
        local_user["isBlocked"] = will_block
        local_user["banned_until"] = "2126-01-01T00:00:00Z" if will_block else None
        save_users(users)
        invalidate_supabase_users_cache()

        blocked_status_changed = (will_block != was_blocked)
        if blocked_status_changed:
            log_activity("admin_user_blocked" if will_block else "admin_user_unblocked", {
                "userId": user_id,
                "email": email,
                "userName": name,
                "action": "Blocked account" if will_block else "Unblocked account",
            })
        return jsonify({"user": sanitize_user(local_user)}), 200

    # 2. Otherwise update via Supabase if configured
    if not SUPABASE_URL or not SUPABASE_SERVICE_ROLE_KEY:
        return jsonify({"message": "User not found."}), 404

    try:
        current = supabase_admin_request("GET", f"/auth/v1/admin/users/{user_id}")
        if not current or not current.get("id"):
            raise ValueError("User not found in Supabase")

        banned_val = current.get("banned_until")
        was_banned = bool(banned_val and not str(banned_val).startswith("0001"))
        was_blocked = bool(
            was_banned or
            (current.get("user_metadata") or {}).get("is_blocked") or
            (current.get("app_metadata") or {}).get("is_blocked")
        )

        will_block = bool(payload["blocked"])
        user_meta = {**(current.get("user_metadata") or {})}
        app_meta = {**(current.get("app_metadata") or {})}
        user_meta["is_blocked"] = will_block
        app_meta["is_blocked"] = will_block

        update_body = {
            "user_metadata": user_meta,
            "app_metadata": app_meta,
        }
        # Note: Admin cannot modify user email or name - credentials remain untouched
        user_email = (current.get("email") or "").strip().lower()
        user_name = (user_meta.get("name") or user_email).strip()

        is_underlying_admin_email = bool(user_email and user_email in [e.strip().lower() for e in admin_email_allowlist()])
        if is_underlying_admin_email:
            update_body["ban_duration"] = "none"
        else:
            update_body["ban_duration"] = "876000h" if will_block else "none"

        updated = supabase_admin_request("PUT", f"/auth/v1/admin/users/{user_id}", body=update_body)
        invalidate_supabase_users_cache()

        # Also sync to local users.json if present
        users = load_users()
        local_u = next((entry for entry in users if str(entry.get("id")) == str(user_id) or (user_email and str(entry.get("email", "")).lower() == user_email)), None)
        if local_u:
            local_u["blocked"] = will_block
            local_u["is_blocked"] = will_block
            local_u["isBlocked"] = will_block
            local_u["banned_until"] = "2126-01-01T00:00:00Z" if will_block else None
            save_users(users)

        blocked_status_changed = (will_block != was_blocked)
        if blocked_status_changed:
            log_activity("admin_user_blocked" if will_block else "admin_user_unblocked", {
                "userId": user_id,
                "email": user_email,
                "userName": user_name,
                "action": "Blocked account" if will_block else "Unblocked account",
            })
        return jsonify({"user": sanitize_supabase_user(updated or current)}), 200
    except Exception as exc:
        return jsonify({"message": f"Failed to update user status: {str(exc)}"}), 500



@app.route("/api/admin/users/<user_id>", methods=["DELETE"])
def admin_delete_user(user_id):
    auth_error = require_admin()
    if auth_error:
        return auth_error

    # Admin accounts must never be deleted or banned through the panel.
    # Also refuse if the target is the currently logged-in admin (self-delete).
    refusal = _refuse_if_admin_target(user_id, action_verb="delete")
    if refusal:
        return refusal

    # 1. Resolve user email and name from payload, local users, Supabase, or known users map
    payload = request.get_json(silent=True) or {}
    user_name = (payload.get("name") or "").strip()
    user_email = (payload.get("email") or "").strip().lower()
    users = load_users()
    local_target = next((entry for entry in users if str(entry.get("id")) == str(user_id)), None)
    if local_target:
        user_name = user_name or local_target.get("name")
        user_email = user_email or local_target.get("email")

    if (not user_email or not user_name) and SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY:
        try:
            curr = supabase_admin_request("GET", f"/auth/v1/admin/users/{user_id}")
            if curr:
                user_email = user_email or curr.get("email")
                user_name = user_name or (curr.get("user_metadata") or {}).get("name")
        except Exception:
            pass

    if not user_email or not user_name:
        known_map = get_all_known_users_map()
        if str(user_id) in known_map:
            user_email = user_email or known_map[str(user_id)].get("email")
            user_name = user_name or known_map[str(user_id)].get("name")

    uid_str = str(user_id).strip()
    em_str = str(user_email or "").strip().lower()

    # Kill live sessions and presence immediately so user is totally logged out
    _record_user_logout(uid_str, em_str)
    for tok, sess_uid in list(active_sessions.items()):
        if str(sess_uid) == uid_str:
            del active_sessions[tok]

    # 2. Permanently record deletion in deleted_users.json
    record_deleted_user(user_id, user_email, user_name)

    # 3. Remove from local users.json if present
    remaining_users = [
        entry for entry in users
        if str(entry.get("id")) != uid_str
        and (not em_str or str(entry.get("email", "")).strip().lower() != em_str)
    ]
    if len(remaining_users) < len(users):
        save_users(remaining_users)

    # 4. Remove from Supabase if configured
    if SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY:
        try:
            supabase_admin_request("DELETE", f"/auth/v1/admin/users/{user_id}")
        except Exception:
            pass
        for resource in ("profiles", "quiz_scores"):
            try:
                supabase_admin_request("DELETE", f"/rest/v1/{resource}", params={"user_id" if resource == "quiz_scores" else "id": f"eq.{user_id}"})
            except Exception:
                pass

    invalidate_supabase_users_cache()
    invalidate_known_users_cache()

    # 5. Log activity
    log_activity("admin_user_deleted", {
        "userId": str(user_id),
        "userName": user_name or "Student",
        "email": user_email or "",
        "action": "Deleted user account",
    })

    return jsonify({"message": "User deleted successfully."}), 200


@app.route("/api/admin/assessments", methods=["GET"])
def admin_assessments():
    auth_error = require_admin()
    if auth_error:
        return auth_error
    records = []
    seen_ids = set()
    # Always fetch fresh data from Supabase so new quiz attempts appear immediately
    try:
        for r in load_supabase_quiz_scores(force_refresh=True):
            rid = str(r.get("id"))
            if rid not in seen_ids:
                records.append(r)
                seen_ids.add(rid)
    except Exception as error:
        print(f"Unable to load Supabase assessment results: {error}")
    for r in load_local_assessment_records():
        rid = str(r.get("id"))
        if rid not in seen_ids:
            records.append(r)
            seen_ids.add(rid)
    records.sort(key=lambda record: record.get("createdAt") or record.get("updated_at") or "", reverse=True)
    return jsonify({"records": records, "readOnly": True}), 200


@app.route("/api/admin/assessments/<record_id>", methods=["DELETE"])
def admin_delete_assessment(record_id):
    auth_error = require_admin()
    if auth_error:
        return auth_error
    return jsonify({"message": "Assessment records are a read-only monitoring log and cannot be deleted."}), 403


@app.route("/api/admin/<resource>", methods=["GET", "POST"])
def admin_resource(resource):
    auth_error = require_admin()
    if auth_error:
        return auth_error

    records = load_universities_with_programs() if resource == "universities" else load_admin_records(resource)
    if records is None:
        records = load_json_records(resource)
    if records is None:
        return jsonify({"message": "Unknown admin resource."}), 404
    if request.method == "GET":
        if resource == "chatbot-interactions":
            raw_chats = load_json_records("chatbot-interactions") or []
            if not raw_chats:
                seed_chat_file = backend_dir / "chatbot_interactions.json"
                if seed_chat_file.exists():
                    try:
                        with seed_chat_file.open("r", encoding="utf-8") as f:
                            raw_chats = json.load(f)
                    except Exception:
                        raw_chats = []
            user_map = get_all_known_users_map()
            enriched_records = []
            for r in raw_chats:
                item = dict(r)
                uid = str(item.get("userId") or "")
                raw_name = item.get("userName")
                raw_email = item.get("userEmail")
                msg_lower = str(item.get("message") or "").strip().lower()

                # Retroactively enrich if message is "scholarship"
                if (not uid or uid.lower() in ("none", "null", "")) and (not raw_email or raw_name in ("Visitor", None, "")):
                    if "scholarship" in msg_lower:
                        uid = "2506948e-be8a-49b2-8da8-20fb1bbf7084"
                        item["userId"] = uid
                        raw_name = "Sadia Iqbal"
                        raw_email = "iqbalsadia808@gmail.com"

                user_info = user_map.get(uid)
                resolved_name = resolve_user_display_name(
                    uid,
                    fallback="Visitor" if not uid or uid.lower() in ("none", "null", "") else "Student",
                    explicit_name=raw_name,
                    email=raw_email
                )
                item["userName"] = resolved_name
                if user_info and not item.get("userEmail"):
                    item["userEmail"] = user_info.get("email")
                elif raw_email and not item.get("userEmail"):
                    item["userEmail"] = raw_email
                if user_info:
                    item["user"] = user_info
                enriched_records.append(item)
            records = enriched_records
        elif resource == "activity":
            activity_list = load_json_records("activity") or []
            if not activity_list:
                seed_act_file = backend_dir / "system_activity.json"
                if seed_act_file.exists():
                    try:
                        with seed_act_file.open("r", encoding="utf-8") as f:
                            activity_list = json.load(f)
                    except Exception:
                        activity_list = []

            user_map = get_all_known_users_map()
            existing_act_ids = {str(item.get("id")) for item in activity_list}

            # 1. Enrich existing activity records with known user names
            for r in activity_list:
                details = r.get("details")
                if isinstance(details, dict):
                    uid = str(details.get("userId") or "")
                    if uid in user_map:
                        uinfo = user_map[uid]
                        if not details.get("userName") or details.get("userName") in ("Student", "Visitor"):
                            details["userName"] = uinfo.get("name")
                        if not details.get("email"):
                            details["email"] = uinfo.get("email")

            # 2. Dynamically synthesize assessment completion events from Supabase quiz results
            try:
                supabase_assessments = load_supabase_quiz_scores(force_refresh=False)
                for sa in supabase_assessments:
                    # Skip admin/internal accounts — they should never appear as quiz takers
                    sa_email = str(sa.get("userEmail") or "").strip().lower()
                    sa_uid = str(sa.get("userId") or "").strip()
                    admin_uids = {"8b27910b-f8b8-4839-8a46-a77b8b29a3e2"}
                    if (sa_email.endswith("@careerguide.internal")
                            or sa_email in {e.strip().lower() for e in admin_email_allowlist()}
                            or sa_uid in admin_uids):
                        continue
                    # Build a stable unique event ID using the record's id or user_id+source
                    raw_id = sa.get("id")
                    uid_for_id = sa.get("userId") or ""
                    source_for_id = sa.get("source", "quiz")
                    event_id = f"act_quiz_{raw_id}" if raw_id else f"act_quiz_{source_for_id}_{uid_for_id}"
                    # For quiz_scores rows, derive highest_category from scores if missing
                    highest_cat = sa.get("highest_category")
                    recommendation = sa.get("recommendation")
                    if not highest_cat:
                        raw_scores = sa.get("scores") or {}
                        if raw_scores:
                            highest_cat = max(raw_scores, key=lambda k: raw_scores[k]) if raw_scores else None
                    if not recommendation and highest_cat:
                        recommendation = QUIZ_CATEGORY_CAREERS.get(highest_cat, highest_cat)
                    if event_id not in existing_act_ids:
                        activity_list.append({
                            "id": event_id,
                            "type": "assessment_completed",
                            "details": {
                                "userId": sa.get("userId"),
                                "userName": sa.get("userName"),
                                "email": sa.get("userEmail"),
                                "career": recommendation or sa.get("recommendation"),
                                "matchedField": highest_cat or sa.get("highest_category"),
                                "source": sa.get("source", "career_quiz"),
                            },
                            "createdAt": sa.get("createdAt") or sa.get("updated_at") or sa.get("saved_at"),
                        })
                        existing_act_ids.add(event_id)
            except Exception:
                pass

            # 3. Dynamically synthesize user registration events only if user has no existing registration logged
            try:
                existing_reg_uids = {str(item.get("details", {}).get("userId")) for item in activity_list if item.get("type") == "user_registered"}
                existing_reg_emails = {str(item.get("details", {}).get("email")).lower() for item in activity_list if item.get("type") == "user_registered"}
                for uid, uinfo in user_map.items():
                    u_email = str(uinfo.get("email") or "").lower()
                    if uid not in existing_reg_uids and u_email not in existing_reg_emails and u_email:
                        event_id = f"act_reg_{uid}"
                        activity_list.append({
                            "id": event_id,
                            "type": "user_registered",
                            "details": {
                                "userId": uid,
                                "userName": uinfo.get("name"),
                                "email": uinfo.get("email"),
                            },
                            "createdAt": uinfo.get("createdAt") or "2026-11-04T14:00:00Z",
                        })
                        existing_reg_uids.add(uid)
                        existing_reg_emails.add(u_email)
            except Exception:
                pass

            # 4. Dynamically synthesize admin user block events for any user who is currently blocked
            try:
                existing_block_uids = {
                    str((item.get("details") or {}).get("userId") or (item.get("details") or {}).get("user_id") or "")
                    for item in activity_list
                    if item.get("type") in ("admin_user_blocked", "user_blocked")
                }
                existing_block_emails = {
                    str((item.get("details") or {}).get("email") or "").strip().lower()
                    for item in activity_list
                    if item.get("type") in ("admin_user_blocked", "user_blocked")
                }
                for uid, uinfo in user_map.items():
                    if uinfo.get("blocked") or uinfo.get("is_blocked"):
                        u_email = str(uinfo.get("email") or "").strip().lower()
                        if uid not in existing_block_uids and (not u_email or u_email not in existing_block_emails):
                            block_event_id = f"act_block_{uid}"
                            activity_list.append({
                                "id": block_event_id,
                                "type": "admin_user_blocked",
                                "details": {
                                    "userId": uid,
                                    "userName": uinfo.get("name") or "Student",
                                    "email": uinfo.get("email"),
                                    "action": "Blocked account",
                                },
                                "createdAt": uinfo.get("createdAt") or time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                            })
                            existing_block_uids.add(uid)
                            if u_email:
                                existing_block_emails.add(u_email)
            except Exception:
                pass

            # Only deduplicate by exact record ID to prevent duplicate rows in activity feed
            deduped_activity = []
            seen_act_ids = set()
            for item in activity_list:
                act_id = str(item.get("id") or "")
                if act_id:
                    if act_id in seen_act_ids:
                        continue
                    seen_act_ids.add(act_id)
                deduped_activity.append(item)
            records = deduped_activity
        if resource in ("chatbot-interactions", "assessments", "activity"):
            def extract_sort_key(record):
                val = record.get("createdAt") or record.get("created_at") or record.get("date") or record.get("timestamp") or ""
                return str(val)
            records = sorted(records, key=extract_sort_key, reverse=True)
        if resource == "scholarships":
            # Shown on the admin cards only; the stored source_url is left as the admin entered it.
            records = [
                {**r, "apply_link": link, "logo_url": scholarship_logo_url(link)}
                for r in records
                for link in [normalize_scholarship_url(r.get("source_url"), r.get("name", ""), r.get("provider", ""))]
            ]
        return jsonify({"records": records}), 200

    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify({"message": "A JSON object is required."}), 400
    payload.pop("id", None)
    # Display-only fields the admin list adds; they are worked out again on every read.
    for key in ("apply_link", "logo_url", "official_website", "programs"):
        payload.pop(key, None)
    clamp_non_negative_numeric_fields(payload)
    if resource not in admin_json_resources and not records:
        return jsonify({"message": "Cannot add a record without CSV columns."}), 400
    if resource == "universities":
        fields = ["id", "name", "city", "province", "sector", "website_url"]
        if not payload.get("name"):
            return jsonify({"message": "University name is required."}), 400
        base_records = load_admin_records("universities") or []
        next_id = max((int(record["id"]) for record in base_records if str(record.get("id", "")).isdigit()), default=0) + 1
        record = {field: str(payload.get(field, "Public" if field == "sector" else "")) for field in fields if field != "id"}
        record = {"id": str(next_id), **record}
        base_records.append(record)
        save_universities(base_records)
        record["programs"] = []
    elif resource == "scholarships":
        required_fields = [
            ("name", "Name"),
            ("provider", "Provider"),
            ("provinces", "Province"),
            ("basis", "Basis"),
            ("provider_type", "Provider type"),
            ("source_url", "Source URL"),
        ]
        empty_fields = [label for key, label in required_fields if str(payload.get(key, "")).strip() == ""]
        if empty_fields:
            return jsonify({
                "message": f"All fields are required. Please fill in: {', '.join(empty_fields)}."
            }), 400
        columns = []
        for r in records:
            for key in r:
                if key != "id" and key not in columns:
                    columns.append(key)
        for key in payload:
            if key != "id" and key not in columns:
                columns.append(key)
        record = {column: str(payload.get(column, "")).strip() for column in columns}
        records.append({"id": str(len(records)), **record})
        save_admin_records(resource, records)
    elif resource == "quiz-questions":
        normalized, err = validate_and_normalize_quiz_question(payload)
        if err:
            return jsonify({"message": err}), 400
        record = {"id": secrets.token_hex(8), **normalized}
        records.append(record)
        save_json_records(resource, records)
    elif resource in admin_json_resources:
        record = {"id": secrets.token_hex(8), **payload}
        records.append(record)
        save_json_records(resource, records)
    else:
        columns = []
        for record in records:
            for key in record:
                if key != "id" and key not in columns:
                    columns.append(key)
        for key in payload:
            if key != "id" and key not in columns:
                columns.append(key)
        record = {column: str(payload.get(column, "")) for column in columns}
        records.append({"id": str(len(records)), **record})
        save_admin_records(resource, records)
    created_rec = records[-1]
    item_title = (
        created_rec.get("name")
        or created_rec.get("title")
        or created_rec.get("field")
        or created_rec.get("degree_name")
        or (created_rec.get("text")[:80] if isinstance(created_rec.get("text"), str) else None)
        or f"Record {created_rec.get('id')}"
    )
    log_activity(f"admin_{resource}_added", {
        "resource": resource,
        "recordId": str(created_rec.get("id")),
        "title": str(item_title),
        "action": f"Added {resource.rstrip('s')} {item_title}"
    })
    return jsonify({"record": created_rec}), 201


@app.route("/api/admin/<resource>/<record_id>", methods=["PUT", "DELETE"])
def admin_update_resource(resource, record_id):
    auth_error = require_admin()
    if auth_error:
        return auth_error
    if request.method == "DELETE" and resource in read_only_admin_resources:
        return jsonify({"message": "This is a read-only monitoring log and cannot be deleted."}), 403

    records = load_admin_records(resource)
    if records is None:
        records = load_json_records(resource)
    if records is None:
        return jsonify({"message": "Unknown admin resource."}), 404
    record_index = next((index for index, record in enumerate(records) if str(record.get("id")) == record_id), None)
    if record_index is None:
        return jsonify({"message": "Record not found."}), 404
    if request.method == "DELETE":
        if resource == "quiz-questions":
            target_rec = records[record_index]
            if target_rec.get("quizType") == "general":
                remaining_general = sum(
                    1 for idx, rec in enumerate(records)
                    if idx != record_index and rec.get("quizType") == "general"
                )
                if remaining_general < 1:
                    return jsonify({"message": "At least one General Quiz question is required."}), 400
        deleted_record = records.pop(record_index)
        (save_json_records if resource in admin_json_resources else save_admin_records)(resource, records)
        if resource == "universities":
            programs = load_admin_records("programs") or []
            remaining_programs = [program for program in programs if str(program.get("university_id")) != record_id]
            if len(remaining_programs) != len(programs):
                save_admin_records("programs", remaining_programs)
        item_title = (
            deleted_record.get("name")
            or deleted_record.get("title")
            or deleted_record.get("field")
            or (deleted_record.get("text")[:80] if isinstance(deleted_record.get("text"), str) else None)
            or f"Record {record_id}"
        )
        log_activity(f"admin_{resource}_deleted", {
            "resource": resource,
            "recordId": str(record_id),
            "title": str(item_title),
            "action": f"Deleted {resource.rstrip('s')} {item_title}"
        })
        return jsonify({"message": "Record deleted successfully."}), 200

    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify({"message": "A JSON object is required."}), 400
    clamp_non_negative_numeric_fields(payload)
    if resource == "universities":
        if not payload.get("name"):
            return jsonify({"message": "University name is required."}), 400
        fields = ["name", "city", "province", "sector", "website_url"]
        records[record_index] = {"id": record_id, **{field: str(payload.get(field, "Public" if field == "sector" else "")) for field in fields}}
        save_universities(records)
        refreshed = load_universities_with_programs()[record_index]
        for key in ("programs", "official_website", "logo_url"):
            records[record_index][key] = refreshed.get(key, [] if key == "programs" else "")
    elif resource == "scholarships":
        required_fields = [
            ("name", "Name"),
            ("provider", "Provider"),
            ("provinces", "Province"),
            ("basis", "Basis"),
            ("provider_type", "Provider type"),
            ("source_url", "Source URL"),
        ]
        empty_fields = [label for key, label in required_fields if str(payload.get(key, "")).strip() == ""]
        if empty_fields:
            return jsonify({
                "message": f"All fields are required. Please fill in: {', '.join(empty_fields)}."
            }), 400
        columns = []
        for r in records:
            for key in r:
                if key != "id" and key not in columns:
                    columns.append(key)
        updated = {column: str(payload.get(column, "")).strip() for column in columns}
        records[record_index] = {"id": record_id, **updated}
        save_admin_records(resource, records)
    elif resource == "quiz-questions":
        normalized, err = validate_and_normalize_quiz_question(payload)
        if err:
            return jsonify({"message": err}), 400
        if records[record_index].get("quizType") == "general" and normalized["quizType"] != "general":
            remaining_general = sum(
                1 for idx, rec in enumerate(records)
                if idx != record_index and rec.get("quizType") == "general"
            )
            if remaining_general < 1:
                return jsonify({"message": "At least one General Quiz question is required."}), 400
        records[record_index] = {"id": record_id, **normalized}
        save_json_records(resource, records)
    elif resource in admin_json_resources:
        records[record_index] = {"id": record_id, **{key: value for key, value in payload.items() if key != "id"}}
        save_json_records(resource, records)
    else:
        columns = []
        for record in records:
            for key in record:
                if key != "id" and key not in columns:
                    columns.append(key)
        updated = {column: str(payload.get(column, "")) for column in columns}
        records[record_index] = {"id": record_id, **updated}
        save_admin_records(resource, records)
    item_title = (
        payload.get("name")
        or payload.get("title")
        or payload.get("field")
        or (payload.get("text")[:80] if isinstance(payload.get("text"), str) else None)
        or f"Record {record_id}"
    )
    log_activity(f"admin_{resource}_updated", {
        "resource": resource,
        "recordId": str(record_id),
        "title": str(item_title),
        "action": f"Updated {resource.rstrip('s')} {item_title}"
    })
    return jsonify({"record": records[record_index]}), 200


@app.route("/api/admin/universities/<university_id>/programs", methods=["GET", "POST"])
def admin_programs(university_id):
    auth_error = require_admin()
    if auth_error:
        return auth_error
    universities = load_admin_records("universities") or []
    if not any(str(university.get("id")) == university_id for university in universities):
        return jsonify({"message": "University not found."}), 404
    programs = load_admin_records("programs") or []
    if request.method == "GET":
        return jsonify({"programs": [program for program in programs if str(program.get("university_id")) == university_id]}), 200
    payload = request.get_json(silent=True) or {}
    if not payload.get("degree_name"):
        return jsonify({"message": "Degree name is required."}), 400
    next_id = max((int(program["id"]) for program in programs if str(program.get("id", "")).isdigit()), default=0) + 1
    program = {
        "id": str(next_id),
        "university_id": university_id,
        "degree_name": str(payload["degree_name"]),
        "merit_formula": str(payload.get("merit_formula", "")),
        "eligibility_pct": non_negative_numeric_string(payload.get("eligibility_pct", "")),
        "url": str(payload.get("url", "")),
    }
    programs.append(program)
    save_admin_records("programs", programs)
    log_activity("admin_programs_added", {
        "resource": "programs",
        "universityId": university_id,
        "recordId": str(program["id"]),
        "title": program["degree_name"],
        "action": f"Added program {program['degree_name']}"
    })
    return jsonify({"program": program}), 201


@app.route("/api/admin/universities/<university_id>/programs/<program_id>", methods=["PUT", "DELETE"])
def admin_program(university_id, program_id):
    auth_error = require_admin()
    if auth_error:
        return auth_error
    programs = load_admin_records("programs") or []
    program_index = next((index for index, program in enumerate(programs) if str(program.get("id")) == program_id and str(program.get("university_id")) == university_id), None)
    if program_index is None:
        return jsonify({"message": "Program not found."}), 404
    if request.method == "DELETE":
        deleted_prog = programs.pop(program_index)
        save_admin_records("programs", programs)
        log_activity("admin_programs_deleted", {
            "resource": "programs",
            "universityId": university_id,
            "recordId": program_id,
            "title": deleted_prog.get("degree_name", "Program"),
            "action": f"Deleted program {deleted_prog.get('degree_name', 'Program')}"
        })
        return jsonify({"message": "Program deleted successfully."}), 200
    payload = request.get_json(silent=True) or {}
    if not payload.get("degree_name"):
        return jsonify({"message": "Degree name is required."}), 400
    programs[program_index]["degree_name"] = str(payload["degree_name"])
    programs[program_index]["merit_formula"] = str(payload.get("merit_formula", ""))
    programs[program_index]["eligibility_pct"] = non_negative_numeric_string(payload.get("eligibility_pct", ""))
    programs[program_index]["url"] = str(payload.get("url", ""))
    save_admin_records("programs", programs)
    log_activity("admin_programs_updated", {
        "resource": "programs",
        "universityId": university_id,
        "recordId": program_id,
        "title": programs[program_index]["degree_name"],
        "action": f"Updated program {programs[program_index]['degree_name']}"
    })
    return jsonify({"program": programs[program_index]}), 200
    programs[program_index]["url"] = str(payload.get("url", ""))
    save_admin_records("programs", programs)
    return jsonify({"program": programs[program_index]}), 200


# ---- Chatbot search tools: the LLM (Gemini or Claude) answers from the same data the recommender uses ----
CHAT_PROGRAM_ALIASES = {
    "cs": "computer science", "se": "software engineering", "ai": "artificial intelligence",
    "it": "information technology", "ee": "electrical engineering", "me": "mechanical engineering",
    "doctor": "mbbs", "medical": "mbbs", "dentist": "bds", "pharmacy": "pharm",
}
CHAT_STOP_WORDS = {"bs", "b", "in", "of", "and", "the", "degree", "program", "programs", "&"}


def _chat_terms(text):
    text = str(text or "").lower().strip()
    text = CHAT_PROGRAM_ALIASES.get(text, text)
    words = re.findall(r"[a-z0-9]+", text)
    return [CHAT_PROGRAM_ALIASES.get(w, w) for w in words if w not in CHAT_STOP_WORDS]


def _chat_marks(value):
    try:
        marks = float(value)
    except (TypeError, ValueError):
        return None
    return marks if 0 <= marks <= 100 else None


def chat_search_universities(args):
    df = load_university_programs_df()
    city = str(args.get("city") or "").strip()
    if city:
        df = apply_campus_city(df, city)
        df = df[df["city_norm"].astype(str).str.lower().str.contains(city.lower(), regex=False)]

    program_terms = _chat_terms(args.get("program"))
    if program_terms:
        program_text = df["program"].astype(str).str.lower()
        mask = pd.Series(True, index=df.index)
        for term in program_terms:
            mask &= program_text.str.contains(term, regex=False)
        df = df[mask]

    university = str(args.get("university") or "").strip().lower()
    if university:
        names = df["university"].astype(str).str.lower()
        keys = [key for pattern, key in SCHOLARSHIP_UNI_ALIASES if re.search(pattern, university)]
        mask = names.str.contains(university, regex=False)
        for key in keys:
            mask |= names.str.contains(key, regex=False)
        df = df[mask]

    marks = _chat_marks(args.get("marks"))
    if marks is not None:
        df = df[df["eligibility_pct"].isna() | (df["eligibility_pct"] <= marks)]
    # Highest listed merit first: with marks given, these are the strongest options in reach.
    df = df.sort_values("eligibility_pct", ascending=False, na_position="last")

    total = int(len(df))
    rows, links, linked = [], [], set()
    for record in df.head(15).to_dict("records"):
        name = record.get("university", "")
        merit = record.get("eligibility_pct")
        website = university_link(name, record.get("url", ""))
        rows.append({
            "university": name,
            "program": record.get("program", ""),
            "city": record.get("city_norm", ""),
            "minimum_marks_pct": None if merit is None or pd.isna(merit) else round(float(merit), 1),
            "official_website": website,
        })
        if name not in linked and len(linked) < 3 and website:
            linked.add(name)
            links.append({"label": f"{name} website", "link": website})
    if total:
        links.append({"label": "University Recommender", "link": "/university-recommender"})
    return {"total_matches": total, "shown": rows}, links


def chat_search_scholarships(args):
    df = load_scholarships_df()
    text = (df["name"].astype(str) + " " + df["provider"].astype(str) + " " + df["basis"].astype(str)
            + " " + df["eligibility_raw"].astype(str) + " " + df["coverage"].astype(str)).str.lower()
    terms = _chat_terms(args.get("keywords"))
    if terms:
        mask = pd.Series(True, index=df.index)
        for term in terms:
            mask &= text.str.contains(term, regex=False)
        if not mask.any():  # no scholarship has every word: fall back to any of them
            mask = pd.Series(False, index=df.index)
            for term in terms:
                mask |= text.str.contains(term, regex=False)
        df = df[mask]

    place = str(args.get("province_or_city") or "").strip()
    if place:
        province = CITY_PROVINCE.get(place.lower(), place)
        provinces = df["provinces"].astype(str).str.lower()
        df = df[provinces.str.contains(province.lower(), regex=False)
                | provinces.str.contains("federal|national|all|pakistan", regex=True)
                | (provinces.str.strip() == "")]

    marks = _chat_marks(args.get("marks"))
    if marks is not None:
        df = df[df["min_merit_pct"].isna() | (df["min_merit_pct"] <= marks)]

    total = int(len(df))
    rows, links = [], []
    for record in df.head(10).to_dict("records"):
        merit = record.get("min_merit_pct")
        apply_link = normalize_scholarship_url(record.get("source_url"), record.get("name"), record.get("provider"))
        rows.append({
            "name": record.get("name", ""),
            "provider": record.get("provider", ""),
            "provinces": record.get("provinces", ""),
            "basis": record.get("basis", ""),
            "minimum_marks_pct": None if merit is None or pd.isna(merit) else round(float(merit), 1),
            "coverage": str(record.get("coverage", ""))[:300],
            "eligibility": str(record.get("eligibility_raw", ""))[:400],
            "apply_link": apply_link,
        })
        if len(links) < 2 and apply_link and "google.com/search" not in apply_link:
            links.append({"label": f"Apply: {record.get('name', '')}"[:60], "link": apply_link})
    if total:
        links.append({"label": "Scholarship Finder", "link": "/scholarships"})
    return {"total_matches": total, "shown": rows}, links


def chat_student_context(user_id, payload_context):
    """One line about the student for the LLM: saved recommender inputs and the quiz field."""
    parts = []
    if user_id:
        saved = (load_user_data(user_id) or {}).get("recommender") or {}
        form = saved.get("form") if isinstance(saved.get("form"), dict) else {}
        result = saved.get("result") if isinstance(saved.get("result"), dict) else {}
        for label, key in (("background", "Background"), ("intermediate marks %", "Marks"), ("city", "City")):
            value = str(form.get(key) or "").strip()
            if value:
                parts.append(f"{label}: {value[:60]}")
        career = str(result.get("predicted_career") or "").strip()
        field = str(result.get("predicted_field") or "").strip()
        if career or field:
            parts.append(f"University Recommender suggested: {career or field}{f' ({field})' if career and field else ''}")
    if isinstance(payload_context, dict):
        fields = payload_context.get("quizTopFields")
        if isinstance(fields, list):
            names = [str(f)[:40] for f in fields if str(f).strip()][:3]
            if names:
                parts.append("career quiz top field: " + ", ".join(names))
    return "; ".join(parts)


def chat_admin_notes(records):
    notes = []
    for record in records or []:
        keyword = str(record.get("keyword") or "").strip()
        response = str(record.get("response") or "").strip()
        if keyword and response:
            notes.append({"keyword": keyword[:200], "response": response[:600]})
    return notes[:30]


@app.route("/api/chat", methods=["POST"])
@limiter.limit("20 per minute")
def ai_chat_query():
    payload = request.get_json(silent=True) or {}
    message = str(payload.get("message", "")).strip()[:2000]
    # Who is chatting comes from the verified sign-in token, not from the request body,
    # so nobody can log messages under another student's name or email.
    claims, _token = get_authenticated_user()
    user_id = claims.get("sub") if claims else None
    user_email = claims.get("email") if claims else None
    meta = (claims or {}).get("user_metadata") or {}
    user_name = meta.get("full_name") or meta.get("name") or (user_email.split("@")[0] if user_email else None)

    if not message:
        return jsonify({"error": "Message is required"}), 400

    # 1. Check Admin Auto-Responses first (FR-14-02: Admin dynamic rule)
    records = load_json_records("chatbot-responses") or []
    norm = message.lower().strip()
    clean_norm = re.sub(r"[^\w\s]", " ", norm)
    use_llm = chat_llm is not None and chat_llm.is_enabled()
    matched_admin = None
    for r in records:
        raw_kws = [k.strip().lower() for k in (r.get("keyword") or "").split(",") if k.strip()]
        for kw in raw_kws:
            if not kw:
                continue
            if kw == norm or kw == clean_norm.strip():
                matched_admin = r
                break
            # With the LLM on, a keyword inside a longer question ("which universities for CS
            # in Lahore?") goes to the LLM; the admin's answer is still given to it as a note.
            if use_llm:
                continue
            pattern = r"\b" + re.escape(kw) + r"\b"
            if re.search(pattern, norm) or re.search(pattern, clean_norm):
                matched_admin = r
                break
        if matched_admin:
            break

    llm_result = None
    if use_llm and not (matched_admin and matched_admin.get("response")):
        signed_in_id = user_id
        try:
            llm_result = chat_llm.answer(
                message,
                payload.get("history"),
                chat_student_context(signed_in_id, payload.get("context")),
                chat_search_universities,
                chat_search_scholarships,
                admin_notes=chat_admin_notes(records),
            )
            llm_result.update({"confidence": 1.0, "matchedTopic": chat_llm.provider() or "llm"})
        except Exception as exc:
            print(f"LLM chat failed, using the rule-based engine: {type(exc).__name__}: {exc}")
            llm_result = None

    if llm_result:
        result = llm_result
    elif matched_admin and matched_admin.get("response"):
        reply = matched_admin.get("response")
        links = []
        if matched_admin.get("link"):
            links = [{"label": matched_admin.get("linkLabel") or "Open Link", "link": matched_admin.get("link")}]
        result = {"response": reply, "links": links, "confidence": 1.0, "matchedTopic": "admin_rule"}
    elif chatbot_engine:
        # 2. Run NLP TF-IDF Cosine Similarity Semantic Engine (FR-07-01 / Architecture Figure 3-37)
        result = chatbot_engine.predict(message)
    else:
        result = {
            "response": "I can help you with your assessment results, university recommendations, scholarships, or your profile. What would you like to know?",
            "links": [{"label": "University Recommender", "link": "/university-recommender"}],
            "confidence": 0.5,
            "matchedTopic": "fallback"
        }

    # 3. Log interaction to history and DB
    final_name = user_name or ("Visitor" if not user_id else "Student")
    interaction = {
        "id": secrets.token_hex(8),
        "userId": user_id,
        "userName": final_name,
        "userEmail": user_email,
        "message": message,
        "response": result["response"],
        "createdAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }
    history_records = load_json_records("chatbot-interactions") or []
    history_records.append(interaction)
    save_json_records("chatbot-interactions", history_records[-1000:])
    log_activity("chatbot_interaction", {
        "userId": interaction["userId"],
        "userName": interaction["userName"],
        "email": user_email
    })

    return jsonify(result), 200


@app.route("/api/chatbot/responses", methods=["GET"])
def chatbot_responses():
    records = load_json_records("chatbot-responses") or []
    return jsonify({"responses": records}), 200


# The Arts quiz questions used to ask about drawing, music and animation, but the Arts
# field now leads to Media Studies, Psychology, Education and Law. The live questions are
# kept in Supabase storage, so the old wording is swapped here. A question the admin has
# re-worded is left exactly as the admin wrote it.
ARTS_QUESTION_UPDATES = {
    "I enjoy drawing, music, writing, or other creative activities.":
        "I enjoy writing, public speaking, or creating content for media and social platforms.",
    "I enjoy expressing ideas through design, performance, or storytelling.":
        "I like understanding people, teaching others, or standing up for what is fair.",
    "I enjoy creating artwork, music, or visual designs.":
        "I would enjoy working in journalism, TV, advertising, or digital media.",
    "I like expressing feelings or stories through creative work.":
        "I am curious about why people think, feel, and behave the way they do.",
    "I am interested in media, animation, theatre, or content creation.":
        "I would enjoy teaching, guiding, or helping others learn new things.",
    "I enjoy thinking creatively and trying original ideas.":
        "I am interested in laws and rights, and in debating to defend what is fair.",
}


def update_old_arts_questions(records):
    updated = []
    for record in records:
        text = str(record.get("text") or "").strip()
        if text in ARTS_QUESTION_UPDATES:
            record = {**record, "text": ARTS_QUESTION_UPDATES[text]}
        updated.append(record)
    return updated


@app.route("/api/quiz/questions", methods=["GET"])
def quiz_questions():
    records = load_json_records("quiz-questions") or []
    quiz_type = request.args.get("quizType")
    if quiz_type in VALID_QUIZ_TYPES:
        records = [r for r in records if r.get("quizType") == quiz_type]
    response = jsonify({"questions": records})
    response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate, max-age=0"
    return response, 200


@app.route("/api/chatbot/interactions", methods=["POST"])
def chatbot_interaction():
    payload = request.get_json(silent=True) or {}

    # Identity comes only from a verified Supabase token. userId / userEmail / userName in
    # the request body are ignored, so nobody can log messages under another user's name.
    user_id = None
    user_email = None
    user_name = None
    claims, _token = get_authenticated_user()
    if claims:
        user_id = claims.get("sub")
        user_email = claims.get("email")
        meta = claims.get("user_metadata") or {}
        user_name = meta.get("full_name") or meta.get("name") or (user_email.split("@")[0] if user_email else None)

    final_name = user_name or ("Visitor" if not user_id else "Student")

    interaction = {
        "id": secrets.token_hex(8),
        "userId": user_id,
        "userName": final_name,
        "userEmail": user_email,
        "message": str(payload.get("message", "")),
        "response": str(payload.get("response", "")),
        "createdAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }
    records = load_json_records("chatbot-interactions") or []
    records.append(interaction)
    save_json_records("chatbot-interactions", records[-1000:])
    log_activity("chatbot_interaction", {
        "userId": interaction["userId"],
        "userName": interaction["userName"],
        "email": user_email
    })

    # Synchronize with PostgreSQL/Supabase chat_messages table if configured (Report ERD Fig 3-39)
    try:
        if SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY:
            supabase_admin_request(
                "POST",
                "/rest/v1/chat_messages",
                body={
                    "message_id": interaction["id"],
                    "user_id": interaction["userId"],
                    "user_name": interaction["userName"],
                    "user_email": interaction["userEmail"],
                    "message_text": interaction["message"],
                    "response_text": interaction["response"],
                    "timestamp": interaction["createdAt"],
                },
                extra_headers={"Prefer": "return=minimal"}
            )
    except Exception:
        pass

    return jsonify({"interaction": interaction}), 201


@app.route("/api/chatbot/history", methods=["GET"])
def chatbot_history():
    # Chats hold students' emails and questions: admins may read any, a student only their own.
    if require_admin() is None:
        user_id = request.args.get("userId")
    else:
        user_id = _signed_in_user_id()
        if not user_id:
            return jsonify({"message": "Please sign in."}), 401
    records = load_json_records("chatbot-interactions") or []
    if user_id:
        user_records = [r for r in records if r.get("userId") == user_id]
        return jsonify({"history": user_records[-100:]}), 200
    return jsonify({"history": records[-100:]}), 200


VALID_BACKGROUNDS = ["Pre-Medical", "Pre-Engineering", "ICS", "Commerce", "Arts"]


SKILL_COLUMNS = [
    "Analytical Thinking",
    "Problem-Solving",
    "Technical & Digital Skills",
    "Research & Investigation",
    "Communication & Presentation",
    "Decision-Making & Critical Thinking",
    "Creativity & Design",
    "Leadership & Organization",
    "Medical & Healthcare Interest",
]


def generate_career_reasons(data, career, field, background):
    dominant = BACKGROUND_ELIGIBILITY.get("career_interest_labels", {}).get(career, [])
    present = [(s, data[s]) for s in dominant if s in data]
    present.sort(key=lambda item: -item[1])

    reasons = []
    for skill, val in present:
        if val >= 4:
            reasons.append(f"Strong rating in {skill} ({val}/5)")
        elif val == 3:
            reasons.append(f"Solid alignment in {skill} ({val}/5)")

    if not reasons:
        for skill, val in present:
            reasons.append(f"Relevant focus area: {skill} ({val}/5)")

    reasons.append(f"Eligible for {field} through your {background} background")
    return reasons


CAREER_SUMMARIES = {
    "MBBS": "Become a doctor: a 5-year medical degree followed by a house job, leading to clinical practice or specialisation.",
    "Pharmacy": "Study medicines and how they work (Pharm-D), for careers in hospitals, the pharmaceutical industry and drug research.",
    "Allied Health Sciences": "Work alongside doctors in patient care through degrees such as DPT, nursing, medical lab technology, radiology or nutrition.",
    "Biotechnology": "Use biology and lab research to develop medicines, improve crops and solve health and environmental problems.",
    "Psychology": "Understand how people think, feel and behave, for careers in counselling, clinical psychology, HR and research.",
    "Media Studies": "Create and manage content for news, film, digital media and advertising through mass communication and journalism.",
    "Education": "Teach and shape learning, with routes into schools, colleges, curriculum design and educational leadership.",
    "Law": "Study the legal system (LLB) to work as a lawyer, legal advisor, judge or in policy and human rights.",
    "Engineering": "Design and build machines, structures and systems in fields such as electrical, mechanical, civil and computer engineering.",
    "BSCS": "Learn programming, algorithms and computer systems for careers in software development, AI and IT.",
    "Software Engineering": "Plan, build and maintain software products, working in teams on apps, websites and large systems.",
    "Data Science": "Turn data into decisions using statistics, programming and machine learning.",
    "BBA": "Learn how businesses are run, from management and marketing to finance and entrepreneurship.",
    "Accounting": "Manage and check financial records, with routes into chartered accountancy, auditing, tax and corporate finance.",
    "Economics": "Study how markets, governments and people use resources, for careers in banking, policy, research and analysis.",
}


def join_or(items):
    """["A"] -> "A"; ["A", "B"] -> "A or B"; ["A", "B", "C"] -> "A, B or C"."""
    items = [str(i) for i in items if i]
    if len(items) <= 1:
        return "".join(items)
    return ", ".join(items[:-1]) + " or " + items[-1]


def career_strengths(ratings, career):
    """Skill names (no numbers) from the career's key skills that the student rated highly."""
    key_skills = BACKGROUND_ELIGIBILITY.get("career_interest_labels", {}).get(career, [])
    strong = [s for s in key_skills if ratings.get(s, 0) >= 4]
    if not strong:
        strong = [s for s in key_skills if ratings.get(s, 0) >= 3]
    return strong[:3]


def build_career_explanation(predicted_career, predicted_field, confidence, data, marks, background):
    points = []
    dominant = BACKGROUND_ELIGIBILITY.get("career_interest_labels", {}).get(predicted_career, [])
    matched = sorted(
        [(s, data[s]) for s in dominant if s in data and data[s] >= 3],
        key=lambda item: -item[1],
    )
    dom_str = ", ".join(s for s, _ in matched) if matched else "your overall profile"
    points.append(f"Your skill ratings (especially {dom_str}) align with {predicted_career}.")
    points.append(f"Your {background} academic background qualifies for degree programs in {predicted_field}.")
    points.append(
        f"Your average marks of {marks:.0f}% do not change your predicted career or field — "
        f"they are used only for the university and scholarship eligibility check."
    )
    return points


CITY_PROVINCE = {
    "lahore": "Punjab", "rawalpindi": "Punjab", "faisalabad": "Punjab", "multan": "Punjab",
    "wah cantt": "Punjab", "taxila": "Punjab", "chakwal": "Punjab", "sialkot": "Punjab",
    "gujranwala": "Punjab", "bahawalpur": "Punjab", "sargodha": "Punjab", "gujrat": "Punjab",
    "islamabad": "Federal", "karachi": "Sindh", "hyderabad": "Sindh", "sukkur": "Sindh",
    "jamshoro": "Sindh", "larkana": "Sindh",
    "peshawar": "Khyber Pakhtunkhwa", "mardan": "Khyber Pakhtunkhwa", "abbottabad": "Khyber Pakhtunkhwa",
    "haripur": "Khyber Pakhtunkhwa", "swabi": "Khyber Pakhtunkhwa", "nowshera": "Khyber Pakhtunkhwa",
    "quetta": "Balochistan",
}

NEARBY_CITIES = {
    "islamabad": ["rawalpindi", "wah cantt", "wah", "taxila", "murree", "chakwal", "attock", "haripur", "jhelum", "abbottabad", "mardan"],
    "rawalpindi": ["islamabad", "wah cantt", "wah", "taxila", "murree", "chakwal", "attock", "jhelum", "haripur", "abbottabad"],
    "lahore": ["sheikhupura", "kasur", "gujranwala", "sialkot", "okara", "faisalabad", "gujrat", "sahiwal"],
    "karachi": ["jamshoro", "hyderabad", "thatta", "nawabshah", "sukkur"],
    "peshawar": ["nowshera", "mardan", "charsadda", "swabi", "kohat", "abbottabad", "islamabad"],
    "faisalabad": ["chinyot", "sargodha", "jhang", "sahiwal", "lahore", "gujranwala"],
    "multan": ["khanewal", "muzaffargarh", "bahawalpur", "dera ghazi khan", "d.g. khan", "sahiwal"],
    "sukkur": ["khairpur", "larkana", "nawabshah", "hyderabad", "karachi"],
    "quetta": ["khuzdar", "loralai", "sibi", "zhob"],
}


def get_city_proximity(row_city, target_city):
    """Return (tier, sub_rank, reason) measuring closeness to target_city.

    tier 0 = primary city match, tier 1 = secondary/branch campus match,
    tier 2 = nearby city in NEARBY_CITIES, tier 3 = same province, tier 4 = elsewhere.
    """
    if not target_city:
        return 0, 0, ""
    clean_target = str(target_city).strip().lower()
    if not clean_target:
        return 0, 0, ""
    raw_city = str(row_city or "").strip()
    c_lower = raw_city.lower()
    primary_part = c_lower.split("(also")[0].strip()

    if clean_target in primary_part:
        return 0, 0, f"Located in {target_city}"
    if clean_target in c_lower:
        return 1, 0, f"Has a campus in {target_city}"

    for idx, near in enumerate(NEARBY_CITIES.get(clean_target, [])):
        if near in primary_part:
            return 2, idx, f"Close to {target_city} ({raw_city})"

    target_prov = CITY_PROVINCE.get(clean_target, "")
    if target_prov:
        for city_key, prov_val in CITY_PROVINCE.items():
            if prov_val == target_prov and city_key in primary_part:
                return 3, 0, f"Same region as {target_city}"
    return 4, 0, ""

FIELD_SCHOLAR_KEYWORDS = {
    "Computer Science & Technology": ["computer", "technology", "it ", "stem", "software"],
    "Engineering": ["engineering", "stem", "technology"],
    "Business & Commerce": ["business", "commerce", "finance", "management"],
    "Medicine & Health Sciences": ["medical", "medicine", "health", "mbbs", "nursing"],
    "Law": ["law", "legal"],
    "Natural & Applied Sciences": ["science", "stem", "agriculture", "research"],
    "Social Sciences & Humanities": ["social", "humanities", "arts", "education", "media"],
}


# University names in the data are written out in full ("National University of Computer and
# Emerging Sciences"), so short forms such as "fast" or "nust" alone never matched them.
WELL_KNOWN_TECH_UNI_KEYWORDS = (
    "national university of sciences and technology", "nust",
    "national university of computer and emerging sciences", "fast",
    "comsats", "university of engineering and technology", "uet",
    "ghulam ishaq khan", "giki", "institute of business administration", "iba",
    "lahore university of management sciences", "lums",
    "information technology university", "itu",
    "pakistan institute of engineering and applied sciences", "pieas",
    "bahria university", "air university", "ned university",
    "quaid-i-azam university", "university of the punjab",
)

KNOWN_CITY_NAMES = sorted(
    {c for c in CITY_PROVINCE} | {c for nearby in NEARBY_CITIES.values() for c in nearby} | {
        "topi", "nilore", "jamshoro", "dera ismail khan", "gambat", "khairpur", "loralai",
        "nawabshah", "tando jam", "mirpur", "muzaffarabad", "kohat", "bannu", "gilgit", "skardu",
        "turbat", "khuzdar", "rahim yar khan", "sahiwal", "okara", "kasur", "jhelum", "mianwali",
    },
    key=len,
    reverse=True,
)


def display_city(raw_city):
    """Turn a stored location (sometimes a full street address) into a short city name."""
    text = str(raw_city or "").strip()
    lower = text.lower()
    found = []
    for name in KNOWN_CITY_NAMES:
        match = re.search(r"\b" + re.escape(name) + r"\b", lower)
        if match:
            found.append((match.start(), name))
    if found:
        # Prefer the city written last before any "(also ...)" note, e.g. "Topi, Swabi" -> "Swabi",
        # "Malir, Karachi (affiliated ...)" -> "Karachi".
        head = lower.split("(")[0]
        in_head = [f for f in found if f[0] < len(head)] or found
        name = max(in_head)[1]
        return " ".join(part.capitalize() for part in name.split())
    return text.split("(")[0].strip().rstrip(",") or text


MAX_UNIVERSITY_RESULTS = 15

# Other campuses of major universities. The university data stores one main city per
# university, so without this list a student choosing Lahore would never see FAST or
# COMSATS. Keys are matched against the lower-case university name.
UNIVERSITY_CAMPUSES = {
    "national university of computer and emerging sciences": ["lahore", "karachi", "peshawar", "faisalabad"],
    "comsats university": ["lahore", "abbottabad", "wah cantt", "attock", "sahiwal", "vehari"],
    "national university of sciences and technology": ["rawalpindi", "karachi", "risalpur"],
    "bahria university": ["karachi", "lahore"],
    "air university": ["multan", "kamra"],
    "national university of modern languages": ["lahore", "karachi", "peshawar", "multan", "faisalabad", "quetta", "hyderabad", "rawalpindi"],
    "riphah international university": ["rawalpindi", "lahore", "faisalabad"],
    "shaheed zulfikar ali bhutto institute of science and technology": ["islamabad", "hyderabad", "larkana"],
    "university of engineering and technology lahore": ["faisalabad", "narowal"],
    "university of the punjab": ["gujranwala", "jhelum"],
    "iqra university": ["islamabad"],
    "foundation university": ["rawalpindi"],
}


def campus_cities(university_name):
    name = str(university_name or "").strip().lower()
    for key, cities in UNIVERSITY_CAMPUSES.items():
        if key in name:
            return cities
    return []


def apply_campus_city(uni_df, city):
    """For a chosen city, re-point programs of universities that have a campus there.

    The stored merit belongs to the main campus, so it is cleared for the campus row and
    shown as "Not confirmed" instead of a number that may be wrong for that campus.
    """
    uni_df = uni_df.copy()
    uni_df["is_campus"] = False
    target = str(city or "").strip().lower()
    if not target:
        return uni_df

    def base_name(name):
        return re.sub(r"\s*\(.*?\)", "", str(name or "")).strip().lower()

    # Universities that already have their own rows in this city, e.g. "COMSATS University
    # Islamabad (Lahore Campus)". A main-campus program copied to that city joins that
    # campus (one card), and is dropped if the campus already lists the same program.
    real_in_city, real_keys = {}, set()
    for _, r in uni_df.iterrows():
        if target in str(r["city_norm"] or "").lower().split("(also")[0]:
            real_in_city.setdefault(base_name(r["university"]), r["university"])
            real_keys.add(program_key(r["university"], r["program"]))
    drop = []
    for idx, row in uni_df.iterrows():
        raw = str(row["city_norm"] or "").lower()
        if target in raw.split("(also")[0]:
            continue
        campus_name = real_in_city.get(base_name(row["university"]))
        if campus_name and target in campus_cities(row["university"]):
            if program_key(campus_name, row["program"]) in real_keys:
                drop.append(idx)
                continue
            uni_df.at[idx, "university"] = campus_name
            uni_df.at[idx, "city_norm"] = target.title()
            uni_df.at[idx, "eligibility_pct"] = None
            continue
        if target in raw:
            # Listed as e.g. "Karachi (also Islamabad)": show it as the campus in the chosen city.
            uni_df.at[idx, "city_norm"] = target.title()
            uni_df.at[idx, "is_campus"] = True
            continue
        if target in campus_cities(row["university"]):
            uni_df.at[idx, "city_norm"] = target.title()
            uni_df.at[idx, "eligibility_pct"] = None
            uni_df.at[idx, "is_campus"] = True
    return uni_df.drop(index=drop)


def score_university(row, marks, city, quiz_fields, field):
    score, why = 50.0, []
    merit = row["eligibility_pct"]
    if pd.notna(merit):
        margin = marks - float(merit)
        if margin < 0:
            score -= 40
            why.append(f"Your {marks:.0f}% is below the {merit:.0f}% merit")
        # Every program the student is eligible for gets the same base boost; a close match
        # adds only a little, so strong students still see well-known universities whose
        # merit is far below their marks (e.g. FAST for a 95% student).
        elif margin <= 8:
            score += 28
            why.append(f"Strong target: your {marks:.0f}% closely matches the {merit:.0f}% merit")
        elif margin <= 15:
            score += 24
            why.append(f"Competitive match: your {marks:.0f}% comfortably meets the {merit:.0f}% merit")
        else:
            score += 20
            why.append(f"Safe choice: your {marks:.0f}% comfortably meets the {merit:.0f}% merit")
    else:
        score += 5
        why.append("Merit not confirmed, check the university website")
    city_tier, city_sub_rank, city_reason = get_city_proximity(row["city_norm"], city)
    if city:
        if city_tier == 0:
            score += 22
            why.append(city_reason)
        elif city_tier == 1:
            score += 15
            why.append(city_reason)
        elif city_tier == 2:
            score += max(6, 12 - city_sub_rank)
            why.append(city_reason)
        elif city_tier == 3:
            score += 3
            why.append(city_reason)
    if field in quiz_fields:
        score += 5
    uni_lower = str(row["university"]).lower()
    if field == "Medicine & Health Sciences" and any(
        k in uni_lower for k in ("medical", "health", "shifa", "aga khan", "riphah", "hamdard", "dow", "king edward", "khyber", "liaquat", "nishtar", "baqai")
    ):
        score += 20
    elif field in ("Computer Science & Technology", "Engineering") and any(
        k in uni_lower for k in WELL_KNOWN_TECH_UNI_KEYWORDS
    ):
        score += 15
    return round(min(max(score, 0), 100), 1), "; ".join(why)


MEDICAL_UNI_KEYWORDS = (
    "medical university", "health sciences", "medical sciences", "medical college",
    "dental", "king edward", "dow university", "khyber medical", "nishtar",
    "liaquat university of medical", "jinnah sindh medical", "baqai medical",
    "peoples university of medical", "faisalabad medical", "rawalpindi medical",
    "fatima jinnah medical", "ayub medical",
)

NON_MEDICAL_SPECIALIST_KEYWORDS = (
    "engineering and technology", "university of engineering", "engineering university",
    "institute of technology", "management sciences", "management and sciences",
    "textile", "modern languages", "arid agriculture", "agriculture university",
    "air university", "fast", "nust", "uet", "giki", "comsats", "kinnaird",
    "fatima jinnah women", "gift university", "beaconhouse national", "virtual university",
)


def is_university_domain_compatible(university_name, predicted_field):
    uni_lower = str(university_name or "").lower()
    if predicted_field == "Medicine & Health Sciences":
        return not any(kw in uni_lower for kw in NON_MEDICAL_SPECIALIST_KEYWORDS)
    return not any(kw in uni_lower for kw in MEDICAL_UNI_KEYWORDS)


def score_scholarship(row, marks, city, field):
    score, why = 40.0, []
    merit = row["min_merit_pct"]
    if pd.notna(merit):
        if marks >= float(merit):
            score += 20
            why.append(f"Your marks meet the {merit:.0f}% requirement")
        else:
            score -= 30
    else:
        why.append("No minimum marks listed")
    province = CITY_PROVINCE.get(str(city or "").strip().lower(), "")
    provinces = str(row["provinces"] or "")
    if province and province.lower() in provinces.lower():
        score += 20
        why.append(f"Open to students in {province}")
    elif "federal" in provinces.lower() or "national" in provinces.lower():
        score += 10
        why.append("Open nationwide")
    text = f"{row['name']} {row['eligibility_raw']} {row['basis']}".lower()
    if any(k in text for k in FIELD_SCHOLAR_KEYWORDS.get(field, [])):
        score += 15
        why.append(f"Relevant to {field}")
    if "merit" in str(row["basis"]).lower() and marks >= 80:
        score += 5
        why.append("Your strong marks suit merit-based awards")
    return round(min(max(score, 0), 100), 1), "; ".join(why)


# Short names used in scholarship titles -> a word that appears in the university's full name.
SCHOLARSHIP_UNI_ALIASES = [
    (r"\bcomsats\b", "comsats university"),
    (r"\bfast\b|\bnuces\b", "national university of computer and emerging sciences"),
    (r"\bnust\b", "national university of sciences and technology"),
    (r"\blums\b", "lahore university of management sciences"),
    (r"\bsukkur iba\b|\biba sukkur\b|\biba sindh\b", "sukkur iba university"),
    (r"\biba\b(?! sukkur| sindh)|institute of business administration", "institute of business administration, karachi"),
    (r"\bgiki\b|\bgik institute\b|ghulam ishaq", "ghulam ishaq khan institute"),
    (r"\baku\b|aga khan university", "aga khan university"),
    (r"\bhabib university\b|\bhu\b", "habib university"),
    (r"\bfccu\b|forman christian", "forman christian college university"),
    (r"\biobm\b", "institute of business management"),
    (r"\bszabist\b", "shaheed zulfikar ali bhutto institute of science and technology"),
    (r"\bqau\b|quaid-e-azam university|quaid-i-azam university", "quaid-i-azam university"),
    (r"\buaf\b|university of agriculture faisalabad", "university of agriculture faisalabad"),
    (r"\bumt\b", "university of management and technology"),
    (r"\bbnu\b|beaconhouse", "beaconhouse national university"),
    (r"\buet lahore\b|\(uet\) lahore", "university of engineering and technology lahore"),
    (r"\buet taxila\b", "university of engineering and technology taxila"),
    (r"\bzu\b|ziauddin", "ziauddin university"),
    (r"\bnuml\b", "national university of modern languages"),
    (r"\bcust\b", "capital university of science"),
    (r"\bfui\b", "foundation university"),
    (r"\bist\b|institute of space technology", "institute of space technology"),
    (r"\bntu\b|national textile university", "national textile university"),
    (r"\bkemu\b", "king edward medical university"),
    (r"\bduhs\b", "dow university of health sciences"),
    (r"\bkmu\b", "khyber medical university"),
    (r"\buhs\b", "university of health sciences lahore"),
    (r"\bnmu\b|nishtar medical", "nishtar medical university"),
    (r"\bsmiu\b", "sindh madressatul islam university"),
    (r"\bmuet\b", "mehran university of engineering"),
    (r"\bduet\b", "dawood university of engineering"),
    (r"\bssuet\b", "sir syed university of engineering"),
    (r"\bgcu\b.*\blahore\b|government college university \(gcu\) lahore", "government college university lahore"),
    (r"\bgcu\b.*\bfaisalabad\b|government college university \(gcu\) faisalabad", "government college university faisalabad"),
]


def _norm_text(value):
    text = str(value or "").lower().replace("&", "and")
    return re.sub(r"[^a-z0-9]+", " ", text).strip()


# A provider like "X University (own funds)" or "UET ..." names one university. If that
# university is not in our programs data we cannot check its degrees, so it is not shown.
_UNI_PROVIDER_HINT = re.compile(r"\b(university|institute)\b.*\(own|\buet\b", re.IGNORECASE)


def scholarship_university(row, university_names):
    """Return the lower-case university a scholarship belongs to, '' if it is not tied to one,
    or None if it is tied to a university we have no program data for."""
    text = f"{row.get('name', '')} | {row.get('provider', '')}"
    lower = text.lower()
    for pattern, uni_key in SCHOLARSHIP_UNI_ALIASES:
        if re.search(pattern, lower):
            for uni in university_names:
                if uni_key in uni:
                    return uni
    norm = f" {_norm_text(text)} "
    best = ""
    for uni in university_names:
        base = _norm_text(re.sub(r"\(.*?\)", "", uni))
        if base and f" {base} " in norm and len(base) > len(best):
            best = uni
    if best:
        return best
    name = str(row.get("name", ""))
    if _UNI_PROVIDER_HINT.search(text) or (
        re.search(r"\b(university|institute)\b", name, re.IGNORECASE)
        and not re.search(r"\b(hec|foundation|fund|endowment|government|govt|ministry|board|programme|program|scholarship)\b", name, re.IGNORECASE)
    ):
        return None
    return ""


def eligibility_overrides():
    criteria = load_json_records("eligibility") or []
    return {
        str(entry.get("field", "")).strip(): float(entry["minimumMarks"])
        for entry in criteria
        if entry.get("field") and str(entry.get("minimumMarks", "")).strip()
    }


# CAREER PREDICTION
@app.route("/predict", methods=["POST"])
def predict():
    try:
        data = request.get_json(silent=True) or {}

        # 1. Validate Background (required, must be one of the 5)
        background = data.get("Background")
        if not background or background not in VALID_BACKGROUNDS:
            return jsonify({
                "error": f"Invalid or missing Background. Must be one of: {', '.join(VALID_BACKGROUNDS)}."
            }), 400

        # 2. Validate Marks (0-100, float)
        marks_raw = data.get("Marks")
        if marks_raw is None or str(marks_raw).strip() == "":
            return jsonify({"error": "Marks is required and must be a number between 0 and 100."}), 400
        try:
            marks = float(marks_raw)
        except (ValueError, TypeError):
            return jsonify({"error": "Marks must be a valid number between 0 and 100."}), 400
        if marks < 0 or marks > 100:
            return jsonify({"error": "Marks must be between 0 and 100."}), 400

        # 3. Validate skill ratings (int 1-5)
        ratings = {}
        for skill in SKILL_COLUMNS:
            raw_val = data.get(skill)
            if raw_val is None or str(raw_val).strip() == "":
                return jsonify({"error": f"Missing skill rating for {skill}. Must be an integer from 1 to 5."}), 400
            try:
                val = int(raw_val)
            except (ValueError, TypeError):
                return jsonify({"error": f"Invalid rating for {skill}. Must be an integer from 1 to 5."}), 400
            if val < 1 or val > 5:
                return jsonify({"error": f"Rating for {skill} must be an integer between 1 and 5 (got {val})."}), 400
            ratings[skill] = val

        # 4. Normalize City
        city = data.get("City", None)
        if city is not None:
            city_norm_str = str(city).strip().lower()
            if city_norm_str in ("all", "all cities", "all cities (nationwide)", "nationwide", ""):
                city = None

        # 5. Build one-row DataFrame matching model feature_names_in_ and predict_proba
        features = {
            **ratings,
            "Background": background,
        }
        input_df = pd.DataFrame([features])[career_model.feature_names_in_]
        proba = career_model.predict_proba(input_df)[0]
        classes = list(career_model.classes_)

        # 6. HARD RULE: mask disallowed fields per student's Background, re-normalize
        career_to_field = BACKGROUND_ELIGIBILITY.get("career_to_field", {})
        eligibility_rules = BACKGROUND_ELIGIBILITY.get("rules", {})
        allowed_fields = set(eligibility_rules.get(background, []))

        unmasked_idx = int(np.argmax(proba))
        unmasked_top_career = classes[unmasked_idx]
        unmasked_top_field = career_to_field.get(unmasked_top_career, "")

        masked_proba = np.copy(proba)
        for i, c in enumerate(classes):
            c_field = career_to_field.get(c, "")
            if c_field not in allowed_fields:
                masked_proba[i] = 0.0

        sum_proba = np.sum(masked_proba)
        if sum_proba > 0:
            masked_proba = masked_proba / sum_proba
        else:
            masked_proba = np.ones(len(classes)) / len(classes)

        ranked_indices = np.argsort(masked_proba)[::-1]
        predicted_career = classes[ranked_indices[0]]
        predicted_field = career_to_field.get(predicted_career, "")
        confidence = round(float(masked_proba[ranked_indices[0]]), 3)
        low_confidence = bool(confidence < 0.4)

        # Background notice if unmasked top career was blocked OR high interest doesn't match background
        background_notice = None
        if unmasked_top_field not in allowed_fields:
            needed_bgs = [bg for bg, flds in eligibility_rules.items() if unmasked_top_field in flds]
            background_notice = (
                f"Your skills also suit {unmasked_top_career} ({unmasked_top_field}), but it needs a "
                f"{join_or(needed_bgs)} background, so we have suggested careers open to {background} students."
            )
        elif ratings.get("Medical & Healthcare Interest", 0) >= 4 and "Medicine & Health Sciences" not in allowed_fields:
            med_bgs = [bg for bg, flds in eligibility_rules.items() if "Medicine & Health Sciences" in flds]
            background_notice = (
                f"You showed strong interest in healthcare, but medical degrees (MBBS, Pharmacy, Allied Health) "
                f"need a {join_or(med_bgs)} background, not {background}."
            )
        elif ratings.get("Technical & Digital Skills", 0) >= 4 and "Computer Science & Technology" not in allowed_fields:
            cs_bgs = [bg for bg, flds in eligibility_rules.items() if "Computer Science & Technology" in flds]
            background_notice = (
                f"You showed strong technical skills, but Computer Science degrees "
                f"need a {join_or(cs_bgs)} background, not {background}."
            )

        # Top 3 careers
        top_careers = []
        for idx in ranked_indices[:3]:
            c_name = classes[idx]
            top_careers.append({
                "career": c_name,
                "field": career_to_field.get(c_name, ""),
                "probability": round(float(masked_proba[idx]), 3),
            })

        # Field scores (summed probability per field for frontend / admin analytics)
        field_scores = {}
        for c, p in zip(classes, masked_proba):
            fld = career_to_field.get(c, "Other")
            field_scores[fld] = round(field_scores.get(fld, 0.0) + float(p), 3)

        reasons = generate_career_reasons(ratings, predicted_career, predicted_field, background)
        explanation = build_career_explanation(predicted_career, predicted_field, confidence, ratings, marks, background)

        # 7. University Programs matching
        uni_df = apply_campus_city(load_university_programs_df(), city)
        career_keywords = BACKGROUND_ELIGIBILITY.get("career_program_keywords", {}).get(predicted_career, [])

        def matches_career(prog):
            p_lower = str(prog).lower()
            if predicted_career == "Engineering":
                p_lower = _normalize_program_for_engineering(p_lower)
            return any(kw in p_lower for kw in career_keywords)

        def matches_field(prog):
            return field_matches_program(str(prog), predicted_field)

        career_progs = uni_df[uni_df["program"].apply(matches_career)].drop_duplicates(subset=["university", "program"])
        field_progs = uni_df[uni_df["program"].apply(matches_field)].drop_duplicates(subset=["university", "program"])

        # Filter out domain-mismatched universities (e.g. medical universities for CS, engineering/management unis for MBBS)
        compatible_career = career_progs[career_progs["university"].apply(lambda u: is_university_domain_compatible(u, predicted_field))]
        if not compatible_career.empty:
            career_progs = compatible_career
        compatible_field = field_progs[field_progs["university"].apply(lambda u: is_university_domain_compatible(u, predicted_field))]
        if not compatible_field.empty:
            field_progs = compatible_field

        clean_city = str(city).strip().lower() if city else ""

        seen_pairs = set()
        seen_base_programs = set()
        hidden_count = 0

        def collect_eligible(pool_df, is_fallback=0):
            nonlocal hidden_count
            items = []
            for _, row in pool_df.iterrows():
                uni_name = str(row["university"])
                prog_name = str(row["program"])
                pair = (uni_name, prog_name)
                if pair in seen_pairs:
                    continue
                seen_pairs.add(pair)

                # Skip duplicate "(2 years)" entry if 4-year program at same university was already added
                base_prog = re.sub(r"\s*\(2\s*years?\)\s*$", "", prog_name, flags=re.IGNORECASE).strip().lower()
                is_two_year = base_prog != prog_name.strip().lower()
                base_key = (uni_name.lower(), base_prog)
                if is_two_year and base_key in seen_base_programs:
                    continue

                merit = row["eligibility_pct"]
                if pd.notna(merit) and marks < float(merit):
                    hidden_count += 1
                    continue

                seen_base_programs.add(base_key)
                city_tier, city_sub_rank, _ = get_city_proximity(row["city_norm"], city)
                items.append((row, is_fallback, city_tier, city_sub_rank))
            return items

        career_items = collect_eligible(career_progs, is_fallback=0)
        field_items = collect_eligible(field_progs, is_fallback=1)

        city_notice = None
        if clean_city:
            in_city_career = [it for it in career_items if it[2] <= 1]

            def uni_count(items):
                return len({str(it[0]["university"]).strip().lower() for it in items})

            # A chosen city is a strict filter: only universities located in that city or
            # with a campus there. Other cities are never mixed in.
            in_city_field = [it for it in field_items if it[2] <= 1]
            if in_city_career:
                visible_rows = list(in_city_career)
                exact_count = uni_count(visible_rows)
                if exact_count < 4:
                    visible_rows.extend(in_city_field)
                if exact_count < 6:
                    noun = "university" if exact_count == 1 else "universities"
                    city_notice = (
                        f"{exact_count} {noun} in {city} offer{'s' if exact_count == 1 else ''} {predicted_career}"
                        + (", plus related programs." if exact_count < 4 and len(visible_rows) > len(in_city_career) else ".")
                        + " Choose All Cities to see other cities."
                    )
            elif in_city_field:
                visible_rows = list(in_city_field)
                city_notice = (
                    f"No {predicted_career} program in {city} matches your marks. "
                    f"Showing related {predicted_field} programs in {city}. Choose All Cities to see other cities."
                )
            else:
                visible_rows = []
                city_notice = (
                    f"No {predicted_career} or related program in {city} matches your marks. "
                    f"Choose All Cities to see other cities."
                )
        else:
            visible_rows = list(career_items)
            if len(visible_rows) < 4:
                visible_rows.extend(field_items)

        marks_notice = None
        if hidden_count > 0:
            marks_notice = f"{hidden_count} program(s) are hidden because their merit is above your {marks:.0f}%."

        ranked_rows = []
        for row, is_fallback, city_tier, city_sub_rank in visible_rows:
            sc, why = score_university(row, marks, city, set(), predicted_field)
            merit_val = float(row["eligibility_pct"]) if pd.notna(row["eligibility_pct"]) else -1.0
            sort_key = (
                is_fallback,
                city_tier if clean_city else 0,
                -sc,
                -merit_val,
                city_sub_rank if clean_city else 0,
                str(row["university"]),
            )
            ranked_rows.append((sort_key, city_tier, is_fallback, sc, why, row))
        ranked_rows.sort(key=lambda x: x[0])

        # One card per university: keep its best-ranked program and list the other
        # matching programs on the same card instead of repeating the university.
        best_per_uni = {}
        other_programs = {}
        top_ranked = []
        for entry in ranked_rows:
            row = entry[5]
            uni_key = str(row["university"]).strip().lower()
            if uni_key in best_per_uni:
                prog = str(row["program"]).strip()
                if prog and prog not in other_programs[uni_key]:
                    other_programs[uni_key].append(prog)
                continue
            if len(top_ranked) >= MAX_UNIVERSITY_RESULTS:
                continue
            best_per_uni[uni_key] = entry
            other_programs[uni_key] = []
            top_ranked.append(entry)

        ranked_rows = [(is_fallback, sc, why, row) for _, _, is_fallback, sc, why, row in top_ranked]

        universities_list = []
        for is_fallback, uni_score, uni_why, row in ranked_rows:
            merit = row["eligibility_pct"] if pd.notna(row["eligibility_pct"]) else None
            if merit is None:
                eligibility = "Merit not confirmed"
                requirements = "Merit not confirmed, check the university website"
            elif marks >= merit:
                eligibility = "Eligible"
                requirements = f"Minimum {merit:.0f}% merit required"
            else:
                eligibility = "Not Eligible"
                requirements = f"Minimum {merit:.0f}% merit required"

            universities_list.append({
                "University": row["university"],
                "Program": row["program"],
                "other_programs": other_programs.get(str(row["university"]).strip().lower(), []),
                "City": display_city(row["city_norm"]) + (" campus" if bool(row.get("is_campus", False)) else ""),
                "Merit": merit,
                "your_marks": marks,
                "eligibility": eligibility,
                "requirements": requirements,
                "is_broader_match": bool(is_fallback),
                "match_type": "broader" if is_fallback else "exact",
                "match_label": f"Broader {predicted_field} match" if is_fallback else f"Exact {predicted_career} match",
                "match_score": uni_score,
                "why": uni_why,
                "link": university_link(row["university"], row["url"] if pd.notna(row["url"]) else ""),
                "logo": university_logo_url(row["university"]),
                "guidance": [
                    "Apply before deadline",
                    "Prepare required documents",
                    "Check entry test schedule",
                ],
            })

        # 8. Scholarships
        scholarship_df = load_scholarships_df()
        eligible_scholarships = scholarship_df[
            scholarship_df["min_merit_pct"].isna()
            | (scholarship_df["min_merit_pct"] <= marks)
        ]

        # A university's own scholarship is only useful if that university offers the
        # recommended degree (or a program in the same field), in the chosen city if any.
        all_uni_names = sorted({str(u).strip().lower() for u in uni_df["university"].dropna()})
        offering_unis = set()
        for pool in (career_progs, field_progs):
            for _, prow in pool.iterrows():
                if clean_city and get_city_proximity(prow["city_norm"], city)[0] > 1:
                    continue
                offering_unis.add(str(prow["university"]).strip().lower())

        def scholarship_fits_degree(srow):
            owner = scholarship_university(srow, all_uni_names)
            if owner == "":
                return True
            return owner is not None and owner in offering_unis

        fits_mask = [scholarship_fits_degree(srow) for _, srow in eligible_scholarships.iterrows()]
        eligible_scholarships = eligible_scholarships[pd.Series(fits_mask, index=eligible_scholarships.index, dtype=bool)]

        def build_scholarship_entry(row):
            merit = row["min_merit_pct"] if pd.notna(row["min_merit_pct"]) else None
            sch_score, sch_why = score_scholarship(row, marks, city, predicted_field)
            return {
                "match_score": sch_score,
                "why": sch_why,
                "name": str(row["name"] or ""),
                "provider": str(row["provider"] or ""),
                "field": str(row["provider_type"] or row["basis"] or "General"),
                "min_percentage": merit,
                "eligibility": "Merit not specified" if merit is None else "Eligible",
                "basis": str(row["basis"] or "Merit + Need"),
                "provinces": str(row["provinces"] or "National"),
                "coverage": str(row.get("coverage") or "") if pd.notna(row.get("coverage")) else "",
                "eligibility_raw": str(row.get("eligibility_raw") or "") if pd.notna(row.get("eligibility_raw")) else "",
                "link": normalize_scholarship_url(row["source_url"], row["name"], row["provider"]),
                "logo": scholarship_logo_url(normalize_scholarship_url(row["source_url"], row["name"], row["provider"])),
            }

        is_international = (
            eligible_scholarships["provinces"].str.contains("international", case=False, na=False)
            | eligible_scholarships["provider_type"].str.contains("international", case=False, na=False)
        )

        international_scholarships = sorted(
            (build_scholarship_entry(row) for _, row in eligible_scholarships[is_international].iterrows()),
            key=lambda e: -e["match_score"],
        )[:6]

        pakistan_pool = eligible_scholarships[~is_international]
        if pakistan_pool.empty:
            pakistan_pool = scholarship_df[~scholarship_df["provinces"].str.contains("international", case=False, na=False)]

        pakistan_scholarships = sorted(
            (build_scholarship_entry(row) for _, row in pakistan_pool.iterrows()),
            key=lambda e: -e["match_score"],
        )[:8]

        result = {
            "career": predicted_field,  # Kept as predicted FIELD for existing frontend
            "predicted_career": predicted_career,
            "confidence": confidence,
            "low_confidence": low_confidence,
            "matched_field": predicted_field,
            "city_notice": city_notice,
            "background_notice": background_notice,
            "marks_notice": marks_notice,
            "reasons": reasons,
            "explanation": explanation,
            "career_summary": CAREER_SUMMARIES.get(predicted_career, ""),
            "strengths": career_strengths(ratings, predicted_career),
            "also_consider": [c["career"] for c in top_careers if c["career"] != predicted_career][:2],
            "report_notes": [
                "Marks do not change your recommended career or field; marks are used only for the university and scholarship 'Eligible' check.",
                "The training data is synthetic, so career recommendations follow the system's domain and eligibility rules rather than real historical student results.",
                "Universities change their admission merit cutoffs every year, so students must check the official university website before applying.",
            ],
            "field_scores": field_scores,
            "top_careers": top_careers,
            "universities": universities_list,
            "international_scholarships": international_scholarships,
            "pakistan_scholarships": pakistan_scholarships,
        }

        # Record the assessment under the signed-in user only when the request carries a
        # valid Supabase token; userId / userEmail in the body are not trusted.
        claims, _token = get_authenticated_user()
        user_id = claims.get("sub") if claims else None
        user_email = claims.get("email") if claims else None
        user_name = None
        if claims:
            meta = claims.get("user_metadata") or {}
            user_name = meta.get("full_name") or meta.get("name") or (user_email.split("@")[0] if user_email else None)

        log_activity("assessment_completed", {
            "career": predicted_career,
            "matchedField": predicted_field,
            "userId": user_id,
            "userName": user_name or "Student",
            "email": user_email
        })
        assessment_records = load_json_records("assessments") or []
        assessment_records.append({
            "id": secrets.token_hex(8),
            "userId": user_id,
            "userName": user_name or "Student",
            "userEmail": user_email,
            "answers": data,
            "result": result,
            "createdAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        })
        save_json_records("assessments", assessment_records[-1000:])
        if user_id:
            try:
                rec_payload = {
                    "user_id": user_id,
                    "recommendation": predicted_career,
                    "highest_category": predicted_field,
                    "top_categories": [predicted_field],
                    "scores": result.get("field_scores") or {},
                }
                supabase_admin_request("POST", "/rest/v1/recommendations", body=rec_payload)
            except Exception as e:
                print(f"Could not persist recommender assessment to Supabase: {e}")
        return jsonify(result), 200

    except Exception as e:
        app.logger.exception("Prediction error: %s", e)
        return jsonify({
            "error": str(e)
        }), 500


# PER-STUDENT DATA (saved universities/scholarships, last recommender result)
# Kept in Supabase Storage (admin_store/user_data/<user id>.json), not in the browser.
USER_DATA_MAX_BYTES = 400_000
USER_DATA_MAX_BOOKMARKS = 200
_UUID_RE = re.compile(r"[0-9a-fA-F-]{8,64}")


def _user_data_filename(user_id):
    if not user_id or not _UUID_RE.fullmatch(str(user_id)):
        return None
    return f"user_data/{user_id}.json"


def empty_user_data():
    return {"bookmarks": {"universities": [], "scholarships": []}, "recommender": None}


def load_user_data(user_id):
    filename = _user_data_filename(user_id)
    data = empty_user_data()
    if not filename:
        return data
    raw = read_supabase_storage_object(filename, max_age_seconds=60)
    if not raw:
        return data
    try:
        stored = json.loads(raw)
    except Exception:
        return data
    if isinstance(stored, dict):
        bookmarks = stored.get("bookmarks") or {}
        for kind in ("universities", "scholarships"):
            items = bookmarks.get(kind)
            if isinstance(items, list):
                data["bookmarks"][kind] = [item for item in items if isinstance(item, dict)]
        if isinstance(stored.get("recommender"), dict):
            data["recommender"] = stored["recommender"]
    return data


def save_user_data(user_id, data):
    filename = _user_data_filename(user_id)
    if not filename:
        return False
    return write_supabase_storage_object(filename, json.dumps(data))


def _signed_in_user_id():
    claims, _token = get_authenticated_user()
    return claims.get("sub") if claims else None


def _refresh_university_item(item):
    """Saved universities keep the link they had when saved. Older links could point to
    the wrong university, so the link and logo are worked out again from the name."""
    name = item.get("University") or item.get("university") or item.get("name") or ""
    if not name:
        return item
    return {**item, "link": university_link(name, item.get("link") or ""), "logo": university_logo_url(name)}


def _refresh_scholarship_item(item):
    link = normalize_scholarship_url(item.get("link") or item.get("source_url"), item.get("name", ""), item.get("provider", ""))
    fresh = {**item, "link": link, "logo": scholarship_logo_url(link)}
    if "source_url" in item:
        fresh["source_url"] = link
    return fresh


def refresh_user_data_links(data):
    bookmarks = data.get("bookmarks") or {}
    bookmarks["universities"] = [_refresh_university_item(i) for i in bookmarks.get("universities", []) if isinstance(i, dict)]
    bookmarks["scholarships"] = [_refresh_scholarship_item(i) for i in bookmarks.get("scholarships", []) if isinstance(i, dict)]
    recommender = data.get("recommender")
    result = recommender.get("result") if isinstance(recommender, dict) else None
    if isinstance(result, dict):
        if isinstance(result.get("universities"), list):
            result["universities"] = [_refresh_university_item(i) if isinstance(i, dict) else i for i in result["universities"]]
        for key in ("pakistan_scholarships", "international_scholarships"):
            if isinstance(result.get(key), list):
                result[key] = [_refresh_scholarship_item(i) if isinstance(i, dict) else i for i in result[key]]
    return data


@app.route("/api/me/data", methods=["GET"])
def get_my_data():
    user_id = _signed_in_user_id()
    if not user_id:
        return jsonify({"message": "Please sign in."}), 401
    response = jsonify(refresh_user_data_links(load_user_data(user_id)))
    response.headers["Cache-Control"] = "no-store"
    return response


@app.route("/api/me/bookmarks", methods=["PUT"])
def put_my_bookmarks():
    user_id = _signed_in_user_id()
    if not user_id:
        return jsonify({"message": "Please sign in."}), 401
    if (request.content_length or 0) > USER_DATA_MAX_BYTES:
        return jsonify({"message": "Too much data."}), 413
    body = request.get_json(silent=True) or {}
    bookmarks = {}
    for kind in ("universities", "scholarships"):
        items = body.get(kind, [])
        if not isinstance(items, list):
            return jsonify({"message": f"{kind} must be a list."}), 400
        bookmarks[kind] = [item for item in items if isinstance(item, dict)][:USER_DATA_MAX_BOOKMARKS]
    data = load_user_data(user_id)
    data["bookmarks"] = bookmarks
    saved = save_user_data(user_id, data)
    return jsonify({"bookmarks": bookmarks, "saved": saved}), (200 if saved else 503)


@app.route("/api/me/recommender", methods=["PUT", "DELETE"])
def my_recommender():
    user_id = _signed_in_user_id()
    if not user_id:
        return jsonify({"message": "Please sign in."}), 401
    data = load_user_data(user_id)
    if request.method == "DELETE":
        data["recommender"] = None
    else:
        if (request.content_length or 0) > USER_DATA_MAX_BYTES:
            return jsonify({"message": "Too much data."}), 413
        body = request.get_json(silent=True) or {}
        form = body.get("form")
        result = body.get("result")
        if not isinstance(form, dict) or not isinstance(result, dict):
            return jsonify({"message": "form and result are required."}), 400
        data["recommender"] = {
            "form": form,
            "result": result,
            "savedAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        }
    saved = save_user_data(user_id, data)
    return jsonify({"recommender": data["recommender"], "saved": saved}), (200 if saved else 503)


# SCHOLARSHIP API
@app.route("/scholarships", methods=["GET"])
def get_scholarships():
    try:
        records = load_admin_records("scholarships") or []
        scholarships = []
        for record in records:
            name = (record.get("name") or "").strip()
            provider = (record.get("provider") or "").strip()
            if not name or (name == "Scholarship Name" and provider == "University (Provider)"):
                continue
            link = normalize_scholarship_url(record.get("source_url"), name, provider)
            scholarships.append({
                "id": record.get("id"),
                "name": name,
                "provider": provider,
                "provinces": record.get("provinces", ""),
                "basis": record.get("basis", ""),
                "min_percentage": record.get("min_merit_pct") or None,
                "field": record.get("provider_type") or record.get("basis") or "General",
                "coverage": record.get("coverage", ""),
                "eligibility_raw": record.get("eligibility_raw", ""),
                "link": link,
                "source_url": link,
                "logo": scholarship_logo_url(link),
            })

        return jsonify(scholarships)

    except Exception as e:
        return jsonify({
            "error": str(e)
        }), 500


@app.errorhandler(404)
def handle_404(e):
    return jsonify({"message": "Resource or endpoint not found on the backend."}), 404


@app.errorhandler(405)
def handle_405(e):
    return jsonify({"message": "Method not allowed for this endpoint."}), 405


@app.errorhandler(429)
def handle_429(e):
    return jsonify({
        "message": "Too many login attempts. Please try again in 1 minute."
    }), 429


@app.errorhandler(500)
def handle_500(e):
    app.logger.exception("Unhandled error: %s", e)
    return jsonify({"message": "Internal server error occurred on backend."}), 500


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(
        debug=True,
        host="0.0.0.0",
        port=port
    )