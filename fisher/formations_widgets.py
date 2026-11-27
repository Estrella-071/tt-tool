# SPDX-License-Identifier: GPL-3.0-only
"""Guide board, observed forms and session counters for the main-stage view."""
from copy import deepcopy

from PySide6 import QtCore, QtGui, QtWidgets


def _set_text(label, text):
    if label.text() != text:
        label.setText(text)


def _stage_text(stage):
    return f'{stage[0]}-{stage[1]}' if stage else '—'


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
            self.guide_icon = QtGui.QIcon(data.get('guide_icon_path') or '') if data else QtGui.QIcon()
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

    def __init__(self, tr, parent=None):
        super().__init__(parent)
        self.tr = tr
        self.details = None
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
        if cell.data is None:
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
            self.emptyClicked.emit()
            event.accept()
        else:
            super().mouseReleaseEvent(event)

    def set_details(self, details):
        self.details = deepcopy(details) if details is not None else None
        self.retranslate()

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
        grid = (self.details or {}).get('grid') or [[None] * 5 for _ in range(5)]
        for row in range(5):
            for column in range(5):
                cell = grid[row][column]
                self.cells[row][column].set_cell(cell, self.cell_description(cell))


class FormationPopup(QtWidgets.QDialog):
    visibilityChanged = QtCore.Signal(bool)

    def __init__(self, tr, parent=None):
        super().__init__(parent, QtCore.Qt.WindowType.Popup | QtCore.Qt.WindowType.FramelessWindowHint)
        self.setAttribute(QtCore.Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(QtCore.Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setAttribute(QtCore.Qt.WidgetAttribute.WA_NoMouseReplay)
        self.setModal(False)
        self.board = FormationBoard(tr)
        self.board.emptyClicked.connect(self.close)
        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.board)
        available = self.screen().availableGeometry()
        side = min(560, available.width() - 40, available.height() - 40)
        self.setFixedSize(side, side)

    def showEvent(self, event):
        super().showEvent(event)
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
