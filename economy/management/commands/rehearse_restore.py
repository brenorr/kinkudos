import json
import re
import shutil
import sqlite3
import subprocess
import tarfile
from contextlib import closing
from datetime import datetime
from pathlib import Path, PurePosixPath
from subprocess import TimeoutExpired
from tempfile import NamedTemporaryFile, TemporaryFile

from django.apps import apps
from django.core.management.base import BaseCommand, CommandError
from django.db.migrations.loader import MigrationLoader
from django.db.models import FileField

from scripts import backup_agent

SNAPSHOT_ID = re.compile(r"[0-9a-f]{64}")
BACKUP_FILENAME = re.compile(r"kinkudos-\d{8}-\d{6}\.sqlite3")
DRILL_NAME = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}")


def run_restic(arguments, environment, error):
    try:
        result = backup_agent.run_repository_command(
            ["restic", "--no-cache", *arguments], env=environment,
        )
    except (OSError, TimeoutExpired) as exc:
        raise CommandError(error) from exc
    if result.returncode:
        raise CommandError(error)
    return result.stdout


def select_snapshot(selector, environment):
    output = run_restic(
        ["snapshots", "--tag", "kinkudos", "--json"], environment,
        "Could not list KinKudos snapshots in the configured repository.",
    )
    try:
        snapshots = json.loads(output)
        if not isinstance(snapshots, list) or any(
            not isinstance(row, dict) or not SNAPSHOT_ID.fullmatch(row.get("id") or "")
            for row in snapshots
        ):
            raise ValueError
        if selector != "latest":
            matches = [row for row in snapshots if row["id"].startswith(selector)]
            if len(matches) != 1:
                raise CommandError("The snapshot ID did not identify one KinKudos snapshot.")
            return matches[0]
        if not snapshots:
            raise CommandError("The repository has no KinKudos snapshots.")
        return max(snapshots, key=lambda row: datetime.fromisoformat(row["time"]))
    except (KeyError, TypeError, ValueError) as exc:
        raise CommandError("The repository returned an invalid snapshot listing.") from exc


def snapshot_sources(snapshot):
    paths = snapshot.get("paths")
    if not isinstance(paths, list) or not all(isinstance(path, str) for path in paths):
        raise CommandError("The snapshot has an invalid source list.")
    sources = [PurePosixPath(path) for path in paths]
    if any(path.anchor != "/" or len(path.parts) < 2 or ".." in path.parts for path in sources):
        raise CommandError("The snapshot has an invalid source path.")
    databases = [path for path in sources if BACKUP_FILENAME.fullmatch(path.name)]
    if len(databases) != 1 or len(sources) not in (1, 2):
        raise CommandError("The snapshot must contain one KinKudos database and optional media.")
    database = databases[0]
    media = next((path for path in sources if path != database), None)
    if len(sources) == 2 and (media is None or database.is_relative_to(media) or media.is_relative_to(database)):
        raise CommandError("The snapshot sources overlap.")
    return database, media


def download_source(snapshot_id, source, destination, environment):
    try:
        result = subprocess.run(
            ["restic", "--no-cache", "dump", snapshot_id, str(source)],
            env=environment, stdout=destination, stderr=subprocess.DEVNULL,
            timeout=3600, check=False,
        )
    except (OSError, TimeoutExpired) as exc:
        raise CommandError("Restic could not read the selected snapshot.") from exc
    if result.returncode:
        raise CommandError("Restic could not read the selected snapshot.")


def restore_sources(snapshot, target, environment):
    database_source, media_source = snapshot_sources(snapshot)
    database = target / "kinkudos.sqlite3"
    with database.open("xb") as file:
        database.chmod(0o600)
        download_source(snapshot["id"], database_source, file, environment)
    if media_source is None:
        return database, None

    media = target / "media"
    media.mkdir(mode=0o700)
    with TemporaryFile(dir=target) as file:
        download_source(snapshot["id"], media_source, file, environment)
        file.seek(0)
        prefix = media_source.relative_to("/")

        def media_member(member, destination):
            name = PurePosixPath(member.name)
            if (
                not name.is_relative_to(prefix) or ".." in name.parts
                or not (member.isdir() or member.isfile()) or member.issparse()
            ):
                raise CommandError("The media archive contains an unsupported entry.")
            relative = name.relative_to(prefix)
            if relative == PurePosixPath("."):
                if not member.isdir():
                    raise CommandError("The snapshot media source must be a directory.")
                return None
            return tarfile.data_filter(member.replace(name=relative.as_posix()), destination)

        try:
            with tarfile.open(fileobj=file, mode="r:") as archive:
                archive.extractall(media, filter=media_member)
        except tarfile.TarError as exc:
            raise CommandError("Could not extract the restored media archive.") from exc
    return database, media


def verify_database_and_media(database, media):
    if not database.is_file() or database.resolve() != database:
        raise CommandError("The restored database file is missing or invalid.")
    if media is not None and (not media.is_dir() or media.resolve() != media):
        raise CommandError("The restored media directory is missing or invalid.")

    expected_migrations = set(MigrationLoader(None).graph.nodes)
    uri = f"{database.as_uri()}?mode=ro&immutable=1"
    try:
        with closing(sqlite3.connect(uri, uri=True)) as connection:
            if connection.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
                raise CommandError("The restored database failed SQLite integrity verification.")
            if connection.execute("PRAGMA foreign_key_check").fetchone():
                raise CommandError("The restored database has broken foreign keys.")
            applied = set(connection.execute("SELECT app, name FROM django_migrations"))
            if applied != expected_migrations:
                raise CommandError("The restored database migrations do not match this application image.")
            return verify_media(connection, media)
    except sqlite3.Error as exc:
        raise CommandError("Could not read the restored KinKudos database schema.") from exc


def verify_media(connection, media):
    references = set()
    for model in apps.get_app_config("economy").get_models():
        for field in model._meta.local_fields:
            if isinstance(field, FileField):
                table, column = model._meta.db_table, field.column
                references.update(
                    value for (value,) in connection.execute(
                        f'SELECT DISTINCT restored."{column}" FROM "{table}" AS restored '
                        f'WHERE restored."{column}" <> ?', ("",),
                    )
                )

    for reference in references:
        if not isinstance(reference, str):
            raise CommandError("A saved attachment has an invalid path.")
        relative = PurePosixPath(reference)
        if media is None or relative.is_absolute() or ".." in relative.parts:
            raise CommandError("A saved attachment is missing or has an invalid path.")
        path = media.joinpath(*relative.parts)
        if not path.is_file() or path.resolve() != path:
            raise CommandError("A saved attachment is missing or has an invalid path.")
        with path.open("rb") as file:
            if not file.read(1):
                raise CommandError("A saved attachment is empty.")
    return len(references)


def save_report(report):
    state = backup_agent.ensure_private_directory(backup_agent.STATE_PATH.parent)
    path = None
    try:
        with NamedTemporaryFile("w", encoding="utf-8", dir=state, delete=False) as file:
            path = Path(file.name)
            json.dump(report, file)
            file.write("\n")
        path.replace(state / "restore-drill.json")
    finally:
        if path is not None:
            path.unlink(missing_ok=True)


class Command(BaseCommand):
    help = "Restore and verify a KinKudos restic snapshot in a fresh offline workspace."
    requires_system_checks = []

    def add_arguments(self, parser):
        parser.add_argument("--snapshot", default="latest", help="Snapshot ID, unique prefix, or latest.")
        parser.add_argument("--name", required=True, help="Name of a new directory under restore-drills.")
        parser.add_argument("--keep", action="store_true", help="Keep the verified private copy for inspection.")

    def handle(self, *args, **options):
        selector, name = options["snapshot"], options["name"]
        if selector != "latest" and not re.fullmatch(r"[0-9a-f]{8,64}", selector):
            raise CommandError("Use latest or a hexadecimal snapshot ID with at least eight characters.")
        if not DRILL_NAME.fullmatch(name):
            raise CommandError("Use up to 64 letters, digits, hyphens or underscores for the drill name.")

        report = {"started_at": backup_agent.now_iso(), "snapshot_id": None, "status": "failed"}
        target = None
        try:
            root = backup_agent.ensure_private_directory(backup_agent.OUTPUT_DIR / "restore-drills").resolve()
            workspace = root / name
            workspace.mkdir(mode=0o700)
            target = workspace
            environment = backup_agent.restic_environment()
            if not backup_agent.provider_from_repository(environment.get("RESTIC_REPOSITORY")):
                raise CommandError("The restic repository is not configured.")
            snapshot = select_snapshot(selector, environment)
            report["snapshot_id"] = snapshot["id"]
            database, media = restore_sources(snapshot, target, environment)
            report["media_files_checked"] = verify_database_and_media(database, media)
            report["status"] = "passed"
        except FileExistsError as exc:
            report["error"] = "The drill destination already exists. Choose a new name."
            raise CommandError(report["error"]) from exc
        except CommandError as exc:
            report["error"] = str(exc)
            raise
        except (OSError, RuntimeError, ValueError) as exc:
            report["error"] = "Could not prepare or read the private restore workspace."
            raise CommandError(report["error"]) from exc
        finally:
            try:
                if target is not None and (report["status"] != "passed" or not options["keep"]):
                    shutil.rmtree(target)
            except OSError as exc:
                report["status"] = "failed"
                report["error"] = "Could not remove the private restore workspace."
                raise CommandError(report["error"]) from exc
            finally:
                report["finished_at"] = backup_agent.now_iso()
                try:
                    save_report(report)
                except (OSError, RuntimeError) as exc:
                    raise CommandError("Could not save the restore drill result.") from exc

        self.stdout.write(json.dumps(report))
        if options["keep"]:
            self.stdout.write(str(target))
