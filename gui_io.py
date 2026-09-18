"""Redirect stdout/stderr and input() for GUI mode."""
import builtins
import re
import sys
import threading
from collections import deque
import tkinter as tk
from tkinter import messagebox, ttk

ANSI_ESCAPE = re.compile(r"\x1B(?:[@-Z\\-_]|\[[0-?]*[ -/]*[@-~])")
CHOICE_RANGE = re.compile(r"0-(\d+)")
MENU_LINE = re.compile(r"^(\d+)\.\s*(.+)$")


def strip_ansi(text):
    return ANSI_ESCAPE.sub("", text)


def _is_email_prompt(prompt):
    p = strip_ansi(str(prompt)).lower()
    return any(k in p for k in ("邮箱", "email", "e-mail", "mail address", "manual_email"))


class TextRedirector:
    """Thread-safe write target for a tkinter Text widget."""

    def __init__(self, append_callback):
        self._append = append_callback
        self._lock = threading.Lock()

    def write(self, text):
        if not text:
            return
        with self._lock:
            self._append(strip_ansi(text))

    def flush(self):
        pass


class _BaseInputDialog(tk.Toplevel):
    """Modal input without grab_set (avoids Windows IME blocking '.' key)."""

    def __init__(self, parent, title):
        super().__init__(parent)
        self.title(title)
        self.result = None
        self.transient(parent)
        self.resizable(False, False)
        self.attributes("-topmost", True)
        self.protocol("WM_DELETE_WINDOW", self._on_cancel)

    def _finish_setup(self, entry_widget):
        self.update_idletasks()
        entry_widget.focus_force()
        self.after(80, entry_widget.focus_force)
        self.lift()
        self.wait_window()

    def _on_ok(self, value):
        self.result = value
        self.attributes("-topmost", False)
        self.destroy()

    def _on_cancel(self):
        self.result = None
        self.attributes("-topmost", False)
        self.destroy()


class _NumericChoiceDialog(_BaseInputDialog):
    def __init__(self, parent, prompt, max_choice, option_labels=None):
        super().__init__(parent, "Cursor Free VIP")
        self._var = tk.StringVar(value="0")
        option_labels = option_labels or {}

        frame = ttk.Frame(self, padding=12)
        frame.pack(fill=tk.BOTH, expand=True)

        ttk.Label(frame, text=strip_ansi(prompt)[:600], wraplength=420, justify=tk.LEFT).pack(
            anchor=tk.W, pady=(0, 10)
        )

        for i in range(max_choice + 1):
            label = option_labels.get(i, f"选项 {i}")
            ttk.Radiobutton(frame, text=label, variable=self._var, value=str(i)).pack(
                anchor=tk.W, pady=2
            )

        btn_row = ttk.Frame(frame)
        btn_row.pack(fill=tk.X, pady=(12, 0))
        ttk.Button(btn_row, text="确定", command=self._submit).pack(side=tk.RIGHT, padx=(6, 0))
        ttk.Button(btn_row, text="取消 (视为 0)", command=self._on_cancel).pack(side=tk.RIGHT)

        self.update_idletasks()
        self.lift()
        self.wait_window()

    def _submit(self):
        self._on_ok(self._var.get())


class _EmailInputDialog(_BaseInputDialog):
    """Email input with insert shortcuts — fixes '.' not typing under Chinese IME."""

    def __init__(self, parent, title, prompt):
        super().__init__(parent, title)
        self._var = tk.StringVar()

        frame = ttk.Frame(self, padding=12)
        frame.pack(fill=tk.BOTH, expand=True)

        ttk.Label(frame, text=prompt or "请输入邮箱地址", wraplength=440, justify=tk.LEFT).pack(
            anchor=tk.W, pady=(0, 4)
        )
        ttk.Label(
            frame,
            text="若键盘无法输入「.」，请点击下方快捷按钮，或 Ctrl+V 粘贴完整邮箱",
            wraplength=440,
            foreground="#666666",
            font=("Segoe UI", 9),
        ).pack(anchor=tk.W, pady=(0, 8))

        self._entry = tk.Entry(frame, textvariable=self._var, width=52, font=("Segoe UI", 11))
        self._entry.pack(fill=tk.X, pady=(0, 8))

        self._entry.bind("<Return>", lambda _e: self._submit())
        self._entry.bind("<Escape>", lambda _e: self._on_cancel())
        self._entry.bind("<Control-v>", self._paste_clipboard)
        self._entry.bind("<Control-V>", self._paste_clipboard)
        self._entry.bind("<KeyPress>", self._on_keypress, add="+")

        shortcuts = ttk.Frame(frame)
        shortcuts.pack(fill=tk.X, pady=(0, 10))
        for label, text in (
            (".", "."),
            ("@", "@"),
            (".com", ".com"),
            (".cn", ".cn"),
            (".net", ".net"),
            (".org", ".org"),
            ("space", " "),
        ):
            ttk.Button(
                shortcuts,
                text=label,
                width=6,
                command=lambda t=text: self._insert_text(t),
            ).pack(side=tk.LEFT, padx=2)

        ttk.Button(shortcuts, text="粘贴", command=self._paste_clipboard_btn).pack(side=tk.LEFT, padx=6)

        btn_row = ttk.Frame(frame)
        btn_row.pack(fill=tk.X)
        ttk.Button(btn_row, text="确定", command=self._submit).pack(side=tk.RIGHT, padx=(6, 0))
        ttk.Button(btn_row, text="取消", command=self._on_cancel).pack(side=tk.RIGHT)

        self._finish_setup(self._entry)

    def _insert_text(self, text):
        entry = self._entry
        try:
            start = entry.index(tk.SEL_FIRST)
            end = entry.index(tk.SEL_LAST)
            entry.delete(start, end)
            pos = start
        except tk.TclError:
            pos = entry.index(tk.INSERT)
        entry.insert(pos, text)
        entry.icursor(pos + len(text))
        entry.focus_force()

    def _on_keypress(self, event):
        ch = event.char
        if ch in (".", "。", "．"):
            self._insert_text(".")
            return "break"
        if event.keysym in ("period", "KP_Decimal") and not ch:
            self._insert_text(".")
            return "break"
        return None

    def _paste_clipboard(self, _event=None):
        self._paste_clipboard_btn()
        return "break"

    def _paste_clipboard_btn(self):
        try:
            data = self.clipboard_get().strip()
            if data:
                self._var.set(data)
                self._entry.icursor(tk.END)
        except tk.TclError:
            messagebox.showwarning("粘贴失败", "剪贴板中没有文本", parent=self)

    def _submit(self):
        self._on_ok(self._var.get().strip())


class _StringInputDialog(_BaseInputDialog):
    def __init__(self, parent, title, prompt):
        super().__init__(parent, title)
        self._var = tk.StringVar()

        frame = ttk.Frame(self, padding=12)
        frame.pack(fill=tk.BOTH, expand=True)

        if prompt:
            ttk.Label(frame, text=prompt, wraplength=420, justify=tk.LEFT).pack(
                anchor=tk.W, pady=(0, 8)
            )

        self._entry = tk.Entry(frame, textvariable=self._var, width=48, font=("Segoe UI", 11))
        self._entry.pack(fill=tk.X, pady=(0, 12))
        self._entry.bind("<Return>", lambda _e: self._submit())
        self._entry.bind("<Escape>", lambda _e: self._on_cancel())
        self._entry.bind("<Control-v>", self._paste, add="+")
        self._entry.bind("<Control-V>", self._paste, add="+")

        btn_row = ttk.Frame(frame)
        btn_row.pack(fill=tk.X)
        ttk.Button(btn_row, text="确定", command=self._submit).pack(side=tk.RIGHT, padx=(6, 0))
        ttk.Button(btn_row, text="取消", command=self._on_cancel).pack(side=tk.RIGHT)

        self._finish_setup(self._entry)

    def _paste(self, _event=None):
        try:
            self._var.set(self.clipboard_get().strip())
        except tk.TclError:
            pass
        return "break"

    def _submit(self):
        self._on_ok(self._var.get())


class GuiInput:
    """Replace builtins.input with dialogs scheduled on the Tk main thread."""

    def __init__(self, root, log_append=None):
        self._root = root
        self._log_append = log_append
        self._original_input = builtins.input
        self._last_log_hint = ""
        self._recent_lines = deque(maxlen=40)

    def install(self):
        builtins.input = self._gui_input

    def restore(self):
        builtins.input = self._original_input

    def note_log_line(self, line):
        """Track recent log text to detect email input when prompt is empty."""
        clean = strip_ansi(str(line)).strip()
        self._last_log_hint = clean
        if clean:
            self._recent_lines.append(clean)

    def _choice_labels_from_log(self, max_choice):
        labels = {}
        for ln in self._recent_lines:
            m = MENU_LINE.match(ln)
            if not m:
                continue
            idx = int(m.group(1))
            if 0 <= idx <= max_choice:
                labels[idx] = ln
        return labels

    def _ask_numeric_choice(self, prompt, max_choice):
        labels = self._choice_labels_from_log(max_choice)
        dialog = _NumericChoiceDialog(
            self._root,
            strip_ansi(str(prompt)) or "请选择",
            max_choice,
            labels,
        )
        if dialog.result is None:
            return "0"
        return str(dialog.result)

    def _ask_string_on_main_thread(self, prompt):
        clean = strip_ansi(str(prompt))[:800]
        if not clean and _is_email_prompt(self._last_log_hint):
            clean = self._last_log_hint
        if _is_email_prompt(clean) or _is_email_prompt(self._last_log_hint):
            dialog = _EmailInputDialog(
                self._root,
                "Cursor Free VIP — 邮箱",
                clean or "请输入完整邮箱（含 @ 和域名后缀）",
            )
        else:
            dialog = _StringInputDialog(
                self._root,
                "Cursor Free VIP",
                clean or "请输入：",
            )
        if dialog.result is None:
            return ""
        return dialog.result

    def _gui_input(self, prompt=""):
        line = strip_ansi(str(prompt))
        if line:
            self._last_log_hint = line
        if self._log_append and prompt:
            self._log_append(line)

        prompt_lower = line.lower()

        if threading.current_thread() is threading.main_thread():
            return self._dispatch_input(prompt, prompt_lower)

        result_holder = {"value": ""}
        done = threading.Event()

        def on_main_thread():
            try:
                result_holder["value"] = self._dispatch_input(prompt, prompt_lower)
            finally:
                done.set()

        self._root.after(0, on_main_thread)
        done.wait()
        return result_holder["value"]

    def _dispatch_input(self, prompt, prompt_lower):
        if "press enter" in prompt_lower or "按回车" in prompt_lower:
            messagebox.showinfo(
                "Cursor Free VIP",
                strip_ansi(str(prompt))[:500] or "继续",
                parent=self._root,
            )
            return ""
        if "(y/n" in prompt_lower or "y/n" in prompt_lower or "yes/no" in prompt_lower:
            yes = messagebox.askyesno(
                "Cursor Free VIP",
                strip_ansi(str(prompt))[:800],
                parent=self._root,
            )
            return "y" if yes else "n"
        if "continue?" in prompt_lower or ("继续" in prompt_lower and "?" in prompt_lower):
            yes = messagebox.askyesno(
                "Cursor Free VIP",
                strip_ansi(str(prompt))[:800],
                parent=self._root,
            )
            return "y" if yes else "n"
        m = CHOICE_RANGE.search(strip_ansi(str(prompt)))
        if m or "input_choice" in prompt_lower or "请输入您的选择" in prompt:
            max_choice = int(m.group(1)) if m else 1
            return self._ask_numeric_choice(prompt, max_choice)
        return self._ask_string_on_main_thread(prompt)


def install_stdio_redirect(root, text_widget, on_append_line, gui_input=None):
    """Install stdout/stderr redirectors; on_append_line receives stripped text chunks."""

    def append(chunk):
        if gui_input and chunk.strip():
            for part in chunk.splitlines():
                if part.strip():
                    gui_input.note_log_line(part)
        root.after(0, lambda c=chunk: on_append_line(c))

    redirector = TextRedirector(append)
    sys.stdout = redirector
    sys.stderr = redirector
    return redirector
