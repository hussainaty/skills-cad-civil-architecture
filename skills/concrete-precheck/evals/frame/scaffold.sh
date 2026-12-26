#!/usr/bin/env bash
set -e
mkdir -p "$(dirname 'frame.md')"
cat > 'frame.md' <<'EOF_X'
# Frame, axis 3

Eurocode 2 (EN 1992-1-1:2004, recommended values, alpha_cc = 1.0). Concrete C30/37, steel fyk 500 MPa. gamma_c 1.5, gamma_s 1.15. All loads are factored.

- Beam: 300 x 500 mm, effective depth 450 mm. Moment 210 kNm. Shear at distance d from the support 240 kN.
  Drawn: 4 bars of 20 mm (1256 mm2) in tension, stirrups 402 mm2 per metre at 250 mm. Use cot theta = 2.5 and z = 0.9 d for shear.
- Column: 300 x 300 mm, bar centres 45 mm from the face, effective length 4.5 m, braced. Axial load 1100 kN, first-order moment 40 kNm about one axis, the same at both ends (single curvature).
  Effective creep ratio 2.0. Drawn: 4 bars of 16 mm (804 mm2).
EOF_X
