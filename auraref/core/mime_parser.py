"""Smart MIME & URL parser for browser Drag & Drop and Clipboard pasting.

Handles Chrome/Edge/Firefox Windows drag payloads, HTML fragments (including
Windows CF_HTML SourceURL), srcset highest-resolution selection, Pinterest,
ArtStation, Google Images, Next.js image proxies, X/Twitter, Data URIs,
local files, and raw clipboard bitmaps.
"""

from __future__ import annotations

import base64
import html
import os
import re
from dataclasses import dataclass, field
from html.parser import HTMLParser
from typing import List, Optional, Tuple
from urllib.parse import parse_qs, unquote, urljoin, urlparse

from PyQt6.QtCore import QBuffer, QIODevice, QMimeData
from PyQt6.QtGui import QImage

SUPPORTED_LOCAL_EXTS = {
    ".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif",
    ".tif", ".tiff", ".ico", ".avif", ".jfif",
}


@dataclass
class DropPayload:
    """Normalized drop/paste target extracted from QMimeData."""
    local_files: List[str] = field(default_factory=list)
    # List of (candidate_urls_in_priority_order, referer_hint)
    url_groups: List[Tuple[List[str], str]] = field(default_factory=list)
    inline_images: List[Tuple[bytes, str]] = field(default_factory=list)  # (raw_bytes, name)
    fallback_bitmap: Optional[bytes] = None  # Raw PNG bytes if QMimeData also carried QImage
    plain_text: Optional[str] = None


class _ImgTagParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.img_urls: List[str] = []
        self.link_urls: List[str] = []

    def handle_starttag(self, tag: str, attrs):
        attr_map = {k.lower(): (v or "").strip() for k, v in attrs}
        t = tag.lower()
        if t in ("img", "source"):
            # Prefer highest-resolution from srcset first
            srcset = attr_map.get("srcset") or attr_map.get("data-srcset")
            if srcset:
                best = _pick_best_srcset(srcset)
                if best:
                    self.img_urls.append(best)
            for key in ("data-original", "data-full-url", "data-hi-res-src", "data-src", "src"):
                val = attr_map.get(key)
                if val:
                    self.img_urls.append(val)
        elif t == "a":
            href = attr_map.get("href")
            if href:
                self.link_urls.append(href)


def _pick_best_srcset(srcset: str) -> Optional[str]:
    """Parse HTML srcset and pick the highest resolution / pixel-density URL."""
    candidates: List[Tuple[float, str]] = []
    # Split carefully on commas that precede a URL (not commas inside URLs like Cloudinary transforms)
    parts = re.split(r",\s+(?=(?:https?:|/|data:))", srcset.strip())
    for part in parts:
        tokens = part.strip().split()
        if not tokens:
            continue
        url = tokens[0]
        score = 1.0
        if len(tokens) > 1:
            desc = tokens[1].lower()
            if desc.endswith("w"):
                try:
                    score = float(desc[:-1])
                except ValueError:
                    pass
            elif desc.endswith("x"):
                try:
                    score = float(desc[:-1]) * 1000.0
                except ValueError:
                    pass
        candidates.append((score, url))
    if not candidates:
        return None
    candidates.sort(key=lambda x: x[0], reverse=True)
    return candidates[0][1]


def unwrap_proxy_url(url: str) -> str:
    """Unwrap Google Images / Next.js / proxy redirect URLs to get the real image URL."""
    url = html.unescape(url.strip())
    parsed = urlparse(url)
    host = parsed.netloc.lower()
    qs = parse_qs(parsed.query)

    # Google Images /imgres?imgurl=...
    if "google." in host and parsed.path.startswith("/imgres") and "imgurl" in qs:
        return unquote(qs["imgurl"][0])

    # DuckDuckGo / Yandex / Bing image proxy
    if "bing.com" in host and "mediaurl" in qs:
        return unquote(qs["mediaurl"][0])
    if "yandex." in host and "img_url" in qs:
        return unquote(qs["img_url"][0])

    # Next.js /_next/image?url=...
    if "/_next/image" in parsed.path and "url" in qs:
        inner = unquote(qs["url"][0])
        if inner.startswith("/"):
            return f"{parsed.scheme}://{parsed.netloc}{inner}"
        if inner.startswith("http"):
            return inner

    # Cloudflare / WordPress / generic ?url=
    if parsed.path.startswith("/cdn-cgi/image/"):
        m = re.search(r"(https?://.+)$", parsed.path)
        if m:
            return m.group(1)

    return url


def expand_highres_candidates(url: str) -> List[str]:
    """Generate ordered high-resolution upgrade candidates + original fallback."""
    url = unwrap_proxy_url(url)
    candidates: List[str] = []
    parsed = urlparse(url)
    host = parsed.netloc.lower()

    # 1. Pinterest CDN (i.pinimg.com): upgrade thumbnails -> originals -> 1200x -> 736x -> original
    if "pinimg.com" in host:
        m = re.match(r"^(https?://i\.pinimg\.com)/(?:\d+x(?:_\w+)?|originals)/(.+)$", url)
        if m:
            base, rest = m.group(1), m.group(2)
            candidates.append(f"{base}/originals/{rest}")
            if rest.lower().endswith(".webp"):
                stem = rest[:-5]
                candidates.append(f"{base}/originals/{stem}.jpg")
                candidates.append(f"{base}/originals/{stem}.png")
            candidates.append(f"{base}/1200x/{rest}")
            candidates.append(f"{base}/736x/{rest}")
            if url not in candidates:
                candidates.append(url)
            return _dedupe(candidates)

    # 2. ArtStation CDN (cdna.artstation.com / cdnb.artstation.com)
    if "artstation.com" in host and "/assets/images/images/" in parsed.path:
        # Replace smaller_square / small / medium with 4k -> large -> original
        for size_dir in ("/smaller_square/", "/small/", "/medium/", "/micro_square/"):
            if size_dir in url:
                candidates.append(url.replace(size_dir, "/4k/"))
                candidates.append(url.replace(size_dir, "/large/"))
                break
        if "/large/" in url:
            candidates.append(url.replace("/large/", "/4k/"))
        candidates.append(url)
        return _dedupe(candidates)

    # 3. X / Twitter (pbs.twimg.com/media/...)
    if "pbs.twimg.com" in host and "/media/" in parsed.path:
        clean = re.sub(r"([?&])name=[^&]+", r"\1name=orig", url)
        if "name=" not in clean:
            sep = "&" if "?" in clean else "?"
            clean = f"{clean}{sep}name=orig"
        candidates.append(clean)
        candidates.append(url)
        return _dedupe(candidates)

    # 4. Reddit preview -> i.redd.it
    if "preview.redd.it" in host:
        direct = url.replace("preview.redd.it", "i.redd.it").split("?")[0]
        candidates.append(direct)
        candidates.append(url)
        return _dedupe(candidates)

    # 5. ArtStation / Pinterest / Behance / etc. generic
    candidates.append(url)
    return _dedupe(candidates)


def infer_referer(url: str, source_url_hint: str = "") -> str:
    """Pick the best initial Referer header for a given image URL."""
    if source_url_hint and source_url_hint.startswith(("http://", "https://")):
        return source_url_hint
    parsed = urlparse(url)
    host = parsed.netloc.lower()
    if "pinimg.com" in host or "pinterest." in host:
        return "https://www.pinterest.com/"
    if "artstation.com" in host:
        return "https://www.artstation.com/"
    if "pximg.net" in host or "pixiv.net" in host:
        return "https://www.pixiv.net/"
    if "deviantart" in host or "wixmp.com" in host:
        return "https://www.deviantart.com/"
    if "behance.net" in host or "mir-s3-cdn-cf.behance.net" in host:
        return "https://www.behance.net/"
    if "dribbble.com" in host:
        return "https://dribbble.com/"
    if "redd.it" in host or "reddit" in host:
        return "https://www.reddit.com/"
    if parsed.scheme and parsed.netloc:
        return f"{parsed.scheme}://{parsed.netloc}/"
    return ""


def decode_data_uri(data_uri: str) -> Optional[Tuple[bytes, str]]:
    """Decode `data:image/...;base64,...` into raw bytes and extension."""
    m = re.match(r"^data:image/([a-zA-Z0-9.+-]+)(?:;[^,]*)?,(.*)$", data_uri.strip(), re.DOTALL)
    if not m:
        return None
    subtype = m.group(1).lower()
    payload = m.group(2)
    is_b64 = ";base64," in data_uri[:80].lower()
    try:
        raw = base64.b64decode(payload) if is_b64 else unquote(payload).encode("utf-8")
        return raw, f"inline.{subtype}"
    except Exception:
        return None


def _extract_windows_source_url(mime: QMimeData) -> str:
    """Extract Windows CF_HTML SourceURL header if present."""
    for fmt in ("HTML Format", "text/html"):
        if mime.hasFormat(fmt):
            raw = bytes(mime.data(fmt)).decode("utf-8", errors="ignore")
            m = re.search(r"^SourceURL:(https?://\S+)", raw, re.MULTILINE)
            if m:
                return m.group(1).strip()
    return ""


def _qimage_to_png_bytes(img: QImage) -> Optional[bytes]:
    if img.isNull():
        return None
    buf = QBuffer()
    buf.open(QIODevice.OpenModeFlag.WriteOnly)
    ok = img.save(buf, "PNG")
    buf.close()
    return bytes(buf.data()) if ok else None


def _dedupe(items: List[str]) -> List[str]:
    seen = set()
    out = []
    for x in items:
        if x and x not in seen:
            seen.add(x)
            out.append(x)
    return out


def parse_mime_data(mime: QMimeData) -> DropPayload:
    """Thoroughly inspect QMimeData from drag-and-drop or clipboard."""
    payload = DropPayload()
    source_url_hint = _extract_windows_source_url(mime)

    # 0. Capture raw image / webp / png clipboard payload as fallback (or primary if no URLs)
    for raw_fmt, ext in (
        ("image/webp", "clipboard.webp"),
        ("image/png", "clipboard.png"),
        ("PNG", "clipboard.png"),
        ("image/jpeg", "clipboard.jpg"),
    ):
        if mime.hasFormat(raw_fmt):
            raw_bytes = bytes(mime.data(raw_fmt))
            if len(raw_bytes) > 32:
                payload.fallback_bitmap = raw_bytes
                break

    if payload.fallback_bitmap is None and mime.hasImage():
        img = mime.imageData()
        if isinstance(img, QImage) and not img.isNull():
            payload.fallback_bitmap = _qimage_to_png_bytes(img)

    # 1. Local files & remote URLs from text/uri-list
    remote_urls_from_uri: List[str] = []
    if mime.hasUrls():
        for qurl in mime.urls():
            if qurl.isLocalFile():
                local_path = qurl.toLocalFile()
                if os.path.isfile(local_path):
                    ext = os.path.splitext(local_path)[1].lower()
                    if ext in SUPPORTED_LOCAL_EXTS or ext == "":
                        payload.local_files.append(local_path)
            else:
                u = qurl.toString().strip()
                if u.startswith(("http://", "https://")):
                    remote_urls_from_uri.append(u)
                elif u.startswith("data:image/"):
                    decoded = decode_data_uri(u)
                    if decoded:
                        payload.inline_images.append(decoded)

    # 1b. Windows/Firefox dragged link format (text/x-moz-url -> UTF-16 "URL\nTitle")
    if mime.hasFormat("text/x-moz-url"):
        raw_moz = bytes(mime.data("text/x-moz-url"))
        for enc in ("utf-16-le", "utf-8"):
            try:
                first_line = raw_moz.decode(enc, errors="ignore").splitlines()[0].strip("\x00 \r\n\t")
                if first_line.startswith(("http://", "https://")):
                    remote_urls_from_uri.append(first_line)
                    break
            except Exception:
                pass

    # 2. HTML fragment (Browser drags almost always include rich <img> or <a> tags here!)
    html_img_urls: List[str] = []
    html_link_urls: List[str] = []
    if mime.hasHtml():
        html_str = mime.html()
        parser = _ImgTagParser()
        try:
            parser.feed(html_str)
        except Exception:
            pass
        for u in parser.img_urls:
            if u.startswith("data:image/"):
                decoded = decode_data_uri(u)
                if decoded:
                    payload.inline_images.append(decoded)
            else:
                if u.startswith("//"):
                    u = "https:" + u
                elif u.startswith("/") and source_url_hint:
                    u = urljoin(source_url_hint, u)
                if u.startswith(("http://", "https://")):
                    html_img_urls.append(u)
        for u in parser.link_urls:
            if u.startswith("//"):
                u = "https:" + u
            elif u.startswith("/") and source_url_hint:
                u = urljoin(source_url_hint, u)
            if u.startswith(("http://", "https://")):
                html_link_urls.append(u)

    # 3. Plain text URL (e.g., user copied/dragged an image link or Pinterest/ArtStation page URL)
    text_urls: List[str] = []
    if mime.hasText():
        txt = mime.text().strip()
        if txt.startswith("data:image/"):
            decoded = decode_data_uri(txt)
            if decoded:
                payload.inline_images.append(decoded)
        elif re.match(r"^https?://\S+$", txt):
            text_urls.append(txt)
        else:
            lines = [ln.strip() for ln in txt.splitlines() if ln.strip()]
            all_urls = all(re.match(r"^https?://\S+$", ln) for ln in lines) and len(lines) > 0
            if all_urls:
                text_urls.extend(lines)
            else:
                embedded = re.findall(r"https?://[^\s<>\"']+", txt)
                if embedded and any(
                    k in embedded[0].lower()
                    for k in ("pinterest.", "pin.it", "pinimg.com", "artstation.com", ".png", ".jpg", ".jpeg", ".webp", ".gif")
                ):
                    text_urls.extend(embedded)
                elif txt:
                    payload.plain_text = txt

    # Build prioritized URL groups
    if html_img_urls:
        combined_candidates: List[str] = []
        for u in _dedupe(html_img_urls):
            combined_candidates.extend(expand_highres_candidates(u))
        for u in remote_urls_from_uri + html_link_urls:
            for c in expand_highres_candidates(u):
                if c not in combined_candidates:
                    combined_candidates.append(c)
        ref = infer_referer(combined_candidates[0], source_url_hint or (html_link_urls[0] if html_link_urls else ""))
        payload.url_groups.append((_dedupe(combined_candidates), ref))
    elif remote_urls_from_uri:
        for u in _dedupe(remote_urls_from_uri):
            cands = expand_highres_candidates(u)
            payload.url_groups.append((cands, infer_referer(cands[0], source_url_hint)))
    elif html_link_urls:
        for u in _dedupe(html_link_urls):
            cands = expand_highres_candidates(u)
            payload.url_groups.append((cands, infer_referer(cands[0], source_url_hint)))
    elif text_urls:
        for u in _dedupe(text_urls):
            cands = expand_highres_candidates(u)
            payload.url_groups.append((cands, infer_referer(cands[0], source_url_hint)))

    return payload
