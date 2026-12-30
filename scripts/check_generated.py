"""Checks that the generated pages still match the data they're built from (roadmap L13).

    python scripts/check_generated.py

The bot rebuilds data/bills.html, data/feed.xml, bills/<BILL>.html and sitemap.xml on every sync, but a commit that
changes a review, a template or the data some other way can leave them behind. This rebuilds all of them from the
committed data in a temporary folder and compares them with the committed files, line endings aside (a Windows
checkout has CRLF), naming the generator to rerun for any that differ. It also finds pages no bill has, links to a
part of a page that isn't there (guide.html#steps) and ids a page repeats. It writes only in the temporary folder and
fetches nothing, so it runs in CI beside the tests. Exits with code 1 if anything is wrong.
"""
import contextlib
import io
import os
import re
import shutil
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_bill_pages  # noqa: E402
import build_feed  # noqa: E402
import build_text_index  # noqa: E402

ROOT = Path(".")
INPUTS = ("data/bills.json", "data/meta.json", "data/reviews.json", "data/details")
GENERATOR = {"data/bills.html": "build_text_index.py", "data/feed.xml": "build_feed.py", "sitemap.xml": "build_bill_pages.py"}
# Pages whose links to a part of a page are checked, with bills/*.html. app.js's links resolve from index.html.
LINKING = ("index.html", "about.html", "guide.html", "classroom.html", "404.html", "data/bills.html", "app.js")
HREF = re.compile(r"""href=["']([^"'#]*)#([\w-]+)["']""")
SCRIPT_LINK = re.compile(r"""["']((?:\.{1,2}/)?[\w/-]+\.html)#([\w-]+)["']""")
ID = re.compile(r"""\sid=["']([^"']+)["']""")


def read(path):
    return path.read_text(encoding="utf-8")  # text mode reads CRLF as LF, so a Windows checkout compares the same


def rebuilt(root):
    """Every generated file as the generators would write it from root's data: {path: text}."""
    with tempfile.TemporaryDirectory() as folder:
        temp = Path(folder)
        for name in INPUTS:
            source, copy = root / name, temp / name
            copy.parent.mkdir(parents=True, exist_ok=True)
            if source.is_dir():
                shutil.copytree(source, copy)
            elif source.exists():
                shutil.copyfile(source, copy)
        with contextlib.redirect_stdout(io.StringIO()):  # each generator says what it wrote
            build_text_index.main(temp / "data")
            build_feed.main(temp / "data")
            build_bill_pages.main(temp)
        built = {name: read(temp / name) for name in GENERATOR}
        built.update({f"bills/{page.name}": read(page) for page in (temp / "bills").glob("*.html")})
    return built


def listed(names):
    names = sorted(names)
    if len(names) > 4:
        return f"{', '.join(names[:3])} and {len(names) - 3} more"
    return f"{', '.join(names[:-1])} and {names[-1]}" if len(names) > 1 else names[0]


def link_problems(root):
    found, ids = [], {}

    def ids_in(path):
        if path not in ids:
            ids[path] = ID.findall(read(path)) if path.is_file() else None
        return ids[path]

    pages = [root / name for name in LINKING if (root / name).is_file()] + sorted((root / "bills").glob("*.html"))
    for page in pages:
        name = page.relative_to(root).as_posix()
        if page.suffix == ".js":
            links, folder = SCRIPT_LINK.findall(read(page)), root  # its own "#..." links point into what it builds
        else:
            links, folder = HREF.findall(read(page)), page.parent
            repeated = {value for value in ids_in(page) if ids_in(page).count(value) > 1}
            if repeated:
                found.append(f"{name} repeats the id {listed(repeated)}, so a link to it can land on the wrong one")
        for target, part in sorted(set(links)):
            if target.startswith(build_bill_pages.SITE):
                path = root / target[len(build_bill_pages.SITE):]
            elif ":" in target or target.startswith("/"):
                continue  # another site's page, or one this check can't place
            else:
                path = Path(os.path.normpath(folder / target)) if target else page
            shown = f"{target}#{part}"
            if ids_in(path) is None:
                found.append(f"{name} links to {shown}, but there's no such page")
            elif part not in ids_in(path):
                found.append(f"{name} links to {shown}, but {path.relative_to(root).as_posix()} has no id \"{part}\"")
    return found


def problems(root=ROOT):
    """What's wrong, one line each; an empty list when every generated file matches and every link finds its part."""
    built, behind = rebuilt(root), {}
    for name, text in built.items():
        path = root / name
        if not path.is_file() or read(path) != text:
            behind.setdefault(GENERATOR.get(name, "build_bill_pages.py"), []).append(name)
    found = [f"{listed(names)} {'is' if len(names) == 1 else 'are'} missing or out of date: run python scripts/{generator}"
             for generator, names in sorted(behind.items())]
    orphans = [f"bills/{page.name}" for page in (root / "bills").glob("*.html") if f"bills/{page.name}" not in built]
    if orphans:
        found.append(f"{listed(orphans)} {'is' if len(orphans) == 1 else 'are'} for no bill in data/bills.json: delete {'it' if len(orphans) == 1 else 'them'}")
    return found + link_problems(root)


def main(root=ROOT):
    found = problems(root)
    print("\n".join(found) or "Generated files match their data, and every link to a part of a page finds it.")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
