#!/usr/bin/env python3
"""Genera feeds RSS 2.0 a partir de páginas web listadas en feeds.yml."""
import argparse
import html
import re
import sys
import time
from datetime import datetime
from pathlib import Path
from urllib.parse import urljoin
from zoneinfo import ZoneInfo

import requests
import yaml
from bs4 import BeautifulSoup
from feedgen.feed import FeedGenerator

UA = ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/124.0 Safari/537.36")
DATE_RE = re.compile(r"(\d{1,2})/(\d{1,2})/(\d{4})(?:\s*[-–]\s*(\d{1,2}):(\d{2}))?")
TIME_RE = re.compile(r"\d{1,2}:\d{2}")


def fetch(url, retries=3):
    last = None
    for i in range(retries):
        try:
            r = requests.get(url, headers={"User-Agent": UA, "Accept-Language": "es,en;q=0.8"}, timeout=30)
            r.raise_for_status()
            r.encoding = r.encoding or r.apparent_encoding
            return r.text
        except requests.RequestException as e:
            last = e
            time.sleep(2 * (i + 1))
    raise RuntimeError(f"No se pudo descargar {url}: {last}")


def parse_date(candidates, tz):
    """Elige, entre los elementos candidatos, el que lleve hora; si no, el primero."""
    if not candidates:
        return None
    ordered = sorted(candidates, key=lambda e: 0 if TIME_RE.search(e.get_text(" ", strip=True)) else 1)
    for el in ordered:
        attr = el.get("datetime")
        if attr:
            try:
                d = datetime.fromisoformat(attr.strip().replace("Z", "+00:00"))
                return d if d.tzinfo else d.replace(tzinfo=tz)
            except ValueError:
                pass
        m = DATE_RE.search(el.get_text(" ", strip=True))
        if m:
            day, mon, year, hh, mm = m.groups()
            try:
                return datetime(int(year), int(mon), int(day), int(hh or 0), int(mm or 0), tzinfo=tz)
            except ValueError:
                continue
    return None


def find_items(soup, sel):
    items = soup.select(sel["item"]) if sel.get("item") else []
    items = [i for i in items if i.select_one(sel["title"])]
    if items:
        return items, "selector"
    # Modo automático: desde cada título se sube mientras el contenedor siga teniendo un único título
    found, seen = [], set()
    for a in soup.select(sel["title"]):
        container, node = a, a.parent
        for _ in range(6):
            if node is None or node.name in ("body", "html") or len(node.select(sel["title"])) > 1:
                break
            container, node = node, node.parent
        if id(container) not in seen:
            seen.add(id(container))
            found.append(container)
    return found, "auto"


def build_entries(html_text, cfg, base_url, tz, limit):
    sel = cfg["selectors"]
    soup = BeautifulSoup(html_text, "lxml")
    items, mode = find_items(soup, sel)
    entries, seen = [], set()
    for it in items:
        a = it.select_one(sel["title"])
        if a is None:
            continue
        link = a if a.name == "a" else a.find("a")
        href = link.get("href") if link else None
        if not href:
            continue
        url = urljoin(base_url, href)
        if url in seen:
            continue
        seen.add(url)
        title = a.get_text(" ", strip=True)
        if not title:
            continue
        date = parse_date(it.select(sel["date"]), tz) if sel.get("date") else None
        summary = ""
        if sel.get("summary"):
            s = it.select_one(sel["summary"])
            if s:
                summary = s.get_text(" ", strip=True)
        img = ""
        if sel.get("image"):
            im = it.select_one(sel["image"])
            if im and im.get("src"):
                img = urljoin(base_url, im["src"])
        entries.append({"title": title, "url": url, "date": date, "summary": summary, "image": img})
        if len(entries) >= limit:
            break
    return entries, mode, len(items)


def write_feed(cfg, entries, out_dir):
    fg = FeedGenerator()
    fg.id(cfg["url"])
    fg.title(cfg["title"])
    fg.link(href=cfg["url"], rel="alternate")
    fg.description(f"Feed generado automáticamente a partir de {cfg['url']}")
    fg.language(cfg.get("language", "es"))
    for e in entries:
        fe = fg.add_entry(order="append")
        fe.id(e["url"])          # guid estable = URL
        fe.guid(e["url"], permalink=True)
        fe.title(e["title"])
        fe.link(href=e["url"])
        body = ""
        if e["image"]:
            body += f'<p><img src="{html.escape(e["image"])}" alt=""></p>'
        if e["summary"]:
            body += f"<p>{html.escape(e['summary'])}</p>"
        fe.description(body or html.escape(e["title"]))
        if e["date"]:
            fe.pubDate(e["date"])
    path = out_dir / f"{cfg['name']}.xml"
    fg.rss_file(str(path), pretty=True)
    return path


def write_index(out_dir, cfgs):
    rows = "\n".join(
        f'<li><a href="{c["name"]}.xml">{html.escape(c["title"])}</a> '
        f'<small>(origen: {html.escape(c["url"])})</small></li>' for c in cfgs)
    (out_dir / "index.html").write_text(
        "<!doctype html><meta charset=utf-8><title>Feeds</title><h1>Feeds</h1><ul>"
        + rows + "</ul>", encoding="utf-8")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default="feeds.yml")
    ap.add_argument("--out", default="site")
    ap.add_argument("--debug-dir", default="debug")
    ap.add_argument("--html", help="usar este HTML local en lugar de descargar (pruebas)")
    ap.add_argument("--only", help="procesar solo el feed con este name")
    args = ap.parse_args()

    conf = yaml.safe_load(Path(args.config).read_text(encoding="utf-8"))
    tz = ZoneInfo(conf.get("timezone", "UTC"))
    limit = int(conf.get("limit", 30))
    out = Path(args.out); out.mkdir(parents=True, exist_ok=True)
    dbg = Path(args.debug_dir)

    cfgs = [f for f in conf["feeds"] if not args.only or f["name"] == args.only]
    failed = False
    for cfg in cfgs:
        try:
            text = Path(args.html).read_text(encoding="utf-8") if args.html else fetch(cfg["url"])
            entries, mode, n_items = build_entries(text, cfg, cfg["url"], tz, limit)
            print(f"[{cfg['name']}] contenedores={n_items} (modo {mode}) items={len(entries)}")
            if not entries:
                dbg.mkdir(exist_ok=True)
                (dbg / f"{cfg['name']}.html").write_text(text, encoding="utf-8")
                print(f"[{cfg['name']}] ERROR: 0 items. HTML guardado en {dbg}/ para ajustar selectores.", file=sys.stderr)
                failed = True
                continue
            sin_fecha = sum(1 for e in entries if not e["date"])
            if sin_fecha:
                print(f"[{cfg['name']}] aviso: {sin_fecha} items sin fecha")
            print(f"[{cfg['name']}] escrito {write_feed(cfg, entries, out)}")
        except Exception as ex:  # noqa: BLE001
            print(f"[{cfg['name']}] ERROR: {ex}", file=sys.stderr)
            failed = True
    write_index(out, cfgs)
    # Si algo falla salimos con error: el workflow no despliega y se conservan los feeds anteriores
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
