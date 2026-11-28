"""Safe fetching: download a free asset and unpack it into ``assets/third_party/<source>/<id>/``.

* https only (a plain http address is refused), never a private or local address (every redirect is
  checked again: ``scout.check_url``), a size cap on every download (``max_bytes``), a hash checked
  when the source gives one (md5 or sha256), and a sha256 kept for every file written;
* zips are unpacked by :func:`safe_unzip`: no absolute paths, no ``..``, no drive letters, no links,
  no device files, a cap on the number of files and on the unpacked size (a zip bomb stops at the cap),
  written to a fresh folder first and moved into place only when all of it was fine;
* :func:`take_in` does the same for a file the owner saved themselves (from Downloads), so store assets
  arrive through the same checks.

Every download goes through one ``opener(method, url, headers, data) -> (status, body)``
(``model.Opener``); the tests inject a stand-in, so nothing here touches the network in a test.
"""

from __future__ import annotations

import hashlib
import io
import shutil
import stat
import tempfile
import urllib.error
import urllib.request
import zipfile
from pathlib import Path, PurePosixPath
from typing import Iterable
from urllib.parse import urljoin, urlsplit

from .model import FetchedFile, Opener, SourceError, safe_id

THIRD_PARTY = Path("assets") / "third_party"
USER_AGENT = "DarknessHarness/1 (asset finder; https://github.com/MEZTKING/agent-harness)"
MAX_BYTES = 200 * 1024 * 1024        # one download
MAX_UNPACKED = 1024 * 1024 * 1024    # one zip, unpacked
MAX_FILES = 5000                     # one zip
MAX_RATIO = 200                      # unpacked size / packed size for one member
MAX_REDIRECTS = 5
TIMEOUT = 60


# -- the network ---------------------------------------------------------------------------------------
def check_address(url: str) -> str:
    """https and a site name, nothing else (no user name, no password). Returns the host. Raises SourceError."""
    parts = urlsplit(str(url or ""))
    if parts.scheme.lower() != "https":
        raise SourceError(f"only secure (https) downloads are allowed, not {url[:120]!r}")
    if not parts.hostname:
        raise SourceError("that download address has no site name")
    if parts.username or parts.password:
        raise SourceError("download addresses with a user name or password in them aren't used")
    return parts.hostname


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):  # each hop is checked by default_opener instead
        return None


_URLLIB = urllib.request.build_opener(_NoRedirect)


def default_opener(method: str, url: str, headers: dict[str, str], data: bytes | None) -> tuple[int, bytes]:
    """The real network: every hop https and public (``scout.check_url``), at most :data:`MAX_BYTES`."""
    from ..harness import scout

    for _ in range(MAX_REDIRECTS + 1):
        check_address(url)
        try:
            scout.check_url(url)
        except scout.FetchError as e:
            raise SourceError(str(e)) from None
        req = urllib.request.Request(url, data=data, method=method, headers={"User-Agent": USER_AGENT, **headers})
        try:
            r = _URLLIB.open(req, timeout=TIMEOUT)
        except urllib.error.HTTPError as e:
            r = e
        except (urllib.error.URLError, OSError) as e:
            raise SourceError(f"couldn't reach {urlsplit(url).hostname}: {getattr(e, 'reason', e)}; "
                              "try again later") from None
        try:
            status = getattr(r, "status", None) or r.code
            if status in (301, 302, 303, 307, 308):
                loc = r.headers.get("Location")
                if not loc:
                    raise SourceError(f"{urlsplit(url).hostname} sent the download elsewhere without saying where")
                url = urljoin(url, loc)
                continue
            try:
                body = r.read(MAX_BYTES + 1)
            except Exception:  # an error answer with no body
                body = b""
            return status, body or b""
        finally:
            try:
                r.close()
            except Exception:
                pass
    raise SourceError(f"more than {MAX_REDIRECTS} redirects; the download was given up")


def get_bytes(url: str, opener: Opener | None, *, max_bytes: int = MAX_BYTES, md5: str = "", sha256: str = "",
              headers: dict[str, str] | None = None) -> bytes:
    """One download, checked: https, the cap, the source's hash when it gave one. Raises SourceError."""
    host = check_address(url)
    status, body = (opener or default_opener)("GET", url, {"User-Agent": USER_AGENT, **(headers or {})}, None)
    if status >= 400:
        raise SourceError(f"{host} refused the download (HTTP {status}); try again later or pick another")
    if len(body) > max_bytes:
        raise SourceError(f"the download from {host} is bigger than {max_bytes // (1024 * 1024)} MB, so it was "
                          "stopped; pick a smaller size or raise the limit in Settings → Assets")
    if md5 and hashlib.md5(body).hexdigest().lower() != md5.strip().lower():
        raise SourceError(f"the file from {host} isn't the one it said it would be (its check didn't match); "
                          "nothing was kept")
    if sha256 and hashlib.sha256(body).hexdigest().lower() != sha256.strip().lower().removeprefix("sha256:"):
        raise SourceError(f"the file from {host} isn't the one it said it would be (its check didn't match); "
                          "nothing was kept")
    return body


# -- where files go --------------------------------------------------------------------------------------
def folder_for(source: str, asset_id: str) -> Path:
    """``assets/third_party/<source>/<id>``, relative to the project's root."""
    return THIRD_PARTY / safe_id(source) / safe_id(asset_id)


def sha256_of(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def list_files(root: Path, folder: Path) -> list[FetchedFile]:
    """Every file under ``root/folder``, with its size and sha256; paths relative to ``root``, sorted."""
    root = Path(root)
    base = root / folder
    out = []
    for p in sorted(base.rglob("*")) if base.exists() else []:
        if p.is_file() and not p.is_symlink():
            out.append(FetchedFile(p.relative_to(root).as_posix(), p.stat().st_size, sha256_of(p)))
    return out


def _clean_member(name: str) -> PurePosixPath | None:
    """A zip member's name as a safe relative path; None for a folder entry. Raises SourceError when unsafe."""
    n = name.replace("\\", "/")
    if n.endswith("/"):
        return None
    p = PurePosixPath(n)
    if n.startswith("/") or (len(n) > 1 and n[1] == ":") or any(part in ("..", "") for part in p.parts[:-1]) \
            or p.name in ("", "..", "."):
        raise SourceError(f"the zip has a file that would land outside its folder ({name[:80]!r}); it wasn't used")
    parts = [x for x in p.parts if x != "."]
    if not parts:
        return None
    return PurePosixPath(*parts)


def safe_unzip(data: bytes | Path, dest: Path, *, max_files: int = MAX_FILES,
               max_unpacked: int = MAX_UNPACKED, strip_top: bool = True) -> list[str]:
    """Unpack a zip into ``dest`` (made fresh; replaced only when every file was fine). ``strip_top``: a zip
    whose files all sit in one top folder is unpacked without it. Returns the paths written, relative to
    ``dest``. Raises SourceError, leaving ``dest`` as it was."""
    try:
        zf = zipfile.ZipFile(io.BytesIO(data) if isinstance(data, (bytes, bytearray)) else Path(data))
    except (zipfile.BadZipFile, OSError):
        raise SourceError("the download isn't a zip file that can be opened; pick another") from None
    with zf:
        infos = zf.infolist()
        if len(infos) > max_files:
            raise SourceError(f"the zip holds more than {max_files} files, so it wasn't unpacked")
        plan: list[tuple[zipfile.ZipInfo, PurePosixPath]] = []
        declared = 0
        for info in infos:
            mode = (info.external_attr >> 16) & 0xFFFF
            if mode and (stat.S_ISLNK(mode) or stat.S_ISCHR(mode) or stat.S_ISBLK(mode) or stat.S_ISFIFO(mode)
                         or stat.S_ISSOCK(mode)):
                raise SourceError(f"the zip has a link or special file ({info.filename[:80]!r}); it wasn't used")
            if info.flag_bits & 0x1:
                raise SourceError("the zip is locked with a password, so it can't be used")
            rel = _clean_member(info.filename)
            if rel is None:
                continue
            declared += info.file_size
            if declared > max_unpacked:
                raise SourceError(f"the zip unpacks to more than {max_unpacked // (1024 * 1024)} MB, so it wasn't used")
            plan.append((info, rel))
        if strip_top and plan:
            tops = {rel.parts[0] for _, rel in plan}
            if len(tops) == 1 and all(len(rel.parts) > 1 for _, rel in plan):
                plan = [(i, PurePosixPath(*rel.parts[1:])) for i, rel in plan]
        seen: set[str] = set()
        for _, rel in plan:
            low = rel.as_posix().lower()
            if low in seen:
                raise SourceError(f"the zip has two files named {rel.as_posix()[:80]!r}; it wasn't used")
            seen.add(low)
        dest = Path(dest)
        dest.parent.mkdir(parents=True, exist_ok=True)
        tmp = Path(tempfile.mkdtemp(prefix=".unpack-", dir=dest.parent))
        written: list[str] = []
        total = 0
        try:
            for info, rel in plan:
                target = tmp.joinpath(*rel.parts)
                if tmp.resolve() not in target.resolve().parents:
                    raise SourceError(f"the zip has a file that would land outside its folder ({rel}); it wasn't used")
                target.parent.mkdir(parents=True, exist_ok=True)
                limit = min(max_unpacked - total, max(info.compress_size, 1) * MAX_RATIO, info.file_size + 1)
                size = 0
                with zf.open(info) as src, open(target, "wb") as out:
                    while True:
                        chunk = src.read(1 << 20)
                        if not chunk:
                            break
                        size += len(chunk)
                        if size > limit or size > info.file_size:
                            raise SourceError("the zip unpacks to far more than it says (a zip bomb?), so it "
                                              "wasn't used")
                        out.write(chunk)
                total += size
                written.append(rel.as_posix())
            if dest.exists():
                shutil.rmtree(dest)
            tmp.rename(dest)
        except BaseException:
            shutil.rmtree(tmp, ignore_errors=True)
            raise
    return sorted(written)


def put_file(data: bytes, dest: Path, rel: str) -> str:
    """Write one downloaded file at ``dest/rel`` (``rel`` checked like a zip member's name)."""
    clean = _clean_member(rel)
    if clean is None:
        raise SourceError("a downloaded file has no name")
    target = Path(dest).joinpath(*clean.parts)
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_name(target.name + ".part")
    tmp.write_bytes(data)
    tmp.replace(target)
    return clean.as_posix()


def take_in(local: Path, root: Path, source: str, asset_id: str, *, max_bytes: int = MAX_BYTES) -> list[FetchedFile]:
    """A file the owner saved (a zip or a single file, e.g. from Downloads) into the asset's folder, through
    the same checks. Returns the files now there. Raises SourceError."""
    local = Path(local)
    if local.is_symlink() or not local.is_file():
        raise SourceError(f"couldn't find the file {local.name}; save it again and tap Already have it")
    if local.stat().st_size > max_bytes:
        raise SourceError(f"{local.name} is bigger than {max_bytes // (1024 * 1024)} MB; raise the limit in "
                          "Settings → Assets")
    root = Path(root)
    rel = folder_for(source, asset_id)
    dest = root / rel
    if zipfile.is_zipfile(local):
        safe_unzip(local, dest)
    else:
        dest.mkdir(parents=True, exist_ok=True)
        put_file(local.read_bytes(), dest, safe_id(local.name))
    return list_files(root, rel)


def remove(root: Path, folder: str | Path) -> None:
    """Delete an asset's folder (only ever under ``assets/third_party``)."""
    root = Path(root).resolve()
    target = (root / folder).resolve()
    if (root / THIRD_PARTY).resolve() not in target.parents:
        raise SourceError("only folders under assets/third_party are removed")
    shutil.rmtree(target, ignore_errors=True)


def total_size(files: Iterable[FetchedFile]) -> int:
    return sum(f.size for f in files)
