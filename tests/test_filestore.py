"""The files people add, on the disk and in a bucket: the disk as a shelf and a cache, the bucket as the store."""
import io
import os
import time

import httpx
import psycopg
import pytest
from conftest import TEST_DB, role_dsn
from fake_s3 import FakeBucket
from fastapi.testclient import TestClient
from PIL import Image

from stiflyt2 import access, filestore
from stiflyt2.api.app import create_app
from stiflyt2.api.auth import Author
from stiflyt2.config import settings
from stiflyt2.domain.places import NotFound
from stiflyt2.ops import photos, tracks

AUTHOR = Author("Test Editor", "viewer")
V1 = "/api/v1"
PAGE = {"X-Stiflyt-Through": "viewer"}
BUCKET = "trial"


def jpeg(colour, size=(800, 600)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", size, colour).save(buf, "JPEG")
    return buf.getvalue()


@pytest.fixture
def shelf(tmp_path, monkeypatch):
    """A disk of its own for the files, with no bucket set up."""
    monkeypatch.setattr(settings, "photos_dir", tmp_path / "photos")
    monkeypatch.setattr(settings, "tracks_dir", tmp_path / "tracks")
    for name in ("s3_endpoint", "s3_bucket", "s3_access_key", "s3_secret_key"):
        monkeypatch.setattr(settings, name, "")
    return tmp_path


@pytest.fixture
def bucket(shelf, monkeypatch):
    """A bucket set up, on this machine."""
    fake = FakeBucket()
    monkeypatch.setattr(settings, "s3_endpoint", fake.endpoint)
    monkeypatch.setattr(settings, "s3_bucket", BUCKET)
    monkeypatch.setattr(settings, "s3_access_key", "a-key")
    monkeypatch.setattr(settings, "s3_secret_key", "its-secret")
    monkeypatch.setattr(settings, "s3_region", "hel1")
    monkeypatch.setattr(settings, "s3_addressing", "path")
    monkeypatch.setattr(settings, "s3_prefix", "")
    for name in ("HTTP_PROXY", "HTTPS_PROXY", "http_proxy", "https_proxy", "AWS_PROFILE"):
        monkeypatch.delenv(name, raising=False)
    yield fake
    fake.close()


@pytest.fixture
def conn(loaded):
    """Autocommit, as each request is a transaction of its own. The photos added are taken away afterwards."""
    with psycopg.connect(role_dsn("stiflyt2_api"), autocommit=True) as c:
        mark = c.execute("SELECT (SELECT coalesce(max(id), 0) FROM ops.undo_log), (SELECT coalesce(max(seq), 0) FROM ops.event)").fetchone()
        yield c
        with psycopg.connect(dbname=TEST_DB, autocommit=True) as owner:
            owner.execute("SET ROLE stiflyt2_owner")
            owner.execute("DELETE FROM ops.photo")
            owner.execute("DELETE FROM ops.undo_log WHERE id > %s", (mark[0],))
            owner.execute("DELETE FROM ops.event WHERE seq > %s", (mark[1],))


def added(conn, colour, **more) -> dict:
    with conn.transaction():
        return photos.add(conn, AUTHOR, jpeg(colour), lon=7.6, lat=61.7, **more)


def test_with_no_bucket_everything_is_on_the_disk(shelf):
    one = photos.path("ab" + "0" * 62, "original")
    filestore.keep(one, b"as it came")
    filestore.keep(one, b"never written twice")
    assert one.read_bytes() == b"as it came" and filestore.name(one) == f"photos/original/ab/{one.name}"
    assert filestore.bucket() is None and filestore.local(one) == one and filestore.link(one) is None
    assert filestore.local(photos.path("cd" + "0" * 62, "thumb")) is None
    assert filestore.push() == {"bucket": False, "pushed": 0, "bytes": 0, "failed": []}
    assert filestore.tidy() == {"moved": 0, "moved_bytes": 0, "dropped": 0, "dropped_bytes": 0} and one.exists()
    found = filestore.check([one, photos.path("cd" + "0" * 62, "thumb")])
    assert (found["bucket"], found["expected"], found["kept"], found["waiting"]) == (False, 2, 1, [])
    assert found["lost"] == [f"photos/thumb/cd/{'cd' + '0' * 62}.jpg"]
    with pytest.raises(ValueError, match="not among the files"):
        filestore.name(shelf / "elsewhere.txt")
    with pytest.raises(filestore.Unreachable, match="no bucket is set up"):
        filestore.try_out()


def test_a_photo_goes_to_the_bucket_and_its_original_off_the_disk(conn, bucket):
    p = added(conn, (10, 120, 60))
    thumb, shown, original = photos.paths(p["sha256"], p["ext"])
    data = original.read_bytes()
    assert all(f.exists() for f in (original, shown, thumb)) and bucket.names(BUCKET) == {}      # on the disk first, always

    told = filestore.push(photos.paths(p["sha256"], p["ext"]))
    assert (told["pushed"], told["failed"], told["moved"], told["moved_bytes"], told["dropped"]) == (3, [], 1, len(data), 0)
    assert bucket.names(BUCKET) == {filestore.name(original): len(data), filestore.name(shown): shown.stat().st_size,
                                    filestore.name(thumb): thumb.stat().st_size}
    assert bucket.objects[BUCKET][filestore.name(original)] == (data, "image/jpeg")
    # The original is in the bucket only; the thumbnail and the copy to show are still here.
    assert not original.exists() and shown.exists() and thumb.exists()
    assert filestore.push(photos.paths(p["sha256"], p["ext"]))["pushed"] == 0                    # pushed once

    # The original is sent as a link to the bucket, which gives it to whoever has the link and to nobody else.
    where, kind = photos.file(conn, p["id"], "original")
    here, link = photos.to_send(where, "original", kind)
    assert here is None and link.startswith(f"{bucket.endpoint}/{BUCKET}/photos/original/") and "X-Amz-Expires=300" in link
    got = httpx.get(link)
    assert (got.status_code, got.content, got.headers["content-type"]) == (200, data, "image/jpeg")
    assert httpx.get(link.split("?")[0]).status_code == 403 and not original.exists()           # and it is not brought back

    # The copy to show is sent from the disk; taken off the disk, it is brought back from the bucket when asked for.
    where, kind = photos.file(conn, p["id"], "1600")
    assert photos.to_send(where, "1600", kind) == (shown, None)
    seen = shown.read_bytes()
    shown.unlink()
    thumb.unlink()
    assert photos.to_send(where, "1600", kind) == (shown, None) and shown.read_bytes() == seen
    assert photos.to_send(thumb, "thumb", "image/jpeg") == (thumb, None) and thumb.exists()


def test_the_copies_to_show_stay_on_the_disk_up_to_a_size(conn, bucket, monkeypatch):
    kept = [added(conn, colour) for colour in ((200, 0, 0), (0, 200, 0), (0, 0, 200))]
    waits = added(conn, (9, 9, 9))                  # one that the bucket does not have yet
    for p in kept:
        filestore.push(photos.paths(p["sha256"], p["ext"]))
    shown = [photos.path(p["sha256"], "1600") for p in kept]
    now = time.time()
    for age, path in zip((3, 1, 2), shown, strict=True):        # shown three, one and two days ago
        os.utime(path, (now - age * 86400, now - age * 86400))
    # Room for one: the two shown longest ago go, the one shown last stays. Thumbnails stay whatever the size.
    monkeypatch.setattr(settings, "files_cache_bytes", shown[1].stat().st_size)
    told = filestore.tidy()
    assert (told["dropped"], told["moved"]) == (2, 0) and [s.exists() for s in shown] == [False, True, False]
    assert all(photos.path(p["sha256"], "thumb").exists() for p in kept)
    # A copy that is asked for again is one that was shown now: it is not the first to go.
    old = now - 5 * 86400
    os.utime(shown[1], (old, old))
    assert filestore.local(shown[1]) == shown[1] and shown[1].stat().st_mtime > now - 60
    # What the bucket lacks never goes, however full the disk.
    monkeypatch.setattr(settings, "files_cache_bytes", 0)
    filestore.tidy()
    assert not shown[1].exists() and all(f.exists() for f in photos.paths(waits["sha256"], waits["ext"]))


def test_when_the_bucket_does_not_answer_nothing_is_lost(conn, bucket):
    there = added(conn, (1, 2, 3))
    filestore.push(photos.paths(there["sha256"], there["ext"]))
    bucket.down = True
    p = added(conn, (50, 60, 70))                   # adding a photo does not wait for the bucket
    files = photos.paths(p["sha256"], p["ext"])
    filestore.push_quietly(files)                   # said in the log, and tried again at night
    assert all(f.exists() for f in files)
    with pytest.raises(filestore.Unreachable, match="the bucket could not"):
        filestore.push(files)
    with pytest.raises(filestore.Unreachable):
        filestore.push()
    # It is still sent from the disk. One whose original is in the bucket cannot be fetched meanwhile, and says so.
    where, kind = photos.file(conn, p["id"], "original")
    assert photos.to_send(where, "original", kind) == (where, None)
    gone, kind = photos.file(conn, there["id"], "original")
    with pytest.raises(NotFound, match="cannot be fetched now"):
        photos.to_send(gone, "original", kind)
    assert photos.to_send(photos.path(there["sha256"], "1600"), "1600", "image/jpeg")[0].exists()
    # The bucket is back: the night's push takes what waited.
    bucket.down = False
    told = filestore.push()
    assert (told["pushed"], told["moved"], told["failed"]) == (3, 1, []) and not files[2].exists() and files[0].exists()


def test_a_check_says_what_waits_and_what_is_lost(conn, bucket):
    a, b = added(conn, (11, 22, 33)), added(conn, (44, 55, 66))
    assert sorted(filestore.check(photos.files(conn))["waiting"]) == sorted(
        filestore.name(f) for p in (a, b) for f in photos.paths(p["sha256"], p["ext"]))
    filestore.push()
    found = filestore.check(photos.files(conn) + tracks.files(conn))
    assert (found["bucket"], found["expected"], found["kept"], found["waiting"], found["lost"]) == (True, 6, 6, [], [])
    said = filestore.status()
    assert said["bucket"] == BUCKET and said["waiting"] == [] and said["in_bucket"]["photos/original"]["files"] == 2
    assert "photos/original" not in said["disk"] and said["disk"]["photos/thumb"]["files"] == 2
    # A thumbnail the bucket has lost is on the disk still: it waits. An original it has lost is in neither.
    thumb, original = (filestore.name(photos.path(a["sha256"], size, a["ext"])) for size in ("thumb", "original"))
    del bucket.objects[BUCKET][thumb], bucket.objects[BUCKET][original]
    found = filestore.check(photos.files(conn))
    assert (found["kept"], found["waiting"], found["lost"]) == (4, [thumb], [original])
    # A listing comes a page at a time.
    bucket.page = 2
    assert len(filestore.listing()) == 4 and len(filestore.listing("photos/thumb/")) == 1


def test_a_track_is_kept_on_the_disk_and_copied_to_the_bucket(bucket):
    gpx = tracks.path("ef" + "1" * 62)
    filestore.keep(gpx, b"<gpx/>")
    told = filestore.push()
    assert (told["pushed"], told["moved"], told["dropped"]) == (1, 0, 0) and gpx.exists()        # small: it stays
    assert bucket.objects[BUCKET][f"tracks/ef/{gpx.name}"] == (b"<gpx/>", "application/gpx+xml")
    gpx.unlink()                                    # on a new server: brought back when asked for
    assert filestore.local(gpx) == gpx and gpx.read_bytes() == b"<gpx/>"


def test_the_nightly_copies_go_to_the_bucket_and_the_newest_are_kept(bucket, tmp_path):
    for night in ("20261127", "20261128", "20261129"):
        (tmp_path / f"overlay-stiflyt2-{night}.dump").write_bytes(night.encode() * 10)
        told = filestore.backup(tmp_path / f"overlay-stiflyt2-{night}.dump", keep_newest=2)
    (tmp_path / "tool-stiflyt2-20261129.dump").write_bytes(b"tool")
    filestore.backup(tmp_path / "tool-stiflyt2-20261129.dump", keep_newest=2)
    assert told == {"copied": "backups/overlay-stiflyt2-20261129.dump", "bytes": 80, "taken_away": 1}
    assert sorted(bucket.names(BUCKET)) == ["backups/overlay-stiflyt2-20261128.dump", "backups/overlay-stiflyt2-20261129.dump",
                                            "backups/tool-stiflyt2-20261129.dump"]
    assert filestore.push()["pushed"] == 0          # the copies are no files of the disk's: a push leaves them be


def test_a_bucket_is_tried_before_it_is_trusted(bucket):
    said = filestore.try_out()
    assert said[0] == f"put a file in {BUCKET}" and "the bucket is private" in said[-2] and bucket.names(BUCKET) == {}
    bucket.open_to_all = True
    with pytest.raises(filestore.Unreachable, match="gives its files to anybody"):
        filestore.try_out()
    bucket.open_to_all, bucket.down = False, True
    with pytest.raises(filestore.Unreachable, match="the bucket could not take a file"):
        filestore.try_out()


def test_a_name_in_the_bucket_can_have_something_before_it(bucket, monkeypatch):
    monkeypatch.setattr(settings, "s3_prefix", "stiflyt2/")
    one = photos.path("aa" + "2" * 62, "thumb")
    filestore.keep(one, b"small")
    assert filestore.push()["pushed"] == 1 and list(bucket.names(BUCKET)) == [f"stiflyt2/photos/thumb/aa/{one.name}"]
    assert filestore.listing() == {f"photos/thumb/aa/{one.name}": 5} and filestore.held(filestore.name(one)) == 5


def test_over_http_an_original_in_the_bucket_is_answered_with_the_way_there(conn, bucket, monkeypatch):
    monkeypatch.setattr(settings, "editor", "Test Editor")
    data = jpeg((77, 88, 99))
    with psycopg.connect(dbname=TEST_DB, autocommit=True) as owner, TestClient(create_app()) as client:
        owner.execute("SET ROLE stiflyt2_owner")
        try:
            access.set_state(owner, "photos", "all", "test")
            made = client.post(f"{V1}/photos", params={"lon": 7.6, "lat": 61.7}, content=data, headers={**PAGE, "Content-Type": "image/jpeg"})
            assert made.status_code == 201
            p = made.json()
            # Answered at once; its files went to the bucket right after, and the original off the disk.
            assert len(bucket.names(BUCKET)) == 3 and not photos.path(p["sha256"], "original", p["ext"]).exists()
            thumb = client.get(f"{V1}/photos/{p['id']}/thumb")
            assert thumb.status_code == 200 and "immutable" in thumb.headers["cache-control"]
            way = client.get(f"{V1}/photos/{p['id']}/original", follow_redirects=False)
            assert way.status_code == 307 and way.headers["cache-control"] == "private, no-store"
            assert way.headers["location"].startswith(f"{bucket.endpoint}/{BUCKET}/photos/original/")
            assert httpx.get(way.headers["location"]).content == data
            # The same photo added again is the one that is kept: nothing is pushed anew.
            asked = len(bucket.asked)
            again = client.post(f"{V1}/photos", content=data, headers={**PAGE, "Content-Type": "image/jpeg"})
            assert again.status_code == 201 and again.json()["id"] == p["id"] and len(bucket.names(BUCKET)) == 3
            assert not [a for a in bucket.asked[asked:] if a.startswith("PUT")]
        finally:
            owner.execute("DELETE FROM access.feature WHERE key = 'photos'")


def test_the_nightly_command_pushes_copies_and_checks_and_says_what_is_wrong(conn, bucket, tmp_path):
    from typer.testing import CliRunner

    from stiflyt2.cli import app

    run = CliRunner()
    p = added(conn, (123, 45, 67))
    (tmp_path / "overlay-stiflyt2_test-20261130.dump").write_bytes(b"the routes")
    (tmp_path / "tool-stiflyt2_test-20261130.dump").write_bytes(b"the rest")
    night = run.invoke(app, ["files", "nightly", "--backups", str(tmp_path)])
    assert night.exit_code == 0, night.output
    assert "pushed 3 files" in night.output and "off the disk: 1 originals" in night.output
    assert "3 of 3 files of photos and tracks are in the bucket" in night.output
    assert {"backups/overlay-stiflyt2_test-20261130.dump", "backups/tool-stiflyt2_test-20261130.dump"} <= set(bucket.names(BUCKET))
    said = run.invoke(app, ["files", "status"])
    assert said.exit_code == 0 and f"bucket: {BUCKET}" in said.output and "everything on disk is in the bucket" in said.output
    assert run.invoke(app, ["files", "check"]).exit_code == 0 and "the bucket works" in run.invoke(app, ["files", "try"]).output
    # A file the bucket has lost, and that is not on the disk: the night says so, and exits as failed.
    del bucket.objects[BUCKET][filestore.name(photos.path(p["sha256"], "original", p["ext"]))]
    night = run.invoke(app, ["files", "nightly", "--backups", str(tmp_path)])
    assert night.exit_code == 1 and "1 files are neither on disk nor in the bucket" in night.output
    # The bucket away: said, and failed, with nothing changed on the disk.
    bucket.down = True
    night = run.invoke(app, ["files", "nightly", "--backups", str(tmp_path)])
    assert night.exit_code == 1 and "the bucket could not" in night.output and photos.path(p["sha256"], "thumb").exists()


def test_with_no_bucket_the_nightly_command_says_so_and_does_nothing(shelf):
    from typer.testing import CliRunner

    from stiflyt2.cli import app

    night = CliRunner().invoke(app, ["files", "nightly"])
    assert night.exit_code == 0 and "no bucket is set up" in night.output
    assert "bucket: none set up" in CliRunner().invoke(app, ["files", "status"]).output
