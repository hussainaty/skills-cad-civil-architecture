#!/usr/bin/env python3
"""Preliminary beam and column checks. NOT a design: a licensed engineer must check and sign.

  beam   --support simple|cantilever --span 6 [--udl 5] [--point 10@3 ...]
         section: --rect 200x400 | --I-mm4 X --W-mm3 Y --Av-mm2 Z
         material: --E-gpa 200 --fy-mpa 275 [--gamma 1.1] [--limit 360]
  column --length 3.5 --k 1.0 --load 400 [--timber [--beta-c 0.2]]  section + material as above (--A-mm2 for user sections)

Units: kN, kN/m, m, mm, MPa, GPa. Loads are factored for strength and unfactored for deflection
unless --service-udl / --service-factor is given. Exit codes: 0 all PASS, 1 a FAIL, 2 usage error.
Standard library only.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

N = 2000          # integration segments


def rect(b_mm: float, h_mm: float) -> dict:
    return {"I": b_mm * h_mm ** 3 / 12, "W": b_mm * h_mm ** 2 / 6, "Av": b_mm * h_mm * 2 / 3 * 1.0, "A": b_mm * h_mm,
            "label": f"rectangle {b_mm:g}x{h_mm:g} mm"}


def beam_response(support: str, span: float, udl: float, points: list[tuple[float, float]]):
    """Shear V (kN), moment M (kNm) and curvature integration on N+1 stations. Sagging moment positive."""
    xs = [span * i / N for i in range(N + 1)]
    for p, a in points:
        if not 0 <= a <= span:
            raise ValueError(f"point load at {a} m is outside the span")
    if support == "simple":
        total = udl * span + sum(p for p, _ in points)
        rb = (udl * span * span / 2 + sum(p * a for p, a in points)) / span
        ra = total - rb

        def V(x):
            return ra - udl * x - sum(p for p, a in points if a < x)

        def M(x):
            return ra * x - udl * x * x / 2 - sum(p * (x - a) for p, a in points if a < x)
        reactions = {"left_kN": ra, "right_kN": rb}
    elif support == "cantilever":                      # fixed at x=0, free at x=span
        def V(x):
            return udl * (span - x) + sum(p for p, a in points if a >= x)

        def M(x):
            return -(udl * (span - x) ** 2 / 2 + sum(p * (a - x) for p, a in points if a >= x))
        reactions = {"fixed_kN": V(0), "fixed_kNm": -M(0)}
    else:
        raise ValueError("support must be simple or cantilever")
    return xs, [V(x) for x in xs], [M(x) for x in xs], reactions


def deflections(support: str, xs: list[float], ms: list[float], EI_kNm2: float) -> list[float]:
    """y'' = M/EI integrated twice (trapezoid); boundary conditions by support type. Downward negative."""
    h = xs[1] - xs[0]
    k = [m / EI_kNm2 for m in ms]
    slope = [0.0]
    for i in range(1, len(xs)):
        slope.append(slope[-1] + (k[i - 1] + k[i]) * h / 2)
    y = [0.0]
    for i in range(1, len(xs)):
        y.append(y[-1] + (slope[i - 1] + slope[i]) * h / 2)
    if support == "simple":                         # y(0)=0 and y(L)=0: remove the straight line
        c = y[-1] / xs[-1]
        y = [yi - c * x for yi, x in zip(y, xs)]
    return y                                        # cantilever: y(0)=0, y'(0)=0 already


def beam(args) -> list[dict]:
    sec = section(args)
    if "W" not in sec or "Av" not in sec:
        raise ValueError("a beam with its own section properties needs --W-mm3 (bending) and --Av-mm2 (shear)")
    points = []
    for s in args.point:
        p, _, a = s.partition("@")
        points.append((float(p), float(a)))
    xs, vs, ms, reactions = beam_response(args.support, args.span, args.udl, points)
    E = args.E_gpa * 1e6                      # kN/m2
    EI = E * sec["I"] * 1e-12                 # mm4 -> m4
    sf = args.service_factor
    service_points = [(p * sf, a) for p, a in points]
    service_udl = args.service_udl if args.service_udl is not None else args.udl * sf
    _, _, ms_service, _ = beam_response(args.support, args.span, service_udl, service_points)
    ys = deflections(args.support, xs, ms_service, EI)
    m_max = max(abs(m) for m in ms)
    v_max = max(abs(v) for v in vs)
    d_max = max(abs(y) for y in ys) * 1000    # mm
    x_m = xs[max(range(len(ms)), key=lambda i: abs(ms[i]))]
    sigma = m_max * 1e6 / sec["W"]            # kNm -> Nmm, / mm3 = MPa
    tau = v_max * 1e3 / sec["Av"]
    f_b = args.fy_mpa / args.gamma
    f_v = args.fy_mpa / math.sqrt(3) / args.gamma if args.shear_mpa is None else args.shear_mpa
    eff_span = args.span * (2 if args.support == "cantilever" else 1)    # cantilevers: limit on 2L
    d_allow = eff_span * 1000 / args.limit
    res = [
        {"id": "bending", "value": f"M = {m_max:.2f} kNm at x = {x_m:.2f} m; stress {sigma:.1f} MPa vs {f_b:.1f} MPa",
         "ratio": sigma / f_b},
        {"id": "shear", "value": f"V = {v_max:.2f} kN; stress {tau:.1f} MPa vs {f_v:.1f} MPa", "ratio": tau / f_v},
        {"id": "deflection", "value": f"{d_max:.1f} mm vs limit {'2L' if args.support == 'cantilever' else 'L'}/{args.limit:g} = {d_allow:.1f} mm",
         "ratio": d_max / d_allow},
    ]
    for r in res:
        r["status"] = "PASS" if r["ratio"] <= 1.0 else "FAIL"
    res.append({"id": "reactions", "status": "INFO", "ratio": 0.0,
                "value": ", ".join(f"{k} {v:.2f}" for k, v in reactions.items()) + f"; section {sec['label']}"})
    return res


def column(args) -> list[dict]:
    sec = section(args)
    if "A" not in sec:
        raise ValueError("--A-mm2 is required for a user-defined column section")
    if args.rect:                             # a free column buckles about its weak axis, whichever way it was typed
        b, h = sorted(float(x) for x in args.rect.lower().split("x"))
        sec["I"] = h * b ** 3 / 12
    if args.timber and (args.E_gpa > 20 or args.fy_mpa > 100):
        raise ValueError("--timber needs the timber's own values: E0.05 in --E-gpa and fc,0,k in --fy-mpa (the defaults are steel)")
    E = args.E_gpa * 1e3                      # MPa
    le = args.k * args.length * 1000          # mm
    r = math.sqrt(sec["I"] / sec["A"])
    lam = le / r
    p_cr = math.pi ** 2 * E * sec["I"] / le ** 2 / 1e3              # kN
    p_y = args.fy_mpa * sec["A"] / 1e3                                # kN
    # Perry-Robertson style interaction: EN 1993-1-1 6.3.1 curve b (alpha 0.34), or EN 1995-1-1 6.3.2 for timber
    lam_bar = math.sqrt(p_y / p_cr)
    alpha, plateau = (args.beta_c, 0.3) if args.timber else (0.34, 0.2)
    phi = 0.5 * (1 + alpha * (lam_bar - plateau) + lam_bar ** 2)
    chi = min(1.0, 1 / (phi + math.sqrt(max(phi ** 2 - lam_bar ** 2, 0))))
    n_rd = chi * p_y / args.gamma
    curve = f"timber beta_c {alpha:g}" if args.timber else "steel curve b"
    res = [
        {"id": "buckling", "value": f"N = {args.load:.1f} kN vs {n_rd:.1f} kN (chi {chi:.3f}, Euler {p_cr:.0f} kN, {curve})",
         "ratio": args.load / n_rd},
        {"id": "slenderness", "value": f"KL/r = {lam:.0f}", "ratio": lam / args.max_slenderness},
    ]
    for r_ in res:
        r_["status"] = "PASS" if r_["ratio"] <= 1.0 else "FAIL"
    if not args.timber and args.E_gpa < 20:
        res.append({"id": "material", "status": "WARN", "ratio": 0.0, "value":
                    f"E = {args.E_gpa:g} GPa looks like timber, but this is the steel curve and can overstate the capacity: "
                    "use --timber with the 5th-percentile modulus E0.05"})
    return res


def section(args) -> dict:
    if args.rect:
        b, _, h = args.rect.lower().partition("x")
        return rect(float(b), float(h))
    if args.I_mm4 and (args.W_mm3 or args.A_mm2):          # only what was given: a missing property is never "infinite"
        given = {"I": args.I_mm4, "W": args.W_mm3, "Av": args.Av_mm2, "A": args.A_mm2}
        return {k: v for k, v in given.items() if v} | {"label": "user section"}
    raise ValueError("give --rect BxH or --I-mm4 with --W-mm3 and --Av-mm2 (beam) or --A-mm2 (column)")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--json", type=Path)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("beam", "column"):
        p = sub.add_parser(name)
        p.add_argument("--rect"); p.add_argument("--I-mm4", type=float); p.add_argument("--W-mm3", type=float)
        p.add_argument("--Av-mm2", type=float); p.add_argument("--A-mm2", type=float)
        p.add_argument("--E-gpa", type=float, default=200.0); p.add_argument("--fy-mpa", type=float, default=275.0)
        p.add_argument("--gamma", type=float, default=1.0)
    b = sub.choices["beam"]
    b.add_argument("--support", choices=["simple", "cantilever"], default="simple")
    b.add_argument("--span", type=float, required=True); b.add_argument("--udl", type=float, default=0.0)
    b.add_argument("--point", action="append", default=[], metavar="KN@M")
    b.add_argument("--limit", type=float, default=360.0, help="deflection limit L/limit (cantilever: 2L/limit)")
    b.add_argument("--shear-mpa", type=float, help="allowable shear stress (default fy/sqrt(3)/gamma)")
    b.add_argument("--service-udl", type=float); b.add_argument("--service-factor", type=float, default=1.0)
    c = sub.choices["column"]
    c.add_argument("--length", type=float, required=True); c.add_argument("--k", type=float, default=1.0)
    c.add_argument("--load", type=float, required=True); c.add_argument("--max-slenderness", type=float, default=200.0)
    c.add_argument("--timber", action="store_true", help="EN 1995-1-1 6.3.2: give fc,0,k in --fy-mpa, E0.05 in --E-gpa and gammaM/kmod in --gamma")
    c.add_argument("--beta-c", type=float, default=0.2, help="with --timber: 0.2 solid timber, 0.1 glulam or LVL")
    a = ap.parse_args(argv)
    try:
        res = beam(a) if a.cmd == "beam" else column(a)
    except ValueError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    for r in res:
        ratio = f"{r['ratio']:.2f}" if r["status"] in ("PASS", "FAIL") else "    "
        print(f"{r['status']:<5} {r['id']:<12} {ratio:>5}  {r['value']}")
    print("PRELIMINARY CHECK ONLY - not a design; a licensed engineer must verify loads, codes and connections.")
    if a.json:
        a.json.write_text(json.dumps(res, indent=2), encoding="utf-8")
    return 1 if any(r["status"] == "FAIL" for r in res) else 0


if __name__ == "__main__":
    sys.exit(main())
