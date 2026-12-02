"""One-time, resumable SQLite -> PostgreSQL data migration."""
from __future__ import annotations
import argparse, os, sqlite3
from datetime import datetime, timezone
from pathlib import Path
from app import db

def _ordered_tables(source):
    names=[r[0] for r in source.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")]
    deps={name:set() for name in names}
    for name in names:
        for row in source.execute('PRAGMA foreign_key_list("'+name+'")'):
            if row[2] in deps and row[2]!=name: deps[name].add(row[2])
    ordered=[]
    while deps:
        ready=sorted(name for name,requires in deps.items() if not requires)
        if not ready: ready=[sorted(deps)[0]]
        for name in ready: ordered.append(name); deps.pop(name,None)
        for requires in deps.values(): requires.difference_update(ready)
    return ordered

def migrate(source_path: str,target_url: str):
    source_file=Path(source_path).expanduser().resolve()
    if not source_file.exists(): raise FileNotFoundError(f"SQLite source database not found: {source_file}")
    stamp=datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    backup=source_file.with_name(source_file.stem+f".pre-postgres-{stamp}"+source_file.suffix)
    src=sqlite3.connect(str(source_file)); src.row_factory=sqlite3.Row
    backup_conn=sqlite3.connect(str(backup))
    try: src.backup(backup_conn)
    finally: backup_conn.close()
    dst=db.connect(target_url); copied={}
    try:
        dst.execute("""CREATE TABLE IF NOT EXISTS schema_migrations(
            version TEXT PRIMARY KEY,applied_at TEXT NOT NULL,description TEXT NOT NULL)""")
        for table in _ordered_tables(src):
            source_cols=[r[1] for r in src.execute('PRAGMA table_info("'+table+'")')]
            target_cols=[r[1] for r in dst.execute('PRAGMA table_info("'+table+'")')]
            cols=[column for column in source_cols if column in target_cols]
            if not cols: continue
            quoted=",".join('"'+column+'"' for column in cols)
            rows=src.execute('SELECT '+quoted+' FROM "'+table+'"').fetchall()
            if not rows: copied[table]=0; continue
            placeholders=",".join(["%s"]*len(cols))
            dst.executemany('INSERT INTO "'+table+'" ('+quoted+') VALUES ('+placeholders+') ON CONFLICT DO NOTHING',
                            [tuple(row[column] for column in cols) for row in rows])
            copied[table]=len(rows)
        serials=dst.execute("""SELECT table_name,column_name FROM information_schema.columns
            WHERE table_schema=current_schema() AND column_default LIKE 'nextval%%'""").fetchall()
        for row in serials:
            table,column=row[0],row[1]
            dst.execute("SELECT setval(pg_get_serial_sequence(%s,%s),GREATEST(COALESCE((SELECT MAX("+column+") FROM "+table+"),1),1),(SELECT COUNT(*)>0 FROM "+table+"))",(table,column))
        dst.execute("INSERT INTO schema_migrations(version,applied_at,description) VALUES(?,?,?) ON CONFLICT DO NOTHING",
                    ("0001_sqlite_import",datetime.now(timezone.utc).isoformat(),"Imported legacy SQLite records"))
        counts={}
        for table,source_count in copied.items():
            target_count=dst.execute('SELECT COUNT(*) FROM "'+table+'"').fetchone()[0]
            if target_count<source_count: raise RuntimeError(f"Validation failed for {table}: target={target_count}, source={source_count}")
            counts[table]={"source_rows":source_count,"target_rows":target_count}
        dst.commit()
        return {"status":"completed","backup":str(backup),"tables":counts}
    except Exception:
        dst.rollback()
        raise
    finally:
        src.close(); dst.close()

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--source",default=os.getenv("SQLITE_IMPORT_PATH","/app/data/prepcompass.db"))
    parser.add_argument("--target-url",default=os.getenv("DATABASE_URL",""))
    args=parser.parse_args()
    if not args.target_url.startswith(("postgres://","postgresql://")): parser.error("Set DATABASE_URL to PostgreSQL or pass --target-url.")
    # Build the complete, current schema before importing legacy rows.
    import app.main  # noqa: F401
    print(migrate(args.source,args.target_url))

if __name__=="__main__": main()
