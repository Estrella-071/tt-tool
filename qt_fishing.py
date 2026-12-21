# SPDX-License-Identifier: GPL-3.0-only
"""Rounded, task-focused Qt interface for the existing ADB phone runner."""
import html
import json
import os
import queue
import re
import shutil
import subprocess
import sys
import threading
import time
from functools import lru_cache
from collections import deque
from copy import deepcopy
from pathlib import Path
import cv2
cv2.setNumThreads(min(4, max(1, cv2.getNumThreads())))
from PySide6 import QtCore, QtGui, QtWidgets
from fisher.adb import Adb, Frame, PHONE_DEFAULTS, validate_phone_settings
from fisher.adb_help import BRANDS, guide_for
from fisher.config import DATA_ROOT
from fisher.phone_runtime import PhoneRunner
from fisher.device_profiles import DeviceProfileStore
from fisher.i18n import LANGUAGE_OPTIONS, translate
from fisher.maintenance import Maintenance
from fisher.ruins import RuinsController
from fisher.ruins_runtime import RuinsRunner
from fisher.formations_runtime import FormationsRunner
from fisher.formations_widgets import FormationPopup, FormationStats
from fisher.visual_settings import VisualSettingsDialog

APP_USER_MODEL_ID = 'Estrella071.tt-tool'
INSTALL_RUNNING_MUTEX = APP_USER_MODEL_ID + '.Running'
INSTALL_CLOSE_EVENT = APP_USER_MODEL_ID + '.Close'

STYLE = '''
QWidget { background:transparent; color:#302e3d; font-family:"Microsoft JhengHei UI"; font-size:14px; }
QWidget#shell {background:#e9e6ee; border-radius:28px;}
QFrame#card {background:#f7f5f8; border-radius:24px;}
QFrame#previewCard {background:#e0dbe8; border-radius:24px;}
QFrame#stat {background:#e9e6ee; border-radius:22px;}
QFrame#hero {background:#302b40; border-radius:24px;}
QLabel#heroTitle {color:#ffffff; font-family:"Noto Serif TC"; font-size:23px; font-weight:700; background:transparent;}
QLabel#heroDetail {color:#ddd8e8; font-size:13px; background:transparent;}
QLabel#heading {font-family:"Noto Serif TC"; font-size:18px; font-weight:700; background:transparent;}
QLabel#sectionTitle {font-size:15px; font-weight:700; color:#51485f; background:transparent;}
QLabel#controlTitle {font-family:"Noto Serif TC"; font-size:32px; font-weight:700; color:#302b40; background:transparent;}
QLabel#controlSubtitle {font-size:15px; color:#625a70; background:transparent;}
QLabel#statValue {font-family:"Noto Serif TC"; font-size:32px; font-weight:700; color:#514365; background:transparent;}
QLabel#formationStatValue {font-family:"Noto Serif TC"; font-size:32px; font-weight:700; color:#514365; background:transparent;}
QLabel#muted {color:#787386; font-size:12px; background:transparent;}
QLabel#appVersion {font-size:12px; font-weight:600; color:#635875;}
QLabel#brand {font-family:"Noto Serif TC"; font-size:27px; font-weight:800; color:#302b40; background:transparent;}
QLabel#preview {background:#242231; color:#cbc5d7; border-radius:18px;}
QPushButton {background:#edeaf2; color:#423b54; border:0; border-radius:16px; padding:11px 18px; font-weight:700; min-height:20px;}
QPushButton:focus {border:2px solid #8c79ad;}
QPushButton:disabled {background:#efedf1; color:#aaa5b2;}
QPushButton#modeSelected {background:#5f4e87; color:#ffffff;}
QPushButton[activityMode="true"] {padding:10px 6px; font-size:12px; min-width:0;}
QPushButton#formationInfo {padding:0; min-height:0; border-radius:18px; font-size:19px; color:#6b5d91; background:#e4deed;}
QPushButton#primary,QPushButton#fishingPrimary {background:#5f4e87; color:#ffffff;}
QPushButton#primary:disabled,QPushButton#fishingPrimary:disabled {background:#dedbe2; color:#aaa5b2;}
QPushButton#fishingPrimary,QPushButton#fishingSecondary {min-height:34px;}
QPushButton#windowControl {background:transparent; border:0; border-radius:20px; padding:0; min-height:0;}
QPushButton#windowControl:focus {border:2px solid #8c79ad;}
QPushButton#danger {background:#f1edf1; color:#725768;}
QPushButton#usbHelp {background:#454055; color:#f6f3fc; padding:4px 12px; border-radius:12px; font-weight:600;}
QComboBox,QLineEdit,QDoubleSpinBox,QSpinBox {background:#f1eff4; border:2px solid transparent; border-radius:18px; padding:8px 12px; min-height:20px; selection-background-color:#b9abc9;}
QComboBox:focus,QLineEdit:focus,QDoubleSpinBox:focus,QSpinBox:focus {border:2px solid #8c79ad;}
QDoubleSpinBox::up-button,QDoubleSpinBox::down-button,QSpinBox::up-button,QSpinBox::down-button {width:0; border:0;}
QComboBox::drop-down {border:0; width:30px;}
QComboBox#disclosure::down-arrow {image:none; width:0; height:0;}
QComboBox QAbstractItemView {background:#ffffff; border:0; border-radius:18px; padding:8px; selection-background-color:#e5dfed; outline:0;}
QCheckBox {background:transparent; spacing:10px; padding:5px 0;}
QCheckBox::indicator {width:22px; height:22px; border-radius:11px; background:#ded9e4;}
QCheckBox::indicator:checked {background:#776497; border:5px solid #d8cbe8;}
QTabWidget::pane {border:0; background:#f5f3f7; border-radius:18px; top:-1px;}
QTabBar::tab {background:#f1eff4; border:0; border-radius:16px; padding:9px 19px; margin-right:7px; color:#615a6c;}
QTabBar::tab:selected {background:#6b5d91; color:#ffffff; font-weight:700;}
QScrollArea {border:0; background:transparent;}
QScrollBar:vertical {background:transparent; width:12px; margin:2px;}
QScrollBar::handle:vertical {background:#c6becf; border-radius:4px; min-height:30px;}
QScrollBar::handle:vertical:disabled {background:transparent;}
QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical {height:0;}
QScrollBar::add-page:vertical,QScrollBar::sub-page:vertical {background:transparent; border:0;}
QToolTip {background:#302b40; color:white; border:0; border-radius:10px; padding:8px;}
QMenu {background:#f5f3f7; color:#302b40; border:1px solid #d8d1e1; border-radius:16px; padding:8px;}
QMenu::item {padding:9px 28px 9px 18px; border-radius:10px;}
QMenu::item:selected {background:#e3dceb;}
QMenu::indicator:checked {background:#6b5d91; border-radius:5px; width:10px; height:10px;}
'''

class AnimatedButton(QtWidgets.QPushButton):
    def __init__(self, text, parent=None):
        super().__init__(text, parent)
        self._highlight=0.0
        self.anim = QtCore.QPropertyAnimation(self, b'highlight', self)
        self.anim.setEasingCurve(QtCore.QEasingCurve.Type.OutCubic)
    def get_highlight(self):return self._highlight
    def set_highlight(self,value):self._highlight=value;self.update()
    highlight=QtCore.Property(float,get_highlight,set_highlight)
    def transition(self, value, duration=180):
        self.anim.stop();self.anim.setDuration(duration);self.anim.setStartValue(self._highlight);self.anim.setEndValue(value);self.anim.start()
    def enterEvent(self, event):
        self.transition(.15);super().enterEvent(event)
    def leaveEvent(self, event):
        self.transition(0, 240);super().leaveEvent(event)
    def mousePressEvent(self, event):
        self.transition(.25, 100);super().mousePressEvent(event)
    def mouseReleaseEvent(self, event):
        self.transition(.15 if self.underMouse() else 0, 200);super().mouseReleaseEvent(event)
    def paintEvent(self,event):
        super().paintEvent(event)
        if self.isEnabled() and self._highlight>0:
            p=QtGui.QPainter(self);p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
            color=QtGui.QColor('#ffffff' if self.objectName() in ('primary','fishingPrimary') else '#403450');color.setAlphaF(self._highlight)
            p.setPen(QtCore.Qt.PenStyle.NoPen);p.setBrush(color);p.drawRoundedRect(QtCore.QRectF(self.rect()).adjusted(1,1,-1,-1),16,16)

class WindowButton(AnimatedButton):
    """Uniform, accessible window controls drawn with one stroke style."""
    def __init__(self,kind,action):
        super().__init__('');self.kind=kind;self.expanded=False;self.setObjectName('windowControl');self.setFixedSize(40,40);self.setAccessibleName({'minimize':'最小化','maximize':'最大化或還原','close':'關閉視窗'}[kind]);self.setToolTip(self.accessibleName());self.clicked.connect(action)
    def setExpanded(self,value):self.expanded=value;self.update()
    def paintEvent(self,event):
        p=QtGui.QPainter(self);p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        color=QtGui.QColor('#403450');color.setAlphaF(self._highlight);p.setBrush(color);p.setPen(QtGui.QPen(QtGui.QColor('#8c79ad'),2) if self.hasFocus() else QtCore.Qt.PenStyle.NoPen);p.drawRoundedRect(QtCore.QRectF(self.rect()).adjusted(2,2,-2,-2),18,18)
        p.setPen(QtGui.QPen(QtGui.QColor('#51485f'),1.6,QtCore.Qt.PenStyle.SolidLine,QtCore.Qt.PenCapStyle.RoundCap,QtCore.Qt.PenJoinStyle.RoundJoin))
        if self.kind=='minimize':p.drawLine(QtCore.QPointF(15,21),QtCore.QPointF(25,21))
        elif self.kind=='close':p.drawLine(QtCore.QPointF(16,16),QtCore.QPointF(24,24));p.drawLine(QtCore.QPointF(24,16),QtCore.QPointF(16,24))
        elif self.expanded:p.drawRoundedRect(QtCore.QRectF(14,17,9,9),1,1);p.drawLine(QtCore.QPointF(18,14),QtCore.QPointF(26,14));p.drawLine(QtCore.QPointF(26,14),QtCore.QPointF(26,22))
        else:p.drawRoundedRect(QtCore.QRectF(15,15,10,10),1,1)

def device_transport(serial):
    """Identify the ADB transport without changing the device identifier."""
    if serial.startswith('emulator-') or serial.startswith('127.0.0.1:'):
        return 'emulator'
    if ':' in serial or (serial.startswith('adb-') and serial.endswith('._adb-tls-connect._tcp')):
        return 'wifi'
    return 'usb'


def transport_icon(transport):
    """Draw small, theme-matched connection icons for the device selector."""
    pixmap = QtGui.QPixmap(20, 20)
    pixmap.fill(QtCore.Qt.GlobalColor.transparent)
    painter = QtGui.QPainter(pixmap)
    painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
    painter.setPen(QtGui.QPen(QtGui.QColor('#625178'), 1.7,
                             QtCore.Qt.PenStyle.SolidLine, QtCore.Qt.PenCapStyle.RoundCap,
                             QtCore.Qt.PenJoinStyle.RoundJoin))
    if transport == 'wifi':
        for rect, start, span in ((QtCore.QRectF(2, 4, 16, 13), 38, 104),
                                  (QtCore.QRectF(5, 8, 10, 8), 38, 104)):
            painter.drawArc(rect, start * 16, span * 16)
        painter.setBrush(QtGui.QColor('#625178'))
        painter.drawEllipse(QtCore.QPointF(10, 15), 1.1, 1.1)
    elif transport == 'emulator':
        painter.drawRoundedRect(QtCore.QRectF(3, 4, 14, 10), 1.5, 1.5)
        painter.drawLine(QtCore.QPointF(7, 17), QtCore.QPointF(13, 17))
        painter.drawLine(QtCore.QPointF(10, 14), QtCore.QPointF(10, 17))
    else:
        painter.drawRoundedRect(QtCore.QRectF(6, 7, 8, 7), 1, 1)
        painter.drawLine(QtCore.QPointF(8, 4), QtCore.QPointF(8, 7))
        painter.drawLine(QtCore.QPointF(12, 4), QtCore.QPointF(12, 7))
        painter.drawLine(QtCore.QPointF(10, 14), QtCore.QPointF(10, 18))
    painter.end()
    return QtGui.QIcon(pixmap)


class DisclosureComboBox(QtWidgets.QComboBox):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName('disclosure')

    def paintEvent(self, event):
        super().paintEvent(event)
        painter = QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        color = '#675b7b' if self.isEnabled() else '#a49cad'
        painter.setPen(QtGui.QPen(QtGui.QColor(color), 1.8,
                                 QtCore.Qt.PenStyle.SolidLine, QtCore.Qt.PenCapStyle.RoundCap))
        x, y = self.width() - 18, self.height() / 2
        painter.drawLine(QtCore.QPointF(x-4, y-2), QtCore.QPointF(x, y+2))
        painter.drawLine(QtCore.QPointF(x, y+2), QtCore.QPointF(x+4, y-2))

@lru_cache(maxsize=512)
def traditional_text(text):
    """Convert controller messages at the Windows UI boundary."""
    if sys.platform!='win32' or not text:return text
    import ctypes
    mapper=ctypes.windll.kernel32.LCMapStringEx
    length=mapper('zh-TW',0x04000000,text,-1,None,0,None,None,0)
    if not length:return text
    result=ctypes.create_unicode_buffer(length)
    return result.value if mapper('zh-TW',0x04000000,text,-1,result,length,None,None,0) else text

class AnimatedSwitch(QtWidgets.QCheckBox):
    """Accessible checkbox semantics with a custom spring-animated switch."""
    def __init__(self, text):
        super().__init__(text);self._position=0.0
        self.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
        self.motion=QtCore.QPropertyAnimation(self,b'position',self)
        self.motion.setDuration(180);self.motion.setEasingCurve(QtCore.QEasingCurve.Type.OutCubic)
        self.toggled.connect(self.animate)
    def get_position(self):return self._position
    def set_position(self,value):self._position=value;self.update()
    position=QtCore.Property(float,get_position,set_position)
    def animate(self,checked):
        self.motion.stop();self.motion.setStartValue(self._position);self.motion.setEndValue(1.0 if checked else 0.0);self.motion.start()
    def sizeHint(self):
        metrics=self.fontMetrics();return QtCore.QSize(54+metrics.horizontalAdvance(self.text()),36)
    def hitButton(self,pos):return self.rect().contains(pos)
    def paintEvent(self,event):
        p=QtGui.QPainter(self);p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        y=(self.height()-26)/2;track=QtCore.QRectF(0,y,42,26)
        progress=max(0.0,min(1.0,self._position));off=QtGui.QColor('#d8d3df');on=QtGui.QColor('#776497');color=QtGui.QColor(*(round(off.getRgb()[i]+(on.getRgb()[i]-off.getRgb()[i])*progress) for i in range(3)));p.setPen(QtCore.Qt.PenStyle.NoPen);p.setBrush(color);p.drawRoundedRect(track,13,13)
        p.setBrush(QtGui.QColor('#ffffff'));p.drawEllipse(QtCore.QPointF(13+16*self._position,y+13),9,9)
        if self.hasFocus():
            p.setBrush(QtCore.Qt.BrushStyle.NoBrush);p.setPen(QtGui.QPen(QtGui.QColor('#8c79ad'),2));p.drawRoundedRect(track.adjusted(-2,-2,2,2),15,15)
        p.setPen(QtGui.QColor('#302e3d' if self.isEnabled() else '#aaa5b2'));p.drawText(QtCore.QRectF(54,0,self.width()-54,self.height()),QtCore.Qt.AlignmentFlag.AlignVCenter,self.text())

class PhonePreview(QtWidgets.QWidget):
    """Render and measure the whole device frame inside a proportional bezel."""
    activated=QtCore.Signal()
    def __init__(self):
        super().__init__();self.image=QtGui.QImage();self.message='連線後顯示手機畫面';self.setMinimumSize(180,180)
        self.paint_times=deque(maxlen=90);self.frame_id=0;self.painted_id=-1;self._reveal=0.0
        self.reveal=QtCore.QPropertyAnimation(self,b'revealProgress',self);self.reveal.setDuration(720);self.reveal.setEasingCurve(QtCore.QEasingCurve.Type.OutCubic)
        self.setCursor(QtCore.Qt.CursorShape.PointingHandCursor);self.setToolTip('點擊放大即時預覽');self.setFocusPolicy(QtCore.Qt.FocusPolicy.StrongFocus);self.setAccessibleName('放大手機預覽')
    def get_reveal(self):return self._reveal
    def set_reveal(self,value):self._reveal=value;self.update()
    revealProgress=QtCore.Property(float,get_reveal,set_reveal)
    def clear(self):self.image=QtGui.QImage();self.paint_times.clear();self._reveal=0;self.update()
    def setText(self,text):self.message=text;self.update()
    def setImage(self,image):
        first=self.image.isNull();self.image=image;self.frame_id+=1
        if first:self.reveal.stop();self.reveal.setStartValue(0.0);self.reveal.setEndValue(1.0);self.reveal.start()
        self.update()
    def mousePressEvent(self,event):
        if event.button()==QtCore.Qt.MouseButton.LeftButton and not self.image.isNull():self.activated.emit()
        super().mousePressEvent(event)
    def keyPressEvent(self,event):
        if event.key() in (QtCore.Qt.Key.Key_Return,QtCore.Qt.Key.Key_Enter,QtCore.Qt.Key.Key_Space) and not self.image.isNull():
            self.activated.emit();event.accept();return
        super().keyPressEvent(event)
    def paintEvent(self,event):
        p=QtGui.QPainter(self);p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing);p.setRenderHint(QtGui.QPainter.RenderHint.SmoothPixmapTransform)
        p.setPen(QtGui.QPen(QtGui.QColor('#8c79ad'),2) if self.hasFocus() else QtCore.Qt.PenStyle.NoPen);p.setBrush(QtGui.QColor('#d6d0e1'));p.drawRoundedRect(QtCore.QRectF(self.rect()).adjusted(1,1,-1,-1),24,24)
        aspect=self.image.width()/self.image.height() if not self.image.isNull() else 360/800
        h=min(float(self.height()-38),(self.width()-38)/aspect);w=h*aspect
        scale=.94+.06*self._reveal if not self.image.isNull() else 1.0
        w*=scale;h*=scale
        screen=QtCore.QRectF((self.width()-w)/2,(self.height()-h)/2,w,h)
        r=screen.adjusted(-5,-5,5,5)
        p.setBrush(QtGui.QColor('#302b40'));p.drawRoundedRect(r,36,36)
        path=QtGui.QPainterPath();path.addRoundedRect(screen,31,31)
        p.save();p.setClipPath(path)
        if self.image.isNull():
            p.fillRect(screen, QtGui.QColor('#242231'))
            if screen.width() >= 110:
                p.setPen(QtGui.QColor('#cbc5d7'))
                text_layout = QtGui.QTextOption(QtCore.Qt.AlignmentFlag.AlignCenter)
                text_layout.setWrapMode(QtGui.QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
                p.drawText(screen.adjusted(10, 4, -10, -4), self.message, text_layout)
        else:
            p.setOpacity(.65+.35*self._reveal);p.drawImage(screen,self.image)
            if self.frame_id != self.painted_id:
                self.painted_id=self.frame_id;self.paint_times.append(time.perf_counter())
        p.restore()

class ResizeHandle(QtWidgets.QWidget):
    def __init__(self):super().__init__();self.setFixedSize(28,28);self.setCursor(QtCore.Qt.CursorShape.SizeFDiagCursor)
    def mousePressEvent(self,event):
        if event.button()==QtCore.Qt.MouseButton.LeftButton:self.window().windowHandle().startSystemResize(QtCore.Qt.Edge.RightEdge | QtCore.Qt.Edge.BottomEdge)
    def paintEvent(self,event):
        p=QtGui.QPainter(self);p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing);p.setPen(QtGui.QPen(QtGui.QColor('#a69bb7'),3,QtCore.Qt.PenStyle.SolidLine,QtCore.Qt.PenCapStyle.RoundCap));p.drawLine(10,20,20,10);p.drawLine(16,21,21,16)

class FishingWindow(QtWidgets.QMainWindow):
    SCAN_ACTION = 1
    TOOLS_ACTION = 2

    def __init__(self, mode=None, start_after_connect=False, *, install_root=None):
        super().__init__(); self.setWindowTitle('tt tool · 手機活動助手');self.setMinimumSize(680,600);self.setMaximumSize(3840,2160);screen=QtWidgets.QApplication.primaryScreen().availableGeometry();self.resize(min(1180,screen.width()-40),min(900,screen.height()-40))
        self.setWindowFlags(QtCore.Qt.WindowType.FramelessWindowHint | QtCore.Qt.WindowType.Window);self.setAttribute(QtCore.Qt.WidgetAttribute.WA_TranslucentBackground);self.drag_pos=None;self.last_headline='';self.window_expanded=False;self.restore_rect=None
        self.mode=mode if mode in ('fishing','ruins','formations') else 'fishing';self.runner=None;self.devices=[];self.q=queue.SimpleQueue();self.busy=False;self.adb_path='adb';self.frame=None;self.zoom_dialog=None;self.zoom_preview=None;self.auto_connect=True;self.pending_start=start_after_connect
        self.saved=validate_phone_settings(dict(PHONE_DEFAULTS));self.settings_path=DATA_ROOT/'phone_settings.json';self.language_path=DATA_ROOT/'tt_tool_ui.json';self.language='zh_TW';self._last_messages=None
        self.ffmpeg_path = 'ffmpeg'
        self.connection_diagnostic = ''
        self.ui_preferences = {}
        self.selected_device = None
        self.preferred_device = None
        self.device_names = {}
        self.connection_epoch = 0
        self.connecting = False
        self.closing = False
        self.guide_coverage = None
        self.formation_details = None
        self.session_stats = None
        self.formation_dialog = None
        self.formation_board = None
        self._preview_runner = None
        self._preview_capture = None
        self._preview_token = None
        self._preview_captured_at = None
        self._worker_metrics = {}
        self._metrics_updated_at = 0.
        try:
            if self.settings_path.exists():self.saved.update(validate_phone_settings(json.loads(self.settings_path.read_text(encoding='utf-8'))))
        except (OSError,ValueError,TypeError):pass
        try:
            self.ui_preferences = json.loads(self.language_path.read_text(encoding='utf-8'))
            language=self.ui_preferences.get('language','zh_TW')
            if language in dict(LANGUAGE_OPTIONS):self.language=language
            for key in ('adb_path', 'ffmpeg_path'):
                custom = self.ui_preferences.get(key)
                if isinstance(custom, str) and Path(custom).is_file():
                    setattr(self, key, custom)
        except (OSError,ValueError,TypeError,AttributeError):
            self.ui_preferences = {}
        if mode is None and self.ui_preferences.get('activity') in ('fishing', 'ruins', 'formations'):
            self.mode = self.ui_preferences['activity']
        self.draft_settings=deepcopy(self.saved);self.pending_profile_reset=set()
        self.window_fade = QtCore.QPropertyAnimation(self, b'windowOpacity', self)
        self.window_fade.finished.connect(self.finish_window_fade)
        self.fade_action = None
        self.close_after_fade = False
        self.maintenance = Maintenance(self, install_root)
        self.build();self.timer=QtCore.QTimer(self);self.timer.setTimerType(QtCore.Qt.TimerType.PreciseTimer);self.timer.timeout.connect(self.poll);self.timer.start(12);self.discovery_timer=QtCore.QTimer(self);self.discovery_timer.timeout.connect(self.scan_if_needed);self.discovery_timer.start(5000);QtCore.QTimer.singleShot(150,self.refresh)
    def button(self,text,fn,kind=None):
        b=AnimatedButton(self.tr(text));b.setProperty('i18n_source',text);b.clicked.connect(fn)
        if kind:b.setObjectName(kind)
        return b
    def card(self):
        w=QtWidgets.QFrame();w.setObjectName('card');return w
    def label(self,text,name=None):
        w=QtWidgets.QLabel(self.tr(text));w.setProperty('i18n_source',text)
        if name:w.setObjectName(name)
        w.setWordWrap(True);return w
    def tr(self,text):
        source=str(text or '')
        translated=translate(source,self.language)
        if self.language=='zh_TW':return traditional_text(translated)
        return translated if translated!=source else translate(traditional_text(source),self.language)
    def set_text(self,widget,text):
        if (widget is getattr(self,'headline',None) or widget is getattr(self,'detail',None)) and not getattr(self,'_rendering_status',False):
            self._last_messages=None
        if widget.property('i18n_source')!=text:widget.setProperty('i18n_source',text)
        value=self.tr(text)
        if widget.text()!=value:widget.setText(value)
    def build(self):
        base=QtWidgets.QWidget();base.setObjectName('shell');self.setCentralWidget(base);page=self.page=QtWidgets.QVBoxLayout(base);page.setContentsMargins(28,24,28,24);page.setSpacing(18)
        self.build_title_bar(page)
        hero=QtWidgets.QFrame();hero.setObjectName('hero');hl=self.hero_layout=QtWidgets.QBoxLayout(QtWidgets.QBoxLayout.Direction.LeftToRight,hero);hl.setContentsMargins(24,18,24,18);hl.setSpacing(14)
        status_block=QtWidgets.QWidget();status_layout=QtWidgets.QVBoxLayout(status_block);status_layout.setContentsMargins(0,0,0,0);status_layout.setSpacing(4)
        self.headline=self.label('連接你的手機','heroTitle');self.status_effect=QtWidgets.QGraphicsOpacityEffect(self.headline);self.headline.setGraphicsEffect(self.status_effect);self.status_effect.setOpacity(1);self.status_animation=QtCore.QPropertyAnimation(self.status_effect,b'opacity',self);self.status_animation.setDuration(650);self.status_animation.setEasingCurve(QtCore.QEasingCurve.Type.OutCubic);self.status_slide=QtCore.QPropertyAnimation(self.headline,b'pos',self);self.status_slide.setDuration(650);self.status_slide.setEasingCurve(QtCore.QEasingCurve.Type.OutCubic);self.detail=self.label('選擇 USB 或已配對的 Wi-Fi 裝置','heroDetail');status_layout.addWidget(self.headline);status_layout.addWidget(self.detail)
        self.usb_help = self.button('USB 連線教學', self.show_usb_help, 'usbHelp')
        status_layout.addWidget(self.usb_help, alignment=QtCore.Qt.AlignmentFlag.AlignLeft)
        hl.addWidget(status_block,1)
        device_block=QtWidgets.QWidget();device_line=QtWidgets.QHBoxLayout(device_block);device_line.setContentsMargins(0,0,0,0);device_line.setSpacing(10);self.device=DisclosureComboBox();self.device.setMinimumWidth(150);device_line.addWidget(self.device,1)
        self.device.setSizeAdjustPolicy(QtWidgets.QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.device.activated.connect(self.select_device_item)
        self.refresh_btn = self.button('重新整理', self.refresh)
        self.refresh_btn.setToolTip(self.tr('重新偵測裝置'))
        device_line.addWidget(self.refresh_btn)
        self.connect_btn=self.button('連線手機',self.connect_device,'primary');device_line.addWidget(self.connect_btn);self.disconnect_btn=self.button('中斷連線',self.disconnect);device_line.addWidget(self.disconnect_btn);hl.addWidget(device_block,2);page.addWidget(hero)
        self.body_scroll=QtWidgets.QScrollArea();self.body_scroll.setWidgetResizable(True);self.body_scroll.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarPolicy.ScrollBarAlwaysOff);self.body_host=QtWidgets.QWidget();self.body=QtWidgets.QBoxLayout(QtWidgets.QBoxLayout.Direction.LeftToRight,self.body_host);self.body.setContentsMargins(0,0,0,0);self.body.setSpacing(18);self.body_scroll.setWidget(self.body_host);page.addWidget(self.body_scroll,1);body=self.body
        left=self.left=self.card();left.setObjectName('previewCard');left.setMinimumWidth(250);left.setMaximumWidth(360);ll=QtWidgets.QVBoxLayout(left);ll.setContentsMargins(20,20,20,20);ll.setSpacing(12)
        ll.addWidget(self.label('即時畫面','heading'));self.preview_label=PhonePreview();self.preview_message='連線後顯示手機畫面';self.preview_label.activated.connect(self.open_preview);ll.addWidget(self.preview_label,1)
        self.preview=AnimatedSwitch(self.tr('顯示手機預覽'));self.preview.setProperty('i18n_source','顯示手機預覽');self.preview.setChecked(True);self.preview.toggled.connect(self.toggle_preview);ll.addWidget(self.preview);ll.addWidget(self.label('點擊畫面可放大','muted'));body.addWidget(left,1)
        right=self.right=self.card();right_layout=QtWidgets.QVBoxLayout(right);right_layout.setContentsMargins(28,26,28,24);right_layout.setSpacing(10)
        right_scroll=self.right_scroll=QtWidgets.QScrollArea();right_scroll.setSizePolicy(QtWidgets.QSizePolicy.Policy.Expanding,QtWidgets.QSizePolicy.Policy.Ignored);right_scroll.setMinimumSize(0,0);right_scroll.setWidgetResizable(True);right_scroll.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarPolicy.ScrollBarAlwaysOff);right_scroll.setVerticalScrollBarPolicy(QtCore.Qt.ScrollBarPolicy.ScrollBarAlwaysOn);right_content=QtWidgets.QWidget();outer=QtWidgets.QVBoxLayout(right_content);outer.setContentsMargins(0,0,8,0);outer.setSpacing(7);right_scroll.setWidget(right_content);right_layout.addWidget(right_scroll,1)
        mode_line=QtWidgets.QGridLayout();mode_line.setSpacing(8)
        self.fishing_mode=self.button('釣魚',lambda:self.switch_mode('fishing'));self.ruins_mode=self.button('遺跡探險',lambda:self.switch_mode('ruins'))
        self.formations_mode = self.button('主線推關', lambda: self.switch_mode('formations'))
        for column, button in enumerate((self.fishing_mode, self.ruins_mode, self.formations_mode)):
            button.setProperty('activityMode', True)
            button.setMinimumWidth(0)
            mode_line.addWidget(button, 0, column)
            mode_line.setColumnStretch(column, 1)
        outer.addLayout(mode_line)
        self.title_spacer=QtWidgets.QSpacerItem(0,30,QtWidgets.QSizePolicy.Policy.Minimum,QtWidgets.QSizePolicy.Policy.Fixed);outer.addItem(self.title_spacer)
        title_line = QtWidgets.QHBoxLayout()
        self.control_title=self.label('釣魚控制','controlTitle')
        title_line.addWidget(self.control_title, 1)
        self.formation_info = self.button('i', self.open_formation_details, 'formationInfo')
        self.formation_info.setFixedSize(36, 36)
        title_line.addWidget(self.formation_info)
        outer.addLayout(title_line)
        self.mode_summary=self.label('','controlSubtitle');outer.addWidget(self.mode_summary)
        self.guide_forecast = self.label('', 'sectionTitle')
        self.guide_forecast.setTextInteractionFlags(
            QtCore.Qt.TextInteractionFlag.TextSelectableByMouse)
        outer.addWidget(self.guide_forecast)
        self.update_mode_summary()
        self.controls_group = QtWidgets.QWidget()
        controls = QtWidgets.QHBoxLayout(self.controls_group)
        controls.setContentsMargins(0, 20, 0, 12)
        controls.setSpacing(12)
        self.start_btn=self.button('開始釣魚',self.toggle_fishing,'fishingPrimary');self.pause_btn=self.button('結束  Esc',self.end,'fishingSecondary');controls.addWidget(self.start_btn,2);controls.addWidget(self.pause_btn,1);outer.addWidget(self.controls_group)
        self.advanced_toggle=self.button('設定  ↗',self.open_settings);self.advanced_toggle.setFixedWidth(160);self.advanced_toggle.setToolTip(self.tr('調整畫面、操作位置與活動設定'));outer.addWidget(self.advanced_toggle,0,QtCore.Qt.AlignmentFlag.AlignLeft)
        self.formation_stats = FormationStats(self.tr)
        outer.addWidget(self.formation_stats)
        self.formations_source = self.button('攻略來源 ↗', self.open_formations_source)
        self.formations_source.setToolTip('Critter Formations · critterformations.com')
        self.stats = QtWidgets.QWidget()
        stats = QtWidgets.QGridLayout(self.stats)
        stats.setContentsMargins(0, 16, 0, 0)
        stats.setHorizontalSpacing(10)
        stats.setVerticalSpacing(10)
        self.stat_titles = []
        self.stat_cards = []
        for index, (title, attr) in enumerate((('下鉤', 'cast_count'), ('結算', 'result_count'))):
            card = QtWidgets.QFrame()
            card.setObjectName('stat')
            card_layout = QtWidgets.QVBoxLayout(card)
            card_layout.setContentsMargins(14, 10, 14, 10)
            card_layout.setSpacing(3)
            caption = self.label(title, 'muted')
            self.stat_titles.append(caption)
            card_layout.addWidget(caption)
            value = self.label('—', 'statValue')
            value.setStyleSheet('font-size: 24px;')
            setattr(self, attr, value)
            card_layout.addWidget(value)
            stats.addWidget(card, 0, index)
            self.stat_cards.append(card)
        self.fishing_extra_cards = []
        self.fishing_extra_values = {}
        for index, (key, title) in enumerate((('rods_used', '消耗魚竿'),
                                               ('elapsed', '運行時間')), 1):
            card = QtWidgets.QFrame()
            card.setObjectName('stat')
            card_layout = QtWidgets.QVBoxLayout(card)
            card_layout.setContentsMargins(14, 10, 14, 10)
            card_layout.setSpacing(3)
            card_layout.addWidget(self.label(title, 'muted'))
            value = self.label('—', 'statValue')
            value.setStyleSheet('font-size: 24px;')
            self.fishing_extra_values[key] = value
            self.fishing_extra_cards.append(card)
            card_layout.addWidget(value)
            stats.addWidget(card, 0, index)
        for column in range(3):
            stats.setColumnStretch(column, 1)
        outer.addWidget(self.stats)
        outer.addWidget(self.formations_source, alignment=QtCore.Qt.AlignmentFlag.AlignLeft)
        self.entrance=QtCore.QParallelAnimationGroup(self)
        self.slide=QtCore.QPropertyAnimation(left,b'maximumWidth',self);self.slide.setStartValue(290);self.slide.setEndValue(360);self.slide.setDuration(850);self.slide.setEasingCurve(QtCore.QEasingCurve.Type.InOutCubic);self.entrance.addAnimation(self.slide)
        self.hero_animation=QtCore.QPropertyAnimation(hero,b'maximumHeight',self);self.hero_animation.setStartValue(120);self.hero_animation.setEndValue(220);self.hero_animation.setDuration(850);self.hero_animation.setEasingCurve(QtCore.QEasingCurve.Type.OutCubic);self.entrance.addAnimation(self.hero_animation);self.entrance.finished.connect(lambda:self.resizeEvent(QtGui.QResizeEvent(self.size(),self.size())));QtCore.QTimer.singleShot(0,self.entrance.start)
        outer.addStretch(1)
        body.addWidget(right,2)
        self.compact_controls=QtWidgets.QFrame();compact_row=QtWidgets.QHBoxLayout(self.compact_controls);compact_row.setContentsMargins(0,0,0,0);compact_row.setSpacing(10);self.compact_start=self.button('開始釣魚',self.toggle_fishing,'primary');self.compact_pause=self.button('結束',self.end,'danger');compact_row.addWidget(self.compact_start,2);compact_row.addWidget(self.compact_pause,1);page.addWidget(self.compact_controls);self.compact_controls.hide()
        foot=QtWidgets.QHBoxLayout();self.metrics=self.label('等待連線','muted');foot.addWidget(self.metrics,1)
        credit = self.label('Made with ♡ by 71', 'muted')
        credit.setWordWrap(False)
        foot.addWidget(credit)
        self.maintenance_button = self.button('工具維護', self.show_maintenance_menu)
        foot.addWidget(self.maintenance_button)
        self.language_button=self.button(dict(LANGUAGE_OPTIONS)[self.language],self.show_language_menu);self.language_button.setToolTip(self.tr('語言'));foot.addWidget(self.language_button)
        foot.addWidget(ResizeHandle());page.addLayout(foot)
        self.end_shortcut = QtGui.QShortcut(QtGui.QKeySequence('Escape'), self, activated=self.end)
        self.space_shortcut=QtGui.QShortcut(QtGui.QKeySequence('Space'),self,activated=self.toggle_fishing)
        self.space_shortcut.setAutoRepeat(False)
        QtWidgets.QApplication.instance().focusChanged.connect(self.update_space_shortcut)
        self.set_connected(False);self.apply_mode();self.retranslate_ui()
    def build_title_bar(self, page):
        head = self.title_layout = QtWidgets.QHBoxLayout()
        head.setSpacing(6)
        center = QtCore.Qt.AlignmentFlag.AlignVCenter
        bottom = QtCore.Qt.AlignmentFlag.AlignBottom
        self.title_brand = self.label('tt tool', 'brand')
        self.title_version = self.label(f'v{self.maintenance.version}', 'appVersion')
        self.title_subtitle = self.label('手機活動助手', 'muted')
        self.title_transport = self.label('ADB', 'muted')
        for label in (self.title_brand, self.title_version, self.title_subtitle, self.title_transport):
            label.setWordWrap(False)
            label.setSizePolicy(QtWidgets.QSizePolicy.Policy.Fixed, QtWidgets.QSizePolicy.Policy.Fixed)
        # The smaller fonts have a shallower descent than the brand face.
        # Inset their content so the painted glyphs share its visual baseline.
        self.title_version.setContentsMargins(0, 0, 0, 5)
        self.title_subtitle.setContentsMargins(0, 0, 0, 5)
        head.addWidget(self.title_brand, alignment=bottom)
        head.addWidget(self.title_version, alignment=bottom)
        head.addSpacing(8)
        head.addWidget(self.title_subtitle, alignment=bottom)
        head.addStretch()
        head.addWidget(self.title_transport, alignment=center)
        head.addSpacing(10)
        self.max_button = WindowButton('maximize', self.toggle_maximize)
        for control in (WindowButton('minimize', self.minimize_with_fade), self.max_button,
                        WindowButton('close', self.close)):
            head.addWidget(control)
        page.addLayout(head)

    def fit_title_bar(self):
        items = [self.title_layout.itemAt(index) for index in range(self.title_layout.count())]
        width = sum(item.widget().sizeHint().width() if item.widget() is not None
                    else item.sizeHint().width() for item in items)
        width += self.title_layout.spacing() * (len(items) - 1)
        margins = self.page.contentsMargins()
        available = self.centralWidget().width() - margins.left() - margins.right()
        self.title_subtitle.setVisible(available >= width)

    def show_language_menu(self):
        menu = QtWidgets.QMenu(self.language_button)
        for code,name in LANGUAGE_OPTIONS:
            action=menu.addAction(name);action.setCheckable(True);action.setChecked(code==self.language)
            action.triggered.connect(lambda checked=False,value=code:self.set_language(value))
        self.popup_footer_menu(menu, self.language_button)
    def show_maintenance_menu(self):
        menu = self.maintenance.menu(self.maintenance_button)
        menu.addSeparator()
        action = menu.addAction(self.tr('連線工具'))
        action.setEnabled(not self.busy)
        action.triggered.connect(self.show_connection_tools)
        self.popup_footer_menu(menu, self.maintenance_button)
    def popup_footer_menu(self, menu, button):
        menu.setAttribute(QtCore.Qt.WidgetAttribute.WA_TranslucentBackground)
        menu.aboutToHide.connect(menu.deleteLater)
        menu.ensurePolished()
        size = menu.sizeHint()
        menu.popup(button.mapToGlobal(QtCore.QPoint(button.width() - size.width(), -size.height() - 5)))
    def set_language(self,language,persist=True):
        if language not in dict(LANGUAGE_OPTIONS):return
        self.language=language;self.retranslate_ui()
        if persist:self.save_ui_preference('language', language)
    def save_ui_preference(self, key, value):
        self.ui_preferences[key] = value
        try:
            self.language_path.parent.mkdir(parents=True,exist_ok=True)
            tmp=self.language_path.with_suffix('.tmp')
            tmp.write_text(json.dumps(self.ui_preferences,ensure_ascii=False),encoding='utf-8')
            tmp.replace(self.language_path)
        except OSError as exc:
            self.set_text(self.detail,str(exc))
    def retranslate_ui(self):
        self.setWindowTitle(self.tr('tt tool · 手機活動助手'))
        for widget in self.findChildren(QtWidgets.QLabel)+self.findChildren(QtWidgets.QAbstractButton):
            if widget is self.language_button:continue
            source=widget.property('i18n_source')
            if isinstance(source,str):widget.setText(self.tr(source))
        self.fit_activity_modes()
        self.fit_title_bar()
        self.language_button.setText(dict(LANGUAGE_OPTIONS)[self.language]);self.language_button.setToolTip(self.tr('語言'))
        self.maintenance_button.setToolTip(f"{self.tr('工具維護')} · v{self.maintenance.version}")
        self.device.setAccessibleName(self.tr('手機裝置'))
        self.refresh_btn.setToolTip(self.tr('重新偵測裝置'))
        if self.runner and self.selected_device:
            self.title_transport.setText('ADB  ·  ' + {'usb': 'USB', 'wifi': 'Wi-Fi', 'emulator': self.tr('模擬器')}[device_transport(self.selected_device)])
        self.update_device_items()
        self.advanced_toggle.setToolTip(self.tr('調整畫面、操作位置與活動設定'))
        self.preview_label.setToolTip(self.tr('點擊放大即時預覽'));self.preview_label.setAccessibleName(self.tr('放大手機預覽'))
        if self.preview_label.image.isNull():self.preview_label.setText(self.tr(self.preview_message))
        for button in self.findChildren(WindowButton):
            name={'minimize':'最小化','maximize':'最大化或還原','close':'關閉視窗'}[button.kind]
            button.setAccessibleName(self.tr(name));button.setToolTip(self.tr(name))
        self.update_mode_summary();self.update_action_buttons()
        self.formation_stats.retranslate()
        info_label = self.tr('查看攻略陣型與持有型態')
        self.formation_info.setToolTip(info_label)
        self.formation_info.setAccessibleName(info_label)
        if self.formation_board is not None:
            self.formation_board.retranslate()
        if self._last_messages is not None:self.show_status(*self._last_messages)

    def fit_activity_modes(self):
        for button in (self.fishing_mode, self.ruins_mode, self.formations_mode):
            button.ensurePolished()
            button.setMinimumWidth(button.fontMetrics().horizontalAdvance(button.text()) + 12)
    def update_mode_summary(self):
        self.guide_forecast.setVisible(self.mode == 'formations')
        if self.mode == 'formations':
            coverage = self.guide_coverage
            if coverage is None:
                source = ('觀察辨識，不操作手機' if self.draft_settings.get('formations_observe_only', False)
                          else '依攻略重新佈陣並繼續自動戰鬥')
                self.set_text(self.mode_summary, source)
                self.set_text(self.guide_forecast, '等待辨識關卡，檢查本章攻略缺漏')
                self.guide_forecast.setToolTip('')
                self.guide_forecast.setAccessibleDescription('')
                return
            chapter = coverage['chapter']
            available = coverage['available_count']
            total = coverage['total_stages']
            source = f'第 {chapter} 章攻略：{available}/{total} 關'
            if self.draft_settings.get('formations_observe_only', False):
                source = '觀察辨識，不操作手機 · ' + source
            self.set_text(self.mode_summary, source)
            next_missing = coverage['next_missing_stage']
            if next_missing is not None:
                forecast = f'預計需手動處理：{chapter}-{next_missing}（攻略未收錄）'
            else:
                forecast = '本章攻略完整' if coverage['missing_count'] == 0 else '本章後續攻略完整'
            self.set_text(self.guide_forecast, forecast)
            missing = []
            for start, end in coverage['missing_ranges']:
                missing.append(f'{chapter}-{start}' if start == end else f'{chapter}-{start}–{end}')
            if missing:
                detail = self.tr('本章缺少攻略：') + ', '.join(missing)
            else:
                detail = self.tr('本章攻略完整')
            detail += '\n' + self.tr('僅預告攻略缺漏；遊戲自動通過時不需介入。')
            self.guide_forecast.setToolTip(detail)
            self.guide_forecast.setAccessibleDescription(detail)
            return
        if self.mode == 'ruins':
            normal=self.draft_settings['ruins_normal_threshold'];red=self.draft_settings['ruins_red_threshold']
            self.set_text(self.mode_summary,f'總勝率低於 {normal}% 撤離  ·  紅色寶藏門檻 {red}%')
            return
        limit='持續釣魚' if self.draft_settings['continuous'] else '依設定上限停止'
        human='模擬手動操作' if self.draft_settings['humanize'] else '標準操作'
        self.set_text(self.mode_summary,f'{limit}  ·  {human}')

    def update_guide_coverage(self, coverage, *, clear=False):
        """Keep confirmed chapter coverage through transient unrecognized frames."""
        if clear:
            self.guide_coverage = None
        elif coverage is not None:
            if coverage == self.guide_coverage:
                return
            self.guide_coverage = deepcopy(coverage)
        else:
            return
        self.update_mode_summary()
    def apply_mode(self):
        ruins=self.mode=='ruins'
        formations = self.mode == 'formations'
        self.set_text(self.control_title, '主線推關' if formations else '遺跡探險' if ruins else '釣魚控制')
        for name, button in (('fishing', self.fishing_mode), ('ruins', self.ruins_mode),
                             ('formations', self.formations_mode)):
            button.setObjectName('modeSelected' if self.mode == name else '')
            button.style().unpolish(button);button.style().polish(button)
        self.fit_activity_modes()
        self.formations_source.setVisible(formations)
        self.formation_stats.setVisible(formations)
        self.formation_info.setVisible(formations)
        self.stats.setVisible(not formations)
        self.stat_cards[1].setVisible(ruins)
        if ruins:
            self.stats.layout().addWidget(self.stat_cards[1], 0, 1)
        else:
            for index, card in enumerate(self.fishing_extra_cards, 1):
                self.stats.layout().addWidget(card, 0, index)
        for card in self.fishing_extra_cards:
            card.setVisible(self.mode == 'fishing')
        self.stats.layout().setColumnStretch(2, 1 if self.mode == 'fishing' else 0)
        self.advanced_toggle.setVisible(True)
        self.control_title.setVisible(True)
        self.title_spacer.changeSize(0, 12 if self.height() < 760 else 30,
                                    QtWidgets.QSizePolicy.Policy.Minimum, QtWidgets.QSizePolicy.Policy.Fixed)
        self.right_scroll.widget().layout().invalidate()
        self.set_text(self.stat_titles[0], '已開始' if ruins or formations else '下鉤')
        self.set_text(self.stat_titles[1], '已通關' if formations else '已完成' if ruins else '結算')
        self.update_mode_summary();self.update_action_buttons()
        self.fit_action_controls()
    def switch_mode(self, mode):
        if mode not in ('fishing', 'ruins', 'formations') or mode == self.mode:
            return
        if self.formation_dialog is not None:
            self.formation_dialog.close()
        previous = self.runner
        reuse_display = previous and previous.ready.is_set() and previous.adb.serial == self.selected_device
        if previous:
            self.runner = None
            previous.close()
            self.set_connected(False)
            self.clear_preview('等待手機畫面')
        self.reset_activity()
        self.pending_start = False
        self.mode = mode
        self.apply_mode()
        self.save_ui_preference('activity', mode)
        if previous:
            # The physical display size is independent of each mode's stream
            # resolution. Reuse it only for the same already connected device.
            self.set_text(self.headline, '正在切換模式')
            if reuse_display:
                try:
                    self.start_runner(self.selected_device, previous.shape)
                except (OSError, ValueError, RuntimeError) as exc:
                    self.show_connection_failure(str(exc))
            else:
                self.connect_device()

    def reset_activity(self):
        self.frame = None
        self.reset_formation_preview()
        self.update_guide_coverage(None, clear=True)
        self.update_formation_details(None, clear=True)
        self.update_session_stats(None, clear=True)
        self.cast_count.setText('—')
        self.result_count.setText('—')
        for value in self.fishing_extra_values.values():
            value.setText('—')
        self._worker_metrics = {}
        self.set_text(self.metrics, '等待連線')

    def set_connected(self,yes):
        self.connect_btn.setVisible(not yes);self.disconnect_btn.setVisible(yes)
        self.disconnect_btn.setEnabled(yes)
        self.usb_help.setVisible(not yes)
        self.device.setEnabled(not yes)
        self.refresh_btn.setEnabled(not yes and not self.busy and not self.connecting)
        transport = device_transport(self.selected_device) if yes and self.selected_device else None
        self.title_transport.setText('ADB  ·  ' + {'usb': 'USB', 'wifi': 'Wi-Fi', 'emulator': self.tr('模擬器')}[transport] if transport else 'ADB')
        self.fit_title_bar()
        self.update_action_buttons()
        self.update_connect_button()
    def update_action_buttons(self):
        connected=self.runner is not None;active=connected and self.runner.active.is_set()
        session=connected and self.runner.session_started.is_set()
        ready=connected and self.runner.ready.is_set()
        task='推關' if self.mode == 'formations' else '探險' if self.mode=='ruins' else '釣魚'
        text=('暫停' if active else '繼續' if session else '開始')+task
        for button in (self.start_btn,self.compact_start):button.setEnabled(bool(active or ready));self.set_text(button,text)
        for button in (self.pause_btn,self.compact_pause):button.setEnabled(bool(active or session))

    def fit_action_controls(self, compact=None):
        if compact is None:
            aspect = self.width() / max(1, self.height())
            compact = ((self.width() < 760 and aspect < 1.0)
                       or (self.width() < 1200 and aspect < .85))
        use_footer = compact or (self.mode == 'formations' and self.height() < 760)
        self.compact_controls.setVisible(use_footer)
        self.controls_group.setVisible(not use_footer)
        self.start_btn.setVisible(not use_footer)
        self.pause_btn.setVisible(not use_footer)
    def update_space_shortcut(self,old,new):
        command_buttons = (self.usb_help, self.maintenance_button,
                           self.language_button, self.formation_info)
        widget=new
        while widget is not None and widget is not self:
            if isinstance(widget,(QtWidgets.QLineEdit,QtWidgets.QAbstractSpinBox,QtWidgets.QComboBox,AnimatedSwitch,PhonePreview)) or widget in command_buttons:
                self.space_shortcut.setEnabled(False);return
            widget=widget.parentWidget()
        self.space_shortcut.setEnabled(True)
    def apply_settings(self,cfg):
        self.draft_settings=validate_phone_settings(deepcopy(cfg));self.update_mode_summary()
    def settings(self):
        return validate_phone_settings(deepcopy(self.draft_settings))
    def save(self):
        cfg=self.settings();tmp=self.settings_path.with_suffix('.tmp');tmp.write_text(json.dumps(cfg,ensure_ascii=False,indent=2),encoding='utf-8');tmp.replace(self.settings_path);self.saved=deepcopy(cfg);return cfg
    def open_settings(self):
        if self.mode == 'formations':
            self.open_formations_settings()
            return
        image=self.frame
        if self.runner:
            frame,_=self.runner.capture.snapshot()
            if frame is not None:image=frame.image.copy()
        dialog=VisualSettingsDialog(image,self.settings(),self.mode,parent=self,tr=self.tr)
        if dialog.exec()!=QtWidgets.QDialog.DialogCode.Accepted:return
        try:
            self.apply_settings(dialog.result_settings());self.save()
        except (OSError,ValueError,TypeError) as exc:
            self.set_text(self.detail,str(exc));return
        reset_calibration=bool(dialog.reset_device_calibration)
        if self.runner:
            self.runner.reconfigure(self.draft_settings,reset_calibration=reset_calibration)
        elif reset_calibration:
            self.pending_profile_reset.add(self.mode)
        self.set_text(self.detail,'設定已儲存並套用。' if self.runner else '設定已儲存，連線後套用。')
    def open_formations_source(self):
        stage = (self.formation_details or {}).get('stage')
        if stage is None:
            stage = (self.session_stats or {}).get('current_stage')
        if stage is None and self.guide_coverage:
            stage = [self.guide_coverage['chapter'], self.guide_coverage['stage']]
        prefix = {'zh_TW': '/zh-hant', 'ko': '/ko'}.get(self.language, '')
        chapter = stage[0] if stage else None
        path = f'{prefix}/chapter/{chapter}/' if chapter else '/'
        QtGui.QDesktopServices.openUrl(QtCore.QUrl('https://critterformations.com' + path))

    def open_formation_details(self):
        if self.mode != 'formations':
            return
        if self.formation_dialog is not None:
            self.formation_dialog.show()
            self.formation_dialog.raise_()
            self.formation_dialog.activateWindow()
            return
        dialog = FormationPopup(self.tr, self)
        dialog.formationSelected.connect(self.select_manual_formation)
        dialog.board.set_details(self.formation_details)
        self.formation_dialog, self.formation_board = dialog, dialog.board
        dialog.visibilityChanged.connect(lambda visible: self.end_shortcut.setEnabled(not visible))

        def closed(_):
            if self.formation_dialog is dialog:
                self.formation_dialog = None
                self.formation_board = None
            self.end_shortcut.setEnabled(True)

        dialog.finished.connect(closed)
        dialog.move(self.geometry().center() - dialog.rect().center())
        dialog.show()
        dialog.activateWindow()

    def select_manual_formation(self, index):
        details = self.formation_details or {}
        stage = details.get('stage')
        if (self.mode == 'formations' and self.runner is not None and stage
                and details.get('waiting_for_manual')):
            self.runner.commands.put(('select_manual_formation', (tuple(stage), index)))

    def update_formation_details(self, details, *, clear=False):
        if clear:
            self.formation_details = None
        elif details is None:
            return
        elif details == self.formation_details:
            return
        else:
            self.formation_details = deepcopy(details)
        if self.formation_board is not None:
            self.formation_board.set_details(self.formation_details)

    def update_session_stats(self, stats, *, clear=False):
        if clear:
            self.session_stats = None
        elif stats is None:
            return
        else:
            self.session_stats = deepcopy(stats)
        self.formation_stats.set_stats(self.session_stats)

    def formations_settings_dialog(self):
        dialog, content = self.maintenance.panel('主線推關設定', width=540)
        settings = self.settings()
        description = self.label('四種型態視為同一塔塔；缺少攻略或無法確認佈陣時持續等待。')
        content.addWidget(description)
        observe = QtWidgets.QCheckBox(self.tr('觀察辨識，不操作手機'))
        observe.setChecked(settings.get('formations_observe_only', False))
        content.addWidget(observe)
        humanize = QtWidgets.QCheckBox(self.tr('仿手動拖曳'))
        humanize.setChecked(settings['humanize'])
        humanize_description = self.tr('平滑拖曳，讓軌跡緩慢微幅變化，並稍微變化按下與放開位置；關閉後使用固定路徑。')
        humanize.setToolTip(humanize_description)
        humanize.setAccessibleDescription(humanize_description)
        content.addWidget(humanize)
        continuous = QtWidgets.QCheckBox(self.tr('持續推關'))
        continuous.setChecked(settings['continuous'])
        content.addWidget(continuous)
        fields = {}
        form = QtWidgets.QFormLayout()
        form.setFieldGrowthPolicy(QtWidgets.QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        for key, label, minimum, maximum in (
                ('max_casts', '佈陣後挑戰次數上限', 1, 10000),
                ('max_session_minutes', '時間上限（分鐘）', 1, 1440)):
            field = QtWidgets.QSpinBox()
            field.setRange(minimum, maximum)
            field.setValue(int(settings.get(key, 0)))
            field.setAccessibleName(self.tr(label))
            form.addRow(self.tr(label), field)
            fields[key] = field
        content.addLayout(form)
        content.addWidget(self.label('套用本關攻略仍失敗時，等待手動調整；在遊戲開始戰鬥後自動接續。', 'muted'))
        content.addWidget(self.label('暫停或結束只會停止工具操作；已開啟的遊戲內自動戰鬥仍會繼續。', 'muted'))

        def update_limits(checked):
            fields['max_casts'].setEnabled(not checked)
            fields['max_session_minutes'].setEnabled(not checked)

        continuous.toggled.connect(update_limits)
        update_limits(continuous.isChecked())
        controls = QtWidgets.QHBoxLayout()
        controls.addStretch()
        controls.addWidget(self.button('取消', dialog.reject))
        controls.addWidget(self.button('儲存並立即套用', dialog.accept, 'primary'))
        content.addLayout(controls)
        return dialog, observe, continuous, fields, humanize

    def open_formations_settings(self):
        dialog, observe, continuous, fields, humanize = self.formations_settings_dialog()
        try:
            if dialog.exec() != QtWidgets.QDialog.DialogCode.Accepted:
                return
            settings = self.settings()
            settings['formations_observe_only'] = observe.isChecked()
            settings['humanize'] = humanize.isChecked()
            settings['continuous'] = continuous.isChecked()
            for key, field in fields.items():
                settings[key] = field.value()
            self.apply_settings(settings)
            self.save()
            if self.runner:
                self.runner.reconfigure(self.draft_settings)
            self.set_text(self.detail, '設定已儲存並套用。' if self.runner else '設定已儲存，連線後套用。')
        except (OSError, ValueError, TypeError) as exc:
            self.set_text(self.detail, str(exc))
        finally:
            dialog.deleteLater()

    def observe_requested(self):
        return self.mode == 'formations' and self.draft_settings.get('formations_observe_only', False)
    def background(self, fn, done):
        if self.busy or self.closing:
            return
        self.busy = True
        epoch = self.connection_epoch
        self.connect_btn.setEnabled(False)
        self.device.setEnabled(False)
        self.refresh_btn.setEnabled(False)

        def work():
            try:
                result = fn()
            except Exception as exc:
                self.q.put((epoch, done, None, str(exc)))
            else:
                self.q.put((epoch, done, result, None))

        threading.Thread(target=work, daemon=True).start()

    def refresh(self):
        if self.runner or self.busy or self.closing:
            return
        if not shutil.which(self.adb_path):
            self.auto_connect = False
            self.show_connection_failure('找不到 ADB；請選擇 Android platform-tools 的 adb.exe')
            return

        preferred = self.preferred_device
        def work():
            adb=Adb(self.adb_path)
            try:
                devices = adb.discover_emulator_tcp(adb.devices(), preferred)
                names = {}
                for device in devices:
                    if device.state != 'device' or device.serial in self.device_names:
                        continue
                    try:
                        raw = adb.call(['-s', device.serial, 'shell', 'getprop'], timeout=2, selected=False)
                        if isinstance(raw, bytes):
                            properties = dict(re.findall(r'^\[([^]]+)\]: \[([^]]*)\]$',
                                                         raw.decode('utf-8', 'replace').replace('\r\n', '\n'), re.MULTILINE))
                            name = (properties.get('ro.product.marketname') or
                                    properties.get('ro.product.vendor.marketname') or
                                    properties.get('ro.config.marketing_name') or '')
                            if device_transport(device.serial) == 'emulator':
                                evidence = ' '.join(properties.get(key, '') for key in
                                                    ('ro.product.brand', 'ro.product.manufacturer',
                                                     'ro.hardware', 'ro.build.display.id')).lower()
                                if 'ldplayer' in evidence or 'leidian' in evidence:
                                    name = '雷電模擬器'
                            if name:
                                names[device.serial] = name
                    except (OSError, ValueError):
                        pass
                return devices, names
            finally:adb.close()
        def done(result):
            devices, names = result
            self.device_names.update(names)
            self.usb_help.show()
            self.devices = devices
            authorized = [d.serial for d in devices if d.state == 'device']
            if self.preferred_device in authorized:
                self.selected_device = self.preferred_device
            elif self.preferred_device is not None:
                self.selected_device = None
            elif self.selected_device not in authorized:
                self.selected_device = authorized[0] if len(authorized) == 1 else None
            self.update_device_items()
            if (self.auto_connect and self.selected_device in authorized
                    and (len(authorized) == 1 or self.preferred_device is not None)):
                self.connect_device()
                return
            if any(d.serial == self.preferred_device and d.state == 'unauthorized' for d in devices):
                self.set_text(self.headline, '待手機授權')
                self.set_text(self.detail, '解鎖手機，並在提示中允許這台電腦進行 USB 偵錯。')
                return
            if self.preferred_device is not None and self.preferred_device not in authorized:
                self.set_text(self.headline, '等待上次選擇的手機重新連線')
                self.set_text(self.detail, '若要改用其他裝置，請從清單選擇並連線。')
                return
            self.set_text(self.headline,'選擇手機' if devices else '未偵測到手機')
            if authorized:
                detail = '請選擇已授權的裝置並連線。'
            elif any(device.state == 'unauthorized' for device in devices):
                detail = '解鎖手機，並在提示中允許這台電腦進行 USB 偵錯。'
            else:
                detail = '請確認 USB 連線或無線偵錯，並重新整理裝置。'
            self.set_text(self.detail, detail)
        self.background(work,done)
    def update_device_items(self):
        self.device.clear()
        placeholder = '選擇手機' if self.devices else '未偵測到手機'
        self.device.addItem(self.tr(placeholder))
        states = {'device': '可連線', 'unauthorized': '待手機授權', 'offline': '離線'}
        for device in self.devices:
            status = self.tr(states.get(device.state, device.state))
            model = self.device_names.get(device.serial) or next(
                (item[6:].replace('_', ' ') for item in getattr(device, 'detail', '').split()
                 if item.startswith('model:')), '')
            if not model and device_transport(device.serial) == 'emulator':
                model = self.tr('模擬器')
            transport = device_transport(device.serial)
            transport_label = {'usb': 'USB', 'wifi': 'Wi-Fi', 'emulator': self.tr('模擬器')}[transport]
            label = f'{model}  ·  {transport_label}  ·  {device.serial}' if model else f'{transport_label}  ·  {device.serial}'
            self.device.addItem(transport_icon(transport), f'{label}  ·  {status}', device.serial)
            self.device.setItemData(self.device.count()-1, f'{label}  ·  {status}', QtCore.Qt.ToolTipRole)
        self.device.setCurrentIndex(max(0, self.device.findData(self.selected_device)))
        self.update_connect_button()

    def update_connect_button(self):
        serial = self.device.currentData()
        authorized = any(d.serial == serial and d.state == 'device' for d in self.devices)
        self.connect_btn.setEnabled(authorized and not self.runner and not self.busy and not self.connecting)

    def select_device_item(self, index):
        value = self.device.itemData(index)
        if isinstance(value, str) or value is None:
            self.selected_device = value
            self.preferred_device = value
            self.update_connect_button()
            if self.connect_btn.isEnabled():
                self.set_text(self.headline, '可連線')
                self.set_text(self.detail, '請選擇已授權的裝置並連線。')
            elif value:
                self.set_text(self.headline, '請選擇已授權的手機。')
                self.set_text(self.detail, '請確認 USB 連線或無線偵錯，並重新整理裝置。')
            return
        self.device.setCurrentIndex(max(0, self.device.findData(self.selected_device)))
        if value == self.SCAN_ACTION:
            self.refresh()
        elif value == self.TOOLS_ACTION:
            self.show_connection_tools()
    def scan_if_needed(self):
        if (self.auto_connect and not self.runner and not self.busy
                and not self.device.view().isVisible()
                and QtWidgets.QApplication.activeModalWidget() is None):
            self.refresh()
    def connect_device(self):
        if self.busy or self.connecting or self.runner or self.closing:
            return
        serial = self.device.currentData()
        if not any(device.serial == serial and device.state == 'device' for device in self.devices):
            self.set_text(self.detail,'請選擇已授權的手機。');return
        # A deliberate new connection re-enables discovery after Disconnect.
        # Remember the choice before capture so a failed first capture cannot
        # cause a later scan to silently select a different device.
        self.selected_device = self.preferred_device = serial
        self.auto_connect = True
        if not shutil.which(self.ffmpeg_path):
            self.auto_connect = False
            self.show_connection_failure('找不到 FFmpeg，請在連線工具中指定位置')
            return
        self.remember_connection_diagnostic('')
        self.connecting = True
        self.set_text(self.headline, '正在連線手機')
        self.set_text(self.detail, '正在載入手機畫面。')
        self.connect_btn.hide()
        self.disconnect_btn.show()
        self.disconnect_btn.setEnabled(True)

        def work():
            adb=Adb(self.adb_path,serial)
            try:
                for attempt in range(2):
                    try:
                        return adb.capture(timeout=2)
                    except OSError as exc:
                        if attempt == 1 or not FormationsRunner._transient_connection_error(exc):
                            raise
                        time.sleep(.3)
            finally:
                adb.close()
        def done(frame):
            self.connecting = False
            if frame.image.shape[0] < frame.image.shape[1]:
                self.show_connection_failure('請將手機轉為直向。')
                return
            # Mode and settings may change during the initial screenshot.
            self.start_runner(serial, frame.image.shape[:2])

        self.background(work, done)

    def start_runner(self, serial, shape):
        cfg = self.settings()
        if self.mode in self.pending_profile_reset:
            DeviceProfileStore().clear(serial, shape, self.mode, cfg['crop'])
            self.pending_profile_reset.discard(self.mode)
        runner_type = {'fishing': PhoneRunner, 'ruins': RuinsRunner,
                       'formations': FormationsRunner}[self.mode]
        runner = runner_type(self.adb_path, serial, cfg, shape, ffmpeg=self.ffmpeg_path)
        runner.full_preview.set()
        try:
            runner.start()
        except (OSError, ValueError, RuntimeError):
            runner.close()
            raise
        self.runner = runner
        self.selected_device = self.preferred_device = serial
        self.remember_connection_diagnostic('')
        self.clear_preview('等待手機畫面')
        self.toggle_preview(self.preview.isChecked())
        self.set_connected(True)
        self.set_text(self.headline, '等待手機畫面')
        self.set_text(self.detail, '等待第一張可用畫面')

    def toggle_fishing(self):
        if self.runner and self.runner.active.is_set():self.pause()
        else:self.start()
    def start(self):
        if not self.runner or not self.runner.ready.is_set() or self.runner.active.is_set():return
        if self.runner.session_started.is_set():
            self.runner.arm(self.observe_requested());return
        try:cfg=self.save()
        except (ValueError,OSError) as exc:self.set_text(self.detail,str(exc));return
        if cfg!=self.runner.settings:self.runner.reconfigure(cfg)
        self.runner.arm(self.observe_requested())
    def pause(self):
        if self.runner:self.runner.pause();self.set_text(self.headline,'已暫停')
    def end(self):
        if self.runner:self.runner.end();self.set_text(self.headline,'已結束')
    def disconnect(self):
        self.connection_epoch += 1
        self.busy = self.connecting = False
        self.auto_connect = self.pending_start = False
        if self.runner:
            self.runner.close()
            self.runner = None
        if self.formation_dialog is not None:
            self.formation_dialog.close()
        self.reset_activity()
        self.clear_preview('已中斷連線')
        self.set_connected(False)
        self.set_text(self.headline, '已中斷連線')
        self.set_text(self.detail, '請選擇已授權的裝置並連線。')

    def clear_preview(self, message):
        self.reset_formation_preview()
        self.preview_message = message
        for preview in (self.preview_label, self.zoom_preview):
            if preview is not None:
                preview.clear()
                preview.setText(self.tr(message))

    def reset_formation_preview(self):
        self._preview_runner = None
        self._preview_capture = None
        self._preview_token = None
        self._preview_captured_at = None
        self._metrics_updated_at = 0.

    def show_preview_image(self, image):
        self.frame = image
        copied = QtGui.QImage(image.data, image.shape[1], image.shape[0], image.strides[0],
                              QtGui.QImage.Format.Format_BGR888).copy()
        self.preview_label.setImage(copied)
        if self.zoom_preview:
            self.zoom_preview.setImage(copied)

    def poll_formation_preview(self):
        """Paint the latest raw frame without waiting for recognition or input."""
        runner = self.runner
        if self.mode != 'formations' or runner is None or not self.preview.isChecked():
            return
        capture = runner.capture
        if runner is not self._preview_runner or capture is not self._preview_capture:
            self.clear_preview('等待手機畫面')
            self._preview_runner = runner
            self._preview_capture = capture
            self._worker_metrics = {}
        frame = runner.preview_snapshot()
        if runner is not self.runner or capture is not runner.capture:
            return
        now = time.perf_counter()
        if (not isinstance(frame, Frame) or runner.stop.is_set()
                or capture.stop.is_set() or capture.error is not None
                or now - frame.captured_at > runner.settings['max_frame_age']):
            if not self.preview_label.image.isNull():
                self.clear_preview('等待手機畫面')
            self.update_metrics()
            return
        token = (frame.sequence, frame.received_at)
        if token != self._preview_token:
            self.show_preview_image(frame.image)
            self._preview_token = token
            self._preview_captured_at = frame.captured_at
        self.update_metrics()

    def update_metrics(self, latest=None):
        if latest is not None:
            self._worker_metrics = {
                key: latest.get(key, 0.)
                for key in ('capture_fps', 'fps', 'age_ms', 'recognition_at')
            }
        now = time.perf_counter()
        if self.mode == 'formations' and latest is None and now - self._metrics_updated_at < .1:
            return
        self._metrics_updated_at = now
        metrics = self._worker_metrics
        capture_fps = metrics.get('capture_fps', 0.)
        recognition_fps = metrics.get('fps', 0.)
        age_ms = metrics.get('age_ms', 0.)
        if self.mode == 'formations':
            recognition_at = metrics.get('recognition_at')
            if recognition_at and now - recognition_at > .5:
                recognition_fps = 0.
            if self.preview.isChecked():
                if self._preview_captured_at is not None:
                    age_ms = max(0., (now - self._preview_captured_at) * 1000)
                else:
                    capture_fps = 0.
        times = self.preview_label.paint_times
        preview_fps = ((len(times) - 1) / (times[-1] - times[0])
                       if len(times) > 1 and times[-1] > times[0] and now - times[-1] < .5 else 0.)
        self.set_text(self.metrics,
                      f'擷取 {capture_fps:.1f} fps  ·  辨識 {recognition_fps:.1f} fps  ·  '
                      f'預覽 {preview_fps:.1f} fps  ·  畫面年齡 {age_ms:.0f} ms')

    def toggle_preview(self,checked):
        if self.runner:
            if checked:self.runner.preview.set()
            else:self.runner.preview.clear()
        if not checked:
            self.clear_preview('預覽已關閉')
    def open_preview(self):
        if self.preview_label.image.isNull():return
        if self.zoom_dialog:
            self.zoom_dialog.raise_();self.zoom_dialog.activateWindow();return
        dialog=QtWidgets.QDialog(self);dialog.setWindowTitle(self.tr('即時手機畫面'));dialog.setWindowFlags(QtCore.Qt.WindowType.Dialog | QtCore.Qt.WindowType.FramelessWindowHint);dialog.setAttribute(QtCore.Qt.WidgetAttribute.WA_TranslucentBackground);dialog.setAttribute(QtCore.Qt.WidgetAttribute.WA_DeleteOnClose)
        available=QtWidgets.QApplication.primaryScreen().availableGeometry();dialog.resize(min(600,available.width()-60),min(1000,available.height()-60))
        layout=QtWidgets.QVBoxLayout(dialog);layout.setContentsMargins(0,0,0,0);card=self.card();layout.addWidget(card);inside=QtWidgets.QVBoxLayout(card);inside.setContentsMargins(20,20,20,20);head=QtWidgets.QHBoxLayout();head.addWidget(self.label('即時手機畫面','heading'));head.addStretch();head.addWidget(self.button('關閉',dialog.close));inside.addLayout(head)
        preview=PhonePreview();preview.setImage(self.preview_label.image);preview.setToolTip('');preview.setCursor(QtCore.Qt.CursorShape.ArrowCursor);preview.setFocusPolicy(QtCore.Qt.FocusPolicy.NoFocus);inside.addWidget(preview,1)
        self.zoom_dialog,self.zoom_preview=dialog,preview
        def closed(_):self.zoom_dialog=None;self.zoom_preview=None
        dialog.finished.connect(closed);dialog.show()
    def show_usb_help(self):
        screen = self.screen().availableGeometry()
        dialog, content = self.maintenance.panel('USB 連線教學', width=min(600, screen.width()-40))
        brands = DisclosureComboBox(dialog)
        brands.setAccessibleName(self.tr('手機品牌'))
        for key, label in BRANDS:
            brands.addItem(self.tr('其他 Android 手機') if key == 'other' else label, key)
        content.addWidget(brands)
        scroll = QtWidgets.QScrollArea(dialog)
        scroll.setWidgetResizable(True)
        scroll.setFixedHeight(max(140, min(270, screen.height()-260)))
        card = self.card()
        steps = QtWidgets.QVBoxLayout(card)
        steps.setContentsMargins(20, 16, 20, 16)
        steps.setSpacing(12)
        scroll.setWidget(card)
        content.addWidget(scroll)
        source = ''

        def show_steps():
            nonlocal source
            while steps.count():
                previous = steps.takeAt(0).widget()
                previous.hide()
                previous.deleteLater()
            instructions, source = guide_for(brands.currentData(), self.language)
            for index, instruction in enumerate(instructions, start=1):
                label = self.label(f'{index}.  {instruction}')
                label.setTextFormat(QtCore.Qt.TextFormat.PlainText)
                steps.addWidget(label)

        brands.currentIndexChanged.connect(show_steps)
        show_steps()
        actions = QtWidgets.QHBoxLayout()
        official = self.button('官方說明', lambda: QtGui.QDesktopServices.openUrl(QtCore.QUrl(source)))
        actions.addWidget(official)
        actions.addStretch()
        actions.addWidget(self.button('關閉', dialog.accept, 'primary'))
        content.addLayout(actions)
        dialog.finished.connect(dialog.deleteLater)
        dialog.open()
    def remember_connection_diagnostic(self, detail):
        self.connection_diagnostic = detail
        self.detail.setToolTip('<pre>' + html.escape(detail) + '</pre>' if detail else '')

    def show_connection_failure(self, error):
        self.pending_start = self.connecting = False
        self.set_connected(False)
        if not self.connection_diagnostic:
            self.remember_connection_diagnostic(error)
        self.set_text(self.headline, '連線未完成')
        self.set_text(self.detail, error)
        self.usb_help.hide()

    def show_connection_tools(self):
        if self.busy:
            return
        dialog, content = self.maintenance.panel('連線工具', width=min(660, self.screen().availableGeometry().width()-40))
        content.addWidget(self.label('選擇已下載的執行檔，或從官方網站取得工具。'))
        tools = (
            ('adb_path', 'adb', 'ADB', 'https://developer.android.com/tools/releases/platform-tools'),
            ('ffmpeg_path', 'ffmpeg', 'FFmpeg', 'https://ffmpeg.org/download.html#build-windows'),
        )
        for key, command, name, url in tools:
            content.addWidget(self.label(name, 'heading'))
            location = self.label('', 'muted')
            location.setTextFormat(QtCore.Qt.TextFormat.PlainText)
            location.setTextInteractionFlags(QtCore.Qt.TextInteractionFlag.TextSelectableByMouse)
            content.addWidget(location)
            self.update_tool_location(key, location)
            row = QtWidgets.QHBoxLayout()
            row.addWidget(self.button('下載', lambda link=url: QtGui.QDesktopServices.openUrl(QtCore.QUrl(link))))
            row.addStretch()
            row.addWidget(self.button('自動尋找', lambda k=key, c=command, label=location:
                                      self.set_tool_path(k, c, label)))
            row.addWidget(self.button('選擇執行檔…', lambda k=key, c=command, label=location:
                                      self.browse_tool(dialog, k, c, label)))
            content.addLayout(row)
        if self.connection_diagnostic:
            content.addWidget(self.label('串流診斷', 'heading'))
            diagnostic = QtWidgets.QPlainTextEdit(self.connection_diagnostic, dialog)
            diagnostic.setReadOnly(True)
            diagnostic.setAccessibleName(self.tr('串流診斷'))
            diagnostic.setFixedHeight(88)
            content.addWidget(diagnostic)

        def open_usb_guide():
            dialog.accept()
            self.show_usb_help()

        actions = QtWidgets.QHBoxLayout()
        actions.addWidget(self.button('USB 連線教學', open_usb_guide))
        actions.addStretch()
        actions.addWidget(self.button('關閉', dialog.reject))
        actions.addWidget(self.button('檢查並重試', lambda: self.retry_connection(dialog), 'primary'))
        content.addLayout(actions)
        dialog.finished.connect(dialog.deleteLater)
        dialog.open()

    def update_tool_location(self, key, location):
        resolved = shutil.which(getattr(self, key))
        location.setText(resolved or self.tr('找不到執行檔'))

    def browse_tool(self, dialog, key, command, location):
        resolved = shutil.which(getattr(self, key))
        start = (str(Path(resolved).parent) if resolved else
                 QtCore.QStandardPaths.writableLocation(QtCore.QStandardPaths.StandardLocation.DownloadLocation))
        filename = command + '.exe'
        path, _ = QtWidgets.QFileDialog.getOpenFileName(
            dialog, self.tr('選擇執行檔…'), start, f'{command} ({filename})',
        )
        if path and Path(path).name.casefold() == filename and Path(path).is_file():
            self.set_tool_path(key, path, location)

    def set_tool_path(self, key, path, location):
        setattr(self, key, path)
        self.save_ui_preference(key, None if path in ('adb', 'ffmpeg') else path)
        self.update_tool_location(key, location)

    def retry_connection(self, dialog):
        executables = ((self.adb_path, 'adb', 'version'), (self.ffmpeg_path, 'FFmpeg', '-version'))
        dialog.accept()
        self.set_text(self.headline, '正在檢查連線工具')

        def probe():
            flags = getattr(subprocess, 'CREATE_NO_WINDOW', 0)
            for path, name, argument in executables:
                resolved = shutil.which(path)
                try:
                    if resolved is None:
                        return name
                    subprocess.run([resolved, argument], timeout=4, check=True, stdout=subprocess.DEVNULL,
                                   stderr=subprocess.DEVNULL, creationflags=flags)
                except (OSError, subprocess.SubprocessError):
                    return name
            return None

        def done(failed):
            if failed:
                self.show_connection_failure('無法啟動連線工具，請確認執行檔位置 · ' + failed)
            else:
                self.auto_connect = True
                self.refresh()

        self.background(probe, done)

    def show_status(self,status,state,reason):
        self._last_messages=(status,state,reason);self._rendering_status=True
        headline = ('等待手動調整' if self.mode == 'formations'
                    and status == '等待手動調整佈陣；請在遊戲中開始戰鬥' else status)
        try:
            if self.headline.text()!=self.tr(headline):
                self.set_text(self.headline,headline);self.status_animation.stop();self.status_effect.setOpacity(.25);self.status_animation.setEndValue(1);self.status_animation.start();target=self.headline.pos();self.status_slide.stop();self.status_slide.setStartValue(target+QtCore.QPoint(0,7));self.status_slide.setEndValue(target);self.status_slide.start()
            self.detail.setProperty('i18n_source',None)
            text=self.tr(state) if not reason or reason==status else self.tr(state)+' · '+self.tr(reason)
            if self.detail.text()!=text:self.detail.setText(text)
        finally:self._rendering_status=False
    def poll(self):
        while not self.q.empty():
            epoch, done, result, error = self.q.get()
            if epoch != self.connection_epoch or self.closing:
                continue
            self.busy = False
            self.refresh_btn.setEnabled(self.runner is None and not self.connecting)
            self.device.setEnabled(self.runner is None)
            self.connect_btn.setEnabled(self.runner is None)
            if error is not None:
                if self.connecting:
                    self.auto_connect = FormationsRunner._transient_connection_error(error)
                self.show_connection_failure(error)
            else:
                try:
                    done(result)
                except (OSError, ValueError, RuntimeError) as exc:
                    self.show_connection_failure(str(exc))
        self.update_action_buttons()
        if not self.runner:return
        self.poll_formation_preview()
        latest=None
        failure=None
        while not self.runner.messages.empty():
            message=self.runner.messages.get_nowait()
            if 'error' in message:
                failure=message
            latest=message
        if failure is not None:
            latest=failure
        if not latest:return
        if latest.get('diagnostic'):
            self.remember_connection_diagnostic(latest['diagnostic'])
        if 'error' in latest:
            retry = FormationsRunner._transient_connection_error(latest['error'])
            self.disconnect()
            self.auto_connect = retry
            self.show_connection_failure(latest['error'])
            return
        if self.pending_start and self.runner.ready.is_set():
            self.pending_start = False
            self.runner.arm(self.observe_requested())
        if self.mode == 'formations':
            self.update_guide_coverage(latest.get('guide_coverage'))
            self.update_formation_details(latest.get('formation_details'))
            self.update_session_stats(latest.get('session_stats'))
        self.show_status(latest['status'],latest['state'],latest['reason'])
        if self.mode != 'formations' and latest['image'] is not None and self.preview.isChecked():
            self.show_preview_image(latest['image'])
        self.update_metrics(latest)
        self.cast_count.setText(str(latest['casts']));self.result_count.setText(str(latest['results']))
        if self.mode == 'fishing' and latest.get('rods_used') is not None:
            self.fishing_extra_values['rods_used'].setText(str(latest['rods_used']))
        if self.mode == 'fishing' and latest.get('elapsed') is not None:
            seconds = latest['elapsed']
            self.fishing_extra_values['elapsed'].setText(f'{seconds // 3600:02}:{seconds // 60 % 60:02}:{seconds % 60:02}')
    def toggle_maximize(self):
        # Translucent frameless windows do not reliably report Windows' native
        # maximized state. Keep explicit geometry and respect our size limits.
        if self.window_expanded:
            if self.restore_rect is not None:self.setGeometry(self.restore_rect)
            self.window_expanded=False;self.max_button.setExpanded(False)
        else:
            self.restore_rect=QtCore.QRect(self.geometry())
            screen=self.windowHandle().screen() if self.windowHandle() else QtWidgets.QApplication.primaryScreen()
            area=screen.availableGeometry();width=min(self.maximumWidth(),area.width());height=min(self.maximumHeight(),area.height())
            self.setGeometry(area.x()+(area.width()-width)//2,area.y()+(area.height()-height)//2,width,height)
            self.window_expanded=True;self.max_button.setExpanded(True)
    def resizeEvent(self,event):
        super().resizeEvent(event)
        if not hasattr(self,'body') or not hasattr(self,'title_spacer'):return
        aspect=self.width()/max(1,self.height())
        compact=(self.width()<760 and aspect<1.0) or (self.width()<1200 and aspect<.85)
        short=self.height()<760
        self.title_spacer.changeSize(0,12 if short else 30,QtWidgets.QSizePolicy.Policy.Minimum,QtWidgets.QSizePolicy.Policy.Fixed)
        self.right_scroll.widget().layout().invalidate()
        hero_direction=QtWidgets.QBoxLayout.Direction.LeftToRight if self.width()>=1100 and not compact else QtWidgets.QBoxLayout.Direction.TopToBottom
        if self.hero_layout.direction()!=hero_direction:self.hero_layout.setDirection(hero_direction)
        side=max(20 if short else 28,(self.width()-1680)//2)
        self.page.setContentsMargins(side,16 if short else 24,side,16 if short else 24)
        self.page.setSpacing(12 if short else 18)
        self.fit_title_bar()
        self.hero_layout.setContentsMargins(20 if short else 24,10 if short else 18,20 if short else 24,10 if short else 18)
        self.hero_layout.setSpacing(8 if short else 14)
        desired=QtWidgets.QBoxLayout.Direction.TopToBottom if compact else QtWidgets.QBoxLayout.Direction.LeftToRight
        if self.body.direction()!=desired:
            self.body.setDirection(desired)
            if not self.preview_label.image.isNull():
                self.preview_label.reveal.stop();self.preview_label.reveal.setStartValue(.72);self.preview_label.reveal.setEndValue(1.0);self.preview_label.reveal.start()
        self.fit_action_controls(compact)
        self.left.setMaximumWidth(16777215 if compact else 440 if self.width()>=1500 else 360)
        self.preview_label.setMinimumHeight(140 if compact else 180)
        self.left.setMaximumHeight(500 if compact else 16777215)
        self.left.setMinimumHeight(max(260,min(430,self.height()-(345 if short else 385))) if compact else 0)
        self.right.setMinimumHeight(500 if compact else 0)
    def mousePressEvent(self,event):
        if event.button()==QtCore.Qt.MouseButton.LeftButton and event.position().y()<65:
            self.drag_pos=event.globalPosition().toPoint()-self.frameGeometry().topLeft();event.accept()
    def mouseMoveEvent(self,event):
        if self.drag_pos is not None and event.buttons() & QtCore.Qt.MouseButton.LeftButton:
            self.move(event.globalPosition().toPoint()-self.drag_pos);event.accept()
    def mouseReleaseEvent(self,event):
        self.drag_pos=None
    @staticmethod
    def motion_enabled():
        if sys.platform != 'win32' or QtGui.QGuiApplication.platformName() != 'windows':
            return False
        import ctypes
        animation = ctypes.c_int()
        succeeded = ctypes.windll.user32.SystemParametersInfoW(0x1042, 0, ctypes.byref(animation), 0)
        return bool(succeeded and animation.value)
    def fade_window(self, target, action=None):
        self.window_fade.stop()
        self.fade_action = action
        self.window_fade.setStartValue(self.windowOpacity())
        self.window_fade.setEndValue(target)
        self.window_fade.setDuration(250 if target else 180)
        curve = QtCore.QEasingCurve.Type.OutCubic if target else QtCore.QEasingCurve.Type.InCubic
        self.window_fade.setEasingCurve(curve)
        self.window_fade.start()
    def showEvent(self, event):
        if self.motion_enabled() and not self.isMinimized() and self.fade_action != 'close':
            self.setWindowOpacity(0)
            self.fade_window(1)
        elif self.fade_action is None:
            self.setWindowOpacity(1)
        super().showEvent(event)
    def changeEvent(self, event):
        if (event.type() == QtCore.QEvent.Type.WindowStateChange
                and event.oldState() & QtCore.Qt.WindowState.WindowMinimized
                and not self.isMinimized() and self.motion_enabled()):
            self.setWindowOpacity(0)
            self.fade_window(1)
        super().changeEvent(event)
    def minimize_with_fade(self):
        if self.fade_action is not None or self.isMinimized():
            return
        if self.motion_enabled():
            self.fade_window(0, 'minimize')
        else:
            self.showMinimized()
    def finish_window_fade(self):
        action, self.fade_action = self.fade_action, None
        if action == 'minimize':
            self.showMinimized()
            self.setWindowOpacity(1)
        elif action == 'close':
            self.close_after_fade = True
            self.close()
    def closeEvent(self,event):
        self.closing = True
        self.auto_connect = self.pending_start = False
        self.discovery_timer.stop()
        for dialog in self.findChildren(QtWidgets.QDialog):
            if dialog.isVisible():
                dialog.reject()
        if not self.close_after_fade and self.isVisible() and not self.isMinimized() and self.motion_enabled():
            event.ignore()
            if self.fade_action != 'close':
                self.fade_window(0, 'close')
            return
        self.window_fade.stop()
        self.close_after_fade = False
        self.fade_action = None
        if self.runner:
            self.runner.close()
            self.runner = None
        super().closeEvent(event)

def watch_installer_close_request(app, window):
    import ctypes
    from ctypes import wintypes

    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel.CreateMutexW.argtypes = (ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR)
    kernel.CreateMutexW.restype = wintypes.HANDLE
    kernel.CreateEventW.argtypes = (ctypes.c_void_p, wintypes.BOOL, wintypes.BOOL, wintypes.LPCWSTR)
    kernel.CreateEventW.restype = wintypes.HANDLE
    kernel.WaitForSingleObject.argtypes = (wintypes.HANDLE, wintypes.DWORD)
    kernel.WaitForSingleObject.restype = wintypes.DWORD
    kernel.CloseHandle.argtypes = (wintypes.HANDLE,)
    kernel.CloseHandle.restype = wintypes.BOOL

    mutex = kernel.CreateMutexW(None, False, INSTALL_RUNNING_MUTEX)
    if mutex and ctypes.get_last_error() == 183:  # ERROR_ALREADY_EXISTS
        kernel.CloseHandle(mutex)
        window.auto_connect = False
        window.pending_start = False
        window.maintenance.dialog('tt tool', 'tt tool 已開啟，請從工作列返回。')
        return False
    event = kernel.CreateEventW(None, False, False, INSTALL_CLOSE_EVENT)
    poll = QtCore.QTimer(window)
    if event:
        def close_if_requested():
            if kernel.WaitForSingleObject(event, 0) == 0:  # WAIT_OBJECT_0
                window.close()

        poll.timeout.connect(close_if_requested)
        poll.start(100)

    def release_resources():
        poll.stop()
        for handle in (event, mutex):
            if handle:
                kernel.CloseHandle(handle)

    app.aboutToQuit.connect(release_resources)
    return True

def main(icon_path=None, *, install_root=None):
    if sys.platform == 'win32':
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_USER_MODEL_ID)
    app = QtWidgets.QApplication([arg for arg in sys.argv if arg not in ('--ruins', '--formations', '--start')])
    app.setStyleSheet(STYLE)
    if icon_path is None:
        icon_path = Path(__file__).resolve().parent / 'packaging/tt-tool.ico'
    if Path(icon_path).is_file():
        app.setWindowIcon(QtGui.QIcon(str(icon_path)))
    mode = 'formations' if '--formations' in sys.argv else 'ruins' if '--ruins' in sys.argv else None
    window = FishingWindow(mode, '--start' in sys.argv, install_root=install_root)
    if sys.platform == 'win32' and install_root is not None and not watch_installer_close_request(app, window):
        return
    window.preferred_device = os.environ.pop('TT_TOOL_PREFERRED_DEVICE', None) or None
    window.show()
    sys.exit(app.exec())
if __name__=='__main__':main()
