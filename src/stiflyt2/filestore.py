"""Where the files people add are kept: photos, GPX tracks, the files reports were written as, and the scans of the
guidebooks.

Each file is kept once, by the digest of what is in it, so a file never changes. It is written to the server's disk
first, always: adding a file waits for nothing else. Where a bucket is set up (object storage that speaks S3: the
settings `s3_*`), the disk is a shelf and a cache, and the bucket is the store:

- a file on disk that the bucket lacks is pushed there, right after it was added and every night;
- an original photo is taken off the disk once the bucket has it, and is then fetched straight from the bucket by a
  link that holds for a few minutes;
- the copies of photos to show stay on disk up to a size (`files_cache_bytes`): the least recently shown go first,
  and are fetched again when somebody asks for them;
- thumbnails and tracks stay on disk: they are small, and the bucket is their copy off the server; so do the books,
  which pages are taken from as they are asked for.

With no bucket set up, everything is on the disk, as before, and nothing here reaches out.

This module knows nothing of what a photo or a track is. It is given a path; which directory the path is under
(`settings.photos_dir`, `settings.tracks_dir`, `settings.books_dir`) says what the file is called in the bucket and
how it is treated.
"""
from __future__ import annotations

import logging
import os
import time
import uuid
from collections.abc import Iterable
from functools import lru_cache
from pathlib import Path

from stiflyt2 import refusals
from stiflyt2.config import settings

log = logging.getLogger(__name__)

ALWAYS, CACHE, MOVED = "always", "cache", "moved"
# How a file is treated on the disk once the bucket has it, by what its name in the bucket begins with. Anything
# else stays on the disk always.
_POLICY = (("photos/original/", MOVED), ("photos/1600/", CACHE), ("documents/", MOVED))
_TYPES = {"jpg": "image/jpeg", "png": "image/png", "heic": "image/heic", "webp": "image/webp",
          "gpx": "application/gpx+xml", "pdf": "application/pdf", "gpkg": "application/geopackage+sqlite3",
          "gz": "application/gzip", "json": "application/json",
          "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document", "doc": "application/msword",
          "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "xls": "application/vnd.ms-excel",
          "odt": "application/vnd.oasis.opendocument.text", "ods": "application/vnd.oasis.opendocument.spreadsheet",
          "pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation", "rtf": "application/rtf",
          "txt": "text/plain"}
BACKUPS = "backups/"            # the nightly copies of the database, beside the files
GIVE_UP_AFTER = 3               # files in a row that could not be pushed: the bucket is not there, stop asking


class Unreachable(refusals.Unavailable):
    """The bucket did not answer, or refused what was asked."""


# ---- names ----

def _roots() -> dict[str, Path]:
    return {"photos": Path(settings.photos_dir), "tracks": Path(settings.tracks_dir), "books": Path(settings.books_dir),
            "documents": Path(settings.documents_dir)}


def name(path: Path) -> str:
    """What a file on the disk is called in the bucket: what it is (photos, tracks), and where it lies under that."""
    whole = Path(path).resolve()
    for what, root in _roots().items():
        try:
            return f"{what}/{whole.relative_to(root.resolve()).as_posix()}"
        except ValueError:
            continue
    raise ValueError(f"{path} is not among the files that are kept")


def policy(named: str) -> str:
    return next((how for begins, how in _POLICY if named.startswith(begins)), ALWAYS)


def _key(named: str) -> str:
    return f"{settings.s3_prefix}{named}"


def keep(path: Path, data: bytes) -> None:
    """Write a file once, whole: to a name of its own first, then into place. One that is there is left as it is."""
    path = Path(path)
    if path.exists():
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_name(f".{path.name}.{uuid.uuid4().hex}")
    part.write_bytes(data)
    os.replace(part, path)


# ---- the bucket ----

@lru_cache(maxsize=4)
def _client(endpoint: str, access: str, secret: str, region: str, addressing: str):
    # Read only where a bucket is set up.
    import boto3
    from botocore.config import Config

    common = {"signature_version": "s3v4", "s3": {"addressing_style": addressing}, "connect_timeout": 5,
              "read_timeout": 60, "retries": {"max_attempts": 2}}
    try:
        # Checksums only where the service asks for them: the newer default (a checksum trailer on every upload)
        # is refused by several services that speak S3 without being Amazon's.
        config = Config(**common, request_checksum_calculation="when_required", response_checksum_validation="when_required")
    except TypeError:                               # an older botocore, which sends none of its own accord
        config = Config(**common)
    return boto3.client("s3", endpoint_url=endpoint, aws_access_key_id=access, aws_secret_access_key=secret,
                        region_name=region, config=config)


def bucket():
    """The bucket's client, or None where no bucket is set up."""
    if not (settings.s3_endpoint and settings.s3_bucket):
        return None
    # The region is the first word of the service's name where none is said (hel1.example.com: hel1).
    region = settings.s3_region or settings.s3_endpoint.split("//")[-1].split(".")[0]
    return _client(settings.s3_endpoint, settings.s3_access_key, settings.s3_secret_key, region, settings.s3_addressing)


def _asked(what: str, call):
    from botocore.exceptions import BotoCoreError, ClientError

    try:
        return call()
    except (BotoCoreError, ClientError, OSError) as err:
        raise Unreachable(f"the bucket could not {what}: {err}") from err


def held(named: str) -> int | None:
    """How large the bucket's copy of a file is, in bytes; None where it has none."""
    from botocore.exceptions import ClientError

    s3 = bucket()
    try:
        return _asked("say what it has", lambda: s3.head_object(Bucket=settings.s3_bucket, Key=_key(named)))["ContentLength"]
    except Unreachable as err:
        cause = err.__cause__
        if isinstance(cause, ClientError) and cause.response.get("ResponseMetadata", {}).get("HTTPStatusCode") == 404:
            return None
        raise


def listing(begins: str = "") -> dict[str, int]:
    """Every file the bucket has whose name begins so, with its size: names as `name` gives them."""
    s3, found, cut = bucket(), {}, len(settings.s3_prefix)
    pages = s3.get_paginator("list_objects_v2").paginate(Bucket=settings.s3_bucket, Prefix=_key(begins))
    for page in _asked("list what it has", lambda: list(pages)):
        for o in page.get("Contents", []):
            found[o["Key"][cut:]] = o["Size"]
    return found


def store(path: Path, named: str | None = None) -> int:
    """Put a file in the bucket, and make sure it arrived whole. Gives its size."""
    s3, named = bucket(), named or name(path)
    size = Path(path).stat().st_size
    kind = _TYPES.get(Path(path).suffix.lstrip(".").lower(), "application/octet-stream")
    with open(path, "rb") as body:
        _asked("take a file", lambda: s3.put_object(
            Bucket=settings.s3_bucket, Key=_key(named), Body=body, ContentLength=size, ContentType=kind,
            CacheControl="private, max-age=31536000, immutable"))
    if held(named) != size:
        raise Unreachable(f"the bucket did not keep {named} whole")
    return size


def fetch(path: Path) -> bool:
    """Bring a file back to the disk from the bucket. False where the bucket has none."""
    s3, named = bucket(), name(path)
    from botocore.exceptions import ClientError

    try:
        got = _asked("give a file", lambda: s3.get_object(Bucket=settings.s3_bucket, Key=_key(named)))
        data = _asked("give a file", got["Body"].read)
    except Unreachable as err:
        cause = err.__cause__
        if isinstance(cause, ClientError) and cause.response.get("ResponseMetadata", {}).get("HTTPStatusCode") == 404:
            return False
        raise
    keep(path, data)
    return True


# ---- what the rest of the tool asks ----

def local(path: Path, fetch_it: bool = True) -> Path | None:
    """A file on this server's disk, to read or to send: brought back from the bucket where it is not here and
    `fetch_it` says so. None where it is neither here nor (reachably) there."""
    path = Path(path)
    if path.exists():
        if policy(name(path)) == CACHE and time.time() - path.stat().st_mtime > 86400:
            os.utime(path)                      # shown again: it is not the first to go when the cache is full
        return path
    if not fetch_it or bucket() is None:
        return None
    try:
        return path if fetch(path) else None
    except Unreachable as err:
        log.warning("%s", err)
        return None


def link(path: Path, content_type: str | None = None) -> str | None:
    """An address the file can be fetched from straight out of the bucket, for `s3_link_seconds`. None where there
    is no bucket, or it has no such file, or it cannot be reached."""
    s3 = bucket()
    if s3 is None:
        return None
    named = name(path)
    try:
        if held(named) is None:
            return None
    except Unreachable as err:
        log.warning("%s", err)
        return None
    params = {"Bucket": settings.s3_bucket, "Key": _key(named)}
    if content_type:
        params["ResponseContentType"] = content_type
    return s3.generate_presigned_url("get_object", Params=params, ExpiresIn=settings.s3_link_seconds)


def _on_disk() -> dict[str, Path]:
    found = {}
    for what, root in _roots().items():
        if root.is_dir():
            for path in root.rglob("*"):
                if path.is_file() and not path.name.startswith("."):
                    found[f"{what}/{path.relative_to(root).as_posix()}"] = path
    return found


def tidy(has: dict[str, int] | None = None) -> dict:
    """Take off the disk what need not be on it: an original the bucket has whole, and the copies to show that
    were shown longest ago, where they are more than `files_cache_bytes` together. Nothing the bucket lacks goes."""
    told = {"moved": 0, "moved_bytes": 0, "dropped": 0, "dropped_bytes": 0}
    if bucket() is None:
        return told
    has = listing() if has is None else has
    cached = []
    for named, path in _on_disk().items():
        size, how = path.stat().st_size, policy(named)
        if has.get(named) != size:
            continue                                # the bucket has no whole copy: it stays
        if how == MOVED:
            path.unlink()
            told["moved"] += 1
            told["moved_bytes"] += size
        elif how == CACHE:
            cached.append((path.stat().st_mtime, size, path))
    over = sum(size for _, size, _ in cached) - settings.files_cache_bytes
    for _, size, path in sorted(cached, key=lambda c: c[0]):
        if over <= 0:
            break
        path.unlink()
        over -= size
        told["dropped"] += 1
        told["dropped_bytes"] += size
    return told


def push(paths: Iterable[Path] | None = None) -> dict:
    """Put in the bucket what is on the disk and not there: the files named, or all of them. Then the disk is
    tidied. A file that could not be pushed stays on the disk, and is told of (`failed`)."""
    told = {"bucket": bucket() is not None, "pushed": 0, "bytes": 0, "failed": []}
    if not told["bucket"]:
        return told
    if paths is None:
        has, wanted = listing(), _on_disk()
    else:
        wanted = {name(p): Path(p) for p in paths if Path(p).exists()}
        has = {n: size for n in wanted if (size := held(n)) is not None}
    in_a_row = 0
    for named, path in sorted(wanted.items()):
        if has.get(named) == path.stat().st_size:
            continue
        try:
            has[named] = store(path, named)
            told["pushed"] += 1
            told["bytes"] += has[named]
            in_a_row = 0
        except Unreachable as err:
            told["failed"].append(f"{named}: {err}")
            in_a_row += 1
            if in_a_row >= GIVE_UP_AFTER:
                told["failed"].append("gave up: the bucket does not take files now")
                break
    told.update(tidy(has if paths is None else {**listing("photos/1600/"), **has}))
    return told


def push_quietly(paths: Iterable[Path]) -> None:
    """Push some files after they were added, in the background: what goes wrong is noted and tried again at night."""
    try:
        told = push(list(paths))
        for failed in told["failed"]:
            log.warning("not pushed to the bucket yet: %s", failed)
    except (Unreachable, OSError, ValueError) as err:       # the files are on the disk: nothing is lost by this
        log.warning("not pushed to the bucket yet: %s", err)


def check(expected: Iterable[Path]) -> dict:
    """Whether every file that is to be kept is: in the bucket (or, with no bucket, on the disk). `waiting` are on
    the disk and not in the bucket yet; `lost` are in neither."""
    has = listing() if bucket() is not None else None
    told = {"bucket": has is not None, "expected": 0, "kept": 0, "waiting": [], "lost": []}
    for path in expected:
        named, path = name(path), Path(path)
        told["expected"] += 1
        if has.get(named) if has is not None else path.exists():
            told["kept"] += 1
        elif path.exists():
            told["waiting"].append(named)
        else:
            told["lost"].append(named)
    return told


def status() -> dict:
    """How much is on the disk and in the bucket, by what it is."""
    def summed(sizes: dict[str, int]) -> dict:
        out: dict[str, dict] = {}
        for named, size in sizes.items():
            what = "/".join(named.split("/")[:2]) if named.startswith("photos/") else named.split("/")[0]
            row = out.setdefault(what, {"files": 0, "bytes": 0})
            row["files"] += 1
            row["bytes"] += size
        return out
    disk = {named: path.stat().st_size for named, path in _on_disk().items()}
    has = listing() if bucket() is not None else None
    return {"bucket": settings.s3_bucket if has is not None else None, "disk": summed(disk),
            "in_bucket": summed(has) if has is not None else None,
            "waiting": sorted(n for n, size in disk.items() if has is not None and has.get(n) != size)}


def try_out() -> list[str]:
    """Try the bucket as it is set up: put a small file there, ask for it, fetch it by a link, and take it away.
    Says what went well, step by step; what does not raises `Unreachable`."""
    import httpx

    s3 = bucket()
    if s3 is None:
        raise Unreachable("no bucket is set up: s3_endpoint and s3_bucket say which")
    named, said = f"try/{uuid.uuid4().hex}.txt", []
    _asked("take a file", lambda: s3.put_object(Bucket=settings.s3_bucket, Key=_key(named), Body=b"stiflyt2", ContentType="text/plain"))
    said.append(f"put a file in {settings.s3_bucket}")
    if held(named) != 8:
        raise Unreachable("the bucket did not keep the file whole")
    said.append("the bucket says it has it, whole")
    at = s3.generate_presigned_url("get_object", Params={"Bucket": settings.s3_bucket, "Key": _key(named)}, ExpiresIn=60)
    got = httpx.get(at, timeout=20)
    if got.status_code != 200 or got.content != b"stiflyt2":
        raise Unreachable(f"a link to the file did not give it: {got.status_code}")
    said.append("a link to it gives it, with no key")
    open_to_all = httpx.get(at.split("?")[0], timeout=20).status_code
    if open_to_all == 200:
        raise Unreachable("the bucket gives its files to anybody: it is to be private")
    said.append(f"without the link it is refused ({open_to_all}): the bucket is private")
    _asked("take a file away", lambda: s3.delete_object(Bucket=settings.s3_bucket, Key=_key(named)))
    said.append("and it is taken away again")
    return said


def put(path: Path, named: str) -> int:
    """Put a file in the bucket under a name of its own, however large (in parts, where it is large), and make sure
    it arrived whole. One the bucket has whole already is left. Gives its size."""
    s3, path = bucket(), Path(path)
    size = path.stat().st_size
    if held(named) != size:
        kind = _TYPES.get(path.suffix.lstrip(".").lower(), "application/octet-stream")
        _asked("take a file", lambda: s3.upload_file(str(path), settings.s3_bucket, _key(named),
                                                      ExtraArgs={"ContentType": kind}))
        if held(named) != size:
            raise Unreachable(f"the bucket did not keep {named} whole")
    return size


def remove(named: str) -> None:
    """Take a file out of the bucket, by its name."""
    s3 = bucket()
    _asked("take a file away", lambda: s3.delete_object(Bucket=settings.s3_bucket, Key=_key(named)))


def link_to(named: str, content_type: str | None = None, download_as: str | None = None) -> str | None:
    """An address a file in the bucket can be fetched from by its name, for `s3_link_seconds`, saved as
    `download_as` where that is said. None where there is no bucket, or it has no such file, or cannot be reached."""
    s3 = bucket()
    if s3 is None:
        return None
    try:
        if held(named) is None:
            return None
    except Unreachable as err:
        log.warning("%s", err)
        return None
    params = {"Bucket": settings.s3_bucket, "Key": _key(named)}
    if content_type:
        params["ResponseContentType"] = content_type
    if download_as:
        params["ResponseContentDisposition"] = f'attachment; filename="{download_as}"'
    return s3.generate_presigned_url("get_object", Params=params, ExpiresIn=settings.s3_link_seconds)


def backup(file: Path, keep_newest: int = 14, prefix: str = BACKUPS) -> dict:
    """Put a copy of the database in the bucket, under its own name, and keep the newest of its kind (the name up to
    the first hyphen: overlay, tool). The nightly copies are under backups/, those of the day under backups/day/."""
    s3, file = bucket(), Path(file)
    named = f"{prefix}{file.name}"
    size = file.stat().st_size
    if held(named) != size:
        _asked("take a copy", lambda: s3.upload_file(str(file), settings.s3_bucket, _key(named)))
        if held(named) != size:
            raise Unreachable(f"the bucket did not keep {named} whole")
    kind = file.name.split("-")[0]
    older = sorted(n for n in listing(f"{prefix}{kind}-"))[:-keep_newest] if keep_newest > 0 else []
    for gone in older:
        _asked("take a copy away", lambda gone=gone: s3.delete_object(Bucket=settings.s3_bucket, Key=_key(gone)))
    return {"copied": named, "bytes": size, "taken_away": len(older)}
