"""
Cursor Free VIP — Windows GUI (no console).
高保真原型风格：品牌顶栏 · 卡片侧栏 · 深色行号日志 · 底部操作栏
"""
import platform
import sys
import threading
import tkinter as tk
from tkinter import messagebox, ttk

from logo import version
from main import (
    EMOJI,
    ensure_windows_admin,
    initialize_application,
    is_admin,
    run_as_admin,
    run_menu_action,
    translator,
)
from gui_io import GuiInput, install_stdio_redirect, strip_ansi


# ── 设计令牌（对齐高保真原型）──────────────────────────────────────────────
C = {
    "bg": "#F3F5F9",
    "surface": "#FFFFFF",
    "header": "#EEF3FB",
    "border": "#E2E8F0",
    "border_soft": "#EDF1F7",
    "primary": "#2F6BFF",
    "primary_hover": "#2558E0",
    "primary_soft": "#E8F0FF",
    "primary_soft_hover": "#D6E5FF",
    "text": "#1A2333",
    "text_secondary": "#6B778C",
    "text_muted": "#9AA3B2",
    "success": "#16A34A",
    "danger": "#DC2626",
    "log_bg": "#0F1724",
    "log_gutter": "#151E2E",
    "log_fg": "#E6EDF7",
    "log_num": "#4B5568",
    "log_accent": "#60A5FA",
    "log_ok": "#4ADE80",
    "icon_bg": "#EAF1FF",
    "shadow": "#D8E0EC",
}

FONT_UI = ("Microsoft YaHei UI", 10)
FONT_UI_BOLD = ("Microsoft YaHei UI", 10, "bold")
FONT_TITLE = ("Microsoft YaHei UI", 15, "bold")
FONT_VERSION = ("Microsoft YaHei UI", 10)
FONT_SLOGAN = ("Microsoft YaHei UI", 9)
FONT_CARD_TITLE = ("Microsoft YaHei UI", 10, "bold")
FONT_CARD_DESC = ("Microsoft YaHei UI", 8)
FONT_LOG = ("Consolas", 10)
FONT_BTN = ("Microsoft YaHei UI", 9)


def _try_font(preferred, fallback=("Segoe UI",)):
    """Windows 优先微软雅黑，其它平台回退。"""
    if platform.system() == "Windows":
        return preferred
    size = preferred[1] if len(preferred) > 1 else 10
    weight = preferred[2] if len(preferred) > 2 else None
    return (*fallback, size, weight) if weight else (*fallback, size)


FONT_UI = _try_font(FONT_UI)
FONT_UI_BOLD = _try_font(FONT_UI_BOLD)
FONT_TITLE = _try_font(FONT_TITLE)
FONT_VERSION = _try_font(FONT_VERSION)
FONT_SLOGAN = _try_font(FONT_SLOGAN)
FONT_CARD_TITLE = _try_font(FONT_CARD_TITLE)
FONT_CARD_DESC = _try_font(FONT_CARD_DESC)
FONT_BTN = _try_font(FONT_BTN)


class RoundedButton(tk.Frame):
    """扁平圆角风格按钮（用 Frame + Label 模拟）。"""

    def __init__(
        self,
        master,
        text,
        command=None,
        *,
        primary=False,
        padx=14,
        pady=7,
        **kwargs,
    ):
        bg = C["primary"] if primary else C["surface"]
        fg = "#FFFFFF" if primary else C["text"]
        border = C["primary"] if primary else C["border"]
        super().__init__(master, bg=border, padx=1, pady=1, **kwargs)
        self._command = command
        self._primary = primary
        self._enabled = True
        self._inner = tk.Frame(self, bg=bg)
        self._inner.pack(fill=tk.BOTH, expand=True)
        self._label = tk.Label(
            self._inner,
            text=text,
            bg=bg,
            fg=fg,
            font=FONT_BTN,
            padx=padx,
            pady=pady,
            cursor="hand2",
        )
        self._label.pack()
        for w in (self, self._inner, self._label):
            w.bind("<Button-1>", self._on_click)
            w.bind("<Enter>", self._on_enter)
            w.bind("<Leave>", self._on_leave)

    def _on_click(self, _e=None):
        if self._enabled and self._command:
            self._command()

    def _on_enter(self, _e=None):
        if not self._enabled:
            return
        if self._primary:
            self._inner.configure(bg=C["primary_hover"])
            self._label.configure(bg=C["primary_hover"])
        else:
            self._inner.configure(bg=C["primary_soft"])
            self._label.configure(bg=C["primary_soft"])

    def _on_leave(self, _e=None):
        if not self._enabled:
            return
        bg = C["primary"] if self._primary else C["surface"]
        self._inner.configure(bg=bg)
        self._label.configure(bg=bg)

    def configure(self, **kwargs):
        if "text" in kwargs:
            self._label.configure(text=kwargs.pop("text"))
        if "state" in kwargs:
            state = kwargs.pop("state")
            self._enabled = state != tk.DISABLED
            fg = "#FFFFFF" if self._primary else C["text"]
            if not self._enabled:
                fg = C["text_muted"]
                bg = C["border_soft"] if not self._primary else "#93B4FF"
                self.configure_bg(bg)
                self._label.configure(fg=fg, cursor="arrow")
            else:
                bg = C["primary"] if self._primary else C["surface"]
                self.configure_bg(bg)
                self._label.configure(fg=fg, cursor="hand2")
        if kwargs:
            super().configure(**kwargs)

    def configure_bg(self, bg):
        self._inner.configure(bg=bg)
        self._label.configure(bg=bg)

    def config(self, **kwargs):
        self.configure(**kwargs)


class ActionCard(tk.Frame):
    """左侧功能卡片：图标 · 标题 · 副标题 · 右箭头。"""

    def __init__(self, master, icon, title, desc, command, selected=False):
        super().__init__(master, bg=C["bg"])
        self._command = command
        self._selected = selected
        self._enabled = True
        self._icon = icon
        self._title = title
        self._desc = desc

        self._shell = tk.Frame(self, bg=C["border"], padx=1, pady=1)
        self._shell.pack(fill=tk.X, padx=10, pady=4)
        self._body = tk.Frame(self._shell, bg=C["surface"], cursor="hand2")
        self._body.pack(fill=tk.X)

        self._icon_box = tk.Label(
            self._body,
            text=icon,
            width=3,
            font=("Segoe UI Emoji", 12),
            bg=C["icon_bg"],
            fg=C["primary"],
            padx=6,
            pady=10,
        )
        self._icon_box.pack(side=tk.LEFT, padx=(10, 8), pady=8)

        text_col = tk.Frame(self._body, bg=C["surface"])
        text_col.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, pady=8)
        self._title_lbl = tk.Label(
            text_col,
            text=title,
            anchor=tk.W,
            font=FONT_CARD_TITLE,
            bg=C["surface"],
            fg=C["text"],
        )
        self._title_lbl.pack(fill=tk.X)
        self._desc_lbl = tk.Label(
            text_col,
            text=desc,
            anchor=tk.W,
            font=FONT_CARD_DESC,
            bg=C["surface"],
            fg=C["text_secondary"],
        )
        self._desc_lbl.pack(fill=tk.X)

        self._chev = tk.Label(
            self._body,
            text="›",
            font=("Segoe UI", 16),
            bg=C["surface"],
            fg=C["text_muted"],
            padx=12,
        )
        self._chev.pack(side=tk.RIGHT)

        self._widgets = [
            self._shell,
            self._body,
            self._icon_box,
            text_col,
            self._title_lbl,
            self._desc_lbl,
            self._chev,
        ]
        for w in self._widgets:
            w.bind("<Button-1>", self._on_click)
            w.bind("<Enter>", self._on_enter)
            w.bind("<Leave>", self._on_leave)

        self._apply_selected()

    def _on_click(self, _e=None):
        if self._enabled and self._command:
            self._command()

    def _on_enter(self, _e=None):
        if not self._enabled or self._selected:
            return
        self._paint(C["primary_soft"], C["primary"], C["text"], C["text_secondary"], C["primary"])

    def _on_leave(self, _e=None):
        if not self._enabled:
            return
        self._apply_selected()

    def set_selected(self, selected):
        self._selected = selected
        self._apply_selected()

    def set_enabled(self, enabled):
        self._enabled = enabled
        cursor = "hand2" if enabled else "arrow"
        self._body.configure(cursor=cursor)
        if self._selected:
            self._apply_selected()
        elif not enabled:
            self._paint(C["border_soft"], C["border"], C["text_muted"], C["text_muted"], C["text_muted"])
        else:
            self._apply_selected()

    def _apply_selected(self):
        if self._selected:
            self._paint(C["primary"], C["primary"], "#FFFFFF", "#DCE7FF", "#FFFFFF", icon_fg="#FFFFFF", icon_bg="#4C82FF")
        else:
            self._paint(C["surface"], C["border"], C["text"], C["text_secondary"], C["text_muted"])

    def _paint(self, bg, border, title_fg, desc_fg, chev_fg, icon_fg=None, icon_bg=None):
        self._shell.configure(bg=border)
        self._body.configure(bg=bg)
        self._title_lbl.configure(bg=bg, fg=title_fg)
        self._desc_lbl.configure(bg=bg, fg=desc_fg)
        self._chev.configure(bg=bg, fg=chev_fg)
        # 文本列
        for child in self._body.winfo_children():
            if isinstance(child, tk.Frame):
                child.configure(bg=bg)
        self._icon_box.configure(
            bg=icon_bg or (C["icon_bg"] if not self._selected else "#4C82FF"),
            fg=icon_fg or (C["primary"] if not self._selected else "#FFFFFF"),
        )


class HealthCheckGate:
    """启动前健康检查：管理员权限 + Cursor 路径。通过后才进入主界面。"""

    def __init__(self):
        self.root = tk.Tk()
        self.root.title(f"Cursor Free VIP v{version} · 启动检查")
        self.root.minsize(520, 360)
        self.root.geometry("560x400")
        self.root.resizable(False, False)
        self.root.configure(bg=C["bg"])
        self.passed = False

        self._build_ui()
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)
        self.root.after(80, self._run_checks)

    def _build_ui(self):
        pad = tk.Frame(self.root, bg=C["bg"], padx=28, pady=24)
        pad.pack(fill=tk.BOTH, expand=True)

        brand = tk.Frame(pad, bg=C["bg"])
        brand.pack(fill=tk.X)
        icon = tk.Label(
            brand,
            text="🚀",
            font=("Segoe UI Emoji", 22),
            bg=C["primary"],
            fg="#FFFFFF",
            width=3,
            padx=4,
            pady=6,
        )
        icon.pack(side=tk.LEFT, padx=(0, 12))
        titles = tk.Frame(brand, bg=C["bg"])
        titles.pack(side=tk.LEFT, fill=tk.Y)
        tk.Label(titles, text="启动健康检查", font=FONT_TITLE, bg=C["bg"], fg=C["text"]).pack(anchor=tk.W)
        tk.Label(
            titles,
            text="通过权限与路径检查后将进入主界面",
            font=FONT_SLOGAN,
            bg=C["bg"],
            fg=C["text_secondary"],
        ).pack(anchor=tk.W, pady=(2, 0))

        card = tk.Frame(pad, bg=C["border"], padx=1, pady=1)
        card.pack(fill=tk.X, pady=(22, 12))
        inner = tk.Frame(card, bg=C["surface"], padx=18, pady=16)
        inner.pack(fill=tk.X)

        self._admin_row = self._make_row(inner, "管理员权限")
        self._path_row = self._make_row(inner, "Cursor 安装路径")

        self._hint = tk.Label(
            pad,
            text="正在检查…",
            font=FONT_UI,
            bg=C["bg"],
            fg=C["text_secondary"],
            wraplength=480,
            justify=tk.LEFT,
            anchor=tk.W,
        )
        self._hint.pack(anchor=tk.W, fill=tk.X, pady=(4, 8))

        btns = tk.Frame(pad, bg=C["bg"])
        btns.pack(fill=tk.X, side=tk.BOTTOM, pady=(12, 0))
        self._retry_btn = RoundedButton(btns, "重新检查", command=self._run_checks)
        self._retry_btn.pack(side=tk.LEFT)
        self._retry_btn.configure(state=tk.DISABLED)
        self._pick_btn = RoundedButton(btns, "⚙ 选择 Cursor 路径", command=self._pick_path)
        self._pick_btn.pack(side=tk.LEFT, padx=8)
        self._pick_btn.configure(state=tk.DISABLED)
        self._elevate_btn = RoundedButton(btns, "以管理员身份重启", command=self._elevate_and_exit)
        # 不主动展示；仅在 UAC 被拒绝后临时启用
        self._exit_btn = RoundedButton(btns, "退出", command=self._on_close, primary=True)
        self._exit_btn.pack(side=tk.RIGHT)

    def _make_row(self, parent, title):
        row = tk.Frame(parent, bg=C["surface"])
        row.pack(fill=tk.X, pady=8)
        tk.Label(row, text=title, width=16, anchor=tk.W, font=FONT_UI_BOLD, bg=C["surface"], fg=C["text"]).pack(
            side=tk.LEFT
        )
        status = tk.Label(row, text="等待中…", anchor=tk.W, font=FONT_UI, bg=C["surface"], fg=C["text_muted"])
        status.pack(side=tk.LEFT, fill=tk.X, expand=True)
        return status

    def _set_row(self, label, ok, text):
        label.config(text=text, fg=C["success"] if ok else C["danger"])

    def _elevate_and_exit(self):
        if run_as_admin():
            self.root.destroy()
            sys.exit(0)
        self._hint.config(
            text="未能获取管理员权限（可能取消了 UAC）。请点击「以管理员身份重启」重试，或退出后右键「以管理员身份运行」。",
            fg=C["danger"],
        )
        self._elevate_btn.pack(side=tk.LEFT, padx=8)
        self._elevate_btn.configure(state=tk.NORMAL)
        self._retry_btn.configure(state=tk.NORMAL)

    def _pick_path(self):
        from cursor_paths import pick_cursor_app_dir_with_gui

        picked = pick_cursor_app_dir_with_gui(self.root, translator)
        if picked:
            self._hint.config(text=f"已保存路径: {picked}", fg=C["success"])
            self._run_checks()

    def _run_checks(self):
        self._retry_btn.configure(state=tk.DISABLED)
        self._pick_btn.configure(state=tk.DISABLED)
        self._elevate_btn.configure(state=tk.DISABLED)
        self._hint.config(text="正在检查…", fg=C["text_secondary"])
        self._admin_row.config(text="检查中…", fg=C["text_muted"])
        self._path_row.config(text="检查中…", fg=C["text_muted"])
        self.root.update_idletasks()

        if platform.system() == "Windows" and not is_admin():
            self._set_row(self._admin_row, False, "未以管理员运行，正在请求提权…")
            self.root.update_idletasks()
            if ensure_windows_admin(force=True):
                self.root.destroy()
                sys.exit(0)
            self._set_row(self._admin_row, False, "未通过（需要管理员权限）")
            self._hint.config(
                text="未能获取管理员权限（可能取消了 UAC）。请重试提权，或退出后右键「以管理员身份运行」。",
                fg=C["danger"],
            )
            self._elevate_btn.pack(side=tk.LEFT, padx=8)
            self._elevate_btn.configure(state=tk.NORMAL)
            self._retry_btn.configure(state=tk.NORMAL)
            return

        self._set_row(self._admin_row, True, "已是管理员" if platform.system() == "Windows" else "无需检查")

        from cursor_paths import find_cursor_app_dir, get_saved_cursor_app_dir

        found = find_cursor_app_dir()
        saved = get_saved_cursor_app_dir()
        if found:
            note = "已配置" if saved else "已自动检测到"
            self._set_row(self._path_row, True, f"{note}: {found}")
        else:
            self._set_row(self._path_row, False, "未找到 / 未配置")
            self._hint.config(
                text="请选择含 Cursor.exe 的安装目录，或 resources\\app 目录。",
                fg=C["danger"],
            )
            self._pick_btn.configure(state=tk.NORMAL)
            self._retry_btn.configure(state=tk.NORMAL)
            return

        self._hint.config(text="健康检查通过，正在进入主界面…", fg=C["success"])
        self.passed = True
        self.root.after(400, self.root.destroy)

    def _on_close(self):
        self.passed = False
        self.root.destroy()

    def run(self) -> bool:
        self.root.mainloop()
        return self.passed


class CursorFreeVIPApp:
    def __init__(self):
        self.root = tk.Tk()
        self.root.title(f"Cursor Free VIP v{version}")
        self.root.minsize(1080, 700)
        self.root.geometry("1180x760")
        self.root.configure(bg=C["bg"])

        self._busy = False
        self._worker = None
        self._gui_input = None
        self._action_cards = []
        self._selected_choice = None
        self._log_line_count = 0

        self._build_ui()
        self._install_io()
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

    # ── 菜单数据 ──────────────────────────────────────────────────────────
    def _menu_actions(self):
        t = translator.get
        # (choice, icon, title, desc)
        return [
            ("1", "💻", strip_ansi(t("menu.reset")), "清除并生成新的机器ID"),
            ("3", "🅖", strip_ansi(t("menu.register_google")), "通过 Google 账号快速注册"),
            ("4", "🐙", strip_ansi(t("menu.register_github")), "通过 GitHub 账号快速注册"),
            ("5", "✅", strip_ansi(t("menu.register_manual")), "使用自定义邮箱完成注册"),
            ("7", "✕", strip_ansi(t("menu.quit")), "安全关闭正在运行的 Cursor"),
            ("9", "🔄", strip_ansi(t("menu.disable_auto_update")), "阻止 Cursor 自动升级"),
            ("10", "🎯", strip_ansi(t("menu.totally_reset")), "彻底清理并重置 Cursor"),
            ("12", "⚙", strip_ansi(t("menu.config")), "查看当前配置信息"),
            ("13", "🌐", strip_ansi(t("menu.select_chrome_profile")), "指定浏览器配置文件"),
            ("14", "🗑", strip_ansi(t("menu.delete_google_account")), "移除已绑定的 Google 账号"),
            ("15", "📄", strip_ansi(t("menu.bypass_version_check")), "跳过客户端版本校验"),
            ("16", "🛡", strip_ansi(t("menu.check_user_authorized")), "检查当前授权状态"),
            ("17", "🪪", strip_ansi(t("menu.bypass_token_limit")), "解除 Token 使用限制"),
        ]

    # ── 界面构建 ──────────────────────────────────────────────────────────
    def _build_ui(self):
        self._build_header()

        body = tk.Frame(self.root, bg=C["bg"])
        body.pack(fill=tk.BOTH, expand=True, padx=16, pady=(0, 8))

        # 左：功能列表
        left_wrap = tk.Frame(body, bg=C["border"], padx=1, pady=1)
        left_wrap.pack(side=tk.LEFT, fill=tk.Y)
        left = tk.Frame(left_wrap, bg=C["surface"], width=340)
        left.pack(fill=tk.BOTH, expand=True)
        left.pack_propagate(False)

        canvas = tk.Canvas(left, bg=C["bg"], highlightthickness=0, width=320)
        scroll = ttk.Scrollbar(left, orient=tk.VERTICAL, command=canvas.yview)
        self._btn_inner = tk.Frame(canvas, bg=C["bg"])
        self._btn_inner.bind(
            "<Configure>",
            lambda e: canvas.configure(scrollregion=canvas.bbox("all")),
        )
        self._canvas_window = canvas.create_window((0, 0), window=self._btn_inner, anchor=tk.NW)
        canvas.configure(yscrollcommand=scroll.set)

        def _sync_width(event):
            canvas.itemconfigure(self._canvas_window, width=event.width)

        canvas.bind("<Configure>", _sync_width)
        canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scroll.pack(side=tk.RIGHT, fill=tk.Y)

        def _on_mousewheel(event):
            canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")

        def _bind_wheel(_event=None):
            canvas.bind_all("<MouseWheel>", _on_mousewheel)

        def _unbind_wheel(_event=None):
            canvas.unbind_all("<MouseWheel>")

        canvas.bind("<Enter>", _bind_wheel)
        canvas.bind("<Leave>", _unbind_wheel)
        self._btn_inner.bind("<Enter>", _bind_wheel)
        self._side_canvas = canvas

        tk.Label(
            self._btn_inner,
            text="功能菜单",
            font=FONT_UI_BOLD,
            bg=C["bg"],
            fg=C["text_secondary"],
            anchor=tk.W,
            padx=14,
            pady=10,
        ).pack(fill=tk.X)

        self._build_action_buttons()

        # 右：运行日志
        right_wrap = tk.Frame(body, bg=C["border"], padx=1, pady=1)
        right_wrap.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(12, 0))
        right = tk.Frame(right_wrap, bg=C["surface"])
        right.pack(fill=tk.BOTH, expand=True)

        log_header = tk.Frame(right, bg=C["surface"], padx=16, pady=12)
        log_header.pack(fill=tk.X)

        left_h = tk.Frame(log_header, bg=C["surface"])
        left_h.pack(side=tk.LEFT)
        tk.Label(left_h, text="📋", font=("Segoe UI Emoji", 12), bg=C["surface"]).pack(side=tk.LEFT)
        tk.Label(
            left_h,
            text="运行日志",
            font=FONT_UI_BOLD,
            bg=C["surface"],
            fg=C["text"],
            padx=6,
        ).pack(side=tk.LEFT)
        self._log_status = tk.Label(
            left_h,
            text="● 系统就绪",
            font=FONT_UI,
            bg=C["surface"],
            fg=C["success"],
            padx=10,
        )
        self._log_status.pack(side=tk.LEFT)

        right_h = tk.Frame(log_header, bg=C["surface"])
        right_h.pack(side=tk.RIGHT)
        self._clear_log_btn = RoundedButton(right_h, "🗑 清空日志", command=self._clear_log, padx=10, pady=5)
        self._clear_log_btn.pack(side=tk.LEFT)
        self._copy_log_btn = RoundedButton(right_h, "⧉ 复制日志", command=self._copy_log, padx=10, pady=5)
        self._copy_log_btn.pack(side=tk.LEFT, padx=(8, 0))

        log_area = tk.Frame(right, bg=C["log_bg"], padx=0, pady=0)
        log_area.pack(fill=tk.BOTH, expand=True, padx=14, pady=(0, 14))

        self._line_numbers = tk.Text(
            log_area,
            width=4,
            padx=8,
            pady=10,
            takefocus=0,
            borderwidth=0,
            highlightthickness=0,
            font=FONT_LOG,
            bg=C["log_gutter"],
            fg=C["log_num"],
            state=tk.DISABLED,
            cursor="arrow",
        )
        self._line_numbers.pack(side=tk.LEFT, fill=tk.Y)

        self._log = tk.Text(
            log_area,
            wrap=tk.WORD,
            font=FONT_LOG,
            state=tk.DISABLED,
            bg=C["log_bg"],
            fg=C["log_fg"],
            insertbackground=C["log_fg"],
            borderwidth=0,
            highlightthickness=0,
            padx=12,
            pady=10,
            selectbackground="#1E3A5F",
        )
        self._log.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        self._log.tag_configure("accent", foreground=C["log_accent"])
        self._log.tag_configure("ok", foreground=C["log_ok"])
        self._log.tag_configure("muted", foreground=C["log_num"])

        log_scroll = ttk.Scrollbar(log_area, command=self._sync_scroll)
        log_scroll.pack(side=tk.RIGHT, fill=tk.Y)
        self._log.configure(yscrollcommand=self._on_log_scroll)
        self._line_numbers.configure(yscrollcommand=lambda *_: None)

        self._build_footer()

    def _build_header(self):
        header_border = tk.Frame(self.root, bg=C["border"], height=1)
        header_border.pack(fill=tk.X, side=tk.TOP)
        header = tk.Frame(self.root, bg=C["header"], padx=18, pady=14)
        header.pack(fill=tk.X)

        left = tk.Frame(header, bg=C["header"])
        left.pack(side=tk.LEFT)

        icon = tk.Label(
            left,
            text="🚀",
            font=("Segoe UI Emoji", 18),
            bg=C["primary"],
            fg="#FFFFFF",
            width=3,
            padx=2,
            pady=4,
        )
        icon.pack(side=tk.LEFT, padx=(0, 12))

        titles = tk.Frame(left, bg=C["header"])
        titles.pack(side=tk.LEFT)
        title_row = tk.Frame(titles, bg=C["header"])
        title_row.pack(anchor=tk.W)
        tk.Label(
            title_row,
            text="Cursor Free VIP",
            font=FONT_TITLE,
            bg=C["header"],
            fg=C["text"],
        ).pack(side=tk.LEFT)
        tk.Label(
            title_row,
            text=f"v{version}",
            font=FONT_VERSION,
            bg=C["header"],
            fg=C["text_secondary"],
            padx=8,
        ).pack(side=tk.LEFT, pady=(4, 0))
        tk.Label(
            titles,
            text="免费使用 · 简单高效 · 助力开发",
            font=FONT_SLOGAN,
            bg=C["header"],
            fg=C["text_secondary"],
        ).pack(anchor=tk.W, pady=(2, 0))

        right = tk.Frame(header, bg=C["header"])
        right.pack(side=tk.RIGHT)

        # 语言
        lang_box = tk.Frame(right, bg=C["surface"], highlightbackground=C["border"], highlightthickness=1)
        lang_box.pack(side=tk.LEFT, padx=(0, 10))
        tk.Label(lang_box, text="🌐", font=("Segoe UI Emoji", 10), bg=C["surface"], padx=6).pack(side=tk.LEFT)
        self._lang_var = tk.StringVar(value=translator.current_language)
        langs = translator.get_available_languages()
        self._lang_combo = ttk.Combobox(
            lang_box,
            textvariable=self._lang_var,
            values=langs,
            state="readonly",
            width=10,
            font=FONT_BTN,
        )
        self._lang_combo.pack(side=tk.LEFT, padx=(0, 6), pady=4)
        self._lang_combo.bind("<<ComboboxSelected>>", self._on_language_change)

        # 管理员标记
        admin_box = tk.Frame(right, bg=C["surface"], highlightbackground=C["border"], highlightthickness=1)
        admin_box.pack(side=tk.LEFT, padx=(0, 10))
        self._admin_var = tk.BooleanVar(value=False)
        self._admin_check = tk.Checkbutton(
            admin_box,
            text="管理员",
            variable=self._admin_var,
            font=FONT_BTN,
            bg=C["surface"],
            fg=C["text"],
            activebackground=C["surface"],
            selectcolor=C["surface"],
            state=tk.DISABLED,
            padx=8,
            pady=4,
        )
        self._admin_check.pack()

        self._shop_label = tk.Label(
            right,
            text="",
            font=FONT_BTN,
            bg=C["header"],
            fg=C["text_secondary"],
            padx=4,
        )
        self._shop_label.pack(side=tk.LEFT)

        self._refresh_admin_label()
        self._refresh_shop_label()

    def _build_footer(self):
        footer_line = tk.Frame(self.root, bg=C["border"], height=1)
        footer_line.pack(fill=tk.X, side=tk.BOTTOM)
        footer = tk.Frame(self.root, bg=C["surface"], padx=16, pady=10)
        footer.pack(fill=tk.X, side=tk.BOTTOM)

        left = tk.Frame(footer, bg=C["surface"])
        left.pack(side=tk.LEFT)
        RoundedButton(left, "🗑 清空日志", command=self._clear_log).pack(side=tk.LEFT)
        RoundedButton(left, "⚙ 选择Cursor路径", command=self._pick_cursor_path).pack(side=tk.LEFT, padx=8)
        RoundedButton(left, "🔗 绑定接码平台", command=self._open_shop_bind_dialog).pack(side=tk.LEFT)

        right = tk.Frame(footer, bg=C["surface"])
        right.pack(side=tk.RIGHT)
        self._status = tk.Label(
            right,
            text="● 就绪",
            font=FONT_UI,
            bg=C["surface"],
            fg=C["success"],
            padx=12,
        )
        self._status.pack(side=tk.LEFT)
        RoundedButton(right, "✕ 退出", command=self._on_close, primary=True).pack(side=tk.LEFT)

    def _build_action_buttons(self):
        self._action_cards = []
        for choice, icon, title, desc in self._menu_actions():
            card = ActionCard(
                self._btn_inner,
                icon=icon,
                title=title,
                desc=desc,
                command=lambda c=choice: self._run_action(c),
                selected=(choice == self._selected_choice),
            )
            card.pack(fill=tk.X)
            self._action_cards.append((choice, card))

    def _rebuild_buttons(self):
        for child in self._btn_inner.winfo_children():
            child.destroy()
        tk.Label(
            self._btn_inner,
            text="功能菜单",
            font=FONT_UI_BOLD,
            bg=C["bg"],
            fg=C["text_secondary"],
            anchor=tk.W,
            padx=14,
            pady=10,
        ).pack(fill=tk.X)
        self._build_action_buttons()

    # ── 日志 ──────────────────────────────────────────────────────────────
    def _sync_scroll(self, *args):
        self._log.yview(*args)
        self._line_numbers.yview(*args)

    def _on_log_scroll(self, first, last):
        self._line_numbers.yview_moveto(first)
        # 同步滚动条位置：由 Text 自己处理；此处仅对齐行号

    def _update_line_numbers(self):
        content = self._log.get("1.0", tk.END)
        lines = content.count("\n")
        # Text 末尾总有一个空行，内容空时显示 1
        if content.strip() == "":
            lines = 1
        nums = "\n".join(str(i) for i in range(1, lines + 1))
        self._line_numbers.configure(state=tk.NORMAL)
        self._line_numbers.delete("1.0", tk.END)
        self._line_numbers.insert("1.0", nums)
        self._line_numbers.configure(state=tk.DISABLED)

    def _append_log_raw(self, text):
        self._log.configure(state=tk.NORMAL)
        start = self._log.index(tk.END)
        self._log.insert(tk.END, text)
        # 简单着色：含 ✓ / 成功 / 开发版本
        if any(k in text for k in ("✓", "成功", "完成", "OK", "Ready")) or "开发版本" in text:
            self._log.tag_add("ok", start, tk.END + "-1c")
        elif any(k in text for k in ("Cursor Free VIP", "INFO", "配置")):
            self._log.tag_add("accent", start, tk.END + "-1c")
        self._log.see(tk.END)
        self._log.configure(state=tk.DISABLED)
        self._update_line_numbers()
        self._line_numbers.yview_moveto(1.0)

    def _clear_log(self):
        self._log.configure(state=tk.NORMAL)
        self._log.delete("1.0", tk.END)
        self._log.configure(state=tk.DISABLED)
        self._update_line_numbers()

    def _copy_log(self):
        text = self._log.get("1.0", tk.END)
        self.root.clipboard_clear()
        self.root.clipboard_append(text)
        self._set_status("日志已复制", ok=True)

    # ── 状态 / 权限标签 ───────────────────────────────────────────────────
    def _set_status(self, message, ok=None, busy=False):
        if busy:
            self._status.config(text=f"● {message}", fg=C["primary"])
            self._log_status.config(text=f"● {message}", fg=C["primary"])
        elif ok is False:
            self._status.config(text=f"● {message}", fg=C["danger"])
            self._log_status.config(text=f"● {message}", fg=C["danger"])
        else:
            self._status.config(text=f"● {message}", fg=C["success"])
            self._log_status.config(text=f"● {message}", fg=C["success"])

    def _refresh_admin_label(self):
        admin = platform.system() != "Windows" or is_admin()
        self._admin_var.set(bool(admin))

    def _refresh_shop_label(self, status=None):
        from config import load_shop_binding

        binding = load_shop_binding()
        if status and status.get("ok"):
            email = status.get("email") or binding.get("email") or ""
            bal = status.get("balance") or ""
            extra = f" · 余额 {bal}" if bal else ""
            self._shop_label.config(text=f"接码已绑定 {email}{extra}", fg=C["success"])
            return
        if binding.get("token") and binding.get("email"):
            self._shop_label.config(text=f"接码 {binding.get('email')}（待校验）", fg=C["text_secondary"])
        elif binding.get("token"):
            self._shop_label.config(text="接码已绑定（待校验）", fg=C["text_secondary"])
        else:
            self._shop_label.config(text="接码未绑定", fg=C["text_muted"])

    def _set_busy(self, busy, message=""):
        self._busy = busy
        for _choice, card in self._action_cards:
            card.set_enabled(not busy)
        if busy:
            self._set_status(message or "运行中…", busy=True)
        else:
            self._set_status(message or "就绪", ok=True)

    # ── 接码绑定对话框（视觉对齐）─────────────────────────────────────────
    def _open_shop_bind_dialog(self):
        from config import load_shop_binding, save_shop_binding
        from shop_otp import (
            ShopApiError,
            ShopClient,
            authorize_via_browser,
            open_self_otp_page,
            verify_binding,
        )

        binding = load_shop_binding()
        dlg = tk.Toplevel(self.root)
        dlg.title("绑定接码平台")
        dlg.geometry("520x560")
        dlg.minsize(480, 520)
        dlg.configure(bg=C["bg"])
        dlg.transient(self.root)
        dlg.grab_set()

        pad = tk.Frame(dlg, bg=C["bg"], padx=20, pady=18)
        pad.pack(fill=tk.BOTH, expand=True)

        tk.Label(pad, text="网页授权绑定", font=FONT_TITLE, bg=C["bg"], fg=C["text"]).pack(anchor=tk.W)
        tk.Label(
            pad,
            text="不要在这里输账号密码（商城登录有图形验证码，软件里无法完成）。\n请点下方「网页登录授权」，用本机已登录的 Chrome/Edge 自动取 Token。",
            font=FONT_SLOGAN,
            bg=C["bg"],
            fg=C["text_secondary"],
            wraplength=470,
            justify=tk.LEFT,
        ).pack(anchor=tk.W, pady=(4, 8))
        tk.Label(
            pad,
            text=f"平台: {binding.get('base_url') or 'https://shop.maven666.top'}",
            font=FONT_UI,
            bg=C["bg"],
            fg=C["text_secondary"],
        ).pack(anchor=tk.W, pady=(0, 10))

        status_var = tk.StringVar(value="")
        status_lbl = tk.Label(
            pad,
            textvariable=status_var,
            wraplength=470,
            font=FONT_UI,
            bg=C["bg"],
            fg=C["text_secondary"],
            justify=tk.LEFT,
            anchor=tk.W,
        )
        status_lbl.pack(anchor=tk.W, pady=(0, 10), fill=tk.X)

        def _dlg_alive():
            try:
                return bool(dlg.winfo_exists())
            except tk.TclError:
                return False

        def set_status(text, ok=None):
            if not _dlg_alive():
                # 对话框已关：把结果写到主窗口日志，避免 TclError
                self._append_log_raw(f"\n[接码绑定] {text}\n")
                return
            try:
                status_var.set(text)
                if ok is True:
                    status_lbl.configure(fg=C["success"])
                elif ok is False:
                    status_lbl.configure(fg=C["danger"])
                else:
                    status_lbl.configure(fg=C["text_secondary"])
            except tk.TclError:
                self._append_log_raw(f"\n[接码绑定] {text}\n")

        def after_bound(st):
            if st.get("ok"):
                bal = st.get("balance") or "?"
                cfg_hint = ""
                try:
                    base = load_shop_binding().get("base_url") or "https://shop.maven666.top"
                    pub = ShopClient(
                        base_url=base, token=load_shop_binding().get("token") or ""
                    ).public_otp_config()
                    price = pub.get("email_price") or ""
                    cur = pub.get("currency") or ""
                    stock = pub.get("email_stock_display") or pub.get("stock_display") or ""
                    cfg_hint = f" · 单价 {price}{cur} · 库存 {stock}"
                except Exception:
                    pass
                msg = f"绑定成功: {st.get('email')} · 余额 {bal}{cfg_hint}"
                set_status(msg, ok=True)
                self._refresh_shop_label(st)
                self._append_log_raw(f"\n接码平台已绑定: {st.get('email')}\n")
            else:
                set_status(st.get("error") or "绑定校验失败", ok=False)

        auth_btn_holder = {"btn": None}

        def do_browser_auth():
            base = binding.get("base_url") or "https://shop.maven666.top"
            set_status("正在用本机浏览器授权…（若 Chrome 正开着会先短暂关闭）")
            btn = auth_btn_holder["btn"]
            if btn and _dlg_alive():
                try:
                    btn.configure(state=tk.DISABLED)
                except tk.TclError:
                    pass

            def worker():
                def status_cb(msg):
                    self.root.after(0, lambda m=msg: set_status(m))

                def finish_ok(st):
                    after_bound(st)
                    if btn and _dlg_alive():
                        try:
                            btn.configure(state=tk.NORMAL)
                        except tk.TclError:
                            pass

                def finish_err(msg):
                    err = msg or "授权失败"
                    set_status(err, ok=False)
                    self._append_log_raw(f"\n接码网页授权失败: {err}\n")
                    if btn and _dlg_alive():
                        try:
                            btn.configure(state=tk.NORMAL)
                        except tk.TclError:
                            pass

                try:
                    res = authorize_via_browser(
                        base_url=base,
                        timeout=300,
                        translator=translator,
                        status_cb=status_cb,
                    )
                    if not res.get("ok"):
                        err = res.get("error") or "授权失败"
                        self.root.after(0, lambda e=err: finish_err(e))
                        return
                    st = verify_binding(translator)
                    self.root.after(0, lambda s=st: finish_ok(s))
                except Exception as exc:
                    self.root.after(0, lambda e=str(exc): finish_err(e))

            threading.Thread(target=worker, daemon=True).start()

        def do_show_token_help():
            base = binding.get("base_url") or "https://shop.maven666.top"
            messagebox.showinfo(
                "如何获取 Token",
                "推荐：直接点「网页登录授权」，软件会自动从本机浏览器读取 Token。\n\n"
                "若要手动复制 Token：\n"
                f"1. 用 Chrome 打开 {base} 并登录\n"
                "2. 按 F12 打开开发者工具\n"
                "3. 切到「控制台 / Console」\n"
                "4. 输入并回车：\n"
                "   localStorage.getItem('user_token')\n"
                "5. 复制返回的长字符串（去掉引号）\n"
                "6. 粘贴到下方「手动粘贴 Token」后点「用 Token 绑定」\n\n"
                "也可在 Application → Local Storage → 本站域名 → user_token 查看。",
                parent=dlg,
            )

        def do_paste_token():
            pasted = token_var.get().strip().strip('"').strip("'")
            if not pasted:
                set_status("请先按「如何获取 Token」说明复制，再粘贴到输入框", ok=False)
                return
            base = binding.get("base_url") or "https://shop.maven666.top"
            try:
                client = ShopClient(base_url=base, token=pasted)
                me = client.me()
                user = me.get("user") if isinstance(me.get("user"), dict) else me
                save_shop_binding(
                    email=(user or {}).get("email") or "",
                    token=client.token,
                    user_id=str((user or {}).get("id") or ""),
                    base_url=base,
                    enabled=True,
                )
                after_bound(verify_binding(translator))
                token_var.set("")
            except ShopApiError as exc:
                set_status(str(exc), ok=False)
            except Exception as exc:
                set_status(str(exc), ok=False)

        def do_unbind():
            save_shop_binding(clear_token=True, email="")
            self._refresh_shop_label()
            set_status("已解除绑定", ok=True)
            self._append_log_raw("\n接码平台已解除绑定\n")

        def do_open_page():
            url = open_self_otp_page(binding.get("base_url") or "https://shop.maven666.top")
            set_status(f"已打开: {url}")

        auth_btn = RoundedButton(pad, "① 网页登录授权（本机浏览器 · 推荐）", command=do_browser_auth, primary=True)
        auth_btn.pack(fill=tk.X, pady=(0, 8))
        auth_btn_holder["btn"] = auth_btn

        help_row = tk.Frame(pad, bg=C["bg"])
        help_row.pack(fill=tk.X, pady=(0, 10))
        RoundedButton(help_row, "如何获取 Token？", command=do_show_token_help).pack(side=tk.LEFT)
        RoundedButton(help_row, "打开接码页", command=do_open_page).pack(side=tk.LEFT, padx=8)

        adv_wrap = tk.Frame(pad, bg=C["border"], padx=1, pady=1)
        adv_wrap.pack(fill=tk.X, pady=(4, 8))
        adv = tk.Frame(adv_wrap, bg=C["surface"], padx=12, pady=10)
        adv.pack(fill=tk.X)
        tk.Label(
            adv,
            text="② 备用：手动粘贴 Token（一般不用）",
            font=FONT_UI_BOLD,
            bg=C["surface"],
            fg=C["text"],
        ).pack(anchor=tk.W)
        tk.Label(
            adv,
            text="仅当网页授权失败时使用。获取方法点上方「如何获取 Token？」",
            font=FONT_SLOGAN,
            bg=C["surface"],
            fg=C["text_muted"],
            wraplength=430,
            justify=tk.LEFT,
        ).pack(anchor=tk.W, pady=(4, 0))
        token_row = tk.Frame(adv, bg=C["surface"])
        token_row.pack(fill=tk.X, pady=(8, 0))
        token_var = tk.StringVar()
        tk.Entry(
            token_row,
            textvariable=token_var,
            font=FONT_UI,
            relief=tk.FLAT,
            highlightthickness=1,
            highlightbackground=C["border"],
            highlightcolor=C["primary"],
            bg="#FAFBFD",
        ).pack(side=tk.LEFT, fill=tk.X, expand=True, ipady=4)
        RoundedButton(token_row, "用 Token 绑定", command=do_paste_token).pack(side=tk.LEFT, padx=(8, 0))

        btns = tk.Frame(pad, bg=C["bg"])
        btns.pack(fill=tk.X, side=tk.BOTTOM, pady=(8, 0))
        RoundedButton(btns, "解除绑定", command=do_unbind).pack(side=tk.LEFT)
        RoundedButton(btns, "关闭", command=dlg.destroy).pack(side=tk.RIGHT)

        def probe():
            st = verify_binding(translator)
            self.root.after(0, lambda: self._apply_shop_probe(st, set_status))

        threading.Thread(target=probe, daemon=True).start()

    def _apply_shop_probe(self, st, set_status=None):
        self._refresh_shop_label(st if st.get("ok") else None)
        if set_status:
            if st.get("ok"):
                bal = st.get("balance") or "?"
                set_status(f"当前已绑定: {st.get('email')} · 余额 {bal}", ok=True)
            else:
                set_status(st.get("error") or "未绑定", ok=False)

    # ── IO / 行为 ─────────────────────────────────────────────────────────
    def _install_io(self):
        self._gui_input = GuiInput(self.root, self._append_log_raw)
        self._gui_input.install()
        install_stdio_redirect(self.root, self._log, self._append_log_raw, self._gui_input)

    def _on_language_change(self, _event=None):
        code = self._lang_var.get()
        if translator.set_language(code):
            self._rebuild_buttons()
            self._append_log_raw(f"\n{translator.get('menu.select_language')}: {code}\n")

    def _ensure_admin_before_action(self) -> bool:
        if platform.system() != "Windows" or is_admin():
            return True
        ok = messagebox.askokcancel(
            "Cursor Free VIP",
            "当前不是管理员权限，需要以管理员身份重启后才能使用此功能。\n\n点击「确定」将请求提权并重启。",
            parent=self.root,
        )
        if not ok:
            return False
        if run_as_admin():
            self.root.destroy()
            sys.exit(0)
        messagebox.showwarning(
            "Cursor Free VIP",
            "未能获取管理员权限。请右键本程序选择「以管理员身份运行」后重试。",
            parent=self.root,
        )
        return False

    def _ensure_cursor_path_before_action(self) -> bool:
        from cursor_paths import find_cursor_app_dir, pick_cursor_app_dir_with_gui

        if find_cursor_app_dir():
            return True
        messagebox.showwarning(
            "Cursor Free VIP",
            translator.get("config.cursor_path_not_found"),
            parent=self.root,
        )
        picked = pick_cursor_app_dir_with_gui(self.root, translator)
        if picked:
            self._append_log_raw(f"\nCursor 路径: {picked}\n")
            return True
        return False

    def _run_action(self, choice):
        if self._busy:
            return
        if not self._ensure_admin_before_action():
            return
        if choice not in ("7", "12") and not self._ensure_cursor_path_before_action():
            return

        self._selected_choice = choice
        for c, card in self._action_cards:
            card.set_selected(c == choice)

        title = next((t for ch, _i, t, _d in self._menu_actions() if ch == choice), choice)
        self._set_busy(True, f"正在执行: {title}")

        def worker():
            try:
                should_exit = run_menu_action(choice)
                if should_exit:
                    self.root.after(0, self._on_close)
            except Exception as exc:
                msg = translator.get("menu.error_occurred", error=str(exc))
                self.root.after(
                    0,
                    lambda: messagebox.showerror("Cursor Free VIP", strip_ansi(msg), parent=self.root),
                )
            finally:
                self.root.after(0, lambda: self._set_busy(False))

        threading.Thread(target=worker, daemon=True).start()

    def _pick_cursor_path(self):
        from cursor_paths import get_saved_cursor_app_dir, pick_cursor_app_dir_with_gui

        picked = pick_cursor_app_dir_with_gui(self.root, translator)
        if picked:
            self._append_log_raw(f"\nCursor 路径: {picked}\n")
            messagebox.showinfo(
                "Cursor Free VIP",
                f"已保存:\n{picked}",
                parent=self.root,
            )
        else:
            current = get_saved_cursor_app_dir()
            if current:
                messagebox.showinfo(
                    "Cursor Free VIP",
                    f"当前路径:\n{current}",
                    parent=self.root,
                )

    def _on_close(self):
        if self._gui_input:
            self._gui_input.restore()
        try:
            self.root.unbind_all("<MouseWheel>")
        except Exception:
            pass
        self.root.destroy()

    def _startup(self):
        self._append_log_raw(f"Cursor Free VIP v{version}\n")
        self._append_log_raw(f"{translator.get('menu.title')}\n\n")
        self._refresh_admin_label()
        self._refresh_shop_label()

        def init_worker():
            try:
                cfg = initialize_application(skip_update_check=False)
                if cfg is None:
                    self.root.after(
                        0,
                        lambda: messagebox.showerror(
                            "Cursor Free VIP",
                            translator.get("menu.config_init_failed"),
                            parent=self.root,
                        ),
                    )
                try:
                    from shop_otp import verify_binding

                    st = verify_binding(translator)
                    self.root.after(0, lambda: self._on_shop_startup_probe(st))
                except Exception as shop_exc:
                    self.root.after(
                        0,
                        lambda: self._append_log_raw(f"\n接码绑定检查跳过: {shop_exc}\n"),
                    )
            except Exception as exc:
                self.root.after(
                    0,
                    lambda: messagebox.showerror("Cursor Free VIP", str(exc), parent=self.root),
                )
            finally:
                self.root.after(0, lambda: self._set_busy(False))

        self._set_busy(True, "初始化…")
        threading.Thread(target=init_worker, daemon=True).start()

    def _on_shop_startup_probe(self, st):
        self._refresh_shop_label(st if st.get("ok") else None)
        if st.get("ok"):
            bal = st.get("balance") or ""
            extra = f"，余额 {bal}" if bal else ""
            self._append_log_raw(f"接码平台: 已绑定 {st.get('email')}{extra}\n")
        elif st.get("error"):
            self._append_log_raw(f"接码平台: {st.get('error')}\n")

    def run(self):
        self.root.after(100, self._startup)
        self.root.mainloop()


def run_gui():
    gate = HealthCheckGate()
    if not gate.run():
        return
    app = CursorFreeVIPApp()
    app.run()


if __name__ == "__main__":
    run_gui()
