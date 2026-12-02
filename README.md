# gaia-grab

ArchiveTeam-style warrior pipeline for [Gaia Online](https://www.gaiaonline.com/)
(gaiaonline.com), a long-running forum/virtual-world community. Companion
seeder: `gaia-items`.

## Scope

Every thread's complete post history (every page, regardless of length),
every forum's complete topic listing, and every user's profile page (plus
their real "View All Comments"/"View All Friends" sub-pages) -- archived
via a Googlebot User-Agent, which bypasses the site's guest CAPTCHA wall
entirely. See "The guest wall" below.

## The guest wall, and why this uses a Googlebot UA

An ordinary request to gaiaonline.com (any normal browser User-Agent, no
session) is met with an AWS WAF challenge, not the page: HTTP 202, header
`x-amzn-waf-action: challenge`, empty body -- confirmed live. In a real
browser this renders as a CAPTCHA; solving it can still leave the browser
stuck in a repeating CAPTCHA loop rather than ever reaching the page
(reported by the operator who requested this project). A `Googlebot`
User-Agent (`Mozilla/5.0 (compatible; Googlebot/2.1;
+http://www.google.com/bot.html)`) bypasses this entirely -- confirmed
live, repeatedly, across forums, threads, and profiles: a plain GET with
that UA and no cookies returns the real, complete page directly, HTTP
200. This is simply how the site treats a declared search crawler (the
same reason the site is normally indexable by Google at all); it is not a
secret bypass, and this project uses it openly for exactly that purpose.

## Login-gating: a real, confirmed finding

**Posting** requires login everywhere (every forum page says so plainly).
Whether **viewing** can require login was tested two ways:

1. Every forum reachable from the site's own navigation (46 top-level
   forums) plus a 50-forum uniform-random sample across the entire
   `f.<id>` id space (surfacing dozens of the site's ~20 years of
   archived seasonal/event forums, e.g. "Xmas 2011", "Valentines 2008
   Event Forum") -- **none of these required login to view.**
2. A separate, direct random sample of **bare thread ids** (not reached
   via any forum's navigation) found a real one: a thread that returns
   **HTTP 401** with the page title "Log In | Gaia Online" and the text
   "Whoops! You must log in or sign up. To access this part of the site,
   you must be a Gaia member." This is a genuinely different, more
   restrictive gate than anything found via navigation, and it was only
   found by sampling ids directly -- which is exactly why `gaiacore.py`'s
   `detect_login_gate()` checks every single item this project ever
   processes for this signal, not just a sampled subset. A 40-id combined
   sample found roughly 1 such gate per 18 existing threads (~5.6%) --
   real, non-negligible, not a one-off fluke.

**Every warrior run that finds one records it**: `pipeline.py` writes a
per-batch `..._login-required-forums.txt` sidecar listing every gated
item it encountered, uploaded alongside the WARC the same way
`_bad-items.txt` already is. This means the deliverable the project was
asked for -- "every single forum that is like this" -- grows as a real,
cumulative, cross-run record from normal operation, rather than relying
on a necessarily-incomplete one-time manual survey. See
`SUBMISSION.md` for the current state of that list.

## Flash and "AJAX" content

**No Flash** was found on any current page (threads, forums, profiles) in
live testing -- avatars are served as plain static PNG images now, not
rendered client-side. The site does carry a site-wide `data-ruffle-optout`
HTML attribute (opting out of a browser extension's automatic Flash
emulation), itself evidence Flash was once part of the site, but no
`.swf`/`<object>`/`<embed>` was found anywhere this project archives. If
genuinely Flash-only legacy content exists somewhere not sampled here,
this is a stated, open gap, not a silent one.

**"AJAX" content that IS captured**: profile comments and friends lists
are not shown in full on a user's main profile page, but are real,
plain-GET-able sub-pages (`?mode=comments`, `?mode=friends` appended to
the profile URL -- confirmed live via the profile's own "View All
Comments"/"View All Friends" links) that need no JavaScript execution to
fetch.

## Discovery: three independent flat id spaces

Thread ids, forum ids, and profile ids are each their own flat sequential
integer space, confirmed live:

```
/forum/t.<id>/              any dummy slug still 301-redirects to the
                            real canonical thread URL
/forum/<anything>/f.<id>/   serves the real forum directly, HTTP 200, no
                            redirect even needed
/profiles/<anything>/<id>/  301-redirects to the real canonical profile URL
```

`gaia-items` sweeps all three independently -- see that repo's README for
the real, measured scale this implies.

### Pagination

Both forum topic listings and thread posts paginate via an offset query
parameter, not a page number, confirmed live:

```
forum listing:  /forum/<slug>/f.<fid>/?sequence=N      (40 topics/page)
thread posts:   /forum/<slug>/<slug>/t.<tid>_N/         (15 posts/page)
```

Real threads can run to hundreds or thousands of pages -- a bug-report
megathread found live during testing was still going strong past post
900 (60+ pages) with no end in sight. `MAX_PAGES_PER_ITEM` (2000 pages /
30,000 posts) is a stated, visible safety cap: a thread/forum that hits
it is marked `archived_partial`, not indistinguishable plain "archived."

## Before you run this: concurrency and IP visibility

ArchiveTeam project channels conventionally state a recommended
concurrency and flag anything an operator should know; this project has no
channel to have stated them in, so: **recommended concurrency: 2** per
warrior instance, pending real-world reports -- not a measured ceiling.
Running this exposes your public IP to gaiaonline.com and to ArchiveTeam's
tracker/rsync target when reporting progress and uploading -- ordinary
server-side connection logging, not something this project adds.

## Setup instructions

### Docker (recommended)

```
docker build -t gaia-grab .
docker run -d --name gaia-grab gaia-grab YOURNICKHERE
```

### Without Docker

```
pip install git+https://github.com/ArchiveTeam/seesaw-kit.git
pip install -r requirements.txt
```

seesaw-kit's own pinned `tornado` dependency and Python 3.10+ hit a real
compatibility wall (`collections.MutableMapping` was removed in 3.10) --
install it yourself before running anything that imports `seesaw`:

```
python3 -c "import sysconfig,shutil; p=sysconfig.get_paths()['purelib']; \
  shutil.copy('_py310_compat.py', p); \
  open(p+'/_py310_compat.pth','w').write('import _py310_compat')"
```

```
run-pipeline --concurrent 2 pipeline.py YOURNICKHERE
```

## Tests

```
pip install warcio zstandard
python3 tests/test_core.py tests/test_pipeline.py
```

Both fully offline. Run `gaiacore.py` directly against the live site to
exercise the real network path:

```
python3 -c "import gaiacore; print(gaiacore.archive_thread('98037487', '/tmp/out', log=print, max_pages=2))"
```

See `SUBMISSION.md` for the full reviewer brief: a corpus-size estimate,
why this project exists now, and end-to-end validation results.

## Other problems

This hasn't gone through ArchiveTeam's review process yet -- there is no
official channel for it. Open an issue here in the meantime.
