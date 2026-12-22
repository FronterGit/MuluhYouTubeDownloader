import ctypes
from ctypes import wintypes
import os
from pathlib import Path
import re
import sys
import tempfile
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from tkinterdnd2 import COPY, DND_TEXT, REFUSE_DROP, TkinterDnD

from downloader import APP_NAME, DESTINATION, RUNTIME, VIDEO, Downloader, youtube_url
from rounded_button import rounded_background


PAPER = "#FCF4E7"
IVORY = "#FDF9F0"
ESPRESSO = "#4E3425"
COCOA = "#513A2D"
BURGUNDY = "#652122"
CAMEL = "#C19B6E"
BEIGE = "#E4D2AE"
MUTED = "#725B48"
SAGE = "#B8C6AE"
DARK_GREEN = "#263D2B"
PRESSED_GREEN = "#1C3022"
FONT = "Segoe UI"
DISPLAY_FONT = "Open Sans"
FOLDER_SETTING = RUNTIME / "save-folder.txt"
FORMATS = {"MP4 video": "mp4", "MKV video": "mkv", "MP3 audio": "mp3",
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
        self.current_state = None
        self.download_image_size = (0, 0)
        self.download_resize = None
        self.quality_options = RESOLUTIONS
        self.link = tk.StringVar()
        self.folder = tk.StringVar(value=str(self.load_folder()))
        self.format = tk.StringVar(value="MP4 video")
        self.quality = tk.StringVar(value="Best available")
        self.error = tk.StringVar()
        root.title(f"{APP_NAME} — YouTube downloader")
        root.configure(background=PAPER)
        root.iconbitmap(str(Path(__file__).with_name("reeldrop.ico")))
        root.protocol("WM_DELETE_WINDOW", self.close)
        self.build()
        self.size_window()
        self.link.trace_add("write", lambda *_: self.error.set(""))
        root.bind("<Return>", self.submit_from_link)
        root.bind("<Map>", self.schedule_repaint, add="+")
        self.entry.focus_set()
        self.tick()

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
                        font=(DISPLAY_FONT, 11, "bold"), foreground=DARK_GREEN)
        style.map("Primary.TButton", foreground=[("disabled", MUTED), ("pressed", IVORY), ("active", IVORY)])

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
        colors = {
            "normal": (SAGE, SAGE, 0),
            "active": (DARK_GREEN, DARK_GREEN, 0),
            "pressed": (PRESSED_GREEN, PRESSED_GREEN, 0),
            "disabled": (BEIGE, BEIGE, 0),
            "focus": (SAGE, DARK_GREEN, ring),
            "focus_active": (DARK_GREEN, CAMEL, ring),
            "focus_pressed": (PRESSED_GREEN, CAMEL, ring),
        }
        for state, image in self.download_images.items():
            image.configure(data=rounded_background(*size, radius, *colors[state], IVORY))

    def schedule_repaint(self, event):
        if event.widget is self.root:
            self.root.after_idle(self.repaint_window)

    def repaint_window(self):
        if self.root.state() in {"normal", "zoomed"}:
            window = wintypes.HWND(int(self.root.wm_frame(), 16))
            invalidate_children = 0x0001 | 0x0080
            ctypes.windll.user32.RedrawWindow(window, None, None, invalidate_children)

    def build(self):
        style = ttk.Style(self.root)
        style.theme_use("clam")
        style.configure(".", font=(FONT, 10), foreground=ESPRESSO, background=PAPER)
        style.configure("TEntry", padding=8, fieldbackground=IVORY, bordercolor=CAMEL,
                        lightcolor=IVORY, darkcolor=IVORY, insertcolor=ESPRESSO,
                        selectbackground=COCOA, selectforeground=IVORY)
        style.map("TEntry", bordercolor=[("focus", BURGUNDY)], fieldbackground=[("readonly", IVORY)])
        style.configure("TCombobox", padding=7, fieldbackground=IVORY, bordercolor=CAMEL,
                        background=IVORY, selectbackground=IVORY, selectforeground=ESPRESSO,
                        lightcolor=IVORY, darkcolor=IVORY, arrowcolor=ESPRESSO)
        style.map("TCombobox", foreground=[("disabled", MUTED), ("readonly", ESPRESSO)],
                  fieldbackground=[("readonly", IVORY)], bordercolor=[("focus", BURGUNDY)],
                  selectbackground=[("readonly", IVORY)], selectforeground=[("readonly", ESPRESSO)])
        style.configure("TButton", padding=(12, 8), background=IVORY, foreground=BURGUNDY,
                        bordercolor=CAMEL, lightcolor=IVORY, darkcolor=IVORY, font=(DISPLAY_FONT, 10, "bold"))
        style.map("TButton", background=[("active", BEIGE)], bordercolor=[("focus", BURGUNDY)])
        self.configure_download_button(style)
        self.root.option_add("*TCombobox*Listbox.font", (FONT, 10))
        self.root.option_add("*TCombobox*Listbox.background", IVORY)
        self.root.option_add("*TCombobox*Listbox.foreground", ESPRESSO)
        self.root.option_add("*TCombobox*Listbox.selectBackground", COCOA)
        self.root.option_add("*TCombobox*Listbox.selectForeground", IVORY)

        header = tk.Frame(self.root, bg=COCOA, padx=24, pady=10)
        header.pack(fill="x")
        self.label(header, "↓", CAMEL, ESPRESSO, (DISPLAY_FONT, 19, "bold"), width=2).pack(side="left")
        self.label(header, APP_NAME, COCOA, IVORY, (DISPLAY_FONT, 13, "bold")).pack(side="left", padx=10)
        self.label(header, "Powered by yt-dlp", COCOA, BEIGE, (FONT, 9)).pack(side="right")

        body = tk.Frame(self.root, bg=PAPER, padx=26, pady=13)
        body.pack(fill="both", expand=True)
        self.label(body, "YouTube downloader", PAPER, ESPRESSO, (DISPLAY_FONT, 28, "bold")).pack(anchor="w")
        self.label(body, "Save a video or just its audio.", PAPER, MUTED, (FONT, 11)).pack(anchor="w", pady=(1, 13))

        form = tk.Frame(body, bg=IVORY, padx=16, pady=10, highlightbackground=BEIGE,
                        highlightcolor=BEIGE, highlightthickness=1)
        form.pack(fill="x")
        self.label(form, "Video link", IVORY, ESPRESSO, (DISPLAY_FONT, 10, "bold")).pack(anchor="w")
        link_row = tk.Frame(form, bg=IVORY)
        link_row.pack(fill="x", pady=(5, 0))
        self.entry = ttk.Entry(link_row, textvariable=self.link, font=(FONT, 11))
        self.entry.pack(side="left", fill="x", expand=True)
        self.paste = ttk.Button(link_row, text="Paste", command=self.paste_link)
        self.paste.pack(side="right", padx=(8, 0))
        hint = self.label(form, "Paste or drag a YouTube link here", IVORY, MUTED, (FONT, 9))
        hint.pack(anchor="w", pady=(3, 5))
        for target in (self.entry, hint):
            target.drop_target_register("DND_URL", DND_TEXT)
            target.dnd_bind("<<Drop>>", self.drop_link)

        options = tk.Frame(form, bg=IVORY)
        options.pack(fill="x")
        options.columnconfigure((0, 1), weight=1, uniform="options")
        self.label(options, "Format", IVORY, ESPRESSO, (DISPLAY_FONT, 10, "bold")).grid(row=0, column=0, sticky="w")
        self.label(options, "Quality", IVORY, ESPRESSO, (DISPLAY_FONT, 10, "bold")).grid(row=0, column=1, sticky="w", padx=(9, 0))
        self.format_menu = ttk.Combobox(options, textvariable=self.format, state="readonly",
                                        values=list(FORMATS), width=12)
        self.format_menu.grid(row=1, column=0, sticky="ew", padx=(0, 5), pady=(4, 0))
        self.format_menu.bind("<<ComboboxSelected>>", self.update_quality)
        self.quality_menu = ttk.Combobox(options, textvariable=self.quality, state="readonly",
                                         values=list(self.quality_options), width=12)
        self.quality_menu.grid(row=1, column=1, sticky="ew", padx=(9, 0), pady=(4, 0))
        for menu in (self.format_menu, self.quality_menu):
            menu.bind("<<ComboboxSelected>>", lambda event: event.widget.selection_clear(), add="+")
        self.label(form, "Save to", IVORY, ESPRESSO, (DISPLAY_FONT, 10, "bold")).pack(anchor="w", pady=(8, 0))
        folder_row = tk.Frame(form, bg=IVORY)
        folder_row.pack(fill="x", pady=(4, 0))
        self.folder_entry = ttk.Entry(folder_row, textvariable=self.folder, state="readonly")
        self.folder_entry.pack(side="left", fill="x", expand=True)
        self.browse = ttk.Button(folder_row, text="Browse…", command=self.choose_folder)
        self.browse.pack(side="right", padx=(8, 0))
        self.download = ttk.Button(form, style="Primary.TButton", text="↓  Download file", command=self.start)
        self.download.pack(fill="x", pady=(11, 0))
        self.download.bind("<Configure>", self.schedule_download_resize)
        self.label(form, "", IVORY, BURGUNDY, (FONT, 9), textvariable=self.error).pack(anchor="w", pady=(2, 0))

        status = tk.Frame(body, bg=COCOA, padx=14, pady=11)
        self.film = tk.Canvas(status, width=self.px(82), height=self.px(62), bg=COCOA,
                              highlightthickness=0, takefocus=False)
        self.film.pack(side="left", anchor="n", padx=(0, 12))
        status_content = tk.Frame(status, bg=COCOA)
        status_content.pack(side="left", fill="both", expand=True)
        status_header = tk.Frame(status_content, bg=COCOA)
        status_header.pack(fill="x")
        self.message = self.label(status_header, "Ready for a link", COCOA, IVORY, (DISPLAY_FONT, 11, "bold"))
        self.message.pack(side="left")
        self.phase = self.label(status_header, "IDLE", COCOA, BEIGE, ("Consolas", 9))
        self.phase.pack(side="right")
        self.detail = self.label(status_content, "", COCOA, BEIGE, (FONT, 9),
                                 anchor="w", justify="left", wraplength=430)
        self.detail.pack(fill="x", pady=(1, 0))
        status_content.bind("<Configure>", lambda event: self.detail.configure(wraplength=event.width))
        self.track = tk.Canvas(status_content, height=4, bg=MUTED, highlightthickness=0, takefocus=False)
        self.track.pack(fill="x", pady=(6, 0))
        self.track.bind("<Configure>", lambda _: self.draw_track())

        footer = tk.Frame(body, bg=PAPER)
        footer.pack(side="bottom", fill="x", pady=(9, 0))
        ttk.Button(footer, text="Open folder ↗", command=self.open_folder).pack(side="right")
        self.cancel = ttk.Button(footer, text="Cancel download", command=self.request_cancel)
        self.details = ttk.Button(footer, text="View details", command=self.error_details)
        status.pack(fill="both", expand=True, pady=(12, 0))

    @staticmethod
    def label(parent, text, bg, fg, font, **options):
        return tk.Label(parent, text=text, bg=bg, fg=fg, font=font, **options)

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
        if self.downloader.snapshot()["phase"] in ACTIVE:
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
            FOLDER_SETTING.parent.mkdir(parents=True, exist_ok=True)
            temporary = None
            try:
                with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=FOLDER_SETTING.parent,
                                                 delete=False) as pending:
                    temporary = Path(pending.name)
                    pending.write(self.folder.get())
                temporary.replace(FOLDER_SETTING)
            finally:
                if temporary is not None:
                    temporary.unlink(missing_ok=True)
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

    def request_cancel(self):
        self.downloader.cancel()
        self.render(self.downloader.snapshot())

    def close(self):
        if self.downloader.snapshot()["phase"] in ACTIVE:
            self.closing = True
            self.request_cancel()
        else:
            self.root.destroy()

    def tick(self):
        state = self.downloader.snapshot()
        if self.closing and state["phase"] not in ACTIVE:
            self.root.destroy()
            return
        if state != self.current_state:
            self.render(state)
        self.root.after(150, self.tick)

    def render(self, state):
        self.current_state = state
        phase = state["phase"]
        busy = phase in ACTIVE
        for control in (self.entry, self.paste, self.browse, self.download):
            control.configure(state="disabled" if busy else "normal")
        for control in (self.format_menu, self.quality_menu):
            control.configure(state="disabled" if busy else "readonly")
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
            self.track.create_rectangle(0, 0, width, 4, fill=CAMEL, width=0)

    def draw_film(self, phase):
        self.film.delete("all")
        self.film.create_rectangle(0, 0, 82, 61, fill=CAMEL, width=0)
        self.film.create_rectangle(6, 10, 76, 51, fill=COCOA, width=0)
        for x in range(5, 77, 12):
            for y in (3, 54):
                self.film.create_rectangle(x, y, x + 7, y + 4, fill=COCOA, width=0)
        self.film.create_oval(27, 16, 55, 45, outline=CAMEL)
        symbol = {"done": "✓", "error": "!"}.get(phase, "↓")
        self.film.create_text(41, 30, text=symbol, fill=BEIGE, font=(FONT, 14))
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
