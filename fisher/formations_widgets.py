# SPDX-License-Identifier: GPL-3.0-only
"""Guide board, observed forms and session counters for the main-stage view."""
from copy import deepcopy
from functools import lru_cache
import sys

import cv2
import numpy as np
from PySide6 import QtCore, QtGui, QtWidgets


def _set_text(label, text):
    if label.text() != text:
        label.setText(text)


def _stage_text(stage):
    return f'{stage[0]}-{stage[1]}' if stage else '—'


@lru_cache(maxsize=16)
def _guide_icon(path, form):
    if form not in ('snowcub', 'polarpaw'):
        return QtGui.QIcon(path)
    image = QtGui.QImage(path).convertToFormat(QtGui.QImage.Format.Format_RGBA8888)
    if image.isNull():
        return QtGui.QIcon(path)
    pixels = np.frombuffer(image.bits(), dtype=np.uint8).reshape(image.height(), image.width(), 4)
    red = pixels[:, :, 0].astype(np.int16)
    green = pixels[:, :, 1].astype(np.int16)
    blue = pixels[:, :, 2].astype(np.int16)
    transparent = pixels[:, :, 3] == 0
    aqua = (green > 150) & (blue > 150) & (blue - red > 25) & (green - red > 25)
    white = (red > 235) & (green > 235) & (blue > 235)
    candidates = np.uint8(transparent | aqua | white)
    flood = candidates.copy()
    cv2.floodFill(flood, None, (0, 0), 2)
    pixels[flood == 2, 3] = 0
    return QtGui.QIcon(QtGui.QPixmap.fromImage(image))


class FormationStats(QtWidgets.QWidget):
    FIELDS = (('start_stage', '開始章節'), ('current_stage', '目前章節'),
              ('cleared', '通關數'), ('elapsed_s', '運行時間'))

    def __init__(self, tr, parent=None):
        super().__init__(parent)
        self.tr = tr
        self.data = None
        self.columns = 0
        self.cards, self.captions, self.values = [], {}, {}
        self.grid = QtWidgets.QGridLayout(self)
        self.grid.setContentsMargins(0, 0, 0, 0)
        self.grid.setSpacing(8)
        for key, title in self.FIELDS:
            card = QtWidgets.QFrame()
            card.setObjectName('stat')
            inside = QtWidgets.QVBoxLayout(card)
            inside.setContentsMargins(12, 10, 12, 10)
            inside.setSpacing(3)
            caption = QtWidgets.QLabel()
            caption.setObjectName('muted')
            caption.setWordWrap(True)
            value = QtWidgets.QLabel('—')
            value.setObjectName('formationStatValue')
            value.setMinimumWidth(0)
            inside.addWidget(caption)
            inside.addWidget(value)
            self.cards.append(card)
            self.captions[key], self.values[key] = caption, value
        self.retranslate()
        self._arrange()

    def _arrange(self):
        columns = 4 if self.width() >= 850 else 2
        if columns == self.columns:
            return
        self.columns = columns
        for index, card in enumerate(self.cards):
            self.grid.addWidget(card, index // columns, index % columns)
        for column in range(4):
            self.grid.setColumnStretch(column, 1 if column < columns else 0)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._arrange()

    def set_stats(self, data):
        self.data = deepcopy(data) if data is not None else None
        for key, _ in self.FIELDS:
            value = self.data.get(key) if self.data else None
            if key in ('start_stage', 'current_stage'):
                text = _stage_text(value)
            elif key == 'elapsed_s' and value is not None:
                seconds = max(0, int(value))
                text = f'{seconds // 3600:02}:{seconds // 60 % 60:02}:{seconds % 60:02}'
            else:
                text = str(value) if value is not None else '—'
            _set_text(self.values[key], text)

    def retranslate(self):
        for key, title in self.FIELDS:
            _set_text(self.captions[key], self.tr(title))


class FormationCell(QtWidgets.QAbstractButton):
    """One guide sprite, with the observed form comparison expressed by its fill."""

    NORMAL_A = '#ebf8e8'
    NORMAL_B = '#def5de'
    LOWER = '#ead7d5'
    HIGHER = '#c4dbcc'

    def __init__(self, row, column, parent=None):
        super().__init__(parent)
        self.row, self.column = row, column
        self.data = None
        self.guide_icon = QtGui.QIcon()
        self.setMinimumSize(0, 0)
        self.setSizePolicy(QtWidgets.QSizePolicy.Policy.Expanding,
                           QtWidgets.QSizePolicy.Policy.Expanding)
        self.setFocusPolicy(QtCore.Qt.FocusPolicy.NoFocus)

    @property
    def fill_color(self):
        relation = (self.data or {}).get('tier_relation')
        if relation == 'lower':
            return QtGui.QColor(self.LOWER)
        if relation == 'higher':
            return QtGui.QColor(self.HIGHER)
        return QtGui.QColor(self.NORMAL_B if (self.row * 5 + self.column) % 2 else self.NORMAL_A)

    def set_cell(self, data, tooltip):
        if data != self.data:
            self.data = deepcopy(data)
            self.guide_icon = _guide_icon(data.get('guide_icon_path') or '',
                                         data.get('guide_form')) if data else QtGui.QIcon()
        self.setToolTip('')
        self.setAccessibleName(tooltip)
        self.setCursor(QtCore.Qt.CursorShape.ArrowCursor if data else QtCore.Qt.CursorShape.PointingHandCursor)
        self.update()

    def paintEvent(self, event):
        painter = QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        painter.setPen(QtCore.Qt.PenStyle.NoPen)
        painter.setBrush(self.fill_color)
        painter.drawRoundedRect(QtCore.QRectF(self.rect()), 10, 10)
        if not self.guide_icon.isNull():
            self.guide_icon.paint(painter, self.rect(), QtCore.Qt.AlignmentFlag.AlignCenter)


class FormationBoard(QtWidgets.QWidget):
    emptyClicked = QtCore.Signal()
    selected = QtCore.Signal(int)
    variantsChanged = QtCore.Signal()

    def __init__(self, tr, parent=None):
        super().__init__(parent)
        self.tr = tr
        self.details = None
        self.variant_index = 0
        self.cells = []
        grid = QtWidgets.QGridLayout(self)
        grid.setContentsMargins(8, 8, 8, 8)
        grid.setSpacing(4)
        for row in range(5):
            widgets = []
            grid.setRowStretch(row, 1)
            grid.setColumnStretch(row, 1)
            for column in range(5):
                cell = FormationCell(row, column)
                cell.clicked.connect(lambda checked=False, widget=cell: self._cell_clicked(widget))
                grid.addWidget(cell, row, column)
                widgets.append(cell)
            self.cells.append(widgets)
        self.retranslate()

    def _cell_clicked(self, cell):
        if (self.details or {}).get('waiting_for_manual'):
            self.selected.emit(self.variant_index)
        elif cell.data is None:
            self.emptyClicked.emit()

    def sizeHint(self):
        return QtCore.QSize(560, 560)

    def paintEvent(self, event):
        painter = QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        painter.setPen(QtCore.Qt.PenStyle.NoPen)
        painter.setBrush(QtGui.QColor('#b0e6b4'))
        painter.drawRoundedRect(QtCore.QRectF(self.rect()), 16, 16)

    def mouseReleaseEvent(self, event):
        if event.button() == QtCore.Qt.MouseButton.LeftButton:
            if (self.details or {}).get('waiting_for_manual'):
                self.selected.emit(self.variant_index)
            else:
                self.emptyClicked.emit()
            event.accept()
        else:
            super().mouseReleaseEvent(event)

    def set_details(self, details):
        self.details = deepcopy(details) if details is not None else None
        variants = (self.details or {}).get('variants') or []
        if self.variant_index >= len(variants):
            self.variant_index = 0
        self.retranslate()
        self.variantsChanged.emit()

    def cell_description(self, cell):
        if cell is None:
            return ''
        guide_name = cell.get('guide_name') or cell.get('guide_form')
        if cell.get('guide_glitter'):
            guide_name = self.tr('閃光外觀 {name}').format(name=guide_name)
        lines = [self.tr('攻略：{name}（第 {tier} 型態）').format(
            name=guide_name, tier=cell.get('guide_tier') or self.tr('未提供'))]
        if cell.get('owned_form'):
            owned_name = cell.get('owned_name') or cell['owned_form']
            if cell.get('owned_glitter'):
                owned_name = self.tr('閃光外觀 {name}').format(name=owned_name)
            lines.append(self.tr('已辨識：{name}（第 {tier} 型態）').format(
                name=owned_name, tier=cell.get('owned_tier') or self.tr('未提供')))
        else:
            lines.append(self.tr('尚未辨識此塔塔的持有型態'))
        relation = cell.get('tier_relation')
        if relation in ('lower', 'higher'):
            lines.append(self.tr('持有型態低於攻略' if relation == 'lower' else '持有型態高於攻略'))
        details = self.details or {}
        if details.get('waiting_for_manual'):
            lines.append(self.tr('等待手動調整'))
        verified = cell.get('verified')
        if verified is None:
            lines.append(self.tr('尚未驗證此格'))
        elif details.get('verification_current'):
            lines.append(self.tr('本次已確認在攻略格位' if verified else '本次未確認在攻略格位'))
        else:
            lines.append(self.tr('上次驗證：{stage}，不代表目前站位').format(
                stage=_stage_text(details.get('applied_stage'))))
        actual = cell.get('actual_cell')
        if actual is not None:
            lines.append(self.tr('最近確認位置：第 {row} 排，第 {column} 列').format(
                row=actual[0] + 1, column=actual[1] + 1))
        return '\n'.join(lines)

    def retranslate(self):
        variants = (self.details or {}).get('variants') or []
        view = variants[self.variant_index] if variants else (self.details or {})
        grid = view.get('grid') or [[None] * 5 for _ in range(5)]
        for row in range(5):
            for column in range(5):
                cell = grid[row][column]
                self.cells[row][column].set_cell(cell, self.cell_description(cell))


class FormationVariantHeading(QtWidgets.QWidget):
    """Draw the board number and a cross only for a confirmed failed board."""
    selected = QtCore.Signal(int)

    def __init__(self, number, parent=None):
        super().__init__(parent)
        self.number = number
        self.failed = False
        self.setFixedHeight(38)
        self.setAccessibleName(str(number))

    def mouseReleaseEvent(self, event):
        if event.button() == QtCore.Qt.MouseButton.LeftButton:
            self.selected.emit(self.number - 1)
            event.accept()
        else:
            super().mouseReleaseEvent(event)

    def paintEvent(self, event):
        painter = QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        painter.translate(self.width() / 2 - 18, -5)
        painter.setPen(QtCore.Qt.PenStyle.NoPen)
        painter.setBrush(QtGui.QColor('#eeeaf2'))
        painter.drawRoundedRect(QtCore.QRectF(-2, 5, 40, 36), 12, 12)
        painter.translate(3, 5)
        painter.scale(.84, .84)
        pen = QtGui.QPen(QtGui.QColor('#514564'), 3)
        pen.setCapStyle(QtCore.Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(QtCore.Qt.PenJoinStyle.RoundJoin)
        painter.setPen(pen)
        path = QtGui.QPainterPath()
        if self.number == 1:
            path.moveTo(14, 17)
            path.lineTo(19, 13)
            path.lineTo(19, 33)
            path.moveTo(14, 33)
            path.lineTo(24, 33)
        elif self.number == 2:
            path.moveTo(11, 17)
            path.cubicTo(12, 10, 25, 10, 25, 18)
            path.cubicTo(25, 23, 15, 29, 11, 33)
            path.lineTo(26, 33)
        else:
            path.moveTo(11, 14)
            path.cubicTo(29, 9, 29, 23, 17, 23)
            path.cubicTo(30, 22, 30, 38, 11, 33)
        painter.drawPath(path)
        if self.failed:
            pen = QtGui.QPen(QtGui.QColor('#c34349'), 3)
            pen.setCapStyle(QtCore.Qt.PenCapStyle.RoundCap)
            painter.setPen(pen)
            painter.drawLine(29, 7, 38, 16)
            painter.drawLine(38, 7, 29, 16)


class FormationPopup(QtWidgets.QDialog):
    visibilityChanged = QtCore.Signal(bool)
    formationSelected = QtCore.Signal(int)

    def __init__(self, tr, parent=None):
        super().__init__(parent, QtCore.Qt.WindowType.Popup | QtCore.Qt.WindowType.FramelessWindowHint | QtCore.Qt.WindowType.NoDropShadowWindowHint)
        self.setAttribute(QtCore.Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(QtCore.Qt.WidgetAttribute.WA_NoSystemBackground)
        self.setAutoFillBackground(False)
        self.setAttribute(QtCore.Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setAttribute(QtCore.Qt.WidgetAttribute.WA_NoMouseReplay)
        self.setModal(False)
        self.tr = tr
        self.board = FormationBoard(tr)
        self.board.emptyClicked.connect(self.close)
        self.board.selected.connect(self.formationSelected)
        self.board.variantsChanged.connect(self._sync_variants)
        self.layout_row = QtWidgets.QHBoxLayout(self)
        self.layout_row.setContentsMargins(0, 0, 0, 0)
        self.layout_row.setSpacing(8)
        self.left = QtWidgets.QWidget(self)
        self.left.setAttribute(QtCore.Qt.WidgetAttribute.WA_TranslucentBackground)
        self.left_layout = QtWidgets.QVBoxLayout(self.left)
        self.left_layout.setContentsMargins(0, 0, 0, 0)
        self.left_layout.setSpacing(4)
        self.left_layout.addWidget(self.board)
        self.layout_row.addWidget(self.left)
        self.second_board = None
        self.headings = []
        self.right = None
        self.extra_boards = []
        self.available = self.screen().availableGeometry()
        self.single_side = min(560, self.available.width() - 40, self.available.height() - 40)
        self.setFixedSize(self.single_side, self.single_side)

    def _sync_variants(self):
        variants = (self.board.details or {}).get('variants') or []
        count = max(1, len(variants))
        while len(self.extra_boards) < count - 1:
            index = len(self.extra_boards) + 1
            container = QtWidgets.QWidget(self)
            container.setAttribute(QtCore.Qt.WidgetAttribute.WA_TranslucentBackground)
            layout = QtWidgets.QVBoxLayout(container)
            layout.setContentsMargins(0, 0, 0, 0)
            layout.setSpacing(4)
            heading = FormationVariantHeading(index + 1, container)
            heading.selected.connect(self.formationSelected)
            board = FormationBoard(self.tr, container)
            board.emptyClicked.connect(self.close)
            board.selected.connect(self.formationSelected)
            layout.addWidget(heading)
            layout.addWidget(board)
            self.layout_row.addWidget(container)
            self.extra_boards.append((container, heading, board))
        if count > 1 and not self.headings:
            first = FormationVariantHeading(1, self.left)
            first.selected.connect(self.formationSelected)
            self.left_layout.insertWidget(0, first)
            self.headings = [first]
        if self.headings:
            self.headings[0].setVisible(count > 1)
            self.headings[0].failed = bool(variants and variants[0].get('failed'))
            self.headings[0].update()
        self.headings = self.headings[:1] + [item[1] for item in self.extra_boards]
        for index, (container, heading, board) in enumerate(self.extra_boards, 1):
            container.setVisible(index < count)
            if index < count:
                board.variant_index = index
                board.set_details(self.board.details)
                heading.failed = bool(variants[index].get('failed'))
                heading.update()
        self.right = self.extra_boards[0][0] if self.extra_boards else None
        self.second_board = self.extra_boards[0][2] if self.extra_boards else None
        if count == 1:
            self.setFixedSize(self.single_side, self.single_side)
        else:
            side = min(530, (self.available.width() - 80 - 8 * (count - 1)) // count,
                       self.available.height() - 76)
            self.setFixedSize(side * count + 8 * (count - 1), side + 42)
        QtCore.QTimer.singleShot(0, self._mask_to_content)

    def _mask_to_content(self):
        region = QtGui.QRegion()
        widgets = [self.board] + [item[2] for item in self.extra_boards if item[0].isVisible()]
        widgets += [heading for heading in self.headings if heading.isVisible()]
        for widget in widgets:
            origin = widget.mapTo(self, QtCore.QPoint())
            rect = QtCore.QRectF(origin.x(), origin.y(), widget.width(), widget.height())
            if isinstance(widget, FormationVariantHeading):
                rect = QtCore.QRectF(origin.x() + widget.width() / 2 - 20,
                                     origin.y(), 40, widget.height())
            path = QtGui.QPainterPath()
            path.addRoundedRect(rect, 16 if isinstance(widget, FormationBoard) else 4,
                                16 if isinstance(widget, FormationBoard) else 4)
            region = region.united(QtGui.QRegion(path.toFillPolygon().toPolygon()))
        self.setMask(region)

    def paintEvent(self, event):
        painter = QtGui.QPainter(self)
        painter.setCompositionMode(QtGui.QPainter.CompositionMode.CompositionMode_Source)
        painter.fillRect(self.rect(), QtCore.Qt.GlobalColor.transparent)

    def showEvent(self, event):
        super().showEvent(event)
        QtCore.QTimer.singleShot(0, self._mask_to_content)
        if sys.platform == 'win32':
            # Windows 11 otherwise draws a visible border around the transparent popup.
            import ctypes
            from ctypes import wintypes
            border_none = wintypes.DWORD(0xFFFFFFFE)
            ctypes.windll.dwmapi.DwmSetWindowAttribute(
                wintypes.HWND(int(self.winId())), 34,
                ctypes.byref(border_none), ctypes.sizeof(border_none))
        self.visibilityChanged.emit(True)

    def hideEvent(self, event):
        super().hideEvent(event)
        self.visibilityChanged.emit(False)

    def keyPressEvent(self, event):
        if event.key() == QtCore.Qt.Key.Key_Escape:
            self.close()
            event.accept()
        else:
            super().keyPressEvent(event)
