"""Transactional fencing for the Evennia ORM on the single InnoDB writer."""

import os

from django.db import DatabaseError
from django.db.backends.mysql.base import CursorWrapper


class FencedCursor(CursorWrapper):
    """Keep a shared lock until DML commits, including in autocommit mode."""

    def _run(self, method, query, args):
        sql = query.decode("utf8") if isinstance(query, bytes) else query
        op = sql.lstrip().split(None, 1)[0].upper()
        if op in {"SELECT", "SHOW", "DESCRIBE", "SAVEPOINT", "RELEASE", "ROLLBACK"}:
            return method(query, args)
        if sql in ("SET SESSION TRANSACTION ISOLATION LEVEL READ COMMITTED",
                   "SET SQL_AUTO_IS_NULL = 0",
                   "SET SQL_AUTO_IS_NULL = 0; SET SESSION TRANSACTION ISOLATION LEVEL READ COMMITTED"):
            return method(query, args)
        if op not in {"INSERT", "UPDATE", "DELETE", "REPLACE"}:
            # In particular, never allow implicit-commit DDL while HA is live.
            raise DatabaseError("Unsupported SQL in automatic world mode: " + op[:16])
        db = self.cursor.connection
        own = db.get_autocommit()
        if own:
            db.begin()
        try:
            with db.cursor() as gate:
                gate.execute(
                    "SELECT epoch, owner, term, valid_until > UTC_TIMESTAMP(6) "
                    "FROM stormcliff_world_lease WHERE id=1 FOR SHARE"
                )
                expected = (int(os.environ["WORLD_EPOCH"]), os.environ["WORLD_NODE"],
                            os.environ["WORLD_TERM"], 1)
                if gate.fetchone() != expected:
                    raise DatabaseError("World write lease lost")
            result = method(query, args)
            if own:
                db.commit()
            return result
        except BaseException:
            if own:
                db.rollback()
            raise

    def execute(self, query, args=None):
        return self._run(super().execute, query, args)

    def executemany(self, query, args):
        return self._run(super().executemany, query, args)

    def callproc(self, *args, **kwargs):
        raise DatabaseError("Stored procedures disabled in automatic world mode")
