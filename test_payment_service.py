import tempfile
import unittest
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

import payment_service as app


class PaymentServiceTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.temp_dir.name) / "payments.sqlite"
        self.env = patch.object(app, "DB_PATH", self.db_path)
        self.env.start()
        app.migrate()
        self.payment_data = {
            "amount": "100.00",
            "currency": "USD",
            "rail": "FEDWIRE",
            "beneficiary_ref": "TEST-ESCROW",
            "idempotency_key": "test-key-0001",
        }

    def tearDown(self):
        self.env.stop()
        self.temp_dir.cleanup()

    def test_requires_two_distinct_checkers_before_mock_submit(self):
        created = app.create_payment(self.payment_data, "maker")
        payment_id = created["payment_id"]

        with self.assertRaises(app.PaymentError) as error:
            app.mock_submit(payment_id)
        self.assertEqual(error.exception.status, 409)

        first = app.approve_payment(payment_id, "checker1")
        self.assertEqual(first["approvals"], 1)
        self.assertEqual(first["status"], "APPROVAL_PENDING")
        self.assertEqual(app.approve_payment(payment_id, "checker1")["approvals"], 1)
        self.assertEqual(app.approve_payment(payment_id, "checker2")["status"], "APPROVED")

        submitted = app.mock_submit(payment_id)
        self.assertFalse(submitted["live_execution"])
        settled = app.mock_settle(payment_id)
        self.assertFalse(settled["actual_money_moved"])
        self.assertTrue(app.get_ledger(payment_id)["balanced"])

    def test_creator_cannot_approve_and_idempotency_is_checked(self):
        created = app.create_payment(self.payment_data, "maker")
        payment_id = created["payment_id"]
        with self.assertRaises(app.PaymentError) as error:
            app.approve_payment(payment_id, "maker")
        self.assertEqual(error.exception.status, 403)

        replay = app.create_payment(self.payment_data, "maker")
        self.assertEqual(replay["payment_id"], payment_id)
        changed = dict(self.payment_data, amount="101.00")
        with self.assertRaises(app.PaymentError) as error:
            app.create_payment(changed, "maker")
        self.assertEqual(error.exception.status, 409)

    def test_amount_validation_rejects_fractional_cents_and_nonfinite_values(self):
        for amount in ("1.001", "NaN", "Infinity", "0", "-1"):
            with self.subTest(amount=amount), self.assertRaises(app.PaymentError):
                app.amount_to_cents(amount)
        self.assertEqual(app.amount_to_cents(Decimal("1.20")), 120)

    def test_migration_is_repeatable(self):
        app.migrate()
        with app.connect() as db:
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 1)


if __name__ == "__main__":
    unittest.main()
