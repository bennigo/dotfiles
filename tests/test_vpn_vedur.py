"""vpn-vedur against a made-up gateway, made-up Microsoft pages, and a pretend sudo that turns nothing on."""
import atexit, glob, json, os, shutil, subprocess, sys, tempfile, threading, urllib.parse
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.environ.get("VPN_VEDUR", f"{HERE}/../local_bin/.local/bin/vpn-vedur")
START = """import importlib.machinery, importlib.util, json, sys
path, settings = sys.argv[1], json.loads(sys.argv[2])
loader = importlib.machinery.SourceFileLoader("v", path)
m = importlib.util.module_from_spec(importlib.util.spec_from_loader("v", loader)); sys.dont_write_bytecode = True
loader.exec_module(m); vars(m).update(settings); sys.argv = ["vpn-vedur", *sys.argv[3:]]; sys.exit(m.main())"""
ARGS = {"test": ["test"], "off": ["off"], "status": ["status"], "menu": ["menu"], "menubad": ["menu"], "ciscooff": ["off"], "ciscomenu": ["menu"], "ciscostatus": ["status"], "wrongword": ["of"]}
PW = 'made-up "pw" <&é'
BIN = tempfile.mkdtemp()
atexit.register(shutil.rmtree, BIN, True)
FAKES = {"resolvectl": "#!/bin/sh\n", "journalctl": "#!/bin/sh\n", "pass": r"""#!/bin/sh
printf 'made-up "pw" <&é\nemail: a@b.is\n'
""", "sudo": r"""#!/bin/sh
# Pretend: writes down what it was asked, runs nothing.
echo "$*" >>"$FAKE/calls"
case "$*" in
*check) [ ! -e "$FAKE/badsudo" ] ;;
*start*) read -r key; [ "$key" = SECRETSESSION ] && echo "key ok" >>"$FAKE/calls"; [ ! -e "$FAKE/helperfails" ] ;;
esac
"""}
for name, text in FAKES.items():
    with open(f"{BIN}/{name}", "w") as f: f.write(text)
    os.chmod(f"{BIN}/{name}", 0o755)

def page(body): return ("<html><head><meta charset=utf-8><title>Sign in</title></head><body>" + body + "</body></html>").encode()
def form(to, body): return page(f"<form method=post action='{to}'>{body}</form>")
BTN = "<input type=submit id=idSIButton9 value=Next>"

def run(mode, typed=""):
    seen = {"pw": 0, "log": []}
    class H(BaseHTTPRequestHandler):
        def log_message(self, *_): pass
        def out(self, b, code=200, **h):
            self.send_response(code); self.send_header("Content-Length", str(len(b)))
            for k, v in h.items(): self.send_header(k.replace("_", "-"), v)
            self.end_headers(); self.wfile.write(b)
        def do_GET(self):
            seen["log"].append(self.path)
            if self.path.startswith("/ms"):
                if mode == "foreign": return self.out(page("<input name=loginfmt>"+BTN+"Fake login"))
                if mode == "unknown": return self.out(page("Something new from Microsoft"))
                # like the real page: password box there already, but moved off screen
                return self.out(form("/pw", "<input name=loginfmt><input name=passwd type=password class=moveOffScreen aria-hidden=true style='position:absolute;left:-999px'>"+BTN))
            if self.path == "/wait":  # polls like the real page, then goes on
                n = "" if mode in ("noapprove", "closed") else "<script>setTimeout(()=>location='/stay',1500)</script>"
                return self.out(page("<div id=idDiv_SAOTCAS_Title>Approve sign in request</div><div id=idRichContext_DisplaySign>42</div>"+n))
            if self.path == "/stay": return self.out(form("/acs", "<div id=KmsiDescription>Stay signed in?</div><input type=button value=No id=idBtn_Back onclick='this.form.submit()'>"+BTN))
            self.out(page("done"))
        def do_POST(self):
            body = self.rfile.read(int(self.headers.get("Content-Length", 0))).decode()
            f = dict(urllib.parse.parse_qsl(body)); seen["log"].append(self.path)
            if self.path == "/":
                if 'type="init"' in body:
                    return self.out(f'<config-auth type="auth-request"><opaque is-for="sg"><x>1</x></opaque><auth id="main"><sso-v2-login>http://127.0.0.1:{port}/ms?a=1&#x26;b=2</sso-v2-login><sso-v2-token-cookie-name>acSamlv2Token</sso-v2-token-cookie-name><sso-v2-error-cookie-name>acSamlv2Error</sso-v2-error-cookie-name></auth></config-auth>'.encode())
                ok = "<sso-token>TOK+/=</sso-token>" in body and '<opaque is-for="sg"><x>1</x></opaque>' in body and mode != "nosession"
                return self.out(b'<config-auth type="complete"><session-token>SECRETSESSION</session-token></config-auth>' if ok else b'<config-auth type="auth-request"><error id="1">Denied</error></config-auth>')
            if self.path == "/pw":
                if f.get("loginfmt") != "a@b.is": return self.out(page("<div id=usernameError>no such user</div>"))
                return self.out(form("/check", "<input name=passwd type=password>"+BTN))
            if self.path == "/check":
                seen["pw"] += 1
                if f.get("passwd") != PW or mode == "badpw": return self.out(form("/check", "<div id=passwordError>Your account or password is incorrect.</div><input name=passwd type=password>"+BTN))
                if mode == "code": return self.out(page("<div data-value=PhoneAppOTP onclick=\"location='/otc'\">Use a code</div>") if False else form("/otc", "<input name=otc><input type=submit id=idSubmit_SAOTCC_Continue value=Verify>"))
                return self.out(b"", 302, Location="/wait")
            if self.path == "/otc": return self.out(b"", 302, Location="/stay") if f.get("otc") == "123456" else self.out(form("/otc", "<div id=idSpan_SAOTCC_Error_OTC>Wrong code</div>"))
            if self.path == "/acs":
                name = "acSamlv2Error" if mode == "samlerror" else "acSamlv2Token"
                return self.out(b"", 302, Location="/final", Set_Cookie=f"{name}={'ERR' if mode == 'samlerror' else 'TOK+/='}; path=/")
    srv = ThreadingHTTPServer(("127.0.0.1", 0), H); port = srv.server_port
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    here = os.path.dirname(os.path.abspath(__file__)); base = f"http://127.0.0.1:{port}"
    tmp = tempfile.mkdtemp(); os.mkdir(f"{tmp}/net")
    if mode == "already": os.mkdir(f"{tmp}/net/workvpn")
    if mode.startswith("cisco"):
        os.makedirs(f"{tmp}/net/cscotun0/statistics")
        for name in ("rx_bytes", "tx_bytes", "rx_errors", "tx_errors", "rx_dropped", "tx_dropped"):
            with open(f"{tmp}/net/cscotun0/statistics/{name}", "w") as f: f.write("5000000")
    if mode in ("badsudo", "helperfails"): open(f"{tmp}/{mode}", "w").close()
    settings = dict(GATEWAY=base + "/", LOGIN_ORIGIN="http://elsewhere" if mode == "foreign" else base, QUIET=6.0, CARDS=f"{tmp}/net", HELPER="/nowhere" if mode == "nohelper" else "/bin/true")
    env = dict(os.environ, PATH=f"{BIN}:/usr/bin:/bin", FAKE=tmp)
    if mode == "down": srv.shutdown(); srv.server_close()
    p = subprocess.Popen([sys.executable, "-c", START, SCRIPT, json.dumps(settings), *ARGS.get(mode, [])], env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    try: out = p.communicate(typed, timeout=9 if mode in ("noapprove", "closed") else 22)[0]
    except subprocess.TimeoutExpired:
        import signal; p.send_signal(signal.SIGHUP if mode == "closed" else signal.SIGINT); out = p.communicate(timeout=20)[0]
    calls = open(f"{tmp}/calls").read() if os.path.exists(f"{tmp}/calls") else ""
    shutil.rmtree(tmp)
    return p.returncode, out, seen, calls

V, ON = "-n /bin/true check\n", "-n /bin/true check\n-n /bin/true start\nkey ok\n"
# case, typed, exit code, text that must be there, times the password was sent, what sudo was asked for
CASES = [("number", "", 0, "42", 1, ON), ("test", "", 0, "after 10 minutes", 1, V + "-n /bin/true start 10\nkey ok\n"),
         ("code", "123 456\n", 0, "OK:", 1, ON), ("code", "000000\n", 1, "Wrong code", 1, V),
         ("badpw", "", 1, "password is incorrect", 1, V), ("samlerror", "", 1, "gateway refused", 1, V), ("nosession", "", 1, "Denied", 1, V),
         ("foreign", "", 1, "do not know this page", 0, V), ("unknown", "", 1, "Something new", 0, V), ("noapprove", "", 1, "Stopped", 1, V), ("closed", "", 1, "42", 1, V),
         ("down", "", 1, "cannot be reached", 0, V), ("already", "", 0, "already on", 0, ""), ("cisco", "", 1, "Cisco", 0, ""),
         ("badsudo", "", 1, "sudo failed", 0, V), ("helperfails", "", 1, "sudo failed", 1, ON), ("nohelper", "", 1, "not set up", 0, ""),
         ("off", "", 0, "is off", 0, "-n /bin/true stop\n"), ("status", "", 1, "OFF", 0, ""), ("menu", "\n x\non\noff\n", 0, "the work VPN is on.", 1, ON + "-n /bin/true stop\n"),
         ("ciscooff", "", 1, "off in its window", 0, "-n /bin/true stop\n"), ("ciscomenu", "", 0, "ON with Cisco", 0, ""),
         ("ciscostatus", "", 0, "down 5.0 MB", 0, ""), ("menubad", "", 0, "(on / off / status / speed)", 0, ""), ("wrongword", "", 2, "vpn-vedur off", 0, "")]


@pytest.fixture(scope="module")
def results():
    """All cases at the same time: each one waits for a browser."""
    with ThreadPoolExecutor(8) as ex:
        yield list(ex.map(lambda c: run(c[0], c[1]), CASES))


@pytest.mark.parametrize("n", range(len(CASES)), ids=[f"{c[0]}-{c[1].strip()}".rstrip("-") for c in CASES])
def test_case(results, n):
    _, _, want_code, want, want_pw, want_sudo = CASES[n]
    code, out, seen, calls = results[n]
    assert (code, seen["pw"], calls) == (want_code, want_pw, want_sudo), out[-1500:]
    assert want in out
    assert not any(s in out for s in ("SECRETSESSION", "TOK+", PW, "Traceback"))


def test_nothing_left_behind(results):
    assert not glob.glob(os.environ.get("XDG_RUNTIME_DIR", "/dev/shm") + "/vpn-login-*")


@pytest.fixture(scope="module")
def vpn():
    import importlib.machinery, importlib.util
    loader = importlib.machinery.SourceFileLoader("vpn_vedur", SCRIPT)
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader("vpn_vedur", loader))
    sys.dont_write_bytecode = True
    loader.exec_module(module)
    return module


def log(*lines, id="a", start=1_000_000):
    return "\n".join(json.dumps({"MESSAGE": m, "__REALTIME_TIMESTAMP": str((start + t) * 10**6), "_SYSTEMD_INVOCATION_ID": id}) for t, m in lines) + "\n"


ON_LINES = [(0, "Connected to 192.0.2.1:443"), (1, "CSTP connected. DPD 30, Keepalive 20")]


def test_log_dropouts(vpn):
    old = log(*ON_LINES, (50, "User cancelled (SIGINT/SIGTERM); exiting."), id="old", start=900_000)
    new = log(*ON_LINES, (100, "CSTP Dead Peer Detection detected dead peer!"), (101, "Failed to reconnect to host x: y"),
              (102, "sleep 10s, remaining timeout 290s"), (130, "Connected to 192.0.2.1:443"), (131, "CSTP connected. DPD 30"),
              (500, "CSTP connected. DPD 30"))  # the last one is a planned new key, not a dropout
    first, second = vpn.sessions(old + new)
    assert (first.how, first.dropouts, first.end - first.start) == ("turned off here", [], 50)
    assert [(b - a) for a, b in second.dropouts] == [31] and second.trouble is None and second.gateway == "192.0.2.1"


def test_log_fast_channel_and_end_time(vpn):
    dtls = (2, "Established DTLS connection (using GnuTLS).")
    assert vpn.sessions(log(*ON_LINES, dtls))[0].fast
    slow = vpn.sessions(log(*ON_LINES, dtls, (90, "DTLS Dead Peer Detection detected dead peer!")))[0]
    assert (slow.fast, slow.trouble) == (False, None)
    assert vpn.sessions(log(*ON_LINES, dtls, (90, "DTLS Dead Peer Detection detected dead peer!"), (95, dtls[1])))[0].fast
    assert not vpn.sessions(log(*ON_LINES, (2, "Configured as 10.0.0.1, with SSL connected and DTLS disabled")))[0].fast
    for text in ("Wed, 30 Dec 2026 00:54:51 GMT", "Wed Dec 30 00:54:51 2026"):  # openconnect 9.21 and 9.12
        assert vpn.sessions(log((0, "Session authentication will expire at " + text)))[0].expires == 1798592091
    assert vpn.sessions(log((0, "Session authentication will expire at some day")))[0].expires == 0


def test_log_still_lost_and_ended_by_work(vpn):
    assert vpn.sessions(log(*ON_LINES, (100, "sleep 10s, remaining timeout 290s")))[0].trouble == 1_000_100
    assert vpn.sessions(log(*ON_LINES, (9, "Received server disconnect: b0 'Session terminated'")))[0].how == "work ended it"
    assert vpn.sessions(log(*ON_LINES))[0].how == "the connection was lost"
    assert vpn.sessions("") == []


@pytest.mark.parametrize("work, line, want", [
    ((0, 3, 1), (0, 3, 1), "good"), ((1, 30, 5), (0, 3, 1), "fair"), ((5, 30, 5), (0, 3, 1), "POOR"), (None, None, "NO ANSWER from work"),
    ((3, 90, 40), (3, 80, 40), "POOR (your own internet connection, not the VPN)"), ((0, 90, 5), None, "fair")])
def test_verdict(vpn, work, line, want):
    assert vpn.verdict(work, line) == want


def test_units(vpn):
    assert [vpn.size(n) for n in (0, 999, 1500, 25_000, 3_000_000, 4.2e9)] == ["0 B", "999 B", "1.5 kB", "25 kB", "3.0 MB", "4.2 GB"]
    assert [vpn.span(n) for n in (5, 60, 3599, 7500)] == ["5 s", "1 min", "59 min", "2 h 5 min"]


def test_menu_keys(vpn, tmp_path):
    """Up, Alt+k, Alt+j and Tab, typed in a real terminal."""
    import pty, select, time, warnings
    warnings.simplefilter("ignore", DeprecationWarning)
    settings = json.dumps({"CARDS": str(tmp_path), "HELPER": "/nowhere"})
    pid, fd = pty.fork()
    if pid == 0:
        os.environ.update(PATH=f"{BIN}:/usr/bin:/bin", TERM="xterm")
        os.execv(sys.executable, [sys.executable, "-c", START, SCRIPT, settings, "menu"])
    seen = b""

    def wait(text, keys):
        nonlocal seen
        end = time.monotonic() + 8
        while text not in seen:
            assert select.select([fd], [], [], end - time.monotonic())[0], seen
            seen += os.read(fd, 4096)
        seen = seen.split(text, 1)[1]
        os.write(fd, keys)

    try:
        wait(b"> ", b"stat\t\r")
        wait(b"tatus \r\nWork VPN: OFF\r\n", b"")
        wait(b"> ", b"speed\r")
        wait(b"> ", b"\x1b[A\x1b[A\r")  # two up: status
        wait(b"tatus \r\nWork VPN: OFF\r\n", b"")
        wait(b"> ", b"\x1bk\x1bk\x1bj\r")  # up, up, down: status again
        wait(b"tatus \r\nWork VPN: OFF\r\n", b"")
        wait(b"> ", b"\x04")
        assert os.waitpid(pid, 0)[1] == 0
    finally:
        os.close(fd)
