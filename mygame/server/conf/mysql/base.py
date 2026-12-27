"""Preserve Evennia's 1024-character external receiver on utf8mb4."""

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
