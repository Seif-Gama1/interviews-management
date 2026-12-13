"""Design system: colours, stylesheet and reusable widgets shared by every page."""
from functools import lru_cache
import tempfile
from pathlib import Path

from PyQt6.QtCore import QPointF, QRectF, Qt, QTimer, pyqtSignal, QSize
from PyQt6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap, QPolygonF, QIcon
from PyQt6.QtWidgets import (QComboBox, QDialog, QFormLayout, QFrame, QGraphicsDropShadowEffect, QHBoxLayout, QToolButton,
                             QLabel, QListView, QPushButton, QScrollArea, QSizePolicy, QStyledItemDelegate, QVBoxLayout, QWidget)

C = dict(
    navy="#12304A", navy_dark="#0E2438", navy_soft="#1D4467", bg="#F4F6F9", card="#FFFFFF",
    border="#E3E8EF", row_alt="#F1F4F8", head="#E8EAED", text="#12304A", muted="#6B7A8C",
    green="#178264", green_bg="#E8F5EF", orange="#B7751B", orange_bg="#FFF3DF",
    red="#C24C4C", red_bg="#FCEEEE", gray="#5B6B7D", gray_bg="#EEF1F5",
    phone="#1E5963", phone_hover="#17444B",
    fuel_green="#22A06B", fuel_orange="#F59E0B", fuel_red="#DC4C4C",
    hover_border="#B9C6D6", soft_hover="#EEF3F9",
)
TONES = {"green": (C["green"], C["green_bg"]), "orange": (C["orange"], C["orange_bg"]),
         "red": (C["red"], C["red_bg"]), "gray": (C["gray"], C["gray_bg"]), "navy": (C["navy"], C["head"])}

@lru_cache(maxsize=1)
def make_icons() -> dict[str, str]:
    """Draw the little chevrons used by drop-downs / spin boxes once, into a temp folder (QSS needs image files)."""
    folder = Path(tempfile.gettempdir()) / "unit_dashboard_icons"
    folder.mkdir(exist_ok=True)
    out = {}
    for name, up, color in (("down", False, C["muted"]), ("up", True, C["muted"]),
                            ("down_hi", False, C["navy"]), ("up_hi", True, C["navy"])):
        size = 36
        pm = QPixmap(size, size)
        pm.fill(Qt.GlobalColor.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(QPen(QColor(color), 4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        y1, y2 = (23, 13) if up else (13, 23)
        p.drawPolyline(QPolygonF([QPointF(9, y1), QPointF(18, y2), QPointF(27, y1)]))
        p.end()
        path = folder / f"{name}.png"
        pm.save(str(path), "PNG")
        out[name] = path.as_posix()
    return out


def build_qss() -> str:
    ic = make_icons()
    return f"""
* {{ color: {C['text']}; font-size: 14px; }}
QMainWindow, #Root, QScrollArea, #PageHost {{ background: {C['bg']}; }}
QScrollArea > QWidget > QWidget {{ background: {C['bg']}; }}
QToolTip {{ color: white; background: {C['navy']}; border: none; padding: 4px 8px; }}

/* sidebar + header */
#Sidebar {{ background: {C['navy_dark']}; }}
#Sidebar QLabel {{ color: #FFFFFF; background: transparent; }}
#SideSub, #SideSection {{ color: #8FA6BC; font-size: 12px; }}
QPushButton#Nav {{ color: #C9D6E3; background: transparent; border: none; border-radius: 10px;
                   padding: 14px 16px; text-align: right; font-size: 15px; }}
QPushButton#Nav:hover {{ background: {C['navy']}; }}
QPushButton#Nav:checked {{ background: {C['navy_soft']}; color: #FFFFFF; font-weight: 700; }}
QPushButton#SideLink {{ color: #C9D6E3; background: transparent; border: none; padding: 8px 12px; text-align: right; }}
#SideStatus {{ background: {C['navy']}; border-radius: 12px; }}
#Header {{ background: {C['card']}; border-bottom: 1px solid {C['border']}; }}
QPushButton#IconBtn {{ background: {C['head']}; border: none; border-radius: 10px; min-width: 38px; min-height: 38px; }}

/* typography */
#PageTitle {{ font-size: 30px; font-weight: 800; }}
#PageSub, #Muted {{ color: {C['muted']}; font-size: 14px; }}
#CardTitle {{ font-size: 18px; font-weight: 700; }}
#Small {{ color: {C['muted']}; font-size: 12px; }}
#Toast {{ background: {C['navy']}; color: white; border-radius: 10px; padding: 12px 22px; font-size: 14px; }}

/* cards + tables */
#Card {{ background: {C['card']}; border: 1px solid {C['border']}; border-radius: 14px; }}
#TableHead {{ background: {C['head']}; }}
#TableHeadText {{ color: {C['muted']}; font-size: 13px; }}
#Row {{ background: {C['card']}; border-bottom: 1px solid {C['border']}; }}
#RowAlt {{ background: {C['row_alt']}; border-bottom: 1px solid {C['border']}; }}
#RowOngoing {{ background: {C['green_bg']}; border-bottom: 1px solid {C['border']}; }}
#RowName {{ font-weight: 700; font-size: 14px; }}

/* buttons */
QPushButton {{ font-weight: 600; }}
QPushButton#Primary {{ background: {C['navy']}; color: white; border: 1px solid {C['navy']};
                       border-radius: 8px; padding: 10px 20px; }}
QPushButton#Primary:hover {{ background: {C['navy_soft']}; }}
QPushButton#Outline {{ background: white; color: {C['navy']}; border: 1px solid {C['border']};
                       border-radius: 8px; padding: 10px 20px; }}
QPushButton#Outline:hover {{ background: {C['head']}; }}
QPushButton#Ghost {{ background: {C['head']}; color: {C['navy']}; border: none; border-radius: 8px; padding: 8px 12px; }}
QPushButton#Ghost:hover {{ background: {C['border']}; }}
QPushButton#Gray {{ background: {C['gray_bg']}; color: {C['gray']}; border: 1px solid {C['border']};
                    border-radius: 8px; padding: 10px 20px; }}
QPushButton#Gray:hover {{ background: {C['border']}; }}
QPushButton#PhoneCall {{ background: {C['phone']}; color: white; border: 1px solid {C['phone']};
                         border-radius: 8px; padding: 10px 20px; }}
QPushButton#PhoneCall:hover {{ background: {C['phone_hover']}; border-color: {C['phone_hover']}; }}
QPushButton[small="true"] {{ padding: 8px 12px; font-size: 13px; }}
QPushButton#Tab {{ background: white; color: {C['navy']}; border: 1px solid {C['border']};
                   border-radius: 8px; padding: 10px 22px; min-width: 150px; }}
QPushButton#Tab:checked {{ background: {C['navy']}; color: white; border-color: {C['navy']}; }}
QPushButton#Chip {{ background: white; border: 1px solid {C['border']}; border-radius: 10px; padding: 12px 18px; }}
QPushButton#Chip:checked {{ background: {C['navy']}; color: white; border-color: {C['navy']}; }}

/* inputs */
QLineEdit, QSpinBox, QDateEdit, QTimeEdit, QComboBox {{ background: white; border: 1px solid {C['border']};
        border-radius: 10px; padding: 9px 14px; min-height: 22px;
        selection-background-color: {C['navy_soft']}; selection-color: white; }}
QLineEdit:hover, QSpinBox:hover, QDateEdit:hover, QTimeEdit:hover, QComboBox:hover {{ border-color: {C['hover_border']}; }}
QLineEdit:focus, QSpinBox:focus, QDateEdit:focus, QTimeEdit:focus, QComboBox:focus, QComboBox:on {{ border-color: {C['navy']}; }}
QLineEdit:disabled, QComboBox:disabled {{ background: {C['head']}; color: {C['muted']}; }}

/* Combobox: darker-gray outline */
QComboBox {{ border: 1px solid {C['gray']}; }}
QComboBox:hover {{ border-color: {C['gray']}; }}
QComboBox:focus, QComboBox:on {{ border-color: {C['gray']}; }}

/* drop-down arrow button (combo boxes + date pickers) — exactly one chevron, drawn by us.
   We render our own ::down-arrow image; QComboBox::drop-down holds no separate native arrow. */
QDateEdit::drop-down {{ 
    width: 24px; 
    border: none; 
    background: transparent; 
}}

QDateEdit::down-arrow {{ image: url("{ic['down']}"); width: 14px; height: 14px; }}
QDateEdit:hover::down-arrow {{ image: url("{ic['down_hi']}"); }}
QDateEdit::down-arrow:on {{ image: url("{ic['up_hi']}"); }}

/* the list that opens under a combo box */
QComboBox QFrame {{ background: transparent; border: none; }}
QComboBox QAbstractItemView {{ background: white; border: 1px solid {C['border']}; border-radius: 12px;
        padding: 6px; outline: 0; }}
QComboBox QAbstractItemView::item {{ min-height: 34px; padding: 0 12px; margin: 1px 0; border-radius: 8px; color: {C['text']}; }}
QComboBox QAbstractItemView::item:hover {{ background: {C['soft_hover']}; color: {C['navy']}; }}
QComboBox QAbstractItemView::item:selected {{ background: {C['navy']}; color: white; }}

/* spin / time boxes */
QSpinBox::up-button, QSpinBox::down-button, QTimeEdit::up-button, QTimeEdit::down-button
    {{ subcontrol-origin: border; width: 26px; border: none; background: transparent; }}
QSpinBox::up-arrow, QTimeEdit::up-arrow {{ image: url("{ic['up']}"); width: 12px; height: 12px; }}
QSpinBox::down-arrow, QTimeEdit::down-arrow {{ image: url("{ic['down']}"); width: 12px; height: 12px; }}
QSpinBox::up-arrow:hover, QTimeEdit::up-arrow:hover {{ image: url("{ic['up_hi']}"); }}
QSpinBox::down-arrow:hover, QTimeEdit::down-arrow:hover {{ image: url("{ic['down_hi']}"); }}

/* calendar popup of the date picker */
QCalendarWidget QWidget#qt_calendar_navigationbar {{ background: {C['navy']}; }}
QCalendarWidget QToolButton {{ color: white; background: transparent; border: none; border-radius: 6px;
        padding: 6px 10px; font-weight: 700; }}
QCalendarWidget QToolButton:hover {{ background: {C['navy_soft']}; }}
QCalendarWidget QMenu {{ background: white; }}
QCalendarWidget QAbstractItemView:enabled {{ background: white; color: {C['text']}; outline: 0;
        selection-background-color: {C['navy']}; selection-color: white; }}
QCalendarWidget QAbstractItemView:disabled {{ color: {C['hover_border']}; }}

/* slim scroll bars */
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: #C9D3DF; border-radius: 4px; min-height: 30px; }}
QScrollBar::handle:vertical:hover {{ background: #9FB0C3; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 2px; }}
QScrollBar::handle:horizontal {{ background: #C9D3DF; border-radius: 4px; min-width: 30px; }}
QScrollBar::handle:horizontal:hover {{ background: #9FB0C3; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}

/* login window */
#LoginBrand {{ background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 {C['navy_soft']}, stop:1 {C['navy_dark']}); }}
#LoginBrand QLabel {{ color: white; background: transparent; }}
#LoginBrand #LoginBrandSub {{ color: #A9BDD1; font-size: 14px; }}
#LoginForm {{ background: white; }}
#LoginTitle {{ font-size: 28px; font-weight: 800; }}
#FieldLabel {{ font-weight: 700; font-size: 13px; }}
#ErrorText {{ color: {C['red']}; background: {C['red_bg']}; border-radius: 8px; padding: 8px 12px; font-size: 13px; }}
QPushButton#Login {{ background: {C['navy']}; color: white; border: none; border-radius: 10px; padding: 12px 20px; font-size: 15px; }}
QPushButton#Login:hover {{ background: {C['navy_soft']}; }}
QPushButton#Login:disabled {{ background: {C['hover_border']}; }}
#UserBadge {{ background: {C['navy']}; color: white; border-radius: 19px; font-weight: 800; }}
QPushButton#SideLink:hover {{ color: white; }}

/* dialogs + clickable cards */
QDialog {{ background: {C['card']}; }}
#DialogTitle {{ font-size: 22px; font-weight: 800; }}
#NotifyItem {{ background: {C['row_alt']}; border: 1px solid {C['border']}; border-radius: 10px; }}
#ServiceCard {{ background: {C['card']}; border: 1px solid {C['border']}; border-radius: 16px; }}
#ServiceCard:hover {{ border: 2px solid {C['navy']}; }}
#AddCard {{ background: {C['row_alt']}; border: 2px dashed {C['border']}; border-radius: 16px; }}
#AddCard:hover {{ border-color: {C['navy']}; }}
#ServiceIcon {{ font-size: 54px; background: transparent; }}
#ServiceName {{ font-size: 20px; font-weight: 700; background: transparent; }}
"""


# ---------------------------------------------------------------- helpers
# Text in the tables is pinned to the RIGHT edge of its column (the header uses the same). Without
# AlignAbsolute Qt decides the side from the text itself, so Latin digits (phone numbers) and "—"
# were drawn at the LEFT edge of their column while Arabic text sat on the right.
ALIGN_START = Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignAbsolute
ALIGN_MIDDLE = Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter
CENTERED_COLUMNS = {"الرقم العسكري"}


def hug(w: QWidget) -> QWidget:
    """Cell wrapper: keeps a button / pill at its natural size on the column's start (right) edge
    instead of stretching across the whole column."""
    cell = QWidget()
    h = QHBoxLayout(cell)
    h.setContentsMargins(0, 0, 0, 0)
    h.addWidget(w, 0, Qt.AlignmentFlag.AlignVCenter)
    h.addStretch()
    return cell


def clear_layout(layout) -> None:
    """Remove every item. Keep a reference to the widget before dropping it from the layout:
    in PyQt6 removing the last reference (e.g. setParent(None)) can destroy the C++ object,
    so re-querying item.widget() afterwards returns None."""
    while layout.count():
        item = layout.takeAt(0)
        w = item.widget()
        if w is not None:
            w.setParent(None)
            w.deleteLater()
            continue
        sub = item.layout()                       # nested layout
        if sub is not None:
            clear_layout(sub)
        # QSpacerItem / empty items need no cleanup


def btn(text, kind="primary", slot=None, small=False, tip=None) -> QPushButton:
    b = QPushButton(text)
    b.setObjectName({"primary": "Primary", "outline": "Outline", "ghost": "Ghost", "gray": "Gray",
                     "phone": "PhoneCall"}[kind])
    b.setCursor(Qt.CursorShape.PointingHandCursor)
    if small:
        b.setProperty("small", True)
    if tip:
        b.setToolTip(tip)
    if slot:
        b.clicked.connect(lambda _checked=False: slot())
    return b


def label(text, name=None, bold=False, wrap=False) -> QLabel:
    l = QLabel(text)
    if name:
        l.setObjectName(name)
    if bold:
        l.setStyleSheet("font-weight: 700;")
    l.setWordWrap(wrap)
    return l


def pill(text, tone="green", small=False) -> QLabel:
    fg, bg = TONES[tone]
    l = QLabel(text)
    l.setAlignment(Qt.AlignmentFlag.AlignCenter)
    pad = "2px 8px" if small else "4px 16px"
    # fully rounded, modern pill background (round + generous padding; small = shrunk background)
    l.setStyleSheet(f"background:{bg}; color:{fg}; border-radius:999px; padding:{pad}; font-size:12px; font-weight:600;")
    l.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
    l.setProperty("pill", True)                 # DataTable keeps pills at their natural size
    return l


def two_line(title, sub) -> QWidget:
    w = QWidget()
    v = QVBoxLayout(w)
    v.setContentsMargins(0, 0, 0, 0)
    v.setSpacing(1)
    for text, name in ((title, "RowName"), (sub, "Small")):
        l = label(text, name)
        l.setAlignment(ALIGN_START)
        v.addWidget(l)
    return w


def shadow(widget, blur=22, alpha=22, dy=3) -> None:
    fx = QGraphicsDropShadowEffect(widget)
    fx.setBlurRadius(blur)
    fx.setOffset(0, dy)
    fx.setColor(QColor(18, 48, 74, alpha))
    widget.setGraphicsEffect(fx)


class Combo(QComboBox):
    """Custom combo box with a manually positioned arrow."""

    def __init__(self, items=None, parent=None):
        super().__init__(parent)

        # Disable Qt's built-in arrow and reserve space for our own.
        self.setStyleSheet("""
            QComboBox {
                padding-right: 34px;
            }
            QComboBox::drop-down {
                width: 0px;
                border: none;
            }
            QComboBox::down-arrow {
                image: none;
            }
        """)

        # Our custom arrow button.
        self.arrow = QToolButton(self)
        self.arrow.setIcon(QIcon(make_icons()["down"]))
        self.arrow.setIconSize(QSize(12, 12))
        self.arrow.setCursor(Qt.CursorShape.PointingHandCursor)
        self.arrow.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.arrow.setAutoRaise(True)
        self.arrow.setStyleSheet("""
            QToolButton {
                border: none;
                background: transparent;
                padding: 0px;
            }
        """)
        self.arrow.clicked.connect(self.showPopup)

        view = QListView()
        view.setMouseTracking(True)
        self.setView(view)
        self.setItemDelegate(QStyledItemDelegate(self))
        self.setMaxVisibleItems(8)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

        popup = view.window()
        popup.setWindowFlags(
            Qt.WindowType.Popup |
            Qt.WindowType.FramelessWindowHint |
            Qt.WindowType.NoDropShadowWindowHint
        )
        popup.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)

        if items:
            self.addItems(list(items))

    def resizeEvent(self, event):
        super().resizeEvent(event)

        # Always keep the arrow at the right edge.
        self.arrow.setGeometry(
            self.width() - 30,
            0,
            24,
            self.height()
        )

    def wheelEvent(self, e):
        e.ignore()

def page_header(title, subtitle, action=None) -> QWidget:
    w = QWidget()
    h = QHBoxLayout(w)
    h.setContentsMargins(0, 0, 0, 0)
    col = QVBoxLayout()
    col.setSpacing(4)
    col.addWidget(label(title, "PageTitle"))
    col.addWidget(label(subtitle, "PageSub"))
    h.addLayout(col)
    h.addStretch()
    if action:
        h.addWidget(action, 0, Qt.AlignmentFlag.AlignVCenter)
    return w


# ---------------------------------------------------------------- widgets
class Card(QFrame):
    def __init__(self, with_shadow=True):
        super().__init__()
        self.setObjectName("Card")
        if with_shadow:
            shadow(self)


class StatCard(Card):
    def __init__(self, title, icon, tone):
        super().__init__()
        fg, bg = TONES[tone]
        h = QHBoxLayout(self)
        h.setContentsMargins(24, 18, 24, 18)
        col = QVBoxLayout()
        col.setSpacing(2)
        self.title = label(title, "Muted")
        self.value = QLabel("0")
        self.value.setStyleSheet("font-size: 38px; font-weight: 800;")
        self.sub = label("", "Small")
        for w in (self.title, self.value, self.sub):
            col.addWidget(w)
        box = QLabel(icon)
        box.setAlignment(Qt.AlignmentFlag.AlignCenter)
        box.setFixedSize(52, 52)
        box.setStyleSheet(f"background:{bg}; color:{fg}; border-radius:14px; font-size:22px;")
        h.addLayout(col, 1)
        h.addWidget(box, 0, Qt.AlignmentFlag.AlignVCenter)

    def set(self, value, sub=""):
        self.value.setText(value)
        self.sub.setText(sub)


class DataTable(QFrame):
    """Header + rows aligned by column stretch. columns = [(title, stretch)], rows = [[str | QWidget]]."""

    def __init__(self):
        super().__init__()
        self.cols: list[tuple[str, int]] = []
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)
        self.head = QFrame()
        self.head.setObjectName("TableHead")
        self.head_l = QHBoxLayout(self.head)
        self.head_l.setContentsMargins(24, 11, 24, 11)
        self.body = QVBoxLayout()
        self.body.setSpacing(0)
        v.addWidget(self.head)
        v.addLayout(self.body)
        v.addStretch()

    def set_columns(self, cols):
        clear_layout(self.head_l)
        self.cols = cols
        for title, stretch in cols:
            l = label(title, "TableHeadText")
            l.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
            l.setAlignment(ALIGN_MIDDLE if title in CENTERED_COLUMNS else ALIGN_START)
            self.head_l.addWidget(l, stretch, Qt.AlignmentFlag.AlignVCenter)

    def set_rows(self, rows, empty_text="لا توجد بيانات", ongoing_rows=None):
        vbar = self._vertical_bar()
        saved_scroll = vbar.value() if vbar is not None else 0     # don't jump to bottom on rebuild
        ongoing_rows = set(ongoing_rows or [])                    # row indices to render green (ongoing)
        clear_layout(self.body)
        if not rows:
            e = label(empty_text, "Muted")
            e.setAlignment(Qt.AlignmentFlag.AlignCenter)
            e.setMinimumHeight(120)
            self.body.addWidget(e)
            self._restore_scroll(vbar, saved_scroll)
            return
        for i, cells in enumerate(rows):
            row = QFrame()
            if i in ongoing_rows:
                row.setObjectName("RowOngoing")                   # whole row green
            else:
                row.setObjectName("RowAlt" if i % 2 else "Row")
            row.setMinimumHeight(62)
            h = QHBoxLayout(row)
            h.setContentsMargins(24, 8, 24, 8)
            # One layout item per header column, ALWAYS. A row with fewer cells than columns (e.g. no
            # action button) used to give the remaining columns extra width and shift everything left.
            for n, (title, stretch) in enumerate(self.cols):
                cell = cells[n] if n < len(cells) else None
                if cell is None:
                    h.addStretch(stretch)                         # empty cell keeps its column width
                    continue
                if isinstance(cell, str):
                    cell = label(cell)
                if isinstance(cell, QPushButton) or (isinstance(cell, QLabel) and cell.property("pill")):
                    cell = hug(cell)
                elif isinstance(cell, QLabel):
                    cell.setAlignment(ALIGN_MIDDLE if title in CENTERED_COLUMNS else ALIGN_START)
                cell.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
                h.addWidget(cell, stretch, Qt.AlignmentFlag.AlignVCenter)
            self.body.addWidget(row)
        self._restore_scroll(vbar, saved_scroll)

    def _vertical_bar(self):
        w = self
        while w is not None:
            if isinstance(w, QScrollArea):
                return w.verticalScrollBar()
            w = w.parentWidget()
        return None

    @staticmethod
    def _restore_scroll(vbar, pos):
        if vbar is None:
            return
        vbar.setValue(pos)
        QTimer.singleShot(0, lambda: vbar.setValue(pos))          # re-apply after layout settles


class ClickableCard(QFrame):
    clicked = pyqtSignal()

    def __init__(self, name="ServiceCard"):
        super().__init__()
        self.setObjectName(name)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton and self.rect().contains(e.position().toPoint()):
            self.clicked.emit()


class Avatar(QWidget):
    """Rounded portrait: loads assets/photos/<id>.jpg|png if present, else navy initials tile."""

    def __init__(self, name, photo_path=None):
        super().__init__()
        self.name = name
        self.pix = QPixmap(str(photo_path)) if photo_path and photo_path.exists() else None
        self.scaled_pix = QPixmap()
        self.setMinimumSize(150, 150)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self.pix and not self.pix.isNull():
            self.scaled_pix = self.pix.scaled(
                self.size(), Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                Qt.TransformationMode.SmoothTransformation)

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(0, 0, -1, -1)
        path = QPainterPath()
        path.addRoundedRect(r, 14, 14)
        p.setClipPath(path)
        if not self.scaled_pix.isNull():
            p.drawPixmap((self.width() - self.scaled_pix.width()) // 2,
                         (self.height() - self.scaled_pix.height()) // 2, self.scaled_pix)
            return
        g = QLinearGradient(0, 0, 0, self.height())
        g.setColorAt(0, QColor(C["navy_soft"]))
        g.setColorAt(1, QColor(C["navy_dark"]))
        p.fillRect(self.rect(), g)
        parts = self.name.split()
        initials = (parts[0][0] + (parts[1][0] if len(parts) > 1 else "")) if parts else "؟"
        f = p.font()
        f.setPointSize(30)
        f.setBold(True)
        p.setFont(f)
        p.setPen(QColor("white"))
        p.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, initials)


class UserAvatar(QWidget):
    """Small circular profile picture for the header; falls back to an initial on a navy tile."""

    def __init__(self, name: str, photo_path=None, size: int = 38, parent=None):
        super().__init__(parent)
        self.name = name or "؟"
        self.setFixedSize(size, size)
        self.set_photo(photo_path)

    def set_photo(self, photo_path=None) -> None:
        pix = QPixmap(str(photo_path)) if photo_path else QPixmap()
        if not pix.isNull():
            pix = pix.scaled(self.width() * 2, self.height() * 2,
                             Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                             Qt.TransformationMode.SmoothTransformation)
        self.pix = None if pix.isNull() else pix
        self.update()

    def paintEvent(self, _e) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        path = QPainterPath()
        path.addEllipse(QRectF(0.5, 0.5, self.width() - 1, self.height() - 1))
        p.setClipPath(path)
        if self.pix:
            p.drawPixmap((self.width() - self.pix.width()) // 2,
                         (self.height() - self.pix.height()) // 2, self.pix)
            return
        g = QLinearGradient(0, 0, 0, self.height())
        g.setColorAt(0, QColor(C["navy_soft"]))
        g.setColorAt(1, QColor(C["navy"]))
        p.fillRect(self.rect(), g)
        p.setPen(QColor("white"))
        f = p.font()
        f.setBold(True)
        f.setPixelSize(max(12, self.height() // 2))
        p.setFont(f)
        p.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, self.name[:1] or "؟")


class FormDialog(QDialog):
    """Title + QFormLayout + تأكيد / إلغاء. Add rows with self.form.addRow(label, widget)."""

    def __init__(self, title, parent=None, min_width=460):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setModal(True)
        self.setMinimumWidth(min_width)
        self.root = QVBoxLayout(self)
        self.root.setContentsMargins(28, 24, 28, 24)
        self.root.setSpacing(16)
        self.root.addWidget(label(title, "DialogTitle"))
        self.form = QFormLayout()
        self.form.setSpacing(12)
        self.root.addLayout(self.form)
        self.buttons = QHBoxLayout()
        self.buttons.addWidget(btn("تأكيد", "primary", self.accept))
        self.buttons.addWidget(btn("إلغاء", "outline", self.reject))
        self.buttons.addStretch()
        self.root.addLayout(self.buttons)
