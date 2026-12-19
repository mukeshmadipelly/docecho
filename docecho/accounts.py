"""Local provisioning. Only the desktop launcher can issue first-run setup links."""
import hashlib
import re
import secrets
import sqlite3
from contextlib import closing, contextmanager
from getpass import getpass

SESSION_SECONDS = 8 * 3600
NAME = re.compile(r"[a-z0-9][a-z0-9._-]{0,39}")


@contextmanager
def database(root):
    with closing(sqlite3.connect(root / "accounts.sqlite", timeout=10)) as db, db:
        yield db


def initialize(root):
    root.mkdir(parents=True, exist_ok=True)
    with database(root) as db:
        db.executescript("""
            CREATE TABLE IF NOT EXISTS accounts(name TEXT PRIMARY KEY, salt BLOB, verifier BLOB);
            CREATE TABLE IF NOT EXISTS sessions(digest BLOB PRIMARY KEY, name TEXT, expires INTEGER);
            CREATE TABLE IF NOT EXISTS failures(name TEXT PRIMARY KEY, attempts INTEGER, until INTEGER);
            CREATE TABLE IF NOT EXISTS setup(digest BLOB PRIMARY KEY, expires INTEGER);
        """)


def derive(password, salt):
    return hashlib.scrypt(password.encode(), salt=salt, n=2**17, r=8, p=1, maxmem=192*1024**2)


def issue_setup(root):
    """Only called from the local launcher. Never expose this through the API."""
    initialize(root)
    with database(root) as db:
        db.execute("DELETE FROM setup WHERE expires<=unixepoch()")
        if db.execute("SELECT 1 FROM accounts WHERE name='owner'").fetchone():
            return None
        key = secrets.token_urlsafe(32)
        db.execute("INSERT INTO setup VALUES(?,unixepoch()+900)", (digest(key),))
        return key


def start_session(db, name):
    db.execute("DELETE FROM failures WHERE name=?", (name,))
    token = secrets.token_urlsafe(32)
    db.execute("INSERT INTO sessions VALUES(?,?,unixepoch()+?)", (digest(token),name,SESSION_SECONDS))
    return token


def setup_owner(root, key, password):
    if not 12 <= len(password) <= 256 or not password.strip():
        raise ValueError("Choose a password of 12 to 256 characters.")
    with database(root) as db:
        used = db.execute("DELETE FROM setup WHERE digest=? AND expires>unixepoch()", (digest(key),))
        if not used.rowcount or db.execute("SELECT 1 FROM accounts WHERE name='owner'").fetchone():
            return None
        salt = secrets.token_bytes(16)
        db.execute("INSERT INTO accounts VALUES('owner',?,?)", (salt, derive(password, salt)))
        db.execute("DELETE FROM setup")
        return start_session(db, "owner")


def set_password(root, name, password, reset=False):
    name = name.strip().lower()
    if not NAME.fullmatch(name) or not 12 <= len(password) <= 256 or not password.strip():
        raise ValueError("Use a simple account name and a password of 12 to 256 characters.")
    initialize(root)
    salt = secrets.token_bytes(16)
    verifier = derive(password, salt)
    with database(root) as db:
        if reset:
            changed = db.execute("UPDATE accounts SET salt=?,verifier=? WHERE name=?", (salt,verifier,name))
            if not changed.rowcount:
                raise ValueError("Account not found.")
        else:
            try:
                db.execute("INSERT INTO accounts VALUES(?,?,?)", (name,salt,verifier))
            except sqlite3.IntegrityError:
                raise ValueError("Account already exists. Use reset to change its password.") from None
        db.execute("DELETE FROM sessions WHERE name=?", (name,))
        db.execute("DELETE FROM failures WHERE name=?", (name,))
        if name == "owner":
            db.execute("DELETE FROM setup")


def login(root, name, password):
    name = name.strip().lower()
    if not NAME.fullmatch(name):
        return None
    with database(root) as db:
        if not db.execute("SELECT 1 FROM accounts LIMIT 1").fetchone():
            raise ValueError("No accounts yet. Open Start DocEcho.cmd to create your owner password.")
        db.execute("DELETE FROM failures WHERE until<=unixepoch()")
        db.execute("DELETE FROM sessions WHERE expires<=unixepoch()")
        if db.execute("SELECT 1 FROM failures WHERE name=? AND attempts>=5", (name,)).fetchone():
            return None
        record = db.execute("SELECT salt,verifier FROM accounts WHERE name=?", (name,)).fetchone()
        salt, verifier = record or (bytes(16), bytes(64))
        if not secrets.compare_digest(derive(password, salt), verifier) or not record:
            db.execute("""INSERT INTO failures VALUES(?,1,unixepoch()+60)
                          ON CONFLICT(name) DO UPDATE SET attempts=attempts+1""", (name,))
            return None
        return start_session(db, name)


def digest(token):
    return hashlib.sha256(token.encode()).digest()


def identity(root, token):
    with database(root) as db:
        row = db.execute("SELECT name FROM sessions WHERE digest=? AND expires>unixepoch()",
                         (digest(token),)).fetchone()
        return row[0] if row else None


def logout(root, token):
    with database(root) as db:
        db.execute("DELETE FROM sessions WHERE digest=?", (digest(token),))


if __name__ == "__main__":
    from .server import ROOT
    print("DocEcho local accounts. Use owner for chats created before sign-in.")
    name = input("Account name [owner]: ").strip() or "owner"
    action = input("Create or reset password? [create]: ").strip().lower() or "create"
    if action not in ("create", "reset"):
        raise SystemExit("No change made.")
    password = getpass("New password (12 to 256 characters): ")
    if password != getpass("Repeat password: "):
        raise SystemExit("Passwords did not match.")
    try:
        set_password(ROOT, name, password, action == "reset")
    except ValueError as exc:
        raise SystemExit(str(exc)) from None
    print("Account saved. Sign in at http://127.0.0.1:8765/")
