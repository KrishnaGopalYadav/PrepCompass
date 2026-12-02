"""Create and restore consistent SQLite or PostgreSQL backups."""
from __future__ import annotations
import argparse, os, shutil, sqlite3, subprocess
from datetime import datetime, timezone
from pathlib import Path

def backup(database_url, sqlite_path, backup_dir):
    folder=Path(backup_dir); folder.mkdir(parents=True,exist_ok=True)
    stamp=datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    if database_url.startswith(("postgres://","postgresql://")):
        target=folder/f"prepcompass-postgres-{stamp}.dump"
        subprocess.run(["pg_dump","--format=custom","--no-owner","--file",str(target),database_url],check=True)
    else:
        source=Path(sqlite_path)
        if not source.exists(): raise FileNotFoundError(source)
        target=folder/f"prepcompass-sqlite-{stamp}.db"
        src=sqlite3.connect(str(source)); dst=sqlite3.connect(str(target))
        try: src.backup(dst)
        finally: dst.close(); src.close()
    return str(target)

def restore(backup_path,database_url,sqlite_path):
    source=Path(backup_path)
    if not source.exists(): raise FileNotFoundError(source)
    if database_url.startswith(("postgres://","postgresql://")):
        subprocess.run(["pg_restore","--clean","--if-exists","--no-owner","--dbname",database_url,str(source)],check=True)
    else:
        target=Path(sqlite_path); target.parent.mkdir(parents=True,exist_ok=True)
        shutil.copy2(source,target)
    return True

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--backup-dir",default=os.getenv("BACKUP_DIR","/app/data/backups"))
    p.add_argument("--restore")
    p.add_argument("--sqlite-path",default=os.getenv("DATABASE_PATH","/app/data/prepcompass.db"))
    p.add_argument("--sqlite-only",action="store_true",help="Back up or restore the SQLite migration source even when DATABASE_URL points to PostgreSQL.")
    a=p.parse_args(); url="" if a.sqlite_only else os.getenv("DATABASE_URL","")
    if a.restore: restore(a.restore,url,a.sqlite_path); print("Restore completed.")
    else: print("Backup created:",backup(url,a.sqlite_path,a.backup_dir))
if __name__=="__main__": main()
