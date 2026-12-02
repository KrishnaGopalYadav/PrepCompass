"""Optional local Ollama embeddings for semantic retrieval. No hosted paid API is used."""
from __future__ import annotations
import json, math, os
from datetime import datetime, timezone
import httpx
from app import db as sqlite3

def _now():
    return datetime.now(timezone.utc).isoformat()

def _validate(vectors, expected=None):
    if not isinstance(vectors, list) or (expected is not None and len(vectors) != expected):
        raise ValueError("Embedding response count is invalid")
    output=[]; dimensions=None
    for vector in vectors:
        if not isinstance(vector, list) or not vector:
            raise ValueError("Embedding vector is invalid")
        values=[float(x) for x in vector]
        if any(not math.isfinite(x) for x in values) or not any(values):
            raise ValueError("Embedding vector contains invalid values")
        dimensions=dimensions or len(values)
        if len(values) != dimensions:
            raise ValueError("Embedding dimensions are inconsistent")
        output.append(values)
    return output

def ollama_embed(texts):
    base=os.getenv("OLLAMA_BASE_URL","http://host.docker.internal:11434/v1").rstrip("/")
    endpoint=base if base.endswith("/v1") else base+"/v1"
    model=os.getenv("OLLAMA_EMBEDDING_MODEL","nomic-embed-text")
    response=httpx.post(endpoint+"/embeddings",json={"model":model,"input":texts},
                        timeout=float(os.getenv("OLLAMA_EMBEDDING_TIMEOUT_SECONDS","30")))
    response.raise_for_status()
    data=response.json().get("data",[])
    data.sort(key=lambda x:x.get("index",0))
    return _validate([x.get("embedding") for x in data],len(texts))

def ensure_semantic_schema(path):
    with sqlite3.connect(path) as db:
        db.execute("""CREATE TABLE IF NOT EXISTS knowledge_embeddings(
            chunk_id INTEGER PRIMARY KEY REFERENCES knowledge_chunks(id) ON DELETE CASCADE,
            embedding_json TEXT NOT NULL, model TEXT NOT NULL, dimensions INTEGER NOT NULL,
            embedded_at TEXT NOT NULL)""")
        db.execute("CREATE INDEX IF NOT EXISTS idx_knowledge_embeddings_model ON knowledge_embeddings(model)")

def index_semantic_embeddings(path,user_id,batch_size=32,embedder=None):
    ensure_semantic_schema(path)
    batch_size=max(1,min(int(batch_size),128)); embed=embedder or ollama_embed
    model=os.getenv("OLLAMA_EMBEDDING_MODEL","nomic-embed-text")
    with sqlite3.connect(path,timeout=30) as db:
        db.row_factory=sqlite3.Row
        rows=db.execute("""SELECT k.id,k.title,k.text_content FROM knowledge_chunks k
            LEFT JOIN knowledge_embeddings e ON e.chunk_id=k.id
            WHERE (k.owner_user_id IS NULL OR k.owner_user_id=?) AND (e.chunk_id IS NULL OR e.model<>?)
            ORDER BY k.id LIMIT 5000""",(user_id,model)).fetchall()
    count=0
    for offset in range(0,len(rows),batch_size):
        batch=rows[offset:offset+batch_size]
        texts=[r["title"]+"\n"+r["text_content"] for r in batch]
        vectors=_validate(embed(texts),len(batch))
        with sqlite3.connect(path,timeout=30) as db:
            db.executemany("""INSERT INTO knowledge_embeddings(chunk_id,embedding_json,model,dimensions,embedded_at)
                VALUES(?,?,?,?,?) ON CONFLICT(chunk_id) DO UPDATE SET embedding_json=excluded.embedding_json,
                model=excluded.model,dimensions=excluded.dimensions,embedded_at=excluded.embedded_at""",
                [(r["id"],json.dumps(v),model,len(v),_now()) for r,v in zip(batch,vectors)])
        count+=len(batch)
    with sqlite3.connect(path) as db:
        total=db.execute("SELECT COUNT(*) FROM knowledge_chunks WHERE owner_user_id IS NULL OR owner_user_id=?",(user_id,)).fetchone()[0]
        done=db.execute("""SELECT COUNT(*) FROM knowledge_embeddings e JOIN knowledge_chunks k ON k.id=e.chunk_id
            WHERE (k.owner_user_id IS NULL OR k.owner_user_id=?) AND e.model=?""",(user_id,model)).fetchone()[0]
    return {"embedded_now":count,"semantic_embedded_chunks":done,"accessible_chunks":total,
            "remaining":max(0,total-done),"model":model}

def semantic_retrieve(path,user_id,query,exam_id=None,stage=None,limit=20,embedder=None):
    ensure_semantic_schema(path)
    with sqlite3.connect(path,timeout=20) as db:
        db.row_factory=sqlite3.Row
        clauses=["(k.owner_user_id IS NULL OR k.owner_user_id=?)"]; params=[user_id]
        if exam_id: clauses.append("k.exam_id=?"); params.append(exam_id)
        if stage: clauses.append("k.stage=?"); params.append(stage)
        where=" AND ".join(clauses)
        rows=db.execute(f"""SELECT k.*,e.embedding_json FROM knowledge_embeddings e
            JOIN knowledge_chunks k ON k.id=e.chunk_id WHERE e.model=? AND {where}""",[os.getenv("OLLAMA_EMBEDDING_MODEL","nomic-embed-text")]+params).fetchall()
    if not rows: return []
    embed=embedder or ollama_embed
    query_vector=_validate(embed([query]),1)[0]
    qnorm=math.sqrt(sum(x*x for x in query_vector))
    results=[]
    for row in rows:
        try: vector=json.loads(row["embedding_json"])
        except (TypeError,ValueError): continue
        if len(vector)!=len(query_vector): continue
        norm=math.sqrt(sum(x*x for x in vector))
        if not norm or not qnorm: continue
        similarity=sum(a*b for a,b in zip(query_vector,vector))/(qnorm*norm)
        if similarity < 0.25: continue
        item=dict(row); item.pop("embedding_json",None)
        try: item["topic_ids"]=json.loads(item.get("topic_ids_json") or "[]")
        except (TypeError,ValueError): item["topic_ids"]=[]
        item["relevance"]=round(max(0,min(1,(similarity+1)/2)),3)
        item["retrieval_method"]="semantic"
        results.append(item)
    results.sort(key=lambda x:x["relevance"],reverse=True)
    return results[:max(1,min(limit,50))]

def semantic_status(path,user_id):
    ensure_semantic_schema(path)
    with sqlite3.connect(path) as db:
        total=db.execute("SELECT COUNT(*) FROM knowledge_chunks WHERE owner_user_id IS NULL OR owner_user_id=?",(user_id,)).fetchone()[0]
        done=db.execute("""SELECT COUNT(*) FROM knowledge_embeddings e JOIN knowledge_chunks k ON k.id=e.chunk_id
            WHERE (k.owner_user_id IS NULL OR k.owner_user_id=?) AND e.model=?""",(user_id,os.getenv("OLLAMA_EMBEDDING_MODEL","nomic-embed-text"))).fetchone()[0]
    return {"enabled":done>0,"semantic_embedded_chunks":done,"accessible_chunks":total,
            "coverage_percent":round(done*100/total,1) if total else 0,
            "model":os.getenv("OLLAMA_EMBEDDING_MODEL","nomic-embed-text")}
