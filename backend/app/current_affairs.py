"""Curated, rights-aware current-affairs feed discovery."""
from __future__ import annotations
import hashlib, html, json, re, xml.etree.ElementTree as ET
from app import db as sqlite3
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
from urllib.parse import urlparse, urljoin, parse_qs
from typing import Callable
import httpx
from app.current_affairs_relevance import classify_current_affairs, relevance_engine_status, build_relevance_context, CLASSIFIER_VERSION

MAX_FEED_BYTES=2_000_000
MAX_ITEMS_PER_RUN=100
SOURCES=[
{"source_key":"pib_press_releases","name":"Press Information Bureau — Press Releases","publisher":"Press Information Bureau, Government of India","source_type":"government_press_release","base_url":"https://pib.gov.in/","feed_url":"https://pib.gov.in/RssMain.aspx?ModId=6&Lang=1&Regid=3","allowed_host":"pib.gov.in","archive_url":"https://archive.pib.gov.in/archive2/erelease.aspx","archive_allowed_host":"archive.pib.gov.in","trust_tier":"primary_official","exam_ids":["upsc_cse","upsc_ifos","uppsc_pcs","uppsc_acf_rfo"],"enabled":True},
{"source_key":"upsc","name":"Union Public Service Commission","publisher":"Union Public Service Commission","source_type":"exam_authority","base_url":"https://upsc.gov.in/","feed_url":None,"allowed_host":"upsc.gov.in","trust_tier":"primary_official","exam_ids":["upsc_cse","upsc_ifos"],"enabled":False},
{"source_key":"uppsc","name":"Uttar Pradesh Public Service Commission","publisher":"Uttar Pradesh Public Service Commission","source_type":"exam_authority","base_url":"https://uppsc.up.nic.in/","feed_url":None,"allowed_host":"uppsc.up.nic.in","trust_tier":"primary_official","exam_ids":["uppsc_pcs","uppsc_acf_rfo"],"enabled":False},
{"source_key":"moefcc","name":"Ministry of Environment, Forest and Climate Change","publisher":"Government of India","source_type":"ministry","base_url":"https://moef.gov.in/","feed_url":None,"allowed_host":"moef.gov.in","archive_url":"https://moef.gov.in/news-and-highlights-archive","archive_allowed_host":"moef.gov.in","trust_tier":"primary_official","exam_ids":["upsc_cse","upsc_ifos","uppsc_pcs","uppsc_acf_rfo"],"enabled":False},
{"source_key":"rbi","name":"Reserve Bank of India","publisher":"Reserve Bank of India","source_type":"regulator","base_url":"https://www.rbi.org.in/","feed_url":None,"allowed_host":"www.rbi.org.in","trust_tier":"primary_official","exam_ids":["upsc_cse","uppsc_pcs"],"enabled":False},
{"source_key":"prs","name":"PRS Legislative Research","publisher":"PRS Legislative Research","source_type":"secondary_research","base_url":"https://prsindia.org/","feed_url":None,"allowed_host":"prsindia.org","trust_tier":"secondary_context","exam_ids":["upsc_cse","uppsc_pcs"],"enabled":False},
    {"source_key":"pib_features","name":"PIB — Features","publisher":"Press Information Bureau, Government of India","source_type":"government_feature","base_url":"https://pib.gov.in/","feed_url":"https://pib.gov.in/RssMain.aspx?ModId=18&Lang=1&Regid=3","allowed_host":"pib.gov.in","archive_url":"https://archive.pib.gov.in/archive2/erelease.aspx","archive_allowed_host":"archive.pib.gov.in","trust_tier":"primary_official","exam_ids":["upsc_cse","upsc_ifos","uppsc_pcs","uppsc_acf_rfo"],"enabled":True},
    {"source_key":"rbi_press_releases","name":"RBI — Press Releases","publisher":"Reserve Bank of India","source_type":"central_bank_release","base_url":"https://www.rbi.org.in/Scripts/rss.aspx","feed_url":"https://rbi.org.in/pressreleases_rss.xml","allowed_host":"rbi.org.in","archive_url":"https://www.rbi.org.in/scripts/FS_PressRelease.aspx","archive_allowed_host":"www.rbi.org.in","trust_tier":"primary_official","exam_ids":["upsc_cse","uppsc_pcs"],"enabled":True},
    {"source_key":"rbi_notifications","name":"RBI — Notifications","publisher":"Reserve Bank of India","source_type":"regulatory_notification","base_url":"https://www.rbi.org.in/Scripts/rss.aspx","feed_url":"https://rbi.org.in/notifications_rss.xml","allowed_host":"rbi.org.in","trust_tier":"primary_official","exam_ids":["upsc_cse","uppsc_pcs"],"enabled":True},
{"source_key":"up_cabinet_decisions","name":"Uttar Pradesh Government — Cabinet decisions","publisher":"Information & Public Relations Department, Government of Uttar Pradesh","source_type":"state_government_release","base_url":"https://www.information.up.gov.in/","feed_url":None,"allowed_host":"www.information.up.gov.in","archive_url":"https://www.information.up.gov.in/hi_cabinet-decision-new.aspx","archive_allowed_host":"www.information.up.gov.in,information.up.gov.in","trust_tier":"primary_official","exam_ids":["upsc_cse","upsc_ifos","uppsc_pcs","uppsc_acf_rfo"],"enabled":False},
{"source_key":"up_press_releases","name":"Uttar Pradesh Government — Press releases","publisher":"Information & Public Relations Department, Government of Uttar Pradesh","source_type":"state_government_release","base_url":"https://www.information.up.gov.in/","feed_url":None,"allowed_host":"www.information.up.gov.in","archive_url":"https://www.information.up.gov.in/cm_press_release_details.aspx","archive_allowed_host":"www.information.up.gov.in,information.up.gov.in","trust_tier":"primary_official","exam_ids":["upsc_cse","upsc_ifos","uppsc_pcs","uppsc_acf_rfo"],"enabled":False},
]
class TextOnly(HTMLParser):
 def __init__(self): super().__init__(); self.parts=[]
 def handle_data(self,data): self.parts.append(data)
def clean_text(value,limit=3000):
 p=TextOnly(); p.feed(value or "")
 return re.sub(r"\s+"," ",html.unescape(" ".join(p.parts))).strip()[:limit]
def ensure_current_affairs_schema(path):
 with sqlite3.connect(path) as db:
  db.execute("""CREATE TABLE IF NOT EXISTS current_affairs_sources(id INTEGER PRIMARY KEY AUTOINCREMENT,source_key TEXT NOT NULL UNIQUE,name TEXT NOT NULL,publisher TEXT NOT NULL,source_type TEXT NOT NULL,base_url TEXT NOT NULL,feed_url TEXT,allowed_host TEXT NOT NULL,trust_tier TEXT NOT NULL,exam_ids_json TEXT NOT NULL,enabled INTEGER NOT NULL DEFAULT 0,last_checked_at TEXT,last_success_at TEXT,last_error TEXT,created_at TEXT NOT NULL,archive_url TEXT,archive_allowed_host TEXT)""")
  source_cols={r[1] for r in db.execute("PRAGMA table_info(current_affairs_sources)")}
  for col in ("archive_url","archive_allowed_host"):
   if col not in source_cols: db.execute(f"ALTER TABLE current_affairs_sources ADD COLUMN {col} TEXT")
  db.execute("""CREATE TABLE IF NOT EXISTS current_affairs_items(id INTEGER PRIMARY KEY AUTOINCREMENT,source_id INTEGER NOT NULL REFERENCES current_affairs_sources(id),external_id TEXT NOT NULL,canonical_url TEXT NOT NULL,title TEXT NOT NULL,summary TEXT NOT NULL DEFAULT '',published_at TEXT,discovered_at TEXT NOT NULL,content_hash TEXT NOT NULL,review_status TEXT NOT NULL DEFAULT 'pending_review' CHECK(review_status IN ('pending_review','approved','rejected')),reviewed_by_user_id INTEGER,reviewed_at TEXT,review_note TEXT NOT NULL DEFAULT '',UNIQUE(source_id,external_id))""")
  db.execute("CREATE INDEX IF NOT EXISTS idx_current_affairs_review_date ON current_affairs_items(review_status,published_at DESC)")
  cols={r[1] for r in db.execute("PRAGMA table_info(current_affairs_items)")}
  for n,d in {"exam_ids_json":"TEXT NOT NULL DEFAULT '[]'","topic_ids_json":"TEXT NOT NULL DEFAULT '[]'","mapping_status":"TEXT NOT NULL DEFAULT 'unmapped'","mapping_confidence":"REAL","classifier_version":"TEXT NOT NULL DEFAULT 'legacy-v0'","classified_at":"TEXT"}.items():
   if n not in cols: db.execute(f"ALTER TABLE current_affairs_items ADD COLUMN {n} {d}")
  db.execute("""CREATE TABLE IF NOT EXISTS current_affairs_exam_tags(item_id INTEGER NOT NULL REFERENCES current_affairs_items(id) ON DELETE CASCADE,exam_id TEXT NOT NULL,mapping_status TEXT NOT NULL,confidence REAL NOT NULL DEFAULT 0,created_at TEXT NOT NULL,relevance_level TEXT NOT NULL DEFAULT 'medium',exam_note TEXT NOT NULL DEFAULT '',topic_ids_json TEXT NOT NULL DEFAULT '[]',PRIMARY KEY(item_id,exam_id))""")
  exam_tag_cols={r[1] for r in db.execute("PRAGMA table_info(current_affairs_exam_tags)")}
  for col,definition in {"relevance_level":"TEXT NOT NULL DEFAULT 'medium'","exam_note":"TEXT NOT NULL DEFAULT ''","topic_ids_json":"TEXT NOT NULL DEFAULT '[]'","relevance_score":"REAL NOT NULL DEFAULT 0","evidence_json":"TEXT NOT NULL DEFAULT '{}'","syllabus_node_ids_json":"TEXT NOT NULL DEFAULT '[]'","pyq_support_count":"INTEGER NOT NULL DEFAULT 0","stage_relevance_json":"TEXT NOT NULL DEFAULT '[]'","classifier_version":"TEXT NOT NULL DEFAULT 'legacy-v0'"}.items():
   if col not in exam_tag_cols: db.execute(f"ALTER TABLE current_affairs_exam_tags ADD COLUMN {col} {definition}")
  db.execute("""CREATE TABLE IF NOT EXISTS current_affairs_topic_tags(item_id INTEGER NOT NULL REFERENCES current_affairs_items(id) ON DELETE CASCADE,topic_id TEXT NOT NULL,mapping_status TEXT NOT NULL,confidence REAL NOT NULL DEFAULT 0,created_at TEXT NOT NULL,PRIMARY KEY(item_id,topic_id))""")
  now=datetime.now(timezone.utc).isoformat()
  for item in db.execute("SELECT id,exam_ids_json,topic_ids_json,mapping_status,mapping_confidence FROM current_affairs_items").fetchall():
   try: exams=json.loads(item[1] or "[]"); topics=json.loads(item[2] or "[]")
   except (TypeError,ValueError): exams=[]; topics=[]
   state=item[3] if item[3] in ("suggested","confirmed") else "source_default"
   confidence=float(item[4] or 0.25)
   for exam in exams: db.execute("INSERT OR IGNORE INTO current_affairs_exam_tags(item_id,exam_id,mapping_status,confidence,created_at) VALUES(?,?,?,?,?)",(item[0],exam,state,confidence,now))
   for topic in topics: db.execute("INSERT OR IGNORE INTO current_affairs_topic_tags(item_id,topic_id,mapping_status,confidence,created_at) VALUES(?,?,?,?,?)",(item[0],topic,state,confidence,now))
  db.execute("""CREATE TABLE IF NOT EXISTS current_affairs_editions(id INTEGER PRIMARY KEY AUTOINCREMENT,user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,edition_type TEXT NOT NULL,exam_id TEXT NOT NULL,period_start TEXT NOT NULL,period_end TEXT NOT NULL,version INTEGER NOT NULL,title TEXT NOT NULL,content_json TEXT NOT NULL,source_item_ids_json TEXT NOT NULL,provider TEXT,model TEXT,created_at TEXT NOT NULL,UNIQUE(user_id,edition_type,exam_id,period_start,period_end,version))""")
  db.execute("""CREATE TABLE IF NOT EXISTS current_affairs_user_item_state(user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,item_id INTEGER NOT NULL REFERENCES current_affairs_items(id) ON DELETE CASCADE,is_saved INTEGER NOT NULL DEFAULT 0,is_read INTEGER NOT NULL DEFAULT 0,revision_status TEXT NOT NULL DEFAULT 'new',updated_at TEXT NOT NULL,PRIMARY KEY(user_id,item_id))""")
  db.execute("""CREATE TABLE IF NOT EXISTS current_affairs_jobs(id INTEGER PRIMARY KEY AUTOINCREMENT,job_type TEXT NOT NULL,status TEXT NOT NULL,started_at TEXT NOT NULL,finished_at TEXT,discovered_count INTEGER NOT NULL DEFAULT 0,new_item_count INTEGER NOT NULL DEFAULT 0,error TEXT NOT NULL DEFAULT '')""")

  for s in SOURCES:
   db.execute("""INSERT OR IGNORE INTO current_affairs_sources(source_key,name,publisher,source_type,base_url,feed_url,allowed_host,trust_tier,exam_ids_json,enabled,created_at,archive_url,archive_allowed_host) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)""",(s["source_key"],s["name"],s["publisher"],s["source_type"],s["base_url"],s["feed_url"],s["allowed_host"],s["trust_tier"],json.dumps(s["exam_ids"]),int(s["enabled"]),now,s.get("archive_url"),s.get("archive_allowed_host")))
   db.execute("UPDATE current_affairs_sources SET archive_url=?,archive_allowed_host=? WHERE source_key=?",(s.get("archive_url"),s.get("archive_allowed_host"),s["source_key"]))
  db.execute("UPDATE current_affairs_items SET exam_ids_json=(SELECT exam_ids_json FROM current_affairs_sources WHERE current_affairs_sources.id=current_affairs_items.source_id) WHERE exam_ids_json='[]'")
 with sqlite3.connect(path) as db:
  pending_ids=[row[0] for row in db.execute("SELECT id FROM current_affairs_items WHERE mapping_status!='confirmed' AND (mapping_status IN ('unmapped','source_default','suggested') OR mapping_status IS NULL OR classifier_version!=?)",(CLASSIFIER_VERSION,)).fetchall()]
 relevance_context=build_relevance_context(path)
 for item_id in pending_ids:
  suggest_mapping(path,item_id,relevance_context)
 with sqlite3.connect(path) as db:
  confirmed=db.execute("SELECT id,exam_ids_json,topic_ids_json FROM current_affairs_items WHERE mapping_status='confirmed'").fetchall()
  for item in confirmed:
   try: exams=json.loads(item[1] or "[]"); topics=json.loads(item[2] or "[]")
   except (TypeError,ValueError): exams=[]; topics=[]
   for exam in exams:
    if exam in EXAM_NOTES:
     db.execute("UPDATE current_affairs_exam_tags SET exam_note=?,topic_ids_json=? WHERE item_id=? AND exam_id=?",
      (EXAM_NOTES[exam],json.dumps(topics),item[0],exam))
def _safe_url(url,host):
 p=urlparse(url); return p.scheme=="https" and p.hostname==host and not p.username and not p.password
def _redirect_target_summary(request_url, location):
 target=urlparse(urljoin(request_url, location or ""))
 # Do not log query strings or fragments; they may contain opaque tracking or tokens.
 return {"host":target.hostname or "unknown","path":target.path or "/"}

def _approved_redirect_url(request_url, location):
 """Allow only PIB's verified HTTP-to-HTTPS canonical-host redirect for RSS."""
 source=urlparse(request_url)
 target_url=urljoin(request_url, location or "")
 target=urlparse(target_url)
 try:
  target_port=target.port
 except ValueError:
  return None
 source_query=parse_qs(source.query)
 target_query=parse_qs(target.query)
 required_keys=("ModId","Lang","Regid")
 if (
  source.scheme!="https" or source.hostname!="pib.gov.in" or source.path!="/RssMain.aspx"
  or target.scheme!="https" or target.hostname!="www.pib.gov.in" or target.path!="/RssMain.aspx"
  or target.username or target.password or target_port not in (None,443)
  or source_query.get("ModId") not in (["6"],["18"])
  or source_query.get("Lang")!=["1"] or source_query.get("Regid")!=["3"]
  or any(target_query.get(key)!=source_query.get(key) for key in required_keys)
 ):
  return None
 return target_url

def _read_feed_response(response):
 response.raise_for_status()
 length=response.headers.get("content-length")
 if length and int(length)>MAX_FEED_BYTES: raise ValueError("Feed exceeds the 2 MB safety limit.")
 chunks=bytearray()
 for chunk in response.iter_bytes():
  chunks.extend(chunk)
  if len(chunks)>MAX_FEED_BYTES: raise ValueError("Feed exceeds the 2 MB safety limit.")
 return bytes(chunks)

def _fetch(url):
 with httpx.Client(timeout=15,follow_redirects=False,headers={"User-Agent":"PrepCompass/0.1","Accept":"application/rss+xml, application/atom+xml, application/xml, text/xml"}) as c:
  with c.stream("GET",url) as response:
   if not response.is_redirect:
    return _read_feed_response(response)
   location=response.headers.get("location","")
   target_url=_approved_redirect_url(url,location)
   if not target_url:
    target=_redirect_target_summary(url,location)
    raise ValueError(
     f"Feed redirect rejected (status={response.status_code}, target_host={target['host']}, "
     f"target_path={target['path']}); target is not in the verified PIB redirect allowlist."
    )
  # Follow exactly one validated redirect; the second response must not redirect again.
  with c.stream("GET",target_url) as redirected:
   if redirected.is_redirect:
    target=_redirect_target_summary(target_url,redirected.headers.get("location",""))
    raise ValueError(
     f"Feed redirect rejected (status={redirected.status_code}, target_host={target['host']}, "
     f"target_path={target['path']}); chained redirects are not allowed."
    )
   return _read_feed_response(redirected)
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
  x=dict(row); x["exam_ids"]=json.loads(x.pop("exam_ids_json")); x["has_feed"]=bool(x["feed_url"]); x.pop("feed_url"); x.pop("allowed_host"); x.pop("archive_allowed_host",None); x["has_archive"]=bool(x.get("archive_url")); out.append(x)
 return out
def list_items(path,status="pending_review",limit=50,start_date=None,end_date=None,exam_id=None):
 with sqlite3.connect(path) as db:
  db.row_factory=sqlite3.Row
  rows=db.execute("""SELECT i.id,i.title,i.summary,i.canonical_url,i.published_at,i.discovered_at,i.review_status,i.review_note,s.name source_name,s.publisher,s.trust_tier,i.exam_ids_json AS mapped_exam_ids_json,i.topic_ids_json,i.mapping_status,i.mapping_confidence FROM current_affairs_items i JOIN current_affairs_sources s ON s.id=i.source_id WHERE (?='all' OR i.review_status=?) AND (CAST(? AS TEXT) IS NULL OR date(COALESCE(i.published_at,i.discovered_at))>=date(?)) AND (CAST(? AS TEXT) IS NULL OR date(COALESCE(i.published_at,i.discovered_at))<=date(?)) AND (CAST(? AS TEXT) IS NULL OR EXISTS(SELECT 1 FROM current_affairs_exam_tags et WHERE et.item_id=i.id AND et.exam_id=?)) ORDER BY COALESCE(i.published_at,i.discovered_at) DESC LIMIT ?""",(status,status,start_date,start_date,end_date,end_date,exam_id,exam_id,max(1,min(limit,500)))).fetchall()
  output=[]
  for row in rows:
   item=dict(row)
   tags=db.execute("SELECT exam_id,mapping_status,confidence,relevance_level,exam_note,topic_ids_json,relevance_score,evidence_json,syllabus_node_ids_json,pyq_support_count,stage_relevance_json,classifier_version FROM current_affairs_exam_tags WHERE item_id=? ORDER BY exam_id",(item["id"],)).fetchall()
   item["exam_mappings"]=[{"exam_id":tag[0],"mapping_status":tag[1],"confidence":tag[2],"relevance_level":tag[3],"exam_note":tag[4],"topic_ids":json.loads(tag[5] or "[]"),"relevance_score":tag[6],"evidence":json.loads(tag[7] or "{}"),"syllabus_node_ids":json.loads(tag[8] or "[]"),"pyq_support_count":tag[9],"stage_relevance":json.loads(tag[10] or "[]"),"classifier_version":tag[11]} for tag in tags]
   selected=next((tag for tag in item["exam_mappings"] if tag["exam_id"]==exam_id),None) if exam_id else None
   item["exam_ids"]=[tag["exam_id"] for tag in item["exam_mappings"]]
   item["topic_ids"]=selected["topic_ids"] if selected else json.loads(item["topic_ids_json"] or "[]")
   item["exam_relevance"]=selected["exam_note"] if selected else ""
   item["relevance_score"]=selected["relevance_score"] if selected else 0
   item["relevance_evidence"]=selected["evidence"] if selected else {}
   item["syllabus_node_ids"]=selected["syllabus_node_ids"] if selected else []
   item["pyq_support_count"]=selected["pyq_support_count"] if selected else 0
   item["stage_relevance"]=selected["stage_relevance"] if selected else []
   item["classifier_version"]=selected["classifier_version"] if selected else "legacy-v0"
   output.append(item)
 return output
def ingest_source(path,source_id,fetcher:Callable[[str],bytes]|None=None):
 now=datetime.now(timezone.utc).isoformat()
 inserted_ids=[]
 with sqlite3.connect(path) as db:
  db.row_factory=sqlite3.Row
  s=db.execute("SELECT * FROM current_affairs_sources WHERE id=?",(source_id,)).fetchone()
  if not s: raise LookupError("Source not found.")
  if not s["enabled"] or not s["feed_url"]: raise ValueError("This source is registered for reference only; feed ingestion is not enabled.")
  if not _safe_url(s["feed_url"],s["allowed_host"]): raise ValueError("Configured feed URL failed the source host allowlist.")
  try:
   entries=parse_feed((fetcher or _fetch)(s["feed_url"]),s["allowed_host"]); inserted=0
   for e in entries:
    if db.execute("SELECT id FROM current_affairs_items WHERE canonical_url=? OR content_hash=? LIMIT 1",(e["canonical_url"],e["content_hash"])).fetchone():
     continue
    cur=db.execute("""INSERT OR IGNORE INTO current_affairs_items(source_id,external_id,canonical_url,title,summary,published_at,discovered_at,content_hash,exam_ids_json) VALUES(?,?,?,?,?,?,?,?,?)""",(source_id,e["external_id"],e["canonical_url"],e["title"],e["summary"],e["published_at"],now,e["content_hash"],"[]"))
    if cur.rowcount:
     inserted+=1
     inserted_ids.append(cur.lastrowid)
   db.execute("UPDATE current_affairs_sources SET last_checked_at=?,last_success_at=?,last_error=NULL WHERE id=?",(now,now,source_id))
  except Exception as exc:
   db.execute("UPDATE current_affairs_sources SET last_checked_at=?,last_error=? WHERE id=?",(now,str(exc)[:500],source_id))
   if isinstance(exc,(ValueError,LookupError)): raise
   return {"source_id":source_id,"discovered":0,"new_items":0,"status":"failed","error":str(exc)[:300]}
 mapped_count=0
 relevance_context=build_relevance_context(path) if inserted_ids else None
 for item_id in inserted_ids:
  if suggest_mapping(path,item_id,relevance_context)["exam_ids"]: mapped_count+=1
 return {"source_id":source_id,"discovered":len(entries),"new_items":len(inserted_ids),"auto_mapped":mapped_count,"status":"completed"}


def review_item(path,item_id,user_id,decision,note=""):
 if decision not in {"approved","rejected"}: raise ValueError("Decision must be approved or rejected.")
 with sqlite3.connect(path) as db:
  cur=db.execute("UPDATE current_affairs_items SET review_status=?,reviewed_by_user_id=?,reviewed_at=?,review_note=? WHERE id=?",(decision,user_id,datetime.now(timezone.utc).isoformat(),clean_text(note,1000),item_id))
  if cur.rowcount!=1: raise LookupError("Current-affairs item not found.")
  row=db.execute("SELECT id,title,review_status,reviewed_at FROM current_affairs_items WHERE id=?",(item_id,)).fetchone()
 mapping=None
 if decision=="approved":
  with sqlite3.connect(path) as db:
   existing=db.execute("SELECT mapping_status,exam_ids_json,topic_ids_json FROM current_affairs_items WHERE id=?",(item_id,)).fetchone()
  if existing and existing[0]=="confirmed":
   mapping={"item_id":item_id,"exam_ids":json.loads(existing[1] or "[]"),"topic_ids":json.loads(existing[2] or "[]"),"mapping_status":"confirmed"}
  else:
   mapping=suggest_mapping(path,item_id)
 return {"id":row[0],"title":row[1],"review_status":row[2],"reviewed_at":row[3],"mapping":mapping}


TOPIC_RULES = {
"gs.environment":(["climate","biodiversity","wildlife","forest","pollution","wetland","species","conservation","emission","ecosystem"],["gs.environment.ecology","gs.environment.biodiversity","gs.environment.climate","gs.environment.pollution","gs.environment.forests","gs.environment.wildlife"]),
"gs.economy":(["gdp","inflation","rbi","monetary","fiscal","budget","tax","bank","credit","employment","trade","export","economy"],["gs.economy.macro","gs.economy.public_finance","gs.economy.banking","gs.economy.employment","gs.economy.external_sector"]),
"gs.polity_governance":(["constitution","parliament","bill","act","court","judiciary","federal","governance","election","commission"],["gs.polity_governance.constitution","gs.polity_governance.federalism","gs.polity_governance.parliament","gs.polity_governance.executive_judiciary","gs.polity_governance.governance"]),
"gs.science_technology":(["space","satellite","artificial intelligence","biotechnology","quantum","semiconductor","digital","technology"],["gs.science_technology.space","gs.science_technology.biotechnology","gs.science_technology.digital","gs.science_technology.emerging"]),
"gs.social_justice":(["health","education","nutrition","women","child","tribal","poverty","welfare"],["gs.social_justice.health","gs.social_justice.education","gs.social_justice.vulnerable_groups","gs.social_justice.welfare"]),
"gs.international_relations":(["bilateral","united nations","g20","brics","international","treaty","summit","foreign"],["gs.international_relations.bilateral","gs.international_relations.multilateral","gs.international_relations.regional_groupings","gs.international_relations.global_governance"]),
"gs.geography":(["river","monsoon","earthquake","geography","agriculture","irrigation","drought","cyclone"],["gs.geography.physical_geography","gs.geography.indian_geography","gs.geography.agriculture_geography","gs.geography.disaster_geography"]),
"ifos.forestry":(["forest","silviculture","wildlife","tiger","elephant","biodiversity","afforestation","protected area"],["ifos.forestry.silviculture","ifos.forestry.forest_management","ifos.forestry.wildlife_biology","ifos.forestry.forest_protection"]),
"up.state_specific":(["uttar pradesh","lucknow","prayagraj","varanasi","bundelkhand","up budget"],["up.state_specific.up_history","up.state_specific.up_geography","up.state_specific.up_agriculture","up.state_specific.up_industry","up.state_specific.up_schemes","up.state_specific.up_environment","up.state_specific.up_current"]),
}

FOREST_FOCUS_TERMS=("forest","forestry","silviculture","wildlife","tiger","elephant","afforestation","protected area","national park","wildlife sanctuary","forest rights","forest conservation","forest management","habitat","biodiversity","ecosystem","species")
IFOS_ENVIRONMENT_TERMS=("climate","wetland","emission","carbon","pollution","conservation","ecology","biodiversity","ecosystem","wildlife","forest","species")
DOMAIN_LABELS={
 "gs.environment":"environment, ecology and climate",
 "gs.economy":"economy and public finance",
 "gs.polity_governance":"polity, law and governance",
 "gs.science_technology":"science and technology",
 "gs.social_justice":"social justice and human development",
 "gs.international_relations":"international relations",
 "gs.geography":"geography, agriculture and disasters",
 "ifos.forestry":"forestry, wildlife and forest management",
 "up.state_specific":"Uttar Pradesh state-specific affairs",
}
EXAM_NOTES={
 "upsc_cse":"Use this as a General Studies current-affairs case. Connect the verified facts to the relevant syllabus theme, policy background, governance or constitutional dimensions, impacts, challenges and balanced way forward.",
 "upsc_ifos":"Use this through the Indian Forest Service lens: focus on ecological and technical implications, forest and wildlife conservation, biodiversity, field implementation, relevant laws and scientific/management dimensions. If the source is a broader environmental update, explain its relevance to ecosystems and forestry only where supported; do not invent a forestry-specific fact.",
 "uppsc_pcs":"Relate the development to Uttar Pradesh administration and state context where relevant, then connect it to the appropriate PCS GS syllabus theme, government programmes, implementation challenges and state-level examples.",
 "uppsc_acf_rfo":"Prioritise practical forestry and forest administration relevance: conservation, forest protection, wildlife management, biodiversity, field implementation, relevant laws and Uttar Pradesh forest context where supported by the source.",
}

def _classify_current_affairs(title,summary,source_exam_ids):
 text=(title+" "+summary).lower()
 domains=[]; global_topics=[]
 for domain,(terms,ids) in TOPIC_RULES.items():
  if any(term in text for term in terms):
   domains.append(domain); global_topics.extend(ids)
 domains=list(dict.fromkeys(domains))
 gs_domains=[d for d in domains if d.startswith("gs.")]
 up_state="up.state_specific" in domains
 forest_focus=any(term in text for term in FOREST_FOCUS_TERMS)
 ifos_environment_focus=forest_focus or any(term in text for term in IFOS_ENVIRONMENT_TERMS)
 supported=set(source_exam_ids)
 exam_topics={}
 if gs_domains and "upsc_cse" in supported:
  exam_topics["upsc_cse"]=[topic for domain in gs_domains for topic in TOPIC_RULES[domain][1]]
 if (gs_domains or up_state) and "uppsc_pcs" in supported:
  exam_topics["uppsc_pcs"]=[topic for domain in gs_domains for topic in TOPIC_RULES[domain][1]]
  if up_state: exam_topics["uppsc_pcs"].extend(TOPIC_RULES["up.state_specific"][1])
 if ifos_environment_focus and "upsc_ifos" in supported:
  exam_topics["upsc_ifos"]=[topic for domain in ("gs.environment","ifos.forestry") if domain in domains for topic in TOPIC_RULES[domain][1]]
 if forest_focus and "uppsc_acf_rfo" in supported:
  exam_topics["uppsc_acf_rfo"]=[topic for domain in ("gs.environment","ifos.forestry") if domain in domains for topic in TOPIC_RULES[domain][1]]
  if up_state: exam_topics["uppsc_acf_rfo"].extend(TOPIC_RULES["up.state_specific"][1])
 for exam in list(exam_topics):
  exam_topics[exam]=list(dict.fromkeys(exam_topics[exam]))
  if not exam_topics[exam]: del exam_topics[exam]
 global_topics=list(dict.fromkeys(global_topics))
 confidence=min(.96,.56+.07*len(domains)+(.12 if forest_focus else 0)+(.08 if up_state else 0)) if exam_topics else 0
 contexts={}
 for exam,topics in exam_topics.items():
  relevant_domains=[DOMAIN_LABELS[d] for d in domains if d in DOMAIN_LABELS and (
   d.startswith("gs.") and exam in {"upsc_cse","uppsc_pcs"} or
   d in {"gs.environment","ifos.forestry"} and exam in {"upsc_ifos","uppsc_acf_rfo"} or
   d=="up.state_specific" and exam in {"uppsc_pcs","uppsc_acf_rfo"}
  )]
  note=EXAM_NOTES[exam]
  if relevant_domains: note += " Matched syllabus areas: "+", ".join(dict.fromkeys(relevant_domains))+"."
  contexts[exam]={"topic_ids":topics,"exam_note":note,"relevance_level":"high" if (forest_focus and exam in {"upsc_ifos","uppsc_acf_rfo"}) or (up_state and exam in {"uppsc_pcs","uppsc_acf_rfo"}) else "medium","confidence":confidence}
 return {"domains":domains,"topic_ids":global_topics,"exam_contexts":contexts,"exam_ids":list(contexts),"confidence":confidence}

def suggest_mapping(path,item_id,relevance_context=None):
 with sqlite3.connect(path) as db:
  db.row_factory=sqlite3.Row
  row=db.execute("SELECT i.*,s.exam_ids_json source_exam_ids FROM current_affairs_items i JOIN current_affairs_sources s ON s.id=i.source_id WHERE i.id=?",(item_id,)).fetchone()
  if not row: raise LookupError("Item not found.")
  source_exams=json.loads(row["source_exam_ids"] or "[]")
  result=classify_current_affairs(path,row["title"],row["summary"],source_exams,relevance_context)
  exams=result["exam_ids"]; topics=result["topic_ids"]; confidence=result["confidence"]
  state="suggested" if exams else "unmapped"
  db.execute("UPDATE current_affairs_items SET topic_ids_json=?,exam_ids_json=?,mapping_status=?,mapping_confidence=?,classifier_version=?,classified_at=? WHERE id=?",(json.dumps(topics),json.dumps(exams),state,confidence,result["classifier_version"],datetime.now(timezone.utc).isoformat(),item_id))
  db.execute("DELETE FROM current_affairs_exam_tags WHERE item_id=?",(item_id,))
  db.execute("DELETE FROM current_affairs_topic_tags WHERE item_id=?",(item_id,))
  now=datetime.now(timezone.utc).isoformat()
  for exam,context in result["exam_contexts"].items():
   db.execute("""INSERT INTO current_affairs_exam_tags(item_id,exam_id,mapping_status,confidence,created_at,relevance_level,exam_note,topic_ids_json,relevance_score,evidence_json,syllabus_node_ids_json,pyq_support_count,stage_relevance_json,classifier_version) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
    (item_id,exam,"suggested",context["confidence"],now,context["relevance_level"],context["exam_note"],json.dumps(context["topic_ids"]),context["relevance_score"],json.dumps(context["evidence"],ensure_ascii=False),json.dumps(context["syllabus_node_ids"]),context["pyq_support_count"],json.dumps(context["stage_relevance"]),result["classifier_version"]))
  for topic in topics:
   db.execute("INSERT OR IGNORE INTO current_affairs_topic_tags(item_id,topic_id,mapping_status,confidence,created_at) VALUES(?,?,?,?,?)",(item_id,topic,state,confidence,now))
 return {"item_id":item_id,"domains":result["domains"],"topic_ids":topics,"exam_ids":exams,"exam_contexts":result["exam_contexts"],"confidence":confidence,"mapping_status":state,"classifier_version":result["classifier_version"]}

def refresh_suggested_mappings(path,limit=500):
 """Refresh auto-mapped stories against the latest approved, topic-tagged PYQ corpus.

 Explicitly confirmed mappings and rejected stories are never rewritten. Oldest
 classifications are refreshed first so large libraries rotate through bounded batches.
 """
 limit=max(1,min(int(limit),2000))
 with sqlite3.connect(path) as db:
  rows=db.execute("""SELECT id FROM current_affairs_items
   WHERE mapping_status!='confirmed' AND review_status!='rejected'
     AND mapping_status IN ('suggested','unmapped')
   ORDER BY CASE WHEN classified_at IS NULL THEN 0 ELSE 1 END,classified_at ASC,id ASC
   LIMIT ?""",(limit,)).fetchall()
 relevance_context=build_relevance_context(path)
 refreshed=mapped=unmapped=0
 for row in rows:
  result=suggest_mapping(path,int(row[0]),relevance_context)
  refreshed+=1
  if result["exam_ids"]: mapped+=1
  else: unmapped+=1
 return {"status":"completed","items_refreshed":refreshed,"mapped":mapped,"unmapped":unmapped,
         "classifier_version":CLASSIFIER_VERSION}


def confirm_mapping(path,item_id,exam_ids,topic_ids,user_id):
 allowed={"upsc_cse","upsc_ifos","uppsc_pcs","uppsc_acf_rfo"}
 if not exam_ids or any(x not in allowed for x in exam_ids) or len(topic_ids)>30: raise ValueError("Invalid exam or topic mapping.")
 with sqlite3.connect(path) as db:
  cur=db.execute("UPDATE current_affairs_items SET exam_ids_json=?,topic_ids_json=?,mapping_status='confirmed',mapping_confidence=1 WHERE id=?",(json.dumps(list(dict.fromkeys(exam_ids))),json.dumps(list(dict.fromkeys(topic_ids))),item_id))
  if cur.rowcount!=1: raise LookupError("Item not found.")
  db.execute("DELETE FROM current_affairs_exam_tags WHERE item_id=?",(item_id,))
  db.execute("DELETE FROM current_affairs_topic_tags WHERE item_id=?",(item_id,))
  now=datetime.now(timezone.utc).isoformat()
  for exam in list(dict.fromkeys(exam_ids)):
   db.execute("""INSERT INTO current_affairs_exam_tags(item_id,exam_id,mapping_status,confidence,created_at,relevance_level,exam_note,topic_ids_json) VALUES(?,?,?,?,?,?,?,?)""",
    (item_id,exam,"confirmed",1,now,"medium",EXAM_NOTES[exam],json.dumps(list(dict.fromkeys(topic_ids)))))
  for topic in list(dict.fromkeys(topic_ids)):
   db.execute("INSERT OR IGNORE INTO current_affairs_topic_tags(item_id,topic_id,mapping_status,confidence,created_at) VALUES(?,?,?,?,?)",(item_id,topic,"confirmed",1,now))
 return {"item_id":item_id,"exam_ids":exam_ids,"topic_ids":topic_ids,"mapping_status":"confirmed"}

def approved_items_for_period(path,start,end,exam_id,limit=80):
 with sqlite3.connect(path) as db:
  db.row_factory=sqlite3.Row
  rows=db.execute("""SELECT i.id,i.title,i.summary,i.canonical_url,i.published_at,i.exam_ids_json,i.topic_ids_json,
    s.name source_name,s.publisher,s.trust_tier,et.mapping_status exam_mapping_status,et.confidence exam_mapping_confidence,
    et.relevance_level,et.exam_note,et.topic_ids_json exam_topic_ids_json,et.relevance_score,et.evidence_json,
    et.syllabus_node_ids_json,et.pyq_support_count,et.stage_relevance_json,et.classifier_version
    FROM current_affairs_items i JOIN current_affairs_sources s ON s.id=i.source_id
    JOIN current_affairs_exam_tags et ON et.item_id=i.id AND et.exam_id=?
    WHERE i.review_status='approved' AND date(COALESCE(i.published_at,i.discovered_at)) BETWEEN date(?) AND date(?)
    ORDER BY COALESCE(i.published_at,i.discovered_at) DESC LIMIT ?""",(exam_id,start,end,max(1,min(limit,150)))).fetchall()
 out=[]
 for row in rows:
  item=dict(row)
  item["exam_ids"]=json.loads(item.pop("exam_ids_json") or "[]")
  item["all_topic_ids"]=json.loads(item.pop("topic_ids_json") or "[]")
  item["topic_ids"]=json.loads(item.pop("exam_topic_ids_json") or "[]")
  item["exam_id"]=exam_id
  item["exam_relevance"]=item.pop("exam_note") or EXAM_NOTES[exam_id]
  item["relevance_score"]=item.pop("relevance_score") or 0
  item["relevance_evidence"]=json.loads(item.pop("evidence_json") or "{}")
  item["syllabus_node_ids"]=json.loads(item.pop("syllabus_node_ids_json") or "[]")
  item["pyq_support_count"]=item.pop("pyq_support_count") or 0
  item["stage_relevance"]=json.loads(item.pop("stage_relevance_json") or "[]")
  item["classifier_version"]=item.pop("classifier_version") or "legacy-v0"
  out.append(item)
 return out

def save_edition(path,user_id,edition_type,exam_id,start,end,title,content,ids,provider,model):
    if edition_type not in {"daily","weekly","monthly"}: raise ValueError("Invalid edition type.")
    with sqlite3.connect(path) as db:
        version=db.execute("SELECT COALESCE(MAX(version),0)+1 FROM current_affairs_editions WHERE user_id=? AND edition_type=? AND exam_id=? AND period_start=? AND period_end=?",(user_id,edition_type,exam_id,start,end)).fetchone()[0]
        cur=db.execute("INSERT INTO current_affairs_editions(user_id,edition_type,exam_id,period_start,period_end,version,title,content_json,source_item_ids_json,provider,model,created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",(user_id,edition_type,exam_id,start,end,version,title,json.dumps(content,ensure_ascii=False),json.dumps(ids),provider,model,datetime.now(timezone.utc).isoformat()))
    return {"id":cur.lastrowid,"edition_type":edition_type,"exam_id":exam_id,"period_start":start,"period_end":end,"version":version,"title":title,"content":content,"source_count":len(ids),"provider":provider,"model":model}

def list_editions(path,user_id,limit=30):
    with sqlite3.connect(path) as db:
        db.row_factory=sqlite3.Row
        return [dict(r) for r in db.execute("SELECT id,edition_type,exam_id,period_start,period_end,version,title,created_at,provider,model,json_array_length(source_item_ids_json) source_count FROM current_affairs_editions WHERE user_id=? ORDER BY created_at DESC LIMIT ?",(user_id,max(1,min(limit,100)))).fetchall()]

def get_edition(path,user_id,edition_id):
    with sqlite3.connect(path) as db:
        db.row_factory=sqlite3.Row
        row=db.execute("SELECT * FROM current_affairs_editions WHERE id=? AND user_id=?",(edition_id,user_id)).fetchone()
    if not row: raise LookupError("Edition not found.")
    x=dict(row); x["content"]=json.loads(x.pop("content_json")); x["source_item_ids"]=json.loads(x.pop("source_item_ids_json")); return x

def set_item_state(path,user_id,item_id,saved=None,read=None,revision_status=None):
    if revision_status is not None and revision_status not in {"new","learning","review","mastered"}: raise ValueError("Invalid revision status.")
    with sqlite3.connect(path) as db:
        if not db.execute("SELECT 1 FROM current_affairs_items WHERE id=? AND review_status='approved'",(item_id,)).fetchone(): raise LookupError("Approved item not found.")
        db.execute("INSERT OR IGNORE INTO current_affairs_user_item_state(user_id,item_id,updated_at) VALUES(?,?,?)",(user_id,item_id,datetime.now(timezone.utc).isoformat()))
        row=db.execute("SELECT is_saved,is_read,revision_status FROM current_affairs_user_item_state WHERE user_id=? AND item_id=?",(user_id,item_id)).fetchone()
        vals=(int(saved) if saved is not None else row[0],int(read) if read is not None else row[1],revision_status or row[2],datetime.now(timezone.utc).isoformat(),user_id,item_id)
        db.execute("UPDATE current_affairs_user_item_state SET is_saved=?,is_read=?,revision_status=?,updated_at=? WHERE user_id=? AND item_id=?",vals)
    return {"item_id":item_id,"is_saved":bool(vals[0]),"is_read":bool(vals[1]),"revision_status":vals[2]}

def list_jobs(path,limit=30):
    with sqlite3.connect(path) as db:
        db.row_factory=sqlite3.Row
        return [dict(r) for r in db.execute("SELECT * FROM current_affairs_jobs ORDER BY id DESC LIMIT ?",(max(1,min(limit,100)),)).fetchall()]

def record_job(path,job_type,status,started,finished,discovered=0,new_items=0,error=""):
    with sqlite3.connect(path) as db:
        db.execute("INSERT INTO current_affairs_jobs(job_type,status,started_at,finished_at,discovered_count,new_item_count,error) VALUES(?,?,?,?,?,?,?)",(job_type,status,started,finished,discovered,new_items,error[:1000]))


def list_user_revision_items(path,user_id,limit=100):
    with sqlite3.connect(path) as db:
        db.row_factory=sqlite3.Row
        rows=db.execute("""SELECT i.id,i.title,i.summary,i.canonical_url,i.published_at,s.name source_name,
            st.is_saved,st.is_read,st.revision_status,st.updated_at
            FROM current_affairs_user_item_state st JOIN current_affairs_items i ON i.id=st.item_id
            JOIN current_affairs_sources s ON s.id=i.source_id
            WHERE st.user_id=? AND i.review_status='approved'
            ORDER BY st.is_saved DESC,st.updated_at DESC LIMIT ?""",(user_id,max(1,min(limit,200)))).fetchall()
    return [dict(row) for row in rows]
