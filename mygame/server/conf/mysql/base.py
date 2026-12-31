"""Preserve Evennia's 1024-character external receiver on utf8mb4."""

import os
from time import monotonic

from django.db.backends.ddl_references import Columns
from django.db.backends.mysql.base import DatabaseWrapper as MySQLWrapper
from django.db.backends.mysql.schema import DatabaseSchemaEditor


class EvenniaSchemaEditor(DatabaseSchemaEditor):
    def _index_columns(self, table, columns, col_suffixes, opclasses):
        # comms.0020 adds a non-unique index. An InnoDB key cannot exceed
        # 3072 bytes. Index just a prefix, retaining the full column for matches.
        if table == "comms_msg" and list(columns) == ["db_receiver_external"]:
            return Columns(
                table, columns, lambda name: self.quote_name(name) + "(512)",
                col_suffixes=col_suffixes,
            )
        return super()._index_columns(table, columns, col_suffixes, opclasses)


class DatabaseWrapper(MySQLWrapper):
    SchemaEditorClass = EvenniaSchemaEditor
    _last_check = 0.0

    def get_connection_params(self):
        params = super().get_connection_params()
        if os.environ.get("WORLD_NODE"):
            params.update(multi_statements=False, read_timeout=12, write_timeout=8)
        return params

    def create_cursor(self, name=None):
        if os.environ.get("WORLD_NODE"):
            from .fence import FencedCursor

            if not os.environ.get("WORLD_EPOCH"):
                raise RuntimeError("Automatic world requires a write lease")
            return FencedCursor(self.connection.cursor())
        return super().create_cursor(name)

    def close_if_health_check_failed(self):
        # Twisted's Portal and Server don't get Django's HTTP request signals
        # that normally re-arm CONN_HEALTH_CHECKS. Check before the next
        # cursor or transaction, never reconnect mid-transaction or retry SQL.
        if self.connection is not None:
            if self.in_atomic_block or not self.autocommit:
                return
            now = monotonic()
            if self.errors_occurred or now - self._last_check >= 10:
                self.health_check_done = False
                self._last_check = now
        super().close_if_health_check_failed()
