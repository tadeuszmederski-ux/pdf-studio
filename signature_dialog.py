"""Okno tworzenia i wczytywania podpisów (rysowanie, wpisanie, import skanu z usunięciem tła)."""

from __future__ import annotations

import os
import time
from pathlib import Path
from typing import List, Optional

from PIL import Image
from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QFont, QImage, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSlider,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from app_paths import get_data_dir


def get_signatures_dir() -> Path:
    sig_dir = get_data_dir() / "signatures"
    sig_dir.mkdir(parents=True, exist_ok=True)
    return sig_dir


def list_saved_signatures() -> List[Path]:
    sig_dir = get_signatures_dir()
    return sorted(sig_dir.glob("*.png"), key=lambda p: p.stat().st_mtime, reverse=True)


def _crop_transparent_image(qimg: QImage, margin: int = 12) -> Optional[QImage]:
    """Przycina przezroczyste marginesy wokół podpisu."""
    img = qimg.convertToFormat(QImage.Format.Format_RGBA8888)
    w, h = img.width(), img.height()
    min_x, min_y, max_x, max_y = w, h, -1, -1
    for y in range(h):
        for x in range(w):
            if img.pixelColor(x, y).alpha() > 10:
                if x < min_x:
                    min_x = x
                if y < min_y:
                    min_y = y
                if x > max_x:
                    max_x = x
                if y > max_y:
                    max_y = y
    if max_x < min_x or max_y < min_y:
        return None
    x0 = max(0, min_x - margin)
    y0 = max(0, min_y - margin)
    x1 = min(w - 1, max_x + margin)
    y1 = min(h - 1, max_y + margin)
    return img.copy(x0, y0, x1 - x0 + 1, y1 - y0 + 1)


def _remove_white_background(in_path: str, out_path: str, threshold: int = 230) -> None:
    """Usuwa jasne/białe tło ze skanu podpisu, tworząc przezroczysty PNG."""
    img = Image.open(in_path).convert("RGBA")
    pixels = img.getdata()
    new_pixels = []
    for r, g, b, a in pixels:
        if r >= threshold and g >= threshold and b >= threshold:
            new_pixels.append((255, 255, 255, 0))
        else:
            new_pixels.append((r, g, b, a))
    img.putdata(new_pixels)
    bbox = img.getbbox()
    if bbox:
        img = img.crop(bbox)
    img.save(out_path, "PNG")


class DrawSignaturePad(QWidget):
    """Płótno do płynnego rysowania podpisu myszką lub rysikiem."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setMinimumSize(460, 190)
        self._strokes: List[tuple[QPainterPath, QColor, float]] = []
        self._current_path: Optional[QPainterPath] = None
        self.pen_color = QColor("#0d2b6b")
        self.pen_width = 3.2
        self.setCursor(Qt.CursorShape.CrossCursor)

    def clear(self) -> None:
        self._strokes.clear()
        self._current_path = None
        self.update()

    def is_empty(self) -> bool:
        return len(self._strokes) == 0

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            path = QPainterPath()
            path.moveTo(event.position())
            self._current_path = path
            self._strokes.append((path, QColor(self.pen_color), self.pen_width))
            self.update()

    def mouseMoveEvent(self, event) -> None:
        if self._current_path is not None and (event.buttons() & Qt.MouseButton.LeftButton):
            self._current_path.lineTo(event.position())
            self.update()

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._current_path = None

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        # Tło kartki z linią bazową
        painter.fillRect(self.rect(), QColor("#ffffff"))
        painter.setPen(QPen(QColor("#cbd5e1"), 1, Qt.PenStyle.DashLine))
        baseline_y = int(self.height() * 0.75)
        painter.drawLine(24, baseline_y, self.width() - 24, baseline_y)
        painter.setPen(QPen(QColor("#94a3b8"), 1))
        painter.drawRect(0, 0, self.width() - 1, self.height() - 1)

        for path, color, width in self._strokes:
            pen = QPen(color, width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
            painter.setPen(pen)
            painter.drawPath(path)

    def render_to_image(self) -> Optional[QImage]:
        if self.is_empty():
            return None
        scale = 2.0
        img = QImage(int(self.width() * scale), int(self.height() * scale), QImage.Format.Format_RGBA8888)
        img.fill(Qt.GlobalColor.transparent)
        painter = QPainter(img)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.scale(scale, scale)
        for path, color, width in self._strokes:
            pen = QPen(color, width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
            painter.setPen(pen)
            painter.drawPath(path)
        painter.end()
        return _crop_transparent_image(img)


class SignatureDialog(QDialog):
    """Dialog tworzenia nowego podpisu: rysowany, tekstowy lub z obrazu."""

    INK_COLORS = [
        ("Granatowy (długopis)", "#0d2b6b"),
        ("Czarny", "#111827"),
        ("Niebieski", "#1d4ed8"),
        ("Czerwony (pieczątka)", "#b91c1c"),
    ]

    TYPE_FONTS = [
        "Segoe Script",
        "Lucida Handwriting",
        "Brush Script MT",
        "Georgia",
        "Segoe UI",
    ]

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Utwórz podpis")
        self.resize(540, 360)
        self.saved_path: Optional[str] = None
        self._imported_file: Optional[str] = None

        layout = QVBoxLayout(self)
        self.tabs = QTabWidget()
        layout.addWidget(self.tabs)

        self._build_draw_tab()
        self._build_type_tab()
        self._build_image_tab()

        btn_row = QHBoxLayout()
        btn_row.addStretch()
        btn_cancel = QPushButton("Anuluj")
        btn_cancel.clicked.connect(self.reject)
        btn_ok = QPushButton("Zapisz i użyj podpisu")
        btn_ok.setDefault(True)
        btn_ok.clicked.connect(self._on_accept)
        btn_row.addWidget(btn_cancel)
        btn_row.addWidget(btn_ok)
        layout.addLayout(btn_row)

    def _build_draw_tab(self) -> None:
        tab = QWidget()
        v = QVBoxLayout(tab)

        controls = QHBoxLayout()
        controls.addWidget(QLabel("Kolor:"))
        self.draw_color_combo = QComboBox()
        for name, hex_val in self.INK_COLORS:
            self.draw_color_combo.addItem(name, hex_val)
        self.draw_color_combo.currentIndexChanged.connect(self._update_draw_pen)
        controls.addWidget(self.draw_color_combo)

        controls.addWidget(QLabel("Grubość:"))
        self.draw_width_slider = QSlider(Qt.Orientation.Horizontal)
        self.draw_width_slider.setRange(15, 70)
        self.draw_width_slider.setValue(32)
        self.draw_width_slider.setFixedWidth(100)
        self.draw_width_slider.valueChanged.connect(self._update_draw_pen)
        controls.addWidget(self.draw_width_slider)

        controls.addStretch()
        btn_clear = QPushButton("Wyczyść")
        btn_clear.clicked.connect(lambda: self.pad.clear())
        controls.addWidget(btn_clear)
        v.addLayout(controls)

        self.pad = DrawSignaturePad()
        v.addWidget(self.pad)

        hint = QLabel("Narysuj podpis myszką lub touchpadem powyżej linii przerywanej.")
        hint.setStyleSheet("color: #64748b; font-size: 11px;")
        v.addWidget(hint)
        self.tabs.addTab(tab, "Rysuj podpis")

    def _update_draw_pen(self) -> None:
        self.pad.pen_color = QColor(self.draw_color_combo.currentData())
        self.pad.pen_width = self.draw_width_slider.value() / 10.0

    def _build_type_tab(self) -> None:
        tab = QWidget()
        v = QVBoxLayout(tab)

        row1 = QHBoxLayout()
        row1.addWidget(QLabel("Imię i nazwisko:"))
        self.type_edit = QLineEdit()
        self.type_edit.setPlaceholderText("np. Jan Kowalski")
        self.type_edit.textChanged.connect(self._update_type_preview)
        row1.addWidget(self.type_edit)
        v.addLayout(row1)

        row2 = QHBoxLayout()
        row2.addWidget(QLabel("Styl pisma:"))
        self.type_font_combo = QComboBox()
        self.type_font_combo.addItems(self.TYPE_FONTS)
        self.type_font_combo.currentIndexChanged.connect(self._update_type_preview)
        row2.addWidget(self.type_font_combo)

        row2.addWidget(QLabel("Kolor:"))
        self.type_color_combo = QComboBox()
        for name, hex_val in self.INK_COLORS:
            self.type_color_combo.addItem(name, hex_val)
        self.type_color_combo.currentIndexChanged.connect(self._update_type_preview)
        row2.addWidget(self.type_color_combo)
        v.addLayout(row2)

        self.type_preview = QLabel("Podgląd podpisu")
        self.type_preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.type_preview.setMinimumHeight(140)
        self.type_preview.setStyleSheet("background: #ffffff; border: 1px solid #cbd5e1; border-radius: 4px;")
        v.addWidget(self.type_preview)

        self._update_type_preview()
        self.tabs.addTab(tab, "Wpisz podpis")

    def _update_type_preview(self) -> None:
        text = self.type_edit.text().strip() or "Jan Kowalski"
        font = QFont(self.type_font_combo.currentText(), 32)
        font.setItalic(True)
        color_hex = self.type_color_combo.currentData()
        self.type_preview.setFont(font)
        self.type_preview.setText(text)
        self.type_preview.setStyleSheet(
            f"background: #ffffff; border: 1px solid #cbd5e1; border-radius: 4px; color: {color_hex};"
        )

    def _build_image_tab(self) -> None:
        tab = QWidget()
        v = QVBoxLayout(tab)

        row = QHBoxLayout()
        btn_pick = QPushButton("Wybierz plik obrazu (PNG / JPG)...")
        btn_pick.clicked.connect(self._pick_image)
        row.addWidget(btn_pick)

        self.remove_bg_check = QCheckBox("Automatycznie usuń białe tło (przezroczystość)")
        self.remove_bg_check.setChecked(True)
        row.addWidget(self.remove_bg_check)
        v.addLayout(row)

        self.img_preview = QLabel("Nie wybrano obrazu podpisu")
        self.img_preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.img_preview.setMinimumHeight(160)
        self.img_preview.setStyleSheet("background: #ffffff; border: 1px solid #cbd5e1; color: #64748b;")
        v.addWidget(self.img_preview)

        self.tabs.addTab(tab, "Wczytaj obraz")

    def _pick_image(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Wybierz obraz podpisu",
            "",
            "Obrazy (*.png *.jpg *.jpeg *.bmp *.webp)",
        )
        if not path:
            return
        self._imported_file = path
        pix = QPixmap(path)
        if not pix.isNull():
            self.img_preview.setPixmap(
                pix.scaled(420, 150, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
            )

    def _render_typed_signature(self) -> Optional[QImage]:
        text = self.type_edit.text().strip()
        if not text:
            return None
        img = QImage(900, 260, QImage.Format.Format_RGBA8888)
        img.fill(Qt.GlobalColor.transparent)
        painter = QPainter(img)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        font = QFont(self.type_font_combo.currentText(), 62)
        font.setItalic(True)
        painter.setFont(font)
        painter.setPen(QColor(self.type_color_combo.currentData()))
        painter.drawText(img.rect(), Qt.AlignmentFlag.AlignCenter, text)
        painter.end()
        return _crop_transparent_image(img, margin=14)

    def _on_accept(self) -> None:
        sig_dir = get_signatures_dir()
        out_path = str(sig_dir / f"podpis_{int(time.time() * 1000)}.png")
        tab_idx = self.tabs.currentIndex()

        if tab_idx == 0:
            img = self.pad.render_to_image()
            if img is None:
                QMessageBox.warning(self, "Brak podpisu", "Narysuj najpierw swój podpis na polu rysowania.")
                return
            img.save(out_path, "PNG")
        elif tab_idx == 1:
            img = self._render_typed_signature()
            if img is None:
                QMessageBox.warning(self, "Brak tekstu", "Wpisz najpierw tekst podpisu.")
                return
            img.save(out_path, "PNG")
        else:
            if not self._imported_file or not os.path.exists(self._imported_file):
                QMessageBox.warning(self, "Brak pliku", "Wybierz najpierw plik graficzny z podpisem.")
                return
            if self.remove_bg_check.isChecked():
                _remove_white_background(self._imported_file, out_path)
            else:
                Image.open(self._imported_file).convert("RGBA").save(out_path, "PNG")

        self.saved_path = out_path
        self.accept()
