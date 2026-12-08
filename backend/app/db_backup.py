"""Create and restore consistent SQLite/PostgreSQL and document-store backups."""
from __future__ import annotations

import argparse
import os
import shutil
import sqlite3
import subprocess
import tarfile
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath


def backup_files(files_path: str | Path, backup_dir: str | Path, stamp: str) -> str | None:
    """Archive uploaded/source documents without including the backup directory."""
    root = Path(files_path).expanduser().resolve()
    if not root.exists():
        return None
    if not root.is_dir():
        raise NotADirectoryError(root)
    files = sorted(p for p in root.rglob("*") if p.is_file())
    if not files:
        return None
    if any(p.is_symlink() for p in root.rglob("*")):
        raise ValueError("Document storage contains symlinks; refusing an ambiguous backup")
    folder = Path(backup_dir)
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / f"prepcompass-documents-{stamp}.tar.gz"
    with tarfile.open(target, "w:gz") as archive:
        for path in files:
            archive.add(path, arcname=path.relative_to(root).as_posix(), recursive=False)
    return str(target)


def restore_files(archive_path: str | Path, files_path: str | Path) -> int:
    """Safely restore regular files beneath the configured document root."""
    source = Path(archive_path).expanduser().resolve()
    if not source.is_file():
        raise FileNotFoundError(source)
    root = Path(files_path).expanduser().resolve()
    root.mkdir(parents=True, exist_ok=True)
    restored = 0
    with tarfile.open(source, "r:gz") as archive:
        members = archive.getmembers()
        for member in members:
            name = PurePosixPath(member.name)
            if name.is_absolute() or not name.parts or any(part in {"", ".", ".."} for part in name.parts):
                raise ValueError(f"Unsafe path in document backup: {member.name}")
            if not (member.isfile() or member.isdir()):
                raise ValueError(f"Unsupported file type in document backup: {member.name}")
            target = (root / Path(*name.parts)).resolve()
            if target != root and root not in target.parents:
                raise ValueError(f"Document backup path escapes storage root: {member.name}")
        for member in members:
            target = root / Path(*PurePosixPath(member.name).parts)
            if member.isdir():
                target.mkdir(parents=True, exist_ok=True)
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            stream = archive.extractfile(member)
            if stream is None:
                raise ValueError(f"Could not read document backup member: {member.name}")
            with stream, target.open("wb") as output:
                shutil.copyfileobj(stream, output)
            restored += 1
    return restored


def backup(database_url, sqlite_path, backup_dir, files_path=None):
    folder = Path(backup_dir)
    folder.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    if database_url.startswith(("postgres://", "postgresql://")):
        target = folder / f"prepcompass-postgres-{stamp}.dump"
        subprocess.run(
            ["pg_dump", "--format=custom", "--no-owner", "--file", str(target), database_url],
            check=True,
        )
    else:
        source = Path(sqlite_path)
        if not source.exists():
            raise FileNotFoundError(source)
        target = folder / f"prepcompass-sqlite-{stamp}.db"
        src = sqlite3.connect(str(source))
        dst = sqlite3.connect(str(target))
        try:
            src.backup(dst)
        finally:
            dst.close()
            src.close()
    return str(target)


def restore(backup_path, database_url, sqlite_path):
    source = Path(backup_path)
    if not source.exists():
        raise FileNotFoundError(source)
    if database_url.startswith(("postgres://", "postgresql://")):
        subprocess.run(
            ["pg_restore", "--clean", "--if-exists", "--no-owner", "--dbname", database_url, str(source)],
            check=True,
        )
    else:
        target = Path(sqlite_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)
    return True


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--backup-dir", default=os.getenv("BACKUP_DIR", "/app/data/backups"))
    parser.add_argument("--restore")
    parser.add_argument("--restore-files", help="Explicit document archive to restore")
    parser.add_argument("--files-path", default=os.getenv("PREPCOMPASS_DOCUMENTS_PATH", "/app/data/documents"))
    parser.add_argument("--sqlite-path", default=os.getenv("DATABASE_PATH", "/app/data/prepcompass.db"))
    parser.add_argument(
        "--sqlite-only",
        action="store_true",
        help="Back up or restore the SQLite migration source even when DATABASE_URL points to PostgreSQL.",
    )
    args = parser.parse_args()
    url = "" if args.sqlite_only else os.getenv("DATABASE_URL", "")
    if args.restore:
        restore(args.restore, url, args.sqlite_path)
        print("Database restore completed.")
    else:
        database_archive = backup(url, args.sqlite_path, args.backup_dir)
        print("Database backup created:", database_archive)
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        files_archive = backup_files(args.files_path, args.backup_dir, stamp)
        if files_archive:
            print("Document backup created:", files_archive)
        else:
            print("No document files found; no document archive created.")
    if args.restore_files:
        count = restore_files(args.restore_files, args.files_path)
        print(f"Document restore completed: {count} file(s).")


if __name__ == "__main__":
    main()
