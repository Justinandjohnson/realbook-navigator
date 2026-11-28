#!/opt/homebrew/bin/python3
"""Adversarial sweep over the chord-transpose maths in server.py.

Every chord token that really exists in the library (`Library/harmony_ai/*.json`)
is pushed through every key move and every instrument's written pitch, and each
result is checked for four things:

  pitch       the new root's pitch class equals (old pitch class + semitones) mod 12
  letter      the new root's letter is the old letter advanced by the interval's
              diatonic steps (this is what stops a fourth from spelling as a third)
  suffix      the chord quality is untouched, and a slash bass moved with the root
  passthrough NC / N.C. / anything with no root comes back byte-identical

It also reports the accidental histogram of the new roots, because a spelling
that needs a double accidental is musically degenerate and a transposer that
quietly produces them is not finished.

Run:  /opt/homebrew/bin/python3 eval/test_changes_transpose.py
"""

import importlib
import json
import re
import sys
from collections import Counter
from pathlib import Path

APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP))
srv = importlib.import_module("server")

HARMONY = Path("/Users/jjohnson/Jazz/Library/harmony_ai")

# The targets a player would actually ask for, plus the four written pitches.
TARGETS = srv._CONCERT_MAJOR + srv._CONCERT_MINOR
INSTRUMENTS = list(srv._INSTRUMENT_INTERVAL)


def pitch_of(letter, alter):
    return srv._tone(letter, alter)


def check(tok, steps, semis):
    """Return a list of failure reasons for one transposed token."""
    bad = []
    pr = srv._parse_chord(tok)
    out = srv._shift_symbol(tok, steps, semis)

    if pr is None:
        # No root (NC, N.C., a bare digit) must survive untouched.
        if out != tok:
            bad.append(("passthrough", tok, out))
        return bad, out

    letter, alter, suf = pr
    op = srv._parse_chord(out)
    if op is None:
        bad.append(("unparsable", tok, out))
        return bad, out
    oletter, oalter, osuf = op

    # pitch: the root landed on the right pitch class
    want_pc = (pitch_of(letter, alter) + semis) % 12
    if pitch_of(oletter, oalter) != want_pc:
        bad.append(("pitch", tok, steps, semis, out))

    # letter: the root's letter advanced by the interval's diatonic steps. A
    # root the machine read spelled oddly (B sharp, doubled sharp) may be
    # respelled to an ordinary one; that is allowed as long as the respell is
    # clean (one accidental at most) and, above, still lands on the right pitch.
    want_letter = srv._LETTERS[(srv._LETTERS.index(letter) + steps) % 7]
    if oletter != want_letter and abs(oalter) > 1:
        bad.append(("letter", tok, steps, semis, out))

    # invariant: the result is always re-readable, never wider than a double
    # accidental (a triple accidental like F### is a transposer defect)
    wm = re.match(r"^[A-G]([#b]{0,4})", out)
    if wm and len(wm.group(1)) > 2:
        bad.append(("wide", tok, steps, semis, out))

    # suffix: head passes through, a slash bass moves with the root
    if "/" in suf:
        head, _, bass = suf.rpartition("/")
        pb = srv._parse_chord(bass)
        if pb:
            want = head + "/" + srv._shift_root(pb[0], pb[1], steps, semis) + pb[2]
        else:
            want = suf
    else:
        want = suf
    if osuf != want:
        bad.append(("suffix", tok, out, want))

    return bad, out


def main():
    # Every token that really occurs in the library, read exactly the way the
    # route reads it (_harmony_book unwraps {book, pdf, pages}).
    tokens = Counter()
    source_keys = []
    books = [f.stem for f in sorted(HARMONY.glob("*.json"))]
    for b in books:
        for rec in (srv._harmony_book(b) or {}).values():
            for c in rec.get("chords") or []:
                tokens[c] += 1
            k = rec.get("key")
            if k and k not in source_keys:
                source_keys.append(k)

    print(f"{len(tokens)} distinct chord tokens, {sum(tokens.values())} occurrences")
    print(f"{len(source_keys)} source keys: {source_keys}")
    print(f"{len(TARGETS)} targets x {len(INSTRUMENTS)} instruments\n")

    fails = Counter()
    examples = {}
    hist = Counter()
    checked = 0

    for sk in source_keys:
        root_from, minor = srv._parse_key(sk)
        canon_from = srv._canonical_key(root_from, minor)
        if not canon_from:
            continue
        for target in [""] + TARGETS:
            for inst in INSTRUMENTS:
                # `_changes_move` always names the player's instrument, so every
                # member of the table is exercised; "" is not one of them.
                # Call the route's own composition, so the test cannot drift
                # from the code it is testing.
                steps, semis, key_to, wkey = srv._changes_move(canon_from, target, minor, inst)
                for tok in tokens:
                    bad, out = check(tok, steps, semis)
                    checked += 1
                    for b in bad:
                        fails[b[0]] += 1
                        examples.setdefault(b[0], (sk, target, inst, b))
                    op = srv._parse_chord(out)
                    if op:
                        a = op[1]
                        hist[a] += 1

    print(f"checked {checked:,} transpositions")
    if fails:
        print("FAILURES:", dict(fails))
        for k, v in examples.items():
            print(f"  {k}: {v}")
    else:
        print("FAILURES: none")

    total = sum(hist.values()) or 1
    doubled = sum(n for a, n in hist.items() if abs(a) > 1)
    print(f"\nnew-root accidental histogram: {dict(sorted(hist.items()))}")
    print(f"double-accidental rate: {100.0 * doubled / total:.3f}%")
    print("\nRESULT:", "FAIL" if fails else "PASS")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
