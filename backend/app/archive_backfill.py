"""Historical official-source archive backfill.

This is an idempotent discovery importer. It stores link metadata and short excerpts,
never silently approves content, and reports month/source gaps instead of claiming
an archive is complete. Run: python -m app.archive_backfill --start 2025-12-02 --end 2026-12-02
"""
from __future__ import annotations
import argparse, hashlib, json, re, time
from datetime import date, datetime, timezone
from html.parser import HTMLParser
from urllib.parse import urljoin, urlparse
import httpx
from app import db as sqlite3
from app.current_affairs import clean_text, suggest_mapping

DATE_PATTERNS=[
 re.compile(r"(\d{1,2})[/-]([A-Za-z]{3,9})[/-](\d{4})",re.I),
 re.compile(r"(\d{1,2})[/-](\d{1,2})[/-](\d{4})"),
 re.compile(r"(\d{4})-(\d{2})-(\d{2})"),
 re.compile(r"([A-Za-z]{3,9})\s+(\d{1,2}),?\s+(\d{4})",re.I)]
MONTHS={m[:3].lower():i for i,m in enumerate(["January","February","March","April","May","June","July","August","September","October","November","December"],1)}
def parse_date(text):
    for p in DATE_PATTERNS:
        m=p.search(text or "")
        if not m: continue
        try:
            if p is DATE_PATTERNS[0]: return date(int(m.group(3)),MONTHS[m.group(2)[:3].lower()],int(m.group(1)))
            if p is DATE_PATTERNS[1]: return date(int(m.group(3)),int(m.group(2)),int(m.group(1)))
            if p is DATE_PATTERNS[2]: return date(int(m.group(1)),int(m.group(2)),int(m.group(3)))
            if p is DATE_PATTERNS[3]: return date(int(m.group(3)),MONTHS[m.group(1)[:3].lower()],int(m.group(2)))
        except (ValueError,KeyError): continue
    return None

class ArchiveLinks(HTMLParser):
    def __init__(self,base):
        super().__init__(); self.base=base; self.rows=[]; self.current=None; self.anchor=None
    def handle_starttag(self,tag,attrs):
        attrs=dict(attrs)
        if tag.lower() in ("tr","li","article"): self.current=[]
        if tag.lower()=="a" and attrs.get("href"): self.anchor=[attrs["href"],""]
    def handle_data(self,data):
        t=clean_text(data,1000)
        if not t:return
        if self.anchor is not None:self.anchor[1]+=(" "+t)
        if self.current is not None:self.current.append(t)
    def handle_endtag(self,tag):
        if tag.lower()=="a" and self.anchor:
            href,title=self.anchor; self.anchor=None
            if title:self.current.append("LINK:"+urljoin(self.base,href)+"|"+title)
        if tag.lower() in ("tr","li","article") and self.current:
            text=" ".join(self.current)
            if "LINK:" in text: self.rows.append(text)
            self.current=[]

def parse_archive_html(payload,base_url,allowed_host,start,end):
    parser=ArchiveLinks(base_url); parser.feed(payload.decode("utf-8","ignore"))
    allowed_hosts={host.strip().lower() for host in (allowed_host or "").split(",") if host.strip()}
    out=[]
    for row in parser.rows:
        published=parse_date(row)
        if not published or published<start or published>end: continue
        for token in re.findall(r"LINK:(https?://[^| ]+)\|(.+?)(?= LINK:|$)",row):
            url,title=token; parsed=urlparse(url)
            if parsed.scheme!="https" or (parsed.hostname or "").lower() not in allowed_hosts: continue
            title=clean_text(title,500)
            if not title: continue
            out.append({"url":url,"title":title,"published_at":published.isoformat(),
                        "summary":clean_text(row.replace("LINK:"+url+"|"+title,""),1500)})
    return out

def _fetch_archive(url):
    response=httpx.get(url,timeout=25,follow_redirects=True,headers={"User-Agent":"PrepCompass/1.0"})
    response.raise_for_status()
    return response.content

def _expected_months(start, end):
    months=[]
    cursor=date(start.year,start.month,1)
    while cursor<=end:
        months.append(cursor.strftime("%Y-%m"))
        cursor=date(cursor.year+1,1,1) if cursor.month==12 else date(cursor.year,cursor.month+1,1)
    return months


def ensure_archive_coverage_schema(path):
    with sqlite3.connect(path) as db:
        db.execute("""CREATE TABLE IF NOT EXISTS current_affairs_archive_coverage(
            source_key TEXT NOT NULL,
            month_key TEXT NOT NULL,
            status TEXT NOT NULL CHECK(status IN ('records_found','checked_empty','failed')),
            discovered_count INTEGER NOT NULL DEFAULT 0,
            inserted_count INTEGER NOT NULL DEFAULT 0,
            checked_at TEXT NOT NULL,
            error TEXT NOT NULL DEFAULT '',
            PRIMARY KEY(source_key,month_key)
        )""")


def archive_coverage_report(path, start, end):
    ensure_archive_coverage_schema(path)
    expected=_expected_months(start,end)
    with sqlite3.connect(path) as db:
        db.row_factory=sqlite3.Row
        sources=db.execute("SELECT source_key,name,archive_url FROM current_affairs_sources WHERE archive_url IS NOT NULL AND archive_url<>'' ORDER BY name").fetchall()
        rows=db.execute("""SELECT source_key,month_key,status,discovered_count,inserted_count,checked_at,error
            FROM current_affairs_archive_coverage WHERE month_key BETWEEN ? AND ? ORDER BY source_key,month_key""",
            (expected[0],expected[-1])).fetchall()
    by_source={}
    for row in rows:
        by_source.setdefault(row["source_key"],{})[row["month_key"]]=dict(row)
    result=[]
    for source in sources:
        months=[]
        for month in expected:
            row=by_source.get(source["source_key"],{}).get(month)
            months.append(row or {"source_key":source["source_key"],"month_key":month,"status":"not_checked",
                                  "discovered_count":0,"inserted_count":0,"checked_at":None,"error":""})
        checked=sum(x["status"] in {"records_found","checked_empty"} for x in months)
        result.append({"source_key":source["source_key"],"name":source["name"],"archive_url":source["archive_url"],
                       "months":months,"months_checked":checked,"months_expected":len(expected),
                       "records_found_months":sum(x["status"]=="records_found" for x in months),
                       "failed_months":sum(x["status"]=="failed" for x in months)})
    return {"period_start":start.isoformat(),"period_end":end.isoformat(),"expected_months":expected,"sources":result,
            "notice":"A checked-empty month means the configured archive returned no dated links for that month; it is not proof that the publisher had no releases."}


def backfill(path,start,end,source_keys=None,fetcher=None):
    ensure_archive_coverage_schema(path)
    fetcher=fetcher or (lambda u:_fetch_archive(u))
    with sqlite3.connect(path) as db:
        db.row_factory=sqlite3.Row
        q="SELECT * FROM current_affairs_sources WHERE archive_url IS NOT NULL AND archive_url<>''"
        sources=db.execute(q).fetchall()
    report=[]
    for source in sources:
        if source_keys and source["source_key"] not in source_keys: continue
        try:
            payload=fetcher(source["archive_url"])
            if hasattr(payload,"content"): payload=payload.content
            links=parse_archive_html(payload,source["archive_url"],(source["archive_allowed_host"] or source["allowed_host"]),start,end)
            inserted=0; months=set(); new_ids=[]; discovered_by_month={}; inserted_by_month={}
            for item in links:
                month=item["published_at"][:7]
                discovered_by_month[month]=discovered_by_month.get(month,0)+1
            with sqlite3.connect(path) as db:
                for item in links:
                    months.add(item["published_at"][:7])
                    digest=hashlib.sha256((item["title"]+"\n"+item["url"]).encode()).hexdigest()
                    if db.execute("SELECT id FROM current_affairs_items WHERE canonical_url=? OR content_hash=? LIMIT 1",(item["url"],digest)).fetchone():
                        continue
                    cur=db.execute("""INSERT OR IGNORE INTO current_affairs_items
                        (source_id,external_id,canonical_url,title,summary,published_at,discovered_at,content_hash,exam_ids_json)
                        VALUES(?,?,?,?,?,?,?,?,?)""",(source["id"],item["url"],item["url"],item["title"],item["summary"],
                        item["published_at"],datetime.now(timezone.utc).isoformat(),digest,source["exam_ids_json"]))
                    inserted+=cur.rowcount
                    if cur.rowcount==1:
                        inserted_by_month[item["published_at"][:7]]=inserted_by_month.get(item["published_at"][:7],0)+1
                    if cur.rowcount==1 and cur.lastrowid: new_ids.append(cur.lastrowid)
            for item_id in new_ids:
                try: suggest_mapping(path,item_id)
                except (LookupError,ValueError): pass
            checked_at=datetime.now(timezone.utc).isoformat()
            with sqlite3.connect(path) as db:
                for month in _expected_months(start,end):
                    count=discovered_by_month.get(month,0)
                    db.execute("""INSERT INTO current_affairs_archive_coverage
                        (source_key,month_key,status,discovered_count,inserted_count,checked_at,error)
                        VALUES(?,?,?,?,?,?, '')
                        ON CONFLICT(source_key,month_key) DO UPDATE SET
                        status=excluded.status,discovered_count=excluded.discovered_count,
                        inserted_count=excluded.inserted_count,checked_at=excluded.checked_at,error=''""",
                        (source["source_key"],month,"records_found" if count else "checked_empty",count,
                         inserted_by_month.get(month,0),checked_at))
            report.append({"source":source["source_key"],"archive_url":source["archive_url"],"discovered":len(links),"inserted":inserted,"months_seen":sorted(months),"status":"completed"})
        except Exception as exc:
            checked_at=datetime.now(timezone.utc).isoformat()
            with sqlite3.connect(path) as db:
                for month in _expected_months(start,end):
                    db.execute("""INSERT INTO current_affairs_archive_coverage
                        (source_key,month_key,status,discovered_count,inserted_count,checked_at,error)
                        VALUES(?,?,'failed',0,0,?,?)
                        ON CONFLICT(source_key,month_key) DO UPDATE SET status='failed',
                        discovered_count=0,inserted_count=0,checked_at=excluded.checked_at,error=excluded.error""",
                        (source["source_key"],month,checked_at,str(exc)[:300]))
            report.append({"source":source["source_key"],"archive_url":source["archive_url"],"status":"failed","error":str(exc)[:300]})
    expected=_expected_months(start,end)
    for row in report:
        row["missing_months"]=[m for m in expected if m not in row.get("months_seen",[])]
        row["coverage_complete"]=not row["missing_months"] and row["status"]=="completed"
    return {"period_start":start.isoformat(),"period_end":end.isoformat(),"expected_months":expected,"sources":report,
            "notice":"Discovered items are pending editorial review. A source is complete only when every requested month has at least one dated record; empty months require manual archive verification and are reported as gaps."}

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--database",default=None); p.add_argument("--start",default=None); p.add_argument("--end",default=None)
    p.add_argument("--source",action="append",dest="sources")
    a=p.parse_args(); today=date.today()
    start=date.fromisoformat(a.start) if a.start else date(today.year-1,today.month,today.day)
    end=date.fromisoformat(a.end) if a.end else today
    if start>end:p.error("--start must be on or before --end")
    from app.main import DATABASE_PATH
    print(json.dumps(backfill(a.database or DATABASE_PATH,start,end,a.sources),indent=2))
if __name__=="__main__": main()
