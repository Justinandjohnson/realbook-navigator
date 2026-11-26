#!/opt/homebrew/bin/python3
"""Prove the irealb encoder against the vendor's own published playlists.

This is TEST EVIDENCE, not app code, and it is never shipped. It reads the
vendor playlists the research pass already saved on disk and asks one question:
does :mod:`chartexport.irealb`'s wire machinery reproduce, byte for byte, what
the vendor app wrote?

The vendor's plain chart strings come from ``decoded-playlists.json`` (produced
by the research pass with an independent decoder); the vendor's encoded URLs
come from ``main-playlists.html``. The two are paired in playlist order, so the
pairing never depends on the encoder under test.

Run:  /opt/homebrew/bin/python3 eval/chart_editor_format_probe.py
"""
from __future__ import annotations

import json
import re
import sys
import urllib.parse
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))

from chartexport import irealb  # noqa: E402

RESEARCH = Path.home() / "Documents" / "irealpro-research"
PLAYLISTS = RESEARCH / "main-playlists.html"
DECODED = RESEARCH / "decoded-playlists.json"

# Tokens that can only appear in an OBFUSCATED string. Their presence in the
# fixture's "plain" chart is proof the fixture itself is wrong for that chart.
_ARTIFACTS = ("XyQ", "QyX", "Kcl", "lcK", "Qy7", "X7G", "yXQ")


def vendor_percent(vendor_body):
    """The vendor body with its raw non-ASCII re-encoded, nothing else changed."""
    out = []
    i = 0
    while i < len(vendor_body):
        ch = vendor_body[i]
        if ch == "%":
            out.append(vendor_body[i:i + 3])
            i += 3
        elif ord(ch) < 128:
            out.append(ch)
            i += 1
        else:
            out.append(irealb.percent_encode(ch))
            i += 1
    return "".join(out)


def main():
    if not (PLAYLISTS.exists() and DECODED.exists()):
        print("SKIP: the research fixtures are not on disk")
        return 0
    html = PLAYLISTS.read_text(encoding="utf-8", errors="replace")
    urls = re.findall(r"irealb://[^\"'<>\s]+", html)
    fixture = json.loads(DECODED.read_text())
    by_pl = defaultdict(list)
    for e in fixture:
        by_pl[e["pl"]].append(e)

    pairs = []
    pct_ok = 0
    nonascii_urls = 0
    for url in urls:
        body = url[len("irealb://"):]
        dec = urllib.parse.unquote(body)
        if irealb.percent_encode(dec) == body:
            pct_ok += 1
        elif irealb.percent_encode(dec) == vendor_percent(body):
            nonascii_urls += 1
        fields = dec.split("=")
        seq = by_pl.get(fields[-1], [])
        songs = [(fields[k - 6], fields[k]) for k, f in enumerate(fields)
                 if f.startswith(irealb.SENTINEL)]
        for i, (title, music) in enumerate(songs):
            if i < len(seq):
                pairs.append((title, seq[i]["chart"], music))

    ok = sum(1 for _t, plain, music in pairs if irealb.wrap_plain(plain) == music)
    residual = [(t, p) for t, p, music in pairs if irealb.wrap_plain(p) != music]
    artifact = [(t, p) for t, p in residual if any(a in p for a in _ARTIFACTS)]

    print(f"vendor playlists parsed            : {len(urls)}")
    print(f"percent encoder byte-identical     : {pct_ok}/{len(urls)} "
          f"(+{nonascii_urls} where the vendor page carries raw non-ASCII bytes)")
    print(f"vendor charts paired               : {len(pairs)}")
    print(f"music field byte-identical         : {ok}/{len(pairs)} "
          f"({100.0 * ok / len(pairs):.1f}%)")
    print(f"residual charts                    : {len(residual)}")
    print(f"  of which the vendor plain text carries leftover obfuscation "
          f"tokens (impossible in a plain chart): {len(artifact)}")
    for t, p in residual:
        tag = "fixture-plain-carrying-obfuscation" if any(a in p for a in _ARTIFACTS) \
            else "vendor plain"
        print(f"    - {t}  [{tag}]")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
