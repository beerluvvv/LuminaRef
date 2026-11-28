"""Asynchronous image downloader, WebP/format Pillow decoder, and palette extractor.

Specifically engineered to handle Pinterest, ArtStation, WebP, hotlink-protected
hosts, webpage og:image / JSON extraction, and graceful fallbacks without ever
blocking the UI thread.
"""

from __future__ import annotations

import io
import json
import os
import re
from typing import List, Optional, Tuple
from urllib.parse import unquote, urljoin, urlparse

import httpx
from PIL import Image, ImageOps
from PyQt6.QtCore import QObject, QRunnable, pyqtSignal

from auraref.core.mime_parser import expand_highres_candidates, infer_referer
from auraref.core.models import ColorSwatch, LoadedImageResult

CHROME_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/131.0.0.0 Safari/537.36"
)


def decode_image_bytes_to_png(raw_bytes: bytes, max_dimension: int = 8192) -> Tuple[bytes, int, int, str]:
    """Decode any Pillow-supported image (WebP, PNG, JPG, GIF, BMP, TIFF, ICO, etc.)
    into normalized RGBA/RGB PNG bytes with EXIF orientation applied.
    """
    with Image.open(io.BytesIO(raw_bytes)) as img:
        orig_fmt = (img.format or "PNG").upper()
        # Take first frame if animated GIF/WebP
        if getattr(img, "is_animated", False):
            img.seek(0)
        img = ImageOps.exif_transpose(img)

        # Normalize mode safely
        if img.mode in ("RGBA", "LA") or (img.mode == "P" and "transparency" in img.info):
            img = img.convert("RGBA")
        elif img.mode != "RGB":
            img = img.convert("RGB")

        # Prevent absurd memory blowups on massive images while keeping high fidelity
        w, h = img.size
        if max(w, h) > max_dimension:
            scale = max_dimension / float(max(w, h))
            img = img.resize((max(1, int(w * scale)), max(1, int(h * scale))), Image.Resampling.LANCZOS)
            w, h = img.size

        out = io.BytesIO()
        img.save(out, format="PNG", optimize=False)
        return out.getvalue(), w, h, orig_fmt


def extract_dominant_palette(image_bytes: bytes, count: int = 6) -> List[ColorSwatch]:
    """Extract a clean, visually distinct dominant color palette from an image."""
    with Image.open(io.BytesIO(image_bytes)) as img:
        img = img.convert("RGB")
        img.thumbnail((180, 180), Image.Resampling.BILINEAR)
        # Quantize to more buckets then pick well-separated colors
        quantized = img.quantize(colors=max(count * 3, 16), method=Image.Quantize.MEDIANCUT)
        palette = quantized.getpalette() or []
        color_counts = quantized.getcolors(maxcolors=256) or []
        color_counts.sort(key=lambda x: x[0], reverse=True)

        picked: List[Tuple[int, int, int]] = []
        for _, idx in color_counts:
            if idx * 3 + 2 >= len(palette):
                continue
            rgb = (palette[idx * 3], palette[idx * 3 + 1], palette[idx * 3 + 2])
            # Check perceptual distance from already picked colors
            if all(_color_dist_sq(rgb, prev) > 1600 for prev in picked):
                picked.append(rgb)
                if len(picked) >= count:
                    break

        # If image is monochromatic and we got fewer colors, relax threshold
        if len(picked) < min(count, len(color_counts)):
            for _, idx in color_counts:
                if idx * 3 + 2 >= len(palette):
                    continue
                rgb = (palette[idx * 3], palette[idx * 3 + 1], palette[idx * 3 + 2])
                if rgb not in picked:
                    picked.append(rgb)
                    if len(picked) >= count:
                        break

        return [ColorSwatch(f"#{r:02X}{g:02X}{b:02X}") for r, g, b in picked]


def _color_dist_sq(c1: Tuple[int, int, int], c2: Tuple[int, int, int]) -> int:
    return (c1[0] - c2[0]) ** 2 + (c1[1] - c2[1]) ** 2 + (c1[2] - c2[2]) ** 2


def _make_headers(referer: str = "", accept_html: bool = False) -> dict:
    accept = (
        "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8"
        if accept_html
        else "image/webp,image/apng,image/png,image/jpeg,image/*,*/*;q=0.8"
    )
    headers = {
        "User-Agent": CHROME_UA,
        "Accept": accept,
        "Accept-Language": "en-US,en;q=0.9,ru;q=0.8",
        "Sec-Fetch-Dest": "document" if accept_html else "image",
        "Sec-Fetch-Mode": "no-cors" if not accept_html else "navigate",
        "Sec-Fetch-Site": "cross-site",
    }
    if referer:
        headers["Referer"] = referer
    return headers


PINTEREST_PLACEHOLDER_HASH = "d53b014d86a6b6761bf649a0ed813c2b"


def _is_likely_webpage_url(url: str) -> bool:
    """Detect URLs that are HTML pages (Pinterest pins, pin.it, ArtStation artworks, etc.) rather than direct images."""
    parsed = urlparse(url)
    host = parsed.netloc.lower()
    path = parsed.path.lower()
    if any(path.endswith(ext) for ext in (".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp", ".tif", ".tiff", ".avif", ".ico")):
        return False
    if "pin.it" in host:
        return True
    if "pinterest." in host and "pinimg.com" not in host:
        return True
    if "artstation.com" in host and "/artwork/" in path:
        return True
    return False


def _is_valid_pinimg(url: str) -> bool:
    low = url.lower()
    if PINTEREST_PLACEHOLDER_HASH in low:
        return False
    if any(skip in low for skip in ("/75x75", "/30x30", "/60x60", "/140x140", "default_75", "avatars/")):
        return False
    return True


def _extract_images_from_webpage(client: httpx.Client, page_url: str, html_text: str) -> List[str]:
    """Extract high-resolution image URLs from Pinterest, ArtStation, or general HTML pages."""
    found: List[str] = []
    parsed = urlparse(page_url)
    host = parsed.netloc.lower()

    # 1. ArtStation artwork page -> official JSON endpoint!
    if "artstation.com" in host:
        m = re.search(r"/artwork/([a-zA-Z0-9]+)", parsed.path)
        if m:
            hash_id = m.group(1)
            try:
                resp = client.get(
                    f"https://www.artstation.com/projects/{hash_id}.json",
                    headers=_make_headers("https://www.artstation.com/"),
                )
                if resp.status_code == 200:
                    data = resp.json()
                    for asset in data.get("assets", []):
                        if asset.get("asset_type") == "image" and asset.get("image_url"):
                            found.append(asset["image_url"])
                    if not found and data.get("cover_url"):
                        found.append(data["cover_url"])
                    if found:
                        return found
            except Exception:
                pass

    # 2. Pinterest pin / short link -> preload tag, og:image, oEmbed API, and JSON pinimg URLs
    if "pinterest." in host or "pin.it" in host:
        # 2a. <link ... id="pin-image-preload" ... href="...">
        for tag in re.findall(r"<link[^>]+pin-image-preload[^>]*>", html_text, re.IGNORECASE):
            hm = re.search(r'href=["\']([^"\']+)["\']', tag, re.IGNORECASE)
            if hm and _is_valid_pinimg(hm.group(1)):
                found.extend(expand_highres_candidates(hm.group(1).replace("&amp;", "&")))

        # 2b. <meta ... og:image ... content="..."> (handles Pinterest's content-first attribute order!)
        for tag in re.findall(r"<meta[^>]+(?:og:image|twitter:image)[^>]*>", html_text, re.IGNORECASE):
            cm = re.search(r'content=["\']([^"\']+)["\']', tag, re.IGNORECASE)
            if cm and _is_valid_pinimg(cm.group(1)):
                found.extend(expand_highres_candidates(cm.group(1).replace("&amp;", "&")))

        # 2c. Pinterest oEmbed JSON API (works cleanly on canonical www.pinterest.com/pin/<id>/)
        pin_id_match = re.search(r"/pin/(?:[^/\"']*--)?(\d+)", parsed.path)
        if pin_id_match:
            canonical_pin = f"https://www.pinterest.com/pin/{pin_id_match.group(1)}/"
            try:
                ro = client.get(
                    "https://www.pinterest.com/oembed.json",
                    params={"url": canonical_pin},
                    headers=_make_headers("https://www.pinterest.com/", accept_html=False),
                )
                if ro.status_code == 200:
                    odata = ro.json()
                    thumb = odata.get("thumbnail_url")
                    if thumb and _is_valid_pinimg(thumb):
                        found.extend(expand_highres_candidates(thumb))
            except Exception:
                pass

        # 2d. Raw or JSON-escaped i.pinimg.com URLs inside inline state scripts (excluding logo placeholder!)
        unescaped = html_text.replace("\\/", "/")
        for size_pat in ("originals", "1200x", "736x", "564x"):
            matches = re.findall(
                rf"https://i\.pinimg\.com/{size_pat}/[a-zA-Z0-9/_.-]+\.(?:jpg|jpeg|png|webp)",
                unescaped,
            )
            valid = [u for u in matches if _is_valid_pinimg(u)]
            if valid:
                for u in valid[:3]:
                    found.extend(expand_highres_candidates(u))
                break

    # 3. General og:image / twitter:image meta tags (any attribute ordering)
    for tag in re.findall(r"<meta[^>]+(?:og:image|twitter:image)[^>]*>", html_text, re.IGNORECASE):
        cm = re.search(r'content=["\']([^"\']+)["\']', tag, re.IGNORECASE)
        if not cm:
            continue
        u = cm.group(1).replace("&amp;", "&").strip()
        if u.startswith("//"):
            u = "https:" + u
        elif u.startswith("/"):
            u = urljoin(page_url, u)
        if u.startswith(("http://", "https://")) and _is_valid_pinimg(u):
            found.extend(expand_highres_candidates(u))

    # Deduplicate preserving order
    seen = set()
    result = []
    for u in found:
        if u not in seen:
            seen.add(u)
            result.append(u)
    return result


def fetch_image_from_candidates(
    candidates: List[str],
    referer_hint: str = "",
    fallback_bitmap: Optional[bytes] = None,
    timeout: float = 15.0,
) -> LoadedImageResult:
    """Try downloading image from ordered candidate URLs with anti-hotlink strategies."""
    last_error = "Unable to download image"

    with httpx.Client(follow_redirects=True, timeout=timeout, http2=False) as client:
        expanded_queue = list(candidates)
        visited = set()
        idx = 0

        while idx < len(expanded_queue):
            url = expanded_queue[idx]
            idx += 1
            if not url or url in visited:
                continue
            visited.add(url)

            parsed = urlparse(url)
            origin_ref = f"{parsed.scheme}://{parsed.netloc}/" if parsed.netloc else ""
            inferred_ref = infer_referer(url, referer_hint)
            is_page = _is_likely_webpage_url(url)

            # For Pinterest pin URLs, try fast oEmbed lookup immediately if we have a pin ID
            if is_page and ("pinterest." in parsed.netloc.lower()):
                pm = re.search(r"/pin/(?:[^/\"']*--)?(\d+)", parsed.path)
                if pm:
                    canon = f"https://www.pinterest.com/pin/{pm.group(1)}/"
                    try:
                        ro = client.get(
                            "https://www.pinterest.com/oembed.json",
                            params={"url": canon},
                            headers={"User-Agent": CHROME_UA, "Accept": "application/json"},
                        )
                        if ro.status_code == 200:
                            thumb = ro.json().get("thumbnail_url", "")
                            if thumb and _is_valid_pinimg(thumb):
                                for ex_u in expand_highres_candidates(thumb):
                                    if ex_u not in visited:
                                        expanded_queue.insert(idx, ex_u)
                                continue
                    except Exception:
                        pass

            # Try up to 3 anti-hotlink referer strategies:
            # 1) inferred/site referer, 2) same-origin referer, 3) no referer
            referers = [""] if is_page else []
            for r in (inferred_ref, origin_ref, ""):
                if r not in referers:
                    referers.append(r)

            for ref in referers:
                try:
                    resp = client.get(url, headers=_make_headers(referer=ref, accept_html=is_page))
                    if resp.status_code in (401, 403, 406):
                        last_error = f"HTTP {resp.status_code} for {parsed.netloc}"
                        continue
                    if resp.status_code != 200:
                        last_error = f"HTTP {resp.status_code}"
                        break

                    ctype = resp.headers.get("content-type", "").lower()
                    content = resp.content

                    # If the server returned HTML (e.g., Pinterest/ArtStation page link), extract embedded image URLs!
                    if "text/html" in ctype or content[:32].lstrip().startswith((b"<!DOCTYPE", b"<html", b"<HTML")):
                        html_text = resp.text
                        extracted = _extract_images_from_webpage(client, str(resp.url), html_text)
                        for ex_url in extracted:
                            if ex_url not in visited:
                                expanded_queue.append(ex_url)
                        last_error = "Не найдена картинка по этой ссылке (проверьте, что пин открыт)"
                        break

                    # Try decoding image bytes directly via Pillow (supports WebP, PNG, JPG, GIF, etc.)
                    try:
                        png_bytes, w, h, orig_fmt = decode_image_bytes_to_png(content)
                        fname = os.path.basename(unquote(parsed.path)) or "web_reference.png"
                        return LoadedImageResult(
                            png_bytes=png_bytes,
                            width=w,
                            height=h,
                            source_url=str(resp.url),
                            filename=fname,
                            original_format=orig_fmt,
                        )
                    except Exception as dec_err:
                        last_error = f"Decode error: {dec_err}"
                        break

                except httpx.RequestError as req_err:
                    last_error = f"Network error: {req_err}"
                    break

    # Seamless fallback to browser-supplied bitmap if network failed or was hotlink-blocked
    if fallback_bitmap:
        try:
            png_bytes, w, h, orig_fmt = decode_image_bytes_to_png(fallback_bitmap)
            return LoadedImageResult(
                png_bytes=png_bytes,
                width=w,
                height=h,
                source_url=candidates[0] if candidates else "",
                filename="browser_drop.png",
                original_format=orig_fmt,
            )
        except Exception as err:
            last_error = f"Fallback decode failed: {err}"

    return LoadedImageResult(
        png_bytes=b"",
        width=0,
        height=0,
        source_url=candidates[0] if candidates else "",
        error=last_error,
    )


class _FetchSignals(QObject):
    finished = pyqtSignal(str, object)  # (task_id, LoadedImageResult)


class ImageFetchRunnable(QRunnable):
    """Background worker for loading local files, inline bytes, or remote URLs."""

    def __init__(
        self,
        task_id: str,
        local_path: Optional[str] = None,
        inline_bytes: Optional[bytes] = None,
        inline_name: str = "clipboard.png",
        url_candidates: Optional[List[str]] = None,
        referer_hint: str = "",
        fallback_bitmap: Optional[bytes] = None,
    ):
        super().__init__()
        self.task_id = task_id
        self.local_path = local_path
        self.inline_bytes = inline_bytes
        self.inline_name = inline_name
        self.url_candidates = url_candidates or []
        self.referer_hint = referer_hint
        self.fallback_bitmap = fallback_bitmap
        self.signals = _FetchSignals()

    def run(self):
        try:
            if self.local_path:
                with open(self.local_path, "rb") as f:
                    raw = f.read()
                png_bytes, w, h, orig_fmt = decode_image_bytes_to_png(raw)
                res = LoadedImageResult(
                    png_bytes=png_bytes,
                    width=w,
                    height=h,
                    source_url=self.local_path,
                    filename=os.path.basename(self.local_path),
                    original_format=orig_fmt,
                )
            elif self.inline_bytes:
                png_bytes, w, h, orig_fmt = decode_image_bytes_to_png(self.inline_bytes)
                res = LoadedImageResult(
                    png_bytes=png_bytes,
                    width=w,
                    height=h,
                    source_url="",
                    filename=self.inline_name,
                    original_format=orig_fmt,
                )
            elif self.url_candidates:
                res = fetch_image_from_candidates(
                    self.url_candidates,
                    referer_hint=self.referer_hint,
                    fallback_bitmap=self.fallback_bitmap,
                )
            elif self.fallback_bitmap:
                png_bytes, w, h, orig_fmt = decode_image_bytes_to_png(self.fallback_bitmap)
                res = LoadedImageResult(
                    png_bytes=png_bytes,
                    width=w,
                    height=h,
                    filename="pasted_image.png",
                    original_format=orig_fmt,
                )
            else:
                res = LoadedImageResult(png_bytes=b"", width=0, height=0, error="No image source")
        except Exception as exc:
            res = LoadedImageResult(png_bytes=b"", width=0, height=0, error=str(exc))

        self.signals.finished.emit(self.task_id, res)
