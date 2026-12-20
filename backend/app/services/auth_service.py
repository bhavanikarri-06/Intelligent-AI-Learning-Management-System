
import logging
import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from itsdangerous import (
    BadSignature,
    SignatureExpired,
    URLSafeTimedSerializer,
)
from pwdlib import PasswordHash


logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parents[3]

DEFAULT_DATABASE_PATH = PROJECT_ROOT / "data" / "progress.sqlite3"

SESSION_MAX_AGE = 60 * 60 * 24 * 7  # 7 days

password_hash = PasswordHash.recommended()


# ==============================
# Custom Authentication Errors
# ==============================

class AuthError(Exception):
    """Base authentication error."""


class EmailAlreadyRegisteredError(AuthError):
    """Raised when an email is already registered."""


# ==============================
# Database Connection
# ==============================

@contextmanager
def _connection() -> Iterator[sqlite3.Connection]:
    database_path = Path(
        os.getenv(
            "STUDYPILOT_DATABASE_PATH",
            str(DEFAULT_DATABASE_PATH),
        )
    )

    database_path.parent.mkdir(parents=True, exist_ok=True)

    connection = sqlite3.connect(
        database_path,
        timeout=10,
    )

    connection.row_factory = sqlite3.Row

    try:
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA busy_timeout = 10000")

        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                email TEXT NOT NULL UNIQUE COLLATE NOCASE,
                password_hash TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """
        )

        connection.commit()

        yield connection

        connection.commit()

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()


# ==============================
# Email Normalization
# ==============================

def _normalize_email(email: str) -> str:
    return email.strip().lower()


# ==============================
# User Registration
# ==============================

def create_user(name: str, email: str, password: str) -> dict:
    name = name.strip()
    email = _normalize_email(email)

    if not name or not email or not password:
        raise AuthError("Name, email and password are required.")

    hashed_password = password_hash.hash(password)

    try:
        with _connection() as connection:
            cursor = connection.execute(
                """
                INSERT INTO users (
                    name,
                    email,
                    password_hash
                )
                VALUES (?, ?, ?)
                """,
                (name, email, hashed_password),
            )

            user_id = cursor.lastrowid

            return {
                "id": user_id,
                "name": name,
                "email": email,
            }

    except sqlite3.IntegrityError as exc:
        raise EmailAlreadyRegisteredError(
            "This email is already registered."
        ) from exc


# ==============================
# User Login
# ==============================

def authenticate_user(
    email: str,
    password: str,
) -> dict | None:

    email = _normalize_email(email)

    with _connection() as connection:
        user = connection.execute(
            """
            SELECT
                id,
                name,
                email,
                password_hash
            FROM users
            WHERE email = ?
            """,
            (email,),
        ).fetchone()

    if user is None:
        return None

    try:
        is_valid_password = password_hash.verify(
            password,
            user["password_hash"],
        )
    except (ValueError, TypeError):
        logger.warning("Password hash verification failed.")
        return None

    if not is_valid_password:
        return None

    return {
        "id": user["id"],
        "name": user["name"],
        "email": user["email"],
    }


# ==============================
# Get User Details
# ==============================

def get_user_by_id(user_id: int) -> dict | None:

    with _connection() as connection:
        user = connection.execute(
            """
            SELECT
                id,
                name,
                email
            FROM users
            WHERE id = ?
            """,
            (user_id,),
        ).fetchone()

    return dict(user) if user else None


# ==============================
# Session Security
# ==============================

def _get_session_serializer() -> URLSafeTimedSerializer:

    secret_key = os.getenv("SESSION_SECRET")

    if not secret_key or len(secret_key) < 32:
        raise AuthError(
            "SESSION_SECRET must be configured with at least "
            "32 characters."
        )

    return URLSafeTimedSerializer(
        secret_key,
        salt="studypilot-auth-session",
    )


# ==============================
# Create Session Token
# ==============================

def create_session_token(user_id: int) -> str:

    if not isinstance(user_id, int) or isinstance(user_id, bool):
        raise AuthError("Invalid user ID.")

    serializer = _get_session_serializer()

    return serializer.dumps(
        {
            "user_id": user_id,
        }
    )


# ==============================
# Verify Session Token
# ==============================

def verify_session_token(token: str) -> int | None:

    if not token:
        return None

    try:
        serializer = _get_session_serializer()

        data = serializer.loads(
            token,
            max_age=SESSION_MAX_AGE,
        )

        user_id = data.get("user_id")

        if (
            not isinstance(user_id, int)
            or isinstance(user_id, bool)
        ):
            return None

        return user_id

    except (BadSignature, SignatureExpired):
        return None
