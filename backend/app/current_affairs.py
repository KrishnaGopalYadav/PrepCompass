"""Curated, rights-aware current-affairs feed discovery."""
from __future__ import annotations
import hashlib, html, json, re, sqlite3, xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
from urllib.parse import urlparse
from typing import Callable
import httpx

MAX_FEED_BYTES=2_000_000
MAX_ITEMS_PER_RUN=100
SOURCES=[
{"source_key":"pib_press_releases","name":"Press Information Bureau — Press Releases","publisher":"Press Information Bureau, Government of India","source_type":"government_press_release","base_url":"https://pib.gov.in/","feed_url":"https://pib.gov.in/RssMain.aspx?ModId=6&Lang=1&Regid=3","allowed_host":"pib.gov.in","trust_tier":"primary_official","exam_ids":["upsc_cse","upsc_ifos","uppsc_pcs","uppsc_acf_rfo"],"enabled":True},
{"source_key":"upsc","name":"Union Public Service Commission","publisher":"Union Public Service Commission","source_type":"exam_authority","base_url":"https://upsc.gov.in/","feed_url":None,"allowed_host":"upsc.gov.in","trust_tier":"primary_official","exam_ids":["upsc_cse","upsc_ifos"],"enabled":False},
{"source_key":"uppsc","name":"Uttar Pradesh Public Service Commission","publisher":"Uttar Pradesh Public Service Commission","source_type":"exam_authority","base_url":"https://uppsc.up.nic.in/","feed_url":None,"allowed_host":"uppsc.up.nic.in","trust_tier":"primary_official","exam_ids":["uppsc_pcs","uppsc_acf_rfo"],"enabled":False},
{"source_key":"moefcc","name":"Ministry of Environment, Forest and Climate Change","publisher":"Government of India","source_type":"ministry","base_url":"https://moef.gov.in/","feed_url":None,"allowed_host":"moef.gov.in","trust_tier":"primary_official","exam_ids":["upsc_cse","upsc_ifos","uppsc_pcs","uppsc_acf_rfo"],"enabled":False},
{"source_key":"rbi","name":"Reserve Bank of India","publisher":"Reserve Bank of India","source_type":"regulator","base_url":"https://www.rbi.org.in/","feed_url":None,"allowed_host":"www.rbi.org.in","trust_tier":"primary_official","exam_ids":["upsc_cse","uppsc_pcs"],"enabled":False},
{"source_key":"prs","name":"PRS Legislative Research","publisher":"PRS Legislative Research","source_type":"secondary_research","base_url":"https://prsindia.org/","feed_url":None,"allowed_host":"prsindia.org","trust_tier":"secondary_context","exam_ids":["upsc_cse","uppsc_pcs"],"enabled":False},
]
class TextOnly(HTMLParser):
 def __init__(self): super().__init__(); self.parts=[]
 def handle_data(self,data): self.parts.append(data)
def clean_text(value,limit=3000):
 p=TextOnly(); p.feed(value or "")
 return re.sub(r"\s+"," ",html.unescape(" ".join(p.parts))).strip()[:limit]
def ensure_current_affairs_schema(path):
 with sqlite3.connect(path) as db:
  db.execute("""CREATE TABLE IF NOT EXISTS current_affairs_sources(id INTEGER PRIMARY KEY AUTOINCREMENT,source_key TEXT NOT NULL UNIQUE,name TEXT NOT NULL,publisher TEXT NOT NULL,source_type TEXT NOT NULL,base_url TEXT NOT NULL,feed_url TEXT,allowed_host TEXT NOT NULL,trust_tier TEXT NOT NULL,exam_ids_json TEXT NOT NULL,enabled INTEGER NOT NULL DEFAULT 0,last_checked_at TEXT,last_success_at TEXT,last_error TEXT,created_at TEXT NOT NULL)""")
  db.execute("""CREATE TABLE IF NOT EXISTS current_affairs_items(id INTEGER PRIMARY KEY AUTOINCREMENT,source_id INTEGER NOT NULL REFERENCES current_affairs_sources(id),external_id TEXT NOT NULL,canonical_url TEXT NOT NULL,title TEXT NOT NULL,summary TEXT NOT NULL DEFAULT '',published_at TEXT,discovered_at TEXT NOT NULL,content_hash TEXT NOT NULL,review_status TEXT NOT NULL DEFAULT 'pending_review' CHECK(review_status IN ('pending_review','approved','rejected')),reviewed_by_user_id INTEGER,reviewed_at TEXT,review_note TEXT NOT NULL DEFAULT '',UNIQUE(source_id,external_id))""")
  db.execute("CREATE INDEX IF NOT EXISTS idx_current_affairs_review_date ON current_affairs_items(review_status,published_at DESC)")
  now=datetime.now(timezone.utc).isoformat()
  for s in SOURCES:
   db.execute("""INSERT OR IGNORE INTO current_affairs_sources(source_key,name,publisher,source_type,base_url,feed_url,allowed_host,trust_tier,exam_ids_json,enabled,created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)""",(s["source_key"],s["name"],s["publisher"],s["source_type"],s["base_url"],s["feed_url"],s["allowed_host"],s["trust_tier"],json.dumps(s["exam_ids"]),int(s["enabled"]),now))
def _safe_url(url,host):
 p=urlparse(url); return p.scheme=="https" and p.hostname==host and not p.username and not p.password
def _fetch(url):
 with httpx.Client(timeout=15,follow_redirects=False,headers={"User-Agent":"PrepCompass/0.1","Accept":"application/rss+xml, application/atom+xml, application/xml, text/xml"}) as c:
  r=c.get(url); r.raise_for_status()
  if r.is_redirect: raise ValueError("Feed redirects are not followed; verify and update the curated URL.")
  if len(r.content)>MAX_FEED_BYTES: raise ValueError("Feed exceeds the 2 MB safety limit.")
  return r.content
def _value(node,*names):
 for child in list(node):
  tag=child.tag.rsplit("}",1)[-1].lower()
  if tag in names:
   href=child.attrib.get("href")
   return (href or "".join(child.itertext())).strip()
 return ""
def parse_feed(payload,allowed_host):
 if len(payload)>MAX_FEED_BYTES: raise ValueError("Feed exceeds the 2 MB safety limit.")
 root=ET.fromstring(payload); nodes=[n for n in root.iter() if n.tag.rsplit("}",1)[-1].lower() in {"item","entry"}]
 out=[]
 for n in nodes[:MAX_ITEMS_PER_RUN]:
  title=clean_text(_value(n,"title"),500); link=_value(n,"link"); parsed=urlparse(link)
  if not title or parsed.scheme!="https" or parsed.hostname!=allowed_host: continue
  summary=clean_text(_value(n,"description","summary","content"),3000)
  published=_value(n,"pubdate","published","updated","date")
  try: published=parsedate_to_datetime(published).astimezone(timezone.utc).isoformat()
  except (TypeError,ValueError,OverflowError):
   try: published=datetime.fromisoformat(published.replace("Z","+00:00")).isoformat()
   except (TypeError,ValueError): published=None
  identity=(_value(n,"guid","id") or link)[:1000]
  digest=hashlib.sha256((title+"\n"+summary+"\n"+link).encode()).hexdigest()
  out.append({"external_id":identity,"canonical_url":link,"title":title,"summary":summary,"published_at":published,"content_hash":digest})
 return out
def list_sources(path):
 with sqlite3.connect(path) as db:
  db.row_factory=sqlite3.Row; rows=db.execute("SELECT * FROM current_affairs_sources ORDER BY trust_tier,name").fetchall()
 out=[]
 for row in rows:
  x=dict(row); x["exam_ids"]=json.loads(x.pop("exam_ids_json")); x["has_feed"]=bool(x["feed_url"]); x.pop("feed_url"); x.pop("allowed_host"); out.append(x)
 return out
def list_items(path,status="pending_review",limit=50):
 with sqlite3.connect(path) as db:
  db.row_factory=sqlite3.Row
  rows=db.execute("""SELECT i.id,i.title,i.summary,i.canonical_url,i.published_at,i.discovered_at,i.review_status,i.review_note,s.name source_name,s.publisher,s.trust_tier,s.exam_ids_json FROM current_affairs_items i JOIN current_affairs_sources s ON s.id=i.source_id WHERE (?='all' OR i.review_status=?) ORDER BY COALESCE(i.published_at,i.discovered_at) DESC LIMIT ?""",(status,status,max(1,min(limit,100)))).fetchall()
 return [{**dict(r),"exam_ids":json.loads(r["exam_ids_json"])} for r in rows]
def ingest_source(path,source_id,fetcher:Callable[[str],bytes]|None=None):
 now=datetime.now(timezone.utc).isoformat()
 with sqlite3.connect(path) as db:
  db.row_factory=sqlite3.Row; s=db.execute("SELECT * FROM current_affairs_sources WHERE id=?",(source_id,)).fetchone()
  if not s: raise LookupError("Source not found.")
  if not s["enabled"] or not s["feed_url"]: raise ValueError("This source is registered for reference only; feed ingestion is not enabled.")
  if not _safe_url(s["feed_url"],s["allowed_host"]): raise ValueError("Configured feed URL failed the source host allowlist.")
  try:
   entries=parse_feed((fetcher or _fetch)(s["feed_url"]),s["allowed_host"]); inserted=0
   for e in entries:
    cur=db.execute("""INSERT OR IGNORE INTO current_affairs_items(source_id,external_id,canonical_url,title,summary,published_at,discovered_at,content_hash) VALUES(?,?,?,?,?,?,?,?)""",(source_id,e["external_id"],e["canonical_url"],e["title"],e["summary"],e["published_at"],now,e["content_hash"]))
    inserted+=cur.rowcount
   db.execute("UPDATE current_affairs_sources SET last_checked_at=?,last_success_at=?,last_error=NULL WHERE id=?",(now,now,source_id))
   return {"source_id":source_id,"discovered":len(entries),"new_items":inserted,"status":"completed"}
  except Exception as exc:
   db.execute("UPDATE current_affairs_sources SET last_checked_at=?,last_error=? WHERE id=?",(now,str(exc)[:500],source_id))
   if isinstance(exc,(ValueError,LookupError)): raise
   return {"source_id":source_id,"discovered":0,"new_items":0,"status":"failed","error":str(exc)[:300]}
def review_item(path,item_id,user_id,decision,note=""):
 if decision not in {"approved","rejected"}: raise ValueError("Decision must be approved or rejected.")
 with sqlite3.connect(path) as db:
  cur=db.execute("UPDATE current_affairs_items SET review_status=?,reviewed_by_user_id=?,reviewed_at=?,review_note=? WHERE id=?",(decision,user_id,datetime.now(timezone.utc).isoformat(),clean_text(note,1000),item_id))
  if cur.rowcount!=1: raise LookupError("Current-affairs item not found.")
  row=db.execute("SELECT id,title,review_status,reviewed_at FROM current_affairs_items WHERE id=?",(item_id,)).fetchone()
 return {"id":row[0],"title":row[1],"review_status":row[2],"reviewed_at":row[3]}
