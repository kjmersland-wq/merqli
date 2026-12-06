from __future__ import annotations

import json
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
from typer.testing import CliRunner

from merqli.cli import app
from merqli.core.check import build_report, report_markdown
from merqli.match import Answers
from tests import site_fixtures as sf

runner = CliRunner()


@pytest.fixture
def local_site() -> Iterator[str]:
    site = sf.NO_REFUND

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            status, body = site.get(self.path.split("?")[0], (404, "Not found"))
            data = body.encode()
            self.send_response(status)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *args: object) -> None:
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        yield f"http://127.0.0.1:{server.server_port}/"
    finally:
        server.shutdown()
        server.server_close()


def test_check_json_against_local_fixture_server(local_site: str) -> None:
    result = runner.invoke(
        app,
        ["check", local_site, "--country", "PL", "--entity", "individual", "--sells", "saas",
         "--json", "--insecure-allow-private-network"],
    )  # fmt: skip
    assert result.exit_code == 0, result.output
    data = json.loads(result.output)
    assert data["recommendation"]["best"] == "dodo"
    assert data["scan"]["error"] is None
    refund = next(c for c in data["scan"]["checks"] if c["id"] == "refund_cancellation")
    assert refund["status"] == "fail"
    assert data["fixes"][0]["check_id"] == "refund_cancellation"


def test_check_text_output_and_norwegian(local_site: str) -> None:
    result = runner.invoke(
        app,
        ["check", local_site, "--country", "NO", "--entity", "company", "--sells", "saas",
         "--lang", "nb", "--insecure-allow-private-network"],
    )  # fmt: skip
    assert result.exit_code == 0, result.output
    assert "Leverandørregler sjekket" in result.output
    assert "Dette er informasjon, ikke juridisk" in result.output


def test_private_target_is_refused_without_the_hidden_flag(local_site: str) -> None:
    result = runner.invoke(app, ["check", local_site, "--country", "PL", "--json"])
    assert result.exit_code == 2
    assert json.loads(result.output)["scan"]["error"]


def test_check_without_url_only_matches() -> None:
    result = runner.invoke(
        app, ["check", "--country", "PL", "--entity", "individual", "--sells", "saas"]
    )
    assert result.exit_code == 0, result.output
    assert "Best match for you" in result.output
    assert "Site readiness" not in result.output


def test_bad_price_is_rejected() -> None:
    for bad in ("abc", "0", "-5", "1.999"):
        result = runner.invoke(app, ["check", "--price", bad])
        assert result.exit_code == 2, bad


def test_report_never_recommends_lemon_squeezy_and_lists_it_as_unavailable() -> None:
    text = report_markdown(build_report(Answers(country="PL", entity="individual"), None))
    assert "Lemon Squeezy" in text
    best = text.split("## Best match for you: ")[1].split("\n")[0]
    assert "Lemon" not in best


def test_report_shows_source_for_checks_and_the_honesty_line() -> None:
    import asyncio

    from merqli.scan import check as scan_check

    scan = asyncio.run(
        scan_check(
            "https://acme.test/",
            transport=sf.transport_for({"acme.test": sf.NO_REFUND}),
            resolver=sf.FakeResolver(),
        )
    )
    text = report_markdown(
        build_report(Answers(country="PL", entity="individual", sells=("saas",)), scan)
    )
    assert "It is not an approval" in text
    assert "https://docs.dodopayments.com" in text


def test_check_tax_flag_json_and_markdown(local_site: str) -> None:
    base = ["check", local_site, "--country", "PL", "--entity", "individual", "--sells", "saas",
            "--insecure-allow-private-network"]  # fmt: skip
    mor = json.loads(runner.invoke(app, [*base, "--tax", "mor", "--json"]).output)
    assert mor["recommendation"]["answers"]["tax_handling"] == "mor"
    assert mor["recommendation"]["tax_advice"] is None
    unsure = json.loads(runner.invoke(app, [*base, "--json"]).output)  # no TTY: asks nothing
    assert unsure["recommendation"]["answers"]["tax_handling"] == "unsure"
    assert unsure["recommendation"]["tax_advice"]["recommended"] == "mor"
    alias = json.loads(runner.invoke(app, [*base, "--processor-ok", "--json"]).output)
    assert alias["recommendation"]["answers"]["tax_handling"] == "unsure"
    text = runner.invoke(app, [*base, "--tax", "self", "--lang", "nb"]).output
    assert "Jeg tar det selv" in text
    en = runner.invoke(app, base).output
    assert "Our suggestion:" in en
