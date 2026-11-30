"""Pagina web cu statistici + endpoint JSON."""
import html
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .stats import Stats

HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "Content-Security-Policy": (
        "default-src 'none'; style-src 'self'; script-src 'self'; "
        "connect-src 'self'; base-uri 'none'; frame-ancestors 'none'"
    ),
    "Cache-Control": "no-store",
}


def render_html(snap: dict, blocklist_size: int) -> str:
    def rows(items):
        return "".join(
            f"<tr><td>{html.escape(d)}</td><td>{n}</td></tr>" for d, n in items
        ) or '<tr><td colspan="2" class="empty">Nicio cerere inca.</td></tr>'

    c = snap["counters"]
    labels = (
        ("total", "Cereri totale", "Toate cererile procesate"),
        ("blocked", "Cereri blocate", "Domenii din blocklist"),
        ("cached", "Din cache", "Fara o noua cerere upstream"),
        ("forwarded", "Trimise upstream", "Rezolvate prin serverul DNS"),
    )
    cards = "".join(
        f'<article class="metric {key}"><span>{label}</span>'
        f'<strong id="count-{key}">{c[key]:,}</strong><small>{hint}</small></article>'
        for key, label, hint in labels
    )
    return f"""<!doctype html>
<html lang="ro"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>DNS proxy | Statistici live</title>
<link rel="stylesheet" href="/dashboard.css">
<script src="/dashboard.js" defer></script></head><body>
<header><a class="brand" href="/">D<span>NS</span> proxy</a>
<span class="badge">UDP + TCP</span><a class="api-link" href="/api/stats">API JSON ↗</a></header>
<main>
<section class="heading"><div><p class="eyebrow">NETWORK OVERVIEW</p>
<h1>Reteaua ta, la vedere.</h1>
<p class="muted">Trafic DNS, domenii blocate si raspunsuri din cache.</p></div>
<div class="live"><span id="connection" role="status">Conectare...</span>
<small id="updated">Actualizare automata la 2 secunde</small></div></section>
<noscript><p class="notice">JavaScript este oprit. Reincarca pagina pentru date noi.</p></noscript>
<p id="fetch-error" class="notice" role="alert" hidden></p>
<section class="metrics" aria-label="Contoare DNS">{cards}</section>
<section class="overview">
<article class="panel activity"><div class="panel-heading"><div>
<p class="eyebrow">LIVE TRAFFIC</p><h2>Activitate DNS</h2></div>
<span class="badge"><span id="query-rate">--</span> cereri/s</span></div>
<div class="legend"><span class="teal-dot">Cereri totale</span>
<span class="pink-dot">Blocate</span></div>
<svg id="traffic" viewBox="0 0 720 160" role="img"
aria-label="Cereri pe interval de actualizare, in aceasta sesiune">
<path class="grid" d="M0 20H720 M0 65H720 M0 110H720 M0 155H720"/>
<polyline id="total-line" class="total-line" points=""/>
<polyline id="blocked-line" class="blocked-line" points=""/></svg>
<div class="chart-footer"><span>Ultimele 60 de esantioane din aceasta pagina</span>
<span id="chart-scale">Se colecteaza date...</span></div></article>
<article class="panel protection"><p class="eyebrow">FILTRARE</p>
<h2>Rata de blocare</h2><strong id="blocked-percent">--</strong>
<progress id="blocked-progress" max="100" value="0" aria-label="Procent cereri blocate">
</progress><p class="muted">Din totalul cererilor procesate</p>
<div class="detail"><span>Domenii in blocklist</span>
<b>{blocklist_size:,}</b></div>
<div class="detail"><span>Uptime</span><b id="uptime">{snap['uptime_seconds']}s</b></div>
</article></section>
<section class="domain-panels">
<article class="panel"><div class="panel-heading"><div><p class="eyebrow">BLOCKLIST HITS</p>
<h2>Domenii blocate</h2></div><span class="tag">Top 20</span></div>
<div class="table-wrap"><table><thead><tr><th>Domeniu</th><th>Cereri</th></tr></thead>
<tbody id="blocked-domains">{rows(snap['blocked_domains'])}</tbody></table></div></article>
<article class="panel"><div class="panel-heading"><div><p class="eyebrow">DNS REQUESTS</p>
<h2>Cele mai cerute domenii</h2></div><span class="tag">Top 20</span></div>
<div class="table-wrap"><table><thead><tr><th>Domeniu</th><th>Cereri</th></tr></thead>
<tbody id="top-domains">{rows(snap['top_domains'])}</tbody></table></div></article></section>
<section class="health panel" aria-label="Erori si limite">
<span>Erori upstream / parsare <b id="count-error">{c['error']}</b></span>
<span>Limitate per client <b id="count-rate_limited">{c['rate_limited']}</b></span>
<span>Capacitate depasita <b id="count-overloaded">{c['overloaded']}</b></span></section>
<footer><span>DNS PROXY / LOCAL DASHBOARD</span>
<span>Statistici in memorie, resetate la repornirea serverului.</span></footer>
</main></body></html>"""


def make_web_server(addr, stats: Stats, blocklist_size: int) -> ThreadingHTTPServer:
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802 (numele e impus de http.server)
            if self.path == "/api/stats":
                body, ctype = json.dumps(stats.snapshot()).encode(), "application/json"
            elif self.path in ("/", "/index.html"):
                body = render_html(stats.snapshot(), blocklist_size).encode()
                ctype = "text/html; charset=utf-8"
            elif self.path in ("/dashboard.css", "/dashboard.js"):
                body = Path(__file__).with_name(self.path[1:]).read_bytes()
                ctype = (
                    "text/css; charset=utf-8" if self.path.endswith(".css")
                    else "text/javascript; charset=utf-8"
                )
            else:
                self.send_error(404)
                return
            self.send_response(200)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            for k, v in HEADERS.items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):  # fara zgomot in consola
            pass

    server = ThreadingHTTPServer(addr, Handler)
    server.daemon_threads = True
    return server
