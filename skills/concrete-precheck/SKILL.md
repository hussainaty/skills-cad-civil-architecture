---
name: concrete-precheck
description: Preliminary reinforced concrete numbers to Eurocode 2 - tension steel for a beam or slab strip, shear with and without stirrups, the concrete strut limit, minimum and maximum steel, and a rectangular column with imperfection, slenderness and second-order moment - each as PASS or FAIL. Use for early sizing of a concrete beam, slab or column, to check drawn bars and stirrups, or to check a hand or AI calculation. Never the final design. For steel and timber members use structural-precheck.
metadata:
  short-description: Reinforced concrete beam and column check (preliminary)
---

# Concrete precheck

EN 1992-1-1:2004 with the recommended values, normal concrete up to C50/60. It is a **preliminary check, not a design**: a licensed
engineer and the national annex decide. Say this to the user every time. Standard library only.

## Run

```
python scripts/rc_check.py bend   --b 300 --d 450 --M 210 --fck 30 --As 1256 --h 500
python scripts/rc_check.py shear  --bw 300 --d 450 --V 240 --fck 30 --Asl 1256 --asw 402 --s 250
python scripts/rc_check.py column --b 300 --h 300 --d1 45 --l0 4500 --N 1100 --M 40 --As 804 --fck 30 --phi-ef 2
```

- **Units:** mm, mm2, MPa, kN, kNm; `--asw` is stirrup area (all legs) per metre. All loads are **factored**: get the user to
  confirm loads and factors before running. Moments and shears come from the user's analysis or `structural-precheck`.
- **Factors:** `--gc 1.5 --gs 1.15 --acc 1.0 --fyk 500`. Some countries use 0.85 for `--acc`; ask which annex applies.
- **bend:** `--b` is the compression width: the flange for a span moment, the web at a support. Add `--hf` (flange depth) and
  `--bt` (width of the tension side, the web in a span) for T-beams. K above 0.295 fails: deeper section or compression steel. A slab strip is `--b 1000`.
- **shear:** `--V` at distance d from the support. Once the concrete alone is not enough, stirrups carry the **whole** shear.
  `--cot 2.5` needs the fewest stirrups; if the strut fails, try a smaller value down to 1.
- **column:** `--l0` is the effective length; `--d1` is face to bar centre; `--As` is all bars, half in each of the two faces.
  Give `--M-other` with the opposite sign when the column bends in an S, and `--unbraced` when the frame can sway. Run each direction, and check biaxial bending apart.
- **Exit codes:** 0 everything given and passed, 1 a FAIL or steel that was not given (WARN: sized, not checked), 2 usage error. `--json out.json` goes before the command.

Not covered: deflection, cracking, punching, anchorage and laps, fire, cover, earthquakes, load combinations, doubly reinforced sections.

## Source

The formulas are those of EN 1992-1-1. The tests use solved numbers from *Eurocode 2: Background & Applications, Design of Concrete
Buildings, Worked examples*, JRC report EUR 26566 EN (European Union, 2014; reproduction authorised with acknowledgement). Its column
example is not used as an answer: its second-order eccentricity (14 mm) follows from 0.25 d where the code has 0.45 d (7.8 mm), so the
column is tested against separate calculations.

## Measured

- **Unit tests** (`tests/`, 22): bending steel, shear and strut values from the JRC report, force balance, minimum and maximum steel, a column against a second
  model (stress block) and by hand, slenderness, S-shaped and swaying columns, steel that was not given, usage errors.
- **Lift** (`evals/frame`, 2026-12-26, haiku, 6 runs per arm): **no difference in the numbers**: 6 of 6 right both ways, column included.
  With the skill all 6 told the reader that an engineer must check it, against 2 of 6 without. What it adds is the same tested calculation every time.
