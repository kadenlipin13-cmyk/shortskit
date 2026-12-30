"""Studio's custom icons, type and colors."""

from PySide6.QtCore import QByteArray, Qt
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

DARK = {
    "bg": "#101115",
    "panel": "#1A1C22",
    "field": "#252830",
    "line": "#33363F",
    "text": "#F2F3F6",
    "muted": "#A4A8B8",
    "accent": "#D0FA69",
    "active": "#32392A",
    "accent_text": "#D0FA69",
}
LIGHT = {
    "bg": "#E9EBEF",
    "panel": "#FFFFFF",
    "field": "#F2F3F6",
    "line": "#D6D9E1",
    "text": "#171923",
    "muted": "#596074",
    "accent": "#B8E940",
    "active": "#E4F3C7",
    "accent_text": "#436200",
}

PATHS = {
    "search": "M17 10A7 7 0 1 1 3 10A7 7 0 1 1 17 10 M15 15L22 22",
    "expand": "M9 3H3V9 M15 3H21V9 M3 15V21H9 M21 15V21H15",
    "undo": "M9 5L3 11L9 17 M4 11H14Q21 11 21 19",
    "redo": "M15 5L21 11L15 17 M20 11H10Q3 11 3 19",
    "export": "M12 15V3 M7 8L12 3L17 8 M4 14V20H20V14",
    "import": "M12 3V15 M7 10L12 15L17 10 M4 14V20H20V14",
    "play": "M6 4L20 12L6 20Z",
    "pause": "M7 5V19M17 5V19",
    "back": "M5 5V19 M19 5L8 12L19 19Z",
    "next": "M19 5V19 M5 5L16 12L5 19Z",
    "sun": "M17 12A5 5 0 1 1 7 12A5 5 0 1 1 17 12 M12 1V3M12 21V23M1 12H3M21 12H23M4 4L6 6M18 18L20 20M4 20L6 18M18 6L20 4",
    "moon": "M20 15A9 9 0 0 1 9 4A9 9 0 1 0 20 15Z",
    "video": "M3 5H16V19H3Z M16 10L22 6V18L16 14",
    "words": "M5 6V4H19V6M12 4V20M8 20H16",
    "voice": "M9 6A3 3 0 1 1 15 6V11A3 3 0 0 1 9 11Z M5 10A7 7 0 0 0 19 10M12 17V21M9 21H15",
    "fx": "M3 10V14 M7 6V18M11 3V21 M15 8V16 M19 5V19 M23 10V14",
    "trash": "M4 6H20M9 6V3H15V6 M6 6L7 21H17L18 6M10 10V17M14 10V17",
    "plus": "M4 12H20M12 4V20",
    "minus": "M4 12H20",
    "save": "M4 3H16L21 8V21H3V3Z M8 3V9H16V3 M8 21V14H16V21",
    "file": "M2 6H10L12 8H22V20H2Z",
    "photo": "M3 4H21V20H3Z M3 17L9 11L14 16L17 13L21 17M15 8H16",
    "library": "M3 4H9V10H3Z M15 4H21V10H15Z M3 15H9V21H3Z M15 15H21V21H15Z",
    "script": "M5 4H19M5 9H19M5 14H19M5 19H13",
    "sound": "M3 9H7L12 5V19L7 15H3Z M16 8Q20 12 16 16M19 5Q25 12 19 19",
    "mute": "M3 9H7L12 5V19L7 15H3Z M16 9L22 15M22 9L16 15",
    "sparkles": "M12 3L14.2 9.2L20.5 11.5L14.2 13.8L12 20L9.8 13.8L3.5 11.5L9.8 9.2Z M19 4V7M17.5 5.5H20.5",
    "safezone": "M4 8V4H8 M16 4H20V8 M20 16V20H16 M8 20H4V16 M8 9H16V15H8Z",
    "loop": "M17 2L21 6L17 10 M3 11V9A4 4 0 0 1 7 5H21 M7 22L3 18L7 14 M21 13V15A4 4 0 0 1 17 19H3",
    "bolt": "M13 2L4 14H11L10 22L20 10H13Z",
}


def pix(svg, size):
    p = QPixmap(size, size)
    p.fill(Qt.transparent)
    painter = QPainter(p)
    QSvgRenderer(QByteArray(svg.encode())).render(painter)
    painter.end()
    return p


def mark(size=128):
    return pix(
        """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64"><rect width="64" height="64" rx="16" fill="#D0FA69"/>
    <path fill="#171A10" d="M17 12H52L45 23H24L42 33L36 43L11 29Z M19 41H31L49 31L43 52H12Z"/>
    </svg>""",
        size,
    )


def icon(name, color):
    return QIcon(
        pix(
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path d="{PATHS[name]}" stroke="{color}" fill="{color if name == "play" else "none"}" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"/></svg>',
            36,
        )
    )


def sheet(c):
    return """
QWidget {{color:{text}; font-size:13px;}}
QMainWindow, #workspace {{background:{bg};}}
#panel, QMenu, QDialog, QScrollArea {{background:{panel};}}
#panel {{border-radius:12px;}}
#brand {{font-size:17px;font-weight:750;}}
#title {{font-weight:650;font-size:15px;}}
#sub {{font-size:12px;color:{muted};}}
#section {{font-weight:650;font-size:11px;color:{muted};letter-spacing:1px;}}
#readout {{color:{accent_text};font-weight:bold;}}
#rule {{background:{line};}}
QLabel {{background:transparent;}}
QPushButton,QComboBox,QSpinBox,QDoubleSpinBox,QLineEdit,QPlainTextEdit {{padding:6px 9px; min-height:20px;background:{field};border-radius:7px;border:1px solid transparent;selection-color:#151718;selection-background-color:{accent};}}
QPushButton {{font-weight:550;}}
QPushButton:hover,QComboBox:hover,QLineEdit:focus,QPlainTextEdit:focus{{border:1px solid {muted};}}
QPushButton:disabled {{color:{muted};}}
QPushButton#ghost {{background:transparent;padding:5px 7px;}}
QPushButton#ghost:hover {{background:{field};border:1px solid {line};}}
QPushButton:checked,QPushButton#ghost:checked {{background:{active};color:{accent_text};}}
QPushButton#primary {{background:{accent};color:#121706;font-weight:700;padding:7px 14px;}}
QPushButton#primary:hover {{background:#C1E765;}}
QPushButton#primary:disabled {{background:{field};color:{muted};}}
QPushButton#director {{background:{active};color:{accent_text};font-weight:700;}}
QPushButton#director:hover {{border-color:{accent_text};}}
QPushButton#drop {{border:1px dashed {muted}; color:{text}; min-height:44px;background:{field};}}
QPushButton#drop:hover {{border:1px dashed {accent_text};}}
QComboBox::drop-down {{border:0px;width:19px;}}
QComboBox::down-arrow {{image:none; border:0px;width:6px;height:3px;background:{muted};}}
QMenu {{padding:5px;border:1px solid {line};}}
QMenu::item {{padding:7px 18px;border-radius:4px;}}
QMenu::item:selected,QAbstractItemView::item:selected {{background:{active};color:{text};}}
QAbstractItemView {{border:0;background:{panel};outline:none;}}
QListWidget::item {{padding:6px;border-radius:7px;}}
QListWidget::item:hover {{background:{field};}}
QScrollArea {{border:none;}}
QScrollBar:vertical {{width:8px;background:transparent;}}
QScrollBar:horizontal {{height:10px;background:transparent;}}
QScrollBar::handle {{background:{line};border-radius:4px;min-height:20px;min-width:24px;}}
QScrollBar::add-line,QScrollBar::sub-line {{width:0;height:0;}}
QTabWidget::pane {{border:0;}}
QTabBar::tab {{background:transparent;padding:10px 10px;color:{muted};border-bottom:2px solid transparent;font-weight:600;}}
QTabBar::tab:selected {{color:{text};border-bottom:2px solid {accent_text};}}
QToolTip {{background:{panel};color:{text};border:1px solid {line};padding:5px;}}
""".format(**c)
