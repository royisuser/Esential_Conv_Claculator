import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from calc_engine import (
    CalcError,
    DEFAULT_FX_RATES,
    FT_TO_M,
    Qty,
    evaluate,
    extract_inline_tag,
    format_ft_in,
    qty_to_unit_str,
)


class TestCalcEngine(unittest.TestCase):
    def test_feet_inches_add(self):
        q = evaluate("12'6\" + 4'3\"", active_unit="ft", convert_on=True)
        self.assertEqual(q.dim, 1)
        self.assertAlmostEqual(q.val / FT_TO_M, 16.75, places=6)
        plain_m, unit_m = qty_to_unit_str(q, "m", DEFAULT_FX_RATES)
        self.assertEqual(plain_m, "5.105")
        self.assertEqual(unit_m, "5.105 m")

    def test_reverse_meters_to_feet(self):
        q = evaluate("5 * 2", active_unit="m", convert_on=True)
        self.assertEqual(q.dim, 1)
        self.assertAlmostEqual(q.val, 10.0, places=6)
        _, unit_ft = qty_to_unit_str(q, "ft", DEFAULT_FX_RATES)
        self.assertEqual(unit_ft, "32.808 ft")

    def test_bare_numpad_vol(self):
        q = evaluate("10 * 12 * 0.5", active_unit="cu.ft", convert_on=True)
        self.assertEqual(q.dim, 3)
        _, unit_cum = qty_to_unit_str(q, "cu.m", DEFAULT_FX_RATES)
        self.assertEqual(unit_cum, "1.699 cu.m")

    def test_currency_inr_to_usd(self):
        rates = {"USD": 1.0, "INR": 84.5}
        q = evaluate("84500", active_unit="INR", convert_on=True, fx_rates=rates)
        self.assertEqual(q.dim, 4)
        plain_usd, unit_usd = qty_to_unit_str(q, "USD", rates)
        self.assertEqual(plain_usd, "1,000")
        self.assertEqual(unit_usd, "$1,000 USD")

    def test_convert_off_raw_mode(self):
        q = evaluate("1250 + 250", active_unit="ft", convert_on=False)
        self.assertEqual(q.dim, 0)
        self.assertAlmostEqual(q.val, 1500.0, places=6)

    def test_tag_recall(self):
        tags = {"slab_w": Qty(3.0, 1)}
        q = evaluate("@slab_w + 2m", active_unit="m", convert_on=True, tags=tags)
        self.assertEqual(q.dim, 1)
        self.assertAlmostEqual(q.val, 5.0, places=6)

    def test_unit_mismatch_raises(self):
        tags = {"a": Qty(10.0, 2)}
        with self.assertRaises(CalcError):
            evaluate("@a + 5ft", active_unit="ft", convert_on=True, tags=tags)

    def test_ft_in_rollover(self):
        self.assertEqual(format_ft_in(11.9999 / 12.0), "1' 0\"")

    def test_inline_runtime_tag(self):
        expr, tag = extract_inline_tag("12.5 + 4.2 @gf1")
        self.assertEqual(expr, "12.5 + 4.2")
        self.assertEqual(tag, "gf1")

        expr2, tag2 = extract_inline_tag("plinth_v = 10 * 12 * 0.5")
        self.assertEqual(expr2, "10 * 12 * 0.5")
        self.assertEqual(tag2, "plinth_v")

        expr3, tag3 = extract_inline_tag("@gf1 + 5")
        self.assertEqual(expr3, "@gf1 + 5")
        self.assertIsNone(tag3)


if __name__ == "__main__":
    unittest.main()
