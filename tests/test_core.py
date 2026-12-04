#!/usr/bin/env python3
"""Unit tests for gaiacore.py (no network needed)."""
import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir))
import gaiacore
import warcutil
from warcutil import WarcWriter

FAKE_THREAD_PAGE_1 = """<html><body>
<div class="message"><div class="messagecontent clearfix">
<div class="post-directlink"><a href="/forum/x/y/t.555_1/#1" title="Post: 555_1 created on Fri">Post: 555_1</a></div>
<div class="content">First post see https://example.com/ref and [img]http://i97.photobucket.com/weird url.jpg[/img]</div>
</div></div></div>
<div class="message"><div class="messagecontent clearfix">
<div class="post-directlink"><a href="/forum/x/y/t.555_2/#2" title="Post: 555_2 created on Fri">Post: 555_2</a></div>
<div class="content">Second post</div>
</div></div></div>
<img src="https://graphics.gaiaonline.com/avatar1.png" />
</body></html>"""

# Same avatar as page 1 -- its SECOND fetch (on this, a different page)
# must produce a WARC `revisit` record, not a silent second download.
FAKE_THREAD_PAGE_2 = """<html><body>
<div class="message"><div class="messagecontent clearfix">
<div class="post-directlink"><a href="/forum/x/y/t.555_16/#16" title="Post: 555_16 created on Fri">Post: 555_16</a></div>
<div class="content">Sixteenth post, same poster</div>
</div></div></div>
<img src="https://graphics.gaiaonline.com/avatar1.png" />
</body></html>"""

FAKE_THREAD_PAGE_EMPTY = "<html><body>no posts here t.000_0</body></html>"

FAKE_NOT_FOUND = "<html><body>Oops, there's no page here! (error 404)</body></html>"

FAKE_FORUM_PAGE = """<html><body>
<table class="forum-list">
<a href="/forum/some-forum/topic-one/t.111">Topic One</a>
<a href="/forum/some-forum/topic-two/t.222">Topic Two</a>
</table>
</body></html>"""

FAKE_FORUM_PAGE_EMPTY = "<html><body><strong>No topics available</strong></body></html>"

FAKE_PROFILE_PAGE = """<html><body>
<div class="panel about_panel postcontent" id="id_about">
<h2 id="about_title">About</h2>
I like https://example.com/myart and gaming.
</div>
<div class="panel" id="id_other">other stuff https://ads.example/track</div>
<img src="https://graphics.gaiaonline.com/avatar2.png" />
</body></html>"""


def _fake_response(status, body, extra_headers=None):
    if isinstance(body, str):
        body = body.encode("utf-8")
    hdrs = {"__raw_head__": b"HTTP/1.1 %d X\r\n\r\n" % status,
           "__request_line__": "GET / HTTP/1.1",
           "__request_headers__": [("Host", "www.gaiaonline.com")],
           "__ip__": "127.0.0.1", "__final_url__": None}
    if extra_headers:
        hdrs.update(extra_headers)
    return status, body, hdrs


def test_extract_message_texts_isolates_post_bodies():
    texts = gaiacore.extract_message_texts(FAKE_THREAD_PAGE_1)
    assert len(texts) == 2
    assert "First post" in texts[0]
    assert "Second post" in texts[1]
    print("test_core: extract_message_texts isolates real post bodies "
          "from page chrome")


def test_extract_outlinks_from_message_texts_only():
    texts = gaiacore.extract_message_texts(FAKE_THREAD_PAGE_1)
    outlinks = gaiacore.extract_outlinks(texts)
    assert outlinks == ["https://example.com/ref"]
    print("test_core: outlinks come only from real post text, not page "
          "chrome, and [img] BBCode blocks (already captured as images) "
          "don't leak in as broken outlinks")


def test_extract_outlinks_survives_an_unparseable_url_shaped_string():
    """A real, confirmed live crash found on this warrior family's
    newsmth-grab sibling: some real free text produces a URL-shaped
    substring urlsplit() raises ValueError on ('Invalid IPv6 URL')
    instead of just finding no hostname -- this must never abort
    extraction of the other, real outlinks in the same text."""
    outlinks = gaiacore.extract_outlinks(
        ["bad http://example.com·[FROM: 1.2.3.4] but good https://real.example/x"])
    assert outlinks == ["https://real.example/x"]
    print("test_core: extract_outlinks skips a URL-shaped string urlsplit "
          "can't parse, instead of crashing the whole extraction")


def test_extract_about_text():
    about = gaiacore.extract_about_text(FAKE_PROFILE_PAGE)
    assert "I like" in about
    assert "other stuff" not in about
    print("test_core: extract_about_text isolates the About panel from "
          "other profile panels")


# A real, confirmed case (t.63749529_5, Aug 2010): some post templates
# (Gaia's simpler "speech_bubble say" announcement style) skip BBCode
# parsing entirely, so [img]url[/img] is never turned into a real <img>
# tag -- it just sits in the page as plain, readable text.
FAKE_UNRENDERED_SIG_POST = """<html><body>
<div class="speech_bubble say"><div class="content">
[URL=http://www.mybannermaker.com][img]http://i.imgur.com/JJ0Mz.gif[/img][/URL]
i tried to put this in my sig but it wouldnt work</div></div>
<div class="content">[img]Image[/img] just a BBCode-syntax example, not a URL</div>
</body></html>"""


def test_extract_image_urls_catches_leaked_bbcode():
    urls = gaiacore.extract_image_urls(FAKE_UNRENDERED_SIG_POST)
    assert "http://i.imgur.com/JJ0Mz.gif" in urls
    # A literal BBCode syntax example with no real URL must not be treated
    # as an image to fetch.
    assert not any("Image" in u for u in urls)
    print("test_core: extract_image_urls also catches [img]url[/img] BBCode "
          "a post template left as plain unrendered text")


def test_fetch_image_falls_back_to_wayback_machine():
    """Photobucket (and other now-defunct free image hosts common in old
    signatures) blanket-deny every direct hotlink fetch today -- confirmed
    live, see module docstring. fetch_image must recover the real bytes
    from the Wayback Machine when that happens, rather than just giving up."""
    calls = []

    def fake_http_request(url, method="GET", **kw):
        calls.append(url)
        if url.startswith("https://archive.org/wayback/available"):
            import json
            return _fake_response(200, json.dumps({
                "archived_snapshots": {"closest": {
                    "status": "200", "available": True,
                    "timestamp": "20160101000000",
                    "url": "http://web.archive.org/web/20160101000000/"
                          "http://i97.photobucket.com/dead.jpg"}}}))
        if "web.archive.org" in url:
            return _fake_response(200, b"\xff\xd8\xff-fake-jpeg-bytes",
                                  {"Content-Type": "image/jpeg"})
        # The live host itself: a flat deny, same shape as Photobucket's
        # real response today.
        return _fake_response(403, b"<Error><Code>AccessDenied</Code></Error>",
                              {"Content-Type": "application/xml"})

    real = gaiacore.http_request
    gaiacore.http_request = fake_http_request
    tmp = tempfile.mkdtemp()
    try:
        path = gaiacore.fetch_image("http://i97.photobucket.com/dead.jpg",
                                    tmp, "recovered", warc=None,
                                    log=lambda *_: None)
    finally:
        gaiacore.http_request = real
    assert path is not None
    assert path.endswith(".jpg")
    with open(path, "rb") as fh:
        assert fh.read() == b"\xff\xd8\xff-fake-jpeg-bytes"
    assert any(c.startswith("https://archive.org/wayback/available")
              for c in calls)
    print("test_core: fetch_image recovers the real bytes from the Wayback "
          "Machine when the live host flatly denies the fetch")


def test_fetch_image_dedup_recognizes_a_raw_unencoded_repeat():
    """A real audit-found bug: the seen_images dedup check used to run
    BEFORE the raw-space URL-encoding fix, but storage happened after --
    so the exact same raw, unencoded URL (the normal case; it's extracted
    identically from the HTML every time it appears) was checked against a
    dict keyed by the post-encoding form, and could never match. The image
    still got captured correctly, it just silently never got the
    `revisit` record a real repeat should -- confirmed here by fetching
    the SAME raw-with-a-space URL twice and checking a second real fetch
    did not happen."""
    calls = []

    def fake_http_request(url, method="GET", **kw):
        calls.append(url)
        return _fake_response(200, b"\xff\xd8\xff-jpeg-bytes",
                              {"Content-Type": "image/jpeg"})

    real = gaiacore.http_request
    gaiacore.http_request = fake_http_request
    tmp = tempfile.mkdtemp()
    seen = {}
    raw_url = "http://i97.photobucket.com/Formatting Edits/foo.png"
    # A real WarcWriter, not warc=None: dedup bookkeeping is keyed off the
    # record id _record() returns, which is always None without a real
    # warc, so warc=None would trivially (and uninterestingly) never
    # dedupe anything regardless of this test's own fix.
    warc_path = os.path.join(tmp, "test.warc.gz")
    warc = WarcWriter(warc_path, compress="gzip")
    try:
        path1 = gaiacore.fetch_image(raw_url, tmp, "first", warc=warc,
                                     log=lambda *_: None, seen_images=seen)
        path2 = gaiacore.fetch_image(raw_url, tmp, "second", warc=warc,
                                     log=lambda *_: None, seen_images=seen)
    finally:
        gaiacore.http_request = real
        warc.close()
    assert path1 is not None
    # The second call is a real duplicate and must not trigger a second
    # live fetch -- only one real HTTP request to the image itself.
    assert path2 is None
    assert len(calls) == 1
    print("test_core: fetch_image recognizes a second occurrence of the "
          "same raw, unencoded (space-containing) URL as a real duplicate")


FAKE_REAL_LOGIN_GATE_PAGE = """<html><head>
<title>Log In | Gaia Online</title></head><body>
<h2 class="headline-log-in loginheader"><span>Whoops! You must log in or
sign up.</span></h2>
<p>To access this part of the site, you must be a Gaia member.</p>
</body></html>"""


def test_detect_login_gate():
    assert gaiacore.detect_login_gate(
        "You must be logged in to view this forum.", None)
    assert gaiacore.detect_login_gate(
        "ok", "https://www.gaiaonline.com/login/?next=/forum/")
    # The real, confirmed gate found live sampling the thread-id space:
    # HTTP 401 with this exact page -- must be caught by status alone,
    # since an operator shouldn't have to rely on exact wording matching
    # forever if Gaia ever rewords the page.
    assert gaiacore.detect_login_gate("anything at all", None, status=401)
    assert gaiacore.detect_login_gate(FAKE_REAL_LOGIN_GATE_PAGE, None,
                                      status=401)
    assert gaiacore.detect_login_gate("Please log in before trying to post.",
                                      None) is None
    assert gaiacore.detect_login_gate("perfectly normal page", None,
                                      status=200) is None
    print("test_core: detect_login_gate recognizes explicit gate text, a "
          "login-page redirect, AND the real confirmed HTTP 401 gate "
          "status, and does not false-positive on the ordinary 'log in "
          "to post' notice every forum shows")


def test_archive_thread_login_gate_not_misreported_as_not_found():
    """The critical case: a real login-gated thread returns HTTP 401 on
    its very first page -- this must be reported as a detected gate, NOT
    silently misclassified as a deleted/nonexistent thread, which would
    defeat the entire point of checking for this at all."""
    def fake_http_request(url, method="GET", **kw):
        return _fake_response(401, FAKE_REAL_LOGIN_GATE_PAGE)

    real = gaiacore.http_request
    gaiacore.http_request = fake_http_request
    try:
        rec = gaiacore.archive_thread("/forum/x/y/t.999", tempfile.mkdtemp(),
                                      warc=None, delay=0, log=lambda *_: None)
    finally:
        gaiacore.http_request = real
    assert rec["status"] == "archived"
    assert rec["login_gate"] is not None
    assert "401" in rec["login_gate"]
    print("test_core: a real login-gated thread (HTTP 401) is reported as "
          "a detected gate, not misclassified as not_found")


def test_archive_thread_accepts_bare_id():
    """A bare numeric id (what the sequential-sweep seeder hands the
    pipeline) resolves to the same real URL shape as a full slug path --
    confirmed live that /forum/t.<id>_<offset>/ with no slug at all
    301-redirects to the canonical URL exactly like the full path does."""
    seen_urls = []

    def fake_http_request(url, method="GET", **kw):
        seen_urls.append(url)
        if url.endswith("t.555_1/"):
            return _fake_response(200, FAKE_THREAD_PAGE_1)
        return _fake_response(200, FAKE_THREAD_PAGE_EMPTY)

    real = gaiacore.http_request
    gaiacore.http_request = fake_http_request
    try:
        rec = gaiacore.archive_thread("555", tempfile.mkdtemp(), warc=None,
                                      delay=0, log=lambda *_: None)
    finally:
        gaiacore.http_request = real
    assert rec["status"] == "archived"
    assert seen_urls[0] == "https://www.gaiaonline.com/forum/t.555_1/"
    print("test_core: archive_thread accepts a bare numeric thread id, "
          "the same way the real site's /forum/t.<id>/ redirect does")


def test_archive_thread_success():
    def fake_http_request(url, method="GET", **kw):
        if "_1/" in url:
            return _fake_response(200, FAKE_THREAD_PAGE_1)
        return _fake_response(200, FAKE_THREAD_PAGE_EMPTY)

    real = gaiacore.http_request
    gaiacore.http_request = fake_http_request
    tmp = tempfile.mkdtemp()
    try:
        rec = gaiacore.archive_thread("/forum/x/y/t.555", tmp, warc=None,
                                      delay=0, log=lambda *_: None)
    finally:
        gaiacore.http_request = real
    assert rec["status"] == "archived"
    assert rec["pages_fetched"] == 1
    assert rec["outlinks"] == ["https://example.com/ref"]
    # The real <img src> avatar, AND the un-rendered [img]...[/img] BBCode
    # text in the same post (see test_extract_image_urls_catches_leaked_bbcode)
    # -- both are real fetch targets.
    assert len(rec["image_paths"]) == 2
    print("test_core: archive_thread fetches a thread and stops at the "
          "first page with no new post markers, without over-counting "
          "that empty page as fetched")


def test_archive_thread_stops_on_same_post_ids_despite_cosmetic_differences():
    """A real, confirmed bug: a page's own "show all images" link embeds
    the current OFFSET, so a genuinely-identical "padded" past-the-end
    page is NOT byte-identical to the one before it -- a raw text
    comparison never caught this, so a short real thread (confirmed live,
    id 51706750, truly 2 posts) ran all the way to max_pages, re-fetching
    the same 2 posts hundreds of times. Comparing the real post-id SET
    catches it regardless of what else differs on the page."""
    def fake_http_request(url, method="GET", **kw):
        offset = int(url.rstrip("/").rsplit("_", 1)[-1])
        # Same two real posts every time, but a cosmetically different
        # page each call (the "offset" embedded elsewhere, like the real
        # show-all-images link) -- this must NOT look like a new page.
        page = FAKE_THREAD_PAGE_1 + ("<!-- offset=%d -->" % offset)
        return _fake_response(200, page)

    real = gaiacore.http_request
    gaiacore.http_request = fake_http_request
    try:
        rec = gaiacore.archive_thread("/forum/x/y/t.555", tempfile.mkdtemp(),
                                      warc=None, delay=0, log=lambda *_: None,
                                      max_pages=50)
    finally:
        gaiacore.http_request = real
    assert rec["status"] == "archived"
    assert rec["pages_fetched"] == 1
    print("test_core: archive_thread stops on the real post-id set "
          "repeating, not a raw text comparison a cosmetically-varying "
          "'padded' page can slip past")


def test_archive_thread_not_found():
    def fake_http_request(url, method="GET", **kw):
        return _fake_response(200, FAKE_NOT_FOUND)

    real = gaiacore.http_request
    gaiacore.http_request = fake_http_request
    try:
        rec = gaiacore.archive_thread("/forum/x/y/t.999", tempfile.mkdtemp(),
                                      warc=None, delay=0, log=lambda *_: None)
    finally:
        gaiacore.http_request = real
    assert rec["status"] == "not_found"
    print("test_core: archive_thread recognizes the real 404 page text")


def test_archive_thread_page_cap():
    calls = []

    def fake_http_request(url, method="GET", **kw):
        calls.append(url)
        # Genuinely NEW real post ids every call (a thread that genuinely
        # never ends) -- merely-cosmetically-different content with the
        # SAME real post ids (e.g. only a trailing HTML comment differing)
        # must trip the same-post-ids stop instead, not reach the page cap
        # this test means to exercise: see POST_MARKER_TEMPLATE's docstring
        # for the real bug this distinction was added to fix.
        n = len(calls)
        page = ('<html><body><div class="post-directlink">'
               '<a title="Post: 555_%d created on Fri">Post: 555_%d</a>'
               '</div></body></html>' % (n, n))
        return _fake_response(200, page)

    real = gaiacore.http_request
    gaiacore.http_request = fake_http_request
    try:
        rec = gaiacore.archive_thread("/forum/x/y/t.555", tempfile.mkdtemp(),
                                      warc=None, delay=0, log=lambda *_: None,
                                      max_pages=3)
    finally:
        gaiacore.http_request = real
    assert rec["status"] == "archived_partial"
    assert rec["pages_fetched"] == 3
    print("test_core: a thread that never stops on its own is marked "
          "'archived_partial' at the stated page cap, not silently "
          "truncated and called 'archived'")


def test_archive_forum_success_and_thread_discovery():
    def fake_http_request(url, method="GET", **kw):
        if "sequence=1" in url or "sequence=1&" in url:
            return _fake_response(200, FAKE_FORUM_PAGE)
        return _fake_response(200, FAKE_FORUM_PAGE_EMPTY)

    real = gaiacore.http_request
    gaiacore.http_request = fake_http_request
    try:
        rec = gaiacore.archive_forum("/forum/some-forum/f.42", tempfile.mkdtemp(),
                                     warc=None, delay=0, log=lambda *_: None)
    finally:
        gaiacore.http_request = real
    assert rec["status"] == "archived"
    # Order within one page isn't guaranteed (discovered via a set, to
    # make the past-the-end-page check robust -- see POST_MARKER_TEMPLATE's
    # docstring), only which paths are found.
    assert set(rec["thread_paths"]) == {
        "/forum/some-forum/topic-one/t.111",
        "/forum/some-forum/topic-two/t.222",
    }
    print("test_core: archive_forum discovers thread paths from its "
          "topic listing and stops at 'No topics available'")


def test_archive_profile_success():
    def fake_http_request(url, method="GET", **kw):
        if "mode=comments" in url:
            return _fake_response(
                200, '<html><img src="https://graphics.gaiaonline.com/'
                    'commenter_avatar.png" />comments ok</html>')
        if "mode=" in url:
            return _fake_response(200, "<html>sub-page ok</html>")
        return _fake_response(200, FAKE_PROFILE_PAGE)

    real = gaiacore.http_request
    gaiacore.http_request = fake_http_request
    tmp = tempfile.mkdtemp()
    try:
        rec = gaiacore.archive_profile("/profiles/x/1", tmp,
                                       warc=None, delay=0, log=lambda *_: None)
    finally:
        gaiacore.http_request = real
    assert rec["status"] == "archived"
    assert rec["has_comments_page"] is True
    assert rec["has_friends_page"] is True
    assert rec["outlinks"] == ["https://example.com/myart"]
    # The main page's own avatar image, PLUS the comments sub-page's real
    # embedded commenter-avatar image -- previously only the sub-page's
    # raw HTML was saved, never the image bytes it references.
    assert len(rec["image_paths"]) == 2
    print("test_core: archive_profile fetches the main page plus the real "
          "comments/friends sub-pages, only scans the About panel for "
          "outlinks, and also fetches images embedded in the "
          "comments/friends sub-pages themselves")


FAKE_PROFILE_GENERAL_ERROR_PAGE = (
    "<html><head><title>General Error | Gaia Online</title></head>"
    "<body></body></html>")


def test_archive_profile_not_found_for_invalid_id():
    """Confirmed live: /profiles/<id>/ for a nonexistent id ALSO returns a
    plain HTTP 200 -- a generic "General Error" page, not the clean
    "no page here"/"error 404" text is_not_found() looks for. Without
    this, every nonexistent profile id in the entire id space would have
    been wrongly archived instead of marked not_found."""
    def fake_http_request(url, method="GET", **kw):
        return _fake_response(200, FAKE_PROFILE_GENERAL_ERROR_PAGE)

    real = gaiacore.http_request
    gaiacore.http_request = fake_http_request
    try:
        rec = gaiacore.archive_profile("999999999999", tempfile.mkdtemp(),
                                       warc=None, delay=0, log=lambda *_: None)
    finally:
        gaiacore.http_request = real
    assert rec["status"] == "not_found"
    print("test_core: archive_profile recognizes the real 'General Error' "
          "not-found page, not just a 404 status or the generic "
          "'no page here' text")


FAKE_TANK_PAGE = """<html><body id="tank">
<img class="avatarImage" src="https://a1cdn.gaiaonline.com/dress-up/commenter.gif" />
<div id="comment_list">
<li><div class="comment_item_head"></div>
<div class="comment_item_body">
<div class="comment_item_detail">
<a class="name" href="#">NumbOfWhy</a>
<div class="date">2024-08-25</div>
</div>
<div class="comment_item_text">NOW check https://example.com/fish</div>
</div></li>
</body></html>"""

FAKE_TANK_PAGE_2 = """<html><body id="tank">
<div id="comment_list">
<li><div class="comment_item_head"></div>
<div class="comment_item_body">
<div class="comment_item_detail">
<a class="name" href="#">Someone</a>
<div class="date">2024-08-26</div>
</div>
<div class="comment_item_text">page two comment</div>
</div></li>
</body></html>"""

FAKE_TANK_PAGE_EMPTY = '<html><body id="tank"><div id="comment_list"></div></body></html>'

FAKE_TANK_INVALID_USER_PAGE = "<html><head><title>Gaia Online</title></head><body>no tank markers here</body></html>"


def test_extract_tank_comments():
    comments = gaiacore.extract_tank_comments(FAKE_TANK_PAGE)
    assert len(comments) == 1
    assert comments[0]["author"] == "NumbOfWhy"
    assert comments[0]["date"] == "2024-08-25"
    assert "NOW check" in comments[0]["text"]
    print("test_core: extract_tank_comments reads real, dated, "
          "user-authored comments off an aquarium tank page")


def test_archive_aquarium_success():
    def fake_http_request(url, method="GET", **kw):
        if url.endswith("FishTank.swf"):
            return _fake_response(
                200, b"CWS fake swf bytes",
                {"Content-Type": "application/x-shockwave-flash"})
        if url.endswith("/2"):
            return _fake_response(200, FAKE_TANK_PAGE_2)
        if url.endswith("/3"):
            return _fake_response(200, FAKE_TANK_PAGE_EMPTY)
        return _fake_response(200, FAKE_TANK_PAGE)

    real = gaiacore.http_request
    gaiacore.http_request = fake_http_request
    tmp = tempfile.mkdtemp()
    try:
        rec = gaiacore.archive_aquarium("30746229", tmp, warc=None, delay=0,
                                        log=lambda *_: None)
    finally:
        gaiacore.http_request = real
    assert rec["status"] == "archived"
    # Both comment pages -- confirmed live that tank comments really do
    # paginate (unlike a forum/thread's own past-the-end page, a second
    # tank comment page is real and distinct, not a repeat).
    assert rec["pages_fetched"] == 2
    assert len(rec["comments"]) == 2
    assert rec["outlinks"] == ["https://example.com/fish"]
    assert rec["swf_path"] is not None
    assert os.path.exists(rec["swf_path"])
    # A commenter's avatar thumbnail is a real embedded image on this page
    # (confirmed live) -- previously not fetched at all, only the SWF was.
    assert len(rec["image_paths"]) == 1
    print("test_core: archive_aquarium fetches every comment page, its "
          "real comments, commenter avatar images, and the shared "
          "FishTank.swf movie")


def test_archive_aquarium_not_found_for_invalid_user():
    """Confirmed live: /tank/<id>/ returns a plain HTTP 200 for ANY id at
    all -- an invalid id is served the generic site homepage under the
    same URL, not a distinct 404. Without checking for the real tank
    page's own markers, every nonexistent id would be wrongly archived."""
    def fake_http_request(url, method="GET", **kw):
        return _fake_response(200, FAKE_TANK_INVALID_USER_PAGE)

    real = gaiacore.http_request
    gaiacore.http_request = fake_http_request
    try:
        rec = gaiacore.archive_aquarium("999999999999", tempfile.mkdtemp(),
                                        warc=None, delay=0,
                                        log=lambda *_: None)
    finally:
        gaiacore.http_request = real
    assert rec["status"] == "not_found"
    print("test_core: archive_aquarium recognizes an invalid user id's "
          "homepage-fallback response as not_found, not archived")


def test_archive_aquarium_login_gate():
    def fake_http_request(url, method="GET", **kw):
        return _fake_response(401, FAKE_REAL_LOGIN_GATE_PAGE)

    real = gaiacore.http_request
    gaiacore.http_request = fake_http_request
    try:
        rec = gaiacore.archive_aquarium("999", tempfile.mkdtemp(), warc=None,
                                        delay=0, log=lambda *_: None)
    finally:
        gaiacore.http_request = real
    assert rec["status"] == "archived"
    assert rec["login_gate"] is not None
    print("test_core: archive_aquarium detects the same real login gate "
          "as threads/forums/profiles")


FAKE_JOURNAL_ARCHIVE_PAGE = """<html><head><title>Archive Listing | Gaia Journals | Gaia Online</title></head><body>
<a href="/journal/?mode=view&post_id=111&u=42">entry one</a>
<a href="/journal/?mode=view&post_id=222&u=42">entry two</a>
</body></html>"""

FAKE_JOURNAL_ENTRY_PAGE = """<html><body>
<div class="post-headline"></div>
<div class="post-body postcontent">hello see https://example.com/journal and
<img src="https://graphics.gaiaonline.com/journalpic.png" /></div>
<div class="bottom-left"></div>
</body></html>"""

FAKE_JOURNAL_NOT_FOUND_PAGE = (
    "<html><head><title>Welcome to Gaia Journals | Gaia Journals | "
    "Gaia Online</title></head><body></body></html>")


def test_archive_journal_success():
    def fake_http_request(url, method="GET", **kw):
        if "mode=archive" in url:
            return _fake_response(200, FAKE_JOURNAL_ARCHIVE_PAGE)
        return _fake_response(200, FAKE_JOURNAL_ENTRY_PAGE)

    real = gaiacore.http_request
    gaiacore.http_request = fake_http_request
    tmp = tempfile.mkdtemp()
    try:
        rec = gaiacore.archive_journal("42", tmp, warc=None, delay=0,
                                       log=lambda *_: None)
    finally:
        gaiacore.http_request = real
    assert rec["status"] == "archived"
    assert rec["entries"] == ["111", "222"]
    assert len(rec["image_paths"]) == 2
    assert rec["outlinks"] == ["https://example.com/journal"]
    print("test_core: archive_journal discovers every entry via the real "
          "archive listing and fetches each entry's text and images")


def test_archive_journal_not_found():
    def fake_http_request(url, method="GET", **kw):
        return _fake_response(200, FAKE_JOURNAL_NOT_FOUND_PAGE)

    real = gaiacore.http_request
    gaiacore.http_request = fake_http_request
    try:
        rec = gaiacore.archive_journal("1", tempfile.mkdtemp(), warc=None,
                                       delay=0, log=lambda *_: None)
    finally:
        gaiacore.http_request = real
    assert rec["status"] == "not_found"
    print("test_core: archive_journal recognizes a user with no journal "
          "(the generic landing page, not the real Archive Listing title)")


FAKE_GUILD_HOME_PAGE = """<html><head><title>peasant guild (3 users) | Gaia Guilds | Gaia Online</title></head><body>
<div id="guilds_forum" class="tab "><a href="/guilds/viewforum.php?f=9001" class="link " >View Forum</a></div>
<h3 class="guild_name">peasant guild</h3>
<img src="https://graphics.gaiaonline.com/images/guilds/bnr_default.gif" alt="banner" />
</body></html>"""

def _fake_member_row(gid, uid):
    return ('<tr class="membership_row even "><td class=\'guild_user_id\'>%s'
           '</td><td class="guild_username"><a href='
           '"https://www.gaiaonline.com/profiles/x/%s/">X</a></td></tr>'
           % (gid, uid))

# Page 1: two real members. Page 2: the SAME two members repeated (Gaia
# pads a past-the-end page rather than showing it empty -- confirmed live,
# see the module docstring's note on a real guild's member list pagination).
FAKE_GUILD_MEMBERS_PAGE_1 = ("<html><body>" + _fake_member_row("1", "501")
                             + _fake_member_row("2", "502") + "</body></html>")
FAKE_GUILD_MEMBERS_PAGE_2 = FAKE_GUILD_MEMBERS_PAGE_1

FAKE_GUILD_ROOT_FORUM_PAGE = """<html><head><title>peasant guild | First Page | View Forum | Gaia Online</title></head><body>
<a href="/guilds/viewforum.php?f=9002">Child Forum</a>
</body></html>"""

FAKE_GUILD_NOT_FOUND_PAGE = "<html><head><title>Oops! | Gaia Online</title></head><body></body></html>"

FAKE_GUILD_FORUM_PAGE = """<html><head><title>Child Forum | First Page | View Forum | Gaia Online</title></head><body>
<a href="/guilds/viewtopic.php?t=555">A topic</a>
<a href="/guilds/viewtopic.php?t=777">Another topic</a>
</body></html>"""

FAKE_GUILD_FORUM_PAGE_EMPTY = "<html><head><title>Child Forum | Gaia Online</title></head><body>no topics here</body></html>"

FAKE_GUILD_TOPIC_PAGE_1 = """<html><body>
<a name="900001"></a>
<div class="speech_bubble say"><div class="top-left"></div><div class="top-right"></div>
<div class="content postcontent">first post see https://example.com/guildtopic</div>
<div class="bottom-left"></div><div class="bottom-right"></div><div class="tail"></div></div>
<img src="https://graphics.gaiaonline.com/guildpost.png" />
</body></html>"""

FAKE_GUILD_TOPIC_PAGE_EMPTY = "<html><body>no posts</body></html>"

FAKE_GUILD_NOT_FOUND_TOPIC_PAGE = "<html><head><title>Database Error | Gaia Online</title></head><body></body></html>"


def test_is_guild_not_found():
    assert gaiacore.is_guild_not_found(FAKE_GUILD_NOT_FOUND_PAGE)
    assert gaiacore.is_guild_not_found(FAKE_GUILD_NOT_FOUND_TOPIC_PAGE)
    assert not gaiacore.is_guild_not_found(FAKE_GUILD_HOME_PAGE)
    print("test_core: is_guild_not_found recognizes this legacy "
          "subsystem's several different real not-found page titles")


def test_archive_guild_success():
    def fake_http_request(url, method="GET", **kw):
        if "id.42" in url and "memberlist" not in url:
            return _fake_response(200, FAKE_GUILD_HOME_PAGE)
        if "memberlist/1/" in url:
            return _fake_response(200, FAKE_GUILD_MEMBERS_PAGE_1)
        if "memberlist/2/" in url:
            return _fake_response(200, FAKE_GUILD_MEMBERS_PAGE_2)
        if "f=9001" in url:
            return _fake_response(200, FAKE_GUILD_ROOT_FORUM_PAGE)
        return _fake_response(200, FAKE_GUILD_NOT_FOUND_PAGE)

    real = gaiacore.http_request
    gaiacore.http_request = fake_http_request
    tmp = tempfile.mkdtemp()
    try:
        rec = gaiacore.archive_guild("42", tmp, warc=None, delay=0,
                                     log=lambda *_: None)
    finally:
        gaiacore.http_request = real
    assert rec["status"] == "archived"
    assert rec["name"] == "peasant guild"
    # The real root forum tab id (9001), found via the home page's own
    # "View Forum" tab -- NOT the guild id itself (see module docstring:
    # these are confirmed-live to often differ) -- plus the child forum id
    # (9002) discovered on that root forum's own page.
    assert rec["forum_ids"] == ["9001", "9002"]
    assert len(rec["image_paths"]) == 1
    # A real completeness bug an audit found: the member list paginates
    # (confirmed live) -- the original code only ever fetched page 1. Page
    # 2 here is a deliberate exact repeat of page 1 (the real site's own
    # past-the-end padding behavior), so this also exercises the same
    # same-ids-as-last-page stop condition used for threads/topics/forums.
    assert set(rec["member_ids"]) == {"501", "502"}
    assert rec["member_pages_fetched"] == 1
    print("test_core: archive_guild finds the real root forum id via the "
          "home page's own tab link (not assumed equal to the guild id), "
          "and discovers its child forum ids")


def test_archive_guild_forum_success():
    def fake_http_request(url, method="GET", **kw):
        if "start=0" in url:
            return _fake_response(200, FAKE_GUILD_FORUM_PAGE)
        return _fake_response(200, FAKE_GUILD_FORUM_PAGE_EMPTY)

    real = gaiacore.http_request
    gaiacore.http_request = fake_http_request
    try:
        rec = gaiacore.archive_guild_forum("9001", tempfile.mkdtemp(),
                                           warc=None, delay=0,
                                           log=lambda *_: None)
    finally:
        gaiacore.http_request = real
    assert rec["status"] == "archived"
    assert rec["pages_fetched"] == 1
    # Order isn't guaranteed (discovered via a set, to make the past-the-
    # end-page check robust -- see POST_MARKER_TEMPLATE's docstring), only
    # which topic ids are found.
    assert set(rec["topic_ids"]) == {"555", "777"}
    print("test_core: archive_guild_forum discovers topic ids and stops "
          "at the first page with none")


def test_archive_guild_topic_success():
    def fake_http_request(url, method="GET", **kw):
        if "page=1" in url:
            return _fake_response(200, FAKE_GUILD_TOPIC_PAGE_1)
        return _fake_response(200, FAKE_GUILD_TOPIC_PAGE_EMPTY)

    real = gaiacore.http_request
    gaiacore.http_request = fake_http_request
    tmp = tempfile.mkdtemp()
    try:
        rec = gaiacore.archive_guild_topic("555", tmp, warc=None, delay=0,
                                           log=lambda *_: None)
    finally:
        gaiacore.http_request = real
    assert rec["status"] == "archived"
    assert rec["pages_fetched"] == 1
    assert len(rec["image_paths"]) == 1
    assert rec["outlinks"] == ["https://example.com/guildtopic"]
    print("test_core: archive_guild_topic fetches posts and images using "
          "its own (different-template) post-content extraction")


def test_archive_guild_topic_not_found():
    def fake_http_request(url, method="GET", **kw):
        return _fake_response(200, FAKE_GUILD_NOT_FOUND_TOPIC_PAGE)

    real = gaiacore.http_request
    gaiacore.http_request = fake_http_request
    try:
        rec = gaiacore.archive_guild_topic("1", tempfile.mkdtemp(),
                                           warc=None, delay=0,
                                           log=lambda *_: None)
    finally:
        gaiacore.http_request = real
    assert rec["status"] == "not_found"
    print("test_core: archive_guild_topic recognizes this subsystem's own "
          "'Database Error' not-found title")


def test_warc_output_shape():
    def fake_http_request(url, method="GET", **kw):
        if "_1/" in url:
            return _fake_response(200, FAKE_THREAD_PAGE_1)
        if "_16/" in url:
            return _fake_response(200, FAKE_THREAD_PAGE_2)
        return _fake_response(200, FAKE_THREAD_PAGE_EMPTY)

    real = gaiacore.http_request
    gaiacore.http_request = fake_http_request
    tmp = tempfile.mkdtemp()
    warc_path = os.path.join(tmp, "test.warc.gz")
    warc = WarcWriter(warc_path, compress="gzip")
    try:
        gaiacore.archive_thread("/forum/x/y/t.555", tmp, warc=warc, delay=0,
                                log=lambda *_: None)
    finally:
        gaiacore.http_request = real
        warc.close()

    import re as _re
    records = list(warcutil.read_records(warc_path))
    types = [_re.search(r"WARC-Type:\s*(\S+)", r[0]).group(1) for r in records]
    # warcinfo, page1 response/request, page2(empty) response/request,
    # 1 image response/request, 1 revisit (deduped second avatar),
    # 1 outlinks resource
    assert types.count("warcinfo") == 1
    assert types.count("revisit") == 1
    assert "resource" in types
    print("test_core: archive_thread's WARC output includes a revisit "
          "record for the deduped repeated image and an outlinks resource")


def main():
    test_extract_message_texts_isolates_post_bodies()
    test_extract_outlinks_from_message_texts_only()
    test_extract_outlinks_survives_an_unparseable_url_shaped_string()
    test_extract_about_text()
    test_extract_image_urls_catches_leaked_bbcode()
    test_fetch_image_falls_back_to_wayback_machine()
    test_fetch_image_dedup_recognizes_a_raw_unencoded_repeat()
    test_detect_login_gate()
    test_archive_thread_login_gate_not_misreported_as_not_found()
    test_extract_tank_comments()
    test_archive_aquarium_success()
    test_archive_aquarium_not_found_for_invalid_user()
    test_archive_aquarium_login_gate()
    test_archive_journal_success()
    test_archive_journal_not_found()
    test_is_guild_not_found()
    test_archive_guild_success()
    test_archive_guild_forum_success()
    test_archive_guild_topic_success()
    test_archive_guild_topic_not_found()
    test_archive_thread_accepts_bare_id()
    test_archive_thread_success()
    test_archive_thread_stops_on_same_post_ids_despite_cosmetic_differences()
    test_archive_thread_not_found()
    test_archive_thread_page_cap()
    test_archive_forum_success_and_thread_discovery()
    test_archive_profile_success()
    test_archive_profile_not_found_for_invalid_id()
    test_warc_output_shape()
    print("test_core: all assertions passed")




def test_ssrf_blocks_reserved_ips():
    for bad_url in ("http://127.0.0.1/x.png", "http://169.254.169.254/latest/meta-data/",
                    "http://192.168.1.1/a.png", "http://localhost/img.jpg"):
        try:
            gaiacore._check_public_url(bad_url)
            raise AssertionError("SSRF allowed: %s" % bad_url)
        except ValueError:
            pass
    print("test_core: SSRF guard blocks reserved IPs and localhost")

if __name__ == "__main__":
    test_ssrf_blocks_reserved_ips()
    main()
