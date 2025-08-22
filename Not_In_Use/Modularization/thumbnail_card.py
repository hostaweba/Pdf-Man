import os
from PySide6.QtWidgets import QFrame, QVBoxLayout, QLabel, QApplication
from PySide6.QtCore import Qt, QSize, QEvent, QPropertyAnimation, QEasingCurve, QMimeData
from PySide6.QtGui import QPixmap, QMouseEvent, QDrag, QCursor
from thumbnail_helpers import make_thumbnail

#from PySide6.QtCore import QMimeData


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