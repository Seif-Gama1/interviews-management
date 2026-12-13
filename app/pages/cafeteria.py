"""الكافيتيريا — visual ordering menu. Click a card -> modal with options + quantity.

admin (مسؤول النظام): does NOT order; only sees orders actually placed, can see available products,
add new products, and edit existing ones. non-admin: ordering menu."""


from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (QButtonGroup, QCheckBox, QDialog, QGridLayout, QHBoxLayout, QLineEdit, QPushButton,
                             QTextEdit, QVBoxLayout, QWidget)

from ..auth import ADMIN
from ..sample import ar, flatten_pools, parse_service_pools
from ..store import ORDER_RECEIVED
from ..ui import Card, ClickableCard, Combo, FormDialog, btn, clear_layout, label, page_header, pill

COLUMNS = 3
# Food-specific emojis for the product picker (combo is editable, so a custom emoji still works).
FOOD_EMOJIS = ["🍴", "🍵", "☕", "🥤", "🧃", "🥛", "🍽️", "🥗", "🍕", "🍔", "🌮", "🥪",
               "🍜", "🍛", "🍝", "🍎", "🍌", "🍇", "🍉", "🍓", "🍑", "🍰", "🍮", "🍪"]

# Explanation shown inside the add/edit product form — the Excel cell stores one string:
# groups separated by «؛», options inside a group by «|» (the UI also accepts «،»).
OPTIONS_HINT = ("اكتب الخيارات مفصولة بفاصلة (،) — مثال: سادة، بلبن. "
                "وإذا كان المنتج أكثر من مجموعة (مثل الشاي: التحلية ونوع الحليب) "
                "افصل المجموعات بفاصلة منقوطة (؛) — مثال: سادة، بلبن؛ سادة، مظبوط، زيادة. "
                "الاختيار المتعدد يعمل عند وجود مجموعة واحدة فقط.")
_POOL_NAMES = ["الأولى", "الثانية", "الثالثة", "الرابعة", "الخامسة"]


def service_icon(svc):
    if svc["name"] == "شاي" and svc["icon"] == "🍵":
        return "☕"
    return svc["icon"]


class ServiceDialog(QDialog):
    def __init__(self, svc, parent=None):
        super().__init__(parent)
        self.svc, self.qty = svc, 1
        self.setWindowTitle(svc["name"])
        self.setModal(True)
        self.setMinimumWidth(500)
        v = QVBoxLayout(self)
        v.setContentsMargins(28, 24, 28, 24)
        v.setSpacing(16)
        v.addWidget(label(f"{service_icon(svc)}  {svc['name']}", "DialogTitle"))
        v.addWidget(label("اختر الأصناف المطلوبة" if svc["multi"] else "اختر نوع الطلب", "Muted"))

        # Each product can have several pools; the customer picks exactly one option per pool.
        pools = svc.get("pools") or [svc["options"]]
        self.groups = []
        for idx, pool in enumerate(pools):
            if len(pools) > 1:
                pool_name = _POOL_NAMES[idx] if idx < len(_POOL_NAMES) else ar(idx + 1)
                v.addWidget(label(f"المجموعة {pool_name}", "Small"))
            group = QButtonGroup(self)
            group.setExclusive(not (svc["multi"] and len(pools) == 1))
            grid = QGridLayout()
            grid.setSpacing(10)
            buttons = []
            for i, opt in enumerate(pool):
                b = QPushButton(opt)
                b.setObjectName("Chip")
                b.setCheckable(True)
                b.setCursor(Qt.CursorShape.PointingHandCursor)
                group.addButton(b)
                grid.addWidget(b, i // 3, i % 3)
                buttons.append(b)
            if not svc["multi"] or len(pools) > 1:
                # سادة is the initial choice in the first two pools; عادي starts selected in شاي's strength pool.
                default = next((b for b in buttons if b.text() in ("سادة", "عادي")), buttons[0])
                default.setChecked(True)
            self.groups.append(group)
            v.addLayout(grid)
        self.error = label("اختر صنفاً واحداً على الأقل", "Small")
        self.error.setStyleSheet("color:#C24C4C;")
        self.error.hide()
        v.addWidget(self.error)

        q = QHBoxLayout()
        q.addWidget(label("الكمية", bold=True))
        minus, plus = btn("−", "outline", lambda: self._step(-1)), btn("＋", "outline", lambda: self._step(1))
        self.qty_label = label("١")
        self.qty_label.setStyleSheet("font-size:20px; font-weight:800; min-width:40px;")
        self.qty_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        for w in (plus, self.qty_label, minus):
            q.addWidget(w)
        q.addStretch()
        v.addLayout(q)

        row = QHBoxLayout()
        row.addWidget(btn("تأكيد", "primary", self._confirm))
        row.addWidget(btn("إلغاء", "outline", self.reject))
        row.addStretch()
        v.addLayout(row)

    def _step(self, d):
        self.qty = max(1, min(99, self.qty + d))
        self.qty_label.setText(ar(self.qty))

    def _confirm(self):
        if not self.options():
            self.error.show()
            return
        self.accept()

    def options(self):
        return [b.text() for g in self.groups for b in g.buttons() if b.isChecked()]


class CafeteriaPage(QWidget):
    def __init__(self, store, user=None):
        super().__init__()
        self.store = store
        self.admin = (user or {}).get("role", "") == ADMIN     # مسؤول النظام
        root = QVBoxLayout(self)
        root.setContentsMargins(40, 32, 40, 24)
        root.setSpacing(20)
        subtitle = ("المنتجات المطلوبة والطلبات الواردة — إدارة المنتجات." if self.admin
                    else "اختر الخدمة المطلوبة لإرسال الطلب.")
        # Adding products lives in the products card below; the old header button was a duplicate.
        root.addWidget(page_header("الكافيتيريا", subtitle))

        self.lunch_card = Card()
        lv = QVBoxLayout(self.lunch_card)
        lv.setContentsMargins(24, 18, 24, 18)
        lv.setSpacing(10)
        lunch_head = QHBoxLayout()
        lunch_head.addWidget(label("وجبة الغداء", "CardTitle"))
        lunch_head.addStretch()
        if self.admin:
            lunch_head.addWidget(btn("تعديل", "outline", self.edit_lunch_note, small=True))
        lv.addLayout(lunch_head)
        self.lunch_box = QVBoxLayout()
        lv.addLayout(self.lunch_box)
        root.addWidget(self.lunch_card)

        self.grid_host = QWidget()                              # wrap grid so it can be hidden for admin
        self.grid = QGridLayout(self.grid_host)
        self.grid.setSpacing(24)
        self.grid.setContentsMargins(0, 0, 0, 0)
        for c in range(COLUMNS):
            self.grid.setColumnStretch(c, 1)
        root.addWidget(self.grid_host)

        self.orders_card = Card()
        ov = QVBoxLayout(self.orders_card)
        ov.setContentsMargins(24, 18, 24, 18)
        ov.addWidget(label("الطلبات الواردة" if self.admin else "آخر الطلبات", "CardTitle"))
        self.orders_box = QVBoxLayout()
        ov.addLayout(self.orders_box)
        root.addWidget(self.orders_card)

        self.products_card = Card()
        self.products_card.setVisible(self.admin)
        pv = QVBoxLayout(self.products_card)
        pv.setContentsMargins(24, 18, 24, 18)
        pv.setSpacing(10)
        head = QHBoxLayout()
        head.addWidget(label("المنتجات المتاحة", "CardTitle"))
        head.addStretch()
        head.addWidget(btn("＋  إضافة منتج", "primary", self.add_service, small=True))
        pv.addLayout(head)
        self.products_box = QVBoxLayout()
        self.products_box.setSpacing(6)
        pv.addLayout(self.products_box)
        root.addWidget(self.products_card)

        root.addStretch()

    def refresh(self):
        st = self.store

        clear_layout(self.lunch_box)
        note = st.lunch_note.strip() if st.lunch_note else ""
        text = note or "سيتم تحديث محتوايات الوجبة فور وصولها"
        self.lunch_box.addWidget(label(text, "Muted" if not note else "RowName", wrap=True))

        clear_layout(self.grid)

        if self.admin:
            # admin can't order: only orders actually placed + product management
            self.grid_host.setVisible(False)
        else:
            self.grid_host.setVisible(True)
            for i, svc in enumerate(st.services):
                self.grid.addWidget(self._service_card(svc), i // COLUMNS, i % COLUMNS)

        # orders actually ordered
        clear_layout(self.orders_box)
        orders = st.orders if self.admin else st.orders[:5]
        if not orders:
            self.orders_box.addWidget(label("لا توجد طلبات بعد", "Muted"))
        for o in orders:
            self.orders_box.addWidget(self._order_row(o))

        # admin: available products + edit
        if self.admin:
            clear_layout(self.products_box)
            if not st.services:
                self.products_box.addWidget(label("لا توجد منتجات", "Muted"))
            for svc in st.services:
                self.products_box.addWidget(self._product_row(svc))

    def _service_card(self, svc):
        card = ClickableCard()
        card.setMinimumHeight(190)
        v = QVBoxLayout(card)
        v.setSpacing(6)
        icon = label(service_icon(svc), "ServiceIcon")
        icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        name = label(svc["name"], "ServiceName")
        name.setAlignment(Qt.AlignmentFlag.AlignCenter)
        v.addStretch()
        v.addWidget(icon)
        v.addWidget(name)
        v.addStretch()
        card.clicked.connect(lambda svc=svc: self.order(svc))
        return card

    def _order_row(self, o) -> QWidget:
        """One order + admin status/feedback + actions."""
        received = o.get("status") == ORDER_RECEIVED
        row = QWidget(); h = QHBoxLayout(row); h.setContentsMargins(0, 0, 0, 0); h.setSpacing(8)
        h.addWidget(label(f"{ar(o['time'])}  —  {o['text']}  —  {o['by']}"))
        # mark visible to commander: order received by admin
        h.addWidget(pill("مُستلم من المسؤول" if received else "بانتظار أستلام الطلب", "green" if received else "orange", small=True))
        h.addStretch()
        if self.admin:
            if not received:
                h.addWidget(btn("تم استلام الطلب", "primary",
                                lambda o=o: self.store.confirm_order_received(o), small=True, tip="تأكيد رؤية الطلب"))
            h.addWidget(btn("تم التسليم", "gray",
                            lambda o=o: self.store.deliver_order(o), small=True, tip="حذف الطلب من النظام"))
        return row

    def _product_row(self, svc) -> QWidget:
        """Admin row for an available product + edit button."""
        row = QWidget()
        h = QHBoxLayout(row)
        h.setContentsMargins(0, 0, 0, 0)
        pools = svc.get("pools") or [svc["options"]]
        opts = "  |  ".join("، ".join(pool) for pool in pools)
        h.addWidget(label(f"{service_icon(svc)}  {svc['name']}  —  {opts}" + ("  (متعدد)" if svc["multi"] else "")))
        h.addStretch()
        h.addWidget(btn("تعديل", "outline", lambda svc=svc: self.edit_service(svc), small=True))
        return row

    def edit_lunch_note(self):
        d = FormDialog("تعديل وجبة الغداء", self, min_width=560)
        note = QTextEdit(d)
        note.setPlainText(self.store.lunch_note)
        note.setPlaceholderText("اكتب محتويات وجبة الغداء")
        note.setMinimumHeight(150)
        d.form.addRow("محتويات الوجبة", note)
        if d.exec() == QDialog.DialogCode.Accepted:
            self.store.set_lunch_note(note.toPlainText())

    def order(self, svc):
        if self.admin:                                        # admin can't order
            return
        d = ServiceDialog(svc, self)
        if d.exec() == QDialog.DialogCode.Accepted:
            self.store.add_order(svc, d.options(), d.qty)

    def _service_form(self, svc=None):
        """Shared add/edit form matching the four Excel columns: name, icon, options, multi."""
        d = FormDialog("تعديل منتج" if svc else "إضافة منتج", self)
        name = QLineEdit(svc["name"] if svc else "")
        icon = Combo()
        icon.setEditable(True)                              # pick a food emoji, or type/paste a custom one
        icon.addItems(FOOD_EMOJIS)
        icon.setCurrentText(service_icon(svc) if svc else "🍴")
        options = QLineEdit("؛ ".join("، ".join(p) for p in (svc.get("pools") or [svc["options"]])) if svc else "")
        options.setPlaceholderText("مثال: سادة، بلبن")
        multi = QCheckBox("السماح باختيار أكثر من صنف (متعدد)")
        multi.setChecked(bool(svc["multi"]) if svc else False)
        hint = label(OPTIONS_HINT, "Small", wrap=True)
        for lab, w in (("اسم المنتج", name), ("الأيقونة", icon), ("الخيارات", options), ("", multi), ("", hint)):
            d.form.addRow(lab, w)
        return d, name, icon, options, multi

    def add_service(self):
        d, name, icon, options, multi = self._service_form()
        if d.exec() != QDialog.DialogCode.Accepted or not name.text().strip():
            return
        groups = parse_service_pools(options.text())
        self.store.add_service({"name": name.text().strip(), "icon": icon.currentText().strip() or "🍴",
                                "options": flatten_pools(groups), "pools": groups, "multi": multi.isChecked()})

    def edit_service(self, svc):
        """Admin: edit an existing product — name / icon / options / multi."""
        d, name, icon, options, multi = self._service_form(svc)
        if d.exec() != QDialog.DialogCode.Accepted or not name.text().strip():
            return
        groups = parse_service_pools(options.text())
        self.store.edit_service(svc["name"], {"name": name.text().strip(),
                                              "icon": icon.currentText().strip() or "🍴",
                                              "options": flatten_pools(groups), "pools": groups,
                                              "multi": multi.isChecked()})
