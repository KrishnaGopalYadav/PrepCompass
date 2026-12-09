"""SQLite/PostgreSQL compatibility layer with bounded per-process PostgreSQL pooling."""
from __future__ import annotations
import os, re, sqlite3 as _sqlite3, threading
from collections.abc import Mapping

IntegrityError = _sqlite3.IntegrityError
OperationalError = _sqlite3.OperationalError
Error = _sqlite3.Error
Row = _sqlite3.Row
Connection = object

_POOLS = {}
_POOL_LOCK = threading.Lock()


def _postgres_pool(url: str):
    # One pool per distinct DSN in each application process. Keep max_size bounded;
    # total possible connections = replicas * workers * DB_POOL_MAX_SIZE.
    with _POOL_LOCK:
        pool = _POOLS.get(url)
        if pool is None:
            try:
                from psycopg_pool import ConnectionPool
            except ImportError as exc:
                raise RuntimeError("PostgreSQL selected but psycopg_pool is missing") from exc
            minimum = max(0, int(os.getenv("DB_POOL_MIN_SIZE", "1")))
            maximum = max(1, int(os.getenv("DB_POOL_MAX_SIZE", "10")))
            minimum = min(minimum, maximum)
            pool = ConnectionPool(
                conninfo=url,
                min_size=minimum,
                max_size=maximum,
                timeout=float(os.getenv("DB_POOL_TIMEOUT", "10")),
                max_lifetime=float(os.getenv("DB_POOL_MAX_LIFETIME", "1800")),
                kwargs={"connect_timeout": 10},
                open=True,
                name="prepcompass-postgres",
            )
            _POOLS[url] = pool
        return pool


def pool_status():
    with _POOL_LOCK:
        pools = list(_POOLS.values())
    return {
        "backend": "psycopg_pool" if pools else "not_initialized",
        "pool_count": len(pools),
        "pools": [pool.get_stats() for pool in pools],
    }


class HybridRow(Mapping):
    def __init__(self, values, names):
        self._values=tuple(values); self._names=tuple(names); self._map=dict(zip(self._names,self._values))
    def __getitem__(self,key): return self._values[key] if isinstance(key,int) else self._map[key]
    def __iter__(self): return iter(self._names)
    def __len__(self): return len(self._names)

class _EmptyCursor:
    description=None; rowcount=0
    def fetchone(self): return None
    def fetchall(self): return []
    def fetchmany(self,size=None): return []
    def __iter__(self): return iter(())

class PgCursor:
    def __init__(self,cursor,row_factory):
        self._cursor=cursor; self._row_factory=row_factory; self.lastrowid=None
        self._rowcount=cursor.rowcount
        self.description=cursor.description
        self._names=[c.name for c in cursor.description] if cursor.description else []
    @property
    def rowcount(self): return self._rowcount
    def _wrap(self,row):
        if row is None: return None
        return HybridRow(row,self._names) if self._row_factory is Row else row
    def fetchone(self): return self._wrap(self._cursor.fetchone())
    def fetchall(self): return [self._wrap(r) for r in self._cursor.fetchall()]
    def fetchmany(self,size=None): return [self._wrap(r) for r in (self._cursor.fetchmany(size) if size else self._cursor.fetchmany())]
    def __iter__(self):
        for r in self._cursor: yield self._wrap(r)

class PgConnection:
    def __init__(self,url,timeout=15):
        try:
            from psycopg.rows import tuple_row
        except ImportError as exc: raise RuntimeError("PostgreSQL selected but psycopg is missing") from exc
        self._pool = _postgres_pool(url)
        self._conn = self._pool.getconn(timeout=float(os.getenv("DB_POOL_TIMEOUT", "10")))
        self._conn.row_factory = tuple_row
        self.row_factory=Row
        self.is_postgres=True
        self._returned=False
    def _sql(self,sql,returning=True):
        raw=sql.strip()
        if re.match(r"PRAGMA\s+foreign_keys",raw,re.I): return None
        m=re.match(r"PRAGMA\s+table_info\(([^)]+)\)",raw,re.I)
        if m:
            return ("SELECT (ordinal_position-1) AS cid,column_name AS name,data_type AS type,"
                    "CASE WHEN is_nullable='NO' THEN 1 ELSE 0 END AS is_not_null,column_default AS dflt_value,"
                    "CASE WHEN column_default LIKE 'nextval%%' THEN 1 ELSE 0 END AS pk "
                    "FROM information_schema.columns WHERE table_schema=current_schema() AND table_name=%s "
                    "ORDER BY ordinal_position",(m.group(1).strip('" '),))
        sql=re.sub(r"INTEGER\s+PRIMARY\s+KEY\s+AUTOINCREMENT","BIGSERIAL PRIMARY KEY",sql,flags=re.I)
        sql=re.sub(r"\s+COLLATE\s+NOCASE","",sql,flags=re.I)
        sql=re.sub(r"date\('now'\)","CURRENT_DATE",sql,flags=re.I)
        sql=re.sub(r"\bdate\(([^()]*(?:\([^()]*\)[^()]*)*)\)",r"CAST((\1) AS DATE)",sql,flags=re.I)
        sql=re.sub(r"\\bjson_array_length\\s*\\(([^()]+)\\)",r"jsonb_array_length((\\1)::jsonb)",sql,flags=re.I)
        ignored=bool(re.match(r"INSERT\s+OR\s+IGNORE\s+INTO",sql,re.I))
        replaced=bool(re.match(r"INSERT\s+OR\s+REPLACE\s+INTO",sql,re.I))
        sql=re.sub(r"^INSERT\s+OR\s+(?:IGNORE|REPLACE)\s+INTO","INSERT INTO",sql,flags=re.I)
        sql=sql.replace("?","%s")
        if ignored: sql += " ON CONFLICT DO NOTHING"
        elif replaced:
            m=re.search(r"INSERT INTO\s+([\w]+)\s*\(([^)]+)\)",sql,re.I)
            if m:
                cols=[c.strip() for c in m.group(2).split(",")]
                sets=", ".join(f"{c}=EXCLUDED.{c}" for c in cols if c.lower()!="id")
                sql += " ON CONFLICT DO UPDATE SET "+(sets or f"{cols[0]}=EXCLUDED.{cols[0]}")
        if returning and re.match(r"INSERT INTO",sql,re.I) and " RETURNING " not in sql.upper():
            table=re.search(r"INSERT INTO\s+([\w]+)",sql,re.I).group(1).lower()
            no_id={"oauth_states","planner_profiles","notification_preferences","current_affairs_user_item_state","optional_subject_catalog","optional_subject_conflicts","syllabus_crosswalks","schema_migrations","knowledge_index_state","exam_catalog","resource_sources","discovered_pdf_links","pyq_link_mappings","syllabus_sources","current_affairs_exam_tags","current_affairs_topic_tags","learning_topic_mastery","learning_revision_schedule","pyq_collections","mock_test_questions","mock_responses","syllabus_nodes","syllabus_node_resource_links","syllabus_node_auto_mappings","candidate_optional_subjects","source_ingestion_state","topic_material_generation_state","practice_generation_state"}
            if table not in no_id: sql += " RETURNING id"
        return sql
    def execute(self,sql,params=()):
        translated=self._sql(sql)
        if translated is None: return PgCursor(self._conn.execute("SELECT 1"),self.row_factory)
        cur=self._conn.cursor()
        try:
            if isinstance(translated,tuple): cur.execute(translated[0],translated[1])
            else: cur.execute(translated,params or ())
        except Exception as exc: self._raise_compatible(exc)
        result=PgCursor(cur,self.row_factory)
        if result.description and result._names==["id"] and re.match(r"INSERT INTO",sql.strip(),re.I):
            row=cur.fetchone(); result.lastrowid=row[0] if row else None
            result._cursor=_EmptyCursor()
        return result
    def executemany(self,sql,seq):
        translated=self._sql(sql,returning=False)
        cur=self._conn.cursor()
        try: cur.executemany(translated,seq)
        except Exception as exc: self._raise_compatible(exc)
        return PgCursor(cur,self.row_factory)
    def _raise_compatible(self,exc):
        try:
            import psycopg
            if isinstance(exc,psycopg.IntegrityError): raise IntegrityError(str(exc)) from exc
            if isinstance(exc,psycopg.OperationalError): raise OperationalError(str(exc)) from exc
        except ImportError: pass
        raise exc
    def commit(self): self._conn.commit()
    def rollback(self): self._conn.rollback()
    def close(self):
        if not self._returned:
            try:
                if not self._conn.closed:
                    self._conn.rollback()
            finally:
                self._pool.putconn(self._conn)
                self._returned=True
    def __enter__(self): return self
    def __exit__(self,typ,value,tb):
        try: self.commit() if typ is None else self.rollback()
        finally: self.close()
        return False

def connect(database_path=None,timeout=15,**kwargs):
    target=str(database_path or "")
    url=target if target.startswith(("postgres://","postgresql://")) else (os.getenv("DATABASE_URL","").strip() if not target else "")
    if url.startswith(("postgres://","postgresql://")): return PgConnection(url,timeout)
    path=target or os.getenv("DATABASE_PATH","data/prepcompass.db")
    row_factory=kwargs.pop("row_factory",Row)
    connection=_sqlite3.connect(path,timeout=timeout,**kwargs)
    connection.row_factory=row_factory
    return connection
