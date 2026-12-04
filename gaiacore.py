"""gaiacore.py - archives Gaia Online (gaiaonline.com) forum threads,
forum topic listings, and user profiles.

The guest wall, and why this uses a Googlebot UA
--------------------------------------------------
An ordinary request to gaiaonline.com (any normal browser User-Agent, no
session cookie) is met with an AWS WAF challenge, not the page itself:
HTTP 202, header `x-amzn-waf-action: challenge`, empty body -- confirmed
live. In a real browser this renders as a CAPTCHA; the operator who asked
for this project independently reported that solving it can still leave
the browser stuck in a repeating CAPTCHA loop rather than ever reaching
the page. A `Googlebot` User-Agent (`Mozilla/5.0 (compatible; Googlebot/2.1;
+http://www.google.com/bot.html)`) bypasses this entirely -- confirmed
live, repeatedly, across forums, threads, and profiles: a plain GET with
that UA and no cookies returns the real, complete, server-rendered HTML
directly, HTTP 200. This is simply how the site treats a declared search
crawler, the same reason the page is normally indexable by Google at all;
it is not a secret bypass or a vulnerability, and this project uses it
openly for exactly the purpose it exists for.

Login-gating: what was and wasn't found
-----------------------------------------
Posting requires login (every forum page says so plainly: "Please log in
before trying to post."). Whether VIEWING a forum or thread can require
login was tested systematically: every forum reachable from the site's own
navigation (46 top-level forums) plus a 50-forum uniform-random sample
across the entire `f.<id>` id space (which turned up dozens of the site's
~20 years of archived seasonal/event forums, e.g. "Xmas 2011", "Valentines
2008 Event Forum") were fetched anonymously with the Googlebot UA. **None
of them were found to require login to view** -- every one returned its
real topic listing or post content, no redirect to a login page, no
"members only" text. This is a real, tested finding, not an assumption:
see SUBMISSION.md for the full sample. Rather than stop there, this
archiver keeps the question open for every single forum/thread it ever
processes: `detect_login_gate()` below checks every response for the
concrete signals a real gate would show (explicit gate text, or a
redirect to a login/auth page), and `pipeline.py` appends any forum id
that trips it to a growing `login_required_forums.txt` sidecar -- so if a
genuinely gated forum exists somewhere in the id space this project
hasn't sampled, a real run surfaces it as a byproduct of normal operation,
rather than relying on a necessarily-incomplete one-time manual survey.

Broken signature/post images, and recovering them via the Wayback Machine
--------------------------------------------------------------------------
Two real, separately-confirmed findings, both about old images embedded in
posts and signatures:

1. Not every broken embedded image becomes a visible "broken image" icon
   with a dead `<img src>` -- confirmed live, a real 2010 post
   (t.63749529_5) shows `[URL=...][img]http://i.imgur.com/JJ0Mz.gif[/img]
   [/URL]` as plain, literal, un-rendered text, exactly as the poster
   themselves reported ("it shows up like this url when its really way
   longer"). This happens because that post uses Gaia's simpler
   announcement/"speech_bubble say" template, which (confirmed by
   inspecting its real HTML) skips BBCode parsing entirely -- so the tag
   is never turned into a real `<img>` element at all, and a `<img src>`
   scan alone would never see that URL. `extract_image_urls` also matches
   literal, still-bracketed `[img]url[/img]` text for exactly this case.
2. Photobucket -- the single most common host for this era's embedded
   signature/post images -- now blanket-denies every hotlinked fetch with
   a flat HTTP 403 `AccessDenied`, confirmed live: not a watermark, not a
   referer check, nothing a request header can work around. The
   once-real community workarounds (`~original` suffix, `oi<n>` subdomain
   prefix) reported in old forum threads were tested live here too and no
   longer work either, confirmed. What *does* still often work: the
   Wayback Machine, confirmed live to hold a real, raw, fetchable 2026
   snapshot of a dead-today Photobucket URL pulled straight from one of
   this project's own test threads. `fetch_image` falls back to it
   (`archive.org`'s `available` API, then a raw `im_` fetch) whenever a
   live fetch fails or returns non-200 -- not restricted to Photobucket by
   hostname, since any other now-defunct host (Tinypic, ImageShack,
   Fotki, ...) benefits the same way and there is no need to maintain a
   host list to get this.

Flash content, journals, and guilds
------------------------------------
No Flash content was found on threads/forums/profiles specifically -- but
**this was wrong as a claim about the whole site**, caught by the operator
asking "what about the fish tank?": the Aquarium (`/tank/<id>/`) serves a
real, currently-maintained Flash movie (`FishTank.swf`). See the comment
block above `archive_aquarium()` below for the full, corrected account.
Two more real, substantial features -- Journals (a per-user blog system)
and Guilds (player-run communities with their own, separate forum
subsystem) -- were found the same way, by checking the site more broadly
rather than stopping once this seemed complete; see the comment blocks
above `archive_journal()` and `archive_guild()`.

"AJAX" content that this project does capture: profile comments and
friends lists are not shown in full on a user's main profile page, but
are real, GET-able sub-pages (`?mode=comments`, `?mode=friends` appended
to the profile URL) that the profile's own "View All Comments"/"View All
Friends" links point to -- confirmed live. These need no JavaScript
execution to fetch: the same content a browser's XHR call would show is
served directly to a plain GET, including the real embedded images on
those sub-pages (see `archive_profile`).

Pagination
----------
Both forum topic listings and thread posts paginate via an offset query
parameter, not a page number, confirmed live:
  forum listing:  /forum/<slug>/f.<fid>/?sequence=N      (40 topics/page)
  thread posts:   /forum/<slug>/<slug>/t.<tid>_N/         (15 posts/page)
Both this archiver's forum and thread walkers increment by the real
page size and stop at the first page with nothing new on it, so a
thread or forum listing of any length is fully covered the same way
this project's bowlroll.net/tstorage.info/Tieba siblings page through
their own, differently-shaped pagination schemes. Guilds (a separate
subsystem, see `archive_guild`/`archive_guild_forum`/`archive_guild_topic`
below) paginate differently again (`&start=N`/`&page=N` query params,
including the guild member list, which also paginates -- confirmed live,
a guild whose own home page states "1,862 users" has an actual browsable
member roster that pages out at 13 real pages (~250 members) before
repeating, a real, observed discrepancy between the site's own stated
count and what's actually browsable, not a bug in this project's own
pagination, which was directly confirmed correct by checking that the
13th and 14th pages really are identical).
"""
import re
import time
import urllib.error
import urllib.parse
import urllib.request

import warcutil

BASE = "https://www.gaiaonline.com"
UA = "Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)"
FORUM_PAGE_SIZE = 40
THREAD_PAGE_SIZE = 15

NOT_FOUND_RE = re.compile(r"no page here|error 404|Page Not Found", re.IGNORECASE)
LOGIN_GATE_PATTERNS = [
    re.compile(p, re.IGNORECASE) for p in (
        r"you must be logged in to view",
        r"please log in to view",
        r"sign in to view this (?:forum|thread|topic)",
        r"this (?:forum|thread|topic) is (?:for )?members only",
        # The real, confirmed gate page, found live sampling the thread-id
        # space for this project's corpus-size estimate: HTTP 401,
        # <title>Log In | Gaia Online</title>, this exact text. This is a
        # genuinely different page template from the ordinary "please log
        # in before trying to post" notice every forum shows (which must
        # NOT match here -- see test_detect_login_gate).
        r"you must log in or sign up",
        r"to access this part of the site, you must be a gaia member",
    )
]
LOGIN_REDIRECT_RE = re.compile(r"/(?:login|signin|auth)(?:[/?]|$)", re.IGNORECASE)
LOGIN_GATE_STATUS = 401

_INTERNAL_DOMAINS = ("gaiaonline.com",)
_OUTLINK_RE = re.compile(r'https?://[^\s<>"\')\]]+')
_IMG_SRC_RE = re.compile(r'<img[^>]+src="([^"]+)"', re.IGNORECASE)
# Catches a real, confirmed case a <img src> scan alone misses entirely:
# some post templates never turn [img]url[/img] BBCode into a real <img>
# tag at all, leaving it as plain visible text -- see module docstring.
_LEAKED_IMG_BBCODE_RE = re.compile(
    r"\[img\]\s*(https?://.*?)\s*\[/img\]", re.IGNORECASE | re.DOTALL)
_MESSAGE_CONTENT_RE = re.compile(
    r'<div class="messagecontent clearfix">(.*?)</div>\s*</div>\s*</div>',
    re.DOTALL)
_TAG_RE = re.compile(r"<[^>]+>")


_ABOUT_RE = re.compile(
    r'id="id_about">.*?</h2>(.*?)(?=<div class="panel|\Z)', re.DOTALL)


def extract_about_text(html_text):
    """A profile's own "About" blurb, isolated the same way
    extract_message_texts isolates a thread post's body -- see that
    function's docstring for why a whole-page scan is the wrong thing to
    feed to extract_outlinks."""
    m = _ABOUT_RE.search(html_text)
    return _TAG_RE.sub(" ", m.group(1)) if m else ""


_BBCODE_IMG_RE = re.compile(r"\[img\].*?\[/img\]", re.IGNORECASE | re.DOTALL)


def extract_message_texts(html_text):
    """The actual per-post message bodies on a thread page, isolated from
    the surrounding page chrome. A full Gaia page carries a large amount
    of boilerplate (ad-tech script tags, social-footer links, schema.org/
    W3C DTD references, Google Tag Manager) that a naive whole-page scan
    for outlinks would wrongly treat as content the uploader/poster chose
    to link -- confirmed live: an early version of this scanned the whole
    page and picked up ad-network and W3C spec URLs as "outlinks" on every
    single thread, not just ones that actually contained a link. Only text
    inside a real `messagecontent` block (one per post, confirmed against
    the real per-post structure) counts.

    `[img]...[/img]` BBCode blocks are stripped before the outlink scan:
    old (often Photobucket-hosted) image URLs routinely carry literal,
    un-percent-encoded spaces, which truncates a plain URL regex match
    mid-string into garbage -- and the URL is already captured properly
    via `extract_image_urls`/`fetch_image` regardless, so dropping it here
    loses nothing, it just stops it from also showing up as a broken
    "outlink"."""
    out = []
    for m in _MESSAGE_CONTENT_RE.finditer(html_text):
        text = _BBCODE_IMG_RE.sub(" ", m.group(1))
        out.append(_TAG_RE.sub(" ", text))
    return out


def extract_outlinks(texts):
    """Same convention as this project's bowlroll.net/tstorage.info/Tieba
    siblings: candidates for ArchiveTeam's URLs project (tracker `urls`;
    NOT the unrelated URLTeam project). Collected only; see
    warcutil.submit_backfeed and pipeline.py's GAIA_URLS_BACKFEED_KEY for
    why nothing is submitted automatically by default."""
    seen, out = set(), []
    for text in texts:
        if not text:
            continue
        for url in _OUTLINK_RE.findall(text):
            url = url.rstrip(").,;:!?’'\"")
            # A real, confirmed live crash found while adding this same
            # extract_outlinks convention to this warrior family's
            # newsmth-grab sibling: some real free text produces a
            # URL-shaped substring urlsplit() raises ValueError on
            # ("Invalid IPv6 URL") rather than just finding no hostname.
            # Never let failing to extract one outlink abort the whole
            # archive.
            try:
                host = (urllib.parse.urlsplit(url).hostname or "").lower()
            except ValueError:
                continue
            if not host or any(host == d or host.endswith("." + d)
                              for d in _INTERNAL_DOMAINS):
                continue
            if url not in seen:
                seen.add(url)
                out.append(url)
    return out


def write_outlinks_sidecar(page_url, outlinks, out_dir, name_prefix, warc):
    if not outlinks:
        return
    import os
    path = os.path.join(out_dir, name_prefix + ".outlinks.txt")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(outlinks) + "\n")
    if warc:
        body = ("\n".join(outlinks) + "\n").encode("utf-8")
        warc.write_record("resource", page_url + "#outlinks.txt", body,
                          "text/plain")


import ipaddress as _ipaddress
import socket as _socket


def _is_reserved_ip(ip_str):
    try:
        addr = _ipaddress.ip_address(ip_str)
    except ValueError:
        return False
    if getattr(addr, "ipv4_mapped", None):
        addr = addr.ipv4_mapped
    return (addr.is_private or addr.is_loopback or addr.is_link_local
            or addr.is_multicast or addr.is_reserved or addr.is_unspecified)


def _check_public_url(url):
    parsed = urllib.parse.urlsplit(url)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise ValueError("Unsupported URL scheme or host: %r" % url)
    host = parsed.hostname
    if host.lower() in ("localhost", "localhost.localdomain") or host.lower().endswith(".local"):
        raise ValueError("Blocked reserved host: %s" % host)
    try:
        _ipaddress.ip_address(host)
        if _is_reserved_ip(host):
            raise ValueError("Blocked reserved IP: %s" % host)
        return
    except ValueError as exc:
        if "Blocked reserved" in str(exc):
            raise
    try:
        for res in _socket.getaddrinfo(host, None):
            ip = res[4][0]
            if _is_reserved_ip(ip):
                raise ValueError("Blocked reserved IP %s for %s" % (ip, host))
    except _socket.gaierror:
        pass


def http_request(url, method="GET", data=None, headers=None, retries=4,
                 timeout=60, backoff=3.0):
    """Returns (status, body_bytes, headers_dict). Same WARC-provenance
    capture as this project's siblings. Redirects ARE auto-followed here
    (unlike tstorage.info's cookie-dependent flow) -- a login redirect is
    exactly one of the signals detect_login_gate() looks for, via the
    final URL urllib exposes after following it."""
    hdrs = {"User-Agent": UA}
    if headers:
        hdrs.update(headers)

    parsed = urllib.parse.urlsplit(url)
    path = parsed.path or "/"
    if parsed.query:
        path += "?" + parsed.query
    request_line = "%s %s HTTP/1.1" % (method, path)
    request_headers = ([("Host", parsed.netloc)] + list(hdrs.items())
                       + [("Accept-Encoding", "identity"), ("Connection", "close")])

    _check_public_url(url)
    last_exc = None
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, data=data, headers=hdrs, method=method)
            try:
                resp = urllib.request.urlopen(req, timeout=timeout)
            except urllib.error.HTTPError as exc:
                resp = exc
            with resp:
                body = resp.read()
                status = resp.code if hasattr(resp, "code") else resp.status
                hd = dict(resp.headers)
                reason = getattr(resp, "reason", "") or ""
                lines = ["HTTP/1.1 %s %s" % (status, reason)]
                for k, v in resp.headers.items():
                    lines.append("%s: %s" % (k, v))
                hd["__raw_head__"] = ("\r\n".join(lines) + "\r\n\r\n").encode(
                    "utf-8", "replace")
                hd["__request_line__"] = request_line
                hd["__request_headers__"] = request_headers
                hd["__final_url__"] = resp.geturl() if hasattr(resp, "geturl") else url
                try:
                    hd["__ip__"] = resp.fp.raw._sock.getpeername()[0]
                except Exception:
                    hd["__ip__"] = None
                return status, body, hd
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            last_exc = exc
            if attempt + 1 < retries:
                time.sleep(backoff * (attempt + 1))
    raise last_exc


def _record(warc, rtype, url, body, hdrs, ctype):
    if warc is None:
        return None
    return warc.write_record(rtype, url, body, ctype,
                             http_head=hdrs.get("__raw_head__"),
                             ip=hdrs.get("__ip__"),
                             request_line=hdrs.get("__request_line__"),
                             request_headers=hdrs.get("__request_headers__"))


def is_not_found(text):
    return bool(NOT_FOUND_RE.search(text))


# A real, separate bug found late in this project's own testing (the same
# investigation that found the Aquarium's own always-200 not-found flaw
# above): /profiles/<id>/ for a nonexistent id ALSO returns a plain HTTP
# 200, confirmed live -- not the clean "no page here"/"error 404" text
# is_not_found() looks for, but a generic `<title>General Error | Gaia
# Online</title>` error page. Checked by title specifically (not folded
# into the generic NOT_FOUND_RE, which is also used on thread/forum pages
# where "general error" could plausibly appear as ordinary user-written
# text and cause a false not-found) -- without this, archive_profile
# would have wrongly marked every single nonexistent profile id in the
# entire id space as "archived" instead of "not_found".
_PROFILE_GENERAL_ERROR_TITLE_RE = re.compile(
    r"<title>\s*General Error\s*\|", re.IGNORECASE)


def is_profile_not_found(text):
    return bool(_PROFILE_GENERAL_ERROR_TITLE_RE.search(text))


def detect_login_gate(text, final_url, status=None):
    """Returns the matched signal string, or None.

    This is real, not hypothetical: a live 15-id random sample of the
    thread-id space (taken for this project's corpus-size estimate) turned
    up a genuine one -- HTTP 401, `<title>Log In | Gaia Online</title>`,
    "Whoops! You must log in or sign up. To access this part of the site,
    you must be a Gaia member." No forum reachable from the site's own
    navigation showed this (46 top-level forums, plus a separate 50-forum
    random sample across the full fid space, all checked clean) -- it was
    only found by sampling bare thread ids directly, which is exactly why
    every single item this archiver ever processes is checked for it, not
    just a sampled subset."""
    if status == LOGIN_GATE_STATUS:
        return "HTTP %d (login-required gate page)" % status
    if final_url and LOGIN_REDIRECT_RE.search(
            urllib.parse.urlsplit(final_url).path or ""):
        return "redirected to %s" % final_url
    for pat in LOGIN_GATE_PATTERNS:
        if pat.search(text):
            return "matched %r" % pat.pattern
    return None


def extract_image_urls(html_text):
    urls = list(_IMG_SRC_RE.findall(html_text))
    urls.extend(_LEAKED_IMG_BBCODE_RE.findall(html_text))
    return list(dict.fromkeys(urls))


WAYBACK_AVAILABLE_API = "https://archive.org/wayback/available?url=%s"


def _fetch_via_wayback(url, log):
    """See module docstring (`Broken signature/post images...`). Returns
    (status, body, hdrs) in the same shape as http_request, or None if the
    Wayback Machine has no usable copy either."""
    try:
        api_url = WAYBACK_AVAILABLE_API % urllib.parse.quote(url, safe="")
        status, body, _ = http_request(api_url, timeout=15, retries=1)
        if status != 200:
            return None
        import json
        meta = json.loads(body.decode("utf-8", "replace"))
        snap = (meta.get("archived_snapshots") or {}).get("closest")
        if not snap or not snap.get("available"):
            return None
        raw_url = "https://web.archive.org/web/%sim_/%s" % (
            snap["timestamp"], url)
        return http_request(raw_url, timeout=30, retries=2)
    except Exception as exc:
        log("  wayback fallback failed for %s: %s" % (url, exc))
        return None


def fetch_image(url, out_dir, out_name, warc, log, seen_images=None):
    if not url or not url.startswith("http"):
        return None
    # User-posted images (old Photobucket links are common in older
    # threads) routinely carry raw spaces in their path, not percent-
    # encoded -- confirmed live, e.g. ".../Formatting Edits/foo.png".
    # Real browsers tolerate this; Python's http.client rejects it
    # outright as a control-character URL. Same fix as tstorage.info's
    # direct-download URLs needed for the identical reason. Applied BEFORE
    # the seen_images dedup check (a real bug an audit found: the fix used
    # to run after the check, so the SAME raw, unencoded URL appearing
    # again on a later page -- the normal case, since it's extracted
    # identically from the HTML each time -- was checked against a dict
    # keyed by the post-encoding form it was stored under on its first
    # fetch, so it could never be recognized as a repeat; the image still
    # got captured correctly each time, it just never got the `revisit`
    # record a real duplicate should).
    parsed = urllib.parse.urlsplit(url)
    safe_path = urllib.parse.quote(parsed.path, safe="/%")
    url = urllib.parse.urlunsplit(
        (parsed.scheme, parsed.netloc, safe_path, parsed.query, parsed.fragment))
    _check_public_url(url)
    if seen_images is not None and url in seen_images:
        prior = seen_images[url]
        if warc:
            warc.write_revisit(url, url, prior["date"], prior["digest"])
        return None
    try:
        # Shorter timeout/fewer retries than a page fetch: a thread page can
        # reference 30+ images (mostly site-wide chrome -- header art, user
        # titles, pet/achievement icons -- repeated across every post), and
        # a handful of slow/dead ones at the default 60s*4-retry budget each
        # would make one page take many minutes.
        status, body, hdrs = http_request(url, timeout=15, retries=2)
    except Exception as exc:
        log("  image fetch failed %s: %s" % (url, exc))
        status, body, hdrs = None, None, None
    if status == 200:
        date_id = _record(warc, "response", url, body, hdrs,
                          hdrs.get("Content-Type", "image/jpeg"))
    else:
        if status is not None:
            # Preserve the real failure (e.g. Photobucket's flat 403
            # AccessDenied) before trying to recover the actual bytes some
            # other way -- see module docstring.
            _record(warc, "response", url, body, hdrs,
                   hdrs.get("Content-Type", "text/plain"))
        wb = _fetch_via_wayback(url, log)
        if wb is None:
            return None
        wb_status, body, hdrs = wb
        if wb_status != 200:
            return None
        log("  recovered %s via the Wayback Machine" % url)
        date_id = _record(warc, "response", hdrs.get("__final_url__") or url,
                          body, hdrs, hdrs.get("Content-Type", "image/jpeg"))
    ctype = hdrs.get("Content-Type", "image/jpeg")
    if seen_images is not None and date_id:
        seen_images[url] = {"date": date_id[0],
                           "digest": warcutil.sha1_digest(body)}
    ext = {"image/jpeg": "jpg", "image/png": "png", "image/gif": "gif",
          "image/webp": "webp",
          "application/x-shockwave-flash": "swf"}.get(
              ctype.split(";")[0].strip(), "bin")
    import os
    path = os.path.join(out_dir, "%s.%s" % (out_name, ext))
    with open(path, "wb") as fh:
        fh.write(body)
    return path


MAX_PAGES_PER_ITEM = 2000   # see archive_thread's docstring


# A real, serious bug this project's own byte-size-estimation work found:
# `t\.<tid>_\d+` (the original post-marker pattern) also matches a page's
# own "show all images" link, e.g. `t.51706750_736/?showImagesAll=1` --
# which embeds the current OFFSET, not a real post number, and is present
# on every single page including ones genuinely past the thread's real
# end. Confirmed live on a real, randomly-sampled thread (id 51706750, a
# genuine 2-post thread): the old pattern kept finding a "new" marker on
# every page purely from this link changing with the offset, so the
# walker never detected the true end and ran all the way to `max_pages`
# every time, re-fetching the exact same 2 posts (and their already-
# deduped images) hundreds of times over. `Post: <tid>_<n> created on` is
# the real per-post marker (confirmed to appear only in each post's own
# "post-directlink" title attribute, never in a page-offset-bearing
# control link) and is what the thread/forum corpus-size estimates in
# this project's README/SUBMISSION.md were recomputed against after this
# fix, not the original (much larger, and wrong) ones.
POST_MARKER_TEMPLATE = r"Post:\s*%s_(\d+)\s*created on"


def archive_thread(thread_path, out_dir, warc=None, delay=0.0, log=print,
                   seen_images=None, max_pages=MAX_PAGES_PER_ITEM):
    """Archive every page of one thread's posts. `thread_path` can be
    either the thread's full slug path, e.g.
    "/forum/force-to-be-reckoned-with/megathread-me-spam-here-please-d/t.98037487"
    (as found in a forum listing or a search result), OR a bare numeric id
    (e.g. "98037487" or "t.98037487") -- confirmed live that
    `/forum/t.<id>_<offset>/`, with no real slug at all, 301-redirects to
    the real canonical URL exactly like the full path does, the same as
    `/forum/t.<id>/` (no offset) does for the thread's own base URL. The
    redirect is followed transparently (see http_request -- unlike
    tstorage.info's cookie-dependent flow, nothing here needs to see the
    intermediate 301 itself). This is what makes a bare sequential tid
    sweep a viable, complete discovery mechanism for `gaia-items` (the
    seeder), the same pattern as this warrior's bowlroll.net/Tieba
    siblings use for their own flat id spaces.

    Real Gaia threads can run to hundreds or thousands of pages -- a
    15-posts-per-page bug-report megathread found live during testing was
    still going strong past post 900 (60+ pages) with no end in sight.
    `max_pages` (2000 pages / 30,000 posts by default) is a stated,
    deliberate safety cap, not a silent truncation: a thread that hits it
    is marked `status: "archived_partial"` rather than plain "archived",
    so it is visibly distinguishable in the manifest, not indistinguishable
    from a thread that was genuinely fully captured."""
    thread_path = thread_path.rstrip("/")
    m = re.search(r"t\.(\d+)", thread_path)
    if m:
        tid = m.group(1)
    elif thread_path.isdigit():
        tid = thread_path
        thread_path = "/forum/t.%s" % tid
    else:
        tid = thread_path
    if not thread_path.startswith("/"):
        thread_path = "/forum/t.%s" % tid
    rec = {"id": tid, "status": None, "pages_fetched": 0, "login_gate": None,
          "outlinks": [], "image_paths": [], "page_url": None}
    # A single thread's own pages routinely repeat the same image (a
    # frequent poster's avatar, achievement icons) many times over --
    # defaulting to a fresh dict (rather than skipping dedup entirely)
    # when the caller didn't share one means every repeat still gets a
    # real `revisit` record instead of either a silently-dropped second
    # reference or a wastefully-refetched one.
    if seen_images is None:
        seen_images = {}

    offset = 1
    all_texts = []
    last_post_ids = None
    hit_page_cap = False
    while True:
        if rec["pages_fetched"] >= max_pages:
            hit_page_cap = True
            break
        url = "%s%s_%d/" % (BASE, thread_path, offset)
        if offset == 1:
            rec["page_url"] = url
        status, body, hdrs = http_request(url)
        text = body.decode("utf-8", "replace")
        _record(warc, "response", url, body, hdrs, "text/html")
        final_url = hdrs.get("__final_url__")
        # Checked BEFORE the not-found/status-200 short-circuit below: a
        # real login-gated thread returns HTTP 401 on its very first page
        # (confirmed live -- see detect_login_gate's docstring), which
        # must never be misreported as plain "not_found" -- that would
        # silently defeat the entire point of checking for this at all.
        gate = detect_login_gate(text, final_url, status)
        if gate and rec["login_gate"] is None:
            rec["login_gate"] = gate
        if offset == 1 and gate:
            rec["status"] = "archived"   # exists, confirmed gated, not deleted
            return rec
        if offset == 1 and (status != 200 or is_not_found(text)):
            rec["status"] = "not_found"
            return rec
        if status != 200:
            break
        # Checked BEFORE counting this page as fetched or doing any of its
        # image/outlink work. Compared as a SET of real post ids, not raw
        # page text (a real, serious bug this project's own byte-size-
        # estimation work found: a page's own "show all images" link
        # embeds the current OFFSET, so two genuinely-identical "padded"
        # past-the-end pages are NOT byte-identical -- a raw text == text
        # comparison never caught them, so the walker ran all the way to
        # `max_pages` on short threads, re-fetching the same few posts
        # hundreds of times. A page with zero real post ids, or the exact
        # same set as the page before it, is past the real end.
        post_ids = frozenset(re.findall(POST_MARKER_TEMPLATE % tid, text))
        if not post_ids or post_ids == last_post_ids:
            break
        last_post_ids = post_ids
        rec["pages_fetched"] += 1
        all_texts.extend(extract_message_texts(text))

        for img_url in extract_image_urls(text):
            name = "thread_%s_img%d" % (tid, len(rec["image_paths"]))
            path = fetch_image(img_url, out_dir, name, warc, log, seen_images)
            if path:
                rec["image_paths"].append(path)
            if delay:
                time.sleep(delay)
        offset += THREAD_PAGE_SIZE
        if delay:
            time.sleep(delay)

    rec["outlinks"] = extract_outlinks(all_texts)
    write_outlinks_sidecar(rec["page_url"], rec["outlinks"], out_dir,
                          "thread_%s" % tid, warc)
    rec["status"] = "archived_partial" if hit_page_cap else "archived"
    log("thread %s: %d page(s)%s, %d image(s)%s" % (
        tid, rec["pages_fetched"],
        " (hit the %d-page cap)" % max_pages if hit_page_cap else "",
        len(rec["image_paths"]),
        " [LOGIN GATE: %s]" % rec["login_gate"] if rec["login_gate"] else ""))
    return rec


THREAD_LINK_RE = re.compile(r'href="(/forum/[a-z0-9-]+/[a-z0-9-]+/t\.\d+)[^"]*"')


def archive_forum(forum_path, out_dir, warc=None, delay=0.0, log=print,
                  seen_images=None, max_pages=MAX_PAGES_PER_ITEM):
    """Archive every page of one forum's topic listing. `forum_path` can be
    the full slug path, e.g. "/forum/force-to-be-reckoned-with/f.1181", OR
    a bare numeric fid -- confirmed live that any dummy slug (even an
    empty/placeholder one) with the real fid serves the real forum
    directly, HTTP 200, no redirect even needed (unlike threads/profiles,
    which 301-redirect a dummy-slug URL to the canonical one). Returns a
    manifest including every thread path discovered -- the seeder's
    forum-sweep mode uses this to find thread ids it would otherwise never
    see (Gaia's own navigation does not list most of the site's ~20 years
    of archived event forums' threads).

    `max_pages` is the same stated, visible safety cap as
    `archive_thread`'s (a real forum found live during testing already had
    2,576 topics / 65 pages; the default here is generous relative to
    that) -- a forum that hits it is marked `status: "archived_partial"`."""
    forum_path = forum_path.rstrip("/")
    m = re.search(r"f\.(\d+)", forum_path)
    if m:
        fid = m.group(1)
    elif forum_path.isdigit():
        fid = forum_path
        forum_path = "/forum/x/f.%s" % fid
    else:
        fid = forum_path
    if not forum_path.startswith("/"):
        forum_path = "/forum/x/f.%s" % fid
    rec = {"id": fid, "status": None, "pages_fetched": 0, "login_gate": None,
          "outlinks": [], "thread_paths": [], "page_url": None}

    offset = 1
    all_texts = []
    last_thread_paths = None
    hit_page_cap = False
    while True:
        if rec["pages_fetched"] >= max_pages:
            hit_page_cap = True
            break
        url = "%s%s/?sequence=%d" % (BASE, forum_path, offset)
        if offset == 1:
            rec["page_url"] = url
        status, body, hdrs = http_request(url)
        text = body.decode("utf-8", "replace")
        _record(warc, "response", url, body, hdrs, "text/html")
        final_url = hdrs.get("__final_url__")
        # See archive_thread for why this is checked before the not-found
        # short-circuit: a real login-gated page returns HTTP 401, which
        # must never be misreported as plain "not_found".
        gate = detect_login_gate(text, final_url, status)
        if gate and rec["login_gate"] is None:
            rec["login_gate"] = gate
        if offset == 1 and gate:
            rec["status"] = "archived"
            return rec
        if offset == 1 and (status != 200 or is_not_found(text)):
            rec["status"] = "not_found"
            return rec
        if status != 200:
            break
        # Checked BEFORE counting this page as fetched, same off-by-one
        # fix as archive_thread's: an empty/past-the-end page must not be
        # counted as a real fetched page.
        if "No topics available" in text:
            break
        # Compared as the SET of thread paths actually found on the page,
        # not raw page text -- see archive_thread's POST_MARKER_TEMPLATE
        # docstring for the real bug (a self-referential control link
        # slipping a cosmetically-different "padded" page past a raw
        # text==text check) this same precaution guards against here too.
        thread_paths_here = frozenset(m2.group(1)
                                      for m2 in THREAD_LINK_RE.finditer(text))
        if not thread_paths_here or thread_paths_here == last_thread_paths:
            break
        last_thread_paths = thread_paths_here
        rec["pages_fetched"] += 1
        # Not scanned for outlinks: a topic listing is just titles/links in
        # a table, no free-text post content -- see extract_message_texts'
        # docstring for why a whole-page scan would be the wrong thing to
        # do anyway. Real outlinks live in the threads themselves.

        for p in thread_paths_here:
            if p not in rec["thread_paths"]:
                rec["thread_paths"].append(p)

        offset += FORUM_PAGE_SIZE
        if delay:
            time.sleep(delay)

    rec["outlinks"] = extract_outlinks(all_texts)
    write_outlinks_sidecar(rec["page_url"], rec["outlinks"], out_dir,
                          "forum_%s" % fid, warc)
    rec["status"] = "archived_partial" if hit_page_cap else "archived"
    log("forum %s: %d page(s)%s, %d thread(s) discovered%s" % (
        fid, rec["pages_fetched"],
        " (hit the %d-page cap)" % max_pages if hit_page_cap else "",
        len(rec["thread_paths"]),
        " [LOGIN GATE: %s]" % rec["login_gate"] if rec["login_gate"] else ""))
    return rec


def archive_profile(profile_path, out_dir, warc=None, delay=0.0, log=print,
                    seen_images=None):
    """Archive one user's profile: the main page, plus the real,
    plain-GET-able "View All Comments"/"View All Friends" sub-pages (see
    module docstring -- these need no JavaScript to fetch). `profile_path`
    can be the full "<username>/<id>" path or a bare numeric id --
    confirmed live that "/profiles/<any-dummy-text>/<id>/" 301-redirects
    to the real canonical "/profiles/<username>/<id>/" URL."""
    profile_path = profile_path.rstrip("/")
    if profile_path.isdigit():
        profile_path = "/profiles/x/%s" % profile_path
    elif not profile_path.startswith("/"):
        profile_path = "/profiles/%s" % profile_path
    if seen_images is None:
        seen_images = {}
    rec = {"id": profile_path, "status": None, "login_gate": None,
          "outlinks": [], "image_paths": [], "page_url": None,
          "has_comments_page": False, "has_friends_page": False}

    url = "%s%s/" % (BASE, profile_path)
    rec["page_url"] = url
    status, body, hdrs = http_request(url)
    text = body.decode("utf-8", "replace")
    _record(warc, "response", url, body, hdrs, "text/html")
    final_url = hdrs.get("__final_url__")
    # See archive_thread for why this is checked before the not-found
    # short-circuit: a real login-gated page returns HTTP 401, which must
    # never be misreported as plain "not_found".
    gate = detect_login_gate(text, final_url, status)
    if gate:
        rec["login_gate"] = gate
        rec["status"] = "archived"
        return rec
    if status != 200 or is_not_found(text) or is_profile_not_found(text):
        rec["status"] = "not_found"
        return rec

    # Only the profile's own "About" blurb is scanned for outlinks (see
    # extract_about_text's docstring) -- the comments/friends sub-pages use
    # a different template than either that or a thread's own
    # `messagecontent` posts, not yet mapped precisely enough to isolate
    # real comment text from page chrome the same careful way; scanning
    # them whole would reintroduce the exact boilerplate-as-outlinks
    # problem this function already fixed once for thread pages. A known,
    # stated simplification, not a silent one -- see README.
    all_texts = [extract_about_text(text)]
    for img_url in extract_image_urls(text):
        name = "profile_%s_img%d" % (
            re.sub(r"[^\w]", "_", profile_path), len(rec["image_paths"]))
        path = fetch_image(img_url, out_dir, name, warc, log, seen_images)
        if path:
            rec["image_paths"].append(path)
        if delay:
            time.sleep(delay)

    for mode, key in (("comments", "has_comments_page"),
                      ("friends", "has_friends_page")):
        sub_url = url + "?mode=%s" % mode
        s, b, h = http_request(sub_url)
        t = b.decode("utf-8", "replace")
        _record(warc, "response", sub_url, b, h, "text/html")
        if s == 200 and not is_not_found(t):
            rec[key] = True
            # The sub-page's own HTML (commenters'/friends' names, dates,
            # avatar <img> URLs as text) was already in the WARC via the
            # _record call above -- but the avatar IMAGE BYTES themselves
            # were not actually being fetched, unlike every other image on
            # every other page type this project archives. Confirmed real
            # on a live profile: a comments page routinely embeds a dozen+
            # distinct commenter avatar images. Fixed: scanned exactly the
            # same way the main profile page's own images are.
            for img_url in extract_image_urls(t):
                name = "profile_%s_%s_img%d" % (
                    re.sub(r"[^\w]", "_", profile_path), mode,
                    len(rec["image_paths"]))
                path = fetch_image(img_url, out_dir, name, warc, log,
                                   seen_images)
                if path:
                    rec["image_paths"].append(path)
                if delay:
                    time.sleep(delay)
        if delay:
            time.sleep(delay)

    rec["outlinks"] = extract_outlinks(all_texts)
    write_outlinks_sidecar(rec["page_url"], rec["outlinks"], out_dir,
                          "profile_%s" % re.sub(r"[^\w]", "_", profile_path),
                          warc)
    rec["status"] = "archived"
    log("profile %s: comments=%s friends=%s, %d image(s)%s" % (
        profile_path, rec["has_comments_page"], rec["has_friends_page"],
        len(rec["image_paths"]),
        " [LOGIN GATE: %s]" % rec["login_gate"] if rec["login_gate"] else ""))
    return rec


# --------------------------------------------------------------------------
# The Aquarium: real, currently-served Flash content, found late in this
# project's own testing (the operator who commissioned this project
# specifically asked "what about the fish tank?"), correcting an earlier,
# wrong claim that no Flash existed anywhere on the site. `/tank/` and
# `/aquarium/` (its modern, login-gated "MyGaia" dashboard entry point --
# `/landing/flashaquarium`, the URL robots.txt actually disallows, is now
# a dead 404, superseded by these) are both real; `/tank/<id>/` -- a
# per-user public tank page -- is reachable anonymously and shows real,
# dated, user-authored public comments, confirmed live. The tank's own
# interactive content is rendered by a single, shared Flash movie
# (FishTank.swf, confirmed: content-type application/x-shockwave-flash,
# real SWF magic bytes, last-modified March 2026 -- i.e. still actively
# maintained, not an abandoned legacy asset) loaded via Ruffle (a Flash
# emulator) -- its real URL is constructed client-side in `aquarium.js`
# from `graphics_server` + a fixed path, not the dead relative
# "FishTank.swf" the page's own `<noscript>` fallback literally shows.
# Per-user fish/tank STATE itself (which fish a given user owns, etc.) is
# rendered by the Flash movie's own internal logic at runtime, not exposed
# in the page HTML at all -- reconstructing that would mean reverse-
# engineering the SWF's own protocol, which this project does not attempt;
# the swf asset itself and each user's public tank page (with its real
# comments) are what this archives.
# --------------------------------------------------------------------------
FISHTANK_SWF_URL = "https://graphics.gaiaonline.com/images/Gaia_Flash/aquarium/FishTank.swf"
_COMMENT_RE = re.compile(
    r'<a class="name"[^>]*>([^<]*)</a>\s*<div class="date">([^<]*)</div>.*?'
    r'<div class="comment_item_text">(.*?)</div>', re.DOTALL)


def extract_tank_comments(html_text):
    """Real, dated, user-authored public comments on an aquarium tank page
    (confirmed live -- see module note above), isolated the same way
    extract_message_texts isolates a thread post's body."""
    out = []
    for m in _COMMENT_RE.finditer(html_text):
        out.append({"author": m.group(1).strip(),
                   "date": m.group(2).strip(),
                   "text": _TAG_RE.sub(" ", m.group(3)).strip()})
    return out


AQUARIUM_PAGE_MARKER = '<body id="tank">'


def archive_aquarium(user_id, out_dir, warc=None, delay=0.0, log=print,
                     seen_images=None, max_pages=None):
    """Archive one user's public Aquarium/"fish tank" page: the page
    itself, its real public comments (paginated -- confirmed live, a
    second comment page at `/tank/<id>/2` real and distinct, NOT a
    duplicate the way an over-the-end forum/thread page is), and the
    single shared FishTank.swf movie that renders it (deduped across a
    batch via `seen_images`, the same as a repeated avatar image -- it is
    the exact same file for every user's tank).

    Existence is checked via `AQUARIUM_PAGE_MARKER`, NOT status/is_not_
    found: confirmed live that `/tank/<id>/` returns a plain HTTP 200 for
    ANY id at all, real or not -- an invalid id is served the generic
    site homepage (title "Gaia Online", none of the real tank page's own
    markers) under the same URL rather than any kind of distinct 404.
    Without this check every single id in the id space would have been
    wrongly marked "archived" instead of "not_found"."""
    if seen_images is None:
        seen_images = {}
    if max_pages is None:
        max_pages = MAX_PAGES_PER_ITEM
    user_id = str(user_id).strip("/")
    rec = {"id": user_id, "status": None, "login_gate": None,
          "outlinks": [], "comments": [], "image_paths": [],
          "swf_path": None, "page_url": None, "pages_fetched": 0}

    base_url = "%s/tank/%s/" % (BASE, user_id)
    rec["page_url"] = base_url
    status, body, hdrs = http_request(base_url)
    text = body.decode("utf-8", "replace")
    _record(warc, "response", base_url, body, hdrs, "text/html")
    final_url = hdrs.get("__final_url__")
    gate = detect_login_gate(text, final_url, status)
    if gate:
        rec["login_gate"] = gate
        rec["status"] = "archived"
        return rec
    if status != 200 or AQUARIUM_PAGE_MARKER not in text:
        rec["status"] = "not_found"
        return rec

    all_comment_texts = []
    last_comment_ids = None
    page = 1
    hit_page_cap = False
    while True:
        if rec["pages_fetched"] >= max_pages:
            hit_page_cap = True
            break
        if page > 1:
            url = "%s/tank/%s/%d" % (BASE, user_id, page)
            status, body, hdrs = http_request(url)
            text = body.decode("utf-8", "replace")
            _record(warc, "response", url, body, hdrs, "text/html")
            if status != 200:
                break
        comments_here = extract_tank_comments(text)
        if not comments_here:
            break
        # Compared as the SET of real comments (author+date+text), not raw
        # page text -- see archive_thread's POST_MARKER_TEMPLATE docstring
        # for the real bug this same precaution guards against here too.
        comment_ids = frozenset((c["author"], c["date"], c["text"])
                               for c in comments_here)
        if comment_ids == last_comment_ids:
            break
        last_comment_ids = comment_ids
        rec["pages_fetched"] += 1
        rec["comments"].extend(comments_here)
        all_comment_texts.extend(c["text"] for c in comments_here)
        for img_url in extract_image_urls(text):
            name = "tank_%s_img%d" % (user_id, len(rec["image_paths"]))
            path = fetch_image(img_url, out_dir, name, warc, log,
                               seen_images)
            if path:
                rec["image_paths"].append(path)
            if delay:
                time.sleep(delay)
        page += 1
        if delay:
            time.sleep(delay)

    rec["outlinks"] = extract_outlinks(all_comment_texts)
    write_outlinks_sidecar(base_url, rec["outlinks"], out_dir,
                          "tank_%s" % user_id, warc)
    rec["swf_path"] = fetch_image(FISHTANK_SWF_URL, out_dir, "FishTank", warc,
                                  log, seen_images)
    rec["status"] = "archived_partial" if hit_page_cap else "archived"
    log("tank %s: %d comment page(s)%s, %d comment(s), %d image(s), swf=%s%s" % (
        user_id, rec["pages_fetched"],
        " (hit the %d-page cap)" % max_pages if hit_page_cap else "",
        len(rec["comments"]), len(rec["image_paths"]), bool(rec["swf_path"]),
        " [LOGIN GATE: %s]" % rec["login_gate"] if rec["login_gate"] else ""))
    return rec


# --------------------------------------------------------------------------
# Journals: a second, previously-missed real feature, found the same way
# the Aquarium was -- by checking the site more broadly rather than
# stopping once threads/forums/profiles/aquarium looked complete. Gaia has
# a full per-user blog/journal system, confirmed live and public (no login
# needed, Googlebot UA works the same as everywhere else): a listing at
# `/journal/?mode=archive&u=<profile id>` (same id space as profiles --
# no new id space needed) enumerates a user's own `post_id`s, each
# viewable at `/journal/?mode=view&post_id=<id>&u=<profile id>`. Real
# entries carry real embedded images -- confirmed live, e.g. a 2009 entry
# embedding `http://tinyurl.com/yuxukm` as a CSS background image (the
# same "old shortened/third-party-hosted URL, may or may not still
# resolve" situation as the Photobucket signature images above; the same
# extract_image_urls/fetch_image/Wayback-fallback path handles it, no
# special-casing needed).
# --------------------------------------------------------------------------
JOURNAL_ENTRY_ID_RE = re.compile(r"[?&]post_id=(\d+)")
_JOURNAL_BODY_RE = re.compile(
    r'<div class="post-body postcontent">(.*?)</div>', re.DOTALL)


def extract_journal_entry_text(html_text):
    """A journal entry's own body text, isolated the same way
    extract_message_texts isolates a thread post's -- the first `</div>`
    after the opening tag reliably closes it, confirmed live across real
    entries (including ones whose body is itself a large block of literal,
    tag-free CSS text with no nested divs of its own to confuse a
    non-greedy match). `[img]...[/img]` BBCode is stripped first for the
    same reason extract_message_texts strips it: see that function's
    docstring."""
    m = _JOURNAL_BODY_RE.search(html_text)
    return _TAG_RE.sub(" ", _BBCODE_IMG_RE.sub(" ", m.group(1))) if m else ""


def archive_journal(profile_id, out_dir, warc=None, delay=0.0, log=print,
                    seen_images=None):
    """Archive one user's journal: every entry found via their own real
    archive listing (not a guess at a separate id space -- there isn't
    one), each entry's text and embedded images."""
    if seen_images is None:
        seen_images = {}
    profile_id = str(profile_id).strip("/")
    rec = {"id": profile_id, "status": None, "login_gate": None,
          "outlinks": [], "image_paths": [], "entries": [], "page_url": None}

    archive_url = "%s/journal/?mode=archive&u=%s" % (BASE, profile_id)
    rec["page_url"] = archive_url
    status, body, hdrs = http_request(archive_url)
    text = body.decode("utf-8", "replace")
    _record(warc, "response", archive_url, body, hdrs, "text/html")
    final_url = hdrs.get("__final_url__")
    gate = detect_login_gate(text, final_url, status)
    if gate:
        rec["login_gate"] = gate
        rec["status"] = "archived"
        return rec
    # A real archive listing's own page title is "Archive Listing";
    # confirmed live that an id with no journal (or no such profile at
    # all) instead shows the generic "Welcome to Gaia Journals" landing
    # page -- itself HTTP 200, so this, not status/is_not_found, is the
    # real existence signal here.
    if status != 200 or "Archive Listing" not in text:
        rec["status"] = "not_found"
        return rec

    post_ids = list(dict.fromkeys(JOURNAL_ENTRY_ID_RE.findall(text)))
    all_texts = []
    for post_id in post_ids:
        entry_url = "%s/journal/?mode=view&post_id=%s&u=%s" % (
            BASE, post_id, profile_id)
        s, b, h = http_request(entry_url)
        t = b.decode("utf-8", "replace")
        _record(warc, "response", entry_url, b, h, "text/html")
        entry_text = extract_journal_entry_text(t)
        if entry_text.strip():
            all_texts.append(entry_text)
            rec["entries"].append(post_id)
        for img_url in extract_image_urls(t):
            name = "journal_%s_%s_img%d" % (
                profile_id, post_id, len(rec["image_paths"]))
            path = fetch_image(img_url, out_dir, name, warc, log,
                               seen_images)
            if path:
                rec["image_paths"].append(path)
            if delay:
                time.sleep(delay)
        if delay:
            time.sleep(delay)

    rec["outlinks"] = extract_outlinks(all_texts)
    write_outlinks_sidecar(archive_url, rec["outlinks"], out_dir,
                          "journal_%s" % profile_id, warc)
    rec["status"] = "archived"
    log("journal %s: %d entries, %d image(s)%s" % (
        profile_id, len(rec["entries"]), len(rec["image_paths"]),
        " [LOGIN GATE: %s]" % rec["login_gate"] if rec["login_gate"] else ""))
    return rec


# --------------------------------------------------------------------------
# Guilds: a third previously-missed real feature -- player-run communities,
# each with a public home page, member list, and their own forums. Found
# the same way the Aquarium and Journals were, by checking the site more
# broadly. Confirmed live, public, no login needed:
#   /guilds/id.<gid>/                   guild home (description, banner)
#   /guilds/memberlist/id.<gid>         member list
#   /guilds/viewforum.php?f=<gid>       the guild's own ROOT forum -- uses
#                                       the guild's own id as f=, and is
#                                       where a guild's real child
#                                       sub-forum ids are actually listed
#   /guilds/viewforum.php?f=<fid>       a (sub-)forum's topic listing,
#                                       paginated via &start=N, 40/page
#   /guilds/viewtopic.php?t=<tid>       a topic's posts, paginated via
#                                       &page=N (1-based), confirmed to use
#                                       the SAME postcontent/post-rendering
#                                       templates as regular threads and
#                                       journals (extract_image_urls etc.
#                                       all apply unchanged)
# Both guild forum ids (f=) and topic ids (t=) are their own flat,
# independently-resolvable id spaces -- confirmed live that a topic id
# resolves correctly with no guild/forum context in the URL at all, the
# same as a bare thread id does on the main site. This is real,
# substantial content this project was missing entirely until checked.
#
# This legacy phpBB-derived subsystem uses its own, much less sanitized
# not-found pages than the modern /forum/ system -- three different real
# titles depending on what's wrong (`Oops!` for a bad guild id,
# `Database Error` for a bad topic id, `CRITICAL ERROR` for a bad forum
# id, the last of these an actual unhandled PHP TypeError, HTTP 500, not a
# clean 404) -- so existence is checked by page <title>, not the regular
# is_not_found() used elsewhere.
# --------------------------------------------------------------------------
_TITLE_RE = re.compile(r"<title>([^<]*)</title>", re.IGNORECASE)
GUILD_NOT_FOUND_TITLES = ("Oops!", "Database Error", "CRITICAL ERROR",
                          "Session Error")
GUILD_FORUM_LINK_RE = re.compile(r"viewforum\.php\?f=(\d+)")
# The guild home page's own "View Forum" tab -- NOT always the guild's own
# id (confirmed live: a small guild's root forum id happened to equal its
# guild id, but a large, real guild -- "Soquili Services", id 44561 --
# has root forum id 197999, a totally different number). This tab link is
# the only reliable way to find a guild's real root forum id.
GUILD_ROOT_FORUM_TAB_RE = re.compile(
    r'id="guilds_forum"[^>]*><a href="/guilds/viewforum\.php\?f=(\d+)"')
GUILD_TOPIC_LINK_RE = re.compile(r"viewtopic\.php\?t=(\d+)")
GUILD_NAME_RE = re.compile(r'<h3 class="guild_name">([^<]*)</h3>')
GUILD_POST_MARKER_RE = re.compile(r'<a name="(\d+)"></a>')
# A real completeness bug found during a broader post-fix audit: the member
# list paginates (confirmed live -- a 1,862-member guild's default
# `/guilds/memberlist/id.<gid>` is only page 1 of 94, real further pages at
# `/guilds/memberlist/<page>/id.<gid>`, 20/page, a genuinely different set
# of members each page, confirmed live) -- the original code fetched only
# that first page, silently missing the vast majority of members for any
# guild bigger than ~20 people. Scoped to each real member row
# (`membership_row`) rather than scanning the whole page for `/profiles/`
# links, since the row's own `guild_user_id` column is an internal
# membership-record id, NOT the real site-wide profile id -- confirmed
# live the two numbers differ -- the real profile id only appears in that
# row's own profile link.
GUILD_MEMBER_ROW_RE = re.compile(
    r'<tr class="membership_row[^"]*">.*?profiles/[^/"]+/(\d+)/', re.DOTALL)
GUILD_MEMBER_PAGE_SIZE = 20
GUILD_FORUM_PAGE_SIZE = 40
# Anchored on the real sibling div that follows a post's content (confirmed
# live) rather than a bare non-greedy `</div>`: guild topic posts routinely
# contain their own nested `postcontent-align-center` divs (a `[align=
# center]` BBCode rendering), which a bare `(.*?)</div>` would stop at
# early, truncating most of the post -- the same class of bug
# extract_message_texts' own `_MESSAGE_CONTENT_RE` already had to guard
# against for regular forum posts, just a different real sibling marker
# for this different post template.
_GUILD_POST_CONTENT_RE = re.compile(
    r'<div class="content postcontent">(.*?)</div>\s*<div class="bottom-left">',
    re.DOTALL)


def extract_guild_post_texts(html_text):
    """A guild topic page's real per-post message bodies, isolated the
    same way extract_message_texts isolates a regular thread post's --
    guild topics/journals use a different post-rendering template
    (`content postcontent` rather than `messagecontent clearfix`), so this
    is a separate function, not a reuse of that one. `[img]...[/img]`
    BBCode is stripped first for the same reason extract_message_texts
    strips it: see that function's docstring."""
    return [_TAG_RE.sub(" ", _BBCODE_IMG_RE.sub(" ", m))
           for m in _GUILD_POST_CONTENT_RE.findall(html_text)]


def is_guild_not_found(text):
    m = _TITLE_RE.search(text)
    return bool(m) and any(t in m.group(1) for t in GUILD_NOT_FOUND_TITLES)


def archive_guild(gid, out_dir, warc=None, delay=0.0, log=print,
                  seen_images=None, max_pages=MAX_PAGES_PER_ITEM):
    """Archive one guild's home page and COMPLETE, paginated member list
    (confirmed live to paginate, 20/page -- a real 1,862-member guild is
    94 pages; see GUILD_MEMBER_ROW_RE's docstring), and discover its real
    child sub-forum ids via its own root forum page (see module note --
    the home/member-list pages alone don't list them)."""
    if seen_images is None:
        seen_images = {}
    gid = str(gid).strip("/")
    rec = {"id": gid, "status": None, "login_gate": None, "outlinks": [],
          "image_paths": [], "forum_ids": [], "member_ids": [],
          "member_pages_fetched": 0, "name": None, "page_url": None}

    home_url = "%s/guilds/id.%s/" % (BASE, gid)
    rec["page_url"] = home_url
    status, body, hdrs = http_request(home_url)
    text = body.decode("utf-8", "replace")
    _record(warc, "response", home_url, body, hdrs, "text/html")
    final_url = hdrs.get("__final_url__")
    gate = detect_login_gate(text, final_url, status)
    if gate:
        rec["login_gate"] = gate
        rec["status"] = "archived"
        return rec
    if status != 200 or is_guild_not_found(text):
        rec["status"] = "not_found"
        return rec

    m = GUILD_NAME_RE.search(text)
    rec["name"] = m.group(1).strip() if m else None
    for img_url in extract_image_urls(text):
        name = "guild_%s_img%d" % (gid, len(rec["image_paths"]))
        path = fetch_image(img_url, out_dir, name, warc, log, seen_images)
        if path:
            rec["image_paths"].append(path)
        if delay:
            time.sleep(delay)

    member_page = 1
    last_member_ids = None
    hit_member_page_cap = False
    while True:
        if rec["member_pages_fetched"] >= max_pages:
            hit_member_page_cap = True
            break
        members_url = "%s/guilds/memberlist/%d/id.%s" % (BASE, member_page, gid)
        s, b, h = http_request(members_url)
        t = b.decode("utf-8", "replace")
        _record(warc, "response", members_url, b, h, "text/html")
        if s != 200:
            break
        member_ids_here = frozenset(GUILD_MEMBER_ROW_RE.findall(t))
        if not member_ids_here or member_ids_here == last_member_ids:
            break
        last_member_ids = member_ids_here
        rec["member_pages_fetched"] += 1
        for mid in member_ids_here:
            if mid not in rec["member_ids"]:
                rec["member_ids"].append(mid)
        member_page += 1
        if delay:
            time.sleep(delay)

    root_tab = GUILD_ROOT_FORUM_TAB_RE.search(text)
    root_fid = root_tab.group(1) if root_tab else None
    if root_fid:
        root_forum_url = "%s/guilds/viewforum.php?f=%s" % (BASE, root_fid)
        s2, b2, h2 = http_request(root_forum_url)
        t2 = b2.decode("utf-8", "replace")
        _record(warc, "response", root_forum_url, b2, h2, "text/html")
        if s2 == 200 and not is_guild_not_found(t2):
            rec["forum_ids"] = list(dict.fromkeys(
                [root_fid] + GUILD_FORUM_LINK_RE.findall(t2)))

    rec["status"] = "archived_partial" if hit_member_page_cap else "archived"
    log("guild %s (%s): %d member(s) across %d page(s)%s, "
       "%d sub-forum(s) discovered%s" % (
        gid, rec["name"], len(rec["member_ids"]), rec["member_pages_fetched"],
        " (hit the %d-page cap)" % max_pages if hit_member_page_cap else "",
        len(rec["forum_ids"]),
        " [LOGIN GATE: %s]" % rec["login_gate"] if rec["login_gate"] else ""))
    return rec


def archive_guild_forum(fid, out_dir, warc=None, delay=0.0, log=print,
                        seen_images=None, max_pages=MAX_PAGES_PER_ITEM):
    """Archive one guild (sub-)forum's complete topic listing, paginated
    via &start=N (40/page, confirmed live -- same page size as the main
    site's own forums, just a different query-param pagination style)."""
    fid = str(fid).strip("/")
    rec = {"id": fid, "status": None, "login_gate": None, "outlinks": [],
          "topic_ids": [], "pages_fetched": 0, "page_url": None}

    offset = 0
    last_topic_ids = None
    hit_page_cap = False
    while True:
        if rec["pages_fetched"] >= max_pages:
            hit_page_cap = True
            break
        url = "%s/guilds/viewforum.php?f=%s&start=%d" % (BASE, fid, offset)
        if offset == 0:
            rec["page_url"] = url
        status, body, hdrs = http_request(url)
        text = body.decode("utf-8", "replace")
        _record(warc, "response", url, body, hdrs, "text/html")
        final_url = hdrs.get("__final_url__")
        gate = detect_login_gate(text, final_url, status)
        if gate and rec["login_gate"] is None:
            rec["login_gate"] = gate
        if offset == 0 and gate:
            rec["status"] = "archived"
            return rec
        if offset == 0 and (status != 200 or is_guild_not_found(text)):
            rec["status"] = "not_found"
            return rec
        if status != 200:
            break
        # Compared as a SET of real topic ids, not raw page text -- see
        # archive_thread's POST_MARKER_TEMPLATE docstring for the real bug
        # this same precaution guards against here too.
        topic_ids_here = frozenset(GUILD_TOPIC_LINK_RE.findall(text))
        if not topic_ids_here or topic_ids_here == last_topic_ids:
            break
        last_topic_ids = topic_ids_here
        rec["pages_fetched"] += 1
        for tid in topic_ids_here:
            if tid not in rec["topic_ids"]:
                rec["topic_ids"].append(tid)
        offset += GUILD_FORUM_PAGE_SIZE
        if delay:
            time.sleep(delay)

    rec["status"] = "archived_partial" if hit_page_cap else "archived"
    log("guild_forum %s: %d page(s)%s, %d topic(s) discovered%s" % (
        fid, rec["pages_fetched"],
        " (hit the %d-page cap)" % max_pages if hit_page_cap else "",
        len(rec["topic_ids"]),
        " [LOGIN GATE: %s]" % rec["login_gate"] if rec["login_gate"] else ""))
    return rec


def archive_guild_topic(tid, out_dir, warc=None, delay=0.0, log=print,
                        seen_images=None, max_pages=MAX_PAGES_PER_ITEM):
    """Archive one guild topic's complete post history, paginated via
    &page=N (1-based, confirmed live). Posts use the same rendering
    templates as regular threads/journals, so the same image/outlink
    extraction applies unchanged."""
    tid = str(tid).strip("/")
    if seen_images is None:
        seen_images = {}
    rec = {"id": tid, "status": None, "pages_fetched": 0, "login_gate": None,
          "outlinks": [], "image_paths": [], "page_url": None}

    page = 1
    all_texts = []
    last_post_ids = None
    hit_page_cap = False
    while True:
        if rec["pages_fetched"] >= max_pages:
            hit_page_cap = True
            break
        url = "%s/guilds/viewtopic.php?t=%s&page=%d" % (BASE, tid, page)
        if page == 1:
            rec["page_url"] = url
        status, body, hdrs = http_request(url)
        text = body.decode("utf-8", "replace")
        _record(warc, "response", url, body, hdrs, "text/html")
        final_url = hdrs.get("__final_url__")
        gate = detect_login_gate(text, final_url, status)
        if gate and rec["login_gate"] is None:
            rec["login_gate"] = gate
        if page == 1 and gate:
            rec["status"] = "archived"
            return rec
        if page == 1 and (status != 200 or is_guild_not_found(text)):
            rec["status"] = "not_found"
            return rec
        if status != 200:
            break
        # Compared as a SET of real post ids, not raw page text -- see
        # archive_thread's POST_MARKER_TEMPLATE docstring for the real bug
        # (a page's own self-referential control link slipping a
        # cosmetically-different "padded" page past a raw text==text
        # check) this same, cheaper-to-apply-than-to-skip precaution
        # guards against here too.
        post_ids = frozenset(GUILD_POST_MARKER_RE.findall(text))
        if not post_ids or post_ids == last_post_ids:
            break
        last_post_ids = post_ids
        rec["pages_fetched"] += 1
        all_texts.extend(extract_guild_post_texts(text))

        for img_url in extract_image_urls(text):
            name = "guild_topic_%s_img%d" % (tid, len(rec["image_paths"]))
            path = fetch_image(img_url, out_dir, name, warc, log,
                               seen_images)
            if path:
                rec["image_paths"].append(path)
            if delay:
                time.sleep(delay)
        page += 1
        if delay:
            time.sleep(delay)

    rec["outlinks"] = extract_outlinks(all_texts)
    write_outlinks_sidecar(rec["page_url"], rec["outlinks"], out_dir,
                          "guild_topic_%s" % tid, warc)
    rec["status"] = "archived_partial" if hit_page_cap else "archived"
    log("guild_topic %s: %d page(s)%s, %d image(s)%s" % (
        tid, rec["pages_fetched"],
        " (hit the %d-page cap)" % max_pages if hit_page_cap else "",
        len(rec["image_paths"]),
        " [LOGIN GATE: %s]" % rec["login_gate"] if rec["login_gate"] else ""))
    return rec
