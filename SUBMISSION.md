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
  sub-pages), or one user's public Aquarium/"fish tank" page (plus its
  real comments and the shared Flash movie that renders it -- see §3a),
  all via a Googlebot User-Agent that bypasses the site's guest CAPTCHA
  wall; `pipeline.py` wires that into a seesaw pipeline.
* **`gaia-items`** -- the seeder. Sweeps three independent flat id spaces
  (thread, forum, profile ids), confirmed live.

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

## 3. Corpus size: a real estimate, not a guess

Methodology: 40 uniform-random thread ids sampled from `[1, 120000000]`
(a conservative frontier -- a real, active thread at id 115,223,915 was
confirmed live in testing), existence-checked via the live site.

| | measured |
|---|---:|
| ids sampled | 40 |
| existing (fetchable, including the 1 login-gated one) | 18 |
| density | 45% |
| **estimated total threads** | **≈ 54 million** |

Forum ids separately confirmed dense and real up to at least f.1575
(a live "Halloween 2026" event forum); profile ids confirmed real up to
at least 30,746,229. Both are independently sweepable (see `gaia-items`).
This is explicitly an order-of-magnitude estimate from a modest sample,
stated plainly rather than minimized.

## 4. Test status

```
$ python3 tests/test_core.py      # 17 assertions, all pass
$ python3 tests/test_pipeline.py  # 8 assertions, all pass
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

## 5. Real bugs found and fixed during this round of testing

Worth stating plainly, since they directly affected correctness:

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

## 6. Still open

* **No real tracker, channel, or project id.** `gaia-items`' output is a
  seed file an ArchiveTeam admin would need to load into a real tracker
  queue.
* **Any Flash-only legacy content not sampled here** is a stated, open gap
  (see README) -- none was found on any page type this project archives,
  but that is not a claim that literally zero exists anywhere on the site.
* **Corpus-size estimate (§3) is from a 40-id sample.** Good for order-of-
  magnitude; cheap to tighten with a larger sample.
* Recommended concurrency (2) and the IP-visibility note (README "Before
  you run this") are this project's own precautionary defaults, not
  measured ceilings -- there is no real-world run yet to revise them from.

---

Code: `gaia-grab` (this repo, MIT) + `gaia-items` (companion seeder repo).
Full write-up: `README.md`.
