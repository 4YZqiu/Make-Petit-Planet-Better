"""Build a private offline bud and bloom catalog from two saved BWIKI pages."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from html.parser import HTMLParser
from io import BytesIO
import json
from pathlib import Path
import re
import time
from urllib.request import urlopen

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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    args = parser.parse_args()
    root = args.root
    plants = Plants()
    for file in ("page.html", "mat.html"):
        plants.feed((root / file).read_text(encoding="utf8"))
    plants.close()
    entries = plants.entries()
    if not plants.guides or {v["stage"] for v in entries.values()} != {"bud", "bloom"}:
        parser.error("Missing guide, bud or bloom data")

    def fetch(pair):
        key, item = pair
        path = root / (item["name"] + ".png")
        try:
            if not path.exists():
                time.sleep(.35)
                with urlopen(item["source"], timeout=10) as response:
                    data = response.read(2000000)
                with Image.open(BytesIO(data)) as im:
                    im.convert("RGBA").save(path)
            with Image.open(path) as im:
                if features(im) is None:
                    raise ValueError("Empty icon")
            return key, dict(**item, templates=[path.name])
        except (OSError, ValueError) as exc:
            print(key, exc, flush=True)
    with ThreadPoolExecutor(max_workers=4) as workers:
        catalog = dict(pair for pair in workers.map(fetch, entries.items()) if pair)
    if len(catalog) != len(entries):
        parser.error("Incomplete import. Rerun to reuse cached icons.")
    tmp = root / "catalog.json.tmp"
    tmp.write_text(json.dumps(catalog, ensure_ascii=False, indent=2), encoding="utf8")
    tmp.replace(root / "catalog.json")
    print(len(catalog), "templates")


if __name__ == "__main__":
    main()
