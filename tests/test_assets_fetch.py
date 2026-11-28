"""Safe fetching: https only, a size cap, hashes, and an unzip that refuses path escapes, links and bombs."""

import hashlib
import io
import stat
import zipfile

import pytest

from roundtable.assets import fetch
from roundtable.assets.model import SourceError

from .test_assets_core import StandIn, zip_of


def test_only_https_with_a_site_name_and_no_password():
    for bad in ("http://x.test/a.zip", "ftp://x.test/a", "file:///etc/passwd", "https:///a", "https://u:p@x.test/a"):
        with pytest.raises(SourceError):
            fetch.check_address(bad)
    assert fetch.check_address("https://dl.example.test/a.zip") == "dl.example.test"


def test_get_bytes_checks_the_cap_the_status_and_the_hash():
    body = b"x" * 100
    op = StandIn({"https://dl.example.test/": body})
    assert fetch.get_bytes("https://dl.example.test/a", op, md5=hashlib.md5(body).hexdigest()) == body
    assert fetch.get_bytes("https://dl.example.test/a", op, sha256="sha256:" + hashlib.sha256(body).hexdigest())
    with pytest.raises(SourceError, match="bigger than"):
        fetch.get_bytes("https://dl.example.test/a", op, max_bytes=50)
    with pytest.raises(SourceError, match="check didn't match"):
        fetch.get_bytes("https://dl.example.test/a", op, md5="0" * 32)
    with pytest.raises(SourceError, match="HTTP 404"):
        fetch.get_bytes("https://dl.example.test/a", StandIn({"https://dl.example.test/": (404, b"")}))
    with pytest.raises(SourceError, match="https"):
        fetch.get_bytes("http://dl.example.test/a", op)


def _zip_with(name, data=b"x", mode=None):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        info = zipfile.ZipInfo(name)
        if mode is not None:
            info.external_attr = mode << 16
        z.writestr(info, data)
    return buf.getvalue()


@pytest.mark.parametrize("name", ["../evil.txt", "a/../../evil.txt", "/etc/evil", "C:/evil.txt", "..\\evil.txt",
                                  "a\\..\\..\\evil.txt"])
def test_unzip_refuses_a_path_that_escapes(tmp_path, name):
    with pytest.raises(SourceError, match="outside its folder"):
        fetch.safe_unzip(_zip_with(name), tmp_path / "out")
    assert not (tmp_path / "out").exists() and not (tmp_path.parent / "evil.txt").exists()


def test_unzip_refuses_links_and_device_files(tmp_path):
    with pytest.raises(SourceError, match="link"):
        fetch.safe_unzip(_zip_with("link", b"/etc/passwd", stat.S_IFLNK | 0o777), tmp_path / "out")
    with pytest.raises(SourceError, match="link or special"):
        fetch.safe_unzip(_zip_with("fifo", b"", stat.S_IFIFO | 0o644), tmp_path / "out")


def test_unzip_stops_a_bomb_and_too_many_files(tmp_path):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("big.bin", b"\0" * (5 * 1024 * 1024))
    with pytest.raises(SourceError, match="MB"):
        fetch.safe_unzip(buf.getvalue(), tmp_path / "out", max_unpacked=1024 * 1024)
    many = zip_of({f"f{i}.txt": b"x" for i in range(30)})
    with pytest.raises(SourceError, match="more than 10 files"):
        fetch.safe_unzip(many, tmp_path / "out", max_files=10)
    with pytest.raises(SourceError, match="isn't a zip"):
        fetch.safe_unzip(b"not a zip", tmp_path / "out")


def test_unzip_refuses_a_zip_that_lies_about_its_size(tmp_path):
    raw = bytearray(zip_of({"a.txt": b"y" * 5000}))
    # shrink the declared size in the central directory and the local header to 10 bytes
    for sig in (b"PK\x01\x02", b"PK\x03\x04"):
        i = raw.find(sig)
        off = 24 if sig == b"PK\x01\x02" else 22
        raw[i + off:i + off + 4] = (10).to_bytes(4, "little")
    with pytest.raises((SourceError, zipfile.BadZipFile)):
        fetch.safe_unzip(bytes(raw), tmp_path / "out")
    assert not (tmp_path / "out").exists()


def test_unzip_strips_one_top_folder_and_replaces_the_old_copy(tmp_path):
    out = tmp_path / "out"
    out.mkdir()
    (out / "old.txt").write_text("old")
    got = fetch.safe_unzip(zip_of({"pack/a.txt": b"a", "pack/sub/b.txt": b"b"}), out)
    assert got == ["a.txt", "sub/b.txt"]
    assert not (out / "old.txt").exists() and (out / "sub/b.txt").read_bytes() == b"b"
    got = fetch.safe_unzip(zip_of({"one/a.txt": b"a", "two/b.txt": b"b"}), out)
    assert got == ["one/a.txt", "two/b.txt"]
    assert not list(tmp_path.glob(".unpack-*"))


def test_unzip_refuses_two_files_whose_names_differ_only_in_case(tmp_path):
    with pytest.raises(SourceError, match="two files"):
        fetch.safe_unzip(zip_of({"A.txt": b"1", "a.txt": b"2"}), tmp_path / "out")


def test_a_password_zip_is_refused(tmp_path):
    raw = bytearray(_zip_with("a.txt"))
    for sig, off in ((b"PK\x03\x04", 6), (b"PK\x01\x02", 8)):
        i = raw.find(sig)
        raw[i + off] |= 0x1
    with pytest.raises(SourceError, match="password"):
        fetch.safe_unzip(bytes(raw), tmp_path / "out")


def test_take_in_handles_a_zip_a_single_file_and_refuses_links(tmp_path):
    z = tmp_path / "pack.zip"
    z.write_bytes(zip_of({"pack/tree.png": b"png"}))
    files = fetch.take_in(z, tmp_path / "game", "kenney", "nature-kit")
    assert [f.path for f in files] == ["assets/third_party/kenney/nature-kit/tree.png"]
    assert files[0].sha256 == hashlib.sha256(b"png").hexdigest()
    one = tmp_path / "Boom Sound.wav"
    one.write_bytes(b"RIFF")
    files = fetch.take_in(one, tmp_path / "game", "freesound", "123")
    assert files[0].path == "assets/third_party/freesound/123/Boom-Sound.wav"
    link = tmp_path / "link.zip"
    link.symlink_to(z)
    with pytest.raises(SourceError):
        fetch.take_in(link, tmp_path / "game", "kenney", "x")
    with pytest.raises(SourceError, match="couldn't find"):
        fetch.take_in(tmp_path / "missing.zip", tmp_path / "game", "kenney", "x")


def test_remove_only_touches_the_third_party_folder(tmp_path):
    (tmp_path / "assets/third_party/x/y").mkdir(parents=True)
    fetch.remove(tmp_path, "assets/third_party/x/y")
    assert not (tmp_path / "assets/third_party/x/y").exists()
    (tmp_path / "src").mkdir()
    with pytest.raises(SourceError):
        fetch.remove(tmp_path, "src")
    with pytest.raises(SourceError):
        fetch.remove(tmp_path, "assets/third_party/../../src")
    assert (tmp_path / "src").exists()


def test_folder_names_are_safe():
    assert fetch.folder_for("polyhaven", "../../x").as_posix() == "assets/third_party/polyhaven/x"
