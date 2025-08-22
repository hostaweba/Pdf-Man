# pdf_manager_advanced.py
import sys
import os
import json
import hashlib
import ctypes
import platform
import datetime
from typing import List

from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QLineEdit,
    QScrollArea, QGridLayout, QFrame, QLabel, QFileDialog, QToolBar,
    QComboBox, QPushButton, QInputDialog, QMenu, QMessageBox, QDialog, QListWidget,
    QListWidgetItem
)
from PySide6.QtCore import (
    Qt, QSize, QEvent, QPoint, QMimeData, QPropertyAnimation, QEasingCurve
)
from PySide6.QtGui import (
    QPixmap, QCursor, QDrag, QIcon, QAction, QMouseEvent, QPainter, QColor,
    QPalette, QBrush
)

import fitz  # PyMuPDF


# ---------------------------
# Helpers: blur on Windows (best-effort)
# ---------------------------
def try_set_window_acrylic(hwnd_int: int) -> bool:
    """Try SetWindowCompositionAttribute acrylic (Windows 10/11)."""
    if platform.system() != "Windows":
        return False
    try:
        class ACCENT_POLICY(ctypes.Structure):
            _fields_ = [("AccentState", ctypes.c_int),
                        ("AccentFlags", ctypes.c_int),
                        ("GradientColor", ctypes.c_int),
                        ("AnimationId", ctypes.c_int)]
        class WINDOWCOMPOSITIONATTRIBDATA(ctypes.Structure):
            _fields_ = [("Attribute", ctypes.c_int),
                        ("Data", ctypes.c_void_p),
                        ("SizeOfData", ctypes.c_size_t)]
        ACCENT_ENABLE_ACRYLICBLURBEHIND = 4
        WCA_ACCENT_POLICY = 19
        accent = ACCENT_POLICY()
        accent.AccentState = ACCENT_ENABLE_ACRYLICBLURBEHIND
        accent.AccentFlags = 0x20 | 0x40
        # ARGB: alpha<<24 | B<<16 | G<<8 | R
        accent.GradientColor = 0x8A000000  # subtle dark tint
        data = WINDOWCOMPOSITIONATTRIBDATA()
        data.Attribute = WCA_ACCENT_POLICY
        data.SizeOfData = ctypes.sizeof(accent)
        data.Data = ctypes.addressof(accent)
        user = ctypes.windll.user32
        setwincomp = getattr(user, "SetWindowCompositionAttribute", None)
        if not setwincomp:
            return False
        setwincomp(hwnd_int, ctypes.byref(data))
        return True
    except Exception:
        return False

def try_dwm_blur(hwnd_int: int) -> bool:
    """Try DwmEnableBlurBehindWindow fallback (older Windows)."""
    if platform.system() != "Windows":
        return False
    try:
        class DWM_BLURBEHIND(ctypes.Structure):
            _fields_ = [("dwFlags", ctypes.c_uint),
                        ("fEnable", ctypes.c_bool),
                        ("hRgnBlur", ctypes.c_void_p),
                        ("fTransitionOnMaximized", ctypes.c_bool)]
        DWM_BB_ENABLE = 0x00000001
        bb = DWM_BLURBEHIND()
        bb.dwFlags = DWM_BB_ENABLE
        bb.fEnable = True
        bb.hRgnBlur = None
        ctypes.windll.dwmapi.DwmEnableBlurBehindWindow(hwnd_int, ctypes.byref(bb))
        return True
    except Exception:
        return False

# ---------------------------
# Data / thumbnails helpers
# ---------------------------
DATA_FILE = "pdfs.json"
THUMB_DIR = "thumbnails"
os.makedirs(THUMB_DIR, exist_ok=True)

def thumbnail_path_for(pdf_path: str) -> str:
    h = hashlib.md5(os.path.abspath(pdf_path).encode("utf-8")).hexdigest()
    return os.path.join(THUMB_DIR, f"{h}.png")

def make_thumbnail(pdf_path: str) -> str:
    tpath = thumbnail_path_for(pdf_path)
    if os.path.exists(tpath):
        return tpath
    try:
        doc = fitz.open(pdf_path)
        page = doc.load_page(0)
        mat = fitz.Matrix(2.0, 2.0)
        pix = page.get_pixmap(matrix=mat, alpha=False)
        pix.save(tpath)
        return tpath
    except Exception:
        return ""

def page_count(pdf_path: str) -> int:
    try:
        return fitz.open(pdf_path).page_count
    except Exception:
        return 0

# ---------------------------
# Migration: support older json formats
# ---------------------------
def migrate_old_file_to_new(path: str) -> dict:
    """
    If the data file is in old format (flat list of pdf objects or paths),
    convert to the new grouped structure:
    { "groups": {"Default": [ ... ] }, "active_group": "Default" }
    """
    try:
        with open(path, "r", encoding="utf-8") as f:
            raw = json.load(f)
    except Exception:
        return {"groups": {"Default": []}, "active_group": "Default"}
    # If already has groups -> return as is
    if isinstance(raw, dict) and "groups" in raw:
        return raw
    # If it's a list:
    if isinstance(raw, list):
        new = {"groups": {"Default": []}, "active_group": "Default"}
        for entry in raw:
            # entry can be string path or dict with name/path
            if isinstance(entry, str):
                p = entry
                if os.path.exists(p):
                    new["groups"]["Default"].append({
                        "name": os.path.basename(p),
                        "path": os.path.abspath(p),
                        "thumbnail": thumbnail_path_for(p),
                        "pages": page_count(p),
                        "tags": [],
                        "date_added": datetime.datetime.now().isoformat()
                    })
            elif isinstance(entry, dict):
                p = entry.get("path") or entry.get("file") or ""
                if p and os.path.exists(p):
                    item = {
                        "name": entry.get("name", os.path.basename(p)),
                        "path": os.path.abspath(p),
                        "thumbnail": entry.get("thumbnail", thumbnail_path_for(p)),
                        "pages": entry.get("pages", page_count(p)),
                        "tags": entry.get("tags", []),
                        "date_added": entry.get("date_added", datetime.datetime.now().isoformat())
                    }
                    new["groups"]["Default"].append(item)
        return new
    # Unknown type -> fallback
    return {"groups": {"Default": []}, "active_group": "Default"}

# ---------------------------
# UI: ThumbnailCard (widget representing one PDF)
# ---------------------------
class ThumbnailCard(QFrame):
    def __init__(self, pdf_obj: dict, parent=None):
        super().__init__(parent)
        self.pdf = pdf_obj
        self.setObjectName("thumb_card")
        self.setFixedSize(QSize(180, 260))
        self.setAcceptDrops(False)
        self._selected = False
        self._build_ui()
        self._install_hover_effects()

    def _build_ui(self):
        self.setStyleSheet("""
            QFrame#thumb_card {
                background-color: rgba(40,40,40,220);
                border-radius: 8px;
                border: 2px solid rgba(0,0,0,0);
            }
            QFrame#thumb_card[selected='true'] {
                border: 2px solid #4ea8ff;
            }
        """)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(6)

        self.img_lbl = QLabel()
        self.img_lbl.setFixedSize(164, 160)
        self.img_lbl.setAlignment(Qt.AlignCenter)
        pix_path = self.pdf.get("thumbnail", "")
        if pix_path and os.path.exists(pix_path):
            pix = QPixmap(pix_path)
            pix = pix.scaled(self.img_lbl.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation)
            self.img_lbl.setPixmap(pix)
        else:
            self.img_lbl.setText("No preview")
            self.img_lbl.setStyleSheet("color: #999;")
        layout.addWidget(self.img_lbl)

        self.tags_lbl = QLabel(", ".join(self.pdf.get("tags", [])) if self.pdf.get("tags") else "(no tags)")
        self.tags_lbl.setAlignment(Qt.AlignCenter)
        self.tags_lbl.setStyleSheet("color: #cfcfcf; font-size: 9pt;")
        layout.addWidget(self.tags_lbl)

        self.name_lbl = QLabel(self.pdf.get("name", ""))
        self.name_lbl.setAlignment(Qt.AlignCenter)
        self.name_lbl.setWordWrap(True)
        self.name_lbl.setMaximumHeight(40)
        self.name_lbl.setStyleSheet("color: white;")
        layout.addWidget(self.name_lbl)

        self.setToolTip(self.pdf.get("name", self.pdf.get("path", "")))

    # selection helpers
    def set_selected(self, sel: bool):
        self._selected = sel
        self.setProperty("selected", "true" if sel else "false")
        self.style().unpolish(self)
        self.style().polish(self)

    def is_selected(self) -> bool:
        return self._selected

    # Hover effect using property animation and simple shadow via stylesheet changes
    def _install_hover_effects(self):
        self.anim = QPropertyAnimation(self, b"geometry")
        self.anim.setDuration(120)
        self.anim.setEasingCurve(QEasingCurve.OutCubic)
        # shadow effect achieved by slight scaling via geometry animation is simpler cross-platform

    # mouse events for selection / dragging
    def mousePressEvent(self, event: QMouseEvent):
        if event.button() == Qt.LeftButton:
            modifiers = QApplication.keyboardModifiers()
            parent = self.parentWidget()
            # selection handled by parent grid
            # but we still start possible drag if moved
            self._drag_start_pos = event.pos()
            event.accept()
        elif event.button() == Qt.RightButton:
            # right-click handled by parent via context menu; just pass
            event.accept()
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent):
        if event.buttons() & Qt.LeftButton:
            dist = (event.pos() - getattr(self, "_drag_start_pos", event.pos())).manhattanLength()
            if dist > QApplication.startDragDistance():
                # start drag
                drag = QDrag(self)
                mime = QMimeData()
                # carry the PDF path as identifier
                mime.setData("application/x-pdfcard", self.pdf.get("path", "").encode("utf-8"))
                drag.setMimeData(mime)
                pix = self.grab()  # visual drag pixmap
                drag.setPixmap(pix.scaled(120, 120, Qt.KeepAspectRatio, Qt.SmoothTransformation))
                drag.exec(Qt.MoveAction)
        super().mouseMoveEvent(event)

# ---------------------------
# ThumbnailGrid (widget that accepts drops and manages selection)
# ---------------------------
class ThumbnailGrid(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.grid = QGridLayout(self)
        self.grid.setContentsMargins(8, 8, 8, 8)
        self.grid.setHorizontalSpacing(16)
        self.grid.setVerticalSpacing(16)
        self.cards: List[ThumbnailCard] = []
        self.setAcceptDrops(True)
        self._selected_cards: List[ThumbnailCard] = []

    def clear(self):
        while self.grid.count():
            item = self.grid.takeAt(0)
            w = item.widget()
            if w:
                w.setParent(None)
        self.cards.clear()
        self._selected_cards.clear()

    def add_card(self, card: ThumbnailCard, row: int, col: int):
        self.cards.append(card)
        self.grid.addWidget(card, row, col)

    def set_cards(self, cards: List[ThumbnailCard], columns: int):
        self.clear()
        row = col = 0
        for c in cards:
            self.add_card(c, row, col)
            col += 1
            if col >= columns:
                col = 0
                row += 1

    def mousePressEvent(self, event):
        # clicking on empty area clears selection
        if event.button() == Qt.LeftButton:
            mods = QApplication.keyboardModifiers()
            if not (mods & Qt.ControlModifier):
                self.clear_selection()
        super().mousePressEvent(event)

    def clear_selection(self):
        for c in self._selected_cards:
            c.set_selected(False)
        self._selected_cards.clear()

    def toggle_card_selection(self, card: ThumbnailCard, extend=False):
        if extend:
            # shift-click not implemented here; UI will handle
            pass
        if card.is_selected():
            card.set_selected(False)
            if card in self._selected_cards:
                self._selected_cards.remove(card)
        else:
            card.set_selected(True)
            self._selected_cards.append(card)

    def select_range(self, start_card: ThumbnailCard, end_card: ThumbnailCard):
        # simple index-based range selection
        if start_card not in self.cards or end_card not in self.cards:
            return
        i1 = self.cards.index(start_card)
        i2 = self.cards.index(end_card)
        if i1 > i2:
            i1, i2 = i2, i1
        self.clear_selection()
        for i in range(i1, i2 + 1):
            c = self.cards[i]
            c.set_selected(True)
            self._selected_cards.append(c)

    def get_selected_cards(self) -> List[ThumbnailCard]:
        return list(self._selected_cards)

    # Drag-and-drop to reorder: accept mime with application/x-pdfcard
    def dragEnterEvent(self, event):
        if event.mimeData().hasFormat("application/x-pdfcard"):
            event.acceptProposedAction()
        else:
            event.ignore()

    def dragMoveEvent(self, event):
        if event.mimeData().hasFormat("application/x-pdfcard"):
            event.acceptProposedAction()
        else:
            event.ignore()

    def dropEvent(self, event):
        # determine drop position to insert card
        if not event.mimeData().hasFormat("application/x-pdfcard"):
            event.ignore()
            return
        data = bytes(event.mimeData().data("application/x-pdfcard")).decode("utf-8")
        source_path = data
        # compute index by childAt
        pos = event.position().toPoint() if hasattr(event, "position") else event.pos()
        target_item = self.childAt(pos)
        insert_index = len(self.cards)
        if target_item:
            # find which card widget this corresponds to
            parent = target_item
            # walk up to the card if needed
            while parent and not isinstance(parent, ThumbnailCard):
                parent = parent.parentWidget()
            if isinstance(parent, ThumbnailCard) and parent in self.cards:
                insert_index = self.cards.index(parent)
        # signal to parent (main window) to reorder underlying data
        mw = self.window()
        if hasattr(mw, "_on_card_dropped"):
            mw._on_card_dropped(source_path, insert_index)
            event.acceptProposedAction()
        else:
            event.ignore()

# ---------------------------
# Main Application Window
# ---------------------------
class PDFManagerMain(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("PDF Manager — Advanced")
        self.resize(1400, 860)
        self.setWindowFlags(Qt.Window)
        self.setAttribute(Qt.WA_TranslucentBackground, True)

        # data structure
        self.data = {"groups": {}, "active_group": None}
        self._ensure_default()
        self._load_or_migrate()

        # UI
        self._build_ui()
        self._try_enable_blur()
        self.refresh_grid()

        # Accept drops (files)
        self.setAcceptDrops(True)

        # status
        self.statusBar().showMessage("Ready")

    # ---------------------
    # Data helpers
    # ---------------------
    def _ensure_default(self):
        if "groups" not in self.data:
            self.data["groups"] = {}
        if not self.data["groups"]:
            self.data["groups"]["Default"] = []
            self.data["active_group"] = "Default"

    def _load_or_migrate(self):
        if not os.path.exists(DATA_FILE):
            # nothing to load
            self._ensure_default()
            return
        try:
            with open(DATA_FILE, "r", encoding="utf-8") as f:
                raw = json.load(f)
            # If already new format
            if isinstance(raw, dict) and "groups" in raw:
                self.data = raw
            else:
                # do migration
                self.data = migrate_old_file_to_new(DATA_FILE)
            # normalize each item
            for g, items in list(self.data["groups"].items()):
                norm = []
                for it in items:
                    it.setdefault("tags", [])
                    it.setdefault("thumbnail", thumbnail_path_for(it.get("path", "")) if it.get("path") else "")
                    it.setdefault("pages", page_count(it.get("path", "")) if it.get("path") else 0)
                    it.setdefault("date_added", it.get("date_added", datetime.datetime.now().isoformat()))
                    norm.append(it)
                self.data["groups"][g] = norm
            if not self.data.get("active_group") or self.data["active_group"] not in self.data["groups"]:
                self.data["active_group"] = next(iter(self.data["groups"].keys()))
        except Exception:
            # fallback
            self.data = {"groups": {"Default": []}, "active_group": "Default"}
        self._ensure_default()

    def save_data(self):
        try:
            with open(DATA_FILE, "w", encoding="utf-8") as f:
                json.dump(self.data, f, indent=2, ensure_ascii=False)
        except Exception as e:
            self.statusBar().showMessage(f"Save failed: {e}", 5000)

    # ---------------------
    # UI build
    # ---------------------
    def _build_ui(self):
        central = QWidget()
        self.setCentralWidget(central)
        vlayout = QVBoxLayout(central)
        vlayout.setContentsMargins(12, 12, 12, 12)
        vlayout.setSpacing(8)

        # Top bar
        top = QHBoxLayout()
        top.setSpacing(6)
        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText("Search name, tags, pages...")
        self.search_edit.textChanged.connect(self.refresh_grid)
        top.addWidget(self.search_edit, stretch=4)

        # Group combo
        self.group_combo = QComboBox()
        self._refresh_group_combo()
        self.group_combo.currentTextChanged.connect(self._on_group_change)
        top.addWidget(self.group_combo, stretch=1)

        # Group buttons
        btn_create = QPushButton("Create Group")
        btn_create.clicked.connect(self.create_group)
        top.addWidget(btn_create)
        btn_delgrp = QPushButton("Delete Group")
        btn_delgrp.clicked.connect(self.delete_group)
        top.addWidget(btn_delgrp)

        # Add / bulk buttons
        btn_add = QPushButton("Add PDFs")
        btn_add.clicked.connect(self.add_pdfs)
        top.addWidget(btn_add)
        btn_bulk_delete = QPushButton("Delete Selected")
        btn_bulk_delete.clicked.connect(self.bulk_delete_selected)
        top.addWidget(btn_bulk_delete)
        btn_bulk_move = QPushButton("Move Selected")
        btn_bulk_move.clicked.connect(self.bulk_move_selected)
        top.addWidget(btn_bulk_move)
        btn_bulk_tag = QPushButton("Tag Selected")
        btn_bulk_tag.clicked.connect(self.bulk_tag_selected)
        top.addWidget(btn_bulk_tag)

        vlayout.addLayout(top)

        # toolbar placeholder
        toolbar = QToolBar()
        vlayout.addWidget(toolbar)

        # Grid area
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.grid_widget = ThumbnailGrid()
        self.scroll.setWidget(self.grid_widget)
        vlayout.addWidget(self.scroll)

        # connect a handler for drop reorder
        # main window exposes method _on_card_dropped used by ThumbnailGrid.dropEvent

    # ---------------------
    # Group functions
    # ---------------------
    def _refresh_group_combo(self):
        if not hasattr(self, "group_combo"):
            return
        self.group_combo.blockSignals(True)
        self.group_combo.clear()
        for g in self.data["groups"].keys():
            self.group_combo.addItem(g)
        active = self.data.get("active_group", next(iter(self.data["groups"].keys())))
        idx = max(0, list(self.data["groups"].keys()).index(active))
        self.group_combo.setCurrentIndex(idx)
        self.group_combo.blockSignals(False)

    def _on_group_change(self, name):
        if name in self.data["groups"]:
            self.data["active_group"] = name
            self.refresh_grid()

    def create_group(self):
        name, ok = QInputDialog.getText(self, "New Group", "Group name:")
        if not ok or not name:
            return
        name = name.strip()
        if not name:
            return
        if name in self.data["groups"]:
            QMessageBox.warning(self, "Exists", "Group already exists.")
            return
        self.data["groups"][name] = []
        self.data["active_group"] = name
        # optionally add files
        files, _ = QFileDialog.getOpenFileNames(self, "Add files to new group (optional)", "", "PDF Files (*.pdf)")
        for p in files:
            self._add_pdf_to_group(p, name)
        self._refresh_group_combo()
        self.save_data()
        self.refresh_grid()

    def delete_group(self):
        g = self.data.get("active_group")
        if not g or g == "Default":
            QMessageBox.warning(self, "Can't delete", "Default group cannot be deleted.")
            return
        res = QMessageBox.question(self, "Delete Group", f"Delete group '{g}'? Move its PDFs to Default?")
        if res != QMessageBox.Yes:
            return
        items = self.data["groups"].pop(g, [])
        self.data["groups"].setdefault("Default", []).extend(items)
        self.data["active_group"] = "Default"
        self._refresh_group_combo()
        self.save_data()
        self.refresh_grid()

    # ---------------------
    # Add / remove PDFs
    # ---------------------
    def add_pdfs(self):
        files, _ = QFileDialog.getOpenFileNames(self, "Select PDFs", "", "PDF Files (*.pdf)")
        for p in files:
            self._add_pdf_to_group(p, self.data["active_group"])
        self.save_data()
        self.refresh_grid()

    def _add_pdf_to_group(self, path, group_name):
        if not path or not os.path.exists(path):
            return
        group = self.data["groups"].setdefault(group_name, [])
        abs_path = os.path.abspath(path)
        # Avoid duplicates in the same group
        if any(it.get("path") == abs_path for it in group):
            return
        thumb = make_thumbnail(abs_path)
        item = {
            "name": os.path.basename(abs_path),
            "path": abs_path,
            "thumbnail": thumb,
            "pages": page_count(abs_path),
            "tags": [],
            "date_added": datetime.datetime.now().isoformat()
        }
        group.append(item)

    def remove_pdf_from_group(self, pdf_obj, group_name=None):
        g = group_name or self.data.get("active_group")
        items = self.data["groups"].get(g, [])
        if pdf_obj in items:
            items.remove(pdf_obj)
            self.save_data()
            self.refresh_grid()

    # ---------------------
    # Drag from file system to app
    # ---------------------
    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event):
        urls = event.mimeData().urls()
        added = 0
        for u in urls:
            path = u.toLocalFile()
            if path.lower().endswith(".pdf"):
                self._add_pdf_to_group(path, self.data["active_group"])
                added += 1
        if added:
            self.save_data()
            self.refresh_grid()

    # ---------------------
    # Reorder handling (ThumbnailGrid drop callback)
    # ---------------------
    def _on_card_dropped(self, source_path: str, insert_index: int):
        """Move the PDF with source_path to insert_index in the active group."""
        g = self.data["active_group"]
        items = self.data["groups"].get(g, [])
        # find the object
        src_obj = None
        for it in items:
            if os.path.abspath(it.get("path","")) == os.path.abspath(source_path):
                src_obj = it
                break
        if not src_obj:
            return
        items.remove(src_obj)
        insert_index = max(0, min(len(items), insert_index))
        items.insert(insert_index, src_obj)
        self.save_data()
        self.refresh_grid()

    # ---------------------
    # Grid render + selection logic
    # ---------------------
    def refresh_grid(self):
        # Clear previous cards
        self.grid_widget.clear()

        active = self.data.get("active_group")
        if not active:
            return
        items = list(self.data["groups"].get(active, []))

        # filter by search
        q = self.search_edit.text().strip().lower()
        if q:
            def matches(it):
                if q in it.get("name","").lower(): return True
                if any(q in t.lower() for t in it.get("tags", [])): return True
                if q.isdigit() and int(q) == it.get("pages", 0): return True
                return False
            items = [it for it in items if matches(it)]

        # determine columns based on window width
        available_w = max(400, self.width() - 300)
        thumb_box_w = 180
        spacing = self.grid_widget.grid.horizontalSpacing() or 16
        columns = max(1, available_w // (thumb_box_w + spacing))
        columns = max(1, min(8, columns))

        cards = []
        # create ThumbnailCard instances
        for it in items:
            c = ThumbnailCard(it, parent=self.grid_widget)
            # connect selection behavior:
            c.mousePressEvent = self._make_card_mouse_handler(c)
            cards.append(c)

        # set into grid
        self.grid_widget.set_cards(cards, columns)

    def _make_card_mouse_handler(self, card: ThumbnailCard):
        # returns a function to handle mouse clicks on a card with selection & drag behavior
        def handler(event: QMouseEvent):
            mods = QApplication.keyboardModifiers()
            if event.button() == Qt.LeftButton:
                if mods & Qt.ControlModifier:
                    # toggle selection
                    self.grid_widget.toggle_card_selection(card)
                elif mods & Qt.ShiftModifier:
                    # range selection: if some selected exist, take last selected as start
                    sel = self.grid_widget.get_selected_cards()
                    if sel:
                        last = sel[-1]
                        self.grid_widget.select_range(last, card)
                    else:
                        self.grid_widget.toggle_card_selection(card)
                else:
                    # clear others and select this one
                    self.grid_widget.clear_selection()
                    self.grid_widget.toggle_card_selection(card)
                # open on double-click
                if event.type() == QEvent.MouseButtonDblClick:
                    self.open_pdf(card.pdf)
            elif event.button() == Qt.RightButton:
                # context menu
                self._show_card_context(card, QCursor.pos())
        return handler

    def _show_card_context(self, card: ThumbnailCard, global_pos: QPoint):
        pdf = card.pdf
        menu = QMenu()
        open_a = QAction("Open", self)
        open_a.triggered.connect(lambda: self.open_pdf(pdf))
        menu.addAction(open_a)

        del_a = QAction("Delete (from group)", self)
        del_a.triggered.connect(lambda: self.remove_pdf_from_group(pdf, self.data["active_group"]))
        menu.addAction(del_a)

        move_menu = QMenu("Move to group", menu)
        for g in self.data["groups"].keys():
            if g == self.data["active_group"]:
                continue
            act = QAction(g, self)
            act.triggered.connect(lambda checked=False, gn=g, p=pdf: self._move_pdf_to_group(p, gn))
            move_menu.addAction(act)
        menu.addMenu(move_menu)

        tag_a = QAction("Add Tag...", self)
        tag_a.triggered.connect(lambda: self._add_tag_dialog(pdf))
        menu.addAction(tag_a)

        meta_a = QAction("Metadata", self)
        meta_a.triggered.connect(lambda: self._view_metadata(pdf))
        menu.addAction(meta_a)

        menu.exec(global_pos)

    def _move_pdf_to_group(self, pdf_obj, dest_group):
        src = self.data["active_group"]
        if pdf_obj in self.data["groups"].get(src, []):
            self.data["groups"][src].remove(pdf_obj)
        self.data["groups"].setdefault(dest_group, []).append(pdf_obj)
        self.save_data()
        self.refresh_grid()

    def _add_tag_dialog(self, pdf_obj):
        text, ok = QInputDialog.getText(self, "Add Tag", "Tag:")
        if ok and text:
            t = text.strip()
            if t and t not in pdf_obj.setdefault("tags", []):
                pdf_obj["tags"].append(t)
                self.save_data()
                self.refresh_grid()

    def _view_metadata(self, pdf_obj):
        lines = [
            f"Name: {pdf_obj.get('name')}",
            f"Path: {pdf_obj.get('path')}",
            f"Pages: {pdf_obj.get('pages')}",
            f"Tags: {', '.join(pdf_obj.get('tags', []))}",
            f"Date added: {pdf_obj.get('date_added')}",
        ]
        QMessageBox.information(self, "Metadata", "\n".join(lines))

    # ---------------------
    # Bulk operations
    # ---------------------
    def _get_selected_pdf_objs(self) -> list[dict]:
        sel_cards = self.grid_widget.get_selected_cards()
        return [c.pdf for c in sel_cards]

    def bulk_delete_selected(self):
        selected = self._get_selected_pdf_objs()
        if not selected:
            QMessageBox.information(self, "No selection", "No items selected.")
            return
        ok = QMessageBox.question(self, "Delete selected", f"Remove {len(selected)} items from group?")
        if ok != QMessageBox.Yes:
            return
        for p in selected:
            self.remove_pdf_from_group(p, self.data["active_group"])
        self.save_data()
        self.refresh_grid()

    def bulk_move_selected(self):
        selected = self._get_selected_pdf_objs()
        if not selected:
            QMessageBox.information(self, "No selection", "No items selected.")
            return
        groups = list(self.data["groups"].keys())
        groups.remove(self.data["active_group"])
        if not groups:
            QMessageBox.information(self, "No other group", "No other groups to move to. Create one first.")
            return
        dlg = QDialog(self)
        dlg.setWindowTitle("Move to group")
        dlg.setModal(True)
        layout = QVBoxLayout(dlg)
        listw = QListWidget()
        for g in groups:
            QListWidgetItem(g, listw)
        layout.addWidget(listw)
        okbtn = QPushButton("Move")
        okbtn.clicked.connect(dlg.accept)
        layout.addWidget(okbtn)
        if dlg.exec() == QDialog.Accepted:
            sel = listw.currentItem()
            if sel:
                target = sel.text()
                for p in selected:
                    self._move_pdf_to_group(p, target)
                self.save_data()
                self.refresh_grid()

    def bulk_tag_selected(self):
        selected = self._get_selected_pdf_objs()
        if not selected:
            QMessageBox.information(self, "No selection", "No items selected.")
            return
        text, ok = QInputDialog.getText(self, "Add Tag", "Tag to add to selected:")
        if not ok or not text:
            return
        for p in selected:
            if text not in p.setdefault("tags", []):
                p["tags"].append(text)
        self.save_data()
        self.refresh_grid()

    # ---------------------
    # Open PDF
    # ---------------------
    def open_pdf(self, pdf_obj):
        p = pdf_obj.get("path")
        if not p or not os.path.exists(p):
            QMessageBox.warning(self, "Missing file", f"File not found: {p}")
            return
        if platform.system() == "Windows":
            os.startfile(p)
        elif platform.system() == "Darwin":
            os.system(f'open "{p}"')
        else:
            os.system(f'xdg-open "{p}"')

    # ---------------------
    # Windows blur attempt with fallback
    # ---------------------
    def _try_enable_blur(self):
        try:
            if platform.system() == "Windows":
                hwnd = int(self.winId())
                ok = try_set_window_acrylic(hwnd)
                if not ok:
                    ok = try_dwm_blur(hwnd)
                if not ok:
                    # fallback to semi-transparent stylesheet
                    self.setStyleSheet("QMainWindow { background-color: rgba(24,24,24,220); }")
                else:
                    # transparent background to let blur show
                    self.setStyleSheet("QMainWindow { background: transparent; }")
            else:
                # non-windows fallback
                self.setStyleSheet("QMainWindow { background-color: rgba(24,24,24,220); }")
        except Exception:
            self.setStyleSheet("QMainWindow { background-color: rgba(24,24,24,220); }")

# ---------------------------
# Run
# ---------------------------
if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = PDFManagerMain()
    window.show()
    sys.exit(app.exec())
