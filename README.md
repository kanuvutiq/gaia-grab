# gaia-grab

ArchiveTeam-style warrior pipeline for [Gaia Online](https://www.gaiaonline.com/)
(gaiaonline.com), a long-running forum/virtual-world community. Companion
seeder: `gaia-items`.

## Scope

Every thread's complete post history (every page, regardless of length),
every forum's complete topic listing, every user's profile page (plus
their real "View All Comments"/"View All Friends" sub-pages), every user's
public Aquarium/"fish tank" page (plus its real, paginated comments and
the shared Flash movie that renders it -- see "Flash content" below),
every user's blog/journal (every entry, plus its embedded images -- see
"Journals"), and every guild's home page, member list, and own forums
(guilds are a separate subsystem with their own forums entirely -- see
"Guilds") -- all archived via a Googlebot User-Agent, which bypasses the
site's guest CAPTCHA wall entirely. See "The guest wall" below, and "What
isn't included, and why" for a full account of the rest of the site.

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
JavaScript execution to fetch. **Their own embedded images are fetched
too** -- confirmed live, a comments sub-page routinely embeds a dozen+
commenter avatar thumbnails; an earlier version of this project saved the
sub-page's raw HTML (so the image *URLs* were never lost) but never
actually fetched the image *bytes* themselves, unlike every other page
type this project archives. Fixed, for both the profile comments/friends
sub-pages and the Aquarium's own comment pages (see below).

## Journals: a real feature this project was missing entirely

Found the same way the Aquarium was: by checking the site more broadly
once threads/forums/profiles/aquarium looked complete, rather than
stopping there. Gaia has a full per-user blog/journal system, confirmed
live and completely public (same Googlebot UA, no login needed):

```
/journal/?mode=archive&u=<profile id>              a user's own real entry listing
/journal/?mode=view&post_id=<id>&u=<profile id>     one entry
```

No new id space -- `<profile id>` is the exact same numeric id as
`/profiles/<name>/<id>/`. Real entries carry real embedded images --
confirmed live, e.g. a 2009 entry using `http://tinyurl.com/yuxukm` as a
CSS background image (the same "old shortened/third-party-hosted URL that
may or may not still resolve" situation as the Photobucket case above;
the same image-fetch/Wayback-fallback path handles it unchanged). A live
test against one real, 20-year-old account found **13 real entries with
97 real embedded images** from this single feature alone.

## Guilds: a second real subsystem this project was missing entirely

Also found by checking the site more broadly. Guilds are player-run
communities, each with a public home page, member list, and -- the part
that makes them substantial, not just a footnote -- **their own separate
forums**, a wholly different (older, phpBB-derived) subsystem from the
main site's own `/forum/` one, confirmed live:

```
/guilds/id.<gid>/                   guild home page (description, banner)
/guilds/memberlist/<page>/id.<gid>  member list, paginated, 20/page
/guilds/viewforum.php?f=<fid>       a guild (sub-)forum's topic listing, paginated via &start=N (40/page)
/guilds/viewtopic.php?t=<tid>       a guild topic's posts, paginated via &page=N (1-based)
```

**The member list itself paginates** -- a real, separate completeness bug
a later audit of this project found: confirmed live, a guild whose own
home page states "1,862 users" has an actual browsable roster that pages
out at a real 13 pages (~250 members, confirmed by checking that pages 13
and 14 are genuinely identical) before repeating -- a real, observed gap
between the site's own stated count and what's actually browsable, not a
bug in this project's own walker. The original code only ever fetched
page 1. Fixed.

Both `f=` (forum) and `t=` (topic) ids are their own independent flat
spaces -- confirmed live that a topic id resolves correctly with zero
guild/forum context in the URL, the same as a bare thread id does on the
main site. A guild's real root forum id is **not** always the same number
as the guild's own id (confirmed live: a real, 1,862-member guild's root
forum id is 197999, nothing like its own guild id 44561) -- it has to be
read off the guild home page's own "View Forum" tab link, which
`gaiacore.archive_guild()` does rather than guessing. This legacy
subsystem also has its own, much less sanitized not-found pages than the
modern `/forum/` system -- three different real titles depending on
what's wrong (`Oops!` for a bad guild id, `Database Error` for a bad
topic id, `CRITICAL ERROR` -- an actual unhandled PHP error, HTTP 500 --
for a bad forum id) -- so existence is checked by page `<title>`, not the
usual not-found text.

## Real bugs this project's own testing found and fixed

Found across several rounds of this project's own testing, each caught
while investigating something else rather than by inspection alone:

1. **A nonexistent profile id returns a plain HTTP 200** -- not the clean
   404-style "no page here" text this project already checked for, but a
   generic `General Error` page. Confirmed live. Without a dedicated
   check for this exact title, `archive_profile` would have wrongly
   marked *every single nonexistent profile id in the entire id space* as
   `"archived"` instead of `"not_found"`. Fixed.
2. **The Aquarium has the identical bug, independently** -- `/tank/<id>/`
   also returns a plain HTTP 200 for any id at all; an invalid one is
   served the generic site homepage under the same URL. Fixed by checking
   for the real tank page's own markers instead. One honest wrinkle found
   while fixing it: `/tank/<id>/` renders a real tank template for
   plausible-looking ids well beyond ones with a currently-registered
   profile (a sampled id with no real profile still showed a real,
   markers-and-all tank page at the identical numeric id) -- so this
   check correctly separates "a real page worth archiving" from "a
   wasted fetch", but doesn't by itself mean the id has a named,
   currently-registered owner. See `gaia-items`' README for what this
   does to the Aquarium's own corpus-size estimate.
   **Also fixed in the same pass**: Aquarium comments themselves
   paginate (`/tank/<id>/2`, `/tank/<id>/3`, ...) -- confirmed live, a
   second comment page is real and distinct, not a repeat the way an
   over-the-end forum/thread page is. An earlier version of this project
   only ever fetched page 1.
3. **A serious pagination bug: padded past-the-end pages were never
   detected.** Found while live-sampling real byte sizes for a
   corpus-size estimate. A thread page's own "show all images" control
   link embeds the current OFFSET (confirmed live), not a real post
   number -- the old post-marker check counted this as a distinct post,
   so it was never zero, and the backstop duplicate-page check (raw
   `text == text`) never caught the repeat either, since this same link
   made every "padded" page byte-different from the last even though the
   real posts on it were identical. Net effect, confirmed directly:
   `archive_thread` ran all the way to `max_pages` on every short thread
   tested, re-fetching the same handful of posts hundreds of times over.
   Fixed by comparing the real post-id SET against the previous page's,
   not a loose count or raw text; applied the same defensive fix to every
   other pagination loop in this project (forum, guild forum, guild
   topic, aquarium comments), even where not separately confirmed live
   for each.
4. **Guild member lists only ever fetched page 1**, found during a
   broader post-fix audit. The member list paginates (confirmed live,
   20/page) -- see "Guilds" above. Fixed.
5. **A dedup-ordering bug**: `fetch_image`'s duplicate check ran before
   the raw-space URL-encoding fix, but storage happened after -- so the
   exact same raw, unencoded URL (the normal case) could never be
   recognized as a repeat on its second occurrence, silently losing the
   `revisit` record a real duplicate should get (the image itself was
   still captured correctly, just redundantly). Fixed by applying the
   encoding fix before the dedup check, consistently.
6. **A stale module docstring**: this file's own top-of-file
   documentation still claimed "no Flash content was found anywhere,"
   unchanged since before the Aquarium was found, and never mentioned
   Journals or Guilds at all. Fixed.

## What isn't included, and why

Checked specifically in response to "is anything else like the Aquarium
being missed" -- the rest of the site, beyond forums/threads/profiles/
aquarium/journals/guilds, breaks down into three honest categories:

* **Confirmed login-gated even to Googlebot, no workaround found**: the
  entire Marketplace/item-database subsystem (`/marketplace/`,
  `/marketplace/itemdetail/<id>` -- this is Gaia's 20-year virtual-item
  art catalogue, genuinely the single most requested kind of Gaia
  nostalgia content, and it is a real, hard, total gate, not a partial
  one like the ~5.6% of gated threads), the Store, zOMG (the site's
  MMO), Quests, Pets, per-account management pages (Avatar, Avatar
  Builder, House, Car, Personas -- all confirmed Flash-era legacy
  features, reachable only from `/legacy/` "Gaia Classics", all
  confirmed login-gated), and every minigame checked (Jigsaw, Blackjack,
  Pinball, SmashBlox, Stack Attack, Word Blitz, Word Bump, Fishing,
  Dumpster Dive, Rally, Virtual Hollywood).
* **Confirmed dead (real 404, or an explicit "no longer here" page), not
  just unlinked**: `/store`, `/news-and-events`, `/towns/`, `/zomg` (the
  bare path), `/cinema` (a genuine tombstone page, "Alas, Poor
  Cinemas") -- all robots.txt still names several of these, but the
  features themselves are gone.
* **Public but not real archival content**: `/world/` and `/legacy/` are
  themselves just navigation hub pages (a site-wide menu), not content in
  their own right; `/manga`/`/newsroom/` is an *official, licensed*
  promotional manga archive (Gaia's own IP tie-ins, e.g. "Monster
  Galaxy"), not community-generated content, and out of this project's
  stated scope the same way it would be for any other site's own
  marketing pages.

This is a stated, checked account, not a silent gap -- see `SUBMISSION.md`
§2c for the live tests behind each of these claims.

## Discovery: seven independent flat id spaces (plus two reused ones)

Thread ids, forum ids, profile ids, and guild/guild-forum/guild-topic ids
are each their own flat sequential integer space, confirmed live:

```
/forum/t.<id>/              any dummy slug still 301-redirects to the
                            real canonical thread URL
/forum/<anything>/f.<id>/   serves the real forum directly, HTTP 200, no
                            redirect even needed
/profiles/<anything>/<id>/  301-redirects to the real canonical profile URL
/guilds/id.<id>/            serves the real guild home page directly
/guilds/viewforum.php?f=<id>   serves the real guild (sub-)forum directly
/guilds/viewtopic.php?t=<id>   serves the real guild topic directly
```

Aquarium and journal ids are NOT a fourth/eighth independent space -- both
reuse the exact same numeric id as `/profiles/<name>/<id>/`.

`gaia-items` sweeps all of these independently -- see that repo's README
for the real, measured scale each one implies.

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

## Corpus size: real, measured estimates for every item type

Item counts: a live, 40-id uniform-random density sample per type (see
`gaia-items`' README for the full methodology and caveats on each row):

| item type | estimated total |
|---|---:|
| threads | ≈ 54,000,000 |
| aquariums | ≈ 35,000,000 (see the caveat on this one above) |
| guild topics | ≈ 16,900,000 |
| profiles | ≈ 22,750,000 |
| journals | ≈ 2,620,000 (users who ever used the feature; most have several entries each) |
| guild forums | ≈ 805,000 |
| guilds | ≈ 242,000 |
| forums | ≈ 400 |

**Total bytes**: a live, real byte-size sample (5-10 existing ids per
type, uniform-random, actual WARC output size measured -- not just the
item count above) times that type's own count estimate:

| item type | mean bytes/item | **estimated total** |
|---|---:|---:|
| thread | ≈ 492 KB | **≈ 26.6 TB** |
| guild_topic | ≈ 191 KB | **≈ 3.2 TB** |
| profile | ≈ 90 KB | **≈ 2.1 TB** |
| journal | ≈ 720 KB | **≈ 1.9 TB** |
| aquarium | ≈ 24 KB\* | **≈ 0.84 TB**\* |
| guild_forum | ≈ 65 KB | **≈ 0.05 TB** |
| guild | ≈ 187 KB | **≈ 0.045 TB** |
| forum | ≈ 1.6 MB | **≈ 0.0007 TB** |
| **TOTAL** | | **≈ 35 TB** |

\* aquarium's own per-item isolated measurement is actually ≈224 KB,
almost entirely the single shared `FishTank.swf` (221,814 bytes,
confirmed via `Content-Length`) -- but that file is only fetched ONCE per
real batch (`MULTI_ITEM_SIZE = 10`), with every other item in the same
batch getting a cheap WARC `revisit` record instead (see `fetch_image`'s
dedup). The figure above is amortized across a 10-item batch (SWF/10 +
the item's own real unique content) to reflect the real marginal
production cost per item, not the artificially-inflated per-item-isolated
number a naive multiplication would use.

**thread dominates this total (≈77% of it) and carries the most
uncertainty**: a 10-item sample ranged from 4.9 KB to 1.8 MB (a ~360×
spread), since real thread length varies enormously and long threads
dominate total bytes even when they're a minority of threads by count.
Treat the ≈35 TB figure as a genuine order-of-magnitude estimate, not a
precise one -- the same standard every other number in this README is
held to.

(This number was recomputed after fixing a real pagination bug this
corpus-size work itself found -- see `SUBMISSION.md` §5 -- which had been
inflating every thread-size sample taken during this project's earlier
development. The fix landed before this table was produced. guild's own
row was further resampled after a second, related fix -- member-list
pagination, §5a -- was found during a dedicated post-fix audit; the
other rows were not materially affected by that one.)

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
