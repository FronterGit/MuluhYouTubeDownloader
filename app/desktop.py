import ctypes
from ctypes import wintypes
from dataclasses import asdict
from http.client import HTTPException
import json
import os
from pathlib import Path
from queue import Empty, SimpleQueue
import re
import shutil
import subprocess
import sys
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
import webbrowser

from tkinterdnd2 import COPY, DND_TEXT, REFUSE_DROP, TkinterDnD

from downloader import APP_NAME, DESTINATION, H264_MP4, RUNTIME, VIDEO, Downloader, youtube_url
from palettes import PALETTES
from preferences import Options, load_options, write_setting
from rounded_button import rounded_background
from updater import APP_VERSION, REPOSITORY, download_installer, find_update, installed_copy


FONT = "Segoe UI"
DISPLAY_FONT = "Open Sans"
FOLDER_SETTING = RUNTIME / "save-folder.txt"
OPTIONS_SETTING = RUNTIME / "options.json"
FORMATS = {"MP4 video": "mp4", "MP4 (H.264 + AAC)": H264_MP4, "MKV video": "mkv", "MP3 audio": "mp3",
           "M4A audio": "m4a", "WAV audio": "wav"}
RESOLUTIONS = {"Best available": "best", **{
    f"Prefer {name}": value for name, value in (
        ("4K (2160p)", "2160"), ("1440p", "1440"), ("1080p", "1080"),
        ("720p", "720"), ("480p", "480"), ("360p", "360"),
    )
}}
BITRATES = {"Best available": "best", "320 kbps": "320", "192 kbps": "192", "128 kbps": "128"}
ACTIVE = {"setup", "working", "processing", "canceling"}
PHASES = {"idle": "IDLE", "setup": "SETTING UP", "working": "DOWNLOADING",
          "processing": "PROCESSING", "canceling": "CANCELING", "canceled": "CANCELED",
          "done": "SAVED", "error": "FAILED"}


class ReelDrop:
    def __init__(self, root):
        self.root = root
        self.scale = root.winfo_fpixels("1i") / 96
        self.downloader = Downloader()
        self.closing = False
        self.poll_after = None
        self.startup_after = None
        self.available_update = None
        self.update_busy = False
        self.installing_update = False
        self.pending_auto_update = False
        self.silent_update = False
        self.is_installed = installed_copy()
        self.update_stop = threading.Event()
        self.update_messages = SimpleQueue()
        self.current_state = None
        self.download_image_size = (0, 0)
        self.download_resize = None
        self.quality_options = RESOLUTIONS
        self.link = tk.StringVar()
        self.folder = tk.StringVar(value=str(self.load_folder()))
        self.format = tk.StringVar(value="MP4 video")
        self.quality = tk.StringVar(value="Best available")
        self.error = tk.StringVar()
        options = load_options(OPTIONS_SETTING)
        self.palette_name = tk.StringVar(value=options.palette)
        self.auto_update = tk.BooleanVar(value=options.auto_update)
        self.open_download = tk.BooleanVar(value=options.open_download)
        self.palette = PALETTES[options.palette]
        self.theme_widgets = []
        root.title(f"{APP_NAME} — YouTube downloader")
        self.paint(root, bg="paper")
        root.iconbitmap(str(Path(__file__).with_name("icon.ico")))
        root.protocol("WM_DELETE_WINDOW", self.close)
        self.build()
        self.size_window()
        self.link.trace_add("write", lambda *_: self.error.set(""))
        root.bind("<Return>", self.submit_from_link)
        root.bind("<Map>", self.schedule_repaint, add="+")
        self.entry.focus_set()
        self.tick()
        if self.auto_update.get():
            self.startup_after = root.after(350, self.startup_update_check)

    def px(self, value):
        return round(value * self.scale)

    def size_window(self):
        work_area = wintypes.RECT()
        if not ctypes.windll.user32.SystemParametersInfoW(0x0030, 0, ctypes.byref(work_area), 0):
            work_area.right = self.root.winfo_screenwidth()
            work_area.bottom = self.root.winfo_screenheight() - self.px(32)
        work_width = work_area.right - work_area.left
        work_height = work_area.bottom - work_area.top
        width_limit = work_width - self.px(16)
        height_limit = work_height - self.px(40)
        self.root.update_idletasks()
        content_height = self.root.winfo_reqheight()
        self.root.minsize(min(self.px(538), width_limit), min(content_height, height_limit))
        width = min(self.px(650), width_limit)
        height = min(content_height + self.px(18), height_limit)
        x = work_area.left + (work_width - width) // 2
        y = work_area.top + (height_limit - height) // 2
        self.root.geometry(f"{width}x{height}+{x}+{y}")

    def configure_download_button(self, style):
        self.download_images = {name: tk.PhotoImage(master=self.root) for name in (
            "normal", "active", "pressed", "disabled", "focus", "focus_active", "focus_pressed",
        )}
        images = self.download_images
        style.element_create("Download.rounded", "image", images["normal"],
                             ("disabled", images["disabled"]),
                             ("focus", "pressed", images["focus_pressed"]),
                             ("pressed", images["pressed"]),
                             ("focus", "active", images["focus_active"]),
                             ("active", images["active"]),
                             ("focus", images["focus"]),
                             width=0, height=0, padding=0, sticky="")
        style.layout("Primary.TButton", [("Download.rounded", {
            "sticky": "nsew",
            "children": [("Button.padding", {"sticky": "nsew", "children": [
                ("Button.label", {"sticky": "nsew"}),
            ]})],
        })])
        style.configure("Primary.TButton", padding=(self.px(14), self.px(9)),
                        font=(DISPLAY_FONT, 11, "bold"))

    def schedule_download_resize(self, _):
        if self.download_resize is None:
            self.download_resize = self.root.after_idle(self.resize_download_background)

    def resize_download_background(self):
        self.download_resize = None
        size = (self.download.winfo_width(), self.download.winfo_height())
        if min(size) <= 1 or size == self.download_image_size:
            return
        self.download_image_size = size
        radius, ring = self.px(11), self.px(2)
        palette = self.palette
        colors = {
            "normal": (palette.soft, palette.soft, 0),
            "active": (palette.hover, palette.hover, 0),
            "pressed": (palette.pressed, palette.pressed, 0),
            "disabled": (palette.panel, palette.edge, self.px(1)),
            "focus": (palette.soft, palette.soft_text, ring),
            "focus_active": (palette.hover, palette.hover_text, ring),
            "focus_pressed": (palette.pressed, palette.hover_text, ring),
        }
        for state, image in self.download_images.items():
            image.configure(data=rounded_background(*size, radius, *colors[state], palette.panel))

    def schedule_repaint(self, event):
        if event.widget is self.root:
            self.root.after_idle(self.repaint_window)

    def repaint_window(self):
        if self.root.state() in {"normal", "zoomed"}:
            window = wintypes.HWND(int(self.root.wm_frame(), 16))
            invalidate_children = 0x0001 | 0x0080
            ctypes.windll.user32.RedrawWindow(window, None, None, invalidate_children)

    def apply_palette(self):
        palette = self.palette
        style = self.style
        style.configure(".", font=(FONT, 10), foreground=palette.text, background=palette.paper,
                        focuscolor=palette.focus)
        style.configure("TEntry", padding=8, fieldbackground=palette.panel, bordercolor=palette.edge,
                        lightcolor=palette.panel, darkcolor=palette.panel, insertcolor=palette.text,
                        selectbackground=palette.band, selectforeground=palette.band_text)
        style.map("TEntry", bordercolor=[("focus", palette.focus)],
                  fieldbackground=[("readonly", palette.panel)],
                  selectbackground=[("!focus", palette.band)], selectforeground=[("!focus", palette.band_text)])
        style.configure("TCombobox", padding=7, fieldbackground=palette.panel, bordercolor=palette.edge,
                        background=palette.panel, selectbackground=palette.panel, selectforeground=palette.text,
                        lightcolor=palette.panel, darkcolor=palette.panel, arrowcolor=palette.text)
        style.map("TCombobox", foreground=[("disabled", palette.muted), ("readonly", palette.text)],
                  background=[("active", palette.panel), ("pressed", palette.panel)],
                  fieldbackground=[("readonly", palette.panel)], bordercolor=[("focus", palette.focus)],
                  selectbackground=[("readonly", palette.panel)], selectforeground=[("readonly", palette.text)])
        style.configure("TButton", padding=(12, 8), background=palette.secondary,
                        foreground=palette.secondary_text, bordercolor=palette.edge,
                        lightcolor=palette.edge, darkcolor=palette.edge, font=(DISPLAY_FONT, 10, "bold"))
        style.map("TButton", background=[("disabled", palette.panel), ("pressed", palette.secondary_hover),
                                         ("active", palette.secondary_hover)],
                  foreground=[("disabled", palette.muted), ("pressed", palette.secondary_hover_text),
                              ("active", palette.secondary_hover_text)],
                  bordercolor=[("focus", palette.focus)])
        style.configure("Primary.TButton", foreground=palette.soft_text)
        style.map("Primary.TButton", foreground=[("disabled", palette.muted),
                                                 ("pressed", palette.hover_text), ("active", palette.hover_text)])
        style.configure("TNotebook", background=palette.paper, borderwidth=0,
                        lightcolor=palette.paper, darkcolor=palette.paper)
        style.configure("TNotebook.Tab", padding=(18, 8), font=(DISPLAY_FONT, 10, "bold"),
                        background=palette.panel, foreground=palette.text,
                        bordercolor=palette.edge, lightcolor=palette.edge, darkcolor=palette.edge)
        style.map("TNotebook.Tab", padding=[("selected", (18, 8))],
                  lightcolor=[("selected", palette.edge)],
                  background=[("selected", palette.band), ("active", palette.secondary_hover)],
                  foreground=[("selected", palette.detail), ("active", palette.secondary_hover_text)])
        for control in ("TRadiobutton", "TCheckbutton"):
            style.configure(control, background=palette.panel, foreground=palette.text,
                            indicatorsize=self.px(13), indicatormargin=(1, 2, 6, 2),
                            indicatorbackground=palette.panel, indicatorforeground=palette.band_text,
                            upperbordercolor=palette.edge, lowerbordercolor=palette.edge)
            style.map(control, background=[("active", palette.panel)],
                      indicatorbackground=[("selected", palette.band), ("!selected", palette.panel)])
        self.root.option_add("*TCombobox*Listbox.font", (FONT, 10))
        self.root.option_add("*TCombobox*Listbox.background", palette.panel)
        self.root.option_add("*TCombobox*Listbox.foreground", palette.text)
        self.root.option_add("*TCombobox*Listbox.selectBackground", palette.band)
        self.root.option_add("*TCombobox*Listbox.selectForeground", palette.band_text)
        for widget, roles in self.theme_widgets:
            widget.configure(**{option: getattr(palette, role) for option, role in roles.items()})
        # Tk keeps previously opened dropdown listboxes alive.
        for menu in (self.format_menu, self.quality_menu):
            listbox = f"{menu}.popdown.f.l"
            if self.root.tk.call("winfo", "exists", listbox):
                self.root.tk.call(listbox, "configure", "-background", palette.panel, "-foreground", palette.text,
                                  "-selectbackground", palette.band, "-selectforeground", palette.band_text)
        self.download_image_size = (0, 0)
        self.resize_download_background()
        self.draw_track()
        self.draw_film((self.current_state or {}).get("phase", "idle"))

    def paint(self, widget, **roles):
        self.theme_widgets.append((widget, roles))
        widget.configure(**{option: getattr(self.palette, role) for option, role in roles.items()})
        return widget

    def frame(self, parent, role, **options):
        return self.paint(tk.Frame(parent, **options), bg=role)

    def card(self, parent):
        return self.paint(tk.Frame(parent, padx=16, pady=10, highlightthickness=1),
                          bg="panel", highlightbackground="edge", highlightcolor="edge")

    def build(self):
        self.style = ttk.Style(self.root)
        self.style.theme_use("clam")
        self.configure_download_button(self.style)
        header = self.frame(self.root, "band", padx=24, pady=10)
        header.pack(fill="x")
        self.label(header, "↓", "soft", "soft_text", (DISPLAY_FONT, 19, "bold"), width=2).pack(side="left")
        self.label(header, APP_NAME, "band", "band_text", (DISPLAY_FONT, 13, "bold")).pack(side="left", padx=10)
        self.label(header, f"v{APP_VERSION}", "band", "detail", (FONT, 9)).pack(side="right")
        self.tabs = ttk.Notebook(self.root)
        self.tabs.pack(fill="both", expand=True, padx=20, pady=(10, 0))
        self.tabs.enable_traversal()
        self.download_page = self.frame(self.tabs, "paper", padx=6, pady=10)
        self.options_page = self.frame(self.tabs, "paper", padx=6, pady=10)
        self.tabs.add(self.download_page, text="Download", underline=0)
        self.tabs.add(self.options_page, text="Options", underline=0)
        self.build_download(self.download_page)
        self.build_options(self.options_page)
        self.apply_palette()

    def build_download(self, body):
        self.label(body, "YouTube downloader", "paper", "text", (DISPLAY_FONT, 26, "bold")).pack(anchor="w")
        self.label(body, "Save a video or just its audio.", "paper", "muted", (FONT, 11)).pack(anchor="w", pady=(1, 13))

        form = self.card(body)
        form.pack(fill="x")
        self.label(form, "Video link", "panel", "text", (DISPLAY_FONT, 10, "bold")).pack(anchor="w")
        link_row = self.frame(form, "panel")
        link_row.pack(fill="x", pady=(5, 0))
        self.entry = ttk.Entry(link_row, textvariable=self.link, font=(FONT, 11))
        self.entry.pack(side="left", fill="x", expand=True)
        self.paste = ttk.Button(link_row, text="Paste", command=self.paste_link)
        self.paste.pack(side="right", padx=(8, 0))
        hint = self.label(form, "Paste or drag a YouTube link here", "panel", "muted", (FONT, 9))
        hint.pack(anchor="w", pady=(3, 5))
        for target in (self.entry, hint):
            target.drop_target_register("DND_URL", DND_TEXT)
            target.dnd_bind("<<Drop>>", self.drop_link)

        options = self.frame(form, "panel")
        options.pack(fill="x")
        options.columnconfigure((0, 1), weight=1, uniform="options")
        self.label(options, "Format", "panel", "text", (DISPLAY_FONT, 10, "bold")).grid(row=0, column=0, sticky="w")
        self.label(options, "Quality", "panel", "text", (DISPLAY_FONT, 10, "bold")).grid(row=0, column=1, sticky="w", padx=(9, 0))
        self.format_menu = ttk.Combobox(options, textvariable=self.format, state="readonly",
                                        values=list(FORMATS), width=12)
        self.format_menu.grid(row=1, column=0, sticky="ew", padx=(0, 5), pady=(4, 0))
        self.format_menu.bind("<<ComboboxSelected>>", self.update_quality)
        self.quality_menu = ttk.Combobox(options, textvariable=self.quality, state="readonly",
                                         values=list(self.quality_options), width=12)
        self.quality_menu.grid(row=1, column=1, sticky="ew", padx=(9, 0), pady=(4, 0))
        for menu in (self.format_menu, self.quality_menu):
            menu.bind("<<ComboboxSelected>>", lambda event: event.widget.selection_clear(), add="+")
        self.label(form, "Save to", "panel", "text", (DISPLAY_FONT, 10, "bold")).pack(anchor="w", pady=(8, 0))
        folder_row = self.frame(form, "panel")
        folder_row.pack(fill="x", pady=(4, 0))
        self.folder_entry = ttk.Entry(folder_row, textvariable=self.folder, state="readonly")
        self.folder_entry.pack(side="left", fill="x", expand=True)
        self.browse = ttk.Button(folder_row, text="Browse…", command=self.choose_folder)
        self.browse.pack(side="right", padx=(8, 0))
        self.download = ttk.Button(form, style="Primary.TButton", text="↓  Download file", command=self.start)
        self.download.pack(fill="x", pady=(11, 0))
        self.download.bind("<Configure>", self.schedule_download_resize)
        self.label(form, "", "panel", "error", (FONT, 9), textvariable=self.error).pack(anchor="w", pady=(2, 0))

        status = self.frame(body, "band", padx=14, pady=11)
        self.film = self.paint(tk.Canvas(status, width=self.px(82), height=self.px(62),
                                        highlightthickness=0, takefocus=False), bg="band")
        self.film.pack(side="left", anchor="n", padx=(0, 12))
        status_content = self.frame(status, "band")
        status_content.pack(side="left", fill="both", expand=True)
        status_header = self.frame(status_content, "band")
        status_header.pack(fill="x")
        self.message = self.label(status_header, "Ready for a link", "band", "band_text", (DISPLAY_FONT, 11, "bold"))
        self.message.pack(side="left")
        self.phase = self.label(status_header, "IDLE", "band", "detail", ("Consolas", 9))
        self.phase.pack(side="right")
        self.detail = self.label(status_content, "", "band", "detail", (FONT, 9),
                                 anchor="w", justify="left", wraplength=430)
        self.detail.pack(fill="x", pady=(1, 0))
        status_content.bind("<Configure>", lambda event: self.detail.configure(wraplength=event.width))
        self.track = self.paint(tk.Canvas(status_content, height=4, highlightthickness=0, takefocus=False),
                                bg="muted")
        self.track.pack(fill="x", pady=(6, 0))
        self.track.bind("<Configure>", lambda _: self.draw_track())

        footer = self.frame(body, "paper")
        footer.pack(side="bottom", fill="x", pady=(9, 0))
        self.update_button = ttk.Button(footer, text="Check for updates", command=self.update_clicked)
        self.update_button.pack(side="left")
        ttk.Button(footer, text="Open folder ↗", command=self.open_folder).pack(side="right")
        self.cancel = ttk.Button(footer, text="Cancel download", command=self.request_cancel)
        self.details = ttk.Button(footer, text="View details", command=self.error_details)
        status.pack(fill="both", expand=True, pady=(12, 0))

    def label(self, parent, text, bg, fg, font, **options):
        return self.paint(tk.Label(parent, text=text, font=font, **options), bg=bg, fg=fg)

    def build_options(self, body):
        self.label(body, "Options", "paper", "text", (DISPLAY_FONT, 26, "bold")).pack(anchor="w", pady=(0, 12))
        colors = self.card(body)
        colors.pack(fill="x")
        self.label(colors, "Color palette", "panel", "text", (DISPLAY_FONT, 11, "bold")).pack(anchor="w", pady=(0, 5))
        for name, palette in PALETTES.items():
            row = self.frame(colors, "panel")
            row.pack(fill="x", pady=2)
            ttk.Radiobutton(row, text=name, value=name, variable=self.palette_name,
                            command=self.change_palette).pack(side="left")
            swatches = self.paint(tk.Canvas(row, width=self.px(126), height=self.px(19), highlightthickness=0,
                                            takefocus=False), bg="panel")
            swatches.pack(side="right")
            for index, color in enumerate(palette.swatches):
                x = self.px(index * 25)
                swatches.create_rectangle(x, 1, x + self.px(21), self.px(18), fill=color, outline="#78717C")

        behavior = self.card(body)
        behavior.pack(fill="x", pady=(12, 0))
        self.label(behavior, "Behavior", "panel", "text", (DISPLAY_FONT, 11, "bold")).pack(anchor="w", pady=(0, 5))
        self.auto_update_control = ttk.Checkbutton(
            behavior, text="Automatically check for and install updates when starting up the app",
            variable=self.auto_update, command=self.save_options,
        )
        self.auto_update_control.pack(anchor="w", pady=3)
        if not self.is_installed:
            self.label(behavior, "Portable copies open Setup to install an update.", "panel", "muted",
                       (FONT, 9)).pack(anchor="w", padx=(20, 0))
        ttk.Checkbutton(behavior, text="Automatically open file after downloading",
                        variable=self.open_download, command=self.save_options).pack(anchor="w", pady=3)
        ttk.Button(body, text="GitHub ↗", command=self.open_github).pack(anchor="w", pady=(12, 0))

    def change_palette(self):
        self.palette = PALETTES[self.palette_name.get()]
        self.apply_palette()
        self.save_options()

    def save_options(self):
        options = Options(self.palette_name.get(), self.auto_update.get(), self.open_download.get())
        try:
            write_setting(OPTIONS_SETTING, json.dumps(asdict(options)))
        except OSError as error:
            messagebox.showwarning("Couldn’t save options", f"These options apply until you close the app.\n\n{error}",
                                   parent=self.root)

    @staticmethod
    def open_github():
        webbrowser.open(f"https://github.com/{REPOSITORY}")

    def update_quality(self, _=None):
        format_name = FORMATS[self.format.get()]
        if format_name in VIDEO:
            self.quality_options = RESOLUTIONS
        elif format_name == "mp3":
            self.quality_options = BITRATES
        elif format_name == "wav":
            self.quality_options = {"Source quality": "best"}
        else:
            self.quality_options = {"Best available": "best"}
        self.quality_menu.configure(values=list(self.quality_options))
        if self.quality.get() not in self.quality_options:
            self.quality.set(next(iter(self.quality_options)))

    def paste_link(self):
        try:
            text = self.root.clipboard_get()
        except tk.TclError:
            self.error.set("Copy a YouTube link first.")
            return
        self.link.set(text.strip())
        self.entry.focus_set()

    def drop_link(self, event):
        if self.installing_update or self.downloader.snapshot()["phase"] in ACTIVE:
            return REFUSE_DROP
        for candidate in re.findall(r"https?://[^\s{}<>\x00]+", event.data):
            if youtube_url(candidate):
                self.link.set(candidate)
                self.entry.focus_set()
                return COPY
        self.error.set("Drop a YouTube video, Shorts, or youtu.be link.")
        return REFUSE_DROP

    def submit_from_link(self, event):
        if event.widget is self.entry:
            self.start()

    def start(self):
        if self.installing_update:
            return
        url = youtube_url(self.link.get())
        if not url:
            self.error.set("Paste a YouTube video, Shorts, or youtu.be link.")
            self.entry.focus_set()
            return
        if self.downloader.start(
            url, FORMATS[self.format.get()], self.quality_options[self.quality.get()], Path(self.folder.get())
        ):
            self.error.set("")
            self.render(self.downloader.snapshot())

    @staticmethod
    def load_folder():
        try:
            folder = Path(FOLDER_SETTING.read_text(encoding="utf-8").strip())
            if folder.is_absolute():
                return folder
        except (OSError, UnicodeError):
            pass
        return DESTINATION

    def choose_folder(self):
        current = Path(self.folder.get())
        initial = next((path for path in (current, current.parent, Path.home()) if path.is_dir()), Path.home())
        selected = filedialog.askdirectory(title="Choose where to save downloads", initialdir=str(initial),
                                           mustexist=True, parent=self.root)
        if not selected:
            return
        self.folder.set(str(Path(selected)))
        self.folder_entry.xview_moveto(1)
        self.error.set("")
        try:
            write_setting(FOLDER_SETTING, self.folder.get())
        except OSError:
            self.error.set("This folder will be used for this session.")

    def open_folder(self):
        folder = Path(self.folder.get())
        try:
            folder.mkdir(parents=True, exist_ok=True)
            os.startfile(folder)
        except OSError as error:
            messagebox.showerror("Couldn’t open the folder", str(error), parent=self.root)

    def error_details(self):
        messagebox.showerror("Download failed", self.current_state.get("message", ""), parent=self.root)

    def update_clicked(self):
        if self.update_busy or self.downloader.snapshot()["phase"] in ACTIVE:
            return
        if self.available_update is None:
            self.check_updates(manual=True)
            return
        update = self.available_update
        if messagebox.askyesno("Install update",
                                f"Download version {update.version} and open Setup? "
                                "The app will close when Setup opens.",
                                parent=self.root):
            self.install_update(update)

    def start_update_task(self, action, callback):
        def run():
            try:
                result = action()
            except (OSError, ValueError, RuntimeError, HTTPException) as error:
                self.update_messages.put((callback, None, error))
            else:
                self.update_messages.put((callback, result, None))

        threading.Thread(target=run, daemon=True).start()

    def check_updates(self, manual=False):
        if self.update_busy:
            return
        self.update_busy = True
        self.update_button.configure(text="Checking for updates…", state="disabled")
        self.start_update_task(find_update, lambda value, error: self.finish_update_check(value, error, manual))

    def startup_update_check(self):
        self.startup_after = None
        if self.auto_update.get():
            self.check_updates()

    def finish_update_check(self, update, error, manual):
        self.update_busy = False
        self.available_update = update
        self.pending_auto_update = update is not None and not manual and self.auto_update.get()
        self.refresh_update_button()
        if self.closing or not manual:
            return
        if error is not None:
            messagebox.showerror("Couldn’t check for updates", str(error), parent=self.root)
        elif update is None:
            messagebox.showinfo("Updates", f"Version {APP_VERSION} is up to date.", parent=self.root)

    def refresh_update_button(self):
        caption = f"Install update v{self.available_update.version}" if self.available_update else "Check for updates"
        busy = self.downloader.snapshot()["phase"] in ACTIVE
        self.update_button.configure(text=caption, state="disabled" if busy else "normal")

    def install_update(self, update, automatic=False):
        self.pending_auto_update = False
        self.silent_update = automatic and self.is_installed
        self.update_busy = True
        self.installing_update = True
        self.update_stop.clear()
        self.update_button.configure(text="Downloading update…")
        self.render(self.downloader.snapshot())
        last_percent = -1

        def report(percent):
            nonlocal last_percent
            if percent != last_percent:
                last_percent = percent
                self.update_messages.put((self.show_update_progress, percent, None))

        self.start_update_task(
            lambda: download_installer(update, RUNTIME / "updates", report, self.update_stop),
            self.finish_update_install,
        )

    def show_update_progress(self, percent, _):
        if not self.closing:
            self.update_button.configure(text=f"Downloading update… {percent}%")

    def finish_update_install(self, installer, error):
        self.installing_update = False
        self.update_busy = False
        if self.closing:
            if installer is not None:
                shutil.rmtree(installer.parent, ignore_errors=True)
            return
        self.refresh_update_button()
        self.render(self.downloader.snapshot())
        if error is not None:
            messagebox.showerror("Couldn’t download the update", str(error), parent=self.root)
            return
        command = [str(installer)]
        if self.silent_update:
            command += ["/SILENT", "/NORESTART", "/NOCLOSEAPPLICATIONS", "/AUTOUPDATE=1",
                        f"/WAITFORPID={os.getpid()}", f"/WAITFORPARENT={os.getppid()}"]
        try:
            subprocess.Popen(command, cwd=installer.parent)
        except OSError as launch_error:
            messagebox.showerror("Couldn’t open Setup", str(launch_error), parent=self.root)
            return
        self.destroy_window()
        return True

    def request_cancel(self):
        self.downloader.cancel()
        self.render(self.downloader.snapshot())

    def close(self):
        if self.installing_update:
            self.closing = True
            self.update_stop.set()
            self.update_button.configure(text="Canceling update…")
        elif self.downloader.snapshot()["phase"] in ACTIVE:
            self.closing = True
            self.request_cancel()
        else:
            self.destroy_window()

    def destroy_window(self):
        for callback in (self.poll_after, self.startup_after, self.download_resize):
            if callback is not None:
                self.root.after_cancel(callback)
        self.root.destroy()

    def tick(self):
        self.poll_after = None
        while True:
            try:
                callback, value, error = self.update_messages.get_nowait()
            except Empty:
                break
            if callback(value, error):
                return
        state = self.downloader.snapshot()
        if self.closing and not self.installing_update and state["phase"] not in ACTIVE:
            self.destroy_window()
            return
        if state != self.current_state:
            self.render(state)
            if state["phase"] == "done" and self.open_download.get() and state.get("filepath"):
                try:
                    os.startfile(state["filepath"])
                except OSError as error:
                    messagebox.showerror("Couldn’t open the downloaded file", str(error), parent=self.root)
        if self.pending_auto_update and not self.closing and state["phase"] not in ACTIVE:
            self.pending_auto_update = False
            if self.auto_update.get():
                self.install_update(self.available_update, automatic=True)
        self.poll_after = self.root.after(150, self.tick)

    def render(self, state):
        self.current_state = state
        phase = state["phase"]
        busy = phase in ACTIVE
        locked = busy or self.installing_update
        for control in (self.entry, self.paste, self.browse, self.download):
            control.configure(state="disabled" if locked else "normal")
        for control in (self.format_menu, self.quality_menu):
            control.configure(state="disabled" if locked else "readonly")
        self.update_button.configure(state="disabled" if self.update_busy or busy else "normal")
        self.auto_update_control.configure(state="disabled" if self.installing_update else "normal")
        self.phase.configure(text=PHASES[phase])
        self.message.configure(text="Download failed" if phase == "error" else state.get("message", "Ready for a link"))
        detail = state.get("filename") or state.get("title", "")
        if phase == "error":
            detail = (state.get("message") or "View details").splitlines()[0][:130]
        if phase in {"setup", "working"} and state.get("percent") is not None:
            metrics = [f'{state["percent"]:.0f}%']
            metrics.extend(value.strip() for value in (state.get("speed"), state.get("eta"))
                           if value and value.strip() not in {"", "NA", "Unknown"})
            detail = "  ·  ".join(filter(None, (detail, *metrics)))
        self.detail.configure(text=detail)
        self.cancel.pack_forget()
        self.details.pack_forget()
        if busy:
            self.cancel.configure(state="disabled" if phase == "canceling" else "normal")
            self.cancel.pack(side="right", padx=(0, 7))
        elif phase == "error":
            self.details.pack(side="right", padx=(0, 7))
        self.draw_track()
        self.draw_film(phase)

    def draw_track(self):
        self.track.delete("all")
        percent = (self.current_state or {}).get("percent") or 0
        width = self.track.winfo_width() * min(100, max(0, percent)) / 100
        if width:
            self.track.create_rectangle(0, 0, width, 4, fill=self.palette.edge, width=0)

    def draw_film(self, phase):
        self.film.delete("all")
        palette = self.palette
        self.film.create_rectangle(0, 0, 82, 61, fill=palette.edge, width=0)
        self.film.create_rectangle(6, 10, 76, 51, fill=palette.band, width=0)
        for x in range(5, 77, 12):
            for y in (3, 54):
                self.film.create_rectangle(x, y, x + 7, y + 4, fill=palette.band, width=0)
        self.film.create_oval(27, 16, 55, 45, outline=palette.edge)
        symbol = {"done": "✓", "error": "!"}.get(phase, "↓")
        self.film.create_text(41, 30, text=symbol, fill=palette.detail, font=(FONT, 14))
        self.film.scale("all", 0, 0, self.scale, self.scale)


def load_display_fonts():
    add_font = ctypes.windll.gdi32.AddFontMemResourceEx
    add_font.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint)]
    add_font.restype = ctypes.c_void_p
    for name in ("OpenSans-Regular.ttf", "OpenSans-Bold.ttf"):
        data = Path(__file__).with_name(name).read_bytes()
        buffer = ctypes.create_string_buffer(data)
        installed = ctypes.c_uint()
        if not add_font(buffer, len(data), None, ctypes.byref(installed)):
            raise RuntimeError(f"Unable to load the bundled font {name}.")


def main():
    load_display_fonts()
    root = TkinterDnD.Tk()
    root.withdraw()
    ReelDrop(root)
    if getattr(sys, "frozen", False):
        # Find system DLLs normally when starting external tools from a frozen app.
        ctypes.windll.kernel32.SetDllDirectoryW(None)
    root.deiconify()
    root.mainloop()


if __name__ == "__main__":
    main()
