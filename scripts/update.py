#!/usr/bin/env python3
"""Spiegelt gesetze-im-internet.de: Download, Markdown-Rendering, Index, Changelog."""
import argparse
import datetime
import io
import json
import re
import shutil
import sys
import time
import urllib.request
import xml.etree.ElementTree as ET
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

BASE = "https://www.gesetze-im-internet.de"
ROOT = Path(__file__).resolve().parent.parent
LAWS = ROOT / "gesetze"
DATA = ROOT / "data"
RENDERED = "README.md"
SLUG_RE = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9_.-]*$")
FILE_RE = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9_. -]*$")
DATE_RE = re.compile(r"v\.\s*(\d{1,2})\.\s*(\d{1,2})\.\s*(\d{4})")
MAX_FILE = 200 * 1024 * 1024


def fetch(url, tries=5):
    for attempt in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "gesetze-mirror"})
            with urllib.request.urlopen(req, timeout=120) as resp:
                return resp.read()
        except Exception:
            if attempt == tries - 1:
                raise
            time.sleep(2 * (attempt + 1))


def fetch_toc():
    root = ET.fromstring(fetch(f"{BASE}/gii-toc.xml"))
    toc = {}
    for item in root.iter("item"):
        m = re.search(r"gesetze-im-internet\.de/([^/]+)/xml\.zip", item.findtext("link", ""))
        if m and SLUG_RE.match(m.group(1)):
            toc[m.group(1)] = " ".join(item.findtext("title", "").split())
    return toc


def download(slug):
    """Liefert {dateiname: bytes} des Archivs."""
    files = {}
    with zipfile.ZipFile(io.BytesIO(fetch(f"{BASE}/{slug}/xml.zip"))) as z:
        for info in z.infolist():
            if info.is_dir():
                continue
            name = info.filename
            if not FILE_RE.match(name) or name == RENDERED or info.file_size > MAX_FILE:
                raise ValueError(f"unerwarteter Archiveintrag: {name!r}")
            files[name] = z.read(info)
    if not any(n.endswith(".xml") for n in files):
        raise ValueError("kein XML im Archiv")
    return files


def local_files(d):
    if not d.is_dir():
        return {}
    return {p.name: p.read_bytes() for p in d.iterdir() if p.is_file() and p.name != RENDERED}


def sync(slug):
    """Gibt 'neu', 'geaendert', None (unverändert) oder eine Exception zurück."""
    try:
        new = download(slug)
    except Exception as e:
        return e
    d = LAWS / slug
    old = local_files(d)
    if new == old:
        return None
    d.mkdir(parents=True, exist_ok=True)
    for name in old.keys() - new.keys():
        (d / name).unlink()
    for name, content in new.items():
        if old.get(name) != content:
            (d / name).write_bytes(content)
    return "geaendert" if old else "neu"


# ---------- Markdown ----------

def esc(s):
    return s.replace("\\", "\\\\").replace("*", "\\*").replace("<", "&lt;").replace("|", "\\|")


def norm_ws(s):
    return re.sub(r"\s+", " ", s or "")


def inline(el):
    out = [esc(norm_ws(el.text))]
    for c in el:
        tag = c.tag
        if tag == "BR":
            out.append("<br>")
        elif tag == "B":
            t = inline(c).strip()
            out.append(f"**{t}**" if t else "")
        elif tag == "I":
            t = inline(c).strip()
            out.append(f"*{t}*" if t else "")
        elif tag in ("SUP", "SUB"):
            out.append(f"<{tag.lower()}>{inline(c)}</{tag.lower()}>")
        elif tag == "IMG":
            out.append(f"![]({c.get('SRC', '')})")
        elif tag in ("DL", "table", "pre"):
            out.append(" " + " ".join(l.strip() for l in block(c, 0) if l.strip()) + " ")
        else:
            out.append(inline(c))
        out.append(esc(norm_ws(c.tail)))
    return "".join(out)


def table(el):
    rows = []
    for row in el.iter("row"):
        rows.append([inline(e).strip().replace("\n", " ") for e in row.findall("entry")])
    if not rows:
        return []
    width = max(len(r) for r in rows)
    lines = []
    for i, r in enumerate(rows):
        r = r + [""] * (width - len(r))
        lines.append("| " + " | ".join(r) + " |")
        if i == 0:
            lines.append("|" + " --- |" * width)
    return lines + [""]


def block(el, depth):
    """Rendert Block-Kinder von el als Zeilenliste."""
    lines = []
    pad = "  " * depth
    text = esc(norm_ws(el.text)).strip()
    if text:
        lines += [pad + text, ""]
    for c in el:
        tag = c.tag
        if tag == "P":
            lines += block_p(c, depth)
        elif tag == "DL":
            dt = ""
            for item in c:
                if item.tag == "DT":
                    dt = inline(item).strip()
                elif item.tag == "DD":
                    body = block(item, depth + 1)
                    first = body[0].strip() if body else ""
                    lines.append(f"{pad}- {dt} {first}".rstrip())
                    lines += body[1:]
                    dt = ""
            lines.append("")
        elif tag == "table":
            lines += table(c)
        elif tag == "pre":
            lines += [pad + "> " + esc(norm_ws("".join(c.itertext())).strip()), ""]
        elif tag in ("LA", "Content", "noindex", "Footnotes", "Footnote", "Revision", "TOC", "Ident", "Title", "Subtitle", "kommentar"):
            lines += block(c, depth)
        else:
            t = inline(c).strip()
            if t:
                lines += [pad + t, ""]
        tail = esc(norm_ws(c.tail)).strip()
        if tail:
            lines += [pad + tail, ""]
    return lines


def block_p(p, depth):
    """Ein P kann Inline-Text und Block-Elemente (DL, table) mischen."""
    if not any(c.tag in ("DL", "table", "pre") for c in p):
        t = inline(p).strip()
        return ["  " * depth + t, ""] if t else []
    return block(p, depth)


def meta_of(xml_path):
    root = ET.parse(xml_path).getroot()
    first = root.find("norm")
    md = first.find("metadaten")
    stand = [
        {"typ": s.findtext("standtyp", ""), "text": norm_ws(s.findtext("standkommentar", "")).strip()}
        for s in md.findall("standangabe")
    ]
    last = None
    for s in stand:
        if s["typ"] == "Stand":
            dates = DATE_RE.findall(s["text"])
            if dates:
                d, m, y = dates[-1]
                try:
                    last = datetime.date(int(y), int(m), int(d)).isoformat()
                except ValueError:
                    pass
    fund = md.find("fundstelle")
    return root, {
        "doknr": root.get("doknr", ""),
        "jurabk": norm_ws(md.findtext("jurabk", "")).strip(),
        "amtabk": norm_ws(md.findtext("amtabk", "")).strip(),
        "titel": norm_ws("".join(md.find("langue").itertext())).strip() if md.find("langue") is not None else "",
        "ausfertigung": md.findtext("ausfertigung-datum", ""),
        "fundstelle": f"{fund.findtext('periodikum', '')} {fund.findtext('zitstelle', '')}".strip() if fund is not None else "",
        "stand": stand,
        "letzte_aenderung": last,
        "builddate": root.get("builddate", "")[:8],
        "normen": len(root.findall("norm")) - 1,
    }


def render(slug, root, meta):
    title = meta["titel"] or meta["jurabk"] or slug
    out = [f"# {esc(title)}", ""]
    if meta["jurabk"]:
        out.append(f"- **Abkürzung:** {esc(meta['jurabk'])}")
    if meta["ausfertigung"]:
        out.append(f"- **Ausfertigung:** {meta['ausfertigung']}")
    if meta["fundstelle"]:
        out.append(f"- **Fundstelle:** {esc(meta['fundstelle'])}")
    for s in meta["stand"]:
        out.append(f"- **{esc(s['typ'])}:** {esc(s['text'])}")
    out += [f"- **Quelle:** <{BASE}/{slug}/> ({meta['doknr']}.xml)", ""]
    for i, norm in enumerate(root.findall("norm")):
        md = norm.find("metadaten")
        gl = md.find("gliederungseinheit")
        if gl is not None:
            head = " – ".join(filter(None, (norm_ws(gl.findtext("gliederungsbez", "")).strip(),
                                            norm_ws(gl.findtext("gliederungstitel", "")).strip())))
            if head:
                out += [f"## {esc(head)}", ""]
        enbez = norm_ws(md.findtext("enbez", "")).strip()
        titel = md.find("titel")
        titel = norm_ws("".join(titel.itertext())).strip() if titel is not None else ""
        if enbez or (titel and i > 0):
            out += [f"### {esc(' '.join(filter(None, (enbez, titel))))}", ""]
        td = norm.find("textdaten")
        if td is not None:
            for part in td:
                content = part.find("Content")
                if content is not None:
                    out += block(content, 0)
    text = "\n".join(out)
    return re.sub(r"\n{3,}", "\n\n", text).rstrip() + "\n"


def xml_of(d):
    xmls = sorted(d.glob("*.xml"))
    return xmls[0] if xmls else None


def build(slugs, toc, render_slugs):
    index = []
    for slug in slugs:
        d = LAWS / slug
        x = xml_of(d)
        if x is None:
            continue
        try:
            root, meta = meta_of(x)
        except Exception as e:
            print(f"WARN {slug}: {e}", file=sys.stderr)
            continue
        if not meta["titel"]:
            meta["titel"] = toc.get(slug, "")
        if slug in render_slugs or not (d / RENDERED).exists():
            (d / RENDERED).write_text(render(slug, root, meta), encoding="utf-8")
        index.append({"slug": slug, **meta})
    return index


def changelog_entry(today, result, by_slug, initial):
    lines = [f"## {today}", ""]
    if initial:
        return lines + [f"Erstimport: {len(by_slug)} Gesetze und Verordnungen.", ""]
    for key, label in (("neu", "Neu"), ("geaendert", "Geändert"), ("entfernt", "Entfernt")):
        if not result[key]:
            continue
        lines += [f"### {label} ({len(result[key])})", ""]
        for slug, title in sorted(result[key]):
            m = by_slug.get(slug)
            if m is None:
                lines.append(f"- `{slug}` – {title}")
                continue
            stand = next((s["text"] for s in m["stand"] if s["typ"] == "Stand"), "")
            name = m["jurabk"] or slug
            lines.append(f"- [{name}](gesetze/{slug}/) – {m['titel']}" + (f" — {stand}" if stand else ""))
        lines.append("")
    return lines


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--offline", action="store_true", help="kein Download, nur Rendering und Index")
    ap.add_argument("--render-all", action="store_true")
    ap.add_argument("--initial", action="store_true", help="Changelog-Eintrag als Erstimport")
    ap.add_argument("--workers", type=int, default=3)
    args = ap.parse_args()

    result = {"neu": [], "geaendert": [], "entfernt": []}
    toc = {}
    failed = []
    if not args.offline:
        toc = fetch_toc()
        if len(toc) < 5000:
            sys.exit(f"Inhaltsverzeichnis unplausibel klein ({len(toc)})")
        slugs = sorted(toc)
        with ThreadPoolExecutor(args.workers) as pool:
            for slug, r in zip(slugs, pool.map(sync, slugs)):
                if isinstance(r, Exception):
                    failed.append(slug)
                    print(f"FAIL {slug}: {r}", file=sys.stderr)
                elif r:
                    result[r].append((slug, toc[slug]))
        if len(failed) > len(slugs) * 0.05:
            sys.exit(f"zu viele Fehlschläge: {len(failed)}")
        old_index = {}
        if (DATA / "index.json").exists():
            old_index = {e["slug"]: e for e in json.loads((DATA / "index.json").read_text(encoding="utf-8"))}
        for d in sorted(LAWS.iterdir()):
            if d.is_dir() and d.name not in toc:
                result["entfernt"].append((d.name, old_index.get(d.name, {}).get("titel", "")))
                shutil.rmtree(d)

    slugs = sorted(p.name for p in LAWS.iterdir() if p.is_dir())
    touched = {s for s, _ in result["neu"] + result["geaendert"]}
    index = build(slugs, toc, set(slugs) if args.render_all else touched)
    DATA.mkdir(exist_ok=True)
    (DATA / "index.json").write_text(
        json.dumps(index, ensure_ascii=False, indent=0, sort_keys=True) + "\n", encoding="utf-8")

    by_slug = {e["slug"]: e for e in index}
    recent = sorted((e for e in index if e["letzte_aenderung"]), key=lambda e: (e["letzte_aenderung"], e["slug"]), reverse=True)[:300]
    rows = ["# Zuletzt geänderte Gesetze", "",
            "Sortiert nach dem Datum der letzten Änderungsvorschrift laut Stand-Angabe. Automatisch erzeugt.", "",
            "| Datum | Gesetz | Titel | Stand |", "| --- | --- | --- | --- |"]
    for e in recent:
        stand = next((s["text"] for s in e["stand"] if s["typ"] == "Stand"), "")
        rows.append(f"| {e['letzte_aenderung']} | [{esc(e['jurabk'] or e['slug'])}](gesetze/{e['slug']}/) | {esc(e['titel'])} | {esc(stand)} |")
    (ROOT / "LETZTE-AENDERUNGEN.md").write_text("\n".join(rows) + "\n", encoding="utf-8")

    changed = any(result.values())
    if changed or args.initial:
        today = datetime.date.today().isoformat()
        entry = changelog_entry(today, result, by_slug, args.initial)
        path = ROOT / "CHANGELOG.md"
        head = "# Changelog\n\nWas sich wann im Spiegel geändert hat. Automatisch erzeugt.\n\n"
        rest = path.read_text(encoding="utf-8")[len(head):] if path.exists() else ""
        path.write_text(head + "\n".join(entry) + "\n" + rest, encoding="utf-8")

    summary = f"{len(result['geaendert'])} geändert, {len(result['neu'])} neu, {len(result['entfernt'])} entfernt"
    (ROOT / ".tmp").mkdir(exist_ok=True)
    (ROOT / ".tmp" / "summary.txt").write_text(summary + "\n", encoding="utf-8")
    print(f"{len(index)} Gesetze; {summary}; {len(failed)} Fehlschläge")


if __name__ == "__main__":
    main()
