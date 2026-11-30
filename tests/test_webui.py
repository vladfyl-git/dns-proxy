import json
import threading
from urllib.error import HTTPError
from urllib.request import urlopen

import pytest

from dnsproxy.stats import Stats
from dnsproxy.webui import make_web_server, render_html


@pytest.fixture
def dashboard():
    stats = Stats()
    server = make_web_server(("127.0.0.1", 0), stats, 123)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}", stats
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


def test_domains_are_escaped():
    s = Stats()
    s.record("blocked", "<script>alert(1)</script>.evil.com")
    page = render_html(s.snapshot(), 1)
    assert "<script>" not in page and "&lt;script&gt;" in page


def test_stats_memory_bounded():
    s = Stats()
    for i in range(20_000):
        s.record("forwarded", f"{i}.rand.com")
    assert len(s._top) <= 10_000


def test_dashboard_live_api_and_assets(dashboard):
    base, stats = dashboard
    with urlopen(base, timeout=2) as response:
        page = response.read().decode()
        policy = response.headers["Content-Security-Policy"]
    assert 'src="/dashboard.js"' in page
    assert 'href="/dashboard.css"' in page
    assert 'http-equiv="refresh"' not in page
    assert "script-src 'self'" in policy
    assert "connect-src 'self'" in policy
    assert "'unsafe-inline'" not in policy
    for path, content_type in (
        ("/dashboard.css", "text/css"),
        ("/dashboard.js", "text/javascript"),
    ):
        with urlopen(base + path, timeout=2) as response:
            assert response.headers.get_content_type() == content_type
            assert response.headers["Cache-Control"] == "no-store"
            assert response.read()
    stats.record("blocked", "<img src=x onerror=alert(1)>.example")
    with urlopen(base + "/api/stats", timeout=2) as response:
        snap = json.load(response)
    assert snap["counters"]["blocked"] == 1
    assert snap["blocked_domains"] == [["<img src=x onerror=alert(1)>.example", 1]]
    with urlopen(base, timeout=2) as response:
        page = response.read().decode()
    assert "<img src=x" not in page
    assert "&lt;img src=x" in page


def test_dashboard_does_not_serve_arbitrary_files(dashboard):
    base, _ = dashboard
    with pytest.raises(HTTPError) as error:
        urlopen(base + "/../__main__.py", timeout=2)
    assert error.value.code == 404
