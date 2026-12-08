from pathlib import Path
import tarfile

import pytest

from app.db_backup import backup, backup_files, restore_files


def test_sqlite_backup_remains_compatible_and_archives_document_store(tmp_path):
    source = tmp_path / "source.db"
    import sqlite3
    connection = sqlite3.connect(source)
    connection.execute("CREATE TABLE sample (id INTEGER PRIMARY KEY, value TEXT)")
    connection.execute("INSERT INTO sample(value) VALUES ('retained')")
    connection.commit()
    connection.close()

    documents = tmp_path / "documents"
    (documents / "nested").mkdir(parents=True)
    (documents / "nested" / "paper.pdf").write_bytes(b"%PDF-test")
    backup_dir = tmp_path / "backups"

    database_archive = backup("", source, backup_dir)
    assert Path(database_archive).is_file()

    document_archive = backup_files(documents, backup_dir, "teststamp")
    assert document_archive is not None
    assert Path(document_archive).is_file()

    restored = tmp_path / "restored-documents"
    assert restore_files(document_archive, restored) == 1
    assert (restored / "nested" / "paper.pdf").read_bytes() == b"%PDF-test"


def test_restore_files_rejects_path_traversal(tmp_path):
    archive_path = tmp_path / "malicious.tar.gz"
    with tarfile.open(archive_path, "w:gz") as archive:
        payload = tmp_path / "payload.txt"
        payload.write_text("not safe")
        info = tarfile.TarInfo("../outside.txt")
        info.size = payload.stat().st_size
        with payload.open("rb") as stream:
            archive.addfile(info, stream)

    with pytest.raises(ValueError, match="Unsafe path"):
        restore_files(archive_path, tmp_path / "restore")
    assert not (tmp_path / "outside.txt").exists()


def test_backup_files_returns_none_for_missing_or_empty_directory(tmp_path):
    assert backup_files(tmp_path / "missing", tmp_path / "backups", "stamp") is None
    empty = tmp_path / "empty"
    empty.mkdir()
    assert backup_files(empty, tmp_path / "backups", "stamp") is None
