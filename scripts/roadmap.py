"""Local FiscalLens roadmap viewer. The Markdown checklist is the only state."""
from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
import tempfile
from dataclasses import dataclass, replace
from pathlib import Path

DOCS = Path(__file__).resolve().parents[1] / "docs"
ROADMAP = DOCS / "FISCALLENS-ROADMAP.md"
RESEARCH = DOCS / "FISCALLENS-RESEARCH.md"
CATEGORY = re.compile(r"## ([A-Z])\. (.+)")
ROW = re.compile(
    r"- \[([ xX])\] \*\*([A-Z]\d+)\*\* · #(\d+) · D([1-5]) · "
    r"(\d+)–(\d+)k · \*\*(.+)\*\*"
)
CHECK = "  - **Complete when** "
NEEDS = "  - **Needs** "


@dataclass(frozen=True)
class Task:
    id: str
    category: str
    priority: int
    difficulty: int
    low: int
    high: int
    title: str
    description: str
    check: str
    needs: tuple[str, ...]
    done: bool
    line: int

    @property
    def tokens(self):
        return f"{self.low}–{self.high}k"


def parse(data: bytes) -> dict[str, Task]:
    lines = data.decode("utf-8-sig").splitlines()
    tasks = {}
    ranks = set()
    category = ""
    for i, line in enumerate(lines):
        group = CATEGORY.fullmatch(line)
        if group:
            category = group[1] + ". " + group[2]
        if not line.startswith("- ["):
            continue
        row = ROW.fullmatch(line)
        if (not row or not category.startswith(row[2][0]) or i + 2 >= len(lines)
                or not lines[i + 1].startswith("  - ") or not lines[i + 2].startswith(CHECK)):
            raise ValueError(f"Invalid roadmap entry at line {i + 1}. Check its heading and verification text.")
        mark, key, rank, difficulty, low, high, title = row.groups()
        extra = lines[i + 3] if i + 3 < len(lines) else ""
        needs = tuple(extra[len(NEEDS):].split(", ")) if extra.startswith(NEEDS) else ()
        if key in tasks or int(rank) in ranks:
            raise ValueError(f"Duplicate ID or rank at {key}.")
        ranks.add(int(rank))
        tasks[key] = Task(key, category, int(rank), int(difficulty), int(low), int(high),
                          title, lines[i + 1][4:], lines[i + 2][len(CHECK):], needs,
                          mark.lower() == "x", i)
    if not tasks:
        raise ValueError("No tasks found. Check the roadmap file.")
    for task in tasks.values():
        for key in task.needs:
            if key not in tasks or tasks[key].priority >= task.priority:
                raise ValueError(f"{task.id} needs an earlier task named {key}.")
    return tasks


def set_done(path: Path, key: str, done: bool, expected: Task | None = None):
    """Re-read on each write so another task's new checkmark is preserved."""
    original = path.read_bytes()
    tasks = parse(original)
    if key not in tasks:
        raise ValueError(f"No task named {key}.")
    task = tasks[key]
    if expected and replace(task, line=expected.line) != expected:
        raise ValueError(f"{key} changed since it was displayed. Review it again.")
    if task.done == done:
        return
    lines = original.splitlines(keepends=True)
    lines[task.line] = re.sub(rb"^- \[[ xX]\]", b"- [x]" if done else b"- [ ]", lines[task.line])
    result = b"".join(lines)
    if parse(result)[key].done != done:
        raise ValueError("Could not update the checkbox.")
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        temporary = Path(f.name)
    try:
        temporary.write_bytes(result)
        temporary.chmod(path.stat().st_mode)
        if original != path.read_bytes():
            raise ValueError("Roadmap changed while saving. Please retry.")
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def summary(tasks):
    count = sum(t.done for t in tasks.values())
    return f"{count} of {len(tasks)} complete", count / len(tasks)


ORDERS = {
    "Priority": lambda t: t.priority,
    "Easiest first": lambda t: (t.difficulty, t.high, t.priority),
    "Hardest first": lambda t: (-t.difficulty, -t.high, t.priority),
    "Fewest tokens": lambda t: (t.high, t.difficulty, t.priority),
    "Most tokens": lambda t: (-t.high, -t.difficulty, t.priority),
    "Task ID": lambda t: t.id,
}


def select(tasks, query="", category="", status="All tasks", order="Priority"):
    words = query.casefold().split()
    for_search = []
    for t in tasks.values():
        if category and t.category != category:
            continue
        if (status == "Complete" and not t.done) or (status in ("Open", "Ready") and t.done):
            continue
        if status == "Ready" and not all(tasks[k].done for k in t.needs):
            continue
        haystack = f"{t.id} {t.category} {t.title} {t.description} {t.check} D{t.difficulty}".casefold()
        if all(word in haystack for word in words):
            for_search.append(t)
    return sorted(for_search, key=ORDERS[order])


NAVY, GREEN, MUTED = "#132f43", "#086652", "#476174"
WHITE, BG = "#ffffff", "#f0f4f6"


class Tracker:
    def __init__(self, root, path=ROADMAP):
        import tkinter as tk
        from tkinter import font, ttk

        self.root, self.path = root, path
        self.raw = path.read_bytes()
        self.tasks = parse(self.raw)
        self.error = None
        self.unit = max(1, root.winfo_fpixels("1i") / 96)
        px = self.px
        root.title("FiscalLens AR   /   2027 roadmap")
        root.configure(bg=BG)
        root.geometry(f"{min(px(1270), root.winfo_screenwidth()-36)}x"
                      f"{min(px(800), root.winfo_screenheight()-100)}")
        root.minsize(min(px(960), root.winfo_screenwidth()-40),
                     min(px(560), root.winfo_screenheight()-110))
        root.option_add("*Font", ("Segoe UI", 10))
        style = ttk.Style(root)
        style.theme_use("clam")
        style.configure(".", font=("Segoe UI", 10))
        style.configure("TCombobox", padding=px(5), arrowsize=px(13))
        style.map("TCombobox", fieldbackground=[("readonly", WHITE)],
                  foreground=[("readonly", NAVY)])
        style.configure("TEntry", padding=px(5), fieldbackground=WHITE)
        style.configure("Treeview", rowheight=px(37), foreground=NAVY, background=WHITE,
                        fieldbackground=WHITE, borderwidth=0)
        style.map("Treeview", background=[("selected", "#d5eee9")],
                  foreground=[("selected", "#093d36")])
        style.configure("Treeview.Heading", background="#e4ebef", foreground=NAVY,
                        font=("Segoe UI", 9, "bold"), padding=(0, px(8)), relief="flat")
        style.configure("Go.TButton", font=("Segoe UI", 10, "bold"), background=GREEN,
                        foreground=WHITE, padding=px(8), borderwidth=0)
        style.map("Go.TButton", background=[("pressed", NAVY), ("active", "#075447")])
        style.configure("Link.TButton", background=BG, foreground=GREEN, borderwidth=0,
                        font=("Segoe UI", 10, "bold"))
        style.map("Link.TButton", background=[("active", "#deebe8")])
        style.configure("Horizontal.TProgressbar", background="#71dbc1", troughcolor="#375466",
                        borderwidth=0, lightcolor="#71dbc1", darkcolor="#71dbc1")
        head = tk.Frame(root, bg=NAVY, padx=px(24), pady=px(14))
        head.pack(fill="x")
        left = tk.Frame(head, bg=NAVY)
        left.pack(side="left")
        tk.Label(left, text="FISCALLENS AR    /    2027 GENERAL ASSEMBLY", font=("Segoe UI", 9, "bold"),
                 fg="#87decb", bg=NAVY).pack(anchor="w")
        tk.Label(left, text="Website roadmap", font=("Segoe UI", 20, "bold"),
                 fg=WHITE, bg=NAVY).pack(anchor="w")
        right = tk.Frame(head, bg=NAVY)
        right.pack(side="right")
        self.total = tk.Label(right, font=("Segoe UI", 13, "bold"), fg=WHITE, bg=NAVY)
        self.total.pack(anchor="e", pady=(0, px(8)))
        self.bar = ttk.Progressbar(right, length=px(265))
        self.bar.pack()

        controls = tk.Frame(root, bg=BG)
        controls.pack(fill="x", padx=px(20), pady=px(12))
        self.query, self.category, self.status, self.order = [tk.StringVar() for _ in range(4)]
        self.status.set("All tasks")
        self.order.set("Priority")
        self.cat = ttk.Combobox(controls, textvariable=self.category, state="readonly", width=28)
        self.entry = ttk.Entry(controls, textvariable=self.query, width=14)
        fields = [
            ("Search tasks", self.entry),
            ("Category   /   completed", self.cat),
            ("Show", ttk.Combobox(controls, state="readonly", textvariable=self.status,
                                  values=("All tasks", "Open", "Ready", "Complete"), width=11)),
            ("Sort by", ttk.Combobox(controls, state="readonly", textvariable=self.order,
                                     values=list(ORDERS), width=15)),
        ]
        for i, (title, obj) in enumerate(fields):
            controls.columnconfigure(i, weight=(3, 2, 0, 0)[i])
            tk.Label(controls, text=title, bg=BG, fg=MUTED, font=("Segoe UI", 9, "bold")
                     ).grid(row=0, column=i, sticky="w", pady=(0, px(3)))
            obj.grid(row=1, column=i, sticky="ew", padx=(0, px(10)))
            obj.bind("<<ComboboxSelected>>", self.refresh)
        ttk.Button(controls, text="Reset", width=6, style="Link.TButton",
                   command=self.reset).grid(row=1, column=4)
        self.query.trace_add("write", self.refresh)

        foot = tk.Frame(root, bg=BG)
        foot.pack(side="bottom", fill="x", padx=px(19), pady=px(9))
        self.info = tk.Label(foot, fg=MUTED, bg=BG, anchor="w", font=("Segoe UI", 9))
        self.info.pack(side="left", fill="x", expand=True)
        for title, doc in [("Research", RESEARCH), ("Checklist", path)]:
            ttk.Button(foot, text=title, style="Link.TButton", width=10,
                       command=lambda p=doc: self.open_file(p)).pack(side="right")

        body = tk.Frame(root, bg=BG)
        body.pack(fill="both", expand=True, padx=px(20))
        body.columnconfigure(0, weight=63, uniform="body")
        body.columnconfigure(1, weight=37, uniform="body")
        body.rowconfigure(0, weight=1)
        table = tk.Frame(body, bg=WHITE)
        table.grid(row=0, column=0, sticky="nsew", padx=(0, px(14)))
        self.tree = ttk.Treeview(table, selectmode="browse", show="headings",
                                 columns=("mark", "rank", "id", "title", "difficulty", "tokens"))
        scroll = ttk.Scrollbar(table, command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.tree.pack(fill="both", expand=True)
        for key, name, width in [("mark", "Done", 51), ("rank", "#", 39), ("id", "ID", 49),
                                 ("title", "Improvement", 220), ("difficulty", "Level", 55),
                                 ("tokens", "Tokens", 78)]:
            anchor = "w" if key == "title" else "center"
            self.tree.heading(key, text=name, anchor=anchor)
            self.tree.column(key, width=px(width), minwidth=px(32), stretch=key == "title", anchor=anchor)
        self.tree.tag_configure("done", foreground=GREEN, background="#eaf6f1")
        self.tree.tag_configure("stripe", background="#f7fafb")
        self.tree.bind("<<TreeviewSelect>>", self.details)
        self.tree.bind("<Button-1>", self.click)
        self.tree.bind("<space>", self.toggle)
        self.tree.bind("<Return>", self.toggle)
        self.font = font.Font(root=root, family="Segoe UI", size=10)
        self.tree.bind("<Configure>", self.resize)
        self.pending = None
        panel = tk.Frame(body, bg=WHITE, padx=px(16), pady=px(15))
        panel.grid(row=0, column=1, sticky="nsew")
        self.action = ttk.Button(panel, style="Go.TButton", command=self.toggle)
        self.action.pack(side="bottom", fill="x", pady=(px(10), 0))
        self.detail = tk.Text(panel, wrap="word", bg=WHITE, fg=NAVY, relief="flat", width=1, height=1,
                              font=("Segoe UI", 11), padx=px(4), spacing2=px(2), cursor="arrow")
        detail_scroll = ttk.Scrollbar(panel, command=self.detail.yview)
        self.detail.configure(yscrollcommand=detail_scroll.set)
        detail_scroll.pack(side="right", fill="y")
        self.detail.pack(fill="both", expand=True)
        self.detail.tag_configure("label", foreground=GREEN, font=("Segoe UI", 9, "bold"),
                                  spacing1=px(8), spacing3=px(4))
        self.detail.tag_configure("title", font=("Segoe UI", 15, "bold"), spacing3=px(6))
        self.detail.tag_configure("meta", foreground=MUTED, font=("Segoe UI", 10), spacing3=px(6))
        self.detail.tag_configure("body", spacing3=px(8))
        self.detail.tag_configure("link", foreground=GREEN, underline=True)
        root.bind("<Control-f>", self.find)
        root.bind("<Escape>", self.reset)
        self.categories()
        self.refresh()
        self.tree.focus_set()
        self.timer = self.root.after(1000, self.poll)
        self.root.bind("<Destroy>", self.cleanup, add="+")

    def cleanup(self, event):
        if event.widget == self.root:
            self.root.after_cancel(self.timer)
            if self.pending:
                self.root.after_cancel(self.pending)

    def px(self, units):
        return round(units * self.unit)

    def categories(self):
        current = getattr(self, "groups", {}).get(self.category.get(), "")
        self.groups = {"All categories": ""}
        for name in sorted({t.category for t in self.tasks.values()}):
            rows = [t for t in self.tasks.values() if t.category == name]
            self.groups[f"{name}    {sum(t.done for t in rows)}/{len(rows)}"] = name
        self.cat["values"] = list(self.groups)
        self.category.set(next((k for k, v in self.groups.items() if v == current), "All categories"))

    def find(self, event=None):
        self.entry.focus_set()
        self.entry.selection_range(0, "end")
        return "break"

    def reset(self, event=None):
        self.category.set("All categories")
        self.status.set("All tasks")
        self.order.set("Priority")
        self.query.set("")

    def resize(self, event):
        if self.pending:
            self.root.after_cancel(self.pending)
        self.pending = self.root.after(100, self.fit_titles)

    def fit_titles(self):
        self.pending = None
        space = self.tree.column("title", "width") - self.px(12)
        for key in self.tree.get_children():
            title = self.tasks[key].title
            if self.font.measure(title) > space:
                lo, hi = 0, len(title)
                while lo < hi:
                    mid = (lo + hi + 1) // 2
                    if self.font.measure(title[:mid] + "…") <= space:
                        lo = mid
                    else:
                        hi = mid - 1
                title = title[:lo].rstrip() + "…"
            self.tree.set(key, "title", title)

    def refresh(self, *args):
        selected = self.tree.focus()
        index = self.tree.index(selected) if selected else 0
        visible = select(self.tasks, self.query.get(), self.groups.get(self.category.get(), ""),
                         self.status.get(), self.order.get())
        self.tree.delete(*self.tree.get_children())
        for i, t in enumerate(visible):
            tag = "done" if t.done else ("stripe" if i % 2 else "plain")
            self.tree.insert("", "end", iid=t.id, tags=(tag,), values=(
                "✓" if t.done else "☐", t.priority, t.id, t.title, f"D{t.difficulty}", t.tokens))
        if visible:
            if not selected or not self.tree.exists(selected):
                selected = visible[min(index, len(visible) - 1)].id
            self.tree.selection_set(selected)
            self.tree.focus(selected)
            self.tree.see(selected)
        label, fraction = summary(self.tasks)
        self.total.configure(text=f"{label}     {fraction:.0%}")
        self.bar["value"] = fraction * 100
        self.info.configure(text=f"{len(visible)} shown    •    Click a box or press Space to update    •    Ctrl+F to search")
        self.fit_titles()
        self.details()

    def jump(self, key):
        self.reset()
        self.tree.selection_set(key)
        self.tree.focus(key)
        self.tree.see(key)
        self.tree.focus_set()

    def details(self, event=None):
        t = self.tasks.get(self.tree.focus())
        box = self.detail
        box.configure(state="normal")
        box.delete("1.0", "end")
        if t:
            box.insert("end", f"{t.id}    /    {t.category[3:]}\n", "label")
            box.insert("end", t.title + "\n", "title")
            box.insert("end", f"Priority #{t.priority}    •    D{t.difficulty} of 5    •    {t.tokens} tokens\n", "meta")
            box.insert("end", t.description + "\n", "body")
            box.insert("end", "COMPLETE WHEN\n", "label")
            box.insert("end", t.check + "\n", "body")
            if t.needs:
                box.insert("end", "PREREQUISITES\n", "label")
                for key in t.needs:
                    other = self.tasks[key]
                    tag = "jump" + key
                    box.insert("end", ("✓ " if other.done else "☐ ") + key + "  " + other.title + "\n",
                               ("link", tag))
                    box.tag_bind(tag, "<Button-1>", lambda e, k=key: self.jump(k))
            self.action.configure(text="✓  Completed   •   Reopen task" if t.done else "Mark complete",
                                  state="normal")
        else:
            box.insert("end", "No matching tasks\n", "title")
            box.insert("end", "Clear the search or reset the filters to see the full roadmap.")
            self.action.configure(text="Select a task", state="disabled")
        box.configure(state="disabled")
        box.yview_moveto(0)

    def click(self, event):
        key = self.tree.identify_row(event.y)
        if key and self.tree.identify_column(event.x) == "#1":
            self.tree.focus_set()
            self.tree.focus(key)
            self.tree.selection_set(key)
            return self.toggle()

    def toggle(self, event=None):
        from tkinter import messagebox

        task = self.tasks.get(self.tree.focus())
        if task:
            try:
                set_done(self.path, task.id, not task.done, expected=task)
            except (OSError, ValueError) as exc:
                messagebox.showerror("Cannot save progress", str(exc), parent=self.root)
            self.reload()
        return "break"

    def reload(self):
        try:
            raw = self.path.read_bytes()
            if raw != self.raw or self.error:
                self.tasks = parse(raw)
                self.raw = raw
                self.error = None
                self.categories()
                self.refresh()
        except (OSError, ValueError) as exc:
            self.error = str(exc)
            self.info.configure(text="Reload failed • " + self.error[:80])

    def poll(self):
        self.reload()
        self.timer = self.root.after(1000, self.poll)

    def open_file(self, path):
        if sys.platform == "win32":
            try:
                os.startfile(path)
            except OSError:
                subprocess.Popen(["notepad.exe", str(path)])
        else:
            subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", str(path)])


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    opts = cli.add_mutually_exclusive_group()
    opts.add_argument("--done", metavar="ID", help="mark a verified task complete")
    opts.add_argument("--reopen", metavar="ID", help="clear a completion")
    opts.add_argument("--status", action="store_true", help="show progress without starting the app")
    args = cli.parse_args()
    if args.done or args.reopen or args.status:
        try:
            if args.done or args.reopen:
                set_done(ROADMAP, (args.done or args.reopen).upper(), bool(args.done))
            label, fraction = summary(parse(ROADMAP.read_bytes()))
            print(f"{label} ({fraction:.0%})")
        except (OSError, ValueError) as exc:
            cli.error(str(exc))
        return
    import tkinter as tk
    from tkinter import messagebox

    if sys.platform == "win32":
        import ctypes
        ctypes.windll.user32.SetProcessDPIAware()
    root = tk.Tk()
    try:
        Tracker(root)
    except (OSError, ValueError, tk.TclError) as exc:
        root.withdraw()
        messagebox.showerror("Cannot open the FiscalLens roadmap", str(exc), parent=root)
        root.destroy()
        return
    root.mainloop()


if __name__ == "__main__":
    main()
