import sqlite3, sys
from pathlib import Path
import pytest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from app.current_affairs import ensure_current_affairs_schema,ingest_source,list_items,list_sources,parse_feed,review_item,suggest_mapping,confirm_mapping,approved_items_for_period,save_edition,list_editions,get_edition,set_item_state
from app.document_pipeline import validate_topic_ids
RSS=b"""<?xml version="1.0"?><rss version="2.0"><channel><item><title>Environment policy update</title><link>https://pib.gov.in/example?id=1</link><guid>pib-1</guid><pubDate>Sat, 28 Nov 2026 10:00:00 GMT</pubDate><description><![CDATA[<p>Government announced a <b>policy</b> update.</p>]]></description></item><item><title>Unsafe link</title><link>https://example.com/no</link><guid>bad</guid></item></channel></rss>"""
def setup(path): ensure_current_affairs_schema(str(path))
def test_sources_are_curated_and_single_feed_enabled(tmp_path):
 p=tmp_path/"ca.db"; setup(p); items=list_sources(str(p))
 assert len(items)>=5
 assert {x["source_key"] for x in items if x["enabled"]}=={"pib_press_releases","pib_features","rbi_press_releases","rbi_notifications"}
def test_parser_sanitises_and_rejects_external_host():
 items=parse_feed(RSS,"pib.gov.in")
 assert len(items)==1 and items[0]["title"]=="Environment policy update"
 assert "<p>" not in items[0]["summary"] and items[0]["published_at"].startswith("2026-11-28")
def test_ingestion_is_idempotent_and_review_gated(tmp_path):
 p=tmp_path/"ca.db"; setup(p); sid=next(x["id"] for x in list_sources(str(p)) if x["source_key"]=="pib_press_releases")
 assert ingest_source(str(p),sid,lambda _:RSS)["new_items"]==1
 assert ingest_source(str(p),sid,lambda _:RSS)["new_items"]==0
 pending=list_items(str(p)); assert len(pending)==1 and pending[0]["review_status"]=="pending_review"
 assert review_item(str(p),pending[0]["id"],8,"approved")["review_status"]=="approved"
 assert list_items(str(p),"approved")[0]["id"]==pending[0]["id"]
def test_reference_only_sources_cannot_be_fetched(tmp_path):
 p=tmp_path/"ca.db"; setup(p); sid=next(x["id"] for x in list_sources(str(p)) if x["source_key"]=="upsc")
 with pytest.raises(ValueError): ingest_source(str(p),sid,lambda _:RSS)
def test_review_missing_item_fails(tmp_path):
 p=tmp_path/"ca.db"; setup(p)
 with pytest.raises(LookupError): review_item(str(p),404,1,"approved")

def test_mapping_edition_and_revision_workflow(tmp_path):
 p=tmp_path/"ca.db";setup(p); sid=next(x["id"] for x in list_sources(str(p)) if x["source_key"]=="pib_press_releases")
 ingest_source(str(p),sid,lambda _:RSS); item=list_items(str(p))[0]
 suggestion=suggest_mapping(str(p),item["id"]); assert suggestion["mapping_status"]=="suggested"
 confirm_mapping(str(p),item["id"],["upsc_ifos"],validate_topic_ids(["gs.environment.forests"]),1)
 review_item(str(p),item["id"],1,"approved")
 assert len(approved_items_for_period(str(p),"2026-11-28","2026-11-28","upsc_ifos"))==1
 edition=save_edition(str(p),1,"daily","upsc_ifos","2026-11-28","2026-11-28","Daily brief",{"summary":"x"},[item["id"]],"groq","test")
 assert get_edition(str(p),1,edition["id"])["content"]["summary"]=="x"
 assert list_editions(str(p),1)[0]["id"]==edition["id"]
 assert set_item_state(str(p),1,item["id"],saved=True,revision_status="review")["is_saved"]

def test_topic_mapping_ids_must_exist_in_gs_taxonomy():
 assert validate_topic_ids(["gs.environment.biodiversity"])==["gs.environment.biodiversity"]
 with pytest.raises(ValueError): validate_topic_ids(["not.a.real.topic"])
