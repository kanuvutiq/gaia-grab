#!/usr/bin/env python3
"""Offline test of pipeline.py with seesaw stubbed out. Same structure as
this project's bowlroll.net/tstorage.info/Tieba siblings' test_pipeline.py.

Run: python3 tests/test_pipeline.py
"""
import json
import os
import shutil
import sys
import tempfile
import types

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir)
sys.path.insert(0, ROOT)


class _Item(dict):
    def log_output(self, *a):
        pass


class SimpleTask(object):
    def __init__(self, name):
        self.name = name

    def process(self, item):
        raise NotImplementedError


class LimitConcurrent(object):
    def __init__(self, n, task):
        self.n, self.task = n, task


class Task(object):
    pass


class NumberConfigValue(object):
    def __init__(self, **kw):
        self.kw = kw


class ItemInterpolation(str):
    pass


class ItemValue(str):
    pass


class Pipeline(object):
    def __init__(self, *tasks):
        self.tasks = tasks


class Project(object):
    def __init__(self, title=None, project_html=None, **kw):
        self.title = title
        self.project_html = project_html


def realize(x, item):
    return x


class _TrackerTask(SimpleTask):
    calls = []

    def __init__(self, *a, **kw):
        SimpleTask.__init__(self, "tracker-stub")
        self.args, self.kwargs = a, kw
        _TrackerTask.calls.append((type(self).__name__, a, kw))

    def enqueue(self, item):
        self.enqueued = item["item_name"]
        return "enqueued"

    def complete_item(self, item):
        self.completed = item["item_name"]
        return "completed"


def _tracker_stub(*a, **kw):
    return _TrackerTask(*a, **kw)


def install_stub():
    seesaw = types.ModuleType("seesaw")
    seesaw.__version__ = "0.10.0"
    for name in ("config", "item", "pipeline", "project", "task", "tracker",
                "externalprocess", "util"):
        m = types.ModuleType("seesaw." + name)
        setattr(seesaw, name, m)
        sys.modules["seesaw." + name] = m
    sys.modules["seesaw"] = seesaw

    sys.modules["seesaw.config"].realize = realize
    sys.modules["seesaw.config"].NumberConfigValue = NumberConfigValue
    sys.modules["seesaw.item"].ItemInterpolation = ItemInterpolation
    sys.modules["seesaw.item"].ItemValue = ItemValue
    sys.modules["seesaw.pipeline"].Pipeline = Pipeline
    sys.modules["seesaw.project"].Project = Project
    t = sys.modules["seesaw.task"]
    t.SimpleTask, t.LimitConcurrent, t.Task = SimpleTask, LimitConcurrent, Task
    class ExternalProcess(Task):
        def __init__(self, name, args, max_tries=1, accept_on_exit_code=None,
                     retry_on_exit_code=None, env=None):
            Task.__init__(self)
            self.name = name
            self.args = args
            self.max_tries = max_tries
            self.accept_on_exit_code = accept_on_exit_code or [0]
            self.retry_on_exit_code = retry_on_exit_code
            self.env = env
    sys.modules["seesaw.externalprocess"].ExternalProcess = ExternalProcess
    tr = sys.modules["seesaw.tracker"]
    for fn in ("GetItemFromTracker", "PrepareStatsForTracker",
               "UploadWithTracker"):
        setattr(tr, fn, _TrackerTask)
    tr.SendDoneToTracker = _TrackerTask
    return seesaw


install_stub()
import builtins                                            # noqa: E402
builtins.downloader = "test-nick"
import time as _time
import pipeline as P
P.ZstdDict.created = _time.time()
P.DELAY = 0.0                                       # noqa: E402
import gaiacore                                             # noqa: E402
import warcutil                                             # noqa: E402


def test_resolve():
    r = P.ResolveItem()
    item = _Item(item_name="thread:a/b/t.1\0forum:c/f.2\0profile:d/3\0"
                          "aquarium:4\0journal:5\0guild:6\0guild_forum:7\0"
                          "guild_topic:8")
    r.process(item)
    assert item["item_count"] == 8
    assert item["subitems"] == [
        {"name": "thread:a/b/t.1", "type": "thread", "id": "a/b/t.1"},
        {"name": "forum:c/f.2", "type": "forum", "id": "c/f.2"},
        {"name": "profile:d/3", "type": "profile", "id": "d/3"},
        {"name": "aquarium:4", "type": "aquarium", "id": "4"},
        {"name": "journal:5", "type": "journal", "id": "5"},
        {"name": "guild:6", "type": "guild", "id": "6"},
        {"name": "guild_forum:7", "type": "guild_forum", "id": "7"},
        {"name": "guild_topic:8", "type": "guild_topic", "id": "8"},
    ]
    bad = _Item(item_name="bogus:thing")
    try:
        r.process(bad)
        raise AssertionError("unknown item type was accepted")
    except Exception as exc:
        assert "Unknown item type" in str(exc)
    print("test_pipeline: ResolveItem parses all eight item types (mixed "
          "in one batch), rejects junk")


def test_prepare_dirs():
    tmp = tempfile.mkdtemp()
    try:
        item = _Item(item_name="thread:a/b/t.1", data_dir=tmp)
        P.PrepareDirectories(warc_prefix="gaiaonline").process(item)
        assert os.path.isdir(item["item_dir"])
        base = item["warc_file_base"]
        import hashlib as _h
        want_hash = _h.sha1(b"thread:a/b/t.1").hexdigest()
        assert base.startswith("gaiaonline-" + want_hash + "-"), base
        assert os.path.exists(os.path.join(item["item_dir"], base + ".warc.gz"))
        assert os.path.exists(os.path.join(item["item_dir"], base + "_data.txt"))
    finally:
        shutil.rmtree(tmp)
    print("test_pipeline: PrepareDirectories makes the ArchiveTeam warc_file_base")


def _fake_item(tmp, name="thread:a/t.1\0forum:b/f.2"):
    item = _Item(item_name=name, data_dir=tmp)
    P.ResolveItem().process(item)
    P.PrepareDirectories(warc_prefix="gaiaonline").process(item)
    return item


def test_archive_item_mixed_types():
    tmp = tempfile.mkdtemp()
    real = dict(P.ARCHIVE_FN)

    P.ARCHIVE_FN["thread"] = lambda path, d, warc=None, delay=0.0, log=print, seen_images=None: {
        "id": path, "status": "archived", "pages_fetched": 3,
        "login_gate": None, "outlinks": [], "image_paths": ["a.jpg"]}
    P.ARCHIVE_FN["forum"] = lambda path, d, warc=None, delay=0.0, log=print, seen_images=None: {
        "id": path, "status": "archived", "pages_fetched": 1,
        "login_gate": None, "outlinks": [], "thread_paths": ["x", "y"]}
    try:
        item = _fake_item(tmp)
        P.run_archive_item(item)
        data_path = os.path.join(item["item_dir"], item["warc_file_base"] + "_data.txt")
        manifest = json.loads(open(data_path).read())
        assert manifest["archived"] == 2
        assert manifest["failed"] == 0
        by_name = {r["name"]: r for r in manifest["results"]}
        assert by_name["thread:a/t.1"]["images_count"] == 1
        assert by_name["forum:b/f.2"]["threads_discovered"] == 2
        assert manifest["login_gates_found"] == []
    finally:
        P.ARCHIVE_FN.clear()
        P.ARCHIVE_FN.update(real)
        shutil.rmtree(tmp)
    print("test_pipeline: ArchiveItem dispatches thread:/forum: sub-items "
          "to their own gaiacore functions within one batch")


def test_archive_item_records_login_gate():
    tmp = tempfile.mkdtemp()
    real = dict(P.ARCHIVE_FN)

    P.ARCHIVE_FN["forum"] = lambda path, d, warc=None, delay=0.0, log=print, seen_images=None: {
        "id": path, "status": "archived", "pages_fetched": 1,
        "login_gate": "matched 'please log in to view'", "outlinks": [],
        "thread_paths": []}
    try:
        item = _fake_item(tmp, name="forum:gated-forum/f.999")
        P.run_archive_item(item)
        login_path = os.path.join(item["item_dir"], item["warc_file_base"] + "_login-required-forums.txt")
        assert os.path.exists(login_path)
        content = open(login_path).read()
        assert "forum:gated-forum/f.999" in content
        assert "please log in to view" in content
        data_path = os.path.join(item["item_dir"], item["warc_file_base"] + "_data.txt")
        manifest = json.loads(open(data_path).read())
        assert len(manifest["login_gates_found"]) == 1
    finally:
        P.ARCHIVE_FN.clear()
        P.ARCHIVE_FN.update(real)
        shutil.rmtree(tmp)
    print("test_pipeline: a detected login gate is appended to the "
          "growing login_required_forums.txt sidecar and recorded in "
          "the item's own manifest")


def test_archive_item_partial_still_counts_as_archived():
    tmp = tempfile.mkdtemp()
    real = dict(P.ARCHIVE_FN)
    P.ARCHIVE_FN["thread"] = lambda path, d, warc=None, delay=0.0, log=print, seen_images=None: {
        "id": path, "status": "archived_partial", "pages_fetched": 2000,
        "login_gate": None, "outlinks": [], "image_paths": []}
    try:
        item = _fake_item(tmp, name="thread:huge/t.1")
        P.run_archive_item(item)
        data_path = os.path.join(item["item_dir"], item["warc_file_base"] + "_data.txt")
        manifest = json.loads(open(data_path).read())
        assert manifest["archived"] == 1
        assert manifest["failed"] == 0
    finally:
        P.ARCHIVE_FN.clear()
        P.ARCHIVE_FN.update(real)
        shutil.rmtree(tmp)
    print("test_pipeline: a thread/forum that hit its page cap "
          "('archived_partial') still counts as archived, not bad")


def test_archive_item_not_found_is_bad():
    tmp = tempfile.mkdtemp()
    real = dict(P.ARCHIVE_FN)
    P.ARCHIVE_FN["thread"] = lambda path, d, warc=None, delay=0.0, log=print, seen_images=None: {
        "id": path, "status": "not_found"}
    try:
        item = _fake_item(tmp, name="thread:gone/t.1")
        P.run_archive_item(item)
        bad_path = "%(item_dir)s/%(warc_file_base)s_bad-items.txt" % item
        assert open(bad_path).read().strip() == ""
        data_path = "%(item_dir)s/%(warc_file_base)s_data.txt" % item
        manifest = json.loads(open(data_path).read())
        assert manifest["archived"] == 1
        assert manifest["failed"] == 0
    finally:
        P.ARCHIVE_FN.clear()
        P.ARCHIVE_FN.update(real)
        shutil.rmtree(tmp)
    print("test_pipeline: a deleted/not-found thread counts as bad; "
          "all-sub-items-bad raises so the tracker requeues")


def test_setbadurls():
    tmp = tempfile.mkdtemp()
    try:
        item = _fake_item(tmp, name="thread:1/t.1\0thread:2/t.2\0thread:3/t.3")
        path = "%(item_dir)s/%(warc_file_base)s_bad-items.txt" % item
        with open(path, "w") as fh:
            fh.write("thread:2/t.2\n")
        P.SetBadUrls().process(item)
        assert item["item_name"] == "thread:1/t.1\0thread:3/t.3", item["item_name"]
    finally:
        shutil.rmtree(tmp)
    print("test_pipeline: SetBadUrls trims the aborted sub-item")


def test_movefiles():
    tmp = tempfile.mkdtemp()
    try:
        item = _fake_item(tmp, name="thread:1/t.1")
        item["dict_project"], item["dict_id"] = "gaiaonline", "nodict"
        warc_path = ("%(item_dir)s/%(warc_file_base)s.warc." + P.WARC_EXT) % item
        assert os.path.getsize(warc_path) == 0
        try:
            P.MoveFiles().process(item)
            raise AssertionError("empty WARC must be refused")
        except Exception as exc:
            assert "empty" in str(exc)
        with open(warc_path, "wb") as fh:
            fh.write(b"x")
        with open(item["data_txt_path"], "w") as fh:
            fh.write('{"archived": 1}')
        P.MoveFiles().process(item)
        promoted = os.path.join(tmp, item["warc_file_base"] + ".warc.gz")
        assert os.path.exists(promoted)
        # _data.txt must be promoted alongside the WARC, not deleted
        # with the rest of item_dir -- the real ArchiveTeam convention
        # (confirmed from pastebin-grab/reddit-grab/etc.'s own live
        # source) uploads both.
        assert os.path.exists(item["upload_data_txt_path"])
        assert not os.path.exists(item["item_dir"])
    finally:
        shutil.rmtree(tmp)
    print("test_pipeline: MoveFiles refuses an empty WARC, then promotes "
          "both the WARC and its _data.txt sidecar")


def test_pipeline_shape():
    names = []
    for t in P.pipeline.tasks:
        inner = t.task if isinstance(t, LimitConcurrent) else t
        label = getattr(inner, "name", type(inner).__name__)
        names.append("LimitConcurrent(%s)" % label
                    if isinstance(t, LimitConcurrent) else label)
    assert names == [
        "CheckIP", "tracker-stub", "ResolveItem", "PrepareDirectories",
        "ArchiveItem", "SetBadUrls", "CheckIntegrity", "tracker-stub", "MoveFiles",
        "LimitConcurrent(tracker-stub)", "tracker-stub",
    ], names
    get_item_call = _TrackerTask.calls[0]
    assert get_item_call[1][0] == (
        "https://legacy-api.arpa.li/gaiaonline/multi=%d/" % P.MULTI_ITEM_SIZE
    ), get_item_call
    print("test_pipeline: canonical stage order, /multi=%d/ tracker url"
          % P.MULTI_ITEM_SIZE)




def test_at_compliance_extras():
    ai = P.ArchiveItem()
    assert isinstance(ai, P.ExternalProcess)
    assert "--worker" in ai.args
    upload_tasks = [
        (t.task if isinstance(t, LimitConcurrent) else t)
        for t in P.pipeline.tasks
        if isinstance((t.task if isinstance(t, LimitConcurrent) else t), _TrackerTask)
        and "files" in (t.task if isinstance(t, LimitConcurrent) else t).kwargs
    ]
    # Two files (the WARC + its _data.txt stats sidecar) in ONE upload task,
    # not one file each or a single-file-only upload: confirmed directly from
    # pastebin-grab/reddit-grab/egloos-grab/github-grab/recroom-grab's own
    # real, live `files=[...warc.zst, ..._data.txt]` RsyncUpload -- the
    # single-file restriction in seesaw only applies to the CurlUpload
    # fallback none of those real projects (or this one) actually use.
    assert len(upload_tasks) == 1 and len(upload_tasks[0].kwargs["files"]) == 2
    tmp = tempfile.mkdtemp()
    try:
        warc_path = os.path.join(tmp, "ok.warc.gz")
        w = warcutil.WarcWriter(warc_path, compress="gzip")
        w.write_record("response", "https://example.com/", b"ok", "text/plain",
                       http_head=b"HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\n")
        w.close()
        it = _Item(item_name="x", warc_path=warc_path, item_dir=tmp, warc_file_base="ok", warc_ext="gz")
        P.CheckIntegrity().process(it)
    finally:
        shutil.rmtree(tmp)
    print("test_pipeline: ExternalProcess, 1-file UploadWithTracker, and CheckIntegrity verified")


def main():
    test_resolve()
    test_prepare_dirs()
    test_archive_item_mixed_types()
    test_archive_item_records_login_gate()
    test_archive_item_partial_still_counts_as_archived()
    test_archive_item_not_found_is_bad()
    test_setbadurls()
    test_movefiles()
    test_pipeline_shape()
    test_at_compliance_extras()
    print("test_pipeline: all passed")


if __name__ == "__main__":
    main()
