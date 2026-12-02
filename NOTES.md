# Internal development notes (not part of the project submission)

This file keeps the bug/discovery history that used to live in README.md
and SUBMISSION.md, on the theory that it's genuinely useful for avoiding
the same mistakes on future projects, but isn't something a reviewer or
operator of *this* project needs to read. See README.md/SUBMISSION.md for
the current, factual state of the project.

## Bugs found and fixed during this project's own development/testing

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
   currently-registered owner.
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
   for each. General lesson: never trust a self-referential control link
   on a page to NOT embed something that looks like real content (an
   offset, a page number) -- match content precisely, compare sets, don't
   trust raw-text/count-based heuristics.
4. **Guild member lists only ever fetched page 1**, found during a
   broader post-fix audit. The member list paginates (confirmed live,
   20/page). Fixed.
5. **A dedup-ordering bug**: `fetch_image`'s duplicate check ran before
   the raw-space URL-encoding fix, but storage happened after -- so the
   exact same raw, unencoded URL (the normal case) could never be
   recognized as a repeat on its second occurrence, silently losing the
   `revisit` record a real duplicate should get (the image itself was
   still captured correctly, just redundantly). Fixed by applying the
   encoding fix before the dedup check, consistently. General lesson:
   a dedup key must be built the exact same way at every call site, in
   the exact same order relative to any normalization step.
6. **A stale module docstring**: this file's own top-of-file
   documentation still claimed "no Flash content was found anywhere,"
   unchanged since before the Aquarium was found, and never mentioned
   Journals or Guilds at all. Fixed. General lesson: a docstring claiming
   "X was not found" needs to be revisited every time a new subsystem is
   found, since it silently goes stale otherwise.

## More bugs found and fixed (from SUBMISSION.md's own history)

* **An off-by-one in page counting**: an empty/past-the-end page was being
  counted as "fetched" before the code checked whether it actually had any
  content, in both the thread and forum walkers. Fixed, caught by this
  project's own tests.
* **A login-gated page was being misreported as `not_found`**: the
  original code checked for a 404-style "not found" condition before ever
  checking for a login gate, so a real confirmed gate would have been
  silently misclassified as a deleted thread -- directly defeating the
  point of detecting it at all. Fixed: the login gate is now checked
  first, unconditionally, on every item.
* **A URL-encoding bug** (same class as tstorage.info's own): old, often
  Photobucket-hosted, image URLs with literal unencoded spaces crashed
  the fetch outright. Fixed.
* **`profile` was missing from the login-gate sidecar's tracked item
  types** in `pipeline.py`, contradicting that same code's own stated
  intent ("every item this pipeline ever processes is checked"). Fixed.

Two things were investigated and found to be correct, not bugs, worth
recording so they aren't re-litigated later: a power-user journal account
with 1,016 real entries was fetched correctly in one single page (the
archive listing does NOT paginate, confirmed directly against this much
larger case, not just the original 13-entry sample); and other loose
substring-match patterns elsewhere in the codebase were re-checked for
the same self-referential-link risk the thread pagination bug had, and
found clean in each case checked.

## Discovery narrative (how incomplete early versions of this project were)

Early versions of this project covered only threads/forums/profiles and
believed that was the complete site. Checking more broadly (prompted by
direct operator questions, not a systematic spec) surfaced two entire
missing subsystems (Journals, Guilds) and one missing content type
(Aquarium/Flash) that a purely code-reading-based review had missed
entirely. Lesson for future projects: a "what does this site actually
have" pass driven by manually browsing the real site (not just reading
API/endpoint lists) is worth doing before declaring a project complete,
even after the known endpoints all work correctly.
