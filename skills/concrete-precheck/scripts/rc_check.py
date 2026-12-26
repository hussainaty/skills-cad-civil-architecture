#!/usr/bin/env python3
"""Preliminary reinforced concrete sections to Eurocode 2 (EN 1992-1-1:2004, recommended values).

  bend    --b 250 --d 372 --M 132.9 --fck 25 [--As 1078] [--h 420] [--bt 250] [--hf 180]
  shear   --bw 250 --d 372 --V 115.5 --fck 25 --Asl 565 [--asw 339 --s 175] [--cot 2.5]
  column  --b 500 --h 500 --d1 46 --l0 3200 --N 4384 --M 42 [--M-other 0] --As 2513 --fck 30 [--phi-ef 2]

All loads are factored (ULS). Units: mm, mm2, MPa, kN, kNm; --asw in mm2 per metre. Common options: --fyk 500 --gc 1.5
--gs 1.15 --acc 1.0. Exit codes: 0 all given and passed, 1 a FAIL or steel not given, 2 usage error. Standard library only.
NOT a design: a licensed engineer and the national annex decide.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

ES = 200_000.0
K_LIMIT = 0.295          # x = 0.45 d: above this the steel may not yield first


def fctm(fck: float) -> float:
    return 0.30 * fck ** (2 / 3)


def bending(b, d, m_knm, fcd, fyd):
    """(K, z, As, x) for a singly reinforced rectangle or a flange in compression."""
    k = m_knm * 1e6 / (b * d * d * fcd)
    if k >= 0.5:
        return k, None, None, None
    z = d * 0.5 * (1 + math.sqrt(1 - 2 * k))
    return k, z, m_knm * 1e6 / (z * fyd), (d - z) * 2 / 0.8


def shear_concrete(bw, d, asl, fck, gc):
    """VRd,c in kN, no axial load."""
    k = min(1 + math.sqrt(200 / d), 2.0)
    rho = min(asl / (bw * d), 0.02)
    v = max(0.18 / gc * k * (100 * rho * fck) ** (1 / 3), 0.035 * k ** 1.5 * math.sqrt(fck))
    return v * bw * d / 1000


def shear_strut(bw, d, fck, fcd, cot):
    """VRd,max in kN for vertical stirrups, z = 0.9 d."""
    return bw * 0.9 * d * 0.6 * (1 - fck / 250) * fcd / (cot + 1 / cot) / 1000


def section(b, h, d1, as_total, fcd, fyd, x, strips=400):
    """(N kN, M kNm) for neutral axis depth x; half of the steel in each face.

    Uses the parabola-rectangle curve (3.1.7(1)). The simpler 0.8 x block gives up to 7 % more at high axial load.
    """
    top = 0.0035 if x <= h else 0.002 * x / (x - h * 3 / 7)      # whole section compressed: pivot at 3/7 h

    def concrete(y):
        e = min(max(top * (x - y) / x, 0) / 0.002, 1)
        return fcd * (1 - (1 - e) ** 2)
    n = m = 0.0
    for i in range(strips):
        y = (i + 0.5) * h / strips
        f = concrete(y) * b * h / strips
        n, m = n + f, m + f * (h / 2 - y)
    for y in (d1, h - d1):
        s = max(-fyd, min(fyd, top * (x - y) / x * ES)) - concrete(y)      # the bar replaces concrete already counted
        n, m = n + s * as_total / 2, m + s * as_total / 2 * (h / 2 - y)
    return n / 1000, m / 1e6


def moment_capacity(b, h, d1, as_total, fcd, fyd, n_ed):
    """MRd in kNm at the axial load n_ed (compression positive), or None when n_ed alone is too much."""
    lo, hi = h * 1e-4, h * 200
    if section(b, h, d1, as_total, fcd, fyd, hi)[0] < n_ed:
        return None
    for _ in range(60):
        mid = (lo + hi) / 2
        if section(b, h, d1, as_total, fcd, fyd, mid)[0] < n_ed:
            lo = mid
        else:
            hi = mid
    return max(section(b, h, d1, as_total, fcd, fyd, hi)[1], 0)


def column_moment(b, h, d1, l0, n_ed, m_big, m_other, as_total, fck, fcd, fyd, phi, unbraced=False):
    """(design moment kNm, details) by nominal curvature, EN 1992-1-1 5.8.3.1, 5.8.8, 5.2(9), 6.1(4)."""
    if abs(m_other) > abs(m_big):
        m_big, m_other = m_other, m_big
    if m_big < 0:
        m_big, m_other = -m_big, -m_other
    ac, lam = b * h, l0 / (h / math.sqrt(12))
    n = n_ed * 1000 / (ac * fcd)
    omega = as_total * fyd / (ac * fcd)
    a = 0.7 if phi is None else 1 / (1 + 0.2 * phi)
    imp = n_ed * l0 / 400 / 1000                                   # imperfection
    least = n_ed * max(h / 30, 20) / 1000
    # end moments in an S only help a braced column whose moments are real, not mostly imperfection (5.8.3.1(1))
    c = 0.7 if unbraced or m_big <= max(imp, least) else 1.7 - m_other / m_big
    limit = 20 * a * math.sqrt(1 + 2 * omega) * c / math.sqrt(n)
    first = m_big + imp
    e2 = 0.0
    if lam > limit:
        kr = min((1 + omega - n) / (1 + omega - 0.4), 1.0)
        kphi = max(1 + (0.35 + fck / 200 - lam / 150) * (2.0 if phi is None else phi), 1.0)
        e2 = max(kr, 0) * kphi * fyd / ES / (0.45 * (h - d1)) * l0 ** 2 / 10
    m2 = n_ed * e2 / 1000
    middle = first + m2 if unbraced else max(0.6 * m_big + 0.4 * m_other, 0.4 * m_big) + imp + m2
    return max(first, middle, m_other + imp + 0.5 * m2, least), {"lambda": lam, "limit": limit, "e2": e2, "n": n}


def run(a) -> list[tuple[str, str, str]]:
    fcd, fyd = a.acc * a.fck / a.gc, a.fyk / a.gs
    out = []

    def add(ok, name, text, bad="FAIL"):
        out.append(("PASS" if ok else bad, name, text))
    if a.cmd == "bend":
        k, z, need, x = bending(a.b, a.d, a.M, fcd, fyd)
        if k > K_LIMIT:
            out.append(("FAIL", "section", f"K = {k:.3f} is above {K_LIMIT}: make it deeper or design compression steel"))
            return out
        add(True, "section", f"K = {k:.4f}, z = {z:.0f} mm ({z / a.d:.3f} d), x = {x:.0f} mm")
        if a.hf:
            add(0.8 * x <= a.hf, "flange", f"stress block {0.8 * x:.0f} mm in a {a.hf:g} mm flange; if deeper, the web must be designed as a T")
        bt = a.bt or a.b
        least = max(0.26 * fctm(a.fck) / a.fyk, 0.0013) * bt * a.d
        out.append(("INFO", "steel-needed", f"{max(need, least):.0f} mm2 ({need:.0f} for the moment, at least {least:.0f} for cracking)"))
        if a.As:
            add(a.As >= max(need, least), "steel", f"{a.As:.0f} mm2 given")
            if a.h:
                web, wide = min(a.b, bt), max(a.b, bt)
                most = 0.04 * (web * a.h + (wide - web) * (a.hf or 0))
                add(a.As <= most, "steel-most", f"limit {most:.0f} mm2")
        else:
            out.append(("WARN", "steel", "not given, so not checked"))
    elif a.cmd == "shear":
        vc, vmax = shear_concrete(a.bw, a.d, a.Asl, a.fck, a.gc), shear_strut(a.bw, a.d, a.fck, fcd, a.cot)
        least = 0.08 * math.sqrt(a.fck) / a.fyk * a.bw * 1000
        add(a.V <= vmax, "strut", f"{a.V:.1f} of {vmax:.1f} kN crushes the concrete strut at cot {a.cot:g}")
        need = 0 if a.V <= vc else a.V * 1e6 / (0.9 * a.d * fyd * a.cot)
        out.append(("INFO", "concrete-alone", f"{vc:.1f} kN; " + ("no calculated stirrups, a beam still needs the minimum" if a.V <= vc else "stirrups must carry the whole shear")))
        out.append(("INFO", "stirrups-needed", f"{max(need, least):.0f} mm2/m ({need:.0f} for the shear, at least {least:.0f})"))
        if a.asw:
            add(a.asw >= max(need, least), "stirrups", f"{a.asw:.0f} mm2/m given")
        else:
            out.append(("WARN", "stirrups", "not given, so not checked"))
        if a.s:
            add(a.s <= 0.75 * a.d, "stirrup-spacing", f"{a.s:g} mm, at most {0.75 * a.d:.0f}")
        elif a.asw:
            out.append(("WARN", "stirrup-spacing", "not given, so not checked"))
    else:
        m, i = column_moment(a.b, a.h, a.d1, a.l0, a.N, a.M, a.M_other, a.As, a.fck, fcd, fyd, a.phi_ef, a.unbraced)
        out.append(("INFO", "slenderness", f"{i['lambda']:.1f} against {i['limit']:.1f}: " + (f"slender, extra eccentricity {i['e2']:.1f} mm" if i["lambda"] > i["limit"] else "short, no second-order moment")))
        out.append(("INFO", "design-moment", f"{m:.1f} kNm with imperfection, least eccentricity and second-order effects"))
        cap = moment_capacity(a.b, a.h, a.d1, a.As, fcd, fyd, a.N)
        if cap is None:
            out.append(("FAIL", "capacity", f"{a.N:.0f} kN is more than the section can carry even without a moment"))
        else:
            add(m <= cap, "capacity", f"{m:.1f} of {cap:.1f} kNm at {a.N:.0f} kN")
        least, most = max(0.10 * a.N * 1000 / fyd, 0.002 * a.b * a.h), 0.04 * a.b * a.h
        add(least <= a.As <= most, "steel", f"{a.As:.0f} mm2, allowed {least:.0f} to {most:.0f}")
        out.append(("INFO", "other-axis", "this is one direction; check the other one, and biaxial bending if both have moments"))
    return out


def positive(text: str) -> float:
    v = float(text)
    if not (0 < v < math.inf):
        raise argparse.ArgumentTypeError("must be above 0")
    return v


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--json", type=Path)
    sub = p.add_subparsers(dest="cmd", required=True)
    need = {"bend": ("b", "d", "M"), "shear": ("bw", "d", "V", "Asl"), "column": ("b", "h", "d1", "l0", "N", "As")}
    extra = {"bend": ("As", "h", "bt", "hf"), "shear": ("asw", "s"), "column": ()}
    for name in need:
        q = sub.add_parser(name)
        for n in need[name]:
            q.add_argument(f"--{n}", type=positive, required=True)
        for n in extra[name]:
            q.add_argument(f"--{n}", type=positive)
        q.add_argument("--fck", type=positive, required=True)
        for n, v in (("fyk", 500), ("gc", 1.5), ("gs", 1.15), ("acc", 1.0)):
            q.add_argument(f"--{n}", type=positive, default=v)
        if name == "shear":
            q.add_argument("--cot", type=positive, default=2.5)
        if name == "column":
            q.add_argument("--M", type=float, required=True, help="end moment with the larger size")
            q.add_argument("--M-other", type=float, help="other end; opposite sign when the column bends in an S. Left out: taken as equal")
            q.add_argument("--phi-ef", type=float, help="effective creep ratio; left out: 2.0 and A = 0.7")
            q.add_argument("--unbraced", action="store_true", help="the frame can sway")
    a = p.parse_args(argv)
    try:
        if a.fck > 50:
            raise ValueError("only concrete up to C50/60: higher strengths use other factors")
        if a.cmd == "shear" and not 1 <= a.cot <= 2.5:
            raise ValueError("--cot must be between 1 and 2.5")
        if a.cmd == "column":
            if not (math.isfinite(a.M) and (a.M_other is None or math.isfinite(a.M_other)) and (a.phi_ef is None or 0 <= a.phi_ef < 10)):
                raise ValueError("--M, --M-other and --phi-ef must be ordinary numbers")
            if a.d1 >= a.h / 2:
                raise ValueError("--d1 is the distance from the face to the bar centre")
            a.M_other = a.M if a.M_other is None else a.M_other
        rows = run(a)
    except ValueError as e:
        print(f"usage error: {e}", file=sys.stderr)
        return 2
    for st, name, text in rows:
        print(f"{st:4} {name:16} {text}")
    if a.json:
        try:
            a.json.write_text(json.dumps([dict(zip(("status", "check", "detail"), r)) for r in rows], indent=1), encoding="utf-8")
        except OSError as e:
            print(f"usage error: {e}", file=sys.stderr)
            return 2
    print("Preliminary check to EN 1992-1-1:2004 with recommended values. A licensed engineer must design and sign.")
    return int(any(r[0] in ("FAIL", "WARN") for r in rows))


if __name__ == "__main__":
    sys.exit(main())
