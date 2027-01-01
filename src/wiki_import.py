"""Build a private offline bud and bloom catalog from two saved BWIKI pages."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from html.parser import HTMLParser
from io import BytesIO
import json
from pathlib import Path
import re
from hashlib import sha256
from tempfile import NamedTemporaryFile
from threading import Event
from concurrent.futures import CancelledError
from urllib.parse import quote
from urllib.request import build_opener, HTTPRedirectHandler

from PIL import Image
from .flowers import features


class Plants(HTMLParser):
    def __init__(self):
        super().__init__()
        self.guides = {}
        self.items = {}
        self.row = {}

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "span" and a.get("data-x3") == "鲜花":
            self.guides[a["data-p"]] = a
        if tag == "tr":
            self.row = a
        name = self.row.get("data-name", "")
        if (tag == "img" and name.endswith(("花苞", "株")) and self.row.get("data-param2") == "花株"
                and a.get("alt") == name):
            if not re.fullmatch(r"[\w·-]{1,80}", name):
                raise ValueError("Invalid flower filename")
            urls = [p.strip().split()[0] for p in a.get("srcset", "").split(",") if p.strip()]
            url = next((u for u in urls if "/96px-" in u), a["src"])
            if not url.startswith("https://patchwiki.biligame.com/images/xbgd/"):
                raise ValueError("Unexpected icon source")
            self.items[name] = (self.row, url)

    def handle_endtag(self, tag):
        if tag == "tr":
            self.row = {}

    def entries(self):
        result = {}
        for name, (row, url) in self.items.items():
            bloom = name.endswith("株")
            names = (name[:-1],) if bloom else (name[:-2], name[:-1])
            matches = [k for k in names if k in self.guides]
            guide = matches[0] if len(matches) == 1 else None
            record = self.guides.get(guide, {})
            number = record.get("data-no", "")
            guide_id = number.zfill(3) if number.isdecimal() else None
            key = guide_id or "wiki-" + name
            if bloom:
                key = "bloom-" + key
            if key in result:
                raise ValueError(f"Duplicate ID {key}")
            result[key] = dict(name=name, guide_name=guide, color=row["data-param4"],
                               rarity=row["data-param3"], source=url,
                               stage="bloom" if bloom else "bud", guide_id=guide_id)
        return result



class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def download(url, limit):
    with build_opener(NoRedirect).open(url, timeout=12) as response:
        data = response.read(limit + 1)
    if len(data) > limit:
        raise ValueError("下载内容过大")
    return data


def save_atomic(path, data, replace=True):
    with NamedTemporaryFile(dir=path.parent, delete=False) as f:
        tmp = Path(f.name)
    try:
        tmp.write_bytes(data)
        # On Windows rename fails if a second instance created the catalog.
        if replace:
            tmp.replace(path)
        else:
            tmp.rename(path)
    finally:
        tmp.unlink(missing_ok=True)


def build_catalog(root, *, online=False, progress=lambda *args: None, cancel=None):
    cancel = cancel or Event()
    manifest = root / "catalog.json"
    if online and manifest.exists():
        raise FileExistsError("已存在本地图鉴")
    root.mkdir(parents=True, exist_ok=True)

    def check():
        if cancel.is_set():
            raise CancelledError

    plants = Plants()
    for file, title in (("page.html", "植物"), ("mat.html", "种植材料筛选")):
        check()
        if online:
            progress("读取 BWIKI · " + title, 0, 0)
            data = download("https://wiki.biligame.com/xbgd/" + quote(title), 8000000)
            page = data.decode("utf-8-sig")
        else:
            page = (root / file).read_text(encoding="utf-8-sig")
        plants.feed(page)
    plants.close()
    entries = plants.entries()
    if not plants.guides or {v["stage"] for v in entries.values()} != {"bud", "bloom"}:
        raise ValueError("无法解析花苞或成花数据")

    def fetch(item):
        check()
        url = item["source"]
        stem = "bwiki-" + sha256(url.encode()).hexdigest() if online else item["name"]
        path = root / (stem + ".png")
        if path.is_file():
            try:
                with Image.open(path) as im:
                    if features(im) is not None:
                        return path.name
            except (OSError, ValueError):
                if not online:
                    raise
            if not online:
                raise ValueError("无效的本地模板")
        cancel.wait(.35)
        check()
        data = download(url, 2000000)
        check()
        with Image.open(BytesIO(data)) as im:
            if max(im.size) > 2048 or features(im) is None:
                raise ValueError("无效的图标")
            buf = BytesIO()
            im.convert("RGBA").save(buf, format="PNG")
        save_atomic(path, buf.getvalue())
        return path.name

    total = len(entries)
    progress("准备花卉图标", 0, total)
    with ThreadPoolExecutor(max_workers=4) as workers:
        try:
            for i, (item, name) in enumerate(zip(entries.values(), workers.map(fetch, entries.values())), 1):
                item["templates"] = [name]
                progress("准备花卉图标", i, total)
        except Exception:
            cancel.set()
            raise
    check()
    save_atomic(manifest, json.dumps(entries, ensure_ascii=False, indent=2).encode(),
                replace=not online)
    return len(entries)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    args = parser.parse_args()
    try:
        print(build_catalog(args.root), "templates")
    except (OSError, ValueError, KeyError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
