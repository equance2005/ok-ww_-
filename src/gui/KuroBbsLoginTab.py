"""
库街区签到 Tab — 复刻 WutheringWavesTool Java 版 UI：
5 列奖励卡网格 + 右侧签到历史 + 底部日志 + 自动签到开关。
"""
from datetime import datetime
from PySide6.QtCore import Qt, QThread, Signal, QTimer, QRectF
from PySide6.QtGui import QPixmap, QPainter, QPainterPath, QColor, QFont
from PySide6.QtWidgets import (
    QHBoxLayout, QLabel, QLineEdit, QGridLayout, QFrame, QVBoxLayout,
    QWidget, QSizePolicy, QListWidget, QListWidgetItem,
    QTextEdit,
)
from qfluentwidgets import (
    PushButton, FluentIcon, StrongBodyLabel, TitleLabel,
    SwitchButton, BodyLabel, CaptionLabel,
)

from ok.gui.widget.CustomTab import CustomTab
from ok import Logger
from src.service.KuroBbsApi import (
    send_sms, login_and_fetch_roles, do_sign, init_sign,
    get_sign_records, has_credentials, get_credentials,
)

logger = Logger.get_logger(__name__)

# ── 颜色 ──────────────────────────────────────────────
CLR_SIGNED_BG = "#1b5e20"        # 已签到卡片背景
CLR_SIGNED_BORDER = "#2e7d32"
CLR_UNSIGNED_BG = "#263238"      # 未签到卡片背景
CLR_UNSIGNED_BORDER = "#37474f"
CLR_TODAY_BG = "#e65100"         # 今天未签
CLR_TODAY_BORDER = "#f57c00"
CLR_STAMP_SIGNED = "#4caf50"     # 已签印章色
CLR_STAMP_UNSIGNED = "#757575"   # 未签印章色


# ── 图片加载线程 ──────────────────────────────────────
class _ImageLoader(QThread):
    """后台批量下载奖励图标，完事后 signal 通知更新。"""
    loaded = Signal(int, QPixmap)  # card_index, pixmap

    def __init__(self, urls: list[tuple[int, str]], parent=None):
        super().__init__(parent)
        self._urls = urls  # [(card_index, url), ...]

    def run(self):
        import requests
        for idx, url in self._urls:
            if not url:
                continue
            try:
                resp = requests.get(url, timeout=5)
                if resp.status_code == 200:
                    pix = QPixmap()
                    pix.loadFromData(resp.content)
                    if not pix.isNull():
                        self.loaded.emit(idx, pix.scaled(
                            52, 52, Qt.AspectRatioMode.KeepAspectRatio,
                            Qt.TransformationMode.SmoothTransformation))
            except Exception:
                pass


# ── 圆形头像 ────────────────────────────────────────────
def _make_circle_pixmap(text: str, size: int, bg: str, fg: str) -> QPixmap:
    pix = QPixmap(size, size)
    pix.fill(Qt.GlobalColor.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    path = QPainterPath()
    path.addEllipse(QRectF(1, 1, size - 2, size - 2))
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(bg))
    p.drawPath(path)
    p.setPen(QColor(fg))
    font = QFont("Microsoft YaHei", size // 2, QFont.Weight.Bold)
    p.setFont(font)
    p.drawText(QRectF(0, 0, size, size), Qt.AlignmentFlag.AlignCenter, text[:1] if text else "?")
    p.end()
    return pix


# ── 奖励卡片 ────────────────────────────────────────────
class _GoodCard(QFrame):
    """单个签到奖励卡片 (复刻 Java StackPane)。"""

    def __init__(self, day: int, name: str, num: int, is_signed: bool,
                 is_today: bool, parent=None):
        super().__init__(parent)
        self.day = day
        self._is_signed = is_signed
        self._is_today = is_today
        self.setFixedSize(76, 92)
        self.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)

        # 背景
        if is_signed:
            bg = CLR_SIGNED_BG
            border = CLR_SIGNED_BORDER
        elif is_today:
            bg = CLR_TODAY_BG
            border = CLR_TODAY_BORDER
        else:
            bg = CLR_UNSIGNED_BG
            border = CLR_UNSIGNED_BORDER

        self.setStyleSheet(
            f"_GoodCard{{background-color:{bg};border:1.5px solid {border};"
            f"border-radius:6px;}}"
            f"_GoodCard:hover{{border-color:#64b5f6;}}"
        )

        # 主布局
        lay = QVBoxLayout(self)
        lay.setContentsMargins(4, 3, 4, 3)
        lay.setSpacing(2)

        # ── 顶行：序号 (左) + 印章 (右) ──
        top = QHBoxLayout()
        top.setSpacing(0)
        idx_lbl = CaptionLabel(f"{day:02d}", self)
        idx_lbl.setStyleSheet(f"color:{'#fff' if is_signed or is_today else '#9e9e9e'};"
                              f"font-size:11px;font-weight:bold;")
        top.addWidget(idx_lbl)
        top.addStretch()

        stamp = QLabel(self)
        stamp.setFixedSize(18, 18)
        stamp.setAlignment(Qt.AlignCenter)
        if is_signed:
            stamp.setText("✓")
            stamp.setStyleSheet(
                f"background-color:{CLR_STAMP_SIGNED};color:#fff;"
                f"font-size:12px;font-weight:bold;border-radius:9px;"
            )
        else:
            stamp.setText("○")
            stamp.setStyleSheet(
                f"color:{CLR_STAMP_UNSIGNED};font-size:10px;"
            )
        top.addWidget(stamp)
        lay.addLayout(top)

        # ── 中间：图标位（先放占位文字） ──
        self._icon_label = QLabel(self)
        self._icon_label.setFixedSize(52, 52)
        self._icon_label.setAlignment(Qt.AlignCenter)
        # 缩写奖励名作为占位
        short = name[:4] if name else "?"
        self._icon_label.setText(short)
        self._icon_label.setStyleSheet(
            f"color:{'#fff' if is_signed or is_today else '#9e9e9e'};"
            f"font-size:{'11' if len(short) <= 2 else '9'}px;"
            f"background-color:rgba(255,255,255,0.05);border-radius:4px;"
        )
        lay.addWidget(self._icon_label, alignment=Qt.AlignCenter)

        # ── 底行：数量 ──
        bot = QHBoxLayout()
        bot.setSpacing(0)
        bot.addStretch()
        if num > 0:
            num_lbl = CaptionLabel(f"×{num}", self)
            num_lbl.setStyleSheet(f"color:{'#fff' if is_signed or is_today else '#757575'};"
                                  f"font-size:10px;")
            bot.addWidget(num_lbl)
        lay.addLayout(bot)

        # tooltip
        tip = f"第{day}天: {name}"
        if num:
            tip += f" ×{num}"
        if is_signed:
            tip += " ✅"
        self.setToolTip(tip)

    def set_icon(self, pixmap: QPixmap):
        """后台加载完成后设置图标。"""
        self._icon_label.setPixmap(pixmap)
        self._icon_label.setText("")


# ── 主 Tab ──────────────────────────────────────────────
_kurobbs_tab_instance: "KuroBbsLoginTab | None" = None


def get_kurobbs_tab() -> "KuroBbsLoginTab | None":
    return _kurobbs_tab_instance


class KuroBbsLoginTab(CustomTab):

    def __init__(self):
        super().__init__()
        global _kurobbs_tab_instance
        _kurobbs_tab_instance = self

        self._sms_cooldown = 0
        self._sms_timer = QTimer(self)
        self._sms_timer.timeout.connect(self._tick_sms_cooldown)
        self._cards: list[_GoodCard] = []
        self._loader: _ImageLoader | None = None

        self.vBoxLayout.addWidget(TitleLabel("库街区 - 鸣潮每日签到", self))

        # ══════ 登录卡片 ══════
        self.login_card = QFrame(self)
        self.login_card.setObjectName("kuroBbsLoginCard")
        self.login_card.setStyleSheet(
            "QFrame#kuroBbsLoginCard{background:rgba(255,255,255,0.05);"
            "border:1px solid rgba(255,255,255,0.08);border-radius:8px;padding:16px;}"
        )
        ll = QVBoxLayout(self.login_card)
        ll.setSpacing(8)
        ll.addWidget(StrongBodyLabel("手机验证码登录", self))

        pr = QHBoxLayout()
        pr.addWidget(QLabel("手机号", self))
        self.phone_input = QLineEdit(self)
        self.phone_input.setPlaceholderText("输入 11 位手机号")
        self.phone_input.setMaxLength(11)
        self.phone_input.setFixedWidth(220)
        self.phone_input.setStyleSheet("font-size:14px;padding:6px;")
        pr.addWidget(self.phone_input)
        pr.addStretch()
        ll.addLayout(pr)

        cr = QHBoxLayout()
        cr.addWidget(QLabel("验证码", self))
        self.code_input = QLineEdit(self)
        self.code_input.setPlaceholderText("6 位验证码")
        self.code_input.setMaxLength(6)
        self.code_input.setFixedWidth(120)
        self.code_input.setStyleSheet("font-size:14px;padding:6px;")
        cr.addWidget(self.code_input)
        self.send_sms_btn = PushButton(FluentIcon.SEND, "获取验证码", self)
        self.send_sms_btn.clicked.connect(self._on_send_sms)
        cr.addWidget(self.send_sms_btn)
        cr.addStretch()
        ll.addLayout(cr)

        lbr = QHBoxLayout()
        self.login_btn = PushButton(FluentIcon.ACCEPT, "登  录", self)
        self.login_btn.setStyleSheet("font-size:14px;min-width:100px;min-height:32px;")
        self.login_btn.clicked.connect(self._on_login)
        lbr.addWidget(self.login_btn)
        lbr.addStretch()
        ll.addLayout(lbr)
        self.vBoxLayout.addWidget(self.login_card)

        # ══════ 主面板 ══════
        self.main_panel = QFrame(self)
        self.main_panel.setObjectName("kuroBbsMainPanel")
        self.main_panel.setStyleSheet(
            "QFrame#kuroBbsMainPanel{background:rgba(255,255,255,0.05);"
            "border:1px solid rgba(255,255,255,0.08);border-radius:8px;padding:12px;}"
        )
        mp = QVBoxLayout(self.main_panel)
        mp.setSpacing(6)

        # ── 顶栏：头像 + 名字 + 签到状态 + 签到按钮 ──
        top_bar = QHBoxLayout()
        top_bar.setSpacing(10)

        self._avatar = QLabel(self)
        self._avatar.setFixedSize(36, 36)
        top_bar.addWidget(self._avatar)

        self._name_label = StrongBodyLabel("", self)
        self._name_label.setStyleSheet("font-size:13px;")
        top_bar.addWidget(self._name_label)

        self._sign_status_label = BodyLabel("", self)
        self._sign_status_label.setStyleSheet("color:#ff9800;font-size:12px;")
        top_bar.addWidget(self._sign_status_label)

        top_bar.addStretch()

        self.sign_btn = PushButton(FluentIcon.CALENDAR, "签  到", self)
        self.sign_btn.setFixedSize(120, 34)
        self.sign_btn.setStyleSheet(
            "PushButton{font-size:14px;font-weight:bold;background-color:#2e7d32;"
            "color:#fff;border-radius:4px;}"
            "PushButton:hover{background-color:#388e3c;}"
            "PushButton:disabled{background-color:#444;color:#888;}"
        )
        self.sign_btn.clicked.connect(self._on_sign)
        top_bar.addWidget(self.sign_btn)
        mp.addLayout(top_bar)

        # 进度文字
        self._progress_lbl = CaptionLabel("", self)
        self._progress_lbl.setStyleSheet("color:#aaa;padding:2px 0 6px 0;")
        mp.addWidget(self._progress_lbl)

        # ── 中部：左网格 + 右历史 ──
        body = QHBoxLayout()
        body.setSpacing(12)

        # 左侧：卡片网格（去掉滚动，直接展示全部 30 天）
        self._grid_container = QWidget()
        self._grid_container.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self._grid_layout = QGridLayout(self._grid_container)
        self._grid_layout.setSpacing(5)
        self._grid_layout.setContentsMargins(2, 2, 2, 2)
        body.addWidget(self._grid_container, stretch=8)

        # 右侧：签到历史（更紧凑）
        right_panel = QFrame(self)
        right_panel.setObjectName("historyPanel")
        right_panel.setFixedWidth(180)
        right_panel.setStyleSheet(
            "QFrame#historyPanel{background:rgba(255,255,255,0.03);"
            "border-radius:8px;padding:6px;}"
        )
        rl = QVBoxLayout(right_panel)
        rl.setSpacing(2)
        rl.setContentsMargins(6, 6, 6, 6)
        rl.addWidget(BodyLabel("签到统计", self))
        self._history_list = QListWidget(self)
        self._history_list.setStyleSheet(
            "QListWidget{background:transparent;border:none;font-size:11px;color:#fff;}"
            "QListWidget::item{padding:2px 4px;color:#e0e0e0;"
            "border-bottom:1px solid rgba(255,255,255,0.04);}"
            "QListWidget::item:hover{background:rgba(255,255,255,0.05);color:#fff;}"
        )
        rl.addWidget(self._history_list)
        body.addWidget(right_panel, stretch=2)
        mp.addLayout(body)

        # ── 底部：日志 ──
        self._log_area = QTextEdit(self)
        self._log_area.setReadOnly(True)
        self._log_area.setMaximumHeight(80)
        self._log_area.setStyleSheet(
            "QTextEdit{background:rgba(0,0,0,0.2);border:1px solid rgba(255,255,255,0.06);"
            "border-radius:4px;color:#aaa;font-size:11px;padding:4px;}"
        )
        mp.addWidget(self._log_area)

        # ── 底栏：自动签到 + 刷新 ──
        bot_bar = QHBoxLayout()
        bot_bar.setSpacing(12)
        self._auto_sign_switch = SwitchButton(self)
        auto_lbl = BodyLabel("启动助手自动签到", self)
        auto_lbl.setStyleSheet("font-size:12px;color:#aaa;")
        auto_row = QHBoxLayout()
        auto_row.setSpacing(6)
        auto_row.addWidget(self._auto_sign_switch)
        auto_row.addWidget(auto_lbl)
        bot_bar.addLayout(auto_row)
        bot_bar.addStretch()
        refresh_btn = PushButton(FluentIcon.SYNC, "刷新", self)
        refresh_btn.clicked.connect(lambda: self._load_sign_data())
        bot_bar.addWidget(refresh_btn)
        mp.addLayout(bot_bar)

        self.vBoxLayout.addWidget(self.main_panel)
        self.main_panel.hide()
        self._refresh()
        self.vBoxLayout.addStretch()

    # ── 刷新入口 ──
    def _refresh(self):
        logged_in = has_credentials()
        self.login_card.setVisible(not logged_in)
        self.main_panel.setVisible(logged_in)
        if logged_in:
            cred = get_credentials()
            name = cred.get("roleName", "?")
            self._name_label.setText(name)
            self._avatar.setPixmap(
                _make_circle_pixmap(name, 36, "#1565c0", "#fff"))
            self._load_sign_data()
        else:
            # 未登录提示可以放在状态栏之类
            pass

    def _log(self, text: str):
        ts = datetime.now().strftime("%H:%M:%S")
        self._log_area.append(f"[{ts}] {text}")

    # ── 加载签到数据 ──
    def _load_sign_data(self):
        self._log("加载签到数据...")
        try:
            status = init_sign()
        except Exception as e:
            self._log(f"❌ 加载失败: {e}")
            self._sign_status_label.setText("加载失败")
            return

        if status.get("error"):
            self._log(f"⚠️ {status['error']}")
            self._sign_status_label.setText(status["error"])
            self._clear_grid()
            return

        is_signed_today = status.get("isSigIn", False)
        sig_num = status.get("sigInNum", 0)
        goods = status.get("goods", [])

        # isSign = serialNum < sigInNum (Java 逻辑)
        # serialNum 0-based → day = serialNum + 1
        cards_data = []
        for g in goods:
            sn = g.get("serialNum", 0)
            day = sn + 1
            cards_data.append({
                "day": day,
                "name": g.get("goodsName", ""),
                "num": g.get("goodsNum", 0),
                "url": g.get("goodsUrl", ""),
                "is_signed": sn < sig_num,
            })

        # 签到状态
        if is_signed_today:
            self._sign_status_label.setText("✅ 今日已签到")
            self._sign_status_label.setStyleSheet("color:#4caf50;font-size:12px;")
            self.sign_btn.setText("已签到")
            self.sign_btn.setEnabled(False)
        else:
            self._sign_status_label.setText("(今日尚未签到)")
            self._sign_status_label.setStyleSheet("color:#ff9800;font-size:12px;")
            self.sign_btn.setText("签  到")
            self.sign_btn.setEnabled(True)
            self.sign_btn.setStyleSheet(
                "PushButton{font-size:14px;font-weight:bold;background-color:#2e7d32;"
                "color:#fff;border-radius:4px;}"
                "PushButton:hover{background-color:#388e3c;}"
            )

        self._progress_lbl.setText(f"本月已签到 {sig_num} 天  /  共 {len(cards_data)} 天")

        # 渲染网格
        self._render_grid(cards_data)

        # 加载历史
        self._load_history()

        # 后台加载图标
        self._load_icons_async(cards_data)

    def _render_grid(self, cards_data: list[dict]):
        self._clear_grid()
        today = datetime.now().day
        COLS = 5

        for i, cd in enumerate(cards_data):
            card = _GoodCard(
                day=cd["day"],
                name=cd["name"],
                num=cd["num"],
                is_signed=cd["is_signed"],
                is_today=(cd["day"] == today and not cd["is_signed"]),
                parent=self._grid_container,
            )
            self._grid_layout.addWidget(card, i // COLS, i % COLS)
            self._cards.append(card)

        # 填满最后一行空白
        total = len(cards_data)
        last_row_start = (total // COLS) * COLS
        remainder = total - last_row_start
        if remainder > 0:
            for _ in range(COLS - remainder):
                spacer = QWidget()
                spacer.setFixedSize(76, 92)
                self._grid_layout.addWidget(spacer, total // COLS, remainder)
                remainder += 1

    def _clear_grid(self):
        self._cards.clear()
        while self._grid_layout.count():
            item = self._grid_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

    def _load_icons_async(self, cards_data: list[dict]):
        """后台线程批量下载奖励图标。"""
        urls = []
        for i, cd in enumerate(cards_data):
            if cd.get("url"):
                urls.append((i, cd["url"]))
        if not urls:
            return

        self._loader = _ImageLoader(urls, self)
        self._loader.loaded.connect(self._on_icon_loaded)
        self._loader.start()

    def _on_icon_loaded(self, idx: int, pixmap: QPixmap):
        if idx < len(self._cards):
            self._cards[idx].set_icon(pixmap)

    # ── 加载历史 ──
    def _load_history(self):
        self._history_list.clear()
        try:
            records = get_sign_records()
        except Exception:
            return
        if not records:
            self._history_list.addItem("暂无记录")
            return
        for r in records[:30]:  # 最多30条
            name = r.get("goodsName", "")
            num = r.get("goodsNum", 0)
            date = r.get("sigInDate", "")
            text = f"{name} ×{num}"
            item = QListWidgetItem(text)
            item.setToolTip(date)
            self._history_list.addItem(item)

    # ── 按钮事件 ──
    def _on_send_sms(self):
        phone = self.phone_input.text().strip()
        if len(phone) != 11 or not phone.isdigit():
            self._log("❌ 请输入正确的 11 位手机号")
            return
        self.send_sms_btn.setEnabled(False)
        self._log(f"📤 正在向 {phone} 发送验证码...")
        result = send_sms(phone)
        if result["success"]:
            self._log(f"✅ {result['message']}")
            self._sms_cooldown = 60
            self._sms_timer.start(1000)
        elif result.get("need_captcha"):
            self._log("❌ 需要人机验证")
            self.send_sms_btn.setEnabled(True)
        else:
            self._log(f"❌ {result['message']}")
            self.send_sms_btn.setEnabled(True)

    def _tick_sms_cooldown(self):
        self._sms_cooldown -= 1
        if self._sms_cooldown <= 0:
            self._sms_timer.stop()
            self.send_sms_btn.setEnabled(True)
            self.send_sms_btn.setText("获取验证码")
        else:
            self.send_sms_btn.setText(f"重试({self._sms_cooldown}s)")

    def _on_login(self):
        phone = self.phone_input.text().strip()
        code = self.code_input.text().strip()
        if len(phone) != 11:
            self._log("❌ 请输入正确的手机号")
            return
        if len(code) != 6:
            self._log("❌ 请输入 6 位验证码")
            return
        self.login_btn.setEnabled(False)
        self._log("🔐 正在登录...")
        result = login_and_fetch_roles(phone, code)
        if result["success"]:
            self._log(f"✅ {result['message']}")
            self._refresh()
        else:
            self._log(f"❌ {result['message']}")
        self.login_btn.setEnabled(True)

    def _on_sign(self):
        self.sign_btn.setEnabled(False)
        self._log("正在签到...")
        result = do_sign()
        self._log(
            f"✅ {result['message']}" if result["success"]
            else f"❌ {result['message']}"
        )
        self._load_sign_data()

    def auto_sign(self) -> bool:
        if not has_credentials():
            return False
        return do_sign()["success"]

    @property
    def name(self):
        return "库街区签到"

    @property
    def icon(self):
        return FluentIcon.GLOBE
