from datetime import date
from app.archive_backfill import archive_coverage_report, backfill
from app.current_affairs import ensure_current_affairs_schema, list_sources


def test_archive_backfill_persists_month_level_coverage(tmp_path):
    database = str(tmp_path / "archive.db")
    ensure_current_affairs_schema(database)
    source = next(x for x in list_sources(database) if x["source_key"] == "pib_press_releases")
    payload = b"""<table>
      <tr><td>06/Jul/2026</td><td><a href='https://archive.pib.gov.in/item-1'>Official item</a></td></tr>
      <tr><td>18/Aug/2026</td><td><a href='https://archive.pib.gov.in/item-2'>Another item</a></td></tr>
    </table>"""
    result = backfill(database, date(2026, 7, 1), date(2026, 8, 31),
                      source_keys=["pib_press_releases"], fetcher=lambda _url: payload)
    assert result["sources"][0]["inserted"] == 2

    report = archive_coverage_report(database, date(2026, 7, 1), date(2026, 8, 31))
    row = next(x for x in report["sources"] if x["source_key"] == "pib_press_releases")
    assert row["months_checked"] == 2
    assert [m["status"] for m in row["months"]] == ["records_found", "records_found"]
    assert [m["discovered_count"] for m in row["months"]] == [1, 1]
    assert sum(m["inserted_count"] for m in row["months"]) == 2


def test_archive_coverage_distinguishes_not_checked_from_empty_month(tmp_path):
    database = str(tmp_path / "archive.db")
    ensure_current_affairs_schema(database)
    report = archive_coverage_report(database, date(2026, 7, 1), date(2026, 8, 31))
    row = next(x for x in report["sources"] if x["source_key"] == "pib_press_releases")
    assert row["months_checked"] == 0
    assert [m["status"] for m in row["months"]] == ["not_checked", "not_checked"]


def test_archive_backfill_records_failed_source_coverage(tmp_path):
    database = str(tmp_path / "archive.db")
    ensure_current_affairs_schema(database)
    backfill(database, date(2026, 7, 1), date(2026, 8, 31),
             source_keys=["pib_press_releases"],
             fetcher=lambda _url: (_ for _ in ()).throw(TimeoutError("source timeout")))
    report = archive_coverage_report(database, date(2026, 7, 1), date(2026, 8, 31))
    row = next(x for x in report["sources"] if x["source_key"] == "pib_press_releases")
    assert row["failed_months"] == 2
    assert all(m["status"] == "failed" for m in row["months"])
