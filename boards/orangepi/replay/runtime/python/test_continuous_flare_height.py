import unittest

from stage2.continuous_flare_height import CheckoutSample, PadHeightAnchor, check_height, recent_pressure, pressure_change_error, short_pressure


class CheckoutPressureTests(unittest.TestCase):
    def test_stale_sparse_or_future_samples_cannot_complete_a_window(self):
        samples = [(1_000_000 - 20_000 * i, 101300.) for i in reversed(range(21))]
        future = [(1_010_000, 101301.)]
        for checkout in (True, False):
            def measure(rows):
                return recent_pressure(rows, 1., checkout=checkout)
            self.assertIsNone(measure(samples[-9:] + future))
            self.assertIsNone(measure(samples[:-8] + future))
            self.assertEqual(measure(samples + future), 101300.)

    def test_pressure_spikes_and_sustained_change(self):
        samples = [(i * 20_000, 101300.) for i in range(21)]
        samples[-1] = (400_000, 101335.)
        self.assertEqual(recent_pressure(samples, .4, checkout=True), 101300.)
        # A sustained 3 Pa change must not be treated as an isolated spike.
        samples.extend((i * 20_000, 101303.) for i in range(21, 36))
        self.assertGreater(short_pressure(samples, .7), 101301.3)
        self.assertGreater(recent_pressure(samples, .7, checkout=True), 101300.)

    def test_pressure_gap_and_short_veto(self):
        samples = [(i * 20_000,101300.) for i in range(41) if not 8 <= i < 18]
        self.assertIsNone(recent_pressure(samples,.80,checkout=True))
        self.assertIsNone(short_pressure(samples[-15:],.80))
        self.assertEqual(short_pressure(samples + [(830_000,102000.)],.80),101300.)

    def test_other_phases_retain_the_median(self):
        samples = [(i * 20_000, 101300. if i < 12 else 101303.) for i in range(21)]
        self.assertEqual(recent_pressure(samples, .4), 101300.)
        self.assertGreater(recent_pressure(samples, .4, checkout=True), 101300.)


class PressureChangeTests(unittest.TestCase):
    def test_independent_drift_veto_and_missing_measurement(self):
        window = [CheckoutSample(i*80000, .22, 101300., (0.,0.), -.22) for i in range(7)]
        self.assertGreater(pressure_change_error(window,101298.55), .10)
        self.assertGreater(pressure_change_error(window,101301.45), .10)
        self.assertGreater(pressure_change_error(window,None), .10)

    def test_physical_motion_is_subtracted_from_pressure_change(self):
        window = [CheckoutSample(i*80000, .24-.01*i, 101300.+.12*i, (0.,0.), -.24+.01*i)
                  for i in range(7)]
        self.assertLess(pressure_change_error(window, 101300.72), .001)


class FlareHeightTests(unittest.TestCase):
    def setUp(self):
        # Archived nested round 03 anchor and pressure window.
        self.anchor=PadHeightAnchor(-.068,101299.31795287297,.23918559358539437)
        self.sample=dict(local_down_m=-.30271935,vision_down_m=-.30,tag_up_m=.235,
                         pressure_pa=101298.23062116)

    def test_baro_only_outlier_no_longer_aborts_or_signals_contact(self):
        result=check_height(self.anchor,**self.sample)
        self.assertAlmostEqual(result.fused_m,.23471935)
        self.assertAlmostEqual(result.baro_m,.32972,places=4)
        self.assertEqual(result.baro_status,"disagrees")
        self.assertEqual(result.reason,"")
        self.assertFalse(result.near_contact)

    def test_tag_or_vision_inconsistency_holds(self):
        for change in (dict(vision_down_m=None),dict(vision_down_m=-.45),dict(tag_up_m=.09)):
            result=check_height(self.anchor,**(self.sample|change))
            self.assertTrue(result.reason)
            self.assertFalse(result.near_contact)

    def test_expected_tag_loss_uses_anchored_fused_height(self):
        state=dict(local_down_m=-.100,vision_down_m=-.107,tag_up_m=None,pressure_pa=None)
        result=check_height(self.anchor,**state)
        self.assertTrue(result.near_contact)
        gross=check_height(self.anchor,**(state|dict(pressure_pa=101294.)))
        self.assertEqual(gross.reason,"gross_pressure_disagreement_without_tag")
        self.assertFalse(gross.near_contact)

    def test_anchor_uses_paired_median(self):
        samples=[CheckoutSample(i,.22+i*.01,101300.+i,(0.,0.),-.30-i*.01) for i in range(7)]
        samples[0]=CheckoutSample(0,.4,101280.,(0.,0.),-.3)
        result=PadHeightAnchor.from_checkout(samples)
        self.assertAlmostEqual(result.contact_down_m,-.08)
        self.assertAlmostEqual(result.pressure_pa,101303.)
