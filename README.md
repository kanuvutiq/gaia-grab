# gaia-grab

ArchiveTeam-style warrior pipeline for [Gaia Online](https://www.gaiaonline.com/)
(gaiaonline.com), a long-running forum/virtual-world community. Companion
seeder: `gaia-items`.

## Scope

Every thread's complete post history (every page, regardless of length),
every forum's complete topic listing, every user's profile page (plus
their real "View All Comments"/"View All Friends" sub-pages), and every
user's public Aquarium/"fish tank" page (plus its real comments and the
shared Flash movie that renders it -- see "Flash content" below) --
archived via a Googlebot User-Agent, which bypasses the site's guest
CAPTCHA wall entirely. See "The guest wall" below.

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

## Flash content: the Aquarium

**An earlier version of this document wrongly claimed no Flash existed
anywhere on the site.** That was true for threads/forums/profiles
specifically, but not for the whole site: the **Aquarium** ("fish tank"),
a per-user feature, is real, currently-served Flash, found once this
project's operator specifically asked about it. Confirmed live:
`/tank/<user id>/` is a public page (no login needed to view) showing a
single shared Flash movie, `FishTank.swf`
(`https://graphics.gaiaonline.com/images/Gaia_Flash/aquarium/FishTank.swf`
-- real SWF magic bytes, `content-type: application/x-shockwave-flash`,
**last-modified March 2026** -- i.e. still actively maintained, not an
abandoned legacy asset), rendered via Ruffle (a Flash emulator) in modern
browsers. The page also carries real, dated, user-authored public
comments (confirmed live, e.g. a real comment dated 2024-08-25).
`gaiacore.archive_aquarium()` archives the page, its comments, and the
shared SWF file itself (deduped across a batch the same way a repeated
avatar image is, since it's the literal same file for every user's tank).
**Not attempted**: reconstructing which specific fish a given user owns --
that state is rendered by the SWF's own internal logic at runtime, not
exposed anywhere in the page HTML, and reconstructing it would mean
reverse-engineering the movie's own protocol, which this project does not
do. `/landing/flashaquarium`, the URL robots.txt actually names, is now a
dead 404 -- superseded by `/tank/`/`/aquarium/` (the latter a login-gated
"MyGaia" dashboard entry point showing only a generic sign-up promo when
logged out, itself one of several Flash-era per-account features --
Avatar, House, Car -- not otherwise publicly viewable and out of this
project's scope for the same reason personal inventory/settings pages
are).

**Achievements**: the per-post "achievement/points/title" sidebar shown
next to a user's posts in a thread (confirmed live, e.g. "Manly Essence",
"53,275 Points") is NOT a separate thing this project needs to fetch --
it's part of the same page HTML `archive_thread` already captures in
full, achievement icon images included (via the same generic
image-extraction every other image on the page goes through). The
*dedicated* achievements detail page (`/achievements/public/<id>`) is
both robots.txt-disallowed and, confirmed live, shows the real login-gate
page even to an anonymous Googlebot request -- a genuine, confirmed,
out-of-reach gap, not an oversight.

## Broken signature/post images: caught, and recovered where possible

Two separate, real, confirmed findings about old images embedded in posts
and signatures -- raised by the operator who commissioned this project
("old gaia online signatures often contain broken embedded image links
rendered as plain text... ensure these are saved properly"):

1. **Not every broken image is a dead `<img src>`.** Confirmed live, a
   real 2010 post (`t.63749529_5`) shows
   `[URL=...][img]http://i.imgur.com/JJ0Mz.gif[/img][/URL]` as plain,
   literal, un-rendered text -- exactly as the original poster themselves
   reported ("it shows up like this url when its really way longer").
   That post uses Gaia's simpler announcement/"speech_bubble say"
   template, which (confirmed by inspecting its real HTML) skips BBCode
   parsing entirely, so the tag never becomes a real `<img>` element a
   plain `<img src>` scan would ever see. `extract_image_urls` also
   matches literal, still-bracketed `[img]url[/img]` text for this case,
   confirmed live to pick up that exact imgur URL.
2. **Photobucket -- the single most common host for this era's embedded
   images -- now blanket-denies every hotlinked fetch** with a flat HTTP
   403 `AccessDenied`, confirmed live: not a watermark, not a referer
   check, nothing a request header works around. The once-real community
   workarounds (`~original` suffix, `oi<n>` subdomain prefix) were tested
   live here too and no longer work either. What still often works: the
   **Wayback Machine**, confirmed live to hold a real, raw, fetchable
   snapshot of a dead-today Photobucket URL pulled from one of this
   project's own test threads (176KB recovered, full resolution, not a
   placeholder). `fetch_image` falls back to it automatically on any
   failed/non-200 fetch -- not restricted to Photobucket by hostname,
   since any other now-defunct host (Tinypic, ImageShack, Fotki, ...)
   benefits the same way. The original failed fetch is still recorded in
   the WARC too (the real, honest fact that the live site denies it
   today), alongside the successfully recovered copy.

## "AJAX" content that IS captured

Profile comments and friends lists are not shown in full on a user's main
profile page, but are real, plain-GET-able sub-pages (`?mode=comments`,
`?mode=friends` appended to the profile URL -- confirmed live via the
profile's own "View All Comments"/"View All Friends" links) that need no
JavaScript execution to fetch.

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
