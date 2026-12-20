#!/usr/bin/env python3
"""Local-only payment workflow simulator. It cannot move real money."""

from __future__ import annotations

import hmac
import json
import os
import re
import sqlite3
import uuid
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse


ROOT = Path(__file__).resolve().parent
MIGRATION = ROOT / "migrations" / "001_initial.sql"
DB_PATH = Path(os.environ.get("PLADE_DB", ROOT / "plade_dev.db"))
MAX_REQUEST_BYTES = 16_384
MAX_AMOUNT_CENTS = 10**12
APPROVALS_REQUIRED = 2
RAILS = {"ACH", "FEDWIRE", "SWIFT"}


class PaymentError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


def amount_to_cents(value: object) -> int:
    try:
        amount = Decimal(str(value))
        if not amount.is_finite() or amount <= 0:
            raise ValueError
        cents = amount * 100
        if cents != cents.to_integral_value() or cents > MAX_AMOUNT_CENTS:
            raise ValueError
        return int(cents)
    except (InvalidOperation, ValueError, TypeError):
        raise PaymentError(422, "Invalid payment amount") from None


def connect() -> sqlite3.Connection:
    db = sqlite3.connect(DB_PATH, timeout=10)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")
    return db


def migrate() -> None:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    db = connect()
    try:
        version = db.execute("PRAGMA user_version").fetchone()[0]
        if version < 1:
            db.executescript(MIGRATION.read_text(encoding="utf-8"))
            db.execute("PRAGMA user_version = 1")
            db.commit()
        elif version > 1:
            raise RuntimeError(f"Database schema version {version} is newer than this app")
    finally:
        db.close()


def transaction():
    db = connect()
    db.execute("BEGIN IMMEDIATE")
    return db


def create_payment(data: dict, actor: str) -> dict:
    try:
        cents = amount_to_cents(data["amount"])
        currency = data.get("currency", "USD")
        rail = data["rail"]
        beneficiary_ref = data["beneficiary_ref"]
        key = data["idempotency_key"]
    except KeyError as exc:
        raise PaymentError(422, f"Missing field: {exc.args[0]}") from None
    if currency != "USD":
        raise PaymentError(422, "Only USD is supported")
    if not isinstance(rail, str) or rail not in RAILS:
        raise PaymentError(422, "Unsupported payment rail")
    if not isinstance(beneficiary_ref, str) or not 1 <= len(beneficiary_ref) <= 100:
        raise PaymentError(422, "Invalid beneficiary reference")
    if not isinstance(key, str) or not 8 <= len(key) <= 100:
        raise PaymentError(422, "Invalid idempotency key")

    db = transaction()
    try:
        existing = db.execute(
            "SELECT * FROM payments WHERE idempotency_key=?", (key,)
        ).fetchone()
        if existing:
            same_request = (
                existing["amount_cents"] == cents
                and existing["currency"] == currency
                and existing["rail"] == rail
                and existing["beneficiary_ref"] == beneficiary_ref
                and existing["created_by"] == actor
            )
            if not same_request:
                raise PaymentError(409, "Idempotency key reused with different data")
            row = existing
        else:
            payment_id = str(uuid.uuid4())
            db.execute(
                """INSERT INTO payments
                   (id, idempotency_key, amount_cents, currency, rail,
                    beneficiary_ref, created_by, status, created_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, 'APPROVAL_PENDING', ?)""",
                (payment_id, key, cents, currency, rail, beneficiary_ref, actor, now()),
            )
            row = db.execute("SELECT * FROM payments WHERE id=?", (payment_id,)).fetchone()
        db.commit()
        return payment_response(row)
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def payment_response(row: sqlite3.Row | dict) -> dict:
    return {
        "payment_id": row["id"],
        "status": row["status"],
        "amount": f"{Decimal(row['amount_cents']) / 100:.2f}",
        "currency": row["currency"],
        "rail": row["rail"],
        "simulation_only": True,
    }


def approve_payment(payment_id: str, actor: str) -> dict:
    db = transaction()
    try:
        payment = db.execute("SELECT * FROM payments WHERE id=?", (payment_id,)).fetchone()
        if not payment:
            raise PaymentError(404, "Payment not found")
        if actor == payment["created_by"]:
            raise PaymentError(403, "Creator cannot approve own payment")
        if payment["status"] != "APPROVAL_PENDING":
            raise PaymentError(409, "Payment cannot be approved")
        db.execute(
            "INSERT OR IGNORE INTO approvals VALUES (?, ?, ?)",
            (payment_id, actor, now()),
        )
        count = db.execute(
            "SELECT COUNT(*) FROM approvals WHERE payment_id=?", (payment_id,)
        ).fetchone()[0]
        status = "APPROVED" if count >= APPROVALS_REQUIRED else "APPROVAL_PENDING"
        db.execute("UPDATE payments SET status=? WHERE id=?", (status, payment_id))
        db.commit()
        return {"payment_id": payment_id, "approvals": count, "status": status}
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def mock_submit(payment_id: str) -> dict:
    db = transaction()
    try:
        payment = db.execute("SELECT * FROM payments WHERE id=?", (payment_id,)).fetchone()
        if not payment:
            raise PaymentError(404, "Payment not found")
        if payment["status"] != "APPROVED":
            raise PaymentError(409, "Payment is not approved")
        db.execute("UPDATE payments SET status='MOCK_SUBMITTED' WHERE id=?", (payment_id,))
        db.execute(
            "INSERT INTO gateway_events VALUES (?, ?, 'MOCK_SUBMISSION', ?)",
            (str(uuid.uuid4()), payment_id, now()),
        )
        db.commit()
        return {
            "payment_id": payment_id,
            "rail": payment["rail"],
            "status": "MOCK_SUBMITTED",
            "live_execution": False,
        }
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def mock_settle(payment_id: str) -> dict:
    db = transaction()
    try:
        payment = db.execute("SELECT * FROM payments WHERE id=?", (payment_id,)).fetchone()
        if not payment:
            raise PaymentError(404, "Payment not found")
        if payment["status"] != "MOCK_SUBMITTED":
            raise PaymentError(409, "Invalid payment state")
        amount = payment["amount_cents"]
        for account, side in (("ESCROW_PAYABLE", "DEBIT"), ("ESCROW_CASH", "CREDIT")):
            db.execute(
                "INSERT INTO journal VALUES (?, ?, ?, ?, ?, ?)",
                (str(uuid.uuid4()), payment_id, account, side, amount, now()),
            )
        db.execute("UPDATE payments SET status='MOCK_SETTLED' WHERE id=?", (payment_id,))
        db.commit()
        return {
            "payment_id": payment_id,
            "status": "MOCK_SETTLED",
            "actual_money_moved": False,
        }
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def get_payment(payment_id: str) -> dict:
    db = connect()
    try:
        row = db.execute("SELECT * FROM payments WHERE id=?", (payment_id,)).fetchone()
        if not row:
            raise PaymentError(404, "Payment not found")
        result = dict(row)
        result["amount"] = f"{Decimal(result.pop('amount_cents')) / 100:.2f}"
        result["simulation_only"] = True
        return result
    finally:
        db.close()


def get_ledger(payment_id: str) -> dict:
    db = connect()
    try:
        if not db.execute("SELECT 1 FROM payments WHERE id=?", (payment_id,)).fetchone():
            raise PaymentError(404, "Payment not found")
        rows = db.execute(
            "SELECT account, side, amount_cents FROM journal WHERE payment_id=?",
            (payment_id,),
        ).fetchall()
        entries = [dict(row) for row in rows]
        debits = sum(row["amount_cents"] for row in entries if row["side"] == "DEBIT")
        credits = sum(row["amount_cents"] for row in entries if row["side"] == "CREDIT")
        return {
            "payment_id": payment_id,
            "entries": entries,
            "balanced": debits == credits,
            "debits_cents": debits,
            "credits_cents": credits,
            "simulation_only": True,
        }
    finally:
        db.close()


class Handler(BaseHTTPRequestHandler):
    server_version = "PLaDeSimulator/1.0"

    def _reply(self, status: int, payload: dict) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _body(self) -> dict:
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if length <= 0 or length > MAX_REQUEST_BYTES:
                raise ValueError
            value = json.loads(self.rfile.read(length))
            if not isinstance(value, dict):
                raise ValueError
            return value
        except (ValueError, json.JSONDecodeError):
            raise PaymentError(400, "Invalid JSON request body") from None

    def _actor(self, role: str) -> str:
        authorization = self.headers.get("Authorization", "")
        if not authorization.startswith("Bearer "):
            raise PaymentError(401, "Authentication required")
        supplied = authorization[7:]
        actors = {
            "maker": os.environ.get("PLADE_MAKER_TOKEN", ""),
            "checker1": os.environ.get("PLADE_CHECKER1_TOKEN", ""),
            "checker2": os.environ.get("PLADE_CHECKER2_TOKEN", ""),
        }
        actor = next(
            (name for name, secret in actors.items()
             if secret and hmac.compare_digest(supplied, secret)),
            None,
        )
        if actor is None:
            raise PaymentError(401, "Invalid credentials")
        if role == "maker" and actor != "maker":
            raise PaymentError(403, "Maker role required")
        if role == "checker" and not actor.startswith("checker"):
            raise PaymentError(403, "Checker role required")
        return actor

    def _dispatch(self) -> None:
        try:
            path = urlparse(self.path).path
            if self.command == "POST" and path == "/payments":
                self._reply(201, create_payment(self._body(), self._actor("maker")))
                return
            match = re.fullmatch(r"/payments/([0-9a-fA-F-]{36})(?:/(approve|submit|mock-settle|ledger))?", path)
            if not match:
                raise PaymentError(404, "Endpoint not found")
            payment_id, action = match.groups()
            if action == "approve" and self.command == "POST":
                actor = self._actor("checker")
                self._reply(200, approve_payment(payment_id, actor))
            elif action == "submit" and self.command == "POST":
                self._actor("maker")
                self._reply(200, mock_submit(payment_id))
            elif action == "mock-settle" and self.command == "POST":
                self._actor("checker")
                self._reply(200, mock_settle(payment_id))
            elif action == "ledger" and self.command == "GET":
                self._actor("maker")
                self._reply(200, get_ledger(payment_id))
            elif action is None and self.command == "GET":
                self._actor("maker")
                self._reply(200, get_payment(payment_id))
            else:
                raise PaymentError(404, "Endpoint not found")
        except PaymentError as exc:
            self._reply(exc.status, {"error": str(exc)})
        except (BrokenPipeError, ConnectionResetError):
            return

    do_GET = _dispatch
    do_POST = _dispatch

    def log_message(self, fmt: str, *args: object) -> None:
        pass


def main() -> None:
    required = ("PLADE_MAKER_TOKEN", "PLADE_CHECKER1_TOKEN", "PLADE_CHECKER2_TOKEN")
    if any(not os.environ.get(name) for name in required):
        raise SystemExit("Set separate PLADE_MAKER_TOKEN, PLADE_CHECKER1_TOKEN, and PLADE_CHECKER2_TOKEN values.")
    if len({os.environ[name] for name in required}) != len(required):
        raise SystemExit("Maker and checker tokens must be distinct.")
    migrate()
    server = ThreadingHTTPServer(("127.0.0.1", int(os.environ.get("PLADE_PORT", "8000"))), Handler)
    print(f"Simulation-only API listening on http://{server.server_address[0]}:{server.server_address[1]}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
