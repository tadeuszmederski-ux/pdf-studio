"""Główne okno aplikacji PDF Studio 1.0 (wiele kart PDF, tryb Edycji, druk, podpisy, marker na skanach, komentarze, tłumacz)."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from PySide6.QtCore import QRectF, QSize, Qt, QTimer, QUrl
from PySide6.QtGui import QAction, QActionGroup, QColor, QDesktopServices, QIcon, QKeySequence, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPlainTextEdit,
    QProgressDialog,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QSplitter,
    QStatusBar,
    QTabBar,
    QTabWidget,
    QToolBar,
    QVBoxLayout,
    QWidget,
)

from app_paths import get_data_dir, is_frozen
from file_assoc import open_windows_default_apps, register_pdf_association
from icons import make_svg_icon
from pdf_canvas import EDIT_COLORS, PdfPageCanvas
from pdf_engine import AnnotationItem, PdfDocumentEngine
from print_dialog import PdfPrintDialog
from signature_dialog import SignatureDialog, list_saved_signatures
from translator import LANGUAGES, TranslateWorker
from updater import (
    GITHUB_RELEASES_URL,
    ReleaseInfo,
    UpdateCheckWorker,
    UpdateDownloadWorker,
    apply_downloaded_update,
)

APP_NAME = "PDF Studio"
APP_VERSION = "1.0.4"
APP_TITLE = f"{APP_NAME} {APP_VERSION}"

LIGHT_QSS = """
QMainWindow, QWidget { background-color: #f8fafc; color: #0f172a; font-family: 'Segoe UI'; font-size: 10pt; }
QMenuBar { background-color: #ffffff; border-bottom: 1px solid #e2e8f0; }
QMenuBar::item:selected { background-color: #e2e8f0; }
QMenu { background-color: #ffffff; color: #0f172a; border: 1px solid #cbd5e1; border-radius: 6px; padding: 4px; }
QMenu::item { padding: 6px 14px; border-radius: 4px; }
QMenu::item:selected { background-color: #eff6ff; color: #1d4ed8; }
QMenu::separator { height: 1px; background: #e2e8f0; margin: 4px 8px; }
QToolBar { background-color: #ffffff; border-bottom: 1px solid #e2e8f0; spacing: 4px; padding: 4px; }
QToolButton { padding: 5px 8px; border-radius: 5px; border: 1px solid transparent; }
QToolButton:hover { background-color: #f1f5f9; border-color: #cbd5e1; }
QToolButton:checked { background-color: #dbeafe; border-color: #3b82f6; color: #1d4ed8; font-weight: 600; }
QScrollArea { background-color: #cbd5e1; border: none; }
QListWidget { background-color: #ffffff; border: 1px solid #e2e8f0; border-radius: 4px; }
QListWidget::item:selected { background-color: #dbeafe; color: #0f172a; }
QPushButton { background-color: #ffffff; border: 1px solid #cbd5e1; border-radius: 5px; padding: 5px 10px; }
QPushButton:hover { background-color: #f1f5f9; }
QPushButton#primaryBtn { background-color: #2563eb; color: #ffffff; border-color: #1d4ed8; font-weight: 600; }
QPushButton#primaryBtn:hover { background-color: #1d4ed8; }
QPushButton#dangerBtn { background-color: #fee2e2; color: #991b1b; border-color: #fca5a5; }
QPushButton#dangerBtn:hover { background-color: #fecaca; }
QLineEdit, QPlainTextEdit, QComboBox, QSpinBox { background-color: #ffffff; border: 1px solid #cbd5e1; border-radius: 4px; padding: 4px 6px; }
QTabWidget::pane { border: 1px solid #e2e8f0; background: #ffffff; }
QTabBar::tab { background: #e2e8f0; padding: 6px 12px; border: 1px solid #cbd5e1; border-bottom: none; border-top-left-radius: 5px; border-top-right-radius: 5px; margin-right: 2px; }
QTabBar::tab:selected { background: #ffffff; font-weight: 600; }
QStatusBar { background: #ffffff; border-top: 1px solid #e2e8f0; }
QWidget#editBanner { background-color: #eff6ff; border-bottom: 1px solid #bfdbfe; }
QToolTip { background-color: #0f172a; color: #f8fafc; border: 1px solid #334155; border-radius: 5px; padding: 5px 8px; font-size: 9.5pt; }
"""

DARK_QSS = """
QMainWindow, QWidget { background-color: #0f172a; color: #e2e8f0; font-family: 'Segoe UI'; font-size: 10pt; }
QMenuBar { background-color: #1e293b; border-bottom: 1px solid #334155; }
QMenuBar::item:selected { background-color: #334155; }
QMenu { background-color: #1e293b; color: #e2e8f0; border: 1px solid #334155; border-radius: 6px; padding: 4px; }
QMenu::item { padding: 6px 14px; border-radius: 4px; }
QMenu::item:selected { background-color: #334155; color: #ffffff; }
QMenu::separator { height: 1px; background: #334155; margin: 4px 8px; }
QToolBar { background-color: #1e293b; border-bottom: 1px solid #334155; spacing: 4px; padding: 4px; }
QToolButton { padding: 5px 8px; border-radius: 5px; border: 1px solid transparent; color: #e2e8f0; }
QToolButton:hover { background-color: #334155; }
QToolButton:checked { background-color: #1d4ed8; border-color: #60a5fa; color: #ffffff; font-weight: 600; }
QScrollArea { background-color: #020617; border: none; }
QListWidget { background-color: #1e293b; border: 1px solid #334155; border-radius: 4px; color: #e2e8f0; }
QListWidget::item:selected { background-color: #1d4ed8; color: #ffffff; }
QPushButton { background-color: #1e293b; border: 1px solid #475569; border-radius: 5px; padding: 5px 10px; color: #e2e8f0; }
QPushButton:hover { background-color: #334155; }
QPushButton#primaryBtn { background-color: #2563eb; color: #ffffff; border-color: #3b82f6; font-weight: 600; }
QPushButton#primaryBtn:hover { background-color: #1d4ed8; }
QPushButton#dangerBtn { background-color: #7f1d1d; color: #fecaca; border-color: #b91c1c; }
QLineEdit, QPlainTextEdit, QComboBox, QSpinBox { background-color: #1e293b; border: 1px solid #475569; border-radius: 4px; padding: 4px 6px; color: #e2e8f0; }
QTabWidget::pane { border: 1px solid #334155; background: #1e293b; }
QTabBar::tab { background: #0f172a; padding: 6px 12px; border: 1px solid #334155; border-bottom: none; color: #cbd5e1; margin-right: 2px; }
QTabBar::tab:selected { background: #1e293b; color: #ffffff; font-weight: 600; }
QStatusBar { background: #1e293b; border-top: 1px solid #334155; }
QWidget#editBanner { background-color: #1e3a5f; border-bottom: 1px solid #2563eb; }
QToolTip { background-color: #f8fafc; color: #0f172a; border: 1px solid #cbd5e1; border-radius: 5px; padding: 5px 8px; font-size: 9.5pt; }
"""

MARKER_COLORS = [
    ("Żółty", (1.0, 0.92, 0.23), QColor(255, 235, 59, 120)),
    ("Zielony", (0.53, 0.94, 0.67), QColor(134, 239, 172, 120)),
    ("Niebieski", (0.49, 0.83, 0.99), QColor(125, 211, 252, 120)),
    ("Różowy", (0.98, 0.66, 0.83), QColor(249, 168, 212, 120)),
    ("Pomarańczowy", (0.99, 0.73, 0.45), QColor(253, 186, 116, 120)),
]


@dataclass
class DocumentSession:
    """Stan jednej otwartej karty dokumentu PDF."""

    engine: PdfDocumentEngine = field(default_factory=PdfDocumentEngine)
    current_page: int = 0
    zoom: float = 1.25
    search_results: Dict[int, List[QRectF]] = field(default_factory=dict)
    search_pages: List[int] = field(default_factory=list)
    search_pos: int = -1


class TextInsertDialog(QDialog):
    """Dialog wpisywania lub edycji tekstu na stronie PDF."""

    def __init__(
        self,
        parent: Optional[QWidget] = None,
        title: str = "Dodaj tekst na stronie",
        initial_text: str = "",
        initial_size: float = 12.0,
        initial_color: Optional[Tuple[float, float, float]] = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle(title)
        self.resize(440, 230)
        layout = QVBoxLayout(self)

        row = QHBoxLayout()
        row.addWidget(QLabel("Rozmiar czcionki:"))
        self.size_spin = QSpinBox()
        self.size_spin.setRange(6, 72)
        self.size_spin.setValue(max(6, min(72, int(round(initial_size)))))
        row.addWidget(self.size_spin)

        row.addWidget(QLabel("Kolor:"))
        self.color_combo = QComboBox()
        self.color_combo.addItem("Czarny", (0.05, 0.05, 0.05))
        self.color_combo.addItem("Granatowy", (0.05, 0.17, 0.42))
        self.color_combo.addItem("Czerwony", (0.75, 0.1, 0.1))
        self.color_combo.addItem("Zielony", (0.08, 0.45, 0.18))
        if initial_color is not None:
            self.color_combo.insertItem(0, "Oryginalny kolor", initial_color)
            self.color_combo.setCurrentIndex(0)
        row.addWidget(self.color_combo)
        row.addStretch()
        layout.addLayout(row)

        self.text_edit = QPlainTextEdit()
        self.text_edit.setPlaceholderText("Wpisz treść (obsługuje polskie znaki: ą, ć, ę, ł, ń, ó, ś, ź, ż)...")
        if initial_text:
            self.text_edit.setPlainText(initial_text)
        layout.addWidget(self.text_edit)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def get_values(self) -> Tuple[str, float, Tuple[float, float, float]]:
        return (
            self.text_edit.toPlainText(),
            float(self.size_spin.value()),
            self.color_combo.currentData(),
        )


class MainWindow(QMainWindow):
    def __init__(self, initial_files: Optional[List[str]] = None) -> None:
        super().__init__()
        self.setWindowTitle(APP_TITLE)
        self.resize(1380, 880)
        self.setAcceptDrops(True)

        self.sessions: List[DocumentSession] = []
        self.active_tab_idx: int = -1
        self.dark_mode: bool = False
        self.active_signature_path: Optional[str] = None
        self.marker_color_rgb: Tuple[float, float, float] = MARKER_COLORS[0][1]
        self.current_tool: str = "select"
        self.page_canvases: List[PdfPageCanvas] = []
        self._scrolling_programmatically: bool = False
        self._translate_worker: Optional[TranslateWorker] = None
        self._update_check_worker: Optional[UpdateCheckWorker] = None
        self._update_download_worker: Optional[UpdateDownloadWorker] = None
        self._annotations_cache: List[AnnotationItem] = []
        self._recent_file_path: Path = get_data_dir() / "recent_files.json"
        self.recent_files: List[str] = self._load_recent_files()

        self._build_ui()
        self._build_menus()
        self._build_toolbar()
        self._rebuild_recent_menu()
        self._apply_theme()
        self._refresh_signatures_panel()
        self._update_controls_state()

        for path in initial_files or []:
            if path and os.path.exists(path):
                self.open_pdf(path)

        QTimer.singleShot(2500, lambda: self._check_for_updates(silent=True))

    @property
    def session(self) -> Optional[DocumentSession]:
        if 0 <= self.active_tab_idx < len(self.sessions):
            return self.sessions[self.active_tab_idx]
        return None

    @property
    def engine(self) -> Optional[PdfDocumentEngine]:
        return self.session.engine if self.session is not None else None

    @property
    def canvas(self) -> PdfPageCanvas:
        if self.session and 0 <= self.session.current_page < len(self.page_canvases):
            return self.page_canvases[self.session.current_page]
        if self.page_canvases:
            return self.page_canvases[0]
        return self._empty_canvas

    # --- Budowanie interfejsu ---

    def _build_ui(self) -> None:
        central = QWidget()
        self.setCentralWidget(central)
        main_layout = QVBoxLayout(central)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        # Pasek kart otwartych plików PDF
        tab_bar_row = QHBoxLayout()
        tab_bar_row.setContentsMargins(6, 4, 6, 0)
        self.doc_tabs = QTabBar()
        self.doc_tabs.setTabsClosable(True)
        self.doc_tabs.setMovable(False)
        self.doc_tabs.setExpanding(False)
        self.doc_tabs.currentChanged.connect(self._on_doc_tab_changed)
        self.doc_tabs.tabCloseRequested.connect(self._close_doc_tab)
        tab_bar_row.addWidget(self.doc_tabs, 1)

        btn_new_tab = QPushButton("+ Otwórz PDF")
        btn_new_tab.setFixedHeight(28)
        btn_new_tab.clicked.connect(self._open_dialog)
        tab_bar_row.addWidget(btn_new_tab)
        main_layout.addLayout(tab_bar_row)

        # Pasek kontekstowy trybu Edycji (widoczny, gdy aktywny jest tryb Edytuj)
        self.edit_banner = QWidget()
        self.edit_banner.setObjectName("editBanner")
        eb_layout = QHBoxLayout(self.edit_banner)
        eb_layout.setContentsMargins(10, 4, 10, 4)
        self.edit_info_lbl = QLabel(
            "Tryb Edycji: kliknij podpis, marker, komentarz lub tekst, aby go przesunąć, zmienić rozmiar (narożnik), kolor lub usunąć (Delete)."
        )
        eb_layout.addWidget(self.edit_info_lbl, 1)

        self.edit_color_combo = QComboBox()
        for cname, rgb in EDIT_COLORS:
            pix = QPixmap(12, 12)
            pix.fill(QColor(int(rgb[0] * 255), int(rgb[1] * 255), int(rgb[2] * 255)))
            self.edit_color_combo.addItem(QIcon(pix), cname, rgb)
        self.btn_edit_apply_color = QPushButton("Zmień kolor")
        self.btn_edit_apply_color.clicked.connect(self._edit_bar_apply_color)
        self.btn_edit_text = QPushButton("Edytuj treść")
        self.btn_edit_text.clicked.connect(self._edit_bar_edit_text)
        self.btn_edit_delete = QPushButton("Usuń obiekt")
        self.btn_edit_delete.setObjectName("dangerBtn")
        self.btn_edit_delete.clicked.connect(self._edit_bar_delete)

        eb_layout.addWidget(self.edit_color_combo)
        eb_layout.addWidget(self.btn_edit_apply_color)
        eb_layout.addWidget(self.btn_edit_text)
        eb_layout.addWidget(self.btn_edit_delete)
        self.edit_banner.setVisible(False)
        main_layout.addWidget(self.edit_banner)

        # Pasek szybkich akcji po zaznaczeniu fragmentu tekstu (Tłumacz / Kopiuj / Marker / Komentarz)
        self.selection_banner = QWidget()
        self.selection_banner.setObjectName("editBanner")
        sel_layout = QHBoxLayout(self.selection_banner)
        sel_layout.setContentsMargins(10, 4, 10, 4)
        self.sel_info_lbl = QLabel("Zaznaczono tekst:")
        sel_layout.addWidget(self.sel_info_lbl, 1)

        btn_sel_tr = QPushButton("🌐 Przetłumacz zaznaczenie")
        btn_sel_tr.setObjectName("primaryBtn")
        btn_sel_tr.clicked.connect(lambda: self._translate_given_text(self.canvas.get_selected_text()))
        btn_sel_copy = QPushButton("📋 Kopiuj")
        btn_sel_copy.clicked.connect(lambda: self._copy_to_clipboard(self.canvas.get_selected_text()))
        btn_sel_hl = QPushButton("🖍 Zakreśl markerem")
        btn_sel_hl.clicked.connect(self._highlight_current_selection)
        btn_sel_cm = QPushButton("💬 Komentarz")
        btn_sel_cm.clicked.connect(self._comment_current_selection)
        btn_sel_clear = QPushButton("✕")
        btn_sel_clear.setFixedWidth(28)
        btn_sel_clear.clicked.connect(lambda: self.canvas.clear_selection())

        sel_layout.addWidget(btn_sel_tr)
        sel_layout.addWidget(btn_sel_copy)
        sel_layout.addWidget(btn_sel_hl)
        sel_layout.addWidget(btn_sel_cm)
        sel_layout.addWidget(btn_sel_clear)
        self.selection_banner.setVisible(False)
        main_layout.addWidget(self.selection_banner)

        # Pasek wyszukiwania (Ctrl+F)
        self.search_bar = QWidget()
        sb_layout = QHBoxLayout(self.search_bar)
        sb_layout.setContentsMargins(10, 5, 10, 5)
        sb_layout.addWidget(QLabel("🔍 Znajdź:"))
        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Wpisz szukany tekst i naciśnij Enter...")
        self.search_input.returnPressed.connect(self._do_search)
        sb_layout.addWidget(self.search_input, 1)
        btn_find_prev = QPushButton("Poprzedni")
        btn_find_prev.clicked.connect(lambda: self._step_search(-1))
        btn_find_next = QPushButton("Następny")
        btn_find_next.clicked.connect(lambda: self._step_search(1))
        self.search_status_lbl = QLabel("")
        btn_close_search = QPushButton("✕")
        btn_close_search.setFixedWidth(30)
        btn_close_search.clicked.connect(self._close_search)
        sb_layout.addWidget(btn_find_prev)
        sb_layout.addWidget(btn_find_next)
        sb_layout.addWidget(self.search_status_lbl)
        sb_layout.addWidget(btn_close_search)
        self.search_bar.setVisible(False)
        main_layout.addWidget(self.search_bar)

        # Główny splitter: Miniatury | Strona PDF | Panel prawy
        splitter = QSplitter(Qt.Orientation.Horizontal)
        main_layout.addWidget(splitter, 1)

        # 1. Lewy panel: Miniatury stron
        left_panel = QWidget()
        left_layout = QVBoxLayout(left_panel)
        left_layout.setContentsMargins(6, 6, 4, 6)
        left_hdr = QLabel("Strony")
        left_hdr.setStyleSheet("font-weight: 600; padding: 2px;")
        left_layout.addWidget(left_hdr)

        self.thumb_list = QListWidget()
        self.thumb_list.setIconSize(QSize(115, 155))
        self.thumb_list.setSpacing(6)
        self.thumb_list.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.thumb_list.customContextMenuRequested.connect(self._show_thumb_menu)
        self.thumb_list.currentRowChanged.connect(self._on_thumb_selected)
        left_layout.addWidget(self.thumb_list)
        left_panel.setMinimumWidth(155)
        left_panel.setMaximumWidth(240)
        splitter.addWidget(left_panel)

        # 2. Środek: Widok strony + dolny pasek nawigacji
        center_panel = QWidget()
        center_layout = QVBoxLayout(center_panel)
        center_layout.setContentsMargins(0, 0, 0, 0)
        center_layout.setSpacing(0)

        self.scroll_area = QScrollArea()
        self.scroll_area.setAlignment(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop)
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.verticalScrollBar().valueChanged.connect(self._on_scroll_changed)

        self.pages_container = QWidget()
        self.pages_container.setStyleSheet("background: transparent;")
        self.pages_layout = QVBoxLayout(self.pages_container)
        self.pages_layout.setContentsMargins(16, 16, 16, 24)
        self.pages_layout.setSpacing(16)
        self.pages_layout.setAlignment(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop)

        self._empty_canvas = PdfPageCanvas()
        self.pages_layout.addWidget(self._empty_canvas, 0, Qt.AlignmentFlag.AlignHCenter)

        self.scroll_area.setWidget(self.pages_container)
        center_layout.addWidget(self.scroll_area, 1)

        # Dolny pasek stron i zoomu
        nav_bar = QWidget()
        nav_layout = QHBoxLayout(nav_bar)
        nav_layout.setContentsMargins(10, 5, 10, 5)

        self.btn_prev_page = QPushButton("◀ Poprzednia")
        self.btn_prev_page.clicked.connect(lambda: self.go_to_page((self.session.current_page if self.session else 0) - 1))
        self.page_spin = QSpinBox()
        self.page_spin.setMinimum(1)
        self.page_spin.setMaximum(1)
        self.page_spin.valueChanged.connect(lambda v: self.go_to_page(v - 1))
        self.page_total_lbl = QLabel("/ 0")
        self.btn_next_page = QPushButton("Następna ▶")
        self.btn_next_page.clicked.connect(lambda: self.go_to_page((self.session.current_page if self.session else 0) + 1))

        nav_layout.addWidget(self.btn_prev_page)
        nav_layout.addWidget(QLabel("Strona:"))
        nav_layout.addWidget(self.page_spin)
        nav_layout.addWidget(self.page_total_lbl)
        nav_layout.addWidget(self.btn_next_page)
        nav_layout.addStretch()

        btn_zoom_out = QPushButton("−")
        btn_zoom_out.setFixedWidth(32)
        btn_zoom_out.clicked.connect(lambda: self._adjust_zoom(-0.15))
        self.zoom_lbl = QLabel("125%")
        self.zoom_lbl.setMinimumWidth(48)
        self.zoom_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        btn_zoom_in = QPushButton("+")
        btn_zoom_in.setFixedWidth(32)
        btn_zoom_in.clicked.connect(lambda: self._adjust_zoom(0.15))
        btn_fit_w = QPushButton("Dopasuj szerokość")
        btn_fit_w.clicked.connect(self._fit_width)

        nav_layout.addWidget(btn_zoom_out)
        nav_layout.addWidget(self.zoom_lbl)
        nav_layout.addWidget(btn_zoom_in)
        nav_layout.addWidget(btn_fit_w)
        center_layout.addWidget(nav_bar)
        splitter.addWidget(center_panel)

        # 3. Prawy panel: Zakładki (Obiekty/Komentarze | Tłumacz | Podpisy)
        self.right_tabs = QTabWidget()
        self.right_tabs.setMinimumWidth(275)
        self.right_tabs.setMaximumWidth(430)
        self._build_comments_tab()
        self._build_translator_tab()
        self._build_signatures_tab()
        splitter.addWidget(self.right_tabs)

        splitter.setSizes([175, 875, 325])

        self.status_bar = QStatusBar()
        self.setStatusBar(self.status_bar)
        self.status_bar.showMessage(f"{APP_TITLE} — Gotowy. Otwórz jeden lub kilka plików PDF (Ctrl+O).")

    def _build_comments_tab(self) -> None:
        tab = QWidget()
        v = QVBoxLayout(tab)
        v.setContentsMargins(8, 8, 8, 8)

        info = QLabel("Kliknij opis (np. 'Zakreślenie') na liście, aby edytować go od razu w tym miejscu (Enter zapisuje):")
        info.setWordWrap(True)
        v.addWidget(info)

        self.annot_list = QListWidget()
        self.annot_list.setSpacing(4)
        self.annot_list.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.annot_list.customContextMenuRequested.connect(self._show_annot_list_menu)
        self.annot_list.itemClicked.connect(self._on_annot_list_clicked)
        v.addWidget(self.annot_list, 1)

        row = QHBoxLayout()
        btn_color = QPushButton("Zmień kolor")
        btn_color.setToolTip("Zmień kolor zaznaczonego obiektu (np. tekstu, markera, zakreślenia)")
        btn_color.clicked.connect(self._recolor_selected_annotation)
        btn_del = QPushButton("Usuń")
        btn_del.clicked.connect(self._delete_selected_annotation)
        row.addWidget(btn_color)
        row.addWidget(btn_del)
        v.addLayout(row)

        self.right_tabs.addTab(tab, "Komentarze i obiekty")

    def _build_translator_tab(self) -> None:
        tab = QWidget()
        v = QVBoxLayout(tab)
        v.setContentsMargins(8, 8, 8, 8)

        lang_row = QHBoxLayout()
        lang_row.addWidget(QLabel("Język docelowy:"))
        self.lang_combo = QComboBox()
        for name, code in LANGUAGES:
            self.lang_combo.addItem(name, code)
        lang_row.addWidget(self.lang_combo, 1)
        v.addLayout(lang_row)

        v.addWidget(QLabel("Tekst źródłowy (zaznaczony lub wklejony):"))
        self.tr_source = QPlainTextEdit()
        self.tr_source.setPlaceholderText("Zaznacz tekst na stronie PDF lub wpisz własny...")
        self.tr_source.setMaximumHeight(160)
        v.addWidget(self.tr_source)

        btn_row = QHBoxLayout()
        self.btn_tr_sel = QPushButton("Przetłumacz tekst")
        self.btn_tr_sel.setObjectName("primaryBtn")
        self.btn_tr_sel.clicked.connect(self._translate_source_box)
        self.btn_tr_page = QPushButton("Cała strona")
        self.btn_tr_page.clicked.connect(self._translate_current_page)
        btn_row.addWidget(self.btn_tr_sel)
        btn_row.addWidget(self.btn_tr_page)
        v.addLayout(btn_row)

        v.addWidget(QLabel("Tłumaczenie:"))
        self.tr_output = QPlainTextEdit()
        self.tr_output.setReadOnly(True)
        self.tr_output.setPlaceholderText("Tutaj pojawi się wynik tłumaczenia...")
        v.addWidget(self.tr_output, 1)

        out_row = QHBoxLayout()
        btn_copy_tr = QPushButton("Kopiuj")
        btn_copy_tr.clicked.connect(lambda: self._copy_to_clipboard(self.tr_output.toPlainText()))
        btn_as_comment = QPushButton("Wstaw jako komentarz")
        btn_as_comment.clicked.connect(self._insert_translation_as_comment)
        out_row.addWidget(btn_copy_tr)
        out_row.addWidget(btn_as_comment)
        v.addLayout(out_row)

        self.right_tabs.addTab(tab, "Tłumacz")

    def _build_signatures_tab(self) -> None:
        tab = QWidget()
        v = QVBoxLayout(tab)
        v.setContentsMargins(8, 8, 8, 8)

        btn_new = QPushButton("+ Utwórz nowy podpis")
        btn_new.setObjectName("primaryBtn")
        btn_new.clicked.connect(self._open_signature_dialog)
        v.addWidget(btn_new)

        hint = QLabel("Kliknij zapisany podpis, a potem wstaw go na stronie. W trybie 'Edytuj' możesz go przesuwać i skalować:")
        hint.setWordWrap(True)
        v.addWidget(hint)

        self.sig_list = QListWidget()
        self.sig_list.setIconSize(QSize(210, 75))
        self.sig_list.setSpacing(6)
        self.sig_list.itemClicked.connect(self._on_signature_item_clicked)
        v.addWidget(self.sig_list, 1)

        btn_del_sig = QPushButton("Usuń zaznaczony podpis")
        btn_del_sig.clicked.connect(self._delete_selected_signature)
        v.addWidget(btn_del_sig)

        self.right_tabs.addTab(tab, "Podpisy")

    def _build_menus(self) -> None:
        mb = self.menuBar()

        # Plik
        m_file = mb.addMenu("Plik")
        self.act_open = m_file.addAction("Otwórz PDF (jedną lub wiele kart)...", self._open_dialog, QKeySequence.StandardKey.Open)
        self.recent_menu = m_file.addMenu("Ostatnio otwierane")
        self.act_save = m_file.addAction("Zapisz", self._save_pdf, QKeySequence.StandardKey.Save)
        self.act_save_as = m_file.addAction("Zapisz jako...", self._save_pdf_as, QKeySequence("Ctrl+Shift+S"))
        self.act_close_tab = m_file.addAction("Zamknij bieżącą kartę", self._close_current_tab, QKeySequence("Ctrl+W"))
        m_file.addSeparator()
        self.act_merge = m_file.addAction("Połącz z innym PDF...", self._merge_pdf)
        self.act_extract = m_file.addAction("Wyodrębnij wybrane strony...", self._extract_pages)
        m_file.addSeparator()
        self.act_print = m_file.addAction("Drukuj...", self._print_pdf, QKeySequence.StandardKey.Print)
        m_file.addSeparator()
        m_file.addAction("Ustaw jako domyślny program PDF", self._set_default_pdf_app)
        m_file.addSeparator()
        m_file.addAction("Zakończ", self.close, QKeySequence("Alt+F4"))

        # Edycja
        m_edit = mb.addMenu("Edycja")
        self.act_undo = m_edit.addAction("Cofnij", self._undo, QKeySequence.StandardKey.Undo)
        self.act_redo = m_edit.addAction("Ponów", self._redo, QKeySequence.StandardKey.Redo)
        m_edit.addSeparator()
        self.act_copy = m_edit.addAction("Kopiuj zaznaczony tekst", self._copy_active_selection, QKeySequence.StandardKey.Copy)
        m_edit.addSeparator()
        self.act_find = m_edit.addAction("🔍 Znajdź tekst...", self._open_search, QKeySequence.StandardKey.Find)

        # Strona
        m_page = mb.addMenu("Strona")
        self.act_rot_l = m_page.addAction("Obróć w lewo (90°)", lambda: self._rotate_current(-90))
        self.act_rot_r = m_page.addAction("Obróć w prawo (90°)", lambda: self._rotate_current(90))
        self.act_del_page = m_page.addAction("Usuń bieżącą stronę", self._delete_current_page)

        # Widok
        m_view = mb.addMenu("Widok")
        m_view.addAction("Powiększ", lambda: self._adjust_zoom(0.15), QKeySequence("Ctrl++"))
        m_view.addAction("Pomniejsz", lambda: self._adjust_zoom(-0.15), QKeySequence("Ctrl+-"))
        m_view.addAction("Dopasuj szerokość", self._fit_width, QKeySequence("Ctrl+0"))
        m_view.addSeparator()
        self.act_dark = m_view.addAction("Tryb ciemny", self._toggle_dark_mode)
        self.act_dark.setCheckable(True)

        # Pomoc
        m_help = mb.addMenu("Pomoc")
        m_help.addAction("Sprawdź aktualizacje...", lambda: self._check_for_updates(silent=False))
        m_help.addSeparator()
        m_help.addAction(f"O programie {APP_TITLE}", self._show_about)

    def _build_toolbar(self) -> None:
        tb = QToolBar("Narzędzia")
        tb.setMovable(False)
        tb.setIconSize(QSize(22, 22))
        tb.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
        self.addToolBar(tb)

        self._toolbar_icon_map: List[Tuple[QAction, str]] = []

        def add_icon_action(icon_key: str, tooltip: str, callback, checkable: bool = False) -> QAction:
            act = QAction(self)
            act.setToolTip(tooltip)
            act.setStatusTip(tooltip)
            act.setCheckable(checkable)
            if callback is not None:
                act.triggered.connect(callback)
            tb.addAction(act)
            self._toolbar_icon_map.append((act, icon_key))
            return act

        # Plik i druk
        add_icon_action("open", "Otwórz plik PDF (Ctrl+O)", self._open_dialog)
        self.tb_recent = add_icon_action("recent", "Ostatnio otwierane pliki PDF", self._show_recent_popup)
        self.tb_save = add_icon_action("save", "Zapisz zmiany (Ctrl+S)", self._save_pdf)
        self.tb_print = add_icon_action("print", "Drukuj z podglądem (Ctrl+P)", self._print_pdf)
        tb.addSeparator()

        # Historia i obrót strony
        self.tb_undo = add_icon_action("undo", "Cofnij ostatnią zmianę (Ctrl+Z)", self._undo)
        self.tb_redo = add_icon_action("redo", "Ponów cofniętą zmianę (Ctrl+Y)", self._redo)
        tb.addSeparator()
        self.tb_rot_l = add_icon_action("rotate_left", "Obróć bieżącą stronę o 90° w lewo", lambda: self._rotate_current(-90))
        self.tb_rot_r = add_icon_action("rotate_right", "Obróć bieżącą stronę o 90° w prawo", lambda: self._rotate_current(90))
        tb.addSeparator()

        # Narzędzia pracy ze stroną
        self.tool_group = QActionGroup(self)
        self.tool_group.setExclusive(True)
        self.tool_actions: Dict[str, QAction] = {}

        tools = [
            ("select", "select", "Zaznacz tekst (kopiowanie, tłumaczenie, marker)"),
            ("edit", "edit", "Edytuj obiekty (przesuń, zmień rozmiar, kolor lub usuń podpis/marker/komentarz)"),
            ("edit_text", "edit_pdf_text", "Zmień istniejący tekst w PDF (kliknij w linijkę tekstu jak w Wordzie)"),
            ("highlight", "highlight", "Marker — zakreślacz tekstu (działa także na skanach)"),
            ("ink", "ink", "Zakreślacz odręczny — rysowanie markerem po stronie"),
            ("comment", "comment", "Dodaj komentarz (notatkę) na stronie"),
            ("text", "text", "Dodaj nowe pole tekstowe z polskimi znakami"),
            ("whiteout", "whiteout", "Korektor (whiteout) — zakryj fragment na biało"),
            ("redact", "redact", "Anonimizacja — TRWALE usuń zaznaczony obszar (czarny prostokąt)"),
            ("signature", "signature", "Wstaw podpis (rysowany, tekstowy lub z obrazu)"),
        ]
        for key, icon_key, tip in tools:
            act = add_icon_action(
                icon_key,
                tip,
                lambda checked, k=key: self._select_tool(k),
                checkable=True,
            )
            self.tool_group.addAction(act)
            self.tool_actions[key] = act

        self.tool_actions["select"].setChecked(True)

        tb.addSeparator()
        self.marker_color_combo = QComboBox()
        self.marker_color_combo.setToolTip("Wybierz kolor markera i zakreślacza odręcznego")
        for name, rgb, qcol in MARKER_COLORS:
            pix = QPixmap(14, 14)
            pix.fill(QColor(qcol.red(), qcol.green(), qcol.blue()))
            self.marker_color_combo.addItem(QIcon(pix), name, (rgb, qcol))
        self.marker_color_combo.currentIndexChanged.connect(self._on_marker_color_changed)
        tb.addWidget(self.marker_color_combo)

        tb.addSeparator()
        self.tb_search = add_icon_action("search", "Szukaj w tekście dokumentu (Ctrl+F)", self._open_search)
        add_icon_action("translate", "Otwórz panel Tłumacza (tłumaczenie fragmentu lub całej strony)", lambda: self.right_tabs.setCurrentIndex(1))

        self._refresh_toolbar_icons()

    def _refresh_toolbar_icons(self) -> None:
        color = "#e2e8f0" if self.dark_mode else "#1e293b"
        for act, icon_key in self._toolbar_icon_map:
            act.setIcon(make_svg_icon(icon_key, color=color, size=22))

    def _apply_theme(self) -> None:
        self.setStyleSheet(DARK_QSS if self.dark_mode else LIGHT_QSS)
        if hasattr(self, "_toolbar_icon_map"):
            self._refresh_toolbar_icons()

    def _toggle_dark_mode(self) -> None:
        self.dark_mode = self.act_dark.isChecked()
        self._apply_theme()

    def _show_about(self) -> None:
        QMessageBox.information(
            self,
            f"O programie {APP_TITLE}",
            f"{APP_TITLE}\n\n"
            "Natywny czytnik i edytor PDF dla Windows (PySide6 + PyMuPDF).\n"
            "Obsługuje wiele kart PDF, podpisy, markery (także na skanach),\n"
            "komentarze, tryb edycji obiektów, drukowanie i tłumaczenie.",
        )

    def _set_default_pdf_app(self) -> None:
        ok, msg = register_pdf_association()
        if ok:
            open_windows_default_apps()
            QMessageBox.information(
                self,
                "Domyślny program PDF",
                f"{msg}\n\n"
                "Otwarto systemowe ustawienia aplikacji domyślnych Windows.\n"
                "Wyszukaj '.pdf' lub 'PDF Studio 1.0' i zatwierdź jako domyślny program.",
            )
        else:
            QMessageBox.warning(self, "Domyślny program PDF", msg)

    # --- Zarządzanie kartami (wiele plików PDF) ---

    def dragEnterEvent(self, event) -> None:
        if event.mimeData().hasUrls():
            for url in event.mimeData().urls():
                if url.toLocalFile().lower().endswith(".pdf"):
                    event.acceptProposedAction()
                    return

    def dropEvent(self, event) -> None:
        for url in event.mimeData().urls():
            path = url.toLocalFile()
            if path.lower().endswith(".pdf"):
                self.open_pdf(path)

    def _open_dialog(self) -> None:
        paths, _ = QFileDialog.getOpenFileNames(
            self, "Otwórz pliki PDF", "", "Dokumenty PDF (*.pdf)"
        )
        for path in paths:
            self.open_pdf(path)

    def open_pdf(self, path: str) -> None:
        norm = os.path.normcase(os.path.abspath(path))
        # Jeśli plik jest już otwarty w innej karcie — przełącz się na nią
        for idx, sess in enumerate(self.sessions):
            if sess.engine.file_path and os.path.normcase(os.path.abspath(sess.engine.file_path)) == norm:
                self.doc_tabs.setCurrentIndex(idx)
                return

        sess = DocumentSession()
        try:
            sess.engine.open(path)
        except Exception as exc:
            QMessageBox.critical(self, "Błąd otwierania", f"Nie udało się otworzyć pliku:\n{exc}")
            return

        self.sessions.append(sess)
        tab_label = os.path.basename(path)
        self.doc_tabs.blockSignals(True)
        new_idx = self.doc_tabs.addTab(tab_label)
        self.doc_tabs.setTabToolTip(new_idx, path)
        self.doc_tabs.setCurrentIndex(new_idx)
        self.doc_tabs.blockSignals(False)

        self.active_tab_idx = new_idx
        self._add_to_recent_files(path)
        self._load_active_session_into_ui()
        self.status_bar.showMessage(f"Otwarto: {path} ({sess.engine.page_count} str.)")

    # --- Historia otwieranych plików ---

    def _load_recent_files(self) -> List[str]:
        try:
            if self._recent_file_path.exists():
                data = json.loads(self._recent_file_path.read_text(encoding="utf-8"))
                if isinstance(data, list):
                    return [str(p) for p in data if isinstance(p, str)][:15]
        except Exception:
            pass
        return []

    def _save_recent_files(self) -> None:
        try:
            self._recent_file_path.write_text(
                json.dumps(self.recent_files[:15], ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
        except Exception:
            pass

    def _add_to_recent_files(self, path: str) -> None:
        abs_p = os.path.abspath(path)
        norm = os.path.normcase(abs_p)
        self.recent_files = [p for p in self.recent_files if os.path.normcase(os.path.abspath(p)) != norm]
        self.recent_files.insert(0, abs_p)
        self.recent_files = self.recent_files[:15]
        self._save_recent_files()
        self._rebuild_recent_menu()

    def _clear_recent_files(self) -> None:
        self.recent_files.clear()
        self._save_recent_files()
        self._rebuild_recent_menu()
        self.status_bar.showMessage("Wyczyszczono historię otwieranych plików.", 2500)

    def _rebuild_recent_menu(self) -> None:
        self.recent_menu.clear()
        if not self.recent_files:
            empty = self.recent_menu.addAction("(Brak ostatnich plików)")
            empty.setEnabled(False)
            return
        for idx, path in enumerate(self.recent_files, start=1):
            label = f"{idx}. {os.path.basename(path)}"
            act = self.recent_menu.addAction(label)
            act.setToolTip(path)
            act.setStatusTip(path)
            act.triggered.connect(lambda checked=False, p=path: self._open_recent_file(p))
        self.recent_menu.addSeparator()
        self.recent_menu.addAction("Wyczyść historię", self._clear_recent_files)

    def _open_recent_file(self, path: str) -> None:
        if not os.path.exists(path):
            QMessageBox.warning(self, "Plik nie istnieje", f"Nie znaleziono pliku:\n{path}")
            self.recent_files = [p for p in self.recent_files if p != path]
            self._save_recent_files()
            self._rebuild_recent_menu()
            return
        self.open_pdf(path)

    def _show_recent_popup(self) -> None:
        tb = self.findChild(QToolBar)
        if tb is not None:
            btn = tb.widgetForAction(self.tb_recent)
            if btn is not None:
                self.recent_menu.exec(btn.mapToGlobal(btn.rect().bottomLeft()))
                return
        self.recent_menu.exec(self.cursor().pos())

    def _on_doc_tab_changed(self, index: int) -> None:
        if index < 0 or index >= len(self.sessions):
            self.active_tab_idx = -1
            self._load_active_session_into_ui()
            return
        self.active_tab_idx = index
        self._load_active_session_into_ui()

    def _close_current_tab(self) -> None:
        if self.active_tab_idx >= 0:
            self._close_doc_tab(self.active_tab_idx)

    def _close_doc_tab(self, index: int) -> None:
        if not (0 <= index < len(self.sessions)):
            return
        sess = self.sessions[index]
        if not self._confirm_discard_session(sess):
            return
        sess.engine.close()
        self.sessions.pop(index)
        self.doc_tabs.blockSignals(True)
        self.doc_tabs.removeTab(index)
        self.doc_tabs.blockSignals(False)

        if self.sessions:
            new_idx = min(index, len(self.sessions) - 1)
            self.doc_tabs.setCurrentIndex(new_idx)
            self.active_tab_idx = new_idx
        else:
            self.active_tab_idx = -1
        self._load_active_session_into_ui()

    def _load_active_session_into_ui(self) -> None:
        self._rebuild_thumbnails()
        self._render_current_page()
        self._refresh_annotations_panel()
        self._update_controls_state()

    def _update_tab_titles(self) -> None:
        for i, sess in enumerate(self.sessions):
            name = os.path.basename(sess.engine.file_path) if sess.engine.file_path else "Dokument"
            star = " *" if sess.engine.dirty else ""
            self.doc_tabs.setTabText(i, f"{name}{star}")

    def _confirm_signed_overwrite(self, engine) -> bool:
        if not engine.has_signature():
            return True
        res = QMessageBox.warning(
            self,
            "Podpis elektroniczny",
            "Ten dokument ma podpis elektroniczny lub pole podpisu. Zapis może unieważnić podpis.\n\n"
            "Aby zachować oryginał, wybierz „Nie”, a potem „Zapisz jako” z nową nazwą.\n\n"
            "Czy mimo to nadpisać oryginał?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        return res == QMessageBox.StandardButton.Yes

    def _save_pdf(self) -> None:
        if self.engine is None or not self.engine.is_open:
            return
        if not self.engine.file_path:
            self._save_pdf_as()
            return
        if not self._confirm_signed_overwrite(self.engine):
            return
        try:
            saved = self.engine.save()
            self._update_controls_state()
            self.status_bar.showMessage(f"Zapisano zmiany w: {saved}", 4000)
        except Exception as exc:
            QMessageBox.critical(self, "Błąd zapisu", f"Nie udało się zapisać pliku:\n{exc}")

    def _save_pdf_as(self) -> None:
        if self.engine is None or not self.engine.is_open:
            return
        default_name = self.engine.file_path or "dokument.pdf"
        path, _ = QFileDialog.getSaveFileName(self, "Zapisz PDF jako", default_name, "Dokumenty PDF (*.pdf)")
        if not path:
            return
        if not path.lower().endswith(".pdf"):
            path += ".pdf"
        current = self.engine.file_path
        if current and os.path.normcase(os.path.abspath(path)) == os.path.normcase(os.path.abspath(current)):
            if not self._confirm_signed_overwrite(self.engine):
                return
        try:
            saved = self.engine.save(path)
            self._update_controls_state()
            self.status_bar.showMessage(f"Zapisano jako: {saved}", 4000)
        except Exception as exc:
            QMessageBox.critical(self, "Błąd zapisu", f"Nie udało się zapisać pliku:\n{exc}")

    def _confirm_discard_session(self, sess: DocumentSession) -> bool:
        if not sess.engine.dirty:
            return True
        name = os.path.basename(sess.engine.file_path) if sess.engine.file_path else "Dokument"
        res = QMessageBox.question(
            self,
            "Niezapisane zmiany",
            f"Plik '{name}' zawiera niezapisane zmiany. Czy chcesz je zapisać?",
            QMessageBox.StandardButton.Save | QMessageBox.StandardButton.Discard | QMessageBox.StandardButton.Cancel,
        )
        if res == QMessageBox.StandardButton.Save:
            if not self._confirm_signed_overwrite(sess.engine):
                return False
            try:
                sess.engine.save()
                return True
            except Exception as exc:
                QMessageBox.critical(self, "Błąd zapisu", str(exc))
                return False
        return res == QMessageBox.StandardButton.Discard

    def closeEvent(self, event) -> None:
        for sess in list(self.sessions):
            if not self._confirm_discard_session(sess):
                event.ignore()
                return
        for sess in self.sessions:
            sess.engine.close()
        event.accept()

    # --- Renderowanie i nawigacja ---

    def _rebuild_thumbnails(self) -> None:
        self.thumb_list.blockSignals(True)
        self.thumb_list.clear()
        if self.session and self.session.engine.is_open:
            eng = self.session.engine
            for idx in range(eng.page_count):
                pix = eng.render_thumbnail(idx, max_width=110)
                item = QListWidgetItem(QIcon(pix), f"Strona {idx + 1}")
                item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                self.thumb_list.addItem(item)
            if 0 <= self.session.current_page < eng.page_count:
                self.thumb_list.setCurrentRow(self.session.current_page)
        self.thumb_list.blockSignals(False)

    def _update_single_thumbnail(self, page_index: int) -> None:
        if not self.engine or not self.engine.is_open or not (0 <= page_index < self.thumb_list.count()):
            return
        pix = self.engine.render_thumbnail(page_index, max_width=110)
        self.thumb_list.item(page_index).setIcon(QIcon(pix))

    def _clear_page_canvases(self) -> None:
        for c in self.page_canvases:
            self.pages_layout.removeWidget(c)
            c.deleteLater()
        self.page_canvases.clear()

    def _create_page_canvas(self, page_idx: int) -> PdfPageCanvas:
        c = PdfPageCanvas()
        c.page_index = page_idx
        c.set_tool(self.current_tool)
        _, qcol = self.marker_color_combo.currentData()
        c.highlight_color = qcol
        c.set_signature_preview(self.active_signature_path)

        def _bind_page(fn):
            def _wrapped(*args):
                if self.session is not None:
                    self.session.current_page = page_idx
                fn(*args)
            return _wrapped

        c.selection_changed.connect(_bind_page(self._on_text_selected))
        c.request_highlight.connect(_bind_page(self._on_add_highlight))
        c.request_scan_highlight.connect(_bind_page(self._on_add_scan_highlight))
        c.request_ink.connect(_bind_page(self._on_add_ink))
        c.request_comment.connect(_bind_page(self._on_add_comment))
        c.request_text_box.connect(_bind_page(self._on_add_text_box))
        c.request_whiteout.connect(_bind_page(self._on_add_whiteout))
        c.request_redact.connect(_bind_page(self._on_redact))
        c.request_place_signature.connect(_bind_page(self._on_place_signature))
        c.request_translate_selection.connect(_bind_page(self._translate_given_text))
        c.request_copy_selection.connect(_bind_page(self._copy_to_clipboard))
        c.request_zoom_delta.connect(self._adjust_zoom)

        c.annotation_selected.connect(_bind_page(self._on_canvas_annot_selected))
        c.request_move_resize_annot.connect(_bind_page(self._on_move_resize_annot))
        c.request_edit_annot_content.connect(_bind_page(self._on_edit_annot_content_by_xref))
        c.request_change_annot_color.connect(_bind_page(self._on_change_annot_color_by_xref))
        c.request_delete_annot.connect(_bind_page(self._on_delete_annot_by_xref))
        c.request_enter_edit_mode.connect(_bind_page(self._on_enter_edit_mode_for_annot))
        c.request_scale_annot.connect(_bind_page(self._on_scale_annot_by_xref))
        c.request_edit_pdf_text.connect(_bind_page(self._on_edit_existing_pdf_text))
        c.request_edit_pdf_text_rect.connect(_bind_page(self._on_edit_existing_pdf_text_rect))
        c.inline_text_committed.connect(_bind_page(self._on_inline_text_committed))
        return c

    def _render_single_page_canvas(self, page_idx: int) -> None:
        if self.session is None or not self.session.engine.is_open:
            return
        if not (0 <= page_idx < len(self.page_canvases)):
            return
        sess = self.session
        eng = sess.engine
        pix = eng.render_page(page_idx, sess.zoom)
        w_pt, h_pt = eng.get_page_size(page_idx)
        words = eng.get_page_words(page_idx)
        annots = eng.list_annotations(page_idx)
        annots_meta = [
            (a.xref, QRectF(a.rect[0], a.rect[1], a.rect[2] - a.rect[0], a.rect[3] - a.rect[1]), a.annot_type)
            for a in annots
        ]
        search_rects = sess.search_results.get(page_idx, [])
        self.page_canvases[page_idx].set_page_content(pix, sess.zoom, w_pt, h_pt, words, annots_meta, search_rects)

    def _ensure_visible_pages_rendered(self) -> None:
        if not self.session or not self.page_canvases:
            return
        vp_top = self.scroll_area.verticalScrollBar().value()
        vp_bot = vp_top + max(self.scroll_area.viewport().height(), 600)
        visible_indices: List[int] = []
        for idx, c in enumerate(self.page_canvases):
            top = c.y()
            bot = top + c.height()
            if bot >= vp_top - 400 and top <= vp_bot + 400:
                visible_indices.append(idx)
        if not visible_indices:
            visible_indices = [max(0, min(self.session.current_page, len(self.page_canvases) - 1))]
        # Renderuj widoczne strony + bufor 1 strony przed i po
        lo = max(0, min(visible_indices) - 1)
        hi = min(len(self.page_canvases) - 1, max(visible_indices) + 1)
        for idx in range(lo, hi + 1):
            if not self.page_canvases[idx]._is_rendered:
                self._render_single_page_canvas(idx)

    def _on_scroll_changed(self, _value: int) -> None:
        if not self.session or not self.page_canvases:
            return
        self._ensure_visible_pages_rendered()
        if self._scrolling_programmatically:
            return
        # Ustal stronę najbardziej widoczną w środku ekranu i zsynchronizuj licznik + miniatury
        vp_mid = self.scroll_area.verticalScrollBar().value() + self.scroll_area.viewport().height() // 2
        best_idx = self.session.current_page
        best_dist = float("inf")
        for idx, c in enumerate(self.page_canvases):
            c_mid = c.y() + c.height() / 2.0
            d = abs(c_mid - vp_mid)
            if d < best_dist:
                best_dist = d
                best_idx = idx
        if best_idx != self.session.current_page:
            self.session.current_page = best_idx
            self.page_spin.blockSignals(True)
            self.page_spin.setValue(best_idx + 1)
            self.page_spin.blockSignals(False)
            self.thumb_list.blockSignals(True)
            self.thumb_list.setCurrentRow(best_idx)
            self.thumb_list.blockSignals(False)

    def _render_current_page(self) -> None:
        """Buduje stos wszystkich stron (płynne przewijanie) lub odświeża bieżący widok."""
        if self.session is None or not self.session.engine.is_open or self.session.engine.page_count == 0:
            self._clear_page_canvases()
            self._empty_canvas.setVisible(True)
            self._empty_canvas.clear_page()
            self.page_total_lbl.setText("/ 0")
            return

        sess = self.session
        eng = sess.engine
        sess.current_page = max(0, min(sess.current_page, eng.page_count - 1))
        self._empty_canvas.setVisible(False)
        self._clear_page_canvases()

        for idx in range(eng.page_count):
            c = self._create_page_canvas(idx)
            w_pt, h_pt = eng.get_page_size(idx)
            c.set_placeholder(int(round(w_pt * sess.zoom)), int(round(h_pt * sess.zoom)), sess.zoom, w_pt, h_pt)
            self.pages_layout.addWidget(c, 0, Qt.AlignmentFlag.AlignHCenter)
            self.page_canvases.append(c)

        # Renderujemy od razu bieżącą stronę i sąsiednie, potem przewijamy do bieżącej
        lo = max(0, sess.current_page - 1)
        hi = min(eng.page_count - 1, sess.current_page + 1)
        for idx in range(lo, hi + 1):
            self._render_single_page_canvas(idx)

        self.page_spin.blockSignals(True)
        self.page_spin.setMaximum(eng.page_count)
        self.page_spin.setValue(sess.current_page + 1)
        self.page_spin.blockSignals(False)
        self.page_total_lbl.setText(f"/ {eng.page_count}")
        self.zoom_lbl.setText(f"{int(round(sess.zoom * 100))}%")

        self.thumb_list.blockSignals(True)
        self.thumb_list.setCurrentRow(sess.current_page)
        self.thumb_list.blockSignals(False)

        QTimer.singleShot(0, lambda p=sess.current_page: self._scroll_to_page(p))

    def _scroll_to_page(self, page_idx: int) -> None:
        if not (0 <= page_idx < len(self.page_canvases)):
            return
        self._scrolling_programmatically = True
        try:
            target_y = max(0, self.page_canvases[page_idx].y() - 12)
            self.scroll_area.verticalScrollBar().setValue(target_y)
            self._ensure_visible_pages_rendered()
        finally:
            self._scrolling_programmatically = False

    def go_to_page(self, index: int) -> None:
        if self.session is None or not self.session.engine.is_open:
            return
        clamped = max(0, min(index, self.session.engine.page_count - 1))
        self.session.current_page = clamped
        self.page_spin.blockSignals(True)
        self.page_spin.setValue(clamped + 1)
        self.page_spin.blockSignals(False)
        self.thumb_list.blockSignals(True)
        self.thumb_list.setCurrentRow(clamped)
        self.thumb_list.blockSignals(False)
        self._scroll_to_page(clamped)

    def _on_thumb_selected(self, row: int) -> None:
        if row >= 0:
            self.go_to_page(row)

    def _adjust_zoom(self, delta: float) -> None:
        if self.session is None or not self.session.engine.is_open:
            return
        self.session.zoom = max(0.35, min(4.0, round(self.session.zoom + delta, 2)))
        self._render_current_page()

    def _fit_width(self) -> None:
        if self.session is None or not self.session.engine.is_open:
            return
        w_pt, _ = self.session.engine.get_page_size(self.session.current_page)
        avail = max(200, self.scroll_area.viewport().width() - 36)
        self.session.zoom = max(0.35, min(3.5, avail / max(w_pt, 1.0)))
        self._render_current_page()

    def _update_controls_state(self) -> None:
        has_doc = self.engine is not None and self.engine.is_open
        for act in (
            self.act_save,
            self.act_save_as,
            self.act_close_tab,
            self.act_merge,
            self.act_extract,
            self.act_print,
            self.act_find,
            self.act_rot_l,
            self.act_rot_r,
            self.act_del_page,
            self.tb_save,
            self.tb_print,
            self.tb_rot_l,
            self.tb_rot_r,
            self.tb_search,
        ):
            act.setEnabled(has_doc)
        can_u = bool(self.engine and self.engine.can_undo)
        can_r = bool(self.engine and self.engine.can_redo)
        self.act_undo.setEnabled(can_u)
        self.act_redo.setEnabled(can_r)
        self.tb_undo.setEnabled(can_u)
        self.tb_redo.setEnabled(can_r)
        self.btn_prev_page.setEnabled(has_doc)
        self.btn_next_page.setEnabled(has_doc)
        self.page_spin.setEnabled(has_doc)
        self._update_tab_titles()

        if has_doc and self.engine and self.engine.file_path:
            name = os.path.basename(self.engine.file_path)
            star = " *" if self.engine.dirty else ""
            self.setWindowTitle(f"{name}{star} — {APP_TITLE}")
        else:
            self.setWindowTitle(APP_TITLE)

    # --- Narzędzia edycji ---

    def _select_tool(self, tool: str) -> None:
        self.edit_banner.setVisible(tool == "edit")

        if tool == "signature":
            if not self.active_signature_path or not os.path.exists(self.active_signature_path):
                sigs = list_saved_signatures()
                if sigs:
                    self.active_signature_path = str(sigs[0])
                else:
                    self._open_signature_dialog()
                    if not self.active_signature_path:
                        self.tool_actions["select"].setChecked(True)
                        self.canvas.set_tool("select")
                        return
            self.canvas.set_signature_preview(self.active_signature_path)
            self.right_tabs.setCurrentIndex(2)
            self.status_bar.showMessage("Tryb podpisu: kliknij lub przeciągnij na stronie, aby wstawić podpis.")
        elif tool == "edit":
            self.status_bar.showMessage("Tryb Edycji: kliknij podpis, marker, komentarz lub tekst, aby go przesunąć, zmienić rozmiar, kolor lub usunąć.")
        elif tool == "edit_text":
            self.status_bar.showMessage("Tryb zmiany tekstu PDF: kliknij w dowolną linijkę istniejącego tekstu, aby ją zmodyfikować.")
        elif tool == "highlight":
            self.status_bar.showMessage("Tryb markera: przeciągnij po tekście (lub zaznacz prostokąt na skanie), aby zakreślić.")
        elif tool == "ink":
            self.status_bar.showMessage("Tryb zakreślacza odręcznego: rysuj po stronie lewym przyciskiem myszy.")
        elif tool == "comment":
            self.status_bar.showMessage("Tryb komentarza: kliknij miejsce na stronie, aby dodać notatkę.")
        elif tool == "text":
            self.status_bar.showMessage("Tryb tekstu: kliknij lub zaznacz obszar, aby wpisać tekst.")
        elif tool == "redact":
            self.status_bar.showMessage("Anonimizacja: zaznacz prostokąt, aby TRWALE usunąć jego zawartość.")
        elif tool == "whiteout":
            self.status_bar.showMessage("Tryb korektora: zaznacz prostokąt, aby zakryć fragment na biało.")
        else:
            self.status_bar.showMessage("Tryb zaznaczania: zaznacz tekst (PPM = Kopiuj / Marker / Tłumacz / Komentarz).")

        self.current_tool = tool
        for c in self.page_canvases:
            c.set_tool(tool)
            if tool == "signature":
                c.set_signature_preview(self.active_signature_path)
        self._empty_canvas.set_tool(tool)

    def _on_marker_color_changed(self) -> None:
        rgb, qcol = self.marker_color_combo.currentData()
        self.marker_color_rgb = rgb
        for c in self.page_canvases:
            c.highlight_color = qcol
        self._empty_canvas.highlight_color = qcol

    def _on_text_selected(self, text: str) -> None:
        if text:
            self.tr_source.setPlainText(text)
            preview = text.replace("\n", " ")[:60]
            if len(text) > 60:
                preview += "…"
            self.sel_info_lbl.setText(f'Zaznaczono ({len(text)} zn.): "{preview}"')
            self.selection_banner.setVisible(True)
            self.status_bar.showMessage(
                f"Zaznaczono {len(text)} znaków — kliknij 'Przetłumacz zaznaczenie' powyżej lub użyj PPM.", 4000
            )
        else:
            self.selection_banner.setVisible(False)

    def _highlight_current_selection(self) -> None:
        rects = self.canvas.get_merged_selection_rects_pt()
        if rects:
            self._on_add_highlight(rects)
            self.canvas.clear_selection()

    def _comment_current_selection(self) -> None:
        text = self.canvas.get_selected_text()
        rects = self.canvas.get_selected_rects_pt()
        if text and rects:
            pt = (rects[0][0], rects[0][1])
            self._on_add_comment(pt, f'"{text[:80]}" — ')
            self.canvas.clear_selection()

    def _on_add_highlight(self, rects: list) -> None:
        if not self.session or not self.engine:
            return
        self.engine.add_highlight(self.session.current_page, rects, color=self.marker_color_rgb)
        self._after_page_modified()

    def _on_add_scan_highlight(self, rect: tuple) -> None:
        if not self.session or not self.engine:
            return
        self.engine.add_scan_highlight(self.session.current_page, rect, color=self.marker_color_rgb)
        self._after_page_modified()
        self.status_bar.showMessage("Dodano zakreślenie markera na skanie.", 2500)

    def _on_add_ink(self, points: list) -> None:
        if not self.session or not self.engine:
            return
        self.engine.add_ink_highlight(self.session.current_page, points, color=self.marker_color_rgb)
        self._after_page_modified()

    def _on_add_comment(self, point: tuple, default_text: str) -> None:
        if not self.session or not self.engine:
            return
        text, ok = QInputDialog.getMultiLineText(self, "Dodaj komentarz", "Treść komentarza:", default_text)
        if ok and text.strip():
            self.engine.add_comment(self.session.current_page, point, text.strip())
            self._after_page_modified()
            self.right_tabs.setCurrentIndex(0)

    def _on_add_text_box(self, rect: tuple) -> None:
        if not self.session or not self.engine:
            return
        dlg = TextInsertDialog(self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            text, size, color = dlg.get_values()
            if text.strip():
                self.engine.add_text_box(self.session.current_page, rect, text.strip(), fontsize=size, color=color)
                self._after_page_modified()

    def _on_edit_existing_pdf_text(self, point: tuple) -> None:
        if not self.session or not self.engine:
            return
        hit = self.engine.get_text_block_at(self.session.current_page, point)
        if not hit:
            x, y = point
            hit = self.engine.get_text_in_rect(self.session.current_page, (x - 14, y - 10, x + 14, y + 10))
        if not hit:
            self.status_bar.showMessage(
                "Nie znaleziono edytowalnego tekstu w tym miejscu (na skanie użyj Korektor + Pole tekstowe).", 4000
            )
            return
        self.canvas.open_inline_text_editor(
            hit["rect"],
            hit["text"],
            hit["fontsize"],
            hit["color"],
            bold=hit.get("bold", False),
            origins=hit.get("origins"),
        )
        self.status_bar.showMessage("Edytujesz zaznaczony tekst — oryginał jest podświetlony na niebiesko. Kliknij '✓ Zapisz' (Ctrl+Enter), Esc anuluje.")

    def _on_edit_existing_pdf_text_rect(self, rect: tuple) -> None:
        if not self.session or not self.engine:
            return
        hit = self.engine.get_text_in_rect(self.session.current_page, rect)
        if not hit:
            self.status_bar.showMessage("W zaznaczonym obszarze nie znaleziono warstwy tekstu.", 3000)
            return
        self.canvas.open_inline_text_editor(
            hit["rect"],
            hit["text"],
            hit["fontsize"],
            hit["color"],
            bold=hit.get("bold", False),
            origins=hit.get("origins"),
        )
        self.status_bar.showMessage("Edytujesz zaznaczony fragment — oryginał jest podświetlony na niebiesko. '✓ Zapisz' (Ctrl+Enter), Esc anuluje.")

    def _on_inline_text_committed(
        self, rect: tuple, new_text: str, fontsize: float, color: tuple, bold: bool, origins: list
    ) -> None:
        if not self.session or not self.engine:
            return
        self.engine.replace_existing_text(
            self.session.current_page, rect, new_text, fontsize=fontsize, color=color, bold=bold, origins=origins
        )
        self._after_page_modified()
        self.status_bar.showMessage("Zaktualizowano tekst w PDF z zachowaniem pozycji linii i ramek (Ctrl+Z aby cofnąć).", 3500)

    def _on_redact(self, rect: tuple) -> None:
        if not self.session or not self.engine:
            return
        res = QMessageBox.warning(
            self,
            "Anonimizacja",
            "Usunąć trwale zawartość zaznaczonego obszaru?\n\n"
            "Po zapisaniu nie da się jej odzyskać. Zapisz wynik przez „Zapisz jako”, "
            "pod nową nazwą, żeby zachować oryginał.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if res != QMessageBox.StandardButton.Yes:
            return
        try:
            self.engine.redact_area(self.session.current_page, rect)
        except Exception as exc:
            QMessageBox.critical(self, "Anonimizacja", f"Nie udało się usunąć zawartości:\n{exc}")
            return
        self._after_page_modified()

    def _on_add_whiteout(self, rect: tuple) -> None:
        if not self.session or not self.engine:
            return
        self.engine.add_whiteout(self.session.current_page, rect)
        self._after_page_modified()

    def _on_place_signature(self, rect: tuple) -> None:
        if not self.session or not self.engine or not self.active_signature_path:
            return
        self.engine.insert_signature(self.session.current_page, rect, self.active_signature_path)
        self._after_page_modified()
        self.status_bar.showMessage("Wstawiono podpis (możesz go przesuwać i skalować w trybie 'Edytuj').", 3500)

    # --- Akcje trybu Edycji obiektów ---

    def _on_canvas_annot_selected(self, xref: int) -> None:
        if xref < 0 or not self.session or not self.engine:
            self.edit_info_lbl.setText("Tryb Edycji: kliknij podpis, marker, komentarz lub tekst, aby go edytować.")
            return
        item = self.engine.get_annotation_item(self.session.current_page, xref)
        if item:
            names = {
                "Signature": "Podpis",
                "TextBox": "Pole tekstowe",
                "ScanHighlight": "Marker (skan)",
                "Highlight": "Marker",
                "Ink": "Zakreślenie odręczne",
                "Text": "Komentarz",
                "Whiteout": "Korektor",
            }
            label = names.get(item.annot_type, item.annot_type)
            self.edit_info_lbl.setText(f"Zaznaczono: {label} — przeciągnij aby przenieść, narożnik aby skalować, lub Delete aby usunąć.")

    def _on_move_resize_annot(self, xref: int, new_rect: tuple) -> None:
        if not self.session or not self.engine:
            return
        if self.engine.move_or_resize_annotation(self.session.current_page, xref, new_rect):
            self._after_page_modified()

    def _on_enter_edit_mode_for_annot(self, xref: int) -> None:
        if not self.session or not self.engine:
            return
        if "edit" in self.tool_actions:
            self.tool_actions["edit"].setChecked(True)
        self._select_tool("edit")
        self.canvas.select_annotation(xref)
        self.status_bar.showMessage("Tryb Edycji: przeciągnij obiekt aby przesunąć, narożniki aby skalować, strzałki aby precyzyjnie dopasować.", 4500)

    def _on_scale_annot_by_xref(self, xref: int) -> None:
        if not self.session or not self.engine:
            return
        item = self.engine.get_annotation_item(self.session.current_page, xref)
        if not item:
            return
        pct, ok = QInputDialog.getDouble(self, "Skaluj obiekt", "Skala (%):", 100.0, 10.0, 500.0, 0)
        if not ok or abs(pct - 100.0) < 0.1:
            return
        factor = pct / 100.0
        x0, y0, x1, y1 = item.rect
        cx = (x0 + x1) / 2.0
        cy = (y0 + y1) / 2.0
        nw = max(20.0, (x1 - x0) * factor)
        nh = max(12.0, (y1 - y0) * factor)
        new_rect = (cx - nw / 2.0, cy - nh / 2.0, cx + nw / 2.0, cy + nh / 2.0)
        self._on_move_resize_annot(xref, new_rect)

    def _on_edit_annot_content_by_xref(self, xref: int) -> None:
        if not self.session or not self.engine:
            return
        item = self.engine.get_annotation_item(self.session.current_page, xref)
        if not item:
            return
        new_text, ok = QInputDialog.getMultiLineText(
            self, f"Edytuj treść (Strona {item.page_index + 1})", "Treść:", item.content
        )
        if ok:
            if self.engine.update_annotation_content(item.page_index, xref, new_text.strip()):
                self._after_page_modified()

    def _on_change_annot_color_by_xref(self, xref: int, rgb: tuple) -> None:
        if not self.session or not self.engine:
            return
        if self.engine.set_annotation_color(self.session.current_page, xref, rgb):
            self._after_page_modified()

    def _on_delete_annot_by_xref(self, xref: int) -> None:
        if not self.session or not self.engine:
            return
        if self.engine.delete_annotation(self.session.current_page, xref):
            self._after_page_modified()
            self.status_bar.showMessage("Usunięto obiekt.", 2500)

    def _edit_bar_apply_color(self) -> None:
        xref = self.canvas.get_selected_annot_xref()
        if xref is None:
            QMessageBox.information(self, "Tryb Edycji", "Kliknij najpierw obiekt na stronie (np. marker, komentarz, tekst).")
            return
        rgb = self.edit_color_combo.currentData()
        self._on_change_annot_color_by_xref(xref, rgb)

    def _edit_bar_edit_text(self) -> None:
        xref = self.canvas.get_selected_annot_xref()
        if xref is None:
            QMessageBox.information(self, "Tryb Edycji", "Kliknij najpierw komentarz lub pole tekstowe na stronie.")
            return
        self._on_edit_annot_content_by_xref(xref)

    def _edit_bar_delete(self) -> None:
        xref = self.canvas.get_selected_annot_xref()
        if xref is None:
            QMessageBox.information(self, "Tryb Edycji", "Kliknij najpierw obiekt na stronie, aby go usunąć.")
            return
        self._on_delete_annot_by_xref(xref)

    def _after_page_modified(self) -> None:
        if not self.session:
            return
        # Odświeżamy tylko zmodyfikowaną stronę bez utraty płynnej pozycji przewijania
        self._render_single_page_canvas(self.session.current_page)
        self._update_single_thumbnail(self.session.current_page)
        self._refresh_annotations_panel()
        self._update_controls_state()

    def _undo(self) -> None:
        if self.engine and self.engine.undo():
            self._rebuild_thumbnails()
            self._render_current_page()
            self._refresh_annotations_panel()
            self._update_controls_state()
            self.status_bar.showMessage("Cofnięto ostatnią zmianę.", 2500)

    def _redo(self) -> None:
        if self.engine and self.engine.redo():
            self._rebuild_thumbnails()
            self._render_current_page()
            self._refresh_annotations_panel()
            self._update_controls_state()
            self.status_bar.showMessage("Ponowiono zmianę.", 2500)

    # --- Komentarze i obiekty w panelu bocznym ---

    def _refresh_annotations_panel(self) -> None:
        self.annot_list.clear()
        if not self.engine or not self.engine.is_open:
            self._annotations_cache = []
            return
        self._annotations_cache = self.engine.list_annotations()
        for idx, item in enumerate(self._annotations_cache):
            label_type = {
                "Text": "💬 Komentarz",
                "Highlight": "🖍 Marker",
                "ScanHighlight": "🖍 Marker (skan)",
                "Ink": "✏ Zakreślenie",
                "TextBox": "T Tekst",
                "Signature": "✍ Podpis",
                "Whiteout": "⬜ Korektor",
            }.get(item.annot_type, item.annot_type)

            list_item = QListWidgetItem()
            list_item.setData(Qt.ItemDataRole.UserRole, (item.page_index, item.xref))
            list_item.setSizeHint(QSize(230, 58))
            self.annot_list.addItem(list_item)

            card = QWidget()
            card.setStyleSheet("background: transparent;")
            card.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
            card.customContextMenuRequested.connect(
                lambda pos, r_i=idx, c_w=card: self._show_annot_card_menu(r_i, c_w.mapToGlobal(pos))
            )
            cv = QVBoxLayout(card)
            cv.setContentsMargins(6, 4, 6, 4)
            cv.setSpacing(2)

            hdr = QLabel(f"Str. {item.page_index + 1} | {label_type}")
            hdr.setStyleSheet("font-weight: 600; font-size: 9pt; background: transparent;")
            cv.addWidget(hdr)

            edit_box = QLineEdit(item.content.replace("\n", " "))
            edit_box.setPlaceholderText("(wpisz opis i naciśnij Enter)")
            edit_box.setReadOnly(item.annot_type == "Signature")
            edit_box.setStyleSheet(
                "QLineEdit { background: transparent; border: 1px solid transparent; padding: 1px 3px; border-radius: 3px; }"
                "QLineEdit:focus { background: #ffffff; color: #0f172a; border: 1px solid #3b82f6; }"
            )

            def _make_select_handler(row_i: int, p_i: int, x_i: int):
                def _on_focus(_ev):
                    self.annot_list.setCurrentRow(row_i)
                    self.go_to_page(p_i)
                    self.tool_actions["edit"].setChecked(True)
                    self._select_tool("edit")
                    self.canvas.select_annotation(x_i)
                return _on_focus

            def _make_save_handler(p_i: int, x_i: int, le: QLineEdit, orig_text: str):
                def _on_done():
                    new_val = le.text().strip()
                    if new_val != orig_text and self.engine:
                        if self.engine.update_annotation_content(p_i, x_i, new_val):
                            self._render_current_page()
                            self._update_single_thumbnail(p_i)
                            self._update_controls_state()
                            self.canvas.select_annotation(x_i)
                            self.status_bar.showMessage("Zapisano opis obiektu.", 2000)
                return _on_done

            orig_focus_in = edit_box.focusInEvent

            def _wrap_focus(ev, orig=orig_focus_in, cb=_make_select_handler(idx, item.page_index, item.xref)):
                orig(ev)
                cb(ev)

            edit_box.focusInEvent = _wrap_focus  # type: ignore[method-assign]
            if item.annot_type != "Signature":
                edit_box.editingFinished.connect(
                    _make_save_handler(item.page_index, item.xref, edit_box, item.content.replace("\n", " "))
                )
            cv.addWidget(edit_box)
            self.annot_list.setItemWidget(list_item, card)

    def _show_annot_list_menu(self, pos) -> None:
        item = self.annot_list.itemAt(pos)
        if item is None:
            return
        row = self.annot_list.row(item)
        self._show_annot_card_menu(row, self.annot_list.mapToGlobal(pos))

    def _show_annot_card_menu(self, row: int, global_pos) -> None:
        if not (0 <= row < len(self._annotations_cache)):
            return
        self.annot_list.setCurrentRow(row)
        menu = QMenu(self)
        act_color = menu.addAction("Zmień kolor")
        act_del = menu.addAction("Usuń")
        chosen = menu.exec(global_pos)
        if chosen == act_color:
            self._recolor_selected_annotation()
        elif chosen == act_del:
            self._delete_selected_annotation()

    def _on_annot_list_clicked(self, item: QListWidgetItem) -> None:
        page_idx, xref = item.data(Qt.ItemDataRole.UserRole)
        self.go_to_page(page_idx)
        self.tool_actions["edit"].setChecked(True)
        self._select_tool("edit")
        self.canvas.select_annotation(xref)
        card = self.annot_list.itemWidget(item)
        if card is not None:
            le = card.findChild(QLineEdit)
            if le is not None and not le.isReadOnly():
                le.setFocus()
                le.selectAll()

    def _recolor_selected_annotation(self) -> None:
        row = self.annot_list.currentRow()
        if row < 0 or row >= len(self._annotations_cache) or not self.engine:
            return
        ann = self._annotations_cache[row]
        if ann.annot_type == "Signature":
            QMessageBox.information(self, "Podpis", "Podpis jest obrazem — jego kolor wybiera się podczas tworzenia podpisu.")
            return
        names = [c[0] for c in EDIT_COLORS]
        chosen, ok = QInputDialog.getItem(self, "Zmień kolor obiektu", "Wybierz kolor:", names, 0, False)
        if ok and chosen:
            rgb = dict(EDIT_COLORS)[chosen]
            if self.engine.set_annotation_color(ann.page_index, ann.xref, rgb):
                self._after_page_modified()
                self.canvas.select_annotation(ann.xref)

    def _edit_selected_annotation(self) -> None:
        row = self.annot_list.currentRow()
        if row < 0 or row >= len(self._annotations_cache) or not self.engine:
            return
        ann = self._annotations_cache[row]
        if ann.annot_type == "Signature":
            QMessageBox.information(self, "Podpis", "Aby przesunąć lub przeskalować podpis, użyj przycisku '✎ Edytuj' na górnym pasku.")
            return
        new_text, ok = QInputDialog.getMultiLineText(
            self, f"Edytuj treść (Strona {ann.page_index + 1})", "Treść:", ann.content
        )
        if ok:
            if self.engine.update_annotation_content(ann.page_index, ann.xref, new_text.strip()):
                self._after_page_modified()

    def _delete_selected_annotation(self) -> None:
        row = self.annot_list.currentRow()
        if row < 0 or row >= len(self._annotations_cache) or not self.engine:
            return
        ann = self._annotations_cache[row]
        if self.engine.delete_annotation(ann.page_index, ann.xref):
            self._after_page_modified()

    # --- Podpisy ---

    def _refresh_signatures_panel(self) -> None:
        self.sig_list.clear()
        for path in list_saved_signatures():
            pix = QPixmap(str(path))
            item = QListWidgetItem(QIcon(pix), path.stem)
            item.setData(Qt.ItemDataRole.UserRole, str(path))
            self.sig_list.addItem(item)

    def _open_signature_dialog(self) -> None:
        dlg = SignatureDialog(self)
        if dlg.exec() == QDialog.DialogCode.Accepted and dlg.saved_path:
            self.active_signature_path = dlg.saved_path
            self._refresh_signatures_panel()
            self.canvas.set_signature_preview(self.active_signature_path)
            self.tool_actions["signature"].setChecked(True)
            self._select_tool("signature")

    def _on_signature_item_clicked(self, item: QListWidgetItem) -> None:
        path = item.data(Qt.ItemDataRole.UserRole)
        if path and os.path.exists(path):
            self.active_signature_path = path
            self.canvas.set_signature_preview(path)
            self.tool_actions["signature"].setChecked(True)
            self._select_tool("signature")

    def _delete_selected_signature(self) -> None:
        item = self.sig_list.currentItem()
        if not item:
            return
        path = item.data(Qt.ItemDataRole.UserRole)
        if path and os.path.exists(path):
            try:
                os.remove(path)
            except OSError:
                pass
            if self.active_signature_path == path:
                self.active_signature_path = None
                self.canvas.set_signature_preview(None)
            self._refresh_signatures_panel()

    # --- Tłumacz ---

    def _translate_given_text(self, text: str) -> None:
        self.right_tabs.setCurrentIndex(1)
        self.tr_source.setPlainText(text)
        self._translate_source_box()

    def _translate_source_box(self) -> None:
        text = self.tr_source.toPlainText().strip()
        if not text:
            QMessageBox.information(self, "Tłumacz", "Zaznacz tekst na stronie lub wpisz go w polu źródłowym.")
            return
        self._run_translation(text)

    def _translate_current_page(self) -> None:
        if not self.session or not self.engine or not self.engine.is_open:
            return
        page_text = self.engine.get_page_text(self.session.current_page)
        if not page_text:
            QMessageBox.information(
                self,
                "Brak warstwy tekstu",
                "Ta strona nie zawiera tekstu możliwego do odczytania (jest to prawdopodobnie skan/obraz).",
            )
            return
        self.tr_source.setPlainText(page_text)
        self._run_translation(page_text)

    def _run_translation(self, text: str) -> None:
        res = QMessageBox.warning(
            self,
            "Wysłanie tekstu przez internet",
            f"Tekst ({len(text)} znaków) zostanie wysłany do Google, a w razie błędu do MyMemory.\n\n"
            "Nie wysyłaj danych klientów ani innych informacji poufnych. Wysłać?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if res != QMessageBox.StandardButton.Yes:
            return
        target_code = self.lang_combo.currentData()
        self.tr_output.setPlainText("Tłumaczenie w toku...")
        self.btn_tr_sel.setEnabled(False)
        self.btn_tr_page.setEnabled(False)
        self._translate_worker = TranslateWorker(text, target_lang=target_code)
        self._translate_worker.finished_ok.connect(self._on_translation_ok)
        self._translate_worker.finished_err.connect(self._on_translation_err)
        self._translate_worker.start()

    def _on_translation_ok(self, result: str) -> None:
        self.tr_output.setPlainText(result)
        self.btn_tr_sel.setEnabled(True)
        self.btn_tr_page.setEnabled(True)
        self.status_bar.showMessage("Zakończono tłumaczenie.", 3000)

    def _on_translation_err(self, err: str) -> None:
        self.tr_output.setPlainText(err)
        self.btn_tr_sel.setEnabled(True)
        self.btn_tr_page.setEnabled(True)

    def _insert_translation_as_comment(self) -> None:
        if not self.session or not self.engine or not self.engine.is_open:
            return
        translated = self.tr_output.toPlainText().strip()
        if not translated:
            return
        self.engine.add_comment(self.session.current_page, (40.0, 40.0), f"[Tłumaczenie]\n{translated}")
        self._after_page_modified()
        self.right_tabs.setCurrentIndex(0)

    def _copy_active_selection(self) -> None:
        fw = QApplication.focusWidget()
        if isinstance(fw, (QLineEdit, QPlainTextEdit)):
            fw.copy()
            return
        text = self.canvas.get_selected_text()
        if text:
            self._copy_to_clipboard(text)

    def _copy_to_clipboard(self, text: str) -> None:
        if text:
            QApplication.clipboard().setText(text)
            self.status_bar.showMessage("Skopiowano do schowka.", 2000)

    # --- Wyszukiwanie ---

    def _open_search(self) -> None:
        self.search_bar.setVisible(True)
        self.search_input.setFocus()
        self.search_input.selectAll()

    def _close_search(self) -> None:
        self.search_bar.setVisible(False)
        if self.session:
            self.session.search_results.clear()
            self.session.search_pages.clear()
        self.search_status_lbl.setText("")
        self._render_current_page()

    def _do_search(self) -> None:
        if not self.session or not self.engine or not self.engine.is_open:
            return
        query = self.search_input.text().strip()
        self.session.search_results.clear()
        self.session.search_pages.clear()
        if not query:
            self.search_status_lbl.setText("")
            self._render_current_page()
            return
        hits = self.engine.search_text(query)
        total = 0
        for p_idx, rects in hits:
            self.session.search_results[p_idx] = rects
            self.session.search_pages.append(p_idx)
            total += len(rects)
        if not self.session.search_pages:
            self.search_status_lbl.setText("Brak wyników")
            self._render_current_page()
            return
        self.session.search_pos = 0
        self.search_status_lbl.setText(f"Znaleziono: {total} na {len(self.session.search_pages)} str.")
        self.session.current_page = self.session.search_pages[0]
        self._render_current_page()

    def _step_search(self, direction: int) -> None:
        if not self.session:
            return
        if not self.session.search_pages:
            self._do_search()
            return
        self.session.search_pos = (self.session.search_pos + direction) % len(self.session.search_pages)
        self.session.current_page = self.session.search_pages[self.session.search_pos]
        self._render_current_page()

    # --- Zarządzanie stronami ---

    def _show_thumb_menu(self, pos) -> None:
        if not self.session or not self.engine or not self.engine.is_open:
            return
        row = self.thumb_list.currentRow()
        if row < 0:
            return
        menu = QMenu(self)
        a_rot_r = menu.addAction("Obróć w prawo (90°)")
        a_rot_l = menu.addAction("Obróć w lewo (90°)")
        menu.addSeparator()
        a_up = menu.addAction("Przesuń stronę w górę")
        a_down = menu.addAction("Przesuń stronę w dół")
        menu.addSeparator()
        a_ext = menu.addAction("Zapisz tę stronę jako osobny PDF...")
        a_del = menu.addAction("Usuń stronę")

        chosen = menu.exec(self.thumb_list.mapToGlobal(pos))
        if chosen == a_rot_r:
            self.engine.rotate_page(row, 90)
            self._after_page_modified()
        elif chosen == a_rot_l:
            self.engine.rotate_page(row, -90)
            self._after_page_modified()
        elif chosen == a_up and row > 0:
            self.engine.move_page(row, row - 1)
            self.session.current_page = row - 1
            self._rebuild_thumbnails()
            self._render_current_page()
            self._update_controls_state()
        elif chosen == a_down and row < self.engine.page_count - 1:
            self.engine.move_page(row, row + 1)
            self.session.current_page = row + 1
            self._rebuild_thumbnails()
            self._render_current_page()
            self._update_controls_state()
        elif chosen == a_ext:
            out, _ = QFileDialog.getSaveFileName(self, "Zapisz stronę jako PDF", f"strona_{row + 1}.pdf", "PDF (*.pdf)")
            if out:
                self.engine.extract_pages([row], out)
                self.status_bar.showMessage(f"Wyodrębniono stronę {row + 1} do {out}", 4000)
        elif chosen == a_del:
            self._delete_page_at(row)

    def _rotate_current(self, deg: int) -> None:
        if not self.session or not self.engine or not self.engine.is_open:
            return
        self.engine.rotate_page(self.session.current_page, deg)
        self._after_page_modified()

    def _delete_current_page(self) -> None:
        if self.session and self.engine and self.engine.is_open:
            self._delete_page_at(self.session.current_page)

    def _delete_page_at(self, idx: int) -> None:
        if not self.session or not self.engine:
            return
        if self.engine.page_count <= 1:
            QMessageBox.warning(self, "Nie można usunąć", "Dokument musi mieć co najmniej jedną stronę.")
            return
        if self.engine.delete_page(idx):
            self.session.current_page = min(idx, self.engine.page_count - 1)
            self._rebuild_thumbnails()
            self._render_current_page()
            self._refresh_annotations_panel()
            self._update_controls_state()

    def _merge_pdf(self) -> None:
        if not self.session or not self.engine or not self.engine.is_open:
            return
        path, _ = QFileDialog.getOpenFileName(self, "Wybierz PDF do dołączenia", "", "Dokumenty PDF (*.pdf)")
        if not path:
            return
        try:
            added = self.engine.merge_pdf(path)
            self._rebuild_thumbnails()
            self._render_current_page()
            self._refresh_annotations_panel()
            self._update_controls_state()
            self.status_bar.showMessage(f"Dołączono {added} stron z {os.path.basename(path)}.", 4000)
        except Exception as exc:
            QMessageBox.critical(self, "Błąd łączenia", f"Nie udało się połączyć plików:\n{exc}")

    def _extract_pages(self) -> None:
        if not self.session or not self.engine or not self.engine.is_open:
            return
        spec, ok = QInputDialog.getText(
            self,
            "Wyodrębnij strony",
            f"Podaj numery lub zakresy stron (1–{self.engine.page_count}), np. 1-3, 5:",
            text=f"{self.session.current_page + 1}",
        )
        if not ok or not spec.strip():
            return
        indices: List[int] = []
        try:
            for part in spec.split(","):
                part = part.strip()
                if "-" in part:
                    a, b = part.split("-", 1)
                    for p in range(int(a), int(b) + 1):
                        if 1 <= p <= self.engine.page_count:
                            indices.append(p - 1)
                else:
                    p = int(part)
                    if 1 <= p <= self.engine.page_count:
                        indices.append(p - 1)
        except ValueError:
            QMessageBox.warning(self, "Nieprawidłowy zakres", "Wpisz poprawny zakres, np. 1-3, 5.")
            return
        if not indices:
            return
        out, _ = QFileDialog.getSaveFileName(self, "Zapisz wyodrębnione strony", "wyodrebnione.pdf", "PDF (*.pdf)")
        if out:
            self.engine.extract_pages(indices, out)
            self.status_bar.showMessage(f"Zapisano {len(indices)} stron do {out}.", 4000)

    # --- Drukowanie z podglądem na żywo ---

    def _print_pdf(self) -> None:
        if not self.session or not self.engine or not self.engine.is_open:
            return
        doc_title = os.path.basename(self.engine.file_path) if self.engine.file_path else "Dokument PDF"
        dlg = PdfPrintDialog(self.engine, self.session.current_page, doc_title=doc_title, parent=self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            self.status_bar.showMessage(f"Wysłano do druku ({dlg.printed_pages_count} str.).", 4000)

    # --- Automatyczne aktualizacje (GitHub Releases) ---

    def _check_for_updates(self, silent: bool = True) -> None:
        if self._update_check_worker and self._update_check_worker.isRunning():
            return
        if not silent:
            self.status_bar.showMessage("Sprawdzanie aktualizacji...", 3000)
        worker = UpdateCheckWorker(APP_VERSION, silent=silent)
        worker.update_available.connect(self._on_update_available)
        if not silent:
            worker.up_to_date.connect(
                lambda ver: QMessageBox.information(
                    self, "Aktualizacje", f"Używasz najnowszej wersji ({APP_NAME} {ver})."
                )
            )
            worker.check_failed.connect(
                lambda msg: QMessageBox.warning(self, "Aktualizacje", msg)
            )
        self._update_check_worker = worker
        worker.start()

    def _on_update_available(self, info: ReleaseInfo) -> None:
        notes_preview = f"\n\nCo nowego:\n{info.notes[:400]}" if info.notes else ""
        msg = (
            f"Dostępna jest nowa wersja: {APP_NAME} {info.version} "
            f"(obecna: {APP_VERSION}).{notes_preview}\n\n"
            "Czy chcesz pobrać i zainstalować aktualizację teraz?"
        )
        res = QMessageBox.question(
            self,
            "Dostępna aktualizacja",
            msg,
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if res != QMessageBox.StandardButton.Yes:
            return

        if not info.asset_url or not is_frozen():
            QDesktopServices.openUrl(QUrl(info.html_url or GITHUB_RELEASES_URL))
            if not is_frozen():
                QMessageBox.information(
                    self,
                    "Tryb źródłowy",
                    "Otwarto stronę wydania na GitHubie. Automatyczna podmiana plików działa w skompilowanej wersji .exe.",
                )
            return

        self._download_and_apply_update(info)

    def _download_and_apply_update(self, info: ReleaseInfo) -> None:
        assert info.asset_url and info.asset_name
        progress = QProgressDialog("Pobieranie aktualizacji...", "Anuluj", 0, 100, self)
        progress.setWindowTitle("Aktualizacja PDF Studio")
        progress.setWindowModality(Qt.WindowModality.WindowModal)
        progress.setAutoClose(True)
        progress.show()

        worker = UpdateDownloadWorker(info.asset_url, info.asset_name)
        worker.progress.connect(progress.setValue)

        def on_ready(path: str) -> None:
            progress.close()
            for sess in list(self.sessions):
                if not self._confirm_discard_session(sess):
                    return
            ok, msg = apply_downloaded_update(path)
            if ok:
                self.status_bar.showMessage(msg)
                QApplication.quit()
            else:
                QMessageBox.warning(self, "Aktualizacja", msg)

        def on_failed(err: str) -> None:
            progress.close()
            QMessageBox.critical(self, "Błąd aktualizacji", err)

        worker.download_ready.connect(on_ready)
        worker.download_failed.connect(on_failed)
        self._update_download_worker = worker
        worker.start()
