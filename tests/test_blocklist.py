from dnsproxy.blocklist import Blocklist


def test_blocks_domain_and_subdomains_only():
    bl = Blocklist(["ads.example.com"])
    assert bl.is_blocked("ads.example.com")
    assert bl.is_blocked("x.y.ads.example.com")
    assert bl.is_blocked("ADS.example.com.")
    assert not bl.is_blocked("example.com")
    assert not bl.is_blocked("notads.example.com")


def test_from_file(tmp_path):
    f = tmp_path / "bl.txt"
    f.write_text("# comentariu\nfoo.com\n0.0.0.0 bar.com # inline\n127.0.0.1 localhost\n\n")
    bl = Blocklist.from_file(str(f))
    assert len(bl) == 2 and bl.is_blocked("bar.com") and not bl.is_blocked("localhost")
