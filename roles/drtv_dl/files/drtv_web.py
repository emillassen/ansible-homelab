"""drtv-web: add and remove DRTV shows in drtv-dl's lists from a browser.

Managed by Ansible (roles/drtv_dl). Each directory under DRTV_ROOT with a
drtv-series.txt is a library. Adding a link appends it to one list; removing one
comments its line out ("# removed <date>: <url>"), so nothing is lost. Words instead of
a link search DR for shows and films to add. The daily
drtv-dl run does the downloading; "Download now" starts that run early. "New library"
makes a folder under DRTV_ROOT with an empty list (or adds a list to a folder that has none).

Show titles, DR's show ID and brand, and whether DR still has a show come from DR's
API and are cached in DRTV_CACHE, refreshed in the background. A show is only listed
once: a second link to it (a season of a listed series, say) is refused by its show ID,
and a folder that already holds it in any library is pointed out before adding.
"""

import datetime
import ipaddress
import json
import os
import re
import subprocess
import tempfile
import threading
import time
import uuid
import urllib.error
import urllib.parse
import urllib.request

from flask import Flask, abort, redirect, render_template_string, request, url_for

ROOT = os.environ.get("DRTV_ROOT", "/mnt/drtv")
CACHE = os.environ.get("DRTV_CACHE", "/var/cache/drtv-web/cache.json")
FILM_LIBRARY = os.environ.get("DRTV_FILM_LIBRARY", "Film")
HOST = os.environ.get("DRTV_HOST", "drtv.hjem.sh")
UNIT = "drtv-dl.service"
LIST = "drtv-series.txt"
API = ("https://production-cdn.dr-massive.com/api/page?device=web_browser"
       "&item_detail_expand=all&lang=da&max_list_prefetch=3&path=")
SEARCH = "https://production-cdn.dr-massive.com/api/v2/search"
URL_RE = re.compile(r"^https://www\.dr\.dk/drtv/(serie|saeson|program)/[\w-]+_\d+$")
LINE_URL_RE = re.compile(r"^\s*(https://www\.dr\.dk/drtv/\S+)")
LIBRARY_RE = re.compile(r"^\w[\w .-]{0,39}$")
HOST_RE = re.compile(r"\[([0-9A-Fa-f:.]+)\](?::\d+)?|([A-Za-z0-9.-]+)(?::\d+)?")  # Host header
VIDEO_EXT = (".mp4", ".mkv", ".m4v", ".webm")
REFRESH_SECONDS = 6 * 3600

app = Flask(__name__)
write_lock = threading.RLock()  # re-entered by add(), around its duplicate check
cache_lock = threading.Lock()
refreshing = threading.Lock()  # held by the one full refresh that may run at a time
cache = {"shows": {}, "folders": {}, "refreshed": 0}


# ---- lists -----------------------------------------------------------------

def libraries():
    try:
        names = sorted(os.listdir(ROOT))
    except OSError:
        return []
    return [n for n in names if os.path.isfile(os.path.join(ROOT, n, LIST))]


def list_path(library):
    if library not in libraries():
        abort(404)
    return os.path.join(ROOT, library, LIST)


def read_urls(library):
    with open(list_path(library), encoding="utf-8") as f:
        return [m.group(1) for line in f if (m := LINE_URL_RE.match(line))]


def all_urls():
    return {url: lib for lib in libraries() for url in read_urls(lib)}


def rewrite(library, change):
    """Apply change(lines) -> lines to a list: one writer at a time (a single process), and
    a temp file renamed into place, so drtv-dl never reads half a list."""
    path = list_path(library)
    with write_lock:
        with open(path, encoding="utf-8") as f:
            lines = f.read().splitlines()
        new = change(lines)
        fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path), prefix=".drtv-series.")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write("\n".join(new) + "\n")
            os.chmod(tmp, os.stat(path).st_mode & 0o777)
            os.replace(tmp, path)
        except BaseException:
            os.unlink(tmp)
            raise


def normalise(url):
    url = url.strip()
    parts = urllib.parse.urlsplit(url)
    url = urllib.parse.urlunsplit(("https", "www.dr.dk", parts.path.rstrip("/"), "", ""))
    return url if URL_RE.match(url) else None


# ---- DR --------------------------------------------------------------------

def lookup(url):
    """Title, show ID, DR's brand and whether DR still has the show; None on a network error."""
    path = urllib.parse.urlsplit(url).path.removeprefix("/drtv")
    req = urllib.request.Request(API + urllib.parse.quote(path), headers={"User-Agent": "drtv-web"})
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            data = json.load(r)
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return GONE
        return None
    except (OSError, ValueError):
        return None
    entries = data.get("entries") or []
    item = (entries[0].get("item") if entries else None) or {}
    if not item:
        return GONE
    show = item.get("show") or item
    fields = show.get("customFields") or item.get("customFields") or {}
    return {
        "gone": False,
        "title": show.get("title") or item.get("title"),
        # A series link and each of its season links share the show's ID.
        "show_id": show.get("id") or item.get("id"),
        "brand": fields.get("PrimaryContentUniverse"),
        "audience": fields.get("TargetAudience"),
    }


def search_dr(term):
    """Shows and films matching term at DR, as dicts with url, title and details; None on
    a network error. DR's search wants a session ID; any fresh UUID does."""
    query = urllib.parse.urlencode({
        "term": term, "sessionId": str(uuid.uuid4()), "device": "web_browser", "lang": "da",
        "segments": "drtv", "group": "true", "max_results": 30})
    req = urllib.request.Request(SEARCH + "?" + query, headers={"User-Agent": "drtv-web"})
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            data = json.load(r)
    except (OSError, ValueError):
        return None
    items = (data.get("series") or {}).get("items", []) + [
        i for i in (data.get("playable") or {}).get("items", []) if i.get("type") == "program"]
    found = []
    for i in items:
        url = normalise("https://www.dr.dk/drtv" + (i.get("path") or ""))
        if not url:
            continue
        fields = i.get("customFields") or {}
        details = [str(d) for d in (fields.get("PrimaryContentUniverse"), i.get("releaseYear"),
                                    fields.get("ExtraDetails")) if d]
        found.append({"url": url, "title": i.get("title") or url, "show_id": i.get("id"),
                      "details": " · ".join(details), "film": i.get("type") == "program",
                      "about": i.get("shortDescription") or ""})
    return found


GONE = {"gone": True, "title": None, "show_id": None, "brand": None, "audience": None}


def suggest(url, brand):
    libs = libraries()
    if "/drtv/program/" in url:
        return FILM_LIBRARY if FILM_LIBRARY in libs else None
    if brand:
        return next((lib for lib in libs if lib.casefold() == brand.casefold()), None)
    return None


# ---- cache -----------------------------------------------------------------

def key(title):
    return re.sub(r"[\W_]+", "", (title or "").casefold())


def count_folders():
    """Video files per top-level folder of each library, keyed by normalised name."""
    folders = {}
    for lib in libraries():
        counts = {}
        with os.scandir(os.path.join(ROOT, lib)) as it:
            for d in it:
                if d.is_dir() and not d.name.startswith("."):
                    n = sum(1 for _, _, files in os.walk(d.path)
                            for f in files if f.lower().endswith(VIDEO_EXT))
                    counts[key(re.sub(r"\s*\(\d{4}\)$", "", d.name))] = n
        folders[lib] = counts
    return folders


def listed_as(show_id):
    """(library, url) of a listed link to this DR show, or None. Links the cache hasn't
    looked up yet can't match; every refresh fills them in."""
    if not show_id:
        return None
    with cache_lock:
        ids = {url: info.get("show_id") for url, info in cache["shows"].items()}
    return next(((lib, url) for url, lib in all_urls().items() if ids.get(url) == show_id), None)


def folders_for(title):
    """[(library, videos)] for folders named like this title, in every library."""
    with cache_lock:
        folders = dict(cache["folders"])
    return [(lib, counts[key(title)]) for lib, counts in sorted(folders.items())
            if title and key(title) in counts]


def load_cache():
    try:
        with open(CACHE, encoding="utf-8") as f:
            cache.update(json.load(f))
    except (OSError, ValueError):
        pass


def save_cache():
    os.makedirs(os.path.dirname(CACHE), exist_ok=True)
    tmp = CACHE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(cache, f)
    os.replace(tmp, CACHE)


def refresh(urls=None):
    """Look up the given URLs (or all) at DR and recount the folders."""
    targets = urls if urls is not None else list(all_urls())
    for url in targets:
        info = lookup(url)
        if info is not None:
            with cache_lock:
                cache["shows"][url] = info | {"checked": int(time.time())}
        time.sleep(0.3)
    folders = count_folders()
    with cache_lock:
        cache["folders"] = folders
        if urls is None:
            cache["refreshed"] = int(time.time())
        save_cache()


def full_refresh():
    """Refresh every show, unless a full refresh is already running: then return at
    once, so "Check now" pressed again and again starts only one."""
    if not refreshing.acquire(blocking=False):
        return
    try:
        refresh()
    finally:
        refreshing.release()


def refresher():
    while True:
        try:
            full_refresh()
        except Exception as e:  # keep the thread alive; the next round tries again
            print(f"drtv-web: refresh failed: {e}", flush=True)
        time.sleep(REFRESH_SECONDS)


# ---- the run ---------------------------------------------------------------

def run_state():
    props = subprocess.run(
        ["systemctl", "show", UNIT, "-p", "ActiveState,Result,InvocationID,ExecMainStartTimestamp"],
        capture_output=True, text=True, check=False).stdout
    state = dict(line.split("=", 1) for line in props.splitlines() if "=" in line)
    summary = []
    if state.get("InvocationID"):
        log = subprocess.run(
            ["journalctl", f"_SYSTEMD_INVOCATION_ID={state['InvocationID']}", "-o", "cat", "--no-pager"],
            capture_output=True, text=True, check=False).stdout
        keep = re.compile(r"^drtv-dl-all:|videos were already on disk|downloaded \d+ file|warning|ERROR|failed")
        summary = [line.replace(ROOT + "/", "") for line in log.splitlines() if keep.search(line)]
    return state, summary[-40:]


# ---- pages -----------------------------------------------------------------

def trusted_host(host):
    """The page's own name, or an address (direct access, verify's /healthz). A site
    elsewhere that points its own name at this guest (DNS rebinding) sends that name, so
    its requests are refused here and its POSTs can't pass as same-origin below."""
    m = HOST_RE.fullmatch(host)
    if not m:
        return False
    name = (m[1] or m[2]).lower()
    if name == HOST:
        return True
    try:
        ipaddress.ip_address(name)
        return True
    except ValueError:
        return False


@app.before_request
def same_origin():
    if not trusted_host(request.host):
        abort(400)
    # The UI has no login (Caddy keeps it to the LAN), so a POST must come from its own page.
    if request.method == "POST":
        origin = request.headers.get("Origin") or request.headers.get("Referer", "")
        if urllib.parse.urlsplit(origin).netloc != request.host:
            abort(403)


@app.after_request
def no_framing(response):
    # Another site can't frame the page and trick a click on its buttons.
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Content-Security-Policy"] = "frame-ancestors 'none'"
    return response


@app.get("/healthz")
def healthz():
    return ("ok\n", 200) if libraries() else ("no libraries under " + ROOT + "\n", 503)


@app.get("/")
def index():
    with cache_lock:
        shows, folders, refreshed = dict(cache["shows"]), dict(cache["folders"]), cache["refreshed"]
    libs = []
    for lib in libraries():
        rows = []
        for url in read_urls(lib):
            info = shows.get(url, {})
            title = info.get("title") or url.rsplit("/", 1)[-1]
            rows.append({"url": url, "title": title, "gone": info.get("gone", False),
                         "known": bool(info), "videos": folders.get(lib, {}).get(key(info.get("title")))})
        rows.sort(key=lambda r: r["title"].casefold())
        libs.append({"name": lib, "rows": rows})
    state, summary = run_state()
    return render_template_string(PAGE, libs=libs, state=state, summary=summary,
                                  refreshed=refreshed, msg=request.args.get("msg"))


@app.get("/search")
def search():
    """A DRTV link goes to the add page; anything else searches DR for it."""
    q = request.args.get("q", "").strip()
    if not q:
        return redirect(url_for("index"))
    if q.startswith(("http://", "https://", "www.")):
        return check(q)
    results = search_dr(q)
    if results is None:
        return redirect(url_for("index", msg="DR's search didn't answer; try again in a minute."))
    listed = all_urls()
    with cache_lock:
        # Only listed links: the cache keeps removed ones too.
        ids = {info.get("show_id"): url for url, info in cache["shows"].items() if url in listed}
    for r in results:
        url = r["url"] if r["url"] in listed else ids.get(r["show_id"])
        r["listed"] = listed.get(url)
    return render_template_string(RESULTS, q=q, results=results)


def check(link):
    url = normalise(link if "://" in link else "https://" + link)
    if not url:
        return redirect(url_for("index", msg="That isn't a DRTV link to a series, season or film."))
    existing = all_urls()
    if url in existing:
        return redirect(url_for("index", msg=f"Already in {existing[url]}."))
    info = lookup(url)
    if info is None:
        return redirect(url_for("index", msg="DR didn't answer; try again in a minute."))
    if info["gone"]:
        return redirect(url_for("index", msg="DR doesn't have that link (404)."))
    if dup := listed_as(info["show_id"]):
        return redirect(url_for("index", msg=f"{info['title']} is already in {dup[0]}, as {dup[1]}."))
    return render_template_string(CONFIRM, url=url, info=info, libs=libraries(),
                                  suggested=suggest(url, info["brand"]),
                                  on_disk=folders_for(info["title"]))


@app.post("/add")
def add():
    url = normalise(request.form.get("url", ""))
    library = request.form.get("library", "")
    if not url or library not in libraries():
        abort(400)
    info = lookup(url)
    if info is None:
        return redirect(url_for("index", msg="DR didn't answer; try again in a minute."))
    if info["gone"]:
        return redirect(url_for("index", msg="DR doesn't have that link (404)."))
    # One lock across the checks and the write, so two adds of a show can't both get in.
    with write_lock:
        if url in all_urls():
            return redirect(url_for("index", msg="Already listed."))
        if dup := listed_as(info["show_id"]):
            return redirect(url_for("index", msg=f"{info['title']} is already in {dup[0]}, as {dup[1]}."))
        rewrite(library, lambda lines: lines + [url])
        with cache_lock:
            cache["shows"][url] = info | {"checked": int(time.time())}
    threading.Thread(target=refresh, args=([url],), daemon=True).start()
    return redirect(url_for("index", msg=f"Added to {library}. It downloads at the next run."))


@app.post("/remove")
def remove():
    url, library = request.form.get("url", ""), request.form.get("library", "")
    today = datetime.date.today().isoformat()

    def change(lines):
        out = []
        for line in lines:
            m = LINE_URL_RE.match(line)
            out.append(f"# removed {today}: {line.strip()}" if m and m.group(1) == url else line)
        return out

    rewrite(library, change)
    return redirect(url_for("index", msg=f"Removed from {library}. Files already downloaded stay."))


@app.post("/library")
def new_library():
    name = request.form.get("name", "").strip()
    if not LIBRARY_RE.match(name) or name.endswith((".", " ")):
        return redirect(url_for("index", msg="A library name is letters, digits, spaces, dots and dashes."))
    with write_lock:
        existing = libraries()
        if name.casefold() in (lib.casefold() for lib in existing):
            return redirect(url_for("index", msg=f"There's already a library called {name}."))
        folder, path = os.path.join(ROOT, name), os.path.join(ROOT, name, LIST)
        # New folders and lists get the owner and mode of an existing library, so the share's
        # permissions (and Jellyfin's read access) match the others.
        ref = os.path.join(ROOT, existing[0]) if existing else None
        os.makedirs(folder, exist_ok=True)
        with open(path, "x", encoding="utf-8") as f:
            f.write(f"# {name}: one DRTV link per line, managed from drtv-web.\n")
        if ref:
            for new, old in ((folder, ref), (path, os.path.join(ref, LIST))):
                st = os.stat(old)
                os.chown(new, st.st_uid, st.st_gid)
                os.chmod(new, st.st_mode & 0o7777)
    return redirect(url_for("index", msg=f"Made the library {name}. Add links to it from Check."))


@app.post("/run")
def run():
    subprocess.run(["systemctl", "start", "--no-block", UNIT], check=False)
    return redirect(url_for("index", msg="Download started."))


@app.post("/refresh")
def refresh_now():
    threading.Thread(target=full_refresh, daemon=True).start()
    return redirect(url_for("index", msg="Checking every show at DR; reload in a minute."))


STYLE = """
<meta name="viewport" content="width=device-width, initial-scale=1">
<style>
:root { --bg:#fafaf9; --fg:#1c1917; --muted:#78716c; --line:#e7e5e4; --card:#fff; --accent:#2563eb; --bad:#b91c1c; --ok:#15803d; }
@media (prefers-color-scheme: dark) { :root { --bg:#1c1917; --fg:#f5f5f4; --muted:#a8a29e; --line:#44403c; --card:#292524; --accent:#60a5fa; --bad:#f87171; --ok:#4ade80; } }
body { margin:0 auto; max-width:56rem; padding:1rem; background:var(--bg); color:var(--fg); font:15px/1.45 system-ui, sans-serif; }
h1 { font-size:1.3rem; } h2 { font-size:1.05rem; margin:1.5rem 0 .4rem; }
section, form.card { background:var(--card); border:1px solid var(--line); border-radius:8px; padding:.8rem 1rem; margin:.8rem 0; }
table { width:100%; border-collapse:collapse; } td { padding:.3rem .2rem; border-top:1px solid var(--line); vertical-align:middle; }
tr:first-child td { border-top:0; } td.n { text-align:right; color:var(--muted); white-space:nowrap; } td.b { width:1%; }
a { color:var(--accent); } .muted { color:var(--muted); } .bad { color:var(--bad); } .ok { color:var(--ok); }
input[type=search] { flex:1; min-width:12rem; box-sizing:border-box; padding:.5rem; font:inherit; background:var(--bg); color:var(--fg); border:1px solid var(--line); border-radius:6px; }
button, select { font:inherit; padding:.35rem .7rem; border-radius:6px; border:1px solid var(--line); background:var(--bg); color:var(--fg); cursor:pointer; }
button.primary { background:var(--accent); color:#fff; border-color:var(--accent); }
.row { display:flex; gap:.5rem; flex-wrap:wrap; align-items:center; } .msg { padding:.5rem .8rem; border-left:3px solid var(--accent); background:var(--card); }
pre { white-space:pre-wrap; font-size:.85rem; margin:.4rem 0 0; }
</style>
"""

PAGE = "<!doctype html><title>DRTV downloads</title>" + STYLE + """
<h1>DRTV downloads</h1>
{% if msg %}<p class="msg">{{ msg }}</p>{% endif %}
<form class="card" method="get" action="/search">
  <label for="q">Add a show or film: search DR or paste its DRTV link</label>
  <div class="row" style="margin-top:.4rem"><input id="q" name="q" type="search" required
    placeholder="Bamses Julerejse, or https://www.dr.dk/drtv/serie/..."><button class="primary">Find</button></div>
</form>
<section>
  <div class="row" style="justify-content:space-between">
    <div>Last run:
      {% if state.get('ActiveState') == 'activating' %}<b>running now</b>
      {% elif state.get('ExecMainStartTimestamp') %}{{ state['ExecMainStartTimestamp'] }},
        <b class="{{ 'ok' if state.get('Result') == 'success' else 'bad' }}">{{ state.get('Result') }}</b>
      {% else %}none yet{% endif %}
      <span class="muted">· daily at 10:00</span></div>
    <form method="post" action="/run"><button {{ 'disabled' if state.get('ActiveState') == 'activating' }}>Download now</button></form>
  </div>
  {% if summary %}<details><summary class="muted">Run log</summary><pre>{{ summary | join('\n') }}</pre></details>{% endif %}
</section>
{% for lib in libs %}
<h2>{{ lib.name }} <span class="muted">({{ lib.rows | length }})</span></h2>
<section><table>
{% for r in lib.rows %}<tr>
  <td><a href="{{ r.url }}" target="_blank" rel="noopener">{{ r.title }}</a>
    {% if r.gone %} <span class="bad">· gone from DR</span>{% elif not r.known %} <span class="muted">· not checked yet</span>{% endif %}</td>
  <td class="n">{% if r.videos is not none %}{{ r.videos }} on disk{% endif %}</td>
  <td class="b"><form method="post" action="/remove" onsubmit='return confirm({{ ("Remove " ~ r.title ~ " from " ~ lib.name ~ "? Downloaded files stay.") | tojson }})'>
    <input type="hidden" name="url" value="{{ r.url }}"><input type="hidden" name="library" value="{{ lib.name }}">
    <button>Remove</button></form></td>
</tr>{% endfor %}
</table></section>
{% endfor %}
<form method="post" action="/library" class="row muted" style="margin-top:1rem">
  <label for="name">New library</label><input id="name" name="name" required maxlength="40"
    pattern="\\w[\\w .\\-]*" style="padding:.35rem;font:inherit;background:var(--bg);color:var(--fg);border:1px solid var(--line);border-radius:6px">
  <button>Make</button></form>
<form method="post" action="/refresh" class="row muted" style="margin-top:.5rem">
  DR checked {{ refreshed | default(0) | int | timestamp }}. <button>Check now</button></form>
"""

CONFIRM = "<!doctype html><title>Add to DRTV downloads</title>" + STYLE + """
<h1>Add {{ info.title }}</h1>
<form class="card" method="post" action="/add">
  <p><a href="{{ url }}" target="_blank" rel="noopener">{{ url }}</a><br>
  <span class="muted">DR brand: {{ info.brand or 'none' }} · audience: {{ info.audience or 'not given' }}</span></p>
  <div class="row"><label for="library">Library</label>
  <select id="library" name="library" required>
    {% if not suggested %}<option value="" selected disabled>Choose…</option>{% endif %}
    {% for lib in libs %}<option {{ 'selected' if lib == suggested }}>{{ lib }}</option>{% endfor %}
  </select>
  <input type="hidden" name="url" value="{{ url }}">
  <button class="primary">Add</button> <a href="/">Cancel</a></div>
  {% for lib, n in on_disk %}<p class="bad">A folder for {{ info.title }} is already in {{ lib }}
    ({{ n }} videos), not from a listed link. Adding it downloads into the library picked here.</p>{% endfor %}
  {% if suggested %}<p class="muted">Suggested from DR's brand{{ ' (films go to ' ~ suggested ~ ')' if '/program/' in url }}.</p>{% endif %}
</form>
"""


RESULTS = "<!doctype html><title>Search DR</title>" + STYLE + """
<h1>DR: {{ q }}</h1>
<form class="card" method="get" action="/search"><div class="row">
  <input name="q" type="search" required value="{{ q }}"><button class="primary">Find</button>
  <a href="/">Back</a></div></form>
{% if results %}<section><table>
{% for r in results %}<tr>
  <td><a href="{{ r.url }}" target="_blank" rel="noopener">{{ r.title }}</a>
    <span class="muted">· {{ 'film · ' if r.film }}{{ r.details }}</span>
    {% if r.about %}<br><span class="muted">{{ r.about | truncate(160) }}</span>{% endif %}</td>
  <td class="b">{% if r.listed %}<span class="muted" style="white-space:nowrap">in {{ r.listed }}</span>
    {% else %}<a href="{{ url_for('search', q=r.url) }}">Add…</a>{% endif %}</td>
</tr>{% endfor %}
</table></section>
{% else %}<p>DR has no show or film matching that. Episodes aren't listed: search for the show.</p>{% endif %}
"""


@app.template_filter("timestamp")
def timestamp(ts):
    if not ts:
        return "not yet"
    return datetime.datetime.fromtimestamp(ts).strftime("%Y-%m-%d %H:%M")


load_cache()
threading.Thread(target=refresher, daemon=True).start()
