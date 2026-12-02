"""
FPPL SiteCalc — Apple-Style Bidirectional Construction & Currency Calculator
with Side Unit Selectors, Convert ON/OFF Toggle, and Auto-Tagged Scrolling Tape.
Global Hotkey: Ctrl+Alt+C
"""

from __future__ import annotations

import csv
import ctypes
from ctypes import wintypes
import json
import os
import re
import socket
import sys
import threading
import tkinter as tk
from tkinter import filedialog
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional

APP_DIR = Path(__file__).resolve().parent
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))

from calc_engine import (
    CATEGORY_UNITS,
    DEFAULT_PAIR,
    UNIT_LABELS,
    CalcError,
    Qty,
    evaluate,
    extract_inline_tag,
    fetch_live_fx_rates,
    load_fx_rates,
    qty_to_unit_str,
)

LABEL_TO_UNIT: Dict[str, str] = {v: k for k, v in UNIT_LABELS.items()}

TAPE_FILE = APP_DIR / "site_calc_tape.json"
IPC_PORT = 47832

# Enable Windows High-DPI awareness & unique AppUserModelID for taskbar icon
if os.name == "nt":
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("FPPL.SiteCalc.1.0")
    except Exception:
        pass
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass

# Obsidian Precision Engineering Palette
BG_MAIN = "#0B0F17"
BG_PANEL = "#131A26"
BG_CARD = "#172030"
BG_CARD_SEL = "#1E2B3F"
BG_INPUT = "#0A0F18"
BG_INPUT_ACT = "#0E1624"
BG_BOX_A = "#0B1628"
BG_BOX_A_ACT = "#0F2038"
BG_BOX_B = "#091A18"
BG_BOX_B_ACT = "#0D2622"
BORDER = "#233044"

CAT_COLORS = {
    "LEN":  ("#0284C7", "#12243A", "#7DD3FC"),   # (active_bg, idle_bg, idle_fg)
    "AREA": ("#7C3AED", "#211838", "#C4B5FD"),
    "VOL":  ("#D97706", "#2C1E0F", "#FCD34D"),
    "CURR": ("#059669", "#0E2921", "#6EE7B7"),
    "NUM":  ("#E11D48", "#311420", "#FDA4AF"),
}
TEXT_PRI = "#F8FAFC"
TEXT_SEC = "#CBD5E1"
TEXT_MUTED = "#64748B"
ACCENT_BLUE = "#38BDF8"
ACCENT_GREEN = "#34D399"
ACCENT_AMBER = "#F59E0B"
ACCENT_RED = "#F87171"
TAG_BG = "#0C3B5E"
TAG_FG = "#7DD3FC"

if os.name == "nt":
    UI_FONT = "Segoe UI"
    UI_SEMI = "Segoe UI Semibold"
    NUM_FONT = "Segoe UI Semilight"
else:
    UI_FONT = "Helvetica Neue"
    UI_SEMI = "Helvetica Neue"
    NUM_FONT = "Helvetica Neue"


def sanitize_tag(name: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9_]", "_", name.strip())
    return re.sub(r"_+", "_", cleaned).strip("_")


class DarkButton(tk.Label):
    """Cross-platform flat dark button (bypasses macOS Aqua white NSButton bg bug)."""

    def __init__(self, parent: tk.Misc, text: str = "", command=None, activeforeground=None, **kw) -> None:
        self._cmd = command
        self._act_fg = activeforeground
        self._base_fg = kw.get("fg", TEXT_PRI)
        kw.pop("bd", None)
        kw.pop("activebackground", None)
        super().__init__(parent, text=text, bd=0, **kw)
        self.bind("<Button-1>", self._on_click)
        if activeforeground:
            self.bind("<Enter>", lambda _e: super(DarkButton, self).configure(fg=self._act_fg))
            self.bind("<Leave>", lambda _e: super(DarkButton, self).configure(fg=self._base_fg))

    def _on_click(self, _event=None) -> None:
        if self._cmd:
            self._cmd()

    def configure(self, cnf=None, **kw):
        if "fg" in kw:
            self._base_fg = kw["fg"]
        kw.pop("activebackground", None)
        kw.pop("activeforeground", None)
        return super().configure(cnf, **kw)

    config = configure


class DarkUnitMenu(tk.Label):
    """Cross-platform dark unit selector pill backed by tk.Menu."""

    def __init__(self, parent: tk.Misc, var: tk.StringVar, fg: str) -> None:
        super().__init__(
            parent,
            textvariable=var,
            font=(UI_SEMI, 12),
            bg=BG_CARD,
            fg=fg,
            highlightthickness=1,
            highlightbackground=BORDER,
            width=24,
            anchor="w",
            padx=12,
            pady=5,
            cursor="hand2",
        )
        self.menu = tk.Menu(
            self,
            tearoff=0,
            font=(UI_FONT, 12),
            bg=BG_CARD,
            fg=TEXT_PRI,
            activebackground=ACCENT_BLUE,
            activeforeground="#FFFFFF",
        )
        self.bind("<Button-1>", self._popup)

    def _popup(self, _event=None) -> None:
        try:
            self.menu.tk_popup(self.winfo_rootx(), self.winfo_rooty() + self.winfo_height())
        finally:
            self.menu.grab_release()

    def __getitem__(self, key: str):
        if key == "menu":
            return self.menu
        return super().__getitem__(key)


class DarkScrollbar(tk.Canvas):
    """Slim dark-themed vertical scrollbar replacing Windows' white native scrollbar."""

    def __init__(self, parent: tk.Misc, command=None, width: int = 8) -> None:
        super().__init__(parent, width=width, bg=BG_MAIN, highlightthickness=0, bd=0)
        self.command = command
        self._first = 0.0
        self._last = 1.0
        self._thumb = None
        self._drag_y = None
        self._hover = False
        self.bind("<Configure>", lambda _e: self._redraw())
        self.bind("<ButtonPress-1>", self._on_press)
        self.bind("<B1-Motion>", self._on_motion)
        self.bind("<ButtonRelease-1>", lambda _e: setattr(self, "_drag_y", None))
        self.bind("<Enter>", lambda _e: (setattr(self, "_hover", True), self._redraw()))
        self.bind("<Leave>", lambda _e: (setattr(self, "_hover", False), self._redraw()))

    def set(self, first: str | float, last: str | float) -> None:
        self._first = float(first)
        self._last = float(last)
        self._redraw()

    def _redraw(self) -> None:
        self.delete("all")
        h = max(1, self.winfo_height())
        w = max(1, self.winfo_width())
        y0 = int(self._first * h)
        y1 = max(y0 + 24, int(self._last * h))
        if y1 > h:
            y0 = max(0, h - 24)
            y1 = h
        color = "#475569" if self._hover else "#283548"
        self._thumb = self.create_rectangle(1, y0 + 2, w - 1, y1 - 2, fill=color, outline="")

    def _on_press(self, event: tk.Event) -> None:
        h = max(1, self.winfo_height())
        y0 = self._first * h
        y1 = self._last * h
        if y0 <= event.y <= y1:
            self._drag_y = event.y - y0
        else:
            frac = max(0.0, min(1.0, event.y / h - (self._last - self._first) / 2))
            if self.command:
                self.command("moveto", frac)

    def _on_motion(self, event: tk.Event) -> None:
        if self._drag_y is None or not self.command:
            return
        h = max(1, self.winfo_height())
        frac = max(0.0, min(1.0, (event.y - self._drag_y) / h))
        self.command("moveto", frac)


class SiteCalcApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("FPPL SiteCalc")
        self.root.geometry("640x830+80+60")
        self.root.minsize(560, 580)
        self.root.configure(bg=BG_MAIN, highlightbackground=BORDER, highlightthickness=1)
        if os.name == "nt":
            self.root.overrideredirect(True)
        self._set_app_icon()

        self._drag_x = 0
        self._drag_y = 0
        self._minimized = False
        self._is_maximized = False
        self._normal_geom = "640x830+80+60"

        self.category = "LEN"        # LEN, AREA, VOL, CURR
        self.convert_on = True       # Side toggle ON/OFF
        self.active_box = "A"        # "A" (top) or "B" (bottom)
        self.always_on_top = True
        self.root.attributes("-topmost", True)

        self.fx_rates: Dict[str, float] = load_fx_rates()
        self.tape: List[dict] = []
        self.next_tag_num = 1
        self.selected_idx: Optional[int] = None
        self._programmatic = False
        self.toast_after_id: Optional[str] = None

        self.unit_a_var = tk.StringVar(value=UNIT_LABELS[DEFAULT_PAIR["LEN"][0]])
        self.unit_b_var = tk.StringVar(value=UNIT_LABELS[DEFAULT_PAIR["LEN"][1]])
        self.expr_a_var = tk.StringVar()
        self.expr_b_var = tk.StringVar()

        self._build_ui()
        self._load_tape()
        self._bind_shortcuts()
        self._start_hotkey_listener()
        self._start_ipc_listener()
        self._refresh_fx_async(silent=True)

        self.root.protocol("WM_DELETE_WINDOW", self.hide_window)
        self._wake_event = threading.Event()
        self.root.after(50, self._apply_taskbar_style)
        self.root.after(60, self._poll_wake)
        self.entry_a.focus_set()

    # ------------------------------------------------------------------ UI --
    def _build_ui(self) -> None:
        # 1. Top Header: Category Pills + FX + Pin + Vertical Traffic-Signal Window Controls (Top-Right)
        header = tk.Frame(self.root, bg=BG_PANEL, pady=8, padx=14)
        header.pack(fill=tk.X)
        header.bind("<ButtonPress-1>", self._start_drag)
        header.bind("<B1-Motion>", self._on_drag)
        header.bind("<ButtonRelease-1>", lambda _e: self._save_tape())

        self.cat_buttons: Dict[str, DarkButton] = {}
        for cat in ("LEN", "AREA", "VOL", "CURR", "NUM"):
            btn = DarkButton(
                header,
                text=cat,
                font=(UI_SEMI, 10),
                bd=0,
                padx=10,
                pady=5,
                cursor="hand2",
                command=lambda c=cat: self.set_category(c),
            )
            btn.pack(side=tk.LEFT, padx=(0, 4))
            self.cat_buttons[cat] = btn

        # Top-Right Vertical Stack: 3 Wider Buttons (Close + Maximize/Restore + Minimize)
        win_ctrls = tk.Frame(header, bg=BG_PANEL)
        win_ctrls.pack(side=tk.RIGHT, padx=(10, 0))

        for color, hover, cmd in [
            (ACCENT_RED, "#FCA5A5", self.hide_window),
            (ACCENT_AMBER, "#FCD34D", self.toggle_maximize),
            (ACCENT_GREEN, "#6EE7B7", self.minimize_window),
        ]:
            sq = tk.Frame(win_ctrls, bg=color, width=42, height=10, cursor="hand2")
            sq.pack(side=tk.TOP, pady=1)
            sq.pack_propagate(False)
            sq.bind("<Button-1>", lambda _e, fn=cmd: fn())
            sq.bind("<Enter>", lambda _e, w=sq, hc=hover: w.configure(bg=hc))
            sq.bind("<Leave>", lambda _e, w=sq, c=color: w.configure(bg=c))

        self.pin_btn = tk.Canvas(
            header,
            width=34,
            height=30,
            bg=ACCENT_BLUE,
            highlightthickness=1,
            highlightbackground=BORDER,
            bd=0,
            cursor="hand2",
        )
        self.pin_btn.pack(side=tk.RIGHT, padx=(5, 0))
        self.pin_btn.bind("<Button-1>", lambda _e: self.toggle_pin())

        self.fx_btn = DarkButton(
            header,
            text="↻ FX",
            font=(UI_FONT, 10, "bold"),
            bg=BG_CARD,
            fg=ACCENT_AMBER,
            bd=0,
            padx=10,
            pady=5,
            cursor="hand2",
            command=lambda: self._refresh_fx_async(silent=False),
        )

        # 2. Apple-Style Dual Display Panel + Side Toggle
        self.disp_panel = tk.Frame(
            self.root,
            bg=BG_PANEL,
            padx=14,
            pady=14,
            highlightbackground=BORDER,
            highlightthickness=1,
        )
        self.disp_panel.pack(fill=tk.X, padx=12, pady=(10, 8))

        # Top Row (Full-Width Box A + Control Strip Below)
        row_a = tk.Frame(self.disp_panel, bg=BG_PANEL)
        row_a.pack(fill=tk.X)

        self.entry_a = tk.Entry(
            row_a,
            textvariable=self.expr_a_var,
            font=(NUM_FONT, 26),
            width=8,
            bg=BG_BOX_A_ACT,
            fg="#E0F2FE",
            insertbackground=ACCENT_BLUE,
            bd=0,
            highlightthickness=2,
            highlightbackground=ACCENT_BLUE,
            highlightcolor=ACCENT_BLUE,
        )
        self.entry_a.pack(fill=tk.X, expand=True, ipady=8)

        self.sub_a = tk.Frame(self.disp_panel, bg=BG_PANEL)
        self.sub_a.pack(fill=tk.X, pady=(6, 0))

        self.unit_menu_a = self._make_unit_menu(self.sub_a, self.unit_a_var, "A")
        self.unit_menu_a.pack(side=tk.LEFT)

        self.swap_btn = DarkButton(
            self.sub_a,
            text="⇅ Swap (F2)",
            font=(UI_FONT, 10),
            bg=BG_CARD,
            fg=TEXT_SEC,
            bd=0,
            padx=10,
            pady=5,
            cursor="hand2",
            command=self.swap_units,
        )
        self.swap_btn.pack(side=tk.LEFT, padx=(8, 0))

        self.clear_btn = DarkButton(
            self.sub_a,
            text="✕ Clear",
            font=(UI_FONT, 10),
            bg=BG_CARD,
            fg=ACCENT_RED,
            bd=0,
            padx=10,
            pady=5,
            cursor="hand2",
            command=self.clear_boxes,
        )
        self.clear_btn.pack(side=tk.LEFT, padx=(6, 0))

        self.cp_stack_a = self._make_cp_stack(self.sub_a, "A")
        self.cp_stack_a.pack(side=tk.RIGHT)

        # Middle Bar: Full-Width Right-Justified Message / Live Preview
        self.mid_bar = tk.Frame(self.disp_panel, bg=BG_PANEL)
        self.mid_bar.pack(fill=tk.X, pady=8)

        self.live_info_lbl = tk.Label(
            self.mid_bar,
            text="Type in either box (Tab to switch)",
            font=(UI_FONT, 11),
            bg=BG_PANEL,
            fg=TEXT_MUTED,
            anchor="e",
        )
        self.live_info_lbl.pack(side=tk.RIGHT, fill=tk.X, expand=True)

        # Bottom Row (Full-Width Box B + Control Strip Below)
        self.row_b = tk.Frame(self.disp_panel, bg=BG_PANEL)
        self.row_b.pack(fill=tk.X)

        self.entry_b = tk.Entry(
            self.row_b,
            textvariable=self.expr_b_var,
            font=(NUM_FONT, 26),
            width=8,
            bg=BG_BOX_B,
            fg="#A7F3D0",
            insertbackground=ACCENT_GREEN,
            bd=0,
            highlightthickness=2,
            highlightbackground="#1E4D42",
            highlightcolor=ACCENT_GREEN,
        )
        self.entry_b.pack(fill=tk.X, expand=True, ipady=8)

        self.sub_b = tk.Frame(self.disp_panel, bg=BG_PANEL)
        self.sub_b.pack(fill=tk.X, pady=(6, 0))

        self.unit_menu_b = self._make_unit_menu(self.sub_b, self.unit_b_var, "B")
        self.unit_menu_b.pack(side=tk.LEFT)

        self.cp_stack_b = self._make_cp_stack(self.sub_b, "B")
        self.cp_stack_b.pack(side=tk.RIGHT)

        # Wire traces & focus tracking
        self.expr_a_var.trace_add("write", lambda *_: self._on_edit("A"))
        self.expr_b_var.trace_add("write", lambda *_: self._on_edit("B"))
        self.entry_a.bind("<FocusIn>", lambda e: self._set_active_box("A"))
        self.entry_b.bind("<FocusIn>", lambda e: self._set_active_box("B"))

        # 3. Tape Toolbar
        tape_bar = tk.Frame(self.root, bg=BG_MAIN, padx=14)
        tape_bar.pack(fill=tk.X, pady=(4, 6))

        tk.Label(
            tape_bar,
            text="SCROLLING TAPE  (Double-click tag to rename)",
            font=(UI_FONT, 10, "bold"),
            bg=BG_MAIN,
            fg=TEXT_MUTED,
        ).pack(side=tk.LEFT)

        DarkButton(
            tape_bar,
            text="Clear All",
            font=(UI_FONT, 10, "bold"),
            bg=BG_MAIN,
            fg=TEXT_MUTED,
            activeforeground=ACCENT_RED,
            bd=0,
            cursor="hand2",
            command=self.clear_tape,
        ).pack(side=tk.RIGHT)

        DarkButton(
            tape_bar,
            text="Export",
            font=(UI_FONT, 10, "bold"),
            bg=BG_MAIN,
            fg=ACCENT_BLUE,
            activeforeground=TEXT_PRI,
            bd=0,
            padx=10,
            cursor="hand2",
            command=self.export_tape,
        ).pack(side=tk.RIGHT, padx=(0, 6))

        # 4. Scrollable Tape Canvas
        tape_wrap = tk.Frame(self.root, bg=BG_MAIN, padx=10, pady=6)
        tape_wrap.pack(fill=tk.BOTH, expand=True)

        self.canvas = tk.Canvas(tape_wrap, bg=BG_MAIN, highlightthickness=0, bd=0)
        self.scrollbar = DarkScrollbar(tape_wrap, command=self.canvas.yview, width=8)
        self.tape_inner = tk.Frame(self.canvas, bg=BG_MAIN)

        self.tape_inner.bind("<Configure>", self._on_tape_configure)
        self.canvas_win = self.canvas.create_window((0, 0), window=self.tape_inner, anchor="nw")
        self.canvas.configure(yscrollcommand=self.scrollbar.set)

        self.canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        self.canvas.bind("<Configure>", self._on_canvas_configure)
        self.canvas.bind_all("<MouseWheel>", self._on_mousewheel)

        # Bottom-right corner resize grip (Windows borderless window only)
        if os.name == "nt":
            grip = tk.Label(
                self.root,
                text="◢",
                font=(UI_FONT, 10),
                bg=BG_MAIN,
                fg=TEXT_MUTED,
                cursor="size_nw_se",
                padx=2,
                pady=0,
            )
            grip.place(relx=1.0, rely=1.0, anchor="se")
            grip.bind("<ButtonPress-1>", self._start_resize)
            grip.bind("<B1-Motion>", self._on_resize)
            grip.bind("<ButtonRelease-1>", lambda _e: self._save_tape())

        self._populate_unit_menus()
        self._refresh_header_styles()

    def _make_unit_menu(self, parent: tk.Frame, var: tk.StringVar, which: str) -> DarkUnitMenu:
        return DarkUnitMenu(parent, var, ACCENT_BLUE if which == "A" else ACCENT_GREEN)

    def _unit_code(self, which: str) -> str:
        lbl = self.unit_a_var.get() if which == "A" else self.unit_b_var.get()
        return LABEL_TO_UNIT.get(lbl, lbl)

    def _make_cp_stack(self, parent: tk.Frame, which: str) -> tk.Frame:
        """Horizontal ^c / ^v keycap pair in the control strip below each number box."""
        stack = tk.Frame(parent, bg=BG_PANEL)
        buttons = [
            ("^c", "#0C4A6E", "#0284C7", "#BAE6FD", lambda w=which: self.copy_box(w)),
            ("^v", "#3B1F6E", "#6D28D9", "#DDD6FE", lambda w=which: self.paste_box(w)),
        ]
        for label, bg_c, hov_c, fg_c, cmd in buttons:
            btn_frame = tk.Frame(
                stack,
                bg=bg_c,
                width=58,
                height=30,
                cursor="hand2",
                highlightbackground=BORDER,
                highlightthickness=1,
            )
            btn_frame.pack(side=tk.LEFT, padx=(6, 0))
            btn_frame.pack_propagate(False)
            lbl = tk.Label(
                btn_frame,
                text=label,
                font=(UI_FONT, 10, "bold"),
                bg=bg_c,
                fg=fg_c,
                cursor="hand2",
            )
            lbl.place(relx=0.5, rely=0.5, anchor="center")
            for widget in (btn_frame, lbl):
                widget.bind("<Button-1>", lambda _e, fn=cmd: fn())
                widget.bind("<Enter>", lambda _e, f=btn_frame, l=lbl, hc=hov_c: (f.configure(bg=hc), l.configure(bg=hc, fg="#FFFFFF")))
                widget.bind("<Leave>", lambda _e, f=btn_frame, l=lbl, c=bg_c, fc=fg_c: (f.configure(bg=c), l.configure(bg=c, fg=fc)))
        return stack

    def _populate_unit_menus(self) -> None:
        if self.category == "NUM":
            return
        units = CATEGORY_UNITS[self.category]
        for menu, var, which in [
            (self.unit_menu_a, self.unit_a_var, "A"),
            (self.unit_menu_b, self.unit_b_var, "B"),
        ]:
            m = menu["menu"]
            m.delete(0, "end")
            for u in units:
                full_lbl = UNIT_LABELS.get(u, u)
                m.add_command(
                    label=full_lbl,
                    command=lambda val=full_lbl, v=var, w=which: (v.set(val), self._on_unit_change(w)),
                )

    def _on_tape_configure(self, _event=None) -> None:
        self.canvas.configure(scrollregion=self.canvas.bbox("all"))
        self._update_scrollbar()

    def _on_canvas_configure(self, event: tk.Event) -> None:
        self.canvas.itemconfig(self.canvas_win, width=event.width)
        self._update_scrollbar()

    def _update_scrollbar(self) -> None:
        need = self.tape_inner.winfo_reqheight() > max(1, self.canvas.winfo_height())
        if need:
            if not self.scrollbar.winfo_ismapped():
                self.scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        else:
            if self.scrollbar.winfo_ismapped():
                self.scrollbar.pack_forget()

    def _on_mousewheel(self, event: tk.Event) -> None:
        if self.scrollbar.winfo_ismapped():
            self.canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")

    # -------------------------------------------------------- Mode & Toggle --
    def set_category(self, cat: str) -> None:
        self.category = cat
        if cat == "NUM":
            self._set_convert_mode(False)
        else:
            u_a, u_b = DEFAULT_PAIR[cat]
            self.unit_a_var.set(UNIT_LABELS.get(u_a, u_a))
            self.unit_b_var.set(UNIT_LABELS.get(u_b, u_b))
            self._populate_unit_menus()
            self._set_convert_mode(True)
        self._refresh_header_styles()
        self._recompute_from_active()
        self._focus_active_box()

    def cycle_category(self) -> None:
        order = ["LEN", "AREA", "VOL", "CURR", "NUM"]
        nxt = order[(order.index(self.category) + 1) % len(order)]
        self.set_category(nxt)

    def toggle_convert(self) -> None:
        if self.category == "NUM":
            self.set_category("LEN")
        else:
            self.set_category("NUM")

    def _set_convert_mode(self, enabled: bool) -> None:
        if enabled == self.convert_on:
            return
        self.convert_on = enabled
        if enabled:
            self.unit_menu_a.pack(side=tk.LEFT, before=self.clear_btn)
            self.mid_bar.pack(fill=tk.X, pady=8)
            self.row_b.pack(fill=tk.X)
            self.sub_b.pack(fill=tk.X, pady=(6, 0))
        else:
            self.unit_menu_a.pack_forget()
            self.mid_bar.pack(fill=tk.X, pady=8)
            self.row_b.pack_forget()
            self.sub_b.pack_forget()
            self.active_box = "A"
            self.entry_a.focus_set()

    def swap_units(self) -> None:
        if not self.convert_on:
            return
        ua, ub = self.unit_a_var.get(), self.unit_b_var.get()
        self.unit_a_var.set(ub)
        self.unit_b_var.set(ua)
        self._recompute_from_active()
        self._focus_active_box()

    def clear_boxes(self) -> None:
        self._set_var_safe(self.expr_a_var, "")
        self._set_var_safe(self.expr_b_var, "")
        self.live_info_lbl.configure(text="Cleared", fg=TEXT_MUTED)
        self._focus_active_box()

    def toggle_pin(self) -> None:
        self.always_on_top = not self.always_on_top
        self.root.attributes("-topmost", self.always_on_top)
        self._refresh_header_styles()
        self._focus_active_box()

    def _draw_pin_icon(self) -> None:
        c = self.pin_btn
        c.delete("all")
        bg = "#0F172A" if self.always_on_top else BG_CARD
        fg = ACCENT_AMBER if self.always_on_top else TEXT_MUTED
        bdr = "#7DD3FC" if self.always_on_top else BORDER
        c.configure(bg=bg, highlightbackground=bdr)
        # Crisp geometric pushpin (head + collar + needle)
        c.create_rectangle(12, 6, 22, 10, fill=fg, outline="")
        c.create_rectangle(14, 10, 20, 15, fill=fg, outline="")
        c.create_polygon(10, 15, 24, 15, 22, 18, 12, 18, fill=fg, outline="")
        c.create_line(17, 18, 17, 25, fill=fg, width=2)

    def _refresh_header_styles(self) -> None:
        for cat, btn in self.cat_buttons.items():
            act_bg, idle_bg, idle_fg = CAT_COLORS[cat]
            if cat == self.category:
                btn.configure(bg=act_bg, fg="#FFFFFF")
            else:
                btn.configure(bg=idle_bg, fg=idle_fg)

        if self.convert_on:
            self.swap_btn.pack(side=tk.LEFT, padx=(8, 0), before=self.clear_btn)
        else:
            self.swap_btn.pack_forget()

        self._draw_pin_icon()

        if self.category == "CURR":
            if not self.fx_btn.winfo_ismapped():
                self.fx_btn.pack(side=tk.RIGHT, padx=(5, 0))
        else:
            if self.fx_btn.winfo_ismapped():
                self.fx_btn.pack_forget()

    # ----------------------------------------------------- Live Evaluation --
    def _set_active_box(self, which: str) -> None:
        self.active_box = which
        if which == "A":
            self.entry_a.configure(bg=BG_BOX_A_ACT, highlightbackground=ACCENT_BLUE)
            self.entry_b.configure(bg=BG_BOX_B, highlightbackground="#1E4D42")
        else:
            self.entry_b.configure(bg=BG_BOX_B_ACT, highlightbackground=ACCENT_GREEN)
            self.entry_a.configure(bg=BG_BOX_A, highlightbackground="#1E3A5F")

    def _focus_active_box(self) -> None:
        (self.entry_a if self.active_box == "A" else self.entry_b).focus_set()

    def _on_unit_change(self, changed_box: str) -> None:
        # Recompute the opposite box from whichever box currently has focus
        self._recompute_from_active()
        self._focus_active_box()

    def _on_edit(self, which: str) -> None:
        if self._programmatic or which != self.active_box:
            return
        self._recompute_from_active()

    def _tag_map(self) -> Dict[str, Qty]:
        return {item["tag"].lower(): Qty(item["val_si"], item["dim"]) for item in self.tape}

    def _recompute_from_active(self) -> None:
        src_var = self.expr_a_var if self.active_box == "A" else self.expr_b_var
        dst_var = self.expr_b_var if self.active_box == "A" else self.expr_a_var
        src_unit = self._unit_code("A") if self.active_box == "A" else self._unit_code("B")
        dst_unit = self._unit_code("B") if self.active_box == "A" else self._unit_code("A")

        raw_expr = src_var.get().strip()
        if not raw_expr:
            if self.convert_on:
                self._set_var_safe(dst_var, "")
            self.live_info_lbl.configure(text="Type in either box (Tab to switch)", fg=TEXT_MUTED)
            return

        expr, inline_tag = extract_inline_tag(raw_expr)
        tag_prefix = f"[@{inline_tag}]  " if inline_tag else ""

        try:
            qty = evaluate(
                expr,
                active_unit=src_unit,
                convert_on=self.convert_on,
                tags=self._tag_map(),
                fx_rates=self.fx_rates,
            )
            if self.convert_on:
                plain_dst, unit_dst = qty_to_unit_str(qty, dst_unit, self.fx_rates)
                _, unit_src = qty_to_unit_str(qty, src_unit, self.fx_rates)
                self._set_var_safe(dst_var, plain_dst)
                self.live_info_lbl.configure(text=f"{tag_prefix}{unit_src}  ⇄  {unit_dst}", fg=TEXT_SEC)
            else:
                plain_raw, _ = qty_to_unit_str(qty, "RAW", self.fx_rates)
                self.live_info_lbl.configure(text=f"{tag_prefix}= {plain_raw}", fg=ACCENT_GREEN)
        except CalcError as exc:
            self.live_info_lbl.configure(text=str(exc), fg=ACCENT_AMBER)

    def _set_var_safe(self, var: tk.StringVar, value: str) -> None:
        self._programmatic = True
        try:
            var.set(value)
        finally:
            self._programmatic = False

    # --------------------------------------------------------- Commit Tape --
    def commit_entry(self) -> None:
        src_var = self.expr_a_var if self.active_box == "A" else self.expr_b_var
        src_unit = self._unit_code("A") if self.active_box == "A" else self._unit_code("B")
        dst_unit = self._unit_code("B") if self.active_box == "A" else self._unit_code("A")

        raw_expr = src_var.get().strip()
        if not raw_expr:
            if self.selected_idx is not None and 0 <= self.selected_idx < len(self.tape):
                self.recall_tag(self.selected_idx)
            return

        expr, inline_tag = extract_inline_tag(raw_expr)

        try:
            qty = evaluate(
                expr,
                active_unit=src_unit,
                convert_on=self.convert_on,
                tags=self._tag_map(),
                fx_rates=self.fx_rates,
            )
        except CalcError as exc:
            self.show_toast(f"Error: {exc}", color=ACCENT_RED)
            return

        if self.convert_on:
            _, pri_str = qty_to_unit_str(qty, src_unit, self.fx_rates)
            _, sec_str = qty_to_unit_str(qty, dst_unit, self.fx_rates)
            # Keep the converted side as primary copy target, and show both clearly
            display_line = f"{pri_str}  ⇄  {sec_str}"
            copy_with_unit = sec_str
            copy_raw = qty_to_unit_str(qty, dst_unit, self.fx_rates)[0].replace(",", "")
        else:
            raw_s, _ = qty_to_unit_str(qty, "RAW", self.fx_rates)
            display_line = raw_s
            copy_with_unit = raw_s
            copy_raw = raw_s.replace(",", "")
            self._set_var_safe(src_var, raw_s)

        tag = self._resolve_runtime_tag(inline_tag) if inline_tag else self._allocate_auto_tag()
        entry_data = {
            "tag": tag,
            "expr": f"{expr} ({src_unit})" if self.convert_on else expr,
            "val_si": qty.val,
            "dim": qty.dim,
            "display": display_line,
            "copy_unit": copy_with_unit,
            "copy_raw": copy_raw,
            "ts": datetime.now().strftime("%d-%b %H:%M"),
        }
        self.tape.append(entry_data)
        self.selected_idx = len(self.tape) - 1
        self._save_tape()
        self._render_tape()

        if self.convert_on:
            self._set_var_safe(self.expr_a_var, "")
            self._set_var_safe(self.expr_b_var, "")
            self.live_info_lbl.configure(text=f"Logged @{tag}: {display_line}", fg=ACCENT_GREEN)
        self._focus_active_box()
        self.root.after(40, lambda: self.canvas.yview_moveto(1.0))

    def _resolve_runtime_tag(self, custom: str) -> str:
        base = sanitize_tag(custom) or self._allocate_auto_tag()
        existing = {item["tag"].lower() for item in self.tape}
        if base.lower() not in existing:
            return base
        n = 2
        while f"{base}_{n}".lower() in existing:
            n += 1
        return f"{base}_{n}"

    def _allocate_auto_tag(self) -> str:
        existing = {item["tag"].lower() for item in self.tape}
        while f"t{self.next_tag_num}" in existing:
            self.next_tag_num += 1
        tag = f"T{self.next_tag_num}"
        self.next_tag_num += 1
        return tag

    # -------------------------------------------------------- Tape Rendering --
    def _render_tape(self) -> None:
        for w in self.tape_inner.winfo_children():
            w.destroy()

        for idx, item in enumerate(self.tape):
            is_sel = idx == self.selected_idx
            bg = BG_CARD_SEL if is_sel else BG_CARD
            card = tk.Frame(
                self.tape_inner,
                bg=bg,
                padx=10,
                pady=5,
                highlightbackground=ACCENT_BLUE if is_sel else BORDER,
                highlightthickness=1,
            )
            card.pack(fill=tk.X, pady=(0, 4))
            card.bind("<Button-1>", lambda e, i=idx: self._select_row(i))

            top = tk.Frame(card, bg=bg)
            top.pack(fill=tk.X)

            tag_lbl = tk.Label(
                top,
                text=f"@{item['tag']}",
                font=(UI_SEMI, 9),
                bg=TAG_BG,
                fg=TAG_FG,
                padx=6,
                pady=1,
                cursor="hand2",
            )
            tag_lbl.pack(side=tk.LEFT)
            tag_lbl.bind("<Double-Button-1>", lambda e, i=idx, lbl=tag_lbl, parent=top: self._start_rename_tag(i, lbl, parent))

            expr_lbl = tk.Label(
                top,
                text=f"  {item['expr']}",
                font=(UI_FONT, 9),
                bg=bg,
                fg=TEXT_SEC,
                anchor="w",
            )
            expr_lbl.pack(side=tk.LEFT, fill=tk.X, expand=True)
            expr_lbl.bind("<Button-1>", lambda e, i=idx: self._select_row(i))

            DarkButton(
                top,
                text="×",
                font=(UI_FONT, 10),
                bg=bg,
                fg=TEXT_MUTED,
                activeforeground=ACCENT_RED,
                bd=0,
                padx=4,
                pady=0,
                cursor="hand2",
                command=lambda i=idx: self.delete_row(i),
            ).pack(side=tk.RIGHT)

            DarkButton(
                top,
                text="#",
                font=(UI_SEMI, 8),
                bg=BG_PANEL,
                fg=TEXT_SEC,
                bd=0,
                padx=6,
                pady=1,
                cursor="hand2",
                command=lambda i=idx: self.copy_row(i, with_unit=False),
            ).pack(side=tk.RIGHT, padx=(0, 3))

            DarkButton(
                top,
                text="Copy",
                font=(UI_SEMI, 8),
                bg=BG_PANEL,
                fg=ACCENT_GREEN,
                bd=0,
                padx=7,
                pady=1,
                cursor="hand2",
                command=lambda i=idx: self.copy_row(i, with_unit=True),
            ).pack(side=tk.RIGHT, padx=(0, 3))

            DarkButton(
                top,
                text="Use",
                font=(UI_SEMI, 8),
                bg=BG_PANEL,
                fg=ACCENT_BLUE,
                bd=0,
                padx=7,
                pady=1,
                cursor="hand2",
                command=lambda i=idx: self.recall_tag(i),
            ).pack(side=tk.RIGHT, padx=(0, 3))

            bot = tk.Frame(card, bg=bg)
            bot.pack(fill=tk.X, pady=(2, 0))
            bot.bind("<Button-1>", lambda e, i=idx: self._select_row(i))

            res_text = item.get("display") or f"{item.get('primary', '')}  |  {item.get('secondary', '')}"
            res_lbl = tk.Label(
                bot,
                text=res_text,
                font=(NUM_FONT, 12),
                bg=bg,
                fg=TEXT_PRI,
                anchor="w",
            )
            res_lbl.pack(side=tk.LEFT, fill=tk.X, expand=True)
            res_lbl.bind("<Button-1>", lambda e, i=idx: self._select_row(i))

            if item.get("ts"):
                ts_lbl = tk.Label(
                    bot,
                    text=item["ts"],
                    font=(UI_FONT, 8),
                    bg=bg,
                    fg=TEXT_MUTED,
                    anchor="e",
                )
                ts_lbl.pack(side=tk.RIGHT, padx=(8, 0))
                ts_lbl.bind("<Button-1>", lambda e, i=idx: self._select_row(i))

    def _select_row(self, idx: int) -> None:
        self.selected_idx = idx
        self._render_tape()

    def _start_rename_tag(self, idx: int, lbl: tk.Label, parent: tk.Frame) -> None:
        old_tag = self.tape[idx]["tag"]
        edit_var = tk.StringVar(value=old_tag)
        edit_box = tk.Entry(
            parent,
            textvariable=edit_var,
            font=(UI_FONT, 11, "bold"),
            bg=BG_INPUT,
            fg=TAG_FG,
            insertbackground=ACCENT_BLUE,
            width=14,
            bd=1,
            relief=tk.SOLID,
        )
        edit_box.pack(side=tk.LEFT, before=lbl)
        lbl.pack_forget()
        edit_box.selection_range(0, tk.END)
        edit_box.focus_force()

        committed = {"done": False}

        def save_rename(_event=None) -> None:
            if committed["done"]:
                return
            committed["done"] = True
            new_tag = sanitize_tag(edit_var.get())
            if not new_tag:
                self._render_tape()
                self._focus_active_box()
                return
            existing = {item["tag"].lower() for i, item in enumerate(self.tape) if i != idx}
            if new_tag.lower() in existing:
                self.show_toast(f"Tag '@{new_tag}' already exists", color=ACCENT_RED)
                self._render_tape()
                self._focus_active_box()
                return
            self.tape[idx]["tag"] = new_tag
            self._save_tape()
            self._render_tape()
            self.show_toast(f"Renamed @{old_tag} -> @{new_tag}", color=ACCENT_BLUE)
            self._focus_active_box()

        def cancel_rename(_event=None) -> None:
            if committed["done"]:
                return
            committed["done"] = True
            self._render_tape()
            self._focus_active_box()

        edit_box.bind("<Return>", save_rename)
        edit_box.bind("<KP_Enter>", save_rename)
        edit_box.bind("<Escape>", cancel_rename)
        edit_box.bind("<FocusOut>", save_rename)

    def copy_row(self, idx: int, with_unit: bool = True) -> None:
        item = self.tape[idx]
        text = item.get("copy_unit") if with_unit else item.get("copy_raw")
        if not text:
            text = item.get("primary", "")
        self.root.clipboard_clear()
        self.root.clipboard_append(text)
        self.root.update()
        self.show_toast(f"Copied: {text}", color=ACCENT_GREEN)
        self._focus_active_box()

    def copy_box(self, which: str) -> None:
        entry = self.entry_a if which == "A" else self.entry_b
        unit = self._unit_code(which)
        val = entry.get().strip()
        if not val:
            return
        text = val if (not self.convert_on or unit == "ft-in") else f"{val} {unit}"
        self.root.clipboard_clear()
        self.root.clipboard_append(text)
        self.root.update()
        self.show_toast(f"Copied: {text}", color=ACCENT_GREEN)
        entry.focus_set()

    def paste_box(self, which: str) -> None:
        try:
            clip = self.root.clipboard_get().strip()
        except tk.TclError:
            return
        if not clip:
            return
        self._set_active_box(which)
        entry = self.entry_a if which == "A" else self.entry_b
        entry.focus_set()
        pos = entry.index(tk.INSERT)
        entry.insert(pos, clip)
        self.show_toast(f"Pasted: {clip}", color=ACCENT_BLUE)

    def copy_active_result(self) -> None:
        other_entry = self.entry_b if self.active_box == "A" else self.entry_a
        other_unit = self._unit_code("B") if self.active_box == "A" else self._unit_code("A")
        val = other_entry.get().strip()
        if not val:
            return
        text = val if other_unit == "ft-in" else f"{val} {other_unit}"
        self.root.clipboard_clear()
        self.root.clipboard_append(text)
        self.root.update()
        self.show_toast(f"Copied: {text}", color=ACCENT_GREEN)
        self._focus_active_box()

    def recall_tag(self, idx: int) -> None:
        tag = self.tape[idx]["tag"]
        entry = self.entry_a if self.active_box == "A" else self.entry_b
        pos = entry.index(tk.INSERT)
        entry.insert(pos, f"@{tag}")
        entry.focus_set()

    def delete_row(self, idx: int) -> None:
        del self.tape[idx]
        if self.selected_idx is not None:
            if not self.tape:
                self.selected_idx = None
            elif self.selected_idx >= len(self.tape):
                self.selected_idx = len(self.tape) - 1
        self._save_tape()
        self._render_tape()
        self._focus_active_box()

    def clear_tape(self) -> None:
        self.tape.clear()
        self.selected_idx = None
        self.next_tag_num = 1
        self._save_tape()
        self._render_tape()
        self.show_toast("Tape cleared", color=TEXT_SEC)
        self._focus_active_box()

    def export_tape(self) -> None:
        if not self.tape:
            self.show_toast("Tape is empty", color=ACCENT_AMBER)
            return
        default_name = f"SiteCalc_Tape_{datetime.now().strftime('%Y%m%d_%H%M')}.csv"
        desktop_dir = Path.home() / "Desktop"
        init_dir = str(desktop_dir if desktop_dir.exists() else APP_DIR)
        path = filedialog.asksaveasfilename(
            parent=self.root,
            title="Export SiteCalc Tape",
            initialdir=init_dir,
            initialfile=default_name,
            defaultextension=".csv",
            filetypes=[("CSV files", "*.csv"), ("All files", "*.*")],
        )
        if not path:
            self._focus_active_box()
            return
        try:
            with open(path, "w", newline="", encoding="utf-8-sig") as f:
                writer = csv.writer(f)
                writer.writerow(["Tag", "Date_Time", "Expression", "Result_Summary", "Copy_With_Unit", "Raw_Value"])
                for item in self.tape:
                    writer.writerow([
                        f"@{item.get('tag', '')}",
                        item.get("ts", ""),
                        item.get("expr", ""),
                        item.get("display", ""),
                        item.get("copy_unit", ""),
                        item.get("copy_raw", ""),
                    ])
            self.show_toast(f"Exported: {Path(path).name}", color=ACCENT_GREEN)
        except OSError as exc:
            self.show_toast(f"Export failed: {exc}", color=ACCENT_RED)
        self._focus_active_box()

    def show_toast(self, msg: str, color: str = ACCENT_GREEN) -> None:
        if self.toast_after_id:
            self.root.after_cancel(self.toast_after_id)
        self.live_info_lbl.configure(text=msg, fg=color)
        self.toast_after_id = self.root.after(2200, self._recompute_from_active)

    # ----------------------------------------------------------- FX & Save --
    def _refresh_fx_async(self, silent: bool = False) -> None:
        def worker() -> None:
            new_rates = fetch_live_fx_rates()
            if new_rates:
                self.fx_rates = new_rates
                if not silent:
                    self.root.after(0, lambda: (self._recompute_from_active(), self.show_toast("Live FX rates updated", ACCENT_GREEN)))
            elif not silent:
                self.root.after(0, lambda: self.show_toast("Offline: using cached FX rates", ACCENT_AMBER))

        threading.Thread(target=worker, daemon=True).start()

    def _save_tape(self) -> None:
        try:
            geom = self._normal_geom if self._is_maximized else self.root.geometry()
            payload = {
                "next_tag_num": self.next_tag_num,
                "geometry": geom,
                "tape": self.tape,
            }
            TAPE_FILE.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        except OSError:
            pass

    def _load_tape(self) -> None:
        if not TAPE_FILE.exists():
            return
        try:
            data = json.loads(TAPE_FILE.read_text(encoding="utf-8"))
            saved_geom = data.get("geometry")
            if isinstance(saved_geom, str) and re.fullmatch(r"\d+x\d+[+-]\d+[+-]\d+", saved_geom):
                self._normal_geom = saved_geom
                self.root.geometry(saved_geom)
            self.tape = data.get("tape", [])
            today_pfx = datetime.now().strftime("%d-%b")
            for item in self.tape:
                ts = item.get("ts", "")
                if ts and len(ts) == 5 and ":" in ts:
                    item["ts"] = f"{today_pfx} {ts}"
            self.next_tag_num = data.get("next_tag_num", len(self.tape) + 1)
            if self.tape:
                self.selected_idx = len(self.tape) - 1
            self._render_tape()
            self.root.after(60, lambda: self.canvas.yview_moveto(1.0))
        except (OSError, json.JSONDecodeError):
            pass

    # ----------------------------------------------------------- Shortcuts --
    def _bind_shortcuts(self) -> None:
        for entry in (self.entry_a, self.entry_b):
            entry.bind("<Return>", lambda e: self.commit_entry())
            entry.bind("<KP_Enter>", lambda e: self.commit_entry())
            entry.bind("<Tab>", self._on_tab)
        self.root.bind("<F1>", lambda e: self.cycle_category())
        self.root.bind("<F2>", lambda e: self.swap_units())
        self.root.bind("<F3>", lambda e: self.toggle_convert())
        self.root.bind("<F4>", lambda e: self.toggle_pin())
        self.root.bind("<Escape>", self._on_escape)
        self.root.bind("<Up>", lambda e: self._move_selection(-1))
        self.root.bind("<Down>", lambda e: self._move_selection(1))
        self.root.bind("<Insert>", lambda e: self._recall_selected())
        self.root.bind("<Control-r>", lambda e: self._recall_selected())
        self.root.bind("<Control-c>", self._on_ctrl_c)

    def _on_tab(self, _event=None) -> str:
        if not self.convert_on:
            return "break"
        target = self.entry_b if self.active_box == "A" else self.entry_a
        target.focus_set()
        target.icursor(tk.END)
        return "break"

    def _on_escape(self, _event=None) -> None:
        if self.expr_a_var.get() or self.expr_b_var.get():
            self._set_var_safe(self.expr_a_var, "")
            self._set_var_safe(self.expr_b_var, "")
            self.live_info_lbl.configure(text="Cleared", fg=TEXT_MUTED)
        else:
            self.hide_window()

    def _move_selection(self, delta: int) -> None:
        if not self.tape:
            return
        if self.selected_idx is None:
            self.selected_idx = len(self.tape) - 1
        else:
            self.selected_idx = max(0, min(len(self.tape) - 1, self.selected_idx + delta))
        self._render_tape()
        frac = self.selected_idx / max(1, len(self.tape) - 1)
        self.canvas.yview_moveto(max(0.0, min(1.0, frac - 0.15)))

    def _recall_selected(self) -> None:
        if self.selected_idx is not None and 0 <= self.selected_idx < len(self.tape):
            self.recall_tag(self.selected_idx)

    def _on_ctrl_c(self, _event=None) -> Optional[str]:
        active_entry = self.entry_a if self.active_box == "A" else self.entry_b
        try:
            if active_entry.selection_present():
                return None
        except tk.TclError:
            pass
        if self.selected_idx is not None and 0 <= self.selected_idx < len(self.tape):
            self.copy_row(self.selected_idx, with_unit=True)
            return "break"
        return None

    # ---------------------------------------------- Window Summon & Hotkey --
    def _set_app_icon(self) -> None:
        ico_path = APP_DIR / "site_calc.ico"
        png_path = APP_DIR / "site_calc.png"
        try:
            if ico_path.exists():
                self.root.iconbitmap(str(ico_path))
            if png_path.exists():
                self._icon_img = tk.PhotoImage(file=str(png_path))
                self.root.iconphoto(True, self._icon_img)
        except Exception:
            pass

    def _apply_taskbar_style(self) -> None:
        """Ensure borderless window appears in Windows taskbar with site_calc.ico."""
        if os.name != "nt":
            return
        try:
            user32 = ctypes.windll.user32
            GWL_EXSTYLE = -20
            WS_EX_APPWINDOW = 0x00040000
            WS_EX_TOOLWINDOW = 0x00000080
            WM_SETICON = 0x0080
            IMAGE_ICON = 1
            LR_LOADFROMFILE = 0x0010

            hwnd = user32.GetParent(self.root.winfo_id()) or self.root.winfo_id()
            ico_path = str(APP_DIR / "site_calc.ico")
            if os.path.exists(ico_path):
                h_big = user32.LoadImageW(None, ico_path, IMAGE_ICON, 48, 48, LR_LOADFROMFILE)
                h_small = user32.LoadImageW(None, ico_path, IMAGE_ICON, 16, 16, LR_LOADFROMFILE)
                if h_big:
                    user32.SendMessageW(hwnd, WM_SETICON, 1, h_big)
                if h_small:
                    user32.SendMessageW(hwnd, WM_SETICON, 0, h_small)

            style = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
            new_style = (style & ~WS_EX_TOOLWINDOW) | WS_EX_APPWINDOW
            if new_style != style:
                user32.SetWindowLongW(hwnd, GWL_EXSTYLE, new_style)
                self.root.withdraw()
                self.root.after(10, self.root.deiconify)
        except Exception:
            pass

    def _start_drag(self, event: tk.Event) -> None:
        self._drag_x = event.x_root - self.root.winfo_x()
        self._drag_y = event.y_root - self.root.winfo_y()

    def _on_drag(self, event: tk.Event) -> None:
        if self._is_maximized:
            return
        x = event.x_root - self._drag_x
        y = event.y_root - self._drag_y
        self.root.geometry(f"+{x}+{y}")

    def _start_resize(self, event: tk.Event) -> None:
        self._res_x = event.x_root
        self._res_y = event.y_root
        self._res_w = self.root.winfo_width()
        self._res_h = self.root.winfo_height()

    def _on_resize(self, event: tk.Event) -> None:
        self._is_maximized = False
        new_w = max(480, self._res_w + (event.x_root - self._res_x))
        new_h = max(560, self._res_h + (event.y_root - self._res_y))
        self.root.geometry(f"{new_w}x{new_h}")

    def toggle_maximize(self) -> None:
        if self._is_maximized:
            self.root.geometry(self._normal_geom)
            self._is_maximized = False
        else:
            self._normal_geom = self.root.geometry()
            sw = self.root.winfo_screenwidth()
            sh = self.root.winfo_screenheight() - 48
            self.root.geometry(f"{sw}x{sh}+0+0")
            self._is_maximized = True
        self._focus_active_box()

    def minimize_window(self) -> None:
        self._minimized = True
        if os.name == "nt":
            self.root.overrideredirect(False)
        self.root.iconify()
        self.root.bind("<Map>", self._on_restore_from_min)

    def _on_restore_from_min(self, _event=None) -> None:
        if self._minimized and self.root.state() == "normal":
            self._minimized = False
            self.root.unbind("<Map>")
            if os.name == "nt":
                self.root.overrideredirect(True)
                self.root.after(20, self._apply_taskbar_style)
            self.root.attributes("-topmost", self.always_on_top)
            self._focus_active_box()

    def _poll_wake(self) -> None:
        if self._wake_event.is_set():
            self._wake_event.clear()
            self.summon_window()
        self.root.after(60, self._poll_wake)

    def hide_window(self) -> None:
        self._save_tape()
        self.root.withdraw()

    def summon_window(self) -> None:
        if self._minimized:
            self._minimized = False
            self.root.unbind("<Map>")
        self.root.deiconify()
        self.root.state("normal")
        if os.name == "nt":
            self.root.overrideredirect(True)
            self.root.after(20, self._apply_taskbar_style)
        self.root.attributes("-topmost", True)
        self.root.lift()
        if os.name == "nt":
            try:
                user32 = ctypes.windll.user32
                kernel32 = ctypes.windll.kernel32
                hwnd = user32.GetParent(self.root.winfo_id()) or self.root.winfo_id()
                fg_hwnd = user32.GetForegroundWindow()
                fg_tid = user32.GetWindowThreadProcessId(fg_hwnd, None)
                cur_tid = kernel32.GetCurrentThreadId()
                if fg_tid and fg_tid != cur_tid:
                    user32.AttachThreadInput(fg_tid, cur_tid, True)
                    user32.SetForegroundWindow(hwnd)
                    user32.AttachThreadInput(fg_tid, cur_tid, False)
                else:
                    user32.SetForegroundWindow(hwnd)
            except Exception:
                pass
        self.root.focus_force()
        self._focus_active_box()
        if not self.always_on_top:
            self.root.after(120, lambda: self.root.attributes("-topmost", False))

    def _start_hotkey_listener(self) -> None:
        try:
            from pynput import keyboard

            def on_activate() -> None:
                self._wake_event.set()

            self._hotkey_listener = keyboard.GlobalHotKeys({"<ctrl>+<alt>+c": on_activate})
            self._hotkey_listener.daemon = True
            self._hotkey_listener.start()
            return
        except Exception:
            pass

        if os.name != "nt":
            return

        def worker() -> None:
            user32 = ctypes.windll.user32
            MOD_ALT = 0x0001
            MOD_CONTROL = 0x0002
            MOD_NOREPEAT = 0x4000
            VK_C = 0x43
            HOTKEY_ID = 1
            WM_HOTKEY = 0x0312
            msg = wintypes.MSG()
            user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, 0)
            if not user32.RegisterHotKey(None, HOTKEY_ID, MOD_CONTROL | MOD_ALT | MOD_NOREPEAT, VK_C):
                return
            try:
                while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) != 0:
                    if msg.message == WM_HOTKEY and msg.wParam == HOTKEY_ID:
                        self._wake_event.set()
                    user32.TranslateMessage(ctypes.byref(msg))
                    user32.DispatchMessageW(ctypes.byref(msg))
            finally:
                user32.UnregisterHotKey(None, HOTKEY_ID)

        threading.Thread(target=worker, daemon=True).start()

    def _start_ipc_listener(self) -> None:
        def worker() -> None:
            srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                srv.bind(("127.0.0.1", IPC_PORT))
                srv.listen(2)
                while True:
                    conn, _ = srv.accept()
                    conn.close()
                    self._wake_event.set()
            except OSError:
                pass

        threading.Thread(target=worker, daemon=True).start()


def wake_existing_instance() -> bool:
    try:
        with socket.create_connection(("127.0.0.1", IPC_PORT), timeout=0.3):
            return True
    except OSError:
        return False


def main() -> None:
    if wake_existing_instance():
        return
    root = tk.Tk()
    SiteCalcApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
