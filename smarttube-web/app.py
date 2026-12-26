"""SmartTube Web: an ad-free, SmartTube-style YouTube client for iPhone.

Run it on a computer at home (YouTube blocks this kind of player on cloud servers)
and open it on your iPhone. See README.md.

- Sign in with your Google account (official Google OAuth). You stay signed in:
  the refresh token lives in a signed, HttpOnly cookie on your own phone.
- Home: newest uploads from your YouTube subscriptions.
- Search: any YouTube video (via yt-dlp, so it costs no API quota).
- Playback: ad-free. yt-dlp finds the video stream and this server relays it to
  the phone, which plays it in its own video player.

Settings (in a .env file next to this one, or environment variables):
  GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET  from Google Cloud (OAuth client, type "Web application")
  PUBLIC_URL                              the https address you open on the phone
  SECRET_KEY                              optional; made for you and kept in secret.key
"""
import hashlib
import hmac
import json
import os
import re
import secrets
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

from flask import Flask, Response, abort, jsonify, redirect, request, send_from_directory, session
import yt_dlp

HERE = os.path.dirname(os.path.abspath(__file__))


def load_env_file():
    path = os.path.join(HERE, ".env")
    if not os.path.exists(path):
        return
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                key, value = line.split("=", 1)
                os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def secret_key():
    if os.environ.get("SECRET_KEY"):
        return os.environ["SECRET_KEY"]
    for folder in (os.environ.get("DATA_DIR") or HERE, "/tmp"):  # kept so you stay signed in across restarts
        path = os.path.join(folder, "smarttube-secret.key" if folder == "/tmp" else "secret.key")
        try:
            if not os.path.exists(path):
                with open(path, "w") as f:
                    f.write(secrets.token_hex(32))
            with open(path) as f:
                return f.read().strip()
        except OSError:
            continue
    return secrets.token_hex(32)


load_env_file()
app = Flask(__name__, static_folder="static", static_url_path="")
app.secret_key = secret_key()
app.config.update(
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=os.environ.get("PUBLIC_URL", "").startswith("https://"),
    PERMANENT_SESSION_LIFETIME=timedelta(days=400),
)

CLIENT_ID = os.environ.get("GOOGLE_CLIENT_ID", "")
CLIENT_SECRET = os.environ.get("GOOGLE_CLIENT_SECRET", "")
SCOPES = "openid email profile https://www.googleapis.com/auth/youtube.readonly"
ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")

_cache = {}
_cache_lock = threading.Lock()


def cached(key, seconds, fn):
    now = time.time()
    with _cache_lock:
        hit = _cache.get(key)
        if hit and now - hit[0] < seconds:
            return hit[1]
    value = fn()
    with _cache_lock:
        if len(_cache) > 300:
            _cache.clear()
        _cache[key] = (now, value)
    return value


def http_json(url, data=None, token=None):
    headers = {"Accept": "application/json"}
    if token:
        headers["Authorization"] = "Bearer " + token
    body = urllib.parse.urlencode(data).encode() if data is not None else None
    req = urllib.request.Request(url, data=body, headers=headers)
    with urllib.request.urlopen(req, timeout=15) as r:
        return json.loads(r.read().decode())


# ---------- Google login ----------

def redirect_uri():
    base = os.environ.get("PUBLIC_URL") or request.host_url.rstrip("/")
    if base.startswith("http://") and "localhost" not in base and "127.0.0.1" not in base:
        base = "https://" + base[len("http://"):]
    return base.rstrip("/") + "/auth/callback"


@app.get("/auth/login")
def login():
    if not CLIENT_ID or not CLIENT_SECRET:
        return "Google sign-in is not set up yet: GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET are missing.", 500
    state = secrets.token_urlsafe(24)
    session["oauth_state"] = state
    params = {
        "client_id": CLIENT_ID,
        "redirect_uri": redirect_uri(),
        "response_type": "code",
        "scope": SCOPES,
        "access_type": "offline",
        "prompt": "consent",
        "include_granted_scopes": "true",
        "state": state,
    }
    return redirect("https://accounts.google.com/o/oauth2/v2/auth?" + urllib.parse.urlencode(params))


@app.get("/auth/callback")
def callback():
    if request.args.get("error") or request.args.get("state") != session.pop("oauth_state", None):
        return redirect("/?login=failed")
    try:
        tok = http_json("https://oauth2.googleapis.com/token", {
            "code": request.args.get("code", ""),
            "client_id": CLIENT_ID,
            "client_secret": CLIENT_SECRET,
            "redirect_uri": redirect_uri(),
            "grant_type": "authorization_code",
        })
        me = http_json("https://openidconnect.googleapis.com/v1/userinfo", token=tok["access_token"])
    except Exception:
        return redirect("/?login=failed")
    session.clear()
    session.permanent = True
    session.update({
        "refresh": tok.get("refresh_token", ""),
        "access": tok["access_token"],
        "expires": time.time() + int(tok.get("expires_in", 3600)) - 60,
        "sub": me.get("sub", ""),
        "name": me.get("name") or me.get("email", ""),
        "picture": me.get("picture", ""),
    })
    return redirect("/")


@app.post("/auth/logout")
def logout():
    token = session.get("refresh") or session.get("access")
    session.clear()
    if token:
        try:
            http_json("https://oauth2.googleapis.com/revoke", {"token": token})
        except Exception:
            pass
    return jsonify({"ok": True})


def access_token():
    """A valid access token for the signed-in user, refreshing it when needed."""
    if not session.get("sub"):
        return None
    if session.get("access") and time.time() < session.get("expires", 0):
        return session["access"]
    if not session.get("refresh"):
        return None
    try:
        tok = http_json("https://oauth2.googleapis.com/token", {
            "client_id": CLIENT_ID,
            "client_secret": CLIENT_SECRET,
            "refresh_token": session["refresh"],
            "grant_type": "refresh_token",
        })
    except urllib.error.HTTPError as exc:
        if exc.code in (400, 401):  # revoked or expired: sign out
            session.clear()
        return None
    session["access"] = tok["access_token"]
    session["expires"] = time.time() + int(tok.get("expires_in", 3600)) - 60
    return session["access"]


@app.get("/api/me")
def me():
    if not session.get("sub"):
        return jsonify({"signedIn": False, "configured": bool(CLIENT_ID and CLIENT_SECRET)})
    return jsonify({"signedIn": True, "name": session.get("name"), "picture": session.get("picture")})


# ---------- Home: subscriptions feed ----------

def subscriptions(token):
    subs, page = [], ""
    for _ in range(20):  # up to 1000 channels
        url = ("https://www.googleapis.com/youtube/v3/subscriptions?part=snippet&mine=true"
               "&maxResults=50&order=alphabetical" + (f"&pageToken={page}" if page else ""))
        data = http_json(url, token=token)
        for it in data.get("items", []):
            sn = it["snippet"]
            subs.append({"id": sn["resourceId"]["channelId"], "name": sn["title"]})
        page = data.get("nextPageToken")
        if not page:
            break
    return subs


ATOM = {"a": "http://www.w3.org/2005/Atom", "yt": "http://www.youtube.com/xml/schemas/2015",
        "media": "http://search.yahoo.com/mrss/"}


def channel_latest(ch, token):
    """Latest uploads of one channel: free RSS feed first, YouTube API as a fallback."""
    try:
        url = "https://www.youtube.com/feeds/videos.xml?channel_id=" + ch["id"]
        with urllib.request.urlopen(url, timeout=8) as r:
            root = ET.fromstring(r.read())
        out = []
        for e in root.findall("a:entry", ATOM)[:6]:
            vid = e.findtext("yt:videoId", "", ATOM)
            link = (e.find("a:link", ATOM).get("href") or "") if e.find("a:link", ATOM) is not None else ""
            stats = e.find("media:group/media:community/media:statistics", ATOM)
            out.append({
                "id": vid, "title": e.findtext("a:title", "", ATOM), "channel": ch["name"],
                "published": e.findtext("a:published", "", ATOM),
                "views": int(stats.get("views")) if stats is not None and stats.get("views") else None,
                "short": "/shorts/" in link,
            })
        return out
    except Exception:
        pass
    if not token:
        return []
    try:
        uploads = "UU" + ch["id"][2:]
        data = http_json("https://www.googleapis.com/youtube/v3/playlistItems?part=snippet,contentDetails"
                         f"&maxResults=6&playlistId={uploads}", token=token)
        return [{
            "id": it["contentDetails"]["videoId"], "title": it["snippet"]["title"], "channel": ch["name"],
            "published": it["contentDetails"].get("videoPublishedAt") or it["snippet"]["publishedAt"],
            "views": None, "short": False,
        } for it in data.get("items", [])]
    except Exception:
        return []


@app.get("/api/home")
def home():
    token = access_token()
    if not token:
        return jsonify({"signedIn": False, "items": []})
    fresh = request.args.get("refresh") == "1"
    key = ("home", session["sub"])
    if fresh:
        with _cache_lock:
            _cache.pop(key, None)

    def build():
        subs = subscriptions(token)
        with ThreadPoolExecutor(max_workers=16) as pool:
            lists = list(pool.map(lambda c: channel_latest(c, token), subs))
        videos = [v for vs in lists for v in vs if v["id"] and ID_RE.match(v["id"])]
        videos.sort(key=lambda v: v["published"], reverse=True)
        return {"channels": len(subs), "items": videos[:120]}

    try:
        data = cached(key, 10 * 60, build)
    except urllib.error.HTTPError as exc:
        return jsonify({"signedIn": True, "error": f"YouTube said {exc.code}. Try again later.", "items": []}), 502
    return jsonify({"signedIn": True, **data})


@app.post("/api/feed")
def feed():
    """Newest videos from channels followed in the app (saved on the phone). No login needed."""
    chans = [c for c in (request.get_json(silent=True) or {}).get("channels", [])[:200]
             if isinstance(c, dict) and ID_RE.match(str(c.get("id", "")))]

    def one(c):
        ch = {"id": c["id"], "name": str(c.get("name", ""))[:100]}
        return cached(("rss", ch["id"]), 10 * 60, lambda: channel_latest(ch, None))

    with ThreadPoolExecutor(max_workers=16) as pool:
        lists = list(pool.map(one, chans))
    videos = [v for vs in lists for v in vs if v["id"] and ID_RE.match(v["id"])]
    videos.sort(key=lambda v: v["published"], reverse=True)
    return jsonify({"items": videos[:120]})


# ---------- Ad-free playback ----------
# yt-dlp finds the stream. Stream addresses only work from the computer that asked
# for them, so the playlist is rewritten to send every request back through /relay.

RELAY_HOSTS = (".googlevideo.com", ".youtube.com", ".ytimg.com", ".googleusercontent.com")
SIGN_KEY = hashlib.sha256(("relay:" + app.secret_key).encode()).digest()
UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 "
      "(KHTML, like Gecko) Version/17.5 Safari/605.1.15")


def sign(url):
    return hmac.new(SIGN_KEY, url.encode(), hashlib.sha256).hexdigest()[:32]


def prefix():
    """Home Assistant serves add-on panels under /api/hassio_ingress/<token>/ and says so in this header."""
    return request.headers.get("X-Ingress-Path", "").rstrip("/")


def relay_url(url):
    return prefix() + "/relay?" + urllib.parse.urlencode({"u": url, "s": sign(url)})


COOKIES = os.path.join(os.environ.get("DATA_DIR") or HERE, "cookies.txt")
PERMANENT = ("private video", "video unavailable", "has been removed", "terminated", "members-only",
             "join this channel", "copyright", "not available in your country", "live event will begin",
             "premieres in")
CLIENT_ORDER = [["web_safari", "default"], ["tv_simply"], ["android_vr"], ["mweb"]]


def stream_info(vid):
    def find():
        info, last, bot_error = None, None, None
        for clients in CLIENT_ORDER:  # YouTube often blocks one client type but not another
            opts = {"quiet": True, "no_warnings": True, "skip_download": True, "noplaylist": True,
                    "extractor_args": {"youtube": {"player_client": clients}}}
            if os.path.exists(COOKIES):
                opts["cookiefile"] = COOKIES
            try:
                with yt_dlp.YoutubeDL(opts) as ydl:
                    info = ydl.extract_info("https://www.youtube.com/watch?v=" + vid, download=False)
                if info.get("formats"):
                    break
            except Exception as exc:
                last, info = exc, None
                if "bot" in str(exc):
                    bot_error = exc
                text = str(exc).lower()
                if any(w in text for w in PERMANENT):
                    raise  # another client won't help with these
        if not info:
            raise (bot_error or last or RuntimeError("No playable stream found for this video."))
        formats = info.get("formats") or []
        hls = [f for f in formats if (f.get("protocol") or "").startswith("m3u8") and f.get("manifest_url")]
        muxed = [f for f in formats if f.get("protocol") == "https" and f.get("ext") == "mp4"
                 and f.get("vcodec") not in (None, "none") and f.get("acodec") not in (None, "none")]
        if hls:  # one playlist with every quality; the phone switches as the connection allows
            kind, url = "hls", hls[-1]["manifest_url"]
        elif muxed:
            kind, url = "mp4", max(muxed, key=lambda f: f.get("height") or 0)["url"]
        else:
            raise RuntimeError("No playable stream found for this video.")
        return {"kind": kind, "url": url, "title": info.get("title") or "",
                "channel": info.get("channel") or info.get("uploader") or "",
                "channelId": info.get("channel_id") or ""}
    return cached(("v", vid), 60 * 60, find)


MAX_HEIGHT = int(os.environ.get("MAX_HEIGHT", 1080))


def rewrite_playlist(text, base):
    def absolute(u):
        return urllib.parse.urljoin(base, u)

    out, skip_next = [], False
    for line in text.splitlines():
        if skip_next and line.strip() and not line.startswith("#"):
            skip_next = False  # the address of a variant we dropped
            continue
        res = re.search(r"RESOLUTION=\d+x(\d+)", line) if line.startswith("#EXT-X-STREAM-INF") else None
        if res and int(res.group(1)) > MAX_HEIGHT:
            skip_next = True  # above 1080p: wastes data on a phone
            continue
        if line.startswith("#"):
            line = re.sub(r'URI="([^"]+)"', lambda m: f'URI="{relay_url(absolute(m.group(1)))}"', line)
        elif line.strip():
            line = relay_url(absolute(line.strip()))
        out.append(line)
    return "\n".join(out) + "\n"


@app.get("/api/play")
def api_play():
    vid = request.args.get("id", "")
    if not ID_RE.match(vid):
        return jsonify({"error": "Bad video id"}), 400
    if request.args.get("fresh"):
        with _cache_lock:
            _cache.pop(("v", vid), None)
    try:
        info = stream_info(vid)
    except Exception as exc:
        msg = str(exc)
        if "confirm you" in msg and "bot" in msg:
            msg = ("YouTube asked this computer to prove it is not a bot. Wait a while and try again, "
                   "or see README.md (cookies.txt).")
        return jsonify({"error": re.sub(r"^ERROR: (\[[^]]+\] )*", "", msg)[:300]}), 502
    src = f"{prefix()}/stream/{vid}.m3u8" if info["kind"] == "hls" else relay_url(info["url"])
    return jsonify({"kind": info["kind"], "src": src, "title": info["title"],
                    "channel": info["channel"], "channelId": info["channelId"]})


@app.get("/stream/<vid>.m3u8")
def stream_master(vid):
    if not ID_RE.match(vid):
        abort(404)
    try:
        info = stream_info(vid)
    except Exception:
        abort(502)
    return relay(info["url"])


@app.get("/relay")
def relay_get():
    url, sig = request.args.get("u", ""), request.args.get("s", "")
    if not hmac.compare_digest(sign(url), sig):
        abort(403)
    return relay(url)


def relay(url):
    host = urllib.parse.urlsplit(url).hostname or ""
    if not url.startswith("https://") or not host.endswith(RELAY_HOSTS):
        abort(403)
    headers = {"User-Agent": UA}
    if request.headers.get("Range"):
        headers["Range"] = request.headers["Range"]
    try:
        upstream = urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=20)
    except urllib.error.HTTPError as exc:
        abort(exc.code if exc.code in (403, 404, 410, 416) else 502)
    except Exception:
        abort(502)
    ctype = upstream.headers.get("Content-Type", "")
    first = upstream.read(256 * 1024)
    if first.lstrip()[:7] == b"#EXTM3U":  # a playlist: point every address inside it back at us
        text = (first + upstream.read()).decode("utf-8", "replace")
        upstream.close()
        return Response(rewrite_playlist(text, upstream.geturl()),
                        mimetype="application/vnd.apple.mpegurl", headers={"Cache-Control": "no-store"})

    def body():  # video data: pass the bytes through untouched
        try:
            chunk = first
            while chunk:
                yield chunk
                chunk = upstream.read(256 * 1024)
        finally:
            upstream.close()

    out = {k: upstream.headers[k] for k in ("Content-Length", "Content-Range", "Accept-Ranges")
           if upstream.headers.get(k)}
    out["Cache-Control"] = "private, max-age=3600"
    return Response(body(), status=upstream.status, mimetype=ctype or "application/octet-stream", headers=out)


# ---------- Search ----------

def search(query, limit=30):
    opts = {"quiet": True, "no_warnings": True, "skip_download": True,
            "extract_flat": True, "playlistend": limit}
    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(f"ytsearch{limit}:{query}", download=False) or {}
    out = []
    for e in info.get("entries") or []:
        vid = (e or {}).get("id")
        if not vid or not ID_RE.match(vid) or e.get("ie_key") not in (None, "Youtube"):
            continue
        out.append({
            "id": vid, "title": e.get("title") or "",
            "channel": e.get("channel") or e.get("uploader") or "",
            "channelId": e.get("channel_id") or "",
            "duration": e.get("duration"), "views": e.get("view_count"),
            "live": e.get("live_status") == "is_live",
            "short": "/shorts/" in (e.get("url") or ""),
        })
    return out


@app.get("/api/search")
def api_search():
    q = request.args.get("q", "").strip()[:200]
    if not q:
        return jsonify({"items": []})
    try:
        return jsonify({"items": cached(("s", q), 15 * 60, lambda: search(q))})
    except Exception as exc:
        return jsonify({"error": f"Search failed: {exc}", "items": []}), 502


@app.get("/api/suggest")
def suggest():
    q = request.args.get("q", "").strip()[:100]
    if not q:
        return jsonify([])
    url = "https://suggestqueries.google.com/complete/search?client=firefox&ds=yt&q=" + urllib.parse.quote(q)
    try:
        with urllib.request.urlopen(url, timeout=5) as r:
            return jsonify(json.loads(r.read().decode("utf-8", "replace"))[1][:8])
    except Exception:
        return jsonify([])


@app.get("/")
def index():
    return send_from_directory(app.static_folder, "index.html")


@app.after_request
def no_store(resp):
    if request.path.startswith(("/api/", "/auth/")):
        resp.headers["Cache-Control"] = "private, no-store"
    return resp


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8000))
    print(f"SmartTube Web is running on port {port}. Open {os.environ.get('PUBLIC_URL') or f'http://localhost:{port}'}")
    app.run(host="0.0.0.0", port=port, threaded=True)
