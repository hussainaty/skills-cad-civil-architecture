import contextlib
import io
import math
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import rc_check as r

FYD = 500 / 1.15


def run(*argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            code = r.main([str(a) for a in argv])
        except SystemExit as e:
            code = e.code
    return code, out.getvalue() + err.getvalue()


class ReportExamples(unittest.TestCase):
    """Solved numbers from JRC report EUR 26566 EN, section 3.2 (European Union, 2014)."""

    def test_bending_steel(self):
        for b, d, m, steel in ((2611, 372, 89.3, 556), (250, 372, 132.9, 947), (1000, 143, 49.18, 856), (3000, 172, 286.45, 4295)):
            self.assertAlmostEqual(r.bending(b, d, m, 25 / 1.5, FYD)[2], steel, delta=steel * 0.004)

    def test_shear(self):
        self.assertAlmostEqual(r.shear_concrete(250, 372, 565, 25, 1.5), 47.9, delta=0.2)
        self.assertAlmostEqual(r.shear_strut(250, 372, 25, 25 / 1.5, 2.5), 259.8, delta=0.5)
        code, out = run("shear", "--bw", 250, "--d", 372, "--V", 115.52, "--fck", 25, "--Asl", 565, "--asw", 339, "--s", 175)
        self.assertEqual(code, 0, out)
        self.assertIn("317 mm2/m (317 for the shear, at least 200)", out)


class Bending(unittest.TestCase):
    def test_steel_is_in_balance(self):
        k, z, steel, x = r.bending(300, 450, 200, 20, FYD)
        self.assertAlmostEqual(steel * FYD, 20 * 300 * 0.8 * x, places=3)       # tension equals the stress block
        self.assertAlmostEqual(steel * FYD * z / 1e6, 200, places=6)

    def test_too_shallow(self):
        self.assertEqual(run("bend", "--b", 250, "--d", 300, "--M", 200, "--fck", 25)[0], 1)
        self.assertEqual(run("bend", "--b", 250, "--d", 100, "--M", 200, "--fck", 25)[0], 1)

    def test_minimum_steel_governs_a_small_moment(self):
        _, out = run("bend", "--b", 300, "--d", 450, "--M", 5, "--fck", 30)
        self.assertIn(f"at least {0.26 * 0.3 * 30 ** (2 / 3) / 500 * 300 * 450:.0f}", out)

    def test_given_steel_and_flange(self):
        self.assertEqual(run("bend", "--b", 250, "--d", 372, "--M", 132.9, "--fck", 25, "--As", 900)[0], 1)
        self.assertEqual(run("bend", "--b", 250, "--d", 372, "--M", 132.9, "--fck", 25, "--As", 1078, "--h", 420)[0], 0)
        self.assertEqual(run("bend", "--b", 600, "--d", 400, "--M", 400, "--fck", 25, "--hf", 60)[0], 1)


class Shear(unittest.TestCase):
    def test_least_strength_of_lightly_reinforced_concrete(self):
        k = 1 + math.sqrt(200 / 500)
        self.assertAlmostEqual(r.shear_concrete(300, 500, 100, 30, 1.5), 0.035 * k ** 1.5 * 30 ** 0.5 * 150, places=6)

    def test_strut_and_spacing_fail(self):
        base = ("shear", "--bw", 250, "--d", 372, "--fck", 25, "--Asl", 565)
        self.assertEqual(run(*base, "--V", 300)[0], 1)
        self.assertEqual(run(*base, "--V", 300, "--cot", 1.2, "--asw", 1800, "--s", 100)[0], 0)
        self.assertEqual(run(*base, "--V", 100, "--s", 300)[0], 1)


class NotGiven(unittest.TestCase):
    def test_missing_steel_is_never_a_pass(self):
        bend = ("bend", "--b", 250, "--d", 372, "--M", 100, "--fck", 25)
        shear = ("shear", "--bw", 250, "--d", 372, "--V", 115, "--fck", 25, "--Asl", 565)
        for args in (bend, shear, (*shear, "--asw", 339)):
            code, out = run(*args)
            self.assertEqual(code, 1)
            self.assertIn("not given, so not checked", out)

    def test_most_steel_uses_the_web_not_the_flange(self):
        base = ("bend", "--b", 1000, "--bt", 250, "--d", 450, "--h", 500, "--M", 300, "--fck", 30)
        self.assertIn("limit 5000 mm2", run(*base, "--As", 6000)[1])
        self.assertEqual(run(*base, "--As", 6000)[0], 1)
        self.assertIn("limit 8000 mm2", run(*base, "--hf", 100, "--As", 6000)[1])


class Column(unittest.TestCase):
    def test_pure_compression(self):
        n, m = r.section(400, 400, 40, 3000, 20, 400, 400 * 200)      # 0.2 % strain: bars at 400 MPa
        self.assertAlmostEqual(n, (160000 * 20 + 3000 * (400 - 20)) / 1000, delta=6)
        self.assertAlmostEqual(m, 0, delta=1)

    def test_pure_bending_is_close_to_a_beam(self):
        cap = r.moment_capacity(300, 500, 50, 2000, 20, FYD, 0)
        self.assertAlmostEqual(cap, 1000 * FYD * 400 / 1e6, delta=12)      # couple between the two faces

    def test_moment_peak_is_near_balance(self):
        caps = [r.moment_capacity(500, 500, 46, 2513, 20, FYD, n) for n in (0, 1900, 4384)]
        self.assertTrue(caps[1] > caps[0] and caps[1] > caps[2])
        self.assertIsNone(r.moment_capacity(500, 500, 46, 2513, 20, FYD, 9000))

    def test_against_the_stress_block(self):
        """Independent model: the 0.8 x block solved for x. It may be a little higher, never lower by more than 1 %."""
        def block(b, h, d1, steel, fcd, n_ed):
            def at(x):
                top = 0.0035 if x <= h else 0.00175 * x / (x - h / 2)
                depth = min(0.8 * x, h)
                n, m = fcd * b * depth, fcd * b * depth * (h - depth) / 2
                for y in (d1, h - d1):
                    s = max(-FYD, min(FYD, top * (x - y) / x * 200000)) - (fcd if y < depth else 0)
                    n, m = n + s * steel / 2, m + s * steel / 2 * (h / 2 - y)
                return n / 1000, m / 1e6
            return min((at(h * i / 20000) for i in range(200, 60000)), key=lambda p: abs(p[0] - n_ed))[1]
        for b, h, steel, n in ((500, 500, 2299, 4384), (500, 500, 2513, 2000), (300, 600, 1884, 500), (400, 400, 3217, 3000)):
            ratio = block(b, h, 46, steel, 20, n) / r.moment_capacity(b, h, 46, steel, 20, FYD, n)
            self.assertTrue(0.99 < ratio < 1.08, (b, h, n, ratio))

    def test_report_column_steel_is_enough(self):
        # the report reads 2299 mm2 off a chart, rounded up, for 4384 kN and 214.8 kNm
        self.assertGreater(r.moment_capacity(500, 500, 46, 2299, 20, FYD, 4384), 214.8)

    def test_second_order_by_hand(self):
        # 300x300, l0 4 m, 800 kN, 30 kNm at both ends, 1256 mm2, C30, creep 2
        m, i = r.column_moment(300, 300, 45, 4000, 800, 30, 30, 1256, 30, 20, FYD, 2.0)
        omega, n, lam = 1256 * FYD / 1.8e6, 800e3 / 1.8e6, 4000 / (300 / 12 ** 0.5)
        self.assertAlmostEqual(i["limit"], 20 / 1.4 * (1 + 2 * omega) ** 0.5 * 0.7 / n ** 0.5, places=6)
        kr = min((1 + omega - n) / (0.6 + omega), 1)
        e2 = kr * (1 + (0.35 + 0.15 - lam / 150) * 2) * FYD / 200000 / (0.45 * 255) * 4000 ** 2 / 10
        self.assertAlmostEqual(i["e2"], e2, places=6)
        self.assertAlmostEqual(m, 30 + 800 * 10 / 1000 + 800 * e2 / 1000, places=6)

    def test_short_column_keeps_the_least_eccentricity(self):
        m, i = r.column_moment(400, 400, 45, 1500, 1000, 0, 0, 1608, 30, 20, FYD, None)
        self.assertEqual((i["e2"], m), (0.0, 20.0))

    def test_s_shape_is_less_sensitive(self):
        same = r.column_moment(300, 300, 45, 4000, 800, 30, 30, 1256, 30, 20, FYD, 2.0)[1]["limit"]
        for big, other in ((30, -30), (-30, 30)):
            self.assertAlmostEqual(r.column_moment(300, 300, 45, 4000, 800, big, other, 1256, 30, 20, FYD, 2.0)[1]["limit"], same * 2.7 / 0.7)

    def test_tiny_end_moments_do_not_relax_the_limit(self):
        args = (300, 300, 45, 4000, 800)
        same = r.column_moment(*args, 30, 30, 1256, 30, 20, FYD, 2.0)[1]["limit"]
        m, i = r.column_moment(*args, 1, -1, 1256, 30, 20, FYD, 2.0)
        self.assertAlmostEqual(i["limit"], same)
        self.assertGreater(i["e2"], 0)

    def test_unbraced_column(self):
        args = (300, 300, 45, 4000, 800, 30, -30, 1256, 30, 20, FYD, 2.0)
        m, i = r.column_moment(*args, unbraced=True)
        self.assertAlmostEqual(m, 30 + 8 + 0.8 * i["e2"])
        self.assertGreater(m, r.column_moment(*args)[0])

    def test_command(self):
        base = ("column", "--b", 500, "--h", 500, "--d1", 46, "--l0", 3200, "--N", 4384, "--M", 42, "--fck", 30)
        self.assertEqual(run(*base, "--As", 2513)[0], 0)
        self.assertEqual(run(*base[:-3], 400, "--fck", 30, "--As", 2513)[0], 1)
        self.assertEqual(run(*base, "--As", 900)[0], 1)
        self.assertEqual(run(*base, "--As", 11000)[0], 1)
        code, out = run(*base[:-5], 9000, "--M", 42, "--fck", 30, "--As", 2513)
        self.assertEqual(code, 1)
        self.assertIn("slender", out)
        self.assertNotIn("short", out)

    def test_usage_errors(self):
        self.assertEqual(run("--json", Path("no", "such", "folder.json"), "bend", "--b", 250, "--d", 372, "--M", 100, "--fck", 25)[0], 2)
        self.assertEqual(run("bend", "--b", 250, "--d", 372, "--M", 100, "--fck", 60)[0], 2)
        self.assertEqual(run("bend", "--b", 250, "--d", 372, "--M", -1, "--fck", 25)[0], 2)
        self.assertEqual(run("shear", "--bw", 250, "--d", 372, "--V", 100, "--fck", 25, "--Asl", 565, "--cot", 3)[0], 2)
        self.assertEqual(run("column", "--b", 300, "--h", 300, "--d1", 45, "--l0", 3000, "--N", 500, "--M", "nan", "--As", 1000, "--fck", 30)[0], 2)


if __name__ == "__main__":
    unittest.main()
