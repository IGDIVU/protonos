"""30 Dec 2026 live 500 regression.

Asal wajah: db.py v5 migration mein array_agg(att.attname) name[] deta tha
aur ARRAY['user_id'] text[] hai — Postgres par "operator does not exist:
name[] = text[]" har get_db() par fail hota tha, isliye login ke baad
har page 500 deta tha. Mock tests ye pakad nahi paye the.
"""
import os
import unittest
from unittest.mock import MagicMock, patch

import db


class Migration500RegressionTests(unittest.TestCase):
    def test_attname_cast_to_text(self):
        src = open("db.py").read()
        self.assertIn("array_agg(att.attname::text", src)
        self.assertNotIn("array_agg(att.attname ORDER", src)

    def test_get_db_survives_migration_failure(self):
        fake_conn = MagicMock()
        db._migration_state.update(done=False, last_try=0.0)
        with patch.dict(os.environ, {"DATABASE_URL": "postgres://x"}), \
                patch.object(db.psycopg2, "connect", return_value=fake_conn), \
                patch.object(db, "_run_migrations",
                             side_effect=RuntimeError("boom")):
            conn = db.get_db()
        self.assertIs(conn, fake_conn)
        fake_conn.rollback.assert_called()
        self.assertFalse(db._migration_state["done"])

    def test_migration_runs_once_per_process(self):
        fake_conn = MagicMock()
        db._migration_state.update(done=False, last_try=0.0)
        with patch.dict(os.environ, {"DATABASE_URL": "postgres://x"}), \
                patch.object(db.psycopg2, "connect", return_value=fake_conn), \
                patch.object(db, "_run_migrations") as run:
            db.get_db()
            db.get_db()
            db.get_db()
        run.assert_called_once()
        self.assertTrue(db._migration_state["done"])
        db._migration_state.update(done=False, last_try=0.0)


if __name__ == "__main__":
    unittest.main()
