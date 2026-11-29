"""Shared native ttk styling."""

from tkinter import ttk

BACKGROUND = "#f3f5fa"
INK = "#17233b"
MUTED = "#607087"
ACCENT = "#315cdb"


def configure_theme(root):
    style = ttk.Style(root)
    if "clam" in style.theme_names():
        style.theme_use("clam")
    root.configure(background=BACKGROUND)
    style.configure(".", background=BACKGROUND, foreground=INK, font=("Segoe UI", 10))
    style.configure("TFrame", background=BACKGROUND)
    style.configure("TLabel", background=BACKGROUND)
    style.configure("Title.TLabel", font=("Segoe UI", 24, "bold"))
    style.configure("Muted.TLabel", foreground=MUTED)
    style.configure("Section.TLabel", font=("Segoe UI", 11, "bold"))
    style.configure("TButton", padding=(10, 6))
    style.configure("Primary.TButton", background=ACCENT, foreground="white", font=("Segoe UI", 11, "bold"))
    style.map("Primary.TButton", background=[("disabled", "#b2bcd2"), ("active", "#2348b5")])
    style.configure("Treeview", background="white", fieldbackground="white", rowheight=29)
    style.configure("Treeview.Heading", font=("Segoe UI", 10, "bold"), padding=6)
    style.map("Treeview", background=[("selected", ACCENT)], foreground=[("selected", "white")])
    style.configure("TNotebook.Tab", padding=(12, 7))
    style.configure("TLabelframe", padding=10)
    style.configure("TLabelframe.Label", font=("Segoe UI", 10, "bold"))
    style.configure("TEntry", padding=4)
    style.configure("TCombobox", padding=3)
    style.configure("Horizontal.TProgressbar", background=ACCENT)
