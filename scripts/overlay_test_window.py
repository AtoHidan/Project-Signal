"""A plain external window for overlay lifecycle tests; never represented as a real game."""
from PySide6.QtCore import QTimer,Qt
from PySide6.QtWidgets import QApplication,QWidget,QVBoxLayout,QLabel
app=QApplication([]);window=QWidget();window.setWindowTitle('SIGNAL controlled overlay fixture')
window.setGeometry(40,40,900,650);window.setStyleSheet('background:#45678a;color:white;font-size:20px;')
layout=QVBoxLayout(window);text=QLabel('Controlled overlay fixture\nThis is not a real game or anti-cheat compatibility test.');text.setAlignment(Qt.AlignmentFlag.AlignCenter);layout.addWidget(text)
window.show();window.raise_();window.activateWindow();app.processEvents();print(int(window.winId()),flush=True);QTimer.singleShot(90000,app.quit);app.exec()
