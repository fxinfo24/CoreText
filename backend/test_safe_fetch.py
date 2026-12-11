"""SSRF guard tests for app.safe_fetch. No DB needed:  python test_safe_fetch.py"""
import http.server
import socket
import sys
import threading

from app import safe_fetch as sf

PASS = FAIL = 0


def check(name, cond, detail=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"  PASS  {name}")
    else:
        FAIL += 1
        print(f"  FAIL  {name}  {detail}")


def blocked(url):
    try:
        sf.fetch(url, timeout=2)
        return False
    except sf.FetchError:
        return True


class H(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        p = self.path
        if p == "/ok":
            self._send(200, b"<html><title>ok</title></html>")
        elif p == "/redir-ok":
            self._redir("/ok")
        elif p == "/redir-private":
            self._redir("http://169.254.169.254/latest/meta-data/")
        elif p == "/redir-loop":
            self._redir("/redir-loop")
        elif p == "/big":
            self._send(200, b"x" * 50_000)
        elif p == "/host":
            self._send(200, self.headers.get("Host", "").encode())
        else:
            self._send(404, b"nope")

    do_HEAD = do_GET

    def _send(self, code, body):
        self.send_response(code)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _redir(self, loc):
        self.send_response(302)
        self.send_header("Location", loc)
        self.send_header("Content-Length", "0")
        self.end_headers()


srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
PORT = srv.server_address[1]
threading.Thread(target=srv.serve_forever, daemon=True).start()

print("-- address / URL guard (nothing allowed)")
for label, url in [
    ("loopback ip", "http://127.0.0.1/"),
    ("localhost name", "http://localhost/"),
    ("cloud metadata ip", "http://169.254.169.254/latest/meta-data/"),
    ("private 10/8", "http://10.0.0.5/"),
    ("private 192.168/16", "http://192.168.1.1/"),
    ("private 172.16/12", "http://172.16.0.1/"),
    ("CGNAT 100.64/10", "http://100.64.0.1/"),
    ("0.0.0.0", "http://0.0.0.0/"),
    ("decimal-encoded 127.0.0.1", "http://2130706433/"),
    ("hex-encoded 127.0.0.1", "http://0x7f.0.0.1/"),
    ("ipv6 loopback", "http://[::1]/"),
    ("ipv4-mapped ipv6 loopback", "http://[::ffff:127.0.0.1]/"),
    ("ipv6 link-local", "http://[fe80::1]/"),
    ("ipv6 unique-local", "http://[fd00::1]/"),
    ("6to4 form", "http://[2002:7f00:1::1]/"),
    ("file scheme", "file:///etc/passwd"),
    ("ftp scheme", "ftp://example.com/"),
    ("gopher scheme", "gopher://example.com/"),
    ("embedded credentials", "http://user:pw@example.com/"),
    ("credential-confusion host", "http://example.com@127.0.0.1/"),
    ("non-web port 22", "http://example.com:22/"),
    ("non-web port 6379", "http://example.com:6379/"),
    ("empty host", "http:///path"),
    ("garbage", "not a url"),
]:
    check(f"blocked: {label}", blocked(url), url)

print("-- fixture server reachable only through the explicit test hook")
check("fixture blocked by default (port)", blocked(f"http://127.0.0.1:{PORT}/ok"))
sf.TEST_ALLOW_PORTS.add(PORT)
check("fixture blocked by default (ip)", blocked(f"http://127.0.0.1:{PORT}/ok"))
sf.TEST_ALLOW_IPS.add("127.0.0.1")

print("-- fetching, redirects, caps")
r = sf.fetch(f"http://127.0.0.1:{PORT}/ok")
check("plain fetch 200 + body", r.status == 200 and b"<title>ok</title>" in r.body)
r = sf.fetch(f"http://127.0.0.1:{PORT}/redir-ok")
check("follows a redirect, records hops", r.status == 200 and r.url.endswith("/ok") and len(r.hops) == 2, str(r.hops))
check("redirect INTO cloud metadata ip is blocked", blocked(f"http://127.0.0.1:{PORT}/redir-private"))
try:
    sf.fetch(f"http://127.0.0.1:{PORT}/redir-loop")
    loop_ok = False
except sf.FetchError as e:
    loop_ok = "redirect" in str(e).lower()
check("redirect loop stops (max hops)", loop_ok)
r = sf.fetch(f"http://127.0.0.1:{PORT}/big", max_bytes=1000)
check("body capped and flagged truncated", len(r.body) == 1000 and r.truncated)
r = sf.fetch(f"http://127.0.0.1:{PORT}/missing")
check("404 returned as a status, not an exception", r.status == 404)
r = sf.fetch(f"http://127.0.0.1:{PORT}/ok", method="HEAD")
check("HEAD returns status and no body", r.status == 200 and r.body == b"")

print("-- DNS pinning (no re-resolve, Host header preserved)")
real_gai = socket.getaddrinfo
real_cc = socket.create_connection
seen = []


def fake_gai(host, port, *a, **k):
    if host == "pinned.test":
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", port))]
    return real_gai(host, port, *a, **k)


def spy_cc(addr, *a, **k):
    seen.append(addr)
    return real_cc(addr, *a, **k)


socket.getaddrinfo, socket.create_connection = fake_gai, spy_cc
try:
    r = sf.fetch(f"http://pinned.test:{PORT}/host")
finally:
    socket.getaddrinfo, socket.create_connection = real_gai, real_cc
check("connects to the validated IP, not the hostname", seen and seen[0][0] == "127.0.0.1", str(seen))
check("Host header still carries the original name", r.body.decode().startswith("pinned.test"), r.body.decode())

print("-- mixed DNS answers: one private address poisons the lot")


def mixed_gai(host, port, *a, **k):
    if host == "mixed.test":
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", port)),
                (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("10.0.0.1", port))]
    return real_gai(host, port, *a, **k)


socket.getaddrinfo = mixed_gai
try:
    mixed_blocked = blocked("http://mixed.test/")
finally:
    socket.getaddrinfo = real_gai
check("any private answer blocks the host", mixed_blocked)

srv.shutdown()
print(f"\n=== {PASS} passed, {FAIL} failed ===")
sys.exit(1 if FAIL else 0)
