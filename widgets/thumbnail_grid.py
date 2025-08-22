from PySide6.QtWidgets import QWidget, QGridLayout, QApplication
from PySide6.QtCore import Qt
from PySide6.QtGui import QDragEnterEvent, QDragMoveEvent, QDropEvent
from PySide6.QtCore import QMimeData

from typing import List
from widgets.thumbnail_card import ThumbnailCard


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