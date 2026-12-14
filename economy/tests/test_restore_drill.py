import json
import sqlite3
import tarfile
from contextlib import closing
from io import BytesIO, StringIO
from pathlib import Path
from subprocess import CompletedProcess
from tempfile import TemporaryDirectory
from unittest.mock import patch

from django.apps import apps
from django.core.management import CommandError, call_command
from django.db.migrations.loader import MigrationLoader
from django.db.models import FileField
from django.test import SimpleTestCase

from economy.management.commands import rehearse_restore
from scripts import backup_agent


class RestoreDrillTests(SimpleTestCase):
    snapshot_id = "ab" * 32

    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.database = self.root / "fixture.sqlite3"
        with closing(sqlite3.connect(self.database)) as connection, connection:
            connection.execute("CREATE TABLE django_migrations (app TEXT, name TEXT)")
            connection.executemany(
                "INSERT INTO django_migrations VALUES (?, ?)", MigrationLoader(None).graph.nodes,
            )
            for model in apps.get_app_config("economy").get_models():
                columns = [
                    f'"{field.column}" TEXT' for field in model._meta.local_fields if isinstance(field, FileField)
                ]
                if columns:
                    connection.execute(f'CREATE TABLE "{model._meta.db_table}" ({", ".join(columns)})')
            connection.execute("INSERT INTO economy_childprofile (avatar) VALUES ('avatars/sample.webp')")

        self.workspace = self.root / "backups" / "restore-drills" / "test"
        self.report_path = self.root / "state" / "restore-drill.json"
        self.include_media = True
        self.archive_entry = "source/media/avatars/sample.webp"
        self.snapshot_paths = ["/backups/kinkudos-20261212-000000.sqlite3", "/source/media"]
        self.command = self.enterContext(patch.object(
            backup_agent, "run_repository_command", side_effect=self.restic,
        ))
        self.download = self.enterContext(patch.object(
            rehearse_restore, "download_source", side_effect=self.dump,
        ))
        self.enterContext(patch.object(backup_agent, "OUTPUT_DIR", self.workspace.parent.parent))
        self.enterContext(patch.object(backup_agent, "STATE_PATH", self.report_path.with_name("status.json")))
        self.enterContext(patch.object(
            backup_agent, "restic_environment", return_value={"RESTIC_REPOSITORY": "/example/repo"},
        ))

    def restic(self, command, *, env):
        self.assertEqual(command[2], "snapshots")
        return CompletedProcess(command, 0, json.dumps([{
            "id": self.snapshot_id,
            "time": "2026-12-12T00:00:00Z",
            "paths": self.snapshot_paths,
        }]), "")

    def dump(self, snapshot_id, source, output, environment):
        self.assertEqual(snapshot_id, self.snapshot_id)
        if str(source) == self.snapshot_paths[0]:
            output.write(self.database.read_bytes())
            return
        with tarfile.open(fileobj=output, mode="w") as archive:
            if self.include_media:
                contents = b"synthetic attachment"
                sample = tarfile.TarInfo(self.archive_entry)
                sample.size = len(contents)
                archive.addfile(sample, BytesIO(contents))

    def report(self):
        return json.loads(self.report_path.read_text())

    def test_verifies_selected_snapshot_and_removes_copy_by_default(self):
        call_command("rehearse_restore", name="test", snapshot=self.snapshot_id[:8], stdout=StringIO())
        self.assertFalse(self.workspace.exists())
        self.assertEqual(self.report()["snapshot_id"], self.snapshot_id)
        self.assertEqual(self.report()["status"], "passed")
        self.assertEqual(self.report()["media_files_checked"], 1)

    def test_retains_verified_copy_and_rejects_occupied_destination(self):
        call_command("rehearse_restore", name="test", keep=True, stdout=StringIO())
        self.assertTrue((self.workspace / "media/avatars/sample.webp").is_file())
        self.command.reset_mock()
        with self.assertRaisesMessage(CommandError, "destination already exists"):
            call_command("rehearse_restore", name="test")
        self.command.assert_not_called()
        self.assertTrue(self.workspace.is_dir())

    def test_missing_referenced_media_fails_even_when_restic_succeeded(self):
        self.include_media = False
        with self.assertRaisesMessage(CommandError, "saved attachment is missing"):
            call_command("rehearse_restore", name="test", keep=True)
        self.assertEqual(self.report()["status"], "failed")
        self.assertFalse(self.workspace.exists())

    def test_incompatible_migrations_and_unreadable_database_fail(self):
        with closing(sqlite3.connect(self.database)) as connection, connection:
            connection.execute("DELETE FROM django_migrations WHERE app = 'economy'")
        with self.assertRaisesMessage(CommandError, "migrations do not match"):
            call_command("rehearse_restore", name="test")
        self.database.write_bytes(b"invalid SQLite")
        with self.assertRaisesMessage(CommandError, "Could not read the restored"):
            call_command("rehearse_restore", name="test")
        self.assertEqual(self.report()["status"], "failed")

    def test_snapshot_paths_cannot_escape_workspace(self):
        self.snapshot_paths[1] = "/source/../../data"
        with self.assertRaisesMessage(CommandError, "invalid source path"):
            call_command("rehearse_restore", name="test")
        self.command.assert_called_once()
        self.download.assert_not_called()
        self.assertFalse(self.workspace.exists())

    def test_media_archive_cannot_write_outside_its_directory(self):
        self.archive_entry = "source/media/../../unexpected"
        with self.assertRaisesMessage(CommandError, "unsupported entry"):
            call_command("rehearse_restore", name="test")
        self.assertFalse(self.workspace.exists())
