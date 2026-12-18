<div align="center">

<img src="./assets/luminaref.png" width="128" alt="LuminaRef — minimalist desktop reference board logo">

# LuminaRef

<h3>Minimalist desktop reference board for artists &amp; designers</h3>

<p>
<strong>infinite canvas</strong> · <strong>browser drag &amp; drop</strong> · <strong>eyedropper &amp; palettes</strong> ·
<strong>6 studio themes</strong> · <strong>boards &amp; frames</strong> · <strong>auto EN / RU</strong>
</p>

<p>
<strong>Read this in other languages</strong><br>
<a href="README.md">🇺🇸 English</a> ·
<a href="README.ru.md">🇷🇺 Русский</a>
</p>

<p>
<img alt="Python 3.10+" src="https://img.shields.io/badge/Python-3.10%2B-3776AB?style=flat-square&amp;logo=python&amp;logoColor=white">
<img alt="PyQt6" src="https://img.shields.io/badge/UI-PyQt6-41CD52?style=flat-square&amp;logo=qt&amp;logoColor=white">
<img alt="Windows" src="https://img.shields.io/badge/platform-Windows-A78BFA?style=flat-square&amp;logo=windows&amp;logoColor=white">
<a href="LICENSE"><img alt="MIT License" src="https://img.shields.io/badge/license-MIT-3FB950?style=flat-square"></a>
</p>

<p>
<a href="#stack">Stack</a> ·
<a href="#highlights">Highlights</a> ·
<a href="#screenshots">Screenshots</a> ·
<a href="#themes">Themes</a> ·
<a href="#hotkeys">Hotkeys</a> ·
<a href="#quick-start">Quick Start</a> ·
<a href="#architecture">Architecture</a>
</p>

</div>

---

<table>
  <tr>
    <td>
      <strong>Collect, organize, and study visual references without clutter.</strong><br>
      LuminaRef is a fast, distraction-free desktop reference board built with Python and PyQt6 — featuring an infinite zoomable canvas, direct browser drag-and-drop with high-res Pinterest/ArtStation resolution upgrades, an eyedropper with auto-palette extraction, multi-board workspaces, frameless always-on-top overlay mode, and automatic EN/RU language detection.
    </td>
  </tr>
</table>

## Stack

| Core | Interface | Image &amp; Web | Storage &amp; Export |
|:--|:--|:--|:--|
| **Python 3.10+**<br>PyInstaller `.exe` ready | **PyQt6**<br>Floating HUD &amp; glass panels | **Pillow** + **httpx** + **requests**<br>WebP · PNG · JPG · GIF · TIFF | **SQLite** (`.lref`)<br>Single-file boards &amp; 1x–3x PNG/JPEG export |

## Highlights

- **Infinite reference canvas** — smooth zoom, pan, dot grid, non-destructive crop (`C`), grayscale toggle (`G`), horizontal/vertical flip, opacity control, and pixel-art nearest-neighbor mode.
- **Smart browser drag &amp; drop** — drag images straight from **Pinterest, ArtStation, Google Images, or any webpage** (including WebP &amp; Data URIs); LuminaRef automatically upgrades thumbnails to high-res originals when available.
- **Eyedropper &amp; mini-palettes** — sample any pixel on your board with a live loupe (`I`), copy HEX or RGB in one click, collect custom swatches, or auto-extract a 6-color palette card directly from any reference image.
- **Multi-boards, frames &amp; groups** — organize big projects across isolated boards, wrap related references in color-coded frames (`F`), group items (`Ctrl+G`), and auto-arrange or normalize sizes in one click.
- **Frameless &amp; always-on-top overlay** — pin LuminaRef over Photoshop, Blender, Figma, or any drawing app (`Ctrl+Shift+A`) and hide window chrome (`Ctrl+Shift+B`) or the side drawer (`Tab`) for a pure canvas.
- **Auto language detection (EN / RU)** — automatically launches in **English** for Europe &amp; worldwide locales and **Russian** for Russian-speaking systems, with manual override in **Settings**.
- **Layout-independent shortcuts** — all hotkeys work identically regardless of whether your OS keyboard is on EN or RU layout.

## Screenshots

<p align="center">
  <img src="./assets/scr1.jpg" alt="LuminaRef — workspace overview">
</p>
<p align="center">
  <img src="./assets/scr2.jpg" alt="LuminaRef — themes and tools">
</p>

## Themes

Switch between 6 handcrafted studio palettes or customize every color and panel opacity in **Settings (`Ctrl+,`)**:

| Theme | Mode | Palette |
|:--|:--|:--|
| **Obsidian Studio** | Dark | Deep charcoal canvas &amp; crisp periwinkle blue accent |
| **Pure Noir** | Dark | Ultra-dark obsidian canvas &amp; warm gold accent |
| **Midnight Emerald** | Dark | Dark pine slate &amp; fresh emerald green highlights |
| **Warm Espresso** | Dark | Rich dark roast &amp; warm terracotta accent |
| **Royal Amethyst** | Dark | Deep twilight indigo &amp; soft violet highlights |
| **Arctic Light** | Light | Clean studio light gray &amp; vibrant cobalt accent |

## Hotkeys

| Shortcut | Action |
|:--|:--|
| `V` / `H` / `Space + LMB` | Select / Hand / Pan infinite canvas |
| `Mouse Wheel` / `1` / `Shift + 1` | Zoom / Reset 100% / Fit entire board |
| `I` | Eyedropper (Color Picker with loupe &amp; HEX/RGB) |
| `C` (`Enter` / `Esc`) | Crop selected image |
| `G` | Toggle Grayscale (B&amp;W) |
| `Alt + H` / `Alt + V` | Flip horizontal / vertical |
| `T` | Add text note |
| `F` / `Ctrl + Alt + G` | Draw Frame / Wrap selection in Frame |
| `Ctrl + G` / `Ctrl + Shift + G` | Group / Ungroup |
| `[` / `]` and `Ctrl + [` / `Ctrl + ]` | Adjust stacking order (Z-Order) |
| `Tab` | Show / hide side Studio Drawer |
| `Ctrl + Shift + A` | Toggle Always on Top |
| `Ctrl + Shift + B` | Toggle Frameless overlay mode |
| `Ctrl + ,` | Open Settings &amp; Appearance |
| `Ctrl + S` / `Ctrl + O` / `Ctrl + Z` | Save (`.lref`) / Open / Undo |

## Quick Start

### Ready-to-run executable (Windows)

Download the prebuilt `.exe` (no Python required) from **[Releases](https://github.com/beerluvvv/LuminaRef/releases)**.

### Run from source

Prerequisites: **Python 3.10+**.

```powershell
git clone https://github.com/beerluvvv/LuminaRef.git
cd LuminaRef
pip install -r requirements.txt
python main.py
```

Or double-click `run.bat` on Windows.

### Build `.exe` (PyInstaller)

```powershell
pip install pyinstaller
pyinstaller LuminaRef.spec
```

### Local settings

Theme, custom colors, panel opacity, and language preference are automatically saved to:

```text
%USERPROFILE%\.luminaref_settings.json
```

## Architecture

```text
.
├── main.py                  # Application entry point, icon, auto-language & theme init
├── LuminaRef.spec           # PyInstaller single-file Windows build spec
├── auraref/
│   ├── i18n.py              # Auto OS locale detection (EN / RU) & UI translations
│   ├── theme.py             # 6 studio presets, dynamic QSS builder & JSON persistence
│   ├── canvas/
│   │   ├── view.py          # Infinite viewport, zoom/pan, drag & drop, eyedropper loupe
│   │   ├── scene.py         # Multi-board layers, frames, groups, Z-order & undo stack
│   │   ├── items.py         # Reference image, crop, text note, frame & palette card items
│   │   └── arrange.py       # Optimal, grid, row/column layout & size normalization
│   ├── core/
│   │   ├── image_loader.py  # Async web/file loader, WebP decode & dominant palette extractor
│   │   ├── mime_parser.py   # Browser HTML/srcset, Pinterest/ArtStation & proxy URL resolver
│   │   ├── storage.py       # Single-file SQLite (.lref) save/load & 1x–3x PNG/JPEG export
│   │   ├── hotkeys.py       # Layout-independent EN/RU physical key normalizer
│   │   ├── commands.py      # QUndoCommand implementations for undo/redo
│   │   └── models.py        # Core dataclasses (LayerData, ColorSwatch, LoadedImageResult)
│   └── ui/
│       ├── main_window.py   # Floating top bar, bottom HUD, toasts & overlay window modes
│       ├── panels.py        # Collapsible Studio Drawer (Boards / Palette / Properties)
│       ├── dialogs.py       # Settings (Appearance & Language), Export & Shortcuts modals
│       └── icons.py         # Procedural crisp vector icons
└── tests/
    └── test_auraref.py      # Automated test suite (i18n, MIME, canvas, SQLite & export)
```

## License

Released under the [MIT License](LICENSE).
