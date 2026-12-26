"""Wektorowe ikony graficzne SVG dla paska narzędzi PDF Studio 1.0."""

from __future__ import annotations

from PySide6.QtCore import QByteArray, QRectF, Qt
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

SVG_ICONS: dict[str, str] = {
    "open": (
        '<path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V7z"/>'
    ),
    "recent": (
        '<circle cx="12" cy="12" r="9"/>'
        '<path d="M12 7v5l3.5 2"/>'
    ),
    "save": (
        '<path d="M5 3h11l4 4v12a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2z"/>'
        '<path d="M7 3v5h8V3"/>'
        '<rect x="7" y="13" width="10" height="6" rx="1"/>'
    ),
    "print": (
        '<path d="M6 9V3h12v6"/>'
        '<path d="M6 18H4a2 2 0 0 1-2-2v-5a2 2 0 0 1 2-2h16a2 2 0 0 1 2 2v5a2 2 0 0 1-2 2h-2"/>'
        '<rect x="6" y="14" width="12" height="7" rx="1"/>'
    ),
    "undo": (
        '<path d="M9 14L4 9l5-5"/>'
        '<path d="M4 9h10.5a5.5 5.5 0 0 1 0 11H11"/>'
    ),
    "redo": (
        '<path d="M15 14l5-5-5-5"/>'
        '<path d="M20 9H9.5a5.5 5.5 0 0 0 0 11H13"/>'
    ),
    "rotate_left": (
        '<path d="M3 12a9 9 0 1 0 3-6.7L3 8"/>'
        '<path d="M3 3v5h5"/>'
    ),
    "rotate_right": (
        '<path d="M21 12a9 9 0 1 1-3-6.7L21 8"/>'
        '<path d="M21 3v5h-5"/>'
    ),
    "select": (
        '<path d="M5 3l13 8-6 1.8L9.5 19 5 3z"/>'
    ),
    "edit": (
        '<path d="M11 4H5a2 2 0 0 0-2 2v13a2 2 0 0 0 2 2h13a2 2 0 0 0 2-2v-6"/>'
        '<path d="M18.5 2.5a2.1 2.1 0 0 1 3 3L12 15l-4 1 1-4 9.5-9.5z"/>'
    ),
    "highlight": (
        '<path d="M15 4l5 5-9.5 9.5H5.5v-5L15 4z"/>'
        '<path d="M3 21h18"/>'
    ),
    "ink": (
        '<path d="M3 17c2-4 5-4 7 0s5 4 7 0 3-3 4-3"/>'
        '<path d="M16 4l4 4-8 8H8v-4l8-8z"/>'
    ),
    "comment": (
        '<path d="M21 15a2 2 0 0 1-2 2H8l-5 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2v10z"/>'
        '<path d="M8 8h8"/>'
        '<path d="M8 12h5"/>'
    ),
    "text": (
        '<path d="M4 6V4h16v2"/>'
        '<path d="M12 4v16"/>'
        '<path d="M9 20h6"/>'
    ),
    "edit_pdf_text": (
        '<path d="M4 6V4h10v2"/>'
        '<path d="M9 4v14"/>'
        '<path d="M7 18h4"/>'
        '<path d="M16.5 11.5l3 3-5.5 5.5H11v-3l5.5-5.5z"/>'
    ),
    "redact": (
        '<rect x="3" y="8" width="18" height="8" fill="currentColor"/>'
        '<path d="M3 4h18"/>'
        '<path d="M3 20h18"/>'
    ),
    "whiteout": (
        '<path d="M7 20h14"/>'
        '<path d="M4.5 14.5l8-8a2.1 2.1 0 0 1 3 0l4 4a2.1 2.1 0 0 1 0 3l-6 6H7.5l-3-3a2.1 2.1 0 0 1 0-2z"/>'
        '<path d="M9.5 9.5l5 5"/>'
    ),
    "signature": (
        '<path d="M3 19h18"/>'
        '<path d="M4 15c2-5 4-5 5-1s3 3 5-2 3-2 4 1"/>'
        '<path d="M17 3l4 4-6 6-4-4 6-6z"/>'
    ),
    "search": (
        '<circle cx="10.5" cy="10.5" r="6.5"/>'
        '<path d="M21 21l-5.2-5.2"/>'
    ),
    "translate": (
        '<circle cx="12" cy="12" r="9"/>'
        '<path d="M3 12h18"/>'
        '<path d="M12 3a14 14 0 0 1 0 18"/>'
        '<path d="M12 3a14 14 0 0 0 0 18"/>'
    ),
    "copy": (
        '<rect x="9" y="9" width="11" height="11" rx="2"/>'
        '<path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"/>'
    ),
    "trash": (
        '<path d="M3 6h18"/>'
        '<path d="M8 6V4h8v2"/>'
        '<path d="M6 6l1 14a2 2 0 0 0 2 2h6a2 2 0 0 0 2-2l1-14"/>'
        '<path d="M10 11v6"/>'
        '<path d="M14 11v6"/>'
    ),
    "palette": (
        '<circle cx="12" cy="12" r="9"/>'
        '<circle cx="9" cy="10" r="1.2" fill="currentColor"/>'
        '<circle cx="14" cy="9" r="1.2" fill="currentColor"/>'
        '<circle cx="15.5" cy="13.5" r="1.2" fill="currentColor"/>'
    ),
    "select_all": (
        '<path d="M4 7V4h3"/>'
        '<path d="M17 4h3v3"/>'
        '<path d="M4 17v3h3"/>'
        '<path d="M17 20h3v-3"/>'
        '<path d="M8 9h8"/>'
        '<path d="M8 12h8"/>'
        '<path d="M8 15h5"/>'
    ),
    "move_resize": (
        '<path d="M5 9l-3 3 3 3"/>'
        '<path d="M9 5l3-3 3 3"/>'
        '<path d="M15 19l-3 3-3-3"/>'
        '<path d="M19 9l3 3-3 3"/>'
        '<path d="M2 12h20"/>'
        '<path d="M12 2v20"/>'
    ),
    "scale": (
        '<path d="M15 3h6v6"/>'
        '<path d="M9 21H3v-6"/>'
        '<path d="M21 3l-7 7"/>'
        '<path d="M3 21l7-7"/>'
    ),
}


def make_svg_icon(name: str, color: str = "#1e293b", size: int = 22) -> QIcon:
    """Renderuje ostrą ikonę SVG w podanym kolorze."""
    body = SVG_ICONS.get(name, "")
    svg_xml = (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{size}" height="{size}" '
        f'viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2" '
        f'stroke-linecap="round" stroke-linejoin="round">{body}</svg>'
    )
    renderer = QSvgRenderer(QByteArray(svg_xml.encode("utf-8")))
    pix = QPixmap(size * 2, size * 2)
    pix.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pix)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    renderer.render(painter, QRectF(0, 0, size * 2, size * 2))
    painter.end()
    pix.setDevicePixelRatio(2.0)
    return QIcon(pix)
