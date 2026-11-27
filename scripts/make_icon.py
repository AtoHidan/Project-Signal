from pathlib import Path
import os
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QImage,QPainter
from PySide6.QtSvg import QSvgRenderer
from PIL import Image
app=QApplication([])
root=Path(__file__).resolve().parents[1]
asset=root/'signal_studio/assets'
image=QImage(256,256,QImage.Format.Format_ARGB32);image.fill(0)
painter=QPainter(image);QSvgRenderer(str(asset/'signal-mark.svg')).render(painter);painter.end()
image.save(str(asset/'signal-mark.png'))
Image.open(asset/'signal-mark.png').save(asset/'signal.ico',sizes=[(16,16),(24,24),(32,32),(48,48),(64,64),(128,128),(256,256)])
