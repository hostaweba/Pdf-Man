import sys
import os
import platform
import datetime
import json

from PySide6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QLineEdit,
    QScrollArea, QComboBox, QPushButton, QFileDialog,
    QInputDialog, QMenu, QMessageBox, QDialog, QListWidget, QListWidgetItem, QToolBar, QApplication
)
from PySide6.QtGui import QAction, QCursor, QMouseEvent
from PySide6.QtCore import Qt, QPoint, QEvent


from utils.os_helpers import try_set_window_acrylic, try_dwm_blur
from utils.migration import migrate_old_file_to_new
from utils.thumbnail_helpers import make_thumbnail, page_count, thumbnail_path_for
from widgets.thumbnail_grid import ThumbnailGrid
from widgets.thumbnail_card import ThumbnailCard
from utils.config import DATA_FILE, THUMB_DIR



# ---------------------------
# Main Application Window
# ---------------------------
class PDFManagerMain(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("PDF Manager")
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
