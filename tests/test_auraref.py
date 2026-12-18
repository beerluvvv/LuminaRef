"""Automated verification suite for AuraRef."""

from __future__ import annotations

import base64
import io
import os
import sys
import tempfile

from PIL import Image, ImageDraw
from PyQt6.QtCore import QMimeData, QPointF, QRectF, QUrl
from PyQt6.QtWidgets import QApplication

from auraref.canvas.items import FrameItem, PaletteCardItem, ReferenceImageItem, TextNoteItem
from auraref.core.commands import AddItemsCommand
from auraref.core.image_loader import decode_image_bytes_to_png, extract_dominant_palette
from auraref.core.mime_parser import expand_highres_candidates, infer_referer, parse_mime_data, unwrap_proxy_url
from auraref.core.models import ColorSwatch, MAIN_LAYER_ID
from auraref.core.storage import export_scene_to_image, load_project, save_project
from auraref.i18n import detect_system_language, get_language, init_language, tr
from auraref.theme import APP_STYLESHEET
from auraref.ui.main_window import MainWindow


def make_test_webp(colors=((224, 122, 95), (61, 64, 91), (129, 178, 154), (242, 204, 143))) -> bytes:
    img = Image.new("RGBA", (320, 240))
    draw = ImageDraw.Draw(img)
    stripe = 320 // len(colors)
    for i, c in enumerate(colors):
        draw.rectangle([i * stripe, 0, (i + 1) * stripe, 240], fill=c + (255,))
    buf = io.BytesIO()
    img.save(buf, format="WEBP", quality=92)
    return buf.getvalue()


def test_mime_and_url_parsers():
    # 1. Pinterest high-res upgrade
    pin = "https://i.pinimg.com/236x/ab/cd/ef/sample.webp"
    cands = expand_highres_candidates(pin)
    assert cands[0] == "https://i.pinimg.com/originals/ab/cd/ef/sample.webp"
    assert "https://i.pinimg.com/originals/ab/cd/ef/sample.jpg" in cands
    assert "https://i.pinimg.com/736x/ab/cd/ef/sample.webp" in cands
    assert infer_referer(pin) == "https://www.pinterest.com/"

    # 2. ArtStation upgrade
    art = "https://cdna.artstation.com/p/assets/images/images/012/345/678/smaller_square/hero.jpg?12345"
    art_cands = expand_highres_candidates(art)
    assert "/4k/" in art_cands[0]
    assert any("/large/" in u for u in art_cands)
    assert infer_referer(art) == "https://www.artstation.com/"

    # 3. Proxy unwrapping (Google Images & Next.js)
    g_url = "https://www.google.com/imgres?imgurl=https%3A%2F%2Fexample.com%2Fart.webp&imgrefurl=https%3A%2F%2Fexample.com"
    assert unwrap_proxy_url(g_url) == "https://example.com/art.webp"
    nx_url = "https://studio.example.com/_next/image?url=%2Fstatic%2Fref.webp&w=1200&q=75"
    assert unwrap_proxy_url(nx_url) == "https://studio.example.com/static/ref.webp"

    # 4. HTML srcset + Data URI parsing
    webp_bytes = make_test_webp()
    b64 = base64.b64encode(webp_bytes).decode("ascii")
    mime = QMimeData()
    mime.setHtml(
        '<a href="https://www.pinterest.com/pin/12345/">'
        '<img src="https://i.pinimg.com/236x/11/22/33/pic.jpg" '
        'srcset="https://i.pinimg.com/236x/11/22/33/pic.jpg 1x, https://i.pinimg.com/736x/11/22/33/pic.jpg 3x">'
        "</a>"
    )
    payload = parse_mime_data(mime)
    assert len(payload.url_groups) == 1
    urls, ref = payload.url_groups[0]
    assert urls[0] == "https://i.pinimg.com/originals/11/22/33/pic.jpg"
    assert "pinterest.com" in ref

    mime_data_uri = QMimeData()
    mime_data_uri.setText(f"data:image/webp;base64,{b64}")
    p2 = parse_mime_data(mime_data_uri)
    assert len(p2.inline_images) == 1

    # 5. WebP decode + dominant palette extraction
    png_bytes, w, h, fmt = decode_image_bytes_to_png(webp_bytes)
    assert (w, h, fmt) == (320, 240, "WEBP")
    swatches = extract_dominant_palette(png_bytes, count=4)
    assert len(swatches) == 4
    print("[PASS] MIME parser, Pinterest/ArtStation resolvers, WebP decode & Palette extraction")


def test_full_board_workflow_and_storage(screenshot_path: str | None = None):
    app = QApplication.instance() or QApplication(sys.argv)
    app.setStyleSheet(APP_STYLESHEET)

    mw = MainWindow()
    mw.resize(1360, 820)
    scene = mw.scene
    view = mw.view

    # Decode 2 sample references
    png1, _, _, _ = decode_image_bytes_to_png(
        make_test_webp(((224, 122, 95), (61, 64, 91), (129, 178, 154), (242, 204, 143)))
    )
    png2, _, _, _ = decode_image_bytes_to_png(
        make_test_webp(((45, 58, 92), (108, 142, 230), (218, 176, 108), (240, 242, 248)))
    )

    # Create user board -> verify isolation!
    assert scene.delete_layer(MAIN_LAYER_ID) is False
    lyr_char = scene.create_layer("Персонажи", color="#4FA686")
    assert len(scene.layers) == 2
    assert scene.active_layer_id == lyr_char.layer_id

    # Switch back to Main Board and add items
    scene.set_active_layer(MAIN_LAYER_ID)
    img1 = ReferenceImageItem(png1, filename="warm_lighting_ref.webp", layer_id=MAIN_LAYER_ID)
    img1.setPos(80, 90)
    img2 = ReferenceImageItem(png2, filename="cyber_mood_ref.png", layer_id=MAIN_LAYER_ID)
    img2.setPos(460, 90)
    img2.set_grayscale(False)

    # Empty note starts with empty text (placeholder disappears on typing) and has 4 corner handles
    empty_note = TextNoteItem(layer_id=MAIN_LAYER_ID)
    assert empty_note.text() == ""
    assert len(empty_note._handle_positions()) == 4
    empty_note.deleteLater()

    note = TextNoteItem("Контраст тёплого света и холодных теней", font_size=12, layer_id=MAIN_LAYER_ID)
    note.setPos(80, 360)

    scene.undo_stack.push(AddItemsCommand(scene, [img1, img2, note], "Add Samples"))
    assert len(scene.items_by_id) == 3
    assert img1.isVisible() is True

    # Switching to new board hides Main Board items (new board is completely empty!)
    scene.set_active_layer(lyr_char.layer_id)
    assert img1.isVisible() is False
    assert len(scene.active_board_items()) == 0
    # Switching back to Main Board restores all its items intact!
    scene.set_active_layer(MAIN_LAYER_ID)
    assert img1.isVisible() is True
    assert len(scene.active_board_items()) == 3

    # Wrap img1 & img2 in a Frame
    scene.clearSelection()
    img1.setSelected(True)
    img2.setSelected(True)
    frame = scene.wrap_selection_in_frame(title="Освещение и атмосфера")
    assert frame is not None
    assert img1.parent_frame_id == frame.item_id
    assert img2.parent_frame_id == frame.item_id

    # Test moving Frame moves its child images automatically
    old_img1_pos = QPointF(img1.pos())
    frame._is_dragging_frame = True
    frame._last_pos = QPointF(frame.pos())
    scene.clearSelection()
    frame.setSelected(True)
    frame.setPos(frame.pos() + QPointF(30, 20))
    frame._is_dragging_frame = False
    assert (img1.pos() - old_img1_pos - QPointF(30, 20)).manhattanLength() < 1e-4

    # Test Grouping & Selection Expansion
    scene.clearSelection()
    img1.setSelected(True)
    note.setSelected(True)
    grp = scene.group_selected("Свет + Заметка")
    assert grp is not None
    scene.clearSelection()
    img1.setSelected(True)
    assert note.isSelected()  # Selecting one group member selects all members!

    # Test Eyedropper color pick + PaletteCardItem creation
    swatches = extract_dominant_palette(png1, count=4)
    for sw in swatches:
        mw._on_color_picked(sw, False)
    assert len(mw.drawer.palette_panel.collected_swatches) == 4
    view.place_palette_card(swatches, title="Тёплая палитра", near_item=img2)
    pal_cards = [it for it in scene.items_by_id.values() if isinstance(it, PaletteCardItem)]
    assert len(pal_cards) == 1

    # Test Crop + Undo/Redo
    img1.set_crop_rect(QRectF(20, 20, 260, 180))
    scene.record_crop_change(img1, QRectF(0, 0, 320, 240), QRectF(20, 20, 260, 180))
    assert img1.crop_rect.width() == 260
    scene.undo_stack.undo()
    assert img1.crop_rect.width() == 320
    scene.undo_stack.redo()
    assert img1.crop_rect.width() == 260

    # Test SQLite (.aref) Save & Reload Roundtrip
    with tempfile.TemporaryDirectory() as tmp:
        aref_path = os.path.join(tmp, "test_board.aref")
        export_path = os.path.join(tmp, "export.png")

        save_project(scene, aref_path, view_state={"zoom": 1.0, "cx": 300, "cy": 220})
        assert os.path.isfile(aref_path) and os.path.getsize(aref_path) > 1000

        # Export scene to PNG
        ok_exp = export_scene_to_image(scene, export_path, scale_factor=1.5)
        assert ok_exp and os.path.isfile(export_path)
        with Image.open(export_path) as exp_im:
            assert exp_im.width > 400 and exp_im.height > 200

        # Reload into fresh scene
        scene.reset_board()
        assert len(scene.items_by_id) == 0
        vstate = load_project(scene, aref_path)
        assert vstate["zoom"] == 1.0
        assert len(scene.layers) == 2
        assert len(scene.groups) == 1
        assert len(scene.items_by_id) == 5  # 2 images + 1 note + 1 frame + 1 palette card
        reloaded_img1 = scene.items_by_id[img1.item_id]
        assert isinstance(reloaded_img1, ReferenceImageItem)
        assert reloaded_img1.crop_rect.width() == 260
        assert reloaded_img1.parent_frame_id == frame.item_id

    # Optional visual render capture for UI review (with note selected to inspect 4 corner handles!)
    if screenshot_path:
        mw.show()
        app.processEvents()
        scene.set_active_layer(MAIN_LAYER_ID)
        scene.clearSelection()
        view.fit_content(False)
        # Select note directly to visually verify its 4 corner scale handles
        reloaded_note = scene.items_by_id[note.item_id]
        scene.direct_group_edit_id = reloaded_note.group_id
        reloaded_note.setSelected(True)
        app.processEvents()
        mw.grab().save(screenshot_path)
        mw.close()

    print("[PASS] Full Board workflow, Layers/Frames/Groups, Palettes, Undo/Redo, SQLite .aref & PNG export")


def test_i18n_auto_language():
    prev_env = os.environ.get("LUMINAREF_LANG")
    try:
        # Explicit EN (Europe / worldwide)
        os.environ["LUMINAREF_LANG"] = "en"
        assert detect_system_language() == "en"
        assert init_language("auto") == "en"
        assert get_language() == "en"
        assert tr("tab_boards") == "Boards"
        assert tr("default_board_name") == "Board"

        # Explicit RU (Russian-speaking)
        os.environ["LUMINAREF_LANG"] = "ru"
        assert detect_system_language() == "ru"
        assert init_language("auto") == "ru"
        assert get_language() == "ru"
        assert tr("tab_boards") == "Доски"
        assert tr("default_board_name") == "Доска"

        # Manual override beats auto
        assert init_language("en") == "en"
        assert tr("btn_new_board") == "+ New Board"
    finally:
        if prev_env is None:
            os.environ.pop("LUMINAREF_LANG", None)
        else:
            os.environ["LUMINAREF_LANG"] = prev_env
        init_language("auto")
    print("[PASS] Auto language detection & EN/RU localization")


if __name__ == "__main__":
    test_i18n_auto_language()
    test_mime_and_url_parsers()
    shot = sys.argv[1] if len(sys.argv) > 1 else None
    test_full_board_workflow_and_storage(shot)
    print("ALL TESTS PASSED!")
