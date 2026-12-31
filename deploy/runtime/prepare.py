"""Prepare the dedicated MySQL database before starting either Evennia process."""

import os
import secrets
import subprocess
import sys

import django
from django.core.management import call_command
from django.db import connection, transaction


def claim_database():
    """Only a completely empty schema or our own installation may be migrated."""
    tables = connection.introspection.table_names(include_views=True)
    with connection.cursor() as cursor:
        if not tables:
            owner = "System" + secrets.token_hex(8)
            cursor.execute(
                "CREATE TABLE stormcliff_deployment ("
                "application VARCHAR(32) PRIMARY KEY, owner_name VARCHAR(32) NOT NULL"
                ") ENGINE=InnoDB"
            )
            cursor.execute(
                "INSERT INTO stormcliff_deployment VALUES (%s, %s)",
                ["stormcliff-zh-v1", owner],
            )
            return owner
        if "stormcliff_deployment" not in tables:
            raise RuntimeError("Refusing to migrate a nonempty, unmarked database.")
        cursor.execute("SELECT application, owner_name FROM stormcliff_deployment LIMIT 2")
        rows = cursor.fetchall()
        if len(rows) != 1 or rows[0][0] != "stormcliff-zh-v1" or not rows[0][1]:
            raise RuntimeError("Unexpected database ownership marker.")
        return rows[0][1]


def prepare():
    import evennia

    owner = claim_database()
    if os.environ.get("WORLD_NODE"):
        from django.db.migrations.executor import MigrationExecutor

        executor = MigrationExecutor(connection)
        if executor.migration_plan(executor.loader.graph.leaf_nodes()):
            raise RuntimeError("Schema upgrade requires offline maintenance")
    else:
        if "stormcliff_world_lease" in connection.introspection.table_names():
            raise RuntimeError("HA database refuses legacy unfenced startup")
        call_command("migrate", interactive=False)
    evennia._init()
    from evennia.accounts.models import AccountDB
    from evennia.server.models import ServerConfig
    from world.provision import MARKER

    # Never reset a password, rename an account, or move an existing user to #1.
    initialized = ServerConfig.objects.conf(MARKER)
    with transaction.atomic():
        if not initialized and not AccountDB.objects.exists():
            account = AccountDB.objects.create_superuser(
                username=owner, password=None, is_active=False
            )
        else:
            account = AccountDB.objects.get(pk=1)
        if (account.pk != 1 or account.username != owner or not account.is_superuser
                or account.is_active or account.has_usable_password()):
            raise RuntimeError("Expected the original disabled Evennia owner at #1.")
    if initialized:
        from mini.accounts import backfill_legacy_travelers

        updated = backfill_legacy_travelers()
        if updated:
            print(f"已为 {updated} 个旧版旅人角色分配名字和形象。")
        # A replacement container needs fresh assets even when reusing the world.
        call_command("collectstatic", interactive=False, verbosity=0)
    else:
        subprocess.run([sys.executable, "-m", "world.provision"], check=True)


def main():
    django.setup()
    if connection.vendor != "mysql":
        raise RuntimeError("Production requires the dedicated MySQL database.")
    # Keep a separate session for the lifetime of migrations and map provisioning.
    # MySQL releases the named lock automatically when the session disconnects.
    lock = connection.copy()
    try:
        with lock.cursor() as cursor:
            cursor.execute("SELECT GET_LOCK(DATABASE(), 0)")
            if cursor.fetchone()[0] != 1:
                raise RuntimeError("Another instance is preparing this database.")
        prepare()
    finally:
        lock.close()
        connection.close()


if __name__ == "__main__":
    main()
