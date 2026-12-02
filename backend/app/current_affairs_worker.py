"""Periodic local current-affairs polling worker; discoveries stay pending review."""
import os,signal,time
from datetime import datetime,timezone
from pathlib import Path
from app.current_affairs import ensure_current_affairs_schema,list_sources,ingest_source,record_job
DB=os.getenv("DATABASE_URL") or os.getenv("DATABASE_PATH",str(Path(__file__).resolve().parents[1]/"data"/"prepcompass.db"))
INTERVAL=max(900,int(os.getenv("CURRENT_AFFAIRS_POLL_SECONDS","21600")))
running=True
def stop(*_):
 global running
 running=False
def run_once():
 start=datetime.now(timezone.utc).isoformat(); total=new=0; errors=[]
 for s in list_sources(DB):
  if not s["enabled"] or not s["has_feed"]: continue
  try:
   r=ingest_source(DB,s["id"]); total+=r.get("discovered",0); new+=r.get("new_items",0)
   if r.get("status")!="completed": errors.append(s["source_key"]+":feed failed")
  except Exception as e: errors.append(s["source_key"]+":"+type(e).__name__)
 status="failed" if errors and not total else "completed_with_warnings" if errors else "completed"
 record_job(DB,"feed_poll",status,start,datetime.now(timezone.utc).isoformat(),total,new,";".join(errors))
 print(f"Current affairs poll {status}: {total} entries, {new} new",flush=True)
if __name__=="__main__":
 Path(DB).parent.mkdir(parents=True,exist_ok=True)
 ensure_current_affairs_schema(DB); signal.signal(signal.SIGTERM,stop); signal.signal(signal.SIGINT,stop)
 while running:
  run_once(); deadline=time.monotonic()+INTERVAL
  while running and time.monotonic()<deadline: time.sleep(min(5,max(1,deadline-time.monotonic())))
