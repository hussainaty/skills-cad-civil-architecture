import contextlib
import io
import math
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import precheck as pc  # noqa: E402

E = 200e6          # kN/m2
I = 8356e4 * 1e-12  # 8356 cm4 in m4


def max_abs(xs):
    return max(abs(x) for x in xs)


class ClosedForm(unittest.TestCase):
    """The numerical solver must match textbook formulas."""

    def check(self, support, span, udl, points, m_exp, d_exp):
        xs, vs, ms, _ = pc.beam_response(support, span, udl, points)
        ys = pc.deflections(support, xs, ms, E * I)
        self.assertAlmostEqual(max_abs(ms), m_exp, delta=m_exp * 1e-3)
        self.assertAlmostEqual(max_abs(ys), d_exp, delta=d_exp * 5e-3)

    def test_simple_udl(self):
        w, L = 10.0, 6.0
        self.check("simple", L, w, [], w * L ** 2 / 8, 5 * w * L ** 4 / (384 * E * I))

    def test_simple_centre_point(self):
        P, L = 40.0, 5.0
        self.check("simple", L, 0, [(P, L / 2)], P * L / 4, P * L ** 3 / (48 * E * I))

    def test_cantilever_udl(self):
        w, L = 4.0, 3.0
        self.check("cantilever", L, w, [], w * L ** 2 / 2, w * L ** 4 / (8 * E * I))

    def test_cantilever_tip_point(self):
        P, L = 12.0, 2.5
        self.check("cantilever", L, 0, [(P, L)], P * L, P * L ** 3 / (3 * E * I))

    def test_reactions_off_centre(self):
        _, _, _, r = pc.beam_response("simple", 10, 0, [(100, 2)])
        self.assertAlmostEqual(r["left_kN"], 80)
        self.assertAlmostEqual(r["right_kN"], 20)

    def test_load_outside_span(self):
        with self.assertRaises(ValueError):
            pc.beam_response("simple", 4, 0, [(10, 5)])


class Checks(unittest.TestCase):
    def test_timber_joist_passes_and_overloaded_fails(self):
        # 47x200 C24 joist, 4 m span, 0.8 kN/m: sigma = 1.6e6/313333 = 5.1 MPa
        ok = ["beam", "--span", "4", "--udl", "0.8", "--rect", "47x200", "--E-gpa", "11", "--fy-mpa", "24", "--gamma", "1.3", "--shear-mpa", "4"]
        self.assertEqual(pc.main(ok), 0)
        heavy = ok[:]; heavy[heavy.index("0.8")] = "6"
        self.assertEqual(pc.main(heavy), 1)

    def test_deflection_governs(self):
        res = pc.beam(type("A", (), dict(support="simple", span=8.0, udl=6.0, point=[], rect="100x300", I_mm4=None,
                                         W_mm3=None, Av_mm2=None, A_mm2=None, E_gpa=11.0, fy_mpa=24.0, gamma=1.0,
                                         limit=360.0, shear_mpa=4.0, service_udl=None, service_factor=1.0))())
        by = {r["id"]: r for r in res}
        self.assertEqual(by["deflection"]["status"], "FAIL")    # 5wL^4/384EI = 128 mm >> 22 mm

    def test_column_euler_and_slenderness(self):
        # 100x100 solid steel bar, 3 m pinned: Euler = pi^2 * 200000 * 8.33e6 / 3000^2 = 1827 kN
        self.assertEqual(pc.main(["column", "--length", "3", "--load", "500", "--rect", "100x100"]), 0)
        self.assertEqual(pc.main(["column", "--length", "3", "--load", "2500", "--rect", "100x100"]), 1)
        self.assertEqual(pc.main(["column", "--length", "12", "--load", "10", "--rect", "50x50"]), 1)   # KL/r 831

    def test_timber_column_uses_eurocode_5(self):
        # by hand: lambda 121.2, lambda_rel 2.198, k 3.105, kc 0.1887 -> 0.1887 * 24 * 40000 = 181.2 kN
        base = ["column", "--length", "3.5", "--rect", "100x400", "--fy-mpa", "24"]
        run = lambda *x: self.capture(base + list(x))
        self.assertIn("vs 181.", run("--timber", "--E-gpa", "7.4", "--load", "150")[1])
        self.assertEqual(run("--timber", "--E-gpa", "7.4", "--load", "150")[0], 0)
        self.assertEqual(run("--timber", "--E-gpa", "7.4", "--load", "200")[0], 1)
        self.assertIn("timber beta_c 0.2", run("--timber", "--E-gpa", "7.4", "--load", "150")[1])
        self.assertEqual(run("--timber", "--load", "150")[0], 2)                                  # steel E left in
        self.assertEqual(pc.main(["column", "--timber", "--length", "3.5", "--load", "1", "--rect", "100x400", "--E-gpa", "7.4"]), 2)
        code, text = run("--E-gpa", "11", "--load", "150")
        self.assertEqual(code, 0); self.assertIn("WARN  material", text)
        self.assertNotIn("WARN", run("--E-gpa", "200", "--load", "150")[1])

    def capture(self, argv):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            return pc.main(argv), out.getvalue()

    def test_column_buckles_about_its_weak_axis(self):
        # 100x400 timber post, 3.5 m, 400 kN: I = 400*100^3/12, about 241 kN capacity, however it is typed
        base = ["column", "--length", "3.5", "--load", "400", "--E-gpa", "11", "--fy-mpa", "24", "--rect"]
        self.assertEqual(pc.main(base + ["100x400"]), 1)
        self.assertEqual(pc.main(base + ["400x100"]), 1)

    def test_beam_with_missing_properties_is_never_a_pass(self):
        base = ["beam", "--span", "6", "--udl", "500", "--I-mm4", "83.56e8"]
        self.assertEqual(pc.main(base + ["--A-mm2", "5000"]), 2)
        self.assertEqual(pc.main(base + ["--W-mm3", "628e3"]), 2)

    def test_usage_errors(self):
        self.assertEqual(pc.main(["beam", "--span", "4", "--udl", "1"]), 2)
        self.assertEqual(pc.main(["column", "--length", "3", "--load", "1", "--I-mm4", "1e6", "--W-mm3", "1e4"]), 2)


if __name__ == "__main__":
    unittest.main()
