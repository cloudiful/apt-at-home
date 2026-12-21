from __future__ import annotations

import argparse
import io
import json
import os
import re
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, build_opener

from .storage import ObjectNotFound, S3Source, build_s3_client

SOURCES = Path(__file__).resolve().parents[1] / "packaging" / "icons.json"
MAX_SOURCE = 1024 * 1024
MAX_ICON = 64 * 1024
HOSTS = {"raw.githubusercontent.com", "forgejo.org", "gitlab.com"}


def checked_url(url: str) -> str:
    parts = urlsplit(url)
    if parts.scheme != "https" or parts.netloc not in HOSTS:
        raise ValueError("unexpected icon host")
    return url


class IconRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return super().redirect_request(req, fp, code, msg, headers, checked_url(newurl))


def sources() -> dict[str, str]:
    urls = json.loads(SOURCES.read_text(encoding="utf-8"))
    for name, url in urls.items():
        if not re.fullmatch(r"[a-z0-9][a-z0-9+.-]{0,62}", name):
            raise ValueError("invalid icon name")
        if url == "artcraft":
            repo = "craft-launcher" if name == "artcraft-launcher" else name
            url = (f"https://raw.githubusercontent.com/storytold/{repo}/HEAD/"
                   f"assets/app-icon/hicolor/64x64/apps/ai.storyteller.{name}.png")
        urls[name] = checked_url(url)
    return urls


def render(url: str) -> bytes:
    from PIL import Image

    with build_opener(IconRedirect).open(url, timeout=15) as response:
        data = response.read(MAX_SOURCE + 1)
        if response.status != 200 or not data or len(data) > MAX_SOURCE:
            raise ValueError("invalid icon response")
        if response.headers.get_content_type() == "image/svg+xml":
            data = subprocess.run(
                ["rsvg-convert", "--width", "64", "--height", "64", "--keep-aspect-ratio"],
                input=data, capture_output=True, check=True, timeout=10,
            ).stdout
    with Image.open(io.BytesIO(data), formats=["PNG", "ICO"]) as image:
        if max(image.size) > 4096 or image.width * image.height > 10_000_000:
            raise ValueError("oversized icon")
        pixels = image.convert("RGBA")
        pixels.thumbnail((64, 64), Image.Resampling.LANCZOS)
        if not pixels.getbbox():
            raise ValueError("empty icon")
        pixels.info.clear()
        output = io.BytesIO()
        pixels.save(output, format="PNG")
        return output.getvalue()


def prepare(directory: Path) -> None:
    directory.mkdir(parents=True, exist_ok=False)
    urls = sources()
    with ThreadPoolExecutor(max_workers=4) as pool:
        pending = {url: pool.submit(render, url) for url in set(urls.values())}
        for name, url in urls.items():
            try:
                data = pending[url].result()
            except Exception as exc:
                print(f"::warning::Keeping previous icon for {name}: {type(exc).__name__}")
                continue
            (directory / f"{name}.png").write_bytes(data)
    count = len(list(directory.glob("*.png")))
    print(f"Prepared {count}/{len(urls)} icons")
    if not count:
        raise RuntimeError("no icons available for sync")


def upload(directory: Path) -> None:
    client = build_s3_client()
    bucket = os.environ["APT_S3_BUCKET"]
    remote = S3Source(client, bucket)
    changed = unchanged = skipped = 0
    for name in sources():
        path = directory / f"{name}.png"
        if not path.is_file():
            skipped += 1
            continue
        data = path.read_bytes()
        if len(data) > MAX_ICON or not data.startswith(b"\x89PNG\r\n\x1a\n"):
            raise ValueError(f"invalid PNG for {name}")
        key = f"icons/{name}.png"
        try:
            if remote.get(key, max_bytes=MAX_ICON) == data:
                unchanged += 1
                continue
        except ObjectNotFound:
            pass
        client.put_object(Bucket=bucket, Key=key, Body=data, ContentType="image/png")
        if remote.get(key, max_bytes=MAX_ICON) != data:
            raise ValueError(f"icon upload verification failed: {name}")
        changed += 1
    print(f"Icons: {changed} updated, {unchanged} unchanged, {skipped} skipped")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["prepare", "upload"])
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    if args.action == "prepare":
        prepare(args.directory)
    else:
        upload(args.directory)
