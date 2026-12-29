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
ARGS = {"test": ["test"], "off": ["off"], "status": ["status"], "toggle": ["toggle"], "toggleoff": ["toggle"], "togglebad": ["toggle"], "wrongword": ["of"]}
PW = 'made-up "pw" <&é'
BIN = tempfile.mkdtemp()
atexit.register(shutil.rmtree, BIN, True)
FAKES = {"pass": r"""#!/bin/sh
printf 'made-up "pw" <&é\nemail: a@b.is\n'
""", "sudo": r"""#!/bin/sh
# Pretend: writes down what it was asked, runs nothing.
echo "$*" >>"$FAKE/calls"
case "$*" in
-v) [ ! -e "$FAKE/badsudo" ] ;;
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
                n = "" if mode == "noapprove" else "<script>setTimeout(()=>location='/stay',1500)</script>"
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
    if mode in ("already", "toggleoff"): os.mkdir(f"{tmp}/net/workvpn")
    if mode == "cisco": os.mkdir(f"{tmp}/net/cscotun0")
    if mode in ("badsudo", "helperfails", "togglebad"): open(f"{tmp}/{'badsudo' if mode == 'togglebad' else mode}", "w").close()
    settings = dict(GATEWAY=base + "/", LOGIN_ORIGIN="http://elsewhere" if mode == "foreign" else base, QUIET=6.0, CARDS=f"{tmp}/net", HELPER="/nowhere" if mode == "nohelper" else "/bin/true")
    env = dict(os.environ, PATH=f"{BIN}:/usr/bin:/bin", FAKE=tmp)
    if mode == "down": srv.shutdown(); srv.server_close()
    p = subprocess.Popen([sys.executable, "-c", START, SCRIPT, json.dumps(settings), *ARGS.get(mode, [])], env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    try: out = p.communicate(typed, timeout=12 if mode == "noapprove" else 22)[0]
    except subprocess.TimeoutExpired:
        import signal; p.send_signal(signal.SIGINT); out = p.communicate(timeout=20)[0]
    calls = open(f"{tmp}/calls").read() if os.path.exists(f"{tmp}/calls") else ""
    shutil.rmtree(tmp)
    return p.returncode, out, seen, calls

V, ON = "-v\n", "-v\n/bin/true start\nkey ok\n"
# case, typed, exit code, text that must be there, times the password was sent, what sudo was asked for
CASES = [("number", "", 0, "42", 1, ON), ("test", "", 0, "after 10 minutes", 1, "-v\n/bin/true start 10\nkey ok\n"),
         ("code", "123 456\n", 0, "OK:", 1, ON), ("code", "000000\n", 1, "Wrong code", 1, V),
         ("badpw", "", 1, "password is incorrect", 1, V), ("samlerror", "", 1, "gateway refused", 1, V), ("nosession", "", 1, "Denied", 1, V),
         ("foreign", "", 1, "do not know this page", 0, V), ("unknown", "", 1, "Something new", 0, V), ("noapprove", "", 1, "Stopped", 1, V),
         ("down", "", 1, "cannot be reached", 0, V), ("already", "", 0, "already on", 0, ""), ("cisco", "", 1, "Cisco", 0, ""),
         ("badsudo", "", 1, "sudo failed", 0, V), ("helperfails", "", 1, "sudo failed", 1, ON), ("nohelper", "", 1, "not set up", 0, ""),
         ("off", "", 0, "is off", 0, "/bin/true stop\n"), ("status", "", 1, "is off", 0, ""), ("toggle", "", 0, "is on", 1, ON), ("toggleoff", "", 0, "is off", 0, "/bin/true stop\n"),
         ("togglebad", "", 1, "sudo failed", 0, V), ("wrongword", "", 2, "vpn-vedur off", 0, "")]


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
