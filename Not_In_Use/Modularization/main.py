import sys
from PySide6.QtWidgets import QApplication
from main_application import PDFManagerMain
from PySide6.QtGui import QIcon
import os



# ---------------------------
# Run
# ---------------------------
if __name__ == "__main__":
    app = QApplication(sys.argv)

    icon_path = os.path.join("resources", "icon", "icon.png")
    if os.path.exists(icon_path):
        app.setWindowIcon(QIcon(icon_path))

    window = PDFManagerMain()
    window.show()
    sys.exit(app.exec())
