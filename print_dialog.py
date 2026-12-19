"""Własne okno drukowania PDF Studio 1.0 z podglądem wydruku na żywo."""

from __future__ import annotations

from typing import List, Optional

from PySide6.QtCore import Qt
from PySide6.QtGui import QImage, QPageLayout, QPainter
from PySide6.QtPrintSupport import QPrinter, QPrinterInfo, QPrintPreviewWidget
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from pdf_engine import PdfDocumentEngine


def parse_page_range(spec: str, total_pages: int) -> List[int]:
    """Parsuje zapis zakresu stron np. '1-3, 5' na listę indeksów 0-based."""
    indices: List[int] = []
    for part in spec.split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part:
            a_str, b_str = part.split("-", 1)
            a, b = int(a_str.strip()), int(b_str.strip())
            step = 1 if a <= b else -1
            for p in range(a, b + step, step):
                if 1 <= p <= total_pages and (p - 1) not in indices:
                    indices.append(p - 1)
        else:
            p = int(part)
            if 1 <= p <= total_pages and (p - 1) not in indices:
                indices.append(p - 1)
    return indices


class PdfPrintDialog(QDialog):
    """Okno drukowania z podglądem na żywo, wyborem drukarki, zakresu stron, koloru i orientacji."""

    def __init__(
        self,
        engine: PdfDocumentEngine,
        current_page: int,
        doc_title: str = "Dokument PDF",
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("PDF Studio 1.0 — Drukowanie")
        self.resize(1020, 700)

        self.engine = engine
        self.current_page = current_page
        self.doc_title = doc_title
        self._is_real_print = False
        self.printed_pages_count = 0

        self.printer = QPrinter(QPrinter.PrinterMode.HighResolution)
        self.printer.setDocName(doc_title)
        default_name = QPrinterInfo.defaultPrinterName()
        if default_name:
            self.printer.setPrinterName(default_name)

        self._build_ui()
        self._apply_settings_and_refresh()

    def _build_ui(self) -> None:
        root = QHBoxLayout(self)
        root.setContentsMargins(12, 12, 12, 12)
        root.setSpacing(12)

        # --- Lewa kolumna: ustawienia wydruku ---
        left = QWidget()
        left.setFixedWidth(310)
        lv = QVBoxLayout(left)
        lv.setContentsMargins(0, 0, 0, 0)

        hdr = QLabel("Ustawienia wydruku")
        hdr.setStyleSheet("font-size: 13pt; font-weight: 600; margin-bottom: 6px;")
        lv.addWidget(hdr)

        form = QFormLayout()
        form.setSpacing(10)

        # Drukarka
        self.printer_combo = QComboBox()
        printers = QPrinterInfo.availablePrinters()
        default_name = QPrinterInfo.defaultPrinterName()
        default_idx = 0
        for i, pinfo in enumerate(printers):
            self.printer_combo.addItem(pinfo.printerName())
            if pinfo.printerName() == default_name:
                default_idx = i
        if printers:
            self.printer_combo.setCurrentIndex(default_idx)
        else:
            self.printer_combo.addItem("(Brak zainstalowanych drukarek)")
        self.printer_combo.currentIndexChanged.connect(self._apply_settings_and_refresh)
        form.addRow("Drukarka:", self.printer_combo)

        # Zakres stron
        self.range_combo = QComboBox()
        self.range_combo.addItem(f"Wszystkie strony (1–{self.engine.page_count})", "all")
        self.range_combo.addItem(f"Bieżąca strona ({self.current_page + 1})", "current")
        self.range_combo.addItem("Własny zakres stron...", "custom")
        self.range_combo.currentIndexChanged.connect(self._on_range_mode_changed)
        form.addRow("Strony:", self.range_combo)

        self.range_edit = QLineEdit(f"1-{self.engine.page_count}")
        self.range_edit.setPlaceholderText("np. 1-3, 5")
        self.range_edit.setEnabled(False)
        self.range_edit.editingFinished.connect(self._apply_settings_and_refresh)
        form.addRow("Zakres:", self.range_edit)

        # Kopie
        self.copies_spin = QSpinBox()
        self.copies_spin.setRange(1, 99)
        self.copies_spin.setValue(1)
        form.addRow("Kopie:", self.copies_spin)

        # Orientacja
        self.orient_combo = QComboBox()
        self.orient_combo.addItem("Pionowa", QPageLayout.Orientation.Portrait)
        self.orient_combo.addItem("Pozioma", QPageLayout.Orientation.Landscape)
        self.orient_combo.currentIndexChanged.connect(self._apply_settings_and_refresh)
        form.addRow("Orientacja:", self.orient_combo)

        # Tryb kolorów
        self.color_combo = QComboBox()
        self.color_combo.addItem("Kolor", QPrinter.ColorMode.Color)
        self.color_combo.addItem("Czarno-biały (skala szarości)", QPrinter.ColorMode.GrayScale)
        self.color_combo.currentIndexChanged.connect(self._apply_settings_and_refresh)
        form.addRow("Kolor:", self.color_combo)

        # Skalowanie
        self.scale_combo = QComboBox()
        self.scale_combo.addItem("Dopasuj do strony", "fit")
        self.scale_combo.addItem("Rzeczywisty rozmiar (100%)", "actual")
        self.scale_combo.currentIndexChanged.connect(self._apply_settings_and_refresh)
        form.addRow("Skalowanie:", self.scale_combo)

        lv.addLayout(form)
        lv.addStretch()

        self.summary_lbl = QLabel("")
        self.summary_lbl.setWordWrap(True)
        self.summary_lbl.setStyleSheet("color: #64748b; font-size: 9pt;")
        lv.addWidget(self.summary_lbl)

        btn_row = QHBoxLayout()
        btn_print = QPushButton("🖨 Drukuj")
        btn_print.setObjectName("primaryBtn")
        btn_print.setMinimumHeight(36)
        btn_print.clicked.connect(self._do_print)
        btn_cancel = QPushButton("Anuluj")
        btn_cancel.setMinimumHeight(36)
        btn_cancel.clicked.connect(self.reject)
        btn_row.addWidget(btn_print, 1)
        btn_row.addWidget(btn_cancel)
        lv.addLayout(btn_row)

        root.addWidget(left)

        # --- Prawa kolumna: podgląd wydruku na żywo ---
        right = QWidget()
        rv = QVBoxLayout(right)
        rv.setContentsMargins(0, 0, 0, 0)
        rv.setSpacing(6)

        preview_bar = QHBoxLayout()
        self.btn_prev = QPushButton("◀ Poprzednia")
        self.btn_prev.clicked.connect(self._prev_preview_page)
        self.preview_page_lbl = QLabel("Strona 1 / 1")
        self.preview_page_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.btn_next = QPushButton("Następna ▶")
        self.btn_next.clicked.connect(self._next_preview_page)

        btn_z_out = QPushButton("−")
        btn_z_out.setFixedWidth(30)
        btn_z_out.clicked.connect(lambda: self.preview.zoomOut())
        btn_z_in = QPushButton("+")
        btn_z_in.setFixedWidth(30)
        btn_z_in.clicked.connect(lambda: self.preview.zoomIn())
        btn_fit = QPushButton("Dopasuj")
        btn_fit.clicked.connect(lambda: self.preview.fitInView())

        preview_bar.addWidget(self.btn_prev)
        preview_bar.addWidget(self.preview_page_lbl)
        preview_bar.addWidget(self.btn_next)
        preview_bar.addStretch()
        preview_bar.addWidget(btn_z_out)
        preview_bar.addWidget(btn_z_in)
        preview_bar.addWidget(btn_fit)
        rv.addLayout(preview_bar)

        self.preview = QPrintPreviewWidget(self.printer, self)
        self.preview.paintRequested.connect(self._paint_pages)
        self.preview.previewChanged.connect(self._update_preview_page_label)
        rv.addWidget(self.preview, 1)

        root.addWidget(right, 1)

    def _on_range_mode_changed(self) -> None:
        mode = self.range_combo.currentData()
        self.range_edit.setEnabled(mode == "custom")
        self._apply_settings_and_refresh()

    def _get_selected_pages(self) -> List[int]:
        mode = self.range_combo.currentData()
        if mode == "current":
            return [self.current_page]
        if mode == "custom":
            try:
                pages = parse_page_range(self.range_edit.text(), self.engine.page_count)
                return pages if pages else [self.current_page]
            except ValueError:
                return [self.current_page]
        return list(range(self.engine.page_count))

    def _apply_settings_and_refresh(self) -> None:
        pname = self.printer_combo.currentText()
        if pname and not pname.startswith("("):
            self.printer.setPrinterName(pname)
        self.printer.setPageOrientation(self.orient_combo.currentData())
        self.printer.setColorMode(self.color_combo.currentData())
        self.printer.setCopyCount(self.copies_spin.value())

        pages = self._get_selected_pages()
        self.summary_lbl.setText(f"Do wydrukowania: {len(pages)} str. • Drukarka: {pname}")
        self.preview.updatePreview()
        self.preview.fitInView()
        self._update_preview_page_label()

    def _update_preview_page_label(self) -> None:
        cur = self.preview.currentPage()
        total = max(1, self.preview.pageCount())
        self.preview_page_lbl.setText(f"Podgląd: strona {cur} / {total}")

    def _prev_preview_page(self) -> None:
        cur = self.preview.currentPage()
        if cur > 1:
            self.preview.setCurrentPage(cur - 1)
            self._update_preview_page_label()

    def _next_preview_page(self) -> None:
        cur = self.preview.currentPage()
        if cur < self.preview.pageCount():
            self.preview.setCurrentPage(cur + 1)
            self._update_preview_page_label()

    def _paint_pages(self, printer: QPrinter) -> None:
        pages = self._get_selected_pages()
        if not pages:
            return

        dpi = 300 if self._is_real_print else 144
        grayscale = self.color_combo.currentData() == QPrinter.ColorMode.GrayScale
        scale_mode = self.scale_combo.currentData()

        painter = QPainter()
        if not painter.begin(printer):
            return

        try:
            page_rect = printer.pageRect(QPrinter.Unit.DevicePixel)
            printer_dpi = max(printer.resolution(), 72)

            for i, page_idx in enumerate(pages):
                if i > 0:
                    printer.newPage()

                img = self.engine.render_page_for_print(page_idx, dpi=dpi)
                if grayscale:
                    img = img.convertToFormat(QImage.Format.Format_Grayscale8)

                if scale_mode == "actual":
                    w_pt, h_pt = self.engine.get_page_size(page_idx)
                    target_w = int(w_pt * printer_dpi / 72.0)
                    target_h = int(h_pt * printer_dpi / 72.0)
                    scaled = img.scaled(
                        target_w,
                        target_h,
                        Qt.AspectRatioMode.KeepAspectRatio,
                        Qt.TransformationMode.SmoothTransformation,
                    )
                else:
                    scaled = img.scaled(
                        int(page_rect.width()),
                        int(page_rect.height()),
                        Qt.AspectRatioMode.KeepAspectRatio,
                        Qt.TransformationMode.SmoothTransformation,
                    )

                x = int((page_rect.width() - scaled.width()) / 2)
                y = int((page_rect.height() - scaled.height()) / 2)
                painter.drawImage(x, y, scaled)
        finally:
            painter.end()

    def _do_print(self) -> None:
        pname = self.printer_combo.currentText()
        if not pname or pname.startswith("("):
            QMessageBox.warning(self, "Brak drukarki", "Nie wykryto żadnej drukarki w systemie.")
            return

        pages = self._get_selected_pages()
        if not pages:
            QMessageBox.warning(self, "Zakres stron", "Podany zakres stron jest pusty.")
            return

        self.printer.setPrinterName(pname)
        self.printer.setPageOrientation(self.orient_combo.currentData())
        self.printer.setColorMode(self.color_combo.currentData())
        self.printer.setCopyCount(self.copies_spin.value())

        self._is_real_print = True
        try:
            self._paint_pages(self.printer)
            self.printed_pages_count = len(pages)
            self.accept()
        except Exception as exc:
            QMessageBox.critical(self, "Błąd drukowania", f"Nie udało się wydrukować dokumentu:\n{exc}")
        finally:
            self._is_real_print = False
