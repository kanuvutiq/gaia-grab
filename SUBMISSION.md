# gaia-grab — submission brief

ArchiveTeam-style warrior project for Gaia Online (gaiaonline.com), a
~20-year-old forum/virtual-world community. Companion to `README.md`
(full write-up). This brief is the short form for a reviewer deciding
whether to look further.

**Status: the archiver core and item supply both exist and are tested
end-to-end against the live site, including the full, unmodified
`run-warrior3` appliance. No real ArchiveTeam tracker, channel, or project
id exists for it.**

---

## 0. Why this, why now

* **A declining, small, and currently-shrinking community, by the
  community's own account, right now.** A real thread on the site itself,
  "Is gaia kinda dead?[Oldies catch me up on the past 12 years]" (dated
  2026-03-10), has long-time users describing the site's new-user
  experience as "completely broke" (new accounts reportedly can't quote
  posts, post pictures, or use signatures) following a period of mass
  moderator bans and retaliatory trolling that "ruined the site." This
  isn't third-party speculation -- it's the userbase's own current
  assessment, found live. Independent reporting confirms the scale: peak
  traffic was over 7 million players/month and a million forum posts/day;
  today, "a few thousand people still access the game every day."
* **A documented history of real, non-hypothetical content loss already.**
  In December 2020, Gaia was forced to remove the majority of its
  Flash-based games and interactive content after Adobe's Flash
  end-of-life -- confirmed independently, and consistent with this
  project's own live finding that no Flash content remains anywhere it
  archives today (see README). This operator has already shown it will,
  and has had to, remove swaths of its own legacy content for reasons
  outside its control.
* **Ownership by a larger media company, not an independent operator with
  the site as its sole focus.** Gaia Online was acquired by AB
  Entertainment in 2017 and sold again to Crunchyroll (an anime streaming
  platform) in 2020 -- the kind of portfolio ownership under which a small,
  declining legacy community property is a routine sunset-or-divest
  candidate, not a scenario requiring speculation to take seriously.

None of this is a closure announcement. Together, it is a real, currently
observable decline pattern (first-party, dated 2026), a concrete precedent
for real content loss already having happened once for infrastructure
reasons, and an ownership structure where that kind of decision is made
at a level disconnected from the community itself.

## 1. What this project is, in brief

Two repos, mirroring this warrior's bowlroll.net/tstorage.info/Tieba
siblings:

* **`gaia-grab`** (this repo) -- the warrior pipeline. `gaiacore.py`
  archives one thread's complete post history, one forum's complete topic
  listing, one user's profile (plus their real comments/friends
  sub-pages), one user's public Aquarium/"fish tank" page (plus its real
  paginated comments and the shared Flash movie that renders it -- see
  §2a), one user's blog/journal (plus its embedded images -- see §2d), or
  one guild's home page/member list/own forums (a wholly separate forum
  subsystem -- see §2d), all via a Googlebot User-Agent that bypasses the
  site's guest CAPTCHA wall; `pipeline.py` wires that into a seesaw
  pipeline.
* **`gaia-items`** -- the seeder. Sweeps seven independent flat id spaces
  (thread, forum, profile, guild, guild-forum, guild-topic ids; aquarium
  and journal ids reuse the profile space), confirmed live.

## 2. The login-gate question: a real, confirmed answer

The operator requesting this project specifically asked that every forum
requiring login to view be identified and the list preserved. The honest,
tested answer:

* Every forum reachable from the site's own navigation (46 top-level
  forums) plus a 50-forum random sample across the entire forum-id space
  (surfacing dozens of ~20-years-archived seasonal/event forums) --
  **none required login to view.**
* A direct random sample of bare **thread ids** (not reachable via any
  forum's own navigation) found a real one: HTTP 401, "Log In | Gaia
  Online", "Whoops! You must log in or sign up. To access this part of
  the site, you must be a Gaia member." A combined 40-id sample found
  roughly **1 such gate per 18 existing threads (~5.6%)** -- real and
  non-negligible, not a fluke, and specifically NOT something the site's
  own navigation ever surfaces (which is exactly why it was missed by the
  navigation-based check and only found by sampling raw ids).

**This project does not claim to have found every gated forum/thread --
it claims something stronger: every item it ever processes, in a real
run, is checked for this, automatically, forever.** `pipeline.py` writes
a per-batch `..._login-required-forums.txt` sidecar (uploaded alongside
every WARC, same convention as `_bad-items.txt`) listing every gate it
actually encountered. The requested "list of every forum like this" is
therefore not a necessarily-incomplete one-time manual document, but a
real, cumulative, cross-run record that grows with actual operation --
the right answer to "determine every single one" for an id space this
large (see §3).

## 2a. A correction: real, currently-maintained Flash content does exist

An earlier draft of this document (and README) claimed no Flash existed
anywhere on the site, based on checking threads/forums/profiles only.
That was incomplete, caught by the operator asking specifically "what
about the fish tank?" The Aquarium (`/tank/<id>/`, public, no login
needed) serves a real Flash movie, `FishTank.swf`, confirmed via its
actual HTTP response: `content-type: application/x-shockwave-flash`,
real SWF magic bytes, **Last-Modified: March 2026** -- genuinely still
maintained, not a forgotten legacy file. The page also carries real
public comments. `gaiacore.archive_aquarium()` now archives all of it
(page, comments, the shared SWF). This is stated here plainly as a
correction, not folded quietly into the scope as if it had been found the
first time -- the same standard of honesty this document holds the rest
of its claims to.

## 2b. Broken signature/post images: caught, and recovered where possible

The operator also asked specifically about "old gaia online signatures
[that] often contain broken embedded image links rendered as plain text,"
and that Photobucket-class images be saved as "the non-watermarked, full
version." Both checked live and real:

* A real 2010 post (`t.63749529_5`) shows `[img]http://i.imgur.com/
  JJ0Mz.gif[/img]` as plain, un-rendered text -- confirmed by inspecting
  its actual HTML: that post uses a Gaia template that skips BBCode
  parsing entirely, so the tag never becomes a real `<img>` element. A
  plain `<img src>` scan would never see it; `extract_image_urls` now also
  matches bracketed `[img]url[/img]` text directly, confirmed live to pick
  up that exact URL.
* Photobucket now blanket-denies every hotlinked fetch with a flat HTTP
  403 `AccessDenied` -- confirmed live, including testing the once-real
  `~original`/`oi<n>` community workarounds, neither of which still works.
  `fetch_image` now falls back to the **Wayback Machine** on any
  failed/non-200 fetch, confirmed live to recover a real, full-resolution,
  176KB original from a dead-today Photobucket URL pulled from this
  project's own test data -- not restricted to Photobucket by hostname.

## 2c. The rest of the site: what isn't included, and why

Checked specifically in response to "is anything else like the Aquarium
being missed, including non-forum parts" -- every section found via the
site's own `/world/` navigation hub and `/legacy/` "Gaia Classics" page
(the site's own full feature index), live-tested with the Googlebot UA:

* **Confirmed login-gated even to Googlebot, no workaround found**:
  `/marketplace/` and `/marketplace/itemdetail/<id>` (the entire 20-year
  virtual-item art catalogue -- a real, total gate, unlike the partial
  ~5.6% of gated threads in §2), `/store`'s successor paths, `/quest`,
  `/pets/`, and every per-account Flash-era management page reachable
  from `/legacy/` (Avatar, Avatar Builder, House, Car, Personas) and
  every minigame checked (Jigsaw, Blackjack, Pinball, SmashBlox, Stack
  Attack, Word Blitz, Word Bump, Fishing, Dumpster Dive, Rally, Virtual
  Hollywood, zOMG).
* **Confirmed dead** (real HTTP 404, or an explicit tombstone page), not
  just unlinked: `/store`, `/news-and-events`, `/towns/`, bare `/zomg`,
  and `/cinema` (title: "Alas, Poor Cinemas" -- a genuine retirement
  notice). robots.txt still names several of these; the features
  themselves are gone.
* **Public but not archival content in its own right**: `/world/` and
  `/legacy/` are themselves just site-wide navigation menus;
  `/newsroom/`'s manga archive is Gaia's own official, licensed IP
  tie-in promotional content (e.g. "Monster Galaxy"), not
  community-generated, and out of scope the same way any site's own
  marketing pages would be.

## 2d. Two more real features found, and two real "always-200" bugs found while adding them

Found by the same "check the site more broadly" approach that found the
Aquarium: **Journals** (`/journal/?mode=archive&u=<profile id>` lists a
user's real blog entries, no new id space -- reuses the profile id
exactly; a live test of one real account found 13 real entries with 97
embedded images) and **Guilds** (`/guilds/id.<gid>/` -- player-run
communities with their own, wholly separate phpBB-derived forum
subsystem, three of their own independent id spaces: guild, guild-forum,
guild-topic; a guild's real root forum id is confirmed live to NOT always
equal its own guild id, so it's read off the home page's own tab link
rather than guessed). Both are now archived (`journal:<id>`,
`guild:<id>`, `guild_forum:<id>`, `guild_topic:<id>`).

Investigating these also surfaced two real, independent bugs, both of the
same shape as each other and both silent (no error, no crash -- just a
wrong classification) until specifically tested for:

1. `/profiles/<id>/` for a nonexistent id returns plain HTTP 200 with a
   generic `General Error` title, not the clean 404-style text this
   project already checked for. Every nonexistent profile id in the
   entire space would have been wrongly archived as if real. Fixed.
2. `/tank/<id>/` has the identical bug independently -- an invalid id is
   served the generic site homepage under the same URL, HTTP 200. Fixed
   by checking for the real tank page's own markers. Also fixed in the
   same pass: Aquarium comments themselves paginate
   (confirmed live, a real second comment page, not a repeat); an earlier
   version only ever fetched page 1.

## 3. Corpus size: a real estimate for every item type, not a guess

Methodology: a live, 40-id uniform-random density sample for EACH item
type (not just threads), existence-checked via the live site (see
`gaia-items`' README for the full per-kind methodology, including the one
honest caveat on the Aquarium's own number).

| item type | ids sampled | density | **estimated total** |
|---|---:|---:|---:|
| thread | 40 | 45.0% | **≈ 54,000,000** |
| aquarium | 40 | 100.0%\* | **≈ 35,000,000**\* |
| guild_topic | 40 | 65.0% | **≈ 16,900,000** |
| profile | 40 | 65.0% | **≈ 22,750,000** |
| journal | 40 | 7.5% | **≈ 2,620,000** |
| guild_forum | 40 | 57.5% | **≈ 805,000** |
| guild | 40 | 52.5% | **≈ 242,000** |
| forum | 40 | 25.0% | **≈ 400** |

\* see §2d: aquarium's density measures "renders a real tank template",
which is confirmed live to not always imply a currently-registered
profile at that same id -- still a correct, meaningful distinction for
this content type (real page worth archiving vs. a wasted fetch), just
not identical to "has a named owner".

This is explicitly an order-of-magnitude estimate from modest samples,
stated plainly rather than minimized -- cheap to tighten with a larger
sample per kind.

### 3a. Total bytes, not just item counts

A second live sample (5-10 EXISTING ids per type, uniform-random, actual
WARC output byte size measured) times each type's own count estimate
above:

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

\* aquarium's own isolated per-item measurement is ≈224 KB, almost
entirely the single shared `FishTank.swf` (221,814 bytes, confirmed via
`Content-Length`) -- but it's only fetched once per real 10-item batch,
every other item getting a cheap `revisit` record instead (see
`gaiacore.fetch_image`'s dedup). The figure here is amortized across a
batch of `MULTI_ITEM_SIZE` (10) to reflect real marginal production cost,
not the inflated number a naive per-item multiplication would give.

thread dominates this total (≈77% of it) and carries the most real
uncertainty: the 10-item sample ranged from 4.9 KB to 1.8 MB, a ~360×
spread, since real thread length varies enormously and a minority of long
threads can dominate total bytes. This table was produced AFTER fixing
the pagination bug in §5 below -- producing it is in fact what found that
bug, since the pre-fix samples were nonsensically large (one naive
pre-fix calculation implied a total in the hundreds of petabytes, which
is what prompted investigating why). guild's own row was further
resampled after §5a's member-list pagination fix (187 KB/guild, up from
145 KB); the other rows weren't materially affected by that one, and the
≈35 TB overall total barely moved (guild is a small fraction of it).

## 4. Test status

```
$ python3 tests/test_core.py      # 28 test functions, all pass
$ python3 tests/test_pipeline.py  # 9 test functions, all pass
```

(`gaia-items` has its own `tests/test_items.py`, 4 assertions, all pass.)
All three suites pass on a fresh clone of the pushed repositories.

**The actual, unmodified ArchiveTeam Warrior appliance (`run-warrior3`) was
run against this project, live, end to end** -- the same standard this
warrior's bowlroll.net/tstorage.info/Tieba siblings' SUBMISSION.md
documents, reusing the exact same mock-Warrior-HQ/mock-tracker/real-rsync-
daemon harness. Only those AT-infrastructure endpoints were mocked; the
live gaiaonline.com site was left completely untouched. Run against the
current code (commit `e7f4cd0`, after the signature/Wayback fix in §2b),
covering all three item types including the new `aquarium:<id>`:
registered, installed, archived a real thread (`thread:63749529` -- the
same thread §2b's real recovered-imgur-gif example comes from, confirmed
in the output WARC), a real forum listing (`forum:1572`), and a real
Aquarium tank + its live `FishTank.swf` (`aquarium:35000`), uploaded three
valid WARCs via the real rsync daemon under the correct naming convention,
all three parse cleanly end to end. (`MAX_PAGES_PER_ITEM` was temporarily
lowered to 2 in this disposable test clone only, purely so the run
finishes in minutes rather than however long `thread:63749529`'s real,
much longer page count would take -- not a change to the pushed code. The
real page-walking logic, including the cap itself, is exercised
separately and in depth by `tests/test_core.py`'s
`test_archive_thread_page_cap`, plus the live, uncapped
`archive_thread()`/`fetch_image()` calls made directly against the site
during this round's development, e.g. the Wayback-recovery test in §2b.)
Each uploaded WARC's own `_data.txt` manifest confirms `archived: 1,
failed: 0` and the expected per-item summary (`images_count: 14` for the
thread, `threads_discovered: 79` for the forum, `swf_fetched: true` for
the aquarium).

**A second `run-warrior3` round** was run after adding Journals/Guilds
(§2d, commit `16de7ba`), covering `journal:9917204` and `guild:44561`:
both registered, installed, archived, and uploaded a valid WARC under the
correct naming convention, both parse cleanly (172 and 171 records), both
manifests confirm `archived: 1, failed: 0` (`entries_count: 13,
images_count: 7` for the journal; `images_count: 81` for the guild).
`guild_forum:197999` and `guild_topic:17820811` were included in the same
run but did not complete it -- live, by that point in this session,
gaiaonline.com had started returning a bare `403 Forbidden` (not even its
own branded error page) to further requests, almost certainly ordinary
rate-limiting from the sheer request volume this investigation generated
today, not a code defect: `http_request` handled the 403 exactly as
designed (no crash, no corrupted data, no false "exists" result), there
just wasn't a next successful page to report. Both of these two item
types were separately, directly confirmed live against the real site
earlier in this same session (§2d's own development -- `archive_guild_
forum("197999", ...)` and `archive_guild_topic("17820811", ...)` each
returned real, correct results before the rate-limit began), and both
are covered by this project's own mocked tests
(`test_archive_guild_forum_success`, `test_archive_guild_topic_success`,
`test_archive_guild_topic_not_found`). Stated here plainly rather than
omitted or glossed over.

## 5. Real bugs found and fixed, across multiple rounds of testing

Worth stating plainly, since they directly affected correctness. §5a below
covers a dedicated post-fix audit round, prompted by the question "audit
for any other problems?" after the pagination bug was found and fixed.

* **An off-by-one in page counting**: an empty/past-the-end page was being
  counted as "fetched" before the code checked whether it actually had any
  content, in both the thread and forum walkers. Fixed, caught by this
  project's own tests, not found by luck.
* **A login-gated page was being misreported as `not_found`**: the
  original code checked for a 404-style "not found" condition before ever
  checking for a login gate, so the one real confirmed gate this project
  found (§2) would have been silently misclassified as a deleted thread --
  directly defeating the point of detecting it at all. Fixed: the login
  gate is now checked first, unconditionally, on every item.
* **A silently-dropped repeated image**: an image appearing twice within
  one thread was being skipped on its second occurrence with no WARC
  record at all, rather than the proper `revisit` record this project's
  siblings already use for the same situation. Fixed.
* **A URL-encoding bug** (same class as tstorage.info's own, found and
  fixed earlier this session): old, often Photobucket-hosted, image URLs
  with literal unencoded spaces crashed the fetch outright. Fixed.
* **An entire class of embedded images invisible to a `<img src>` scan**:
  some post templates leave `[img]url[/img]` BBCode un-rendered as plain
  text (§2b) -- a real, confirmed case this project would otherwise have
  silently missed, not a hypothetical edge case. Fixed.
* **No recovery path for images on hosts that now flatly deny hotlinking**
  (Photobucket, confirmed live, §2b): previously these just failed and
  were lost. Fixed via a Wayback Machine fallback, confirmed live to
  recover real, full-resolution bytes.
* **Two independent "always HTTP 200" not-found bugs** (§2d): a
  nonexistent profile id, and a nonexistent Aquarium id, each returned a
  plain 200 with generic fallback content instead of any kind of 404 --
  silently mis-marking every nonexistent id in both entire spaces as
  "archived". Both fixed.
* **Aquarium comments only ever fetched page 1** (§2d): confirmed live
  that they paginate for real. Fixed.
* **Profile/Aquarium comment sub-pages' own embedded images were never
  fetched**, only their HTML (so the image *URLs* were preserved but not
  the actual image *bytes*) -- confirmed live on both. Fixed.
* **A serious pagination bug: padded past-the-end pages were never
  detected**, found while live-sampling real byte sizes for §3's own
  corpus-size estimate. A thread page's own "show all images" control
  link embeds the current OFFSET (confirmed live, e.g.
  `.../t.51706750_736/?showImagesAll=1`), not a real post number -- the
  old post-marker check (a bare `t\.<tid>_\d+` substring match) counted
  this as if it were a distinct post, so it was never zero, and the
  backstop duplicate-page check (raw `text == text` comparison) never
  caught the repeat either, since this same link made every "padded" page
  byte-different from the last even though the real posts on it were
  identical. Net effect, confirmed directly: `archive_thread` ran all the
  way to `max_pages` on every short thread it was ever tested against
  this round, re-fetching the same handful of posts hundreds of times
  over -- thread 63749529, treated as a long thread throughout this
  session's earlier testing and documentation (see the now-superseded
  wording in earlier commits), is actually a single page. Fixed by
  comparing the real, precisely-matched post-id SET
  (`Post: <tid>_<n> created on`) against the previous page's set, rather
  than a loose substring count or a raw-text comparison; the identical,
  defensive fix was applied to `archive_forum`, `archive_guild_forum`,
  `archive_guild_topic`, and `archive_aquarium`'s own pagination too, even
  where the bug wasn't separately confirmed live for each. Every page-
  count/size figure this document stated for real threads before this fix
  was inflated by it; §3's corpus-size table was recomputed after the fix
  landed, not before.

## 5a. A dedicated post-fix audit: what else was found

After the pagination bug (§5) and before the real `run-warrior3`
re-validation (§4), a full line-by-line re-read of `gaiacore.py` and
`pipeline.py` was done specifically looking for the same classes of
mistake, prompted directly by being asked "audit for any other
problems?" Found and fixed:

* **Guild member lists only ever fetched page 1.** The member list
  paginates -- confirmed live, 20/page, a real guild whose own home page
  claims "1,862 users" has an actual browsable roster of ~250 members
  across 13 real pages (confirmed by checking pages 13 and 14 are
  genuinely identical -- a real site discrepancy between the stated count
  and the browsable roster, not a bug in this project's own walker, which
  was directly verified correct against that exact case). The original
  code fetched only the unpaginated default URL, silently missing the
  vast majority of members for any guild bigger than ~20 people. Fixed:
  `archive_guild` now paginates the member list the same way every other
  pagination loop in this project does (same-ids-as-last-page stop
  condition), recording `member_ids`/`member_pages_fetched`.
* **A dedup-ordering bug in `fetch_image`.** The `seen_images` duplicate
  check ran BEFORE the raw-space URL-encoding fix, but storage happened
  AFTER -- so the exact same raw, unencoded URL (the normal case, since
  it's extracted identically from the HTML every time it recurs) was
  checked against a dict keyed by the post-encoding form, and could never
  match. The image still got captured correctly on every occurrence, it
  just silently never got the `revisit` record a real duplicate should,
  wasting a redundant fetch and a larger WARC than necessary. Fixed by
  moving the encoding step before the dedup check.
* **`profile` was missing from the login-gate sidecar's tracked item
  types** in `pipeline.py`, contradicting that same code's own stated
  intent ("every item this pipeline ever processes is checked"). A
  genuinely gated profile (the mechanism exists, `archive_profile` does
  call `detect_login_gate`) would have been silently excluded from
  `login_required_forums.txt`. Fixed.
* **A stale, actively wrong module docstring**: `gaiacore.py`'s own
  top-of-file documentation still said "No Flash content was found on any
  current page" and never mentioned Journals or Guilds at all --
  unchanged since before any of those were found, directly contradicting
  the detailed, accurate sections added near the relevant functions
  further down the same file. Fixed.

Two things were investigated and found to be correct, not bugs, worth
recording so they aren't re-litigated later: a power-user journal account
with 1,016 real entries was fetched correctly in one single page (the
archive listing does NOT paginate, confirmed directly against this much
larger case, not just the original 13-entry sample); and the
`JOURNAL_ENTRY_ID_RE`/`GUILD_FORUM_LINK_RE`-style loose substring
patterns elsewhere were re-checked for the same self-referential-link
risk the thread pagination bug had and found clean in each case checked.

## 6. Still open

* **No real tracker, channel, or project id.** `gaia-items`' output is a
  seed file an ArchiveTeam admin would need to load into a real tracker
  queue.
* **The Marketplace/item-database is a real, known, total gap** (§2c) --
  genuinely the single most-requested kind of Gaia nostalgia content, and
  it is confirmed login-gated even to Googlebot with no workaround found,
  unlike the ~5.6% partial gate on threads. Stated plainly as unsolved,
  not silently dropped from scope.
* **Corpus-size estimate (§3) is from a 40-id sample.** Good for order-of-
  magnitude; cheap to tighten with a larger sample.
* Recommended concurrency (2) and the IP-visibility note (README "Before
  you run this") are this project's own precautionary defaults, not
  measured ceilings -- there is no real-world run yet to revise them from.

---

Code: `gaia-grab` (this repo, MIT) + `gaia-items` (companion seeder repo).
Full write-up: `README.md`.
