import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.current_affairs import (
    ensure_current_affairs_schema,
    suggest_mapping,
    review_item,
    approved_items_for_period,
    ingest_source,
    list_items,
    refresh_suggested_mappings,
    confirm_mapping,
    _redirect_target_summary,
    _approved_redirect_url,
)


def _database(path):
    with sqlite3.connect(path) as db:
        db.execute("CREATE TABLE users(id INTEGER PRIMARY KEY)")
        db.execute("INSERT INTO users(id) VALUES(1)")
    ensure_current_affairs_schema(str(path))
    with sqlite3.connect(path) as db:
        source_id = db.execute(
            "SELECT id FROM current_affairs_sources WHERE source_key='pib_press_releases'"
        ).fetchone()[0]
        db.execute("""INSERT INTO current_affairs_items
            (source_id,external_id,canonical_url,title,summary,published_at,discovered_at,
             content_hash,exam_ids_json)
            VALUES(?,?,?,?,?,?,?,?,?)""",
            (source_id,"item-1","https://pib.gov.in/item-1",
             "Uttar Pradesh launches new tiger reserve and forest conservation programme",
             "The programme expands wildlife habitat protection, biodiversity conservation and forest management in Uttar Pradesh.",
             "2026-12-01T10:00:00+00:00","2026-12-01T10:00:00+00:00","hash-1","[]"))
        rbi_source_id = db.execute("SELECT id FROM current_affairs_sources WHERE source_key='rbi_press_releases'").fetchone()[0]
        db.execute("""INSERT INTO current_affairs_items
            (source_id,external_id,canonical_url,title,summary,published_at,discovered_at,
             content_hash,exam_ids_json)
            VALUES(?,?,?,?,?,?,?,?,?)""",
            (rbi_source_id,"item-2","https://pib.gov.in/item-2",
             "RBI Monetary Policy Committee changes the repo rate",
             "The central bank discusses inflation, monetary policy and credit conditions.",
             "2026-12-01T11:00:00+00:00","2026-12-01T11:00:00+00:00","hash-2","[]"))
    return str(path)


def test_one_forest_story_is_reused_with_exam_specific_topic_links(tmp_path):
    path = _database(tmp_path / "current-affairs.db")
    with sqlite3.connect(path) as db:
        forest_id = db.execute("SELECT id FROM current_affairs_items WHERE external_id='item-1'").fetchone()[0]

    result = suggest_mapping(path, forest_id)
    assert set(result["exam_ids"]) == {"upsc_cse", "upsc_ifos", "uppsc_pcs", "uppsc_acf_rfo"}
    contexts = result["exam_contexts"]
    assert "General Studies" in contexts["upsc_cse"]["exam_note"]
    assert any(topic.startswith("ifos.forestry") for topic in contexts["upsc_ifos"]["topic_ids"])
    assert any(topic.startswith("up.state_specific") for topic in contexts["uppsc_pcs"]["topic_ids"])
    assert any(topic.startswith("ifos.forestry") for topic in contexts["uppsc_acf_rfo"]["topic_ids"])

    with sqlite3.connect(path) as db:
        tags = db.execute("SELECT exam_id,topic_ids_json FROM current_affairs_exam_tags WHERE item_id=?",
                          (forest_id,)).fetchall()
    assert len(tags) == 4
    by_exam = {row[0]: row[1] for row in tags}
    assert "ifos.forestry" in by_exam["upsc_ifos"]
    assert "ifos.forestry" not in by_exam["upsc_cse"]


def test_rbi_economy_story_is_not_added_to_forestry_exam_sections(tmp_path):
    path = _database(tmp_path / "rbi-current-affairs.db")
    with sqlite3.connect(path) as db:
        item_id = db.execute("SELECT id FROM current_affairs_items WHERE external_id='item-2'").fetchone()[0]

    result = suggest_mapping(path, item_id)
    assert set(result["exam_ids"]) == {"upsc_cse", "uppsc_pcs"}
    assert "upsc_ifos" not in result["exam_ids"]
    assert "uppsc_acf_rfo" not in result["exam_ids"]


def test_approval_keeps_automatic_mapping_and_exam_specific_edition_context(tmp_path):
    path = _database(tmp_path / "approved-current-affairs.db")
    with sqlite3.connect(path) as db:
        item_id = db.execute("SELECT id FROM current_affairs_items WHERE external_id='item-1'").fetchone()[0]

    result = review_item(path, item_id, 1, "approved", "Verified at official publisher")
    assert result["review_status"] == "approved"
    assert set(result["mapping"]["exam_ids"]) == {"upsc_cse", "upsc_ifos", "uppsc_pcs", "uppsc_acf_rfo"}

    ifos_items = approved_items_for_period(path, "2026-12-01", "2026-12-01", "upsc_ifos")
    pcs_items = approved_items_for_period(path, "2026-12-01", "2026-12-01", "uppsc_pcs")
    assert len(ifos_items) == len(pcs_items) == 1
    assert any(topic.startswith("ifos.forestry") for topic in ifos_items[0]["topic_ids"])
    assert not any(topic.startswith("ifos.forestry") for topic in pcs_items[0]["topic_ids"])
    assert "Indian Forest Service" in ifos_items[0]["exam_relevance"]
    assert "Uttar Pradesh" in pcs_items[0]["exam_relevance"]


def test_unmatched_item_is_not_broadcast_to_all_exams(tmp_path):
    path = _database(tmp_path / "unmatched-current-affairs.db")
    with sqlite3.connect(path) as db:
        source_id = db.execute("SELECT id FROM current_affairs_sources WHERE source_key='pib_press_releases'").fetchone()[0]
        cur = db.execute("""INSERT INTO current_affairs_items
            (source_id,external_id,canonical_url,title,summary,published_at,discovered_at,content_hash,exam_ids_json)
            VALUES(?,?,?,?,?,?,?,?,?)""",
            (source_id,"item-3","https://pib.gov.in/item-3","A cultural festival was held",
             "A local cultural event took place.", "2026-12-01","2026-12-01","hash-3","[]"))
        item_id = cur.lastrowid

    result = suggest_mapping(path, item_id)
    assert result["exam_ids"] == []
    assert result["mapping_status"] == "unmapped"

def test_new_feed_items_are_mapped_to_relevant_exams_during_ingestion(tmp_path):
    path = _database(tmp_path / "ingestion-current-affairs.db")
    with sqlite3.connect(path) as db:
        source_id = db.execute(
            "SELECT id FROM current_affairs_sources WHERE source_key='pib_press_releases'"
        ).fetchone()[0]
    payload = b"""<?xml version="1.0"?>
    <rss><channel><item>
      <title>New tiger conservation and forest habitat programme</title>
      <link>https://pib.gov.in/PressReleasePage.aspx?PRID=12345</link>
      <guid>pib-12345</guid>
      <description>Wildlife protection, biodiversity and forest management initiative.</description>
      <pubDate>Tue, 01 Dec 2026 10:00:00 GMT</pubDate>
    </item></channel></rss>"""
    result = ingest_source(path, source_id, fetcher=lambda _url: payload)
    assert result["new_items"] == 1
    assert result["auto_mapped"] == 1
    ifos = list_items(path, "pending_review", 20, exam_id="upsc_ifos")
    cse = list_items(path, "pending_review", 20, exam_id="upsc_cse")
    assert len(ifos) == len(cse) == 1
    assert any(topic.startswith("ifos.forestry") for topic in ifos[0]["topic_ids"])
    assert not any(topic.startswith("ifos.forestry") for topic in cse[0]["topic_ids"])


def test_daily_refresh_reclassifies_auto_mappings_but_preserves_confirmed_items(tmp_path):
    path = _database(tmp_path / "relevance-refresh.db")
    with sqlite3.connect(path) as db:
        first = db.execute("SELECT id FROM current_affairs_items WHERE external_id='item-1'").fetchone()[0]
        second = db.execute("SELECT id FROM current_affairs_items WHERE external_id='item-2'").fetchone()[0]

    confirm_mapping(path, first, ["upsc_cse"], ["gs.environment.biodiversity"], 1)
    result = refresh_suggested_mappings(path, limit=20)

    assert result["items_refreshed"] == 1
    assert result["mapped"] == 1
    with sqlite3.connect(path) as db:
        first_state = db.execute(
            "SELECT mapping_status,classified_at FROM current_affairs_items WHERE id=?", (first,)
        ).fetchone()
        second_state = db.execute(
            "SELECT mapping_status,classified_at FROM current_affairs_items WHERE id=?", (second,)
        ).fetchone()
    assert first_state[0] == "confirmed"
    assert first_state[1] is None
    assert second_state[0] == "suggested"
    assert second_state[1]


def test_redirect_diagnostic_exposes_host_and_path_but_not_query_or_fragment():
    summary = _redirect_target_summary(
        "https://pib.gov.in/RssMain.aspx?ModId=6",
        "https://www.pib.gov.in/RssMain.aspx?token=secret&tracking=1#section",
    )
    assert summary == {
        "host": "www.pib.gov.in",
        "path": "/RssMain.aspx",
    }
    assert "secret" not in str(summary)
    assert "tracking" not in str(summary)


def test_only_verified_pib_rss_redirect_is_accepted():
    source = "https://pib.gov.in/RssMain.aspx?ModId=6&Lang=1&Regid=3"
    assert _approved_redirect_url(
        source,
        "https://www.pib.gov.in/RssMain.aspx?ModId=6&Lang=1&Regid=3",
    ) == "https://www.pib.gov.in/RssMain.aspx?ModId=6&Lang=1&Regid=3"


def test_pib_redirect_allowlist_rejects_untrusted_host_path_and_scheme():
    source = "https://pib.gov.in/RssMain.aspx?ModId=6&Lang=1&Regid=3"
    rejected = [
        "https://evil.example/RssMain.aspx?ModId=6",
        "https://www.pib.gov.in.evil.example/RssMain.aspx?ModId=6",
        "https://www.pib.gov.in/unexpected.aspx?ModId=6",
        "http://www.pib.gov.in/RssMain.aspx?ModId=6",
        "https://user@www.pib.gov.in/RssMain.aspx?ModId=6",
        "https://www.pib.gov.in:444/RssMain.aspx?ModId=6",
        "https://www.pib.gov.in:invalid/RssMain.aspx?ModId=6",
        "https://www.pib.gov.in/RssMain.aspx?ModId=18&Lang=1&Regid=3",
        "https://www.pib.gov.in/RssMain.aspx?ModId=6&Lang=2&Regid=3",
        "https://www.pib.gov.in/RssMain.aspx?ModId=6&Lang=1&Regid=4",
    ]
    for location in rejected:
        assert _approved_redirect_url(source, location) is None


def test_pib_redirect_allowlist_rejects_redirects_from_other_source_hosts():
    assert _approved_redirect_url(
        "https://attacker.example/RssMain.aspx",
        "https://www.pib.gov.in/RssMain.aspx",
    ) is None
