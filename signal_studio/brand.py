"""Scalable SIGNAL artwork and the bundled OFL Inter family."""
from pathlib import Path

ASSETS=Path(__file__).parent/'assets'


def install(app):
    from PySide6.QtGui import QFontDatabase,QFont,QIcon
    QFontDatabase.addApplicationFont(str(ASSETS/'Inter.ttf'))
    font=QFont('Inter',10)
    app.setFont(font)
    app.setWindowIcon(QIcon(str(ASSETS/'signal-mark.svg')))


def icon():
    from PySide6.QtGui import QIcon
    return QIcon(str(ASSETS/'signal-mark.svg'))
