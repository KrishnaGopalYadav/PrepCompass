import sqlite3

from app.syllabus_resources import ensure_syllabus_resource_schema, list_node_resources


def _database(path):
    with sqlite3.connect(path) as db:
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("CREATE TABLE syllabus_nodes(node_id TEXT PRIMARY KEY)")
        db.execute("CREATE TABLE resource_sources(source_id TEXT PRIMARY KEY,title TEXT,source_type TEXT,canonical_url TEXT,landing_url TEXT,authority_level TEXT,enabled INTEGER)")
        for node_id in ("cse-pre-economy", "pcs-mains-gs6"):
            db.execute("INSERT INTO syllabus_nodes VALUES(?)", (node_id,))
        db.executemany(
            "INSERT INTO resource_sources VALUES(?,?,?,?,?,?,?)",
            [
                ("economic-survey", "Economic Survey", "government_report", "https://www.indiabudget.gov.in/economicsurvey/", "https://www.indiabudget.gov.in/", "official", 1),
                ("rbi-publications", "RBI Publications", "regulator_report", "https://www.rbi.org.in/scripts/Publications.aspx", "https://www.rbi.org.in/", "official", 1),
                ("up-budget", "UP Budget", "state_government_report", "https://budget.up.nic.in/", "https://budget.up.nic.in/", "official", 1),
                ("up-economic-survey", "UP Economic Survey", "state_government_report", "https://up.gov.in/", "https://up.gov.in/", "official", 0),
            ],
        )
    return str(path)


def test_syllabus_nodes_receive_curated_relevant_resources(tmp_path):
    path = _database(tmp_path / "resources.db")
    ensure_syllabus_resource_schema(path)
    result = list_node_resources(path, ["cse-pre-economy", "pcs-mains-gs6"])
    assert {item["source_id"] for item in result["cse-pre-economy"]} == {
        "economic-survey", "rbi-publications"
    }
    assert {item["source_id"] for item in result["pcs-mains-gs6"]} == {"up-budget"}
    assert all(item["relevance"] in {"low", "medium", "high"} for values in result.values() for item in values)


def test_syllabus_resource_crosswalk_is_idempotent_and_hides_disabled_sources(tmp_path):
    path = _database(tmp_path / "resources.db")
    ensure_syllabus_resource_schema(path)
    ensure_syllabus_resource_schema(path)
    result = list_node_resources(path, ["pcs-mains-gs6"])
    assert len(result["pcs-mains-gs6"]) == 1
    assert result["pcs-mains-gs6"][0]["source_id"] == "up-budget"
