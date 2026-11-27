"""Image-first native library cards; all labels and thumbnails come from real media."""
from PySide6.QtCore import Qt,QRect,QEvent,QSize
from PySide6.QtGui import QPainter,QColor,QPainterPath,QFont,QLinearGradient,QPixmap
from PySide6.QtWidgets import QStyledItemDelegate,QStyle


class MediaCards(QStyledItemDelegate):
    def __init__(self,view,compact=False):super().__init__(view);self.view=view;self.compact=compact
    def paint(self,painter,option,index):
        painter.save();painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect=option.rect.adjusted(3,3,-3,-3);selected=bool(option.state&QStyle.StateFlag.State_Selected)
        gradient=QLinearGradient(rect.topLeft(),rect.bottomLeft());gradient.setColorAt(0,QColor('#2b2934'));gradient.setColorAt(1,QColor('#1a1920'))
        painter.setBrush(gradient);painter.setPen(QColor('#bd7ef1' if selected else '#48414e'));painter.drawRoundedRect(rect,10,10)
        title,_,detail=(index.data(Qt.ItemDataRole.DisplayRole) or '').partition('\n')
        image_rect=QRect(rect.left()+1,rect.top()+1,rect.width()-2,round((rect.width()-2)*9/16))
        path=QPainterPath();path.addRoundedRect(rect,10,10);painter.setClipPath(path)
        pix=index.data(Qt.ItemDataRole.DecorationRole).pixmap(QSize(600,400)) if index.data(Qt.ItemDataRole.DecorationRole) else QPixmap()
        if not pix.isNull():
            scaled=pix.scaled(image_rect.size(),Qt.AspectRatioMode.KeepAspectRatioByExpanding,Qt.TransformationMode.SmoothTransformation)
            painter.drawPixmap(image_rect.left()+(image_rect.width()-scaled.width())//2,image_rect.top()+(image_rect.height()-scaled.height())//2,scaled)
        else:
            painter.fillRect(image_rect,QColor('#121116'));painter.setPen(QColor('#aaa0b7'));painter.drawText(image_rect,Qt.AlignmentFlag.AlignCenter,'File unavailable' if 'unavailable' in detail.lower() else 'Preview pending')
        painter.setClipping(False);painter.setPen(QColor('#f0eaf6'));font=QFont('Inter',9 if self.compact else 10);font.setWeight(QFont.Weight.DemiBold);painter.setFont(font)
        area=QRect(rect.left()+10,image_rect.bottom()+(5 if self.compact else 9),rect.width()-(20 if self.compact else 40),18 if self.compact else 22)
        painter.drawText(area,Qt.AlignmentFlag.AlignVCenter,painter.fontMetrics().elidedText(title,Qt.TextElideMode.ElideRight,area.width()))
        painter.setPen(QColor('#aba1ba'));font.setPointSize(8 if self.compact else 9);font.setWeight(QFont.Weight.Normal);painter.setFont(font)
        area=QRect(rect.left()+10,image_rect.bottom()+(24 if self.compact else 33),rect.width()-20,17 if self.compact else 20);painter.drawText(area,Qt.AlignmentFlag.AlignVCenter,painter.fontMetrics().elidedText(detail,Qt.TextElideMode.ElideRight,area.width()))
        if not self.compact:painter.setPen(QColor('#d1bbdf'));painter.drawText(QRect(rect.right()-28,image_rect.bottom()+9,22,22),Qt.AlignmentFlag.AlignCenter,'⋮')
        painter.restore()
    def editorEvent(self,event,model,option,index):
        if not self.compact and event.type()==QEvent.Type.MouseButtonRelease and event.position().x()>option.rect.right()-34 and event.position().y()>option.rect.top()+option.rect.width()*9/16:
            self.view.setCurrentIndex(index);self.view.customContextMenuRequested.emit(event.position().toPoint());return True
        return super().editorEvent(event,model,option,index)
