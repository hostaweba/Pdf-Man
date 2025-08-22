import os
from PySide6.QtWidgets import QFrame, QVBoxLayout, QLabel, QApplication, QGraphicsDropShadowEffect
from PySide6.QtCore import Qt, QSize, QPropertyAnimation, QEasingCurve, QMimeData
from PySide6.QtGui import QPixmap, QMouseEvent, QDrag, QColor

class ThumbnailCard(QFrame):
    MAX_SIZE = QSize(220, 260)  # maximum card size
    MIN_SIZE = QSize(160, 160)  # minimum card size

    def __init__(self, pdf_obj: dict, parent=None):
        super().__init__(parent)
        self.pdf = pdf_obj
        self.setObjectName("thumb_card")
        self.setAcceptDrops(False)
        self._selected = False
        self._drag_start_pos = None

        self._build_ui()
        self._install_hover_effects()

    def _build_ui(self):
        # modern dark card styling
        self.setStyleSheet("""
            QFrame#thumb_card {
                background-color: rgba(45, 45, 50, 220);
                border-radius: 12px;
                border: 1px solid rgba(255, 255, 255, 10);
            }
            QFrame#thumb_card[selected='true'] {
                border: 2px solid rgba(200, 180, 255, 150);
                background-color: rgba(55, 50, 65, 230);
            }
            QFrame#thumb_card:hover {
                border: 1px solid rgba(200, 200, 200, 50);
            }
        """)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.setSpacing(4)

        # load thumbnail
        pix_path = self.pdf.get("thumbnail", "")
        pix = None
        if pix_path and os.path.exists(pix_path):
            pix = QPixmap(pix_path)

        # determine card size based on thumbnail aspect ratio
        if pix:
            aspect_ratio = pix.width() / pix.height()
            if aspect_ratio > 1:  # landscape
                card_width = self.MAX_SIZE.width()
                card_height = int(card_width / aspect_ratio)
            else:  # portrait
                card_height = self.MAX_SIZE.height()
                card_width = int(card_height * aspect_ratio)
            self.setFixedSize(QSize(card_width, card_height))
        else:
            self.setFixedSize(self.MIN_SIZE)

        # thumbnail label
        self.img_lbl = QLabel()
        self.img_lbl.setAlignment(Qt.AlignCenter)

        if pix:
            scaled_pix = pix.scaled(self.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation)
            self.img_lbl.setPixmap(scaled_pix)
        else:
            self.img_lbl.setText("No preview")
            self.img_lbl.setStyleSheet("color: #999; font-size: 10pt;")

        layout.addWidget(self.img_lbl, alignment=Qt.AlignCenter)

        # display tags as the card name
        display_name = ", ".join(self.pdf.get("tags", [])) if self.pdf.get("tags") else "(no tags)"
        self.name_lbl = QLabel(display_name)
        self.name_lbl.setAlignment(Qt.AlignCenter)
        self.name_lbl.setWordWrap(True)
        self.name_lbl.setMaximumHeight(30)
        self.name_lbl.setStyleSheet("color: #e0dfff; font-weight: 600; font-size: 9pt;")
        layout.addWidget(self.name_lbl)

        # tooltip shows filename
        filename = os.path.basename(self.pdf.get("path", ""))
        self.setToolTip(filename)

    def set_selected(self, sel: bool):
        self._selected = sel
        self.setProperty("selected", "true" if sel else "false")
        self.style().unpolish(self)
        self.style().polish(self)

        if sel:
            shadow = QGraphicsDropShadowEffect(self)
            shadow.setBlurRadius(10)
            shadow.setXOffset(0)
            shadow.setYOffset(0)
            shadow.setColor(QColor(150, 130, 200, 100))
            self.setGraphicsEffect(shadow)
        else:
            self.setGraphicsEffect(None)

    def is_selected(self) -> bool:
        return self._selected

    def _install_hover_effects(self):
        self.anim = QPropertyAnimation(self, b"geometry")
        self.anim.setDuration(120)
        self.anim.setEasingCurve(QEasingCurve.OutCubic)

    def mousePressEvent(self, event: QMouseEvent):
        if event.button() == Qt.LeftButton:
            self._drag_start_pos = event.pos()
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent):
        if event.buttons() & Qt.LeftButton and self._drag_start_pos:
            dist = (event.pos() - self._drag_start_pos).manhattanLength()
            if dist > QApplication.startDragDistance():
                drag = QDrag(self)
                mime = QMimeData()
                mime.setData("application/x-pdfcard", self.pdf.get("path", "").encode("utf-8"))
                drag.setMimeData(mime)
                pix = self.grab()
                drag.setPixmap(pix.scaled(120, 120, Qt.KeepAspectRatio, Qt.SmoothTransformation))
                drag.exec(Qt.MoveAction)
        super().mouseMoveEvent(event)
