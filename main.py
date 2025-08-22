import sys
import os
from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QIcon
from app.main_application import PDFManagerMain

# ---------------------------
# Run
# ---------------------------
if __name__ == "__main__":

    app = QApplication(sys.argv)

    # Set global app icon
    icon_path = os.path.join("resources", "icon", "icon.png")
    if os.path.exists(icon_path):
        app.setWindowIcon(QIcon(icon_path))

    # Load stylesheet
    style_path = os.path.join("resources", "style.qss")
    if os.path.exists(style_path):
        with open(style_path, "r", encoding="utf-8") as f:
            app.setStyleSheet(f.read())

    window = PDFManagerMain()
    window.show()
    sys.exit(app.exec())

