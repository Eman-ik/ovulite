"""Phase 5: what can be checked of the requirements that need people or a server.

SEC-9 (Phase 5c): outside development, all traffic uses HTTPS with TLS 1.2 or later. The production proxy
(`deploy/Caddyfile`, run by `docker-compose.prod.yml`) allows TLS 1.2 and 1.3 only, sends HSTS and lets Caddy redirect
plain HTTP; `.work/p5c_tls.sh` ran it on 22 November in its own container: TLS 1.0 and 1.1 refused by the server, 1.2
and 1.3 accepted, HTTP answered 308 to HTTPS, HSTS sent. This test keeps the configuration from drifting.
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]


def test_sec_9_the_production_proxy_serves_https_only_with_tls_1_2_or_later():
    caddy = (ROOT / "deploy" / "Caddyfile").read_text(encoding="utf-8")
    snippet = re.search(r"\(https_only\) \{(.*?)\n\}", caddy, re.S).group(1)
    assert re.search(r"protocols tls1\.2 tls1\.3", snippet)
    assert 'Strict-Transport-Security "max-age=31536000"' in snippet
    sites = re.findall(r"^\{\$(API|APP)_DOMAIN:[a-z.]+\} \{\n\timport https_only\n", caddy, re.M)
    assert sorted(sites) == ["API", "APP"]  # both sites, nothing served without it
    assert "http://" not in caddy and "auto_https off" not in caddy  # no site opted out of HTTPS
    overlay = (ROOT / "docker-compose.prod.yml").read_text(encoding="utf-8")
    assert "ENVIRONMENT=production" in overlay and "./deploy/Caddyfile:/etc/caddy/Caddyfile" in overlay
