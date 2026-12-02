from datetime import date
from app.archive_backfill import parse_date, parse_archive_html

def test_parse_date_supports_official_archive_formats():
    assert parse_date("Published 06/Jul/2026") == date(2026,7,6)
    assert parse_date("Notification dated 24-12-2025") == date(2025,12,24)
    assert parse_date("August 31, 2026") == date(2026,8,31)

def test_archive_parser_keeps_only_same_host_dated_records():
    html=b"""<table><tr><td>06/Jul/2026</td><td><a href='https://example.gov.in/a.pdf'>Official notice</a></td></tr>
    <tr><td>01/Jan/2024</td><td><a href='https://example.gov.in/old.pdf'>Old notice</a></td></tr>
    <tr><td>05/Jul/2026</td><td><a href='https://external.example/unsafe.pdf'>External</a></td></tr></table>"""
    records=parse_archive_html(html,"https://example.gov.in/archive","example.gov.in",date(2025,12,2),date(2026,12,2))
    assert len(records)==1
    assert records[0]["title"]=="Official notice"
    assert records[0]["published_at"]=="2026-07-06"


def test_archive_parser_accepts_configured_host_aliases():
    html=b"""<table><tr><td>18/Nov/2026</td><td><a href='https://information.up.gov.in/doc.pdf'>Cabinet decision</a></td></tr></table>"""
    records=parse_archive_html(html,"https://www.information.up.gov.in/archive","www.information.up.gov.in,information.up.gov.in",date(2025,12,2),date(2026,12,2))
    assert len(records)==1
    assert records[0]["title"]=="Cabinet decision"
