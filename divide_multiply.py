"""
Divide & Multiply-Back Calculator — Professional Edition
=============================================================
Two explicit, ordered actions:
  1. DIVIDE   -> divides the number, lets you round the display
  2. MULTIPLY -> takes that result and multiplies it back by the
                 same divisor, so you can see whether you get the
                 original number back (a quick precision-loss check)

Run:
    python calculator_interactive.py
"""

import tkinter as tk
from tkinter import ttk, messagebox
import tkinter.font as tkfont
from datetime import datetime
from decimal import Decimal, getcontext, InvalidOperation

getcontext().prec = 50

APP_NAME = "Divide & Multiply-Back Calculator"
APP_VERSION = "2.1"

# =====================================================================
# DESIGN TOKENS — dark, professional
# =====================================================================
BG = "#12181F"             # app background
PANEL = "#1B232D"          # card background
PANEL_BORDER = "#2A3540"
INPUT_BG = "#0F151C"
TEXT = "#E8EDF2"
TEXT_MUTED = "#8B98A5"
TEXT_ON_ACCENT = "#12181F"  # label color on filled accent/blue buttons

ACCENT = "#E0A458"          # Divide action (amber)
ACCENT_HOVER = "#C88F45"
BLUE = "#5B9DFF"            # Multiply action
BLUE_HOVER = "#3F82E6"
TEAL = "#3DDC97"            # SAME / correct
CORAL = "#FF6B5B"           # DIFFERENT / precision lost / invalid input

DISABLED_BG = "#2A3540"
DISABLED_TEXT = "#8B98A5"
NEUTRAL_HOVER = "#242E3A"   # hover for ghost/neutral (Reset, Copy, Clear) buttons

# Fonts are resolved at runtime against what's actually installed on the
# machine (Segoe UI only exists on Windows) so the app looks intentional
# on every platform instead of silently falling back to a default font.
DISPLAY_CANDIDATES = ["Segoe UI Semibold", "SF Pro Display", "Helvetica Neue", "Arial"]
UI_CANDIDATES = ["Segoe UI", "SF Pro Text", "Helvetica Neue", "Arial"]
MONO_CANDIDATES = ["Cascadia Code", "Consolas", "SF Mono", "Menlo", "Courier New"]


def resolve_font(root, candidates, size, weight="normal"):
    """Return the first installed font family from `candidates`, or a
    sane system fallback. Prevents Tk's silent substitution from making
    layout metrics unpredictable across OSes."""
    available = set(tkfont.families(root))
    for name in candidates:
        if name in available:
            return (name, size, weight)
    return ("TkDefaultFont", size, weight)


class HoverButton(tk.Button):
    """A flat, colored button with hover feedback and an optional status
    bar hint. Filled (accent/blue) buttons default to white text; ghost
    buttons should pass fg=TEXT_MUTED explicitly."""

    def __init__(self, master, bg, hover_bg, fg=TEXT_ON_ACCENT, status_hint=None, status_var=None, **kwargs):
        super().__init__(
            master, bg=bg, fg=fg, activebackground=hover_bg, activeforeground=fg,
            bd=0, relief="flat", cursor="hand2", highlightthickness=0, **kwargs
        )
        self.default_bg = bg
        self.hover_bg = hover_bg
        self.status_hint = status_hint
        self.status_var = status_var
        self.bind("<Enter>", self._on_enter)
        self.bind("<Leave>", self._on_leave)

    def _on_enter(self, _event):
        if self["state"] != "disabled":
            self.config(bg=self.hover_bg)
        if self.status_hint and self.status_var is not None:
            self.status_var.set(self.status_hint)

    def _on_leave(self, _event):
        if self["state"] != "disabled":
            self.config(bg=self.default_bg)
        if self.status_var is not None:
            self.status_var.set("Ready")

    def set_enabled(self, enabled, active_bg=None, active_hover=None):
        if enabled:
            self.default_bg = active_bg or self.default_bg
            self.hover_bg = active_hover or self.hover_bg
            self.config(state="normal", bg=self.default_bg, fg=TEXT_ON_ACCENT)
        else:
            self.default_bg = DISABLED_BG
            self.hover_bg = DISABLED_BG
            self.config(state="disabled", bg=DISABLED_BG, fg=DISABLED_TEXT)


class InteractiveCalculator:
    WINDOW_SIZE = (1040, 640)

    def __init__(self, root):
        self.root = root
        root.title(APP_NAME)
        root.geometry("{}x{}".format(*self.WINDOW_SIZE))
        root.configure(bg=BG)
        root.minsize(860, 560)

        self._build_fonts()

        # state carried between the two steps
        self.number = None
        self.divisor = None
        self.full_result = None
        self.kept_display = None
        self.is_fullscreen = False
        self._pre_fullscreen_geometry = None
        self._latest_result_text = None

        self.status_var = tk.StringVar(value="Ready")

        self._build_menu()
        self._build_header()
        self._build_body()
        self._build_status_bar()

        root.bind("<Return>", self._on_enter_key)
        root.bind("<F11>", self._toggle_fullscreen)
        root.bind("<Escape>", self._exit_fullscreen)
        root.bind("<Control-plus>", lambda e: self._nudge_font_scale(1))
        root.bind("<Control-equal>", lambda e: self._nudge_font_scale(1))
        root.bind("<Control-minus>", lambda e: self._nudge_font_scale(-1))

        self.root.after(50, self._center_window)

    # ------------------------------------------------------------
    def _build_fonts(self):
        self.FONT_DISPLAY = resolve_font(self.root, DISPLAY_CANDIDATES, 19, "bold")
        self.FONT_LABEL = resolve_font(self.root, UI_CANDIDATES, 9)
        self.FONT_BODY = resolve_font(self.root, UI_CANDIDATES, 10)
        self.FONT_BUTTON = resolve_font(self.root, UI_CANDIDATES, 11, "bold")
        self.FONT_MONO = resolve_font(self.root, MONO_CANDIDATES, 12)
        self.FONT_MONO_BIG = resolve_font(self.root, MONO_CANDIDATES, 21, "bold")
        self.FONT_MONO_SMALL = resolve_font(self.root, MONO_CANDIDATES, 9)

    # ------------------------------------------------------------
    def _build_menu(self):
        menubar = tk.Menu(self.root)

        file_menu = tk.Menu(menubar, tearoff=0)
        file_menu.add_command(label="Reset", accelerator="Ctrl+R", command=self.reset)
        file_menu.add_separator()
        file_menu.add_command(label="Exit", command=self.root.destroy)
        menubar.add_cascade(label="File", menu=file_menu)

        view_menu = tk.Menu(menubar, tearoff=0)
        view_menu.add_command(label="Toggle Full Screen", accelerator="F11", command=self._toggle_fullscreen)
        view_menu.add_command(label="Exit Full Screen", accelerator="Esc", command=self._exit_fullscreen)
        view_menu.add_separator()
        view_menu.add_command(label="Increase Text Size", accelerator="Ctrl+=", command=lambda: self._nudge_font_scale(1))
        view_menu.add_command(label="Decrease Text Size", accelerator="Ctrl+-", command=lambda: self._nudge_font_scale(-1))
        menubar.add_cascade(label="View", menu=view_menu)

        help_menu = tk.Menu(menubar, tearoff=0)
        help_menu.add_command(label="Keyboard Shortcuts", command=self._show_shortcuts)
        help_menu.add_command(label="About", command=self._show_about)
        menubar.add_cascade(label="Help", menu=help_menu)

        self.root.config(menu=menubar)
        self.root.bind("<Control-r>", lambda e: self.reset())

    def _show_shortcuts(self):
        messagebox.showinfo(
            "Keyboard Shortcuts",
            "Enter        Divide (or Multiply Back once available)\n"
            "F11          Toggle full screen\n"
            "Esc          Exit full screen\n"
            "Ctrl + R     Reset\n"
            "Ctrl + =     Increase text size\n"
            "Ctrl + -     Decrease text size",
        )

    def _show_about(self):
        messagebox.showinfo(
            "About",
            f"{APP_NAME}\nVersion {APP_VERSION}\n\n"
            "Divides a number, then multiplies the result back by the same "
            "divisor using full 50-digit precision — so you can see exactly "
            "where display rounding would have cost you accuracy.",
        )

    # ------------------------------------------------------------
    def _center_window(self):
        self.root.update_idletasks()
        w, h = self.WINDOW_SIZE
        x = (self.root.winfo_screenwidth() // 2) - (w // 2)
        y = (self.root.winfo_screenheight() // 2) - (h // 2)
        self.root.geometry(f"{w}x{h}+{max(x, 0)}+{max(y, 0)}")

    def _toggle_fullscreen(self, _event=None):
        self.is_fullscreen = not self.is_fullscreen
        if self.is_fullscreen:
            self._pre_fullscreen_geometry = self.root.geometry()
        self.root.attributes("-fullscreen", self.is_fullscreen)
        self.status_var.set("Full screen (Esc to exit)" if self.is_fullscreen else "Ready")

    def _exit_fullscreen(self, _event=None):
        if self.is_fullscreen:
            self.is_fullscreen = False
            self.root.attributes("-fullscreen", False)
            if self._pre_fullscreen_geometry:
                self.root.geometry(self._pre_fullscreen_geometry)
            self.status_var.set("Ready")

    def _nudge_font_scale(self, direction):
        """Scale every font up/down by 1pt (min 8pt) — a quick zoom for
        presentations or accessibility, without breaking layout ratios."""
        def bump(font_tuple):
            family, size, *rest = font_tuple
            return (family, max(8, size + direction), *rest)

        for attr in ("FONT_DISPLAY", "FONT_LABEL", "FONT_BODY", "FONT_BUTTON",
                     "FONT_MONO", "FONT_MONO_BIG", "FONT_MONO_SMALL"):
            setattr(self, attr, bump(getattr(self, attr)))

        self._rebuild_ui()

    def _rebuild_ui(self):
        for widget in self.root.winfo_children():
            if widget.winfo_class() != "Menu":
                widget.destroy()
        self._build_header()
        self._build_body()
        self._build_status_bar()
        self.status_var.set("Ready")

    # ------------------------------------------------------------
    def _build_header(self):
        header = tk.Frame(self.root, bg=BG)
        header.pack(fill="x", padx=32, pady=(24, 14))
        tk.Label(header, text=f"◈ {APP_NAME}", font=self.FONT_DISPLAY, bg=BG, fg=TEXT).pack(anchor="w")
        tk.Label(
            header, text="Step 1: divide. Step 2: multiply the result back by the same number.",
            font=self.FONT_BODY, bg=BG, fg=TEXT_MUTED,
        ).pack(anchor="w", pady=(4, 0))
        tk.Label(
            header, text="F11 full screen  ·  Enter to run  ·  Ctrl+R reset",
            font=self.FONT_MONO_SMALL, bg=BG, fg=TEXT_MUTED,
        ).pack(anchor="w", pady=(6, 0))

    # ------------------------------------------------------------
    def _build_body(self):
        body = tk.Frame(self.root, bg=BG)
        body.pack(fill="both", expand=True, padx=32, pady=(0, 12))
        body.columnconfigure(0, weight=0)
        body.columnconfigure(1, weight=1)
        body.rowconfigure(0, weight=1)

        self._build_input_panel(body)
        self._build_results_panel(body)

    def _ghost_button(self, parent, text, command, hint, font=None):
        """Shared factory for the low-emphasis outline-style buttons
        (Reset, Copy result, Clear history) so their styling can't drift."""
        return HoverButton(
            parent, bg=PANEL, hover_bg=NEUTRAL_HOVER, fg=TEXT_MUTED, text=text,
            font=font or self.FONT_BODY, padx=14, pady=8,
            command=command, status_hint=hint, status_var=self.status_var,
        )

    def _build_input_panel(self, parent):
        left = tk.Frame(parent, bg=PANEL, highlightbackground=PANEL_BORDER, highlightthickness=1, width=300)
        left.grid(row=0, column=0, sticky="ns", padx=(0, 20))
        left.grid_propagate(False)

        tk.Label(left, text="INPUTS", font=self.FONT_LABEL, bg=PANEL, fg=ACCENT).pack(anchor="w", padx=24, pady=(20, 0))

        self.number_var = tk.StringVar(value="100")
        self.divisor_var = tk.StringVar(value="3")

        self.entry_number = self._labeled_input(left, "NUMBER", self.number_var)
        self.entry_divisor = self._labeled_input(left, "DIVIDE / MULTIPLY BY", self.divisor_var)

        tk.Label(left, text="DECIMAL PLACES TO SHOW", font=self.FONT_LABEL, fg=TEXT_MUTED, bg=PANEL, anchor="w").pack(
            anchor="w", padx=24, pady=(16, 4)
        )
        self.decimals_var = tk.StringVar(value="2")
        decimals_spin = ttk.Spinbox(
            left, from_=0, to=15, textvariable=self.decimals_var, width=8,
            font=self.FONT_MONO, justify="center",
        )
        decimals_spin.pack(anchor="w", padx=24, ipady=4)

        # live validation — bad input turns the field red instead of
        # silently failing only when the button is pressed
        self.number_var.trace_add("write", lambda *_: self._validate_field(self.entry_number, self.number_var))
        self.divisor_var.trace_add("write", lambda *_: self._validate_field(self.entry_divisor, self.divisor_var, allow_zero=False))

        for entry in (self.entry_number, self.entry_divisor):
            entry.bind("<Return>", self._on_enter_key)

        tk.Frame(left, bg=PANEL_BORDER, height=1).pack(fill="x", padx=24, pady=(18, 18))

        self.divide_btn = HoverButton(
            left, bg=ACCENT, hover_bg=ACCENT_HOVER, text="① Divide",
            font=self.FONT_BUTTON, padx=18, pady=12,
            command=self.do_divide, status_hint="Divide NUMBER by the divisor.",
            status_var=self.status_var,
        )
        self.divide_btn.pack(fill="x", padx=24)

        self.multiply_btn = HoverButton(
            left, bg=DISABLED_BG, hover_bg=DISABLED_BG, fg=DISABLED_TEXT, text="② Multiply Back",
            font=self.FONT_BUTTON, padx=18, pady=12,
            command=self.do_multiply, state="disabled",
            status_hint="Multiply the result back by the same divisor.",
            status_var=self.status_var,
        )
        self.multiply_btn.pack(fill="x", padx=24, pady=(12, 0))

        self._ghost_button(left, "Reset", self.reset, "Clear inputs and results.").pack(
            fill="x", padx=24, pady=(20, 24)
        )

    def _labeled_input(self, parent, label_text, variable):
        tk.Label(parent, text=label_text, font=self.FONT_LABEL, fg=TEXT_MUTED, bg=PANEL, anchor="w").pack(
            anchor="w", padx=24, pady=(16, 4)
        )
        entry = tk.Entry(
            parent, textvariable=variable, font=self.FONT_MONO, bg=INPUT_BG, fg=TEXT,
            insertbackground=TEXT, relief="flat", highlightthickness=1,
            highlightbackground=PANEL_BORDER, highlightcolor=ACCENT,
        )
        entry.pack(fill="x", padx=24, ipady=8)
        return entry

    def _validate_field(self, entry, variable, allow_zero=True):
        value = variable.get().strip()
        if value in ("", "-", "."):
            entry.config(highlightbackground=PANEL_BORDER, highlightcolor=ACCENT)
            return
        try:
            parsed = Decimal(value)
            invalid = (not allow_zero) and parsed == 0
        except InvalidOperation:
            invalid = True
        entry.config(
            highlightbackground=CORAL if invalid else PANEL_BORDER,
            highlightcolor=CORAL if invalid else ACCENT,
        )

    # ------------------------------------------------------------
    def _build_results_panel(self, parent):
        right = tk.Frame(parent, bg=PANEL, highlightbackground=PANEL_BORDER, highlightthickness=1)
        right.grid(row=0, column=1, sticky="nsew")
        right.rowconfigure(1, weight=3)
        right.rowconfigure(4, weight=2)
        right.columnconfigure(0, weight=1)

        top_row = tk.Frame(right, bg=PANEL)
        top_row.grid(row=0, column=0, sticky="ew", padx=24, pady=(20, 10))
        tk.Label(top_row, text="RESULTS", font=self.FONT_LABEL, bg=PANEL, fg=ACCENT).pack(side="left")
        self.copy_btn = self._ghost_button(
            top_row, "Copy result", self._copy_result,
            "Copy the latest value to the clipboard.", font=self.FONT_MONO_SMALL,
        )
        self.copy_btn.pack(side="right")
        self.copy_btn.set_enabled(False)

        self.results_frame = tk.Frame(right, bg=PANEL)
        self.results_frame.grid(row=1, column=0, sticky="nsew", padx=24)

        tk.Frame(right, bg=PANEL_BORDER, height=1).grid(row=2, column=0, sticky="ew", padx=24, pady=(14, 0))

        hist_header = tk.Frame(right, bg=PANEL)
        hist_header.grid(row=3, column=0, sticky="ew", padx=24, pady=(14, 8))
        tk.Label(hist_header, text="HISTORY", font=self.FONT_LABEL, bg=PANEL, fg=ACCENT).pack(side="left")
        self._ghost_button(
            hist_header, "Clear", self._clear_history,
            "Clear the calculation history.", font=self.FONT_MONO_SMALL,
        ).pack(side="right")

        self._build_history_table(right)

        self._empty_state()

    def _build_history_table(self, parent):
        style = ttk.Style()
        style.theme_use("clam")
        style.configure(
            "History.Treeview", background=INPUT_BG, fieldbackground=INPUT_BG,
            foreground=TEXT, rowheight=24, font=self.FONT_MONO_SMALL, borderwidth=0,
        )
        style.configure(
            "History.Treeview.Heading", background=PANEL, foreground=TEXT_MUTED,
            font=self.FONT_LABEL, relief="flat",
        )
        style.map("History.Treeview", background=[("selected", ACCENT)], foreground=[("selected", TEXT_ON_ACCENT)])

        columns = ("time", "action", "expression", "result")
        self.history_tree = ttk.Treeview(
            parent, columns=columns, show="headings", height=8, style="History.Treeview"
        )
        headings = {"time": "Time", "action": "Action", "expression": "Expression", "result": "Result"}
        widths = {"time": 80, "action": 110, "expression": 220, "result": 140}
        for col in columns:
            self.history_tree.heading(col, text=headings[col])
            self.history_tree.column(col, width=widths[col], anchor="w")
        self.history_tree.grid(row=4, column=0, sticky="nsew", padx=24, pady=(0, 20))

    def _log_history(self, action, expression, result):
        timestamp = datetime.now().strftime("%H:%M:%S")
        self.history_tree.insert("", 0, values=(timestamp, action, expression, result))

    def _clear_history(self):
        for row in self.history_tree.get_children():
            self.history_tree.delete(row)
        self.status_var.set("History cleared.")

    # ------------------------------------------------------------
    def _clear_results(self):
        for w in self.results_frame.winfo_children():
            w.destroy()

    def _empty_state(self):
        self._clear_results()
        tk.Label(
            self.results_frame, text="Press \u2460 Divide to start, or hit Enter.",
            font=self.FONT_BODY, fg=TEXT_MUTED, bg=PANEL,
        ).pack(anchor="w", pady=20)
        self.copy_btn.set_enabled(False)

    def _result_block(self, title, value_text, value_color=TEXT, note=None, note_color=None):
        block = tk.Frame(self.results_frame, bg=PANEL)
        block.pack(anchor="w", fill="x", pady=(0, 18))
        tk.Label(block, text=title, font=self.FONT_LABEL, fg=TEXT_MUTED, bg=PANEL, anchor="w").pack(anchor="w")
        tk.Label(block, text=value_text, font=self.FONT_MONO_BIG, fg=value_color, bg=PANEL, anchor="w").pack(
            anchor="w", pady=(2, 0)
        )
        if note:
            tk.Label(block, text=note, font=self.FONT_BODY, fg=note_color or TEXT_MUTED, bg=PANEL, anchor="w").pack(
                anchor="w", pady=(4, 0)
            )
        return block

    def _copy_result(self):
        if self._latest_result_text is None:
            return
        self.root.clipboard_clear()
        self.root.clipboard_append(self._latest_result_text)
        self.status_var.set(f"Copied \"{self._latest_result_text}\" to clipboard.")

    # ------------------------------------------------------------
    def _on_enter_key(self, _event=None):
        if self.multiply_btn["state"] == "normal" and self.root.focus_get() is None:
            self.do_multiply()
        else:
            self.do_divide()

    def do_divide(self):
        try:
            self.number = Decimal(self.number_var.get().strip())
            self.divisor = Decimal(self.divisor_var.get().strip())
        except InvalidOperation:
            self._show_error("Enter valid numbers (decimals like 100.5 are fine).")
            return

        if self.divisor == 0:
            self._show_error("Cannot divide by zero.")
            return

        try:
            decimals = int(self.decimals_var.get().strip() or 2)
        except ValueError:
            self._show_error("Decimal places must be a whole number, e.g. 2.")
            return
        decimals = max(0, min(decimals, 15))

        self.full_result = self.number / self.divisor
        kept = round(self.full_result, decimals)
        self.kept_display = kept.to_integral_value() if kept == kept.to_integral_value() else kept

        self._clear_results()
        self._result_block(
            f"{self.number} \u00f7 {self.divisor} =",
            str(self.kept_display),
            value_color=ACCENT,
            note=f"(shown to {decimals} decimal place{'s' if decimals != 1 else ''})",
        )

        self.multiply_btn.set_enabled(True, active_bg=BLUE, active_hover=BLUE_HOVER)
        self._latest_result_text = str(self.kept_display)
        self.copy_btn.set_enabled(True)
        self._log_history("Divide", f"{self.number} \u00f7 {self.divisor}", str(self.kept_display))
        self.status_var.set("Divided. Press ② Multiply Back to check for precision loss.")

    def do_multiply(self):
        if self.full_result is None:
            return

        # Multiply back using the FULL precision quotient, not the rounded
        # display value — this is what guarantees you get the original
        # number back, no matter how many decimals were shown above.
        raw_final = self.full_result * self.divisor
        final = round(raw_final, 10)
        final_display = final.to_integral_value() if final == final.to_integral_value() else final.normalize()

        same = final_display == self.number
        self._result_block(
            f"{self.kept_display} \u00d7 {self.divisor} =",
            str(final_display),
            value_color=(TEAL if same else CORAL),
            note=(
                f"\u2713 Same as the original number ({self.number})"
                if same else
                f"\u2717 Different from the original number ({self.number})"
            ),
            note_color=(TEAL if same else CORAL),
        )
        self._latest_result_text = str(final_display)
        self.copy_btn.set_enabled(True)
        self._log_history(
            "Multiply", f"{self.kept_display} \u00d7 {self.divisor}",
            f"{final_display} ({'match' if same else 'differs'})",
        )
        self.status_var.set("Compared against the original number.")

    # ------------------------------------------------------------
    def reset(self):
        self.number = None
        self.divisor = None
        self.full_result = None
        self.kept_display = None
        self.multiply_btn.set_enabled(False)
        self._empty_state()
        self.status_var.set("Ready")

    def _show_error(self, message):
        self._clear_results()
        tk.Label(self.results_frame, text=f"\u26a0  {message}", font=self.FONT_BODY, fg=CORAL, bg=PANEL).pack(
            anchor="w", pady=20
        )
        self.copy_btn.set_enabled(False)
        self.status_var.set(message)

    # ------------------------------------------------------------
    def _build_status_bar(self):
        bar = tk.Frame(self.root, bg=PANEL, height=28, highlightbackground=PANEL_BORDER, highlightthickness=1)
        bar.pack(fill="x", side="bottom")
        tk.Label(
            bar, textvariable=self.status_var, font=self.FONT_MONO_SMALL, bg=PANEL,
            fg=TEXT_MUTED, anchor="w", padx=16, pady=5,
        ).pack(fill="x")


if __name__ == "__main__":
    root = tk.Tk()
    app = InteractiveCalculator(root)
    root.mainloop()