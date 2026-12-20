"""Optional local reviewer accounts. Only the private operator can provision users."""
import hashlib
import re
import secrets
import time

from fastapi import HTTPException


def schema(db):
    db.execute("""CREATE TABLE IF NOT EXISTS review_accounts(
        username TEXT PRIMARY KEY, salt BLOB NOT NULL, verifier BLOB NOT NULL,
        enabled INTEGER NOT NULL DEFAULT 1, failures INTEGER DEFAULT 0, retry_after INTEGER DEFAULT 0)""")
    db.execute("""CREATE TABLE IF NOT EXISTS review_members(
        share TEXT PRIMARY KEY, username TEXT NOT NULL)""")
    db.execute("""CREATE TABLE IF NOT EXISTS review_sessions(
        digest TEXT PRIMARY KEY, share TEXT NOT NULL, username TEXT NOT NULL, expires INTEGER NOT NULL)""")
    db.execute("""CREATE TABLE IF NOT EXISTS review_events(
        id INTEGER PRIMARY KEY, share TEXT NOT NULL, actor TEXT NOT NULL,
        action TEXT NOT NULL, created INTEGER NOT NULL)""")


def event(db, share, actor, action):
    db.execute("INSERT INTO review_events(share,actor,action,created) VALUES(?,?,?,?)",
               (share, actor, action, int(time.time())))


def verifier(password, salt):
    return hashlib.scrypt(password.encode(), salt=salt, n=32768, r=8, p=3, maxmem=64*1024**2)


def set_account(db, username, password):
    if not re.fullmatch("[a-z0-9][a-z0-9._@+-]{1,49}", username):
        raise ValueError("Use a lowercase username or email with 2 to 50 characters.")
    if password is None:
        if not db.execute("UPDATE review_accounts SET enabled=0 WHERE username=?", (username,)).rowcount:
            raise ValueError("Unknown reviewer.")
    else:
        if not 14 <= len(password) <= 256:
            raise ValueError("Use a passphrase of 14 to 256 characters.")
        salt = secrets.token_bytes(16)
        db.execute("""INSERT OR REPLACE INTO review_accounts(username,salt,verifier)
                      VALUES(?,?,?)""", (username, salt, verifier(password, salt)))
    db.execute("DELETE FROM review_sessions WHERE username=?", (username,))


def login(db, share, username, password):
    # Throttle across all invitations to this account. Commit failed attempts
    # before raising an HTTP error, since the request context otherwise rolls back.
    db.execute("BEGIN IMMEDIATE")
    account = db.execute("""SELECT a.* FROM review_accounts a JOIN review_members m USING(username)
                            WHERE m.share=? AND a.enabled=1""", (share,)).fetchone()
    now = int(time.time())
    if account and account["retry_after"] > now:
        raise HTTPException(429, "Too many attempts. Try again in a minute.")
    if not account or account["username"] != username or not secrets.compare_digest(
            account["verifier"], verifier(password, account["salt"])):
        if account:
            count = (account["failures"] + 1) % 5
            db.execute("UPDATE review_accounts SET failures=?,retry_after=? WHERE username=?",
                       (count, 0 if count else now+60, account["username"]))
            db.commit()
        raise HTTPException(403, "Check your reviewer account and password.")
    db.execute("UPDATE review_accounts SET failures=0,retry_after=0 WHERE username=?", (username,))
    token = secrets.token_urlsafe(32)
    db.execute("DELETE FROM review_sessions WHERE expires<=?", (now,))
    db.execute("INSERT INTO review_sessions VALUES(?,?,?,?)",
               (hashlib.sha256(token.encode()).hexdigest(), share, username, now+3600))
    event(db, share, username, "Signed in")
    return token


def authenticate(db, share, session):
    member = db.execute("SELECT username FROM review_members WHERE share=?", (share,)).fetchone()
    if not member:
        return None
    authenticated = db.execute("""SELECT 1 FROM review_sessions s JOIN review_accounts a USING(username)
        WHERE s.share=? AND s.digest=? AND s.username=? AND s.expires>? AND a.enabled=1""",
        (share, hashlib.sha256(session.encode()).hexdigest(), member["username"], time.time())).fetchone()
    if not authenticated:
        raise HTTPException(401, "Sign in with the account assigned to this review.")
    return member["username"]
