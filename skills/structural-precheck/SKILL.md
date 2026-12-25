---
name: structural-precheck
description: Preliminary structural numbers for simple members - beams (simply supported or cantilever, uniform and point loads) give reactions, maximum moment and shear, bending and shear stress, and deflection against a span/limit ratio; columns give Euler load, buckling resistance and slenderness - each as PASS or FAIL with the utilisation ratio. Use for early sizing of a joist, lintel, shelf, steel beam or post, to sanity-check a hand or AI calculation, or before handing a design to an engineer. Never as the final design.
metadata:
  short-description: Beam and column sizing check (preliminary)
---

# Structural precheck

Gives the governing numbers for a single member so a size can be chosen or rejected early. It is a
**preliminary check, not a design**: loads, load combinations, connections, lateral-torsional buckling,
local buckling, vibration, fire and the local code are not covered, and a licensed engineer must verify
anything that will be built. Say this to the user every time. Standard library only.

## Run

```
python scripts/precheck.py beam --support simple --span 6 --udl 8 --point 20@2.5 --rect 200x400 --E-gpa 11 --fy-mpa 24 --gamma 1.3 --shear-mpa 4
python scripts/precheck.py beam --span 6 --udl 12 --I-mm4 83.56e6 --W-mm3 628e3 --Av-mm2 2570 --fy-mpa 275 --gamma 1.0
python scripts/precheck.py column --length 3.5 --k 1.0 --load 400 --I-mm4 14.2e6 --A-mm2 5380 --fy-mpa 275
```

- **Units:** kN, kN/m, m for loads and spans; mm, MPa, GPa for sections and materials. `--point 20@2.5` is 20 kN at
  2.5 m from the left support (cantilever: from the fixed end).
- **Section:** `--rect BxH` (timber, concrete, solid bars), or the properties from the steel maker's table (`--I-mm4`,
  `--W-mm3` plastic or elastic as the code requires, `--Av-mm2` shear area, `--A-mm2` for columns; a beam needs both `--W-mm3` and `--Av-mm2`). Copy them from the
  table the user gives; do not recall section tables from memory.
- **Strength vs deflection:** strength uses the loads given (factor them first); deflection uses `--service-udl` or the
  loads times `--service-factor` (default 1.0). `--limit 360` checks L/360 (cantilever 2L/360).
- **Column:** buckling uses the EN 1993-1-1 6.3.1 curve b (alpha 0.34) on the given steel, with `--gamma`, and
  slenderness KL/r against `--max-slenderness` (200). `--rect` always uses the weak axis; give `--I-mm4` about the weak
  axis too, unless that direction is braced.
- **Timber column:** add `--timber` (EN 1995-1-1 6.3.2) with the characteristic strength fc,0,k in
  `--fy-mpa`, the 5th-percentile modulus E0.05 in `--E-gpa` (7.4 for C24, not the mean 11) and gammaM/kmod in `--gamma`.
  Leave `--beta-c` alone for solid timber (0.2); only glulam and LVL use `--beta-c 0.1`.
  The steel curve with the mean modulus overstates a slender timber post by a third; the script warns when E is below 20 GPa.
- **Exit codes:** 0 all PASS, 1 any FAIL, 2 usage error. `--json out.json` before the command saves results.

## How to use the result

1. Write down the load assumptions (dead, live, factors) and get the user to confirm them before running.
2. Report each ratio: above 1.00 fails. Say which check governs (often deflection for timber, bending for steel).
3. For a timber or concrete beam, pass the material's design strength in `--fy-mpa` and allowable shear in `--shear-mpa`; the
   steel defaults (fy/sqrt 3) do not apply.
4. End with the preliminary-check sentence the script prints.

## Measured

- **Unit tests** (`tests/`, 13): the numerical solver matches the closed-form moment and deflection for a simply
  supported beam with UDL and centre load and a cantilever with UDL and tip load (within 0.5 %), reactions, a timber
  joist passing and failing, deflection governing, column buckling (weak axis, steel and timber) and slenderness, missing properties, usage errors.
- **Lift** (`evals/post-and-beam`, 2026-12-25): measured with `skill-eval` on Linux, haiku, 6 runs per arm: no gain in the numbers. Without the skill 6 of 6 got both right; with it 5 of 6, because one run used the glulam factor for solid timber (the instructions are clearer now). The skill's only gain is that all 6 of its answers said an engineer must verify the design, against 0 of 6 without.
