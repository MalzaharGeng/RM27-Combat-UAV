"""Pad-anchored terminal height for the private SITL controller."""

from dataclasses import dataclass
import math
import statistics

from pressure_height import pressure_height_m

MIN_HEIGHT_M = -.16
MAX_HEIGHT_M = .32
AGREEMENT_M = .10
BARO_GROSS_M = .26
NEAR_CONTACT_M = .070
DISAGREEMENT_S = .45


def recent_pressure(pressures, sim, *, checkout=False):
    """Use only received samples whose exposure has reached the sim clock."""
    window = [(t, p) for t, p in pressures if 0 <= sim - t / 1e6 <= .42]
    if len(window) < 10 or sim - window[-1][0] / 1e6 > .15:
        return None
    values = [p for _, p in window]
    if not checkout:
        return statistics.median(values)

    # Only for the stationary Tag checkout: average the central 80% of
    # the raw readings. Never trim the subsequent per-exposure safety checks.
    history = [(t, p) for t, p in pressures if 0 <= sim - t / 1e6 <= .80]
    # Never bridge an interruption or synthesize missing pressure readings.
    if len(values) < 16 or any(b[0] - a[0] > 150_000 for a,b in zip(history, history[1:])):
        return None
    values = sorted(p for _, p in history)
    trim = len(values) // 10
    return statistics.fmean(values[trim:-trim])


@dataclass(frozen=True)
class CheckoutSample:
    exposure_us: int
    tag_up_m: float
    pressure_pa: float
    xy_ned: tuple
    local_down_m: float


def short_pressure(pressures, sim):
    """Independent veto: last 16 fresh readings, excluding one spike per tail."""
    values = [p for t, p in pressures if 0 <= sim - t / 1e6 <= .42]
    if len(values) < 16 or not any(0 <= sim - t / 1e6 <= .15 for t, _ in pressures):
        return None
    return statistics.fmean(sorted(values[-16:])[1:-1])


def pressure_change_error(samples, fast_pa):
    """Veto a recent pressure change inconsistent with independent Tag motion.

    The first two distinct exposures give a short, low-noise reference.
    Compare the current raw-window median to it, not to a moving centre
    that can follow the same step. Never use this path to grant clearance.
    """
    if len(samples) < 2 or fast_pa is None or not math.isfinite(fast_pa):
        return math.inf
    first, second = samples[0], samples[1]
    ref_pa = (first.pressure_pa + second.pressure_pa) * .5
    ref_up = (first.tag_up_m + second.tag_up_m) * .5
    return abs(pressure_height_m(fast_pa, ref_pa) - (samples[-1].tag_up_m - ref_up))


@dataclass(frozen=True)
class PadHeightAnchor:
    contact_down_m: float
    pressure_pa: float
    pressure_anchor_up_m: float

    @classmethod
    def from_checkout(cls, samples):
        # Estimate the surveyed touchdown point in PX4's already-locked
        # local frame from each Tag/PX4 pair. Do not rebase the EKF.
        return cls(
            statistics.median(q.local_down_m+q.tag_up_m for q in samples),
            statistics.median(q.pressure_pa for q in samples),
            statistics.median(q.tag_up_m for q in samples),
        )


@dataclass(frozen=True)
class HeightCheck:
    reason: str
    fused_m: float
    vision_m: float | None
    tag_m: float | None
    baro_m: float | None
    baro_status: str

    @property
    def near_contact(self):
        return self.reason=="" and self.fused_m<=NEAR_CONTACT_M


def check_height(anchor, *, local_down_m, vision_down_m, tag_up_m, pressure_pa):
    """Use fused PX4 height; raw VIO is a consistency check, not a second vote."""
    fused=anchor.contact_down_m-local_down_m
    vision=anchor.contact_down_m-vision_down_m if vision_down_m is not None else None
    baro=(anchor.pressure_anchor_up_m+pressure_height_m(pressure_pa,anchor.pressure_pa)
          if pressure_pa is not None else None)
    if baro is None:
        baro_status="missing"
    elif not MIN_HEIGHT_M<=baro<=MAX_HEIGHT_M or abs(baro-fused)>AGREEMENT_M:
        baro_status="disagrees"
    else:
        baro_status="consistent"
    if not math.isfinite(fused) or not MIN_HEIGHT_M<=fused<=MAX_HEIGHT_M:
        reason="fused_height_out_of_range"
    elif vision is None or not math.isfinite(vision) or abs(fused-vision)>AGREEMENT_M:
        reason="vision_and_fused_height_disagree"
    elif tag_up_m is not None and (not math.isfinite(tag_up_m) or abs(fused-tag_up_m)>AGREEMENT_M):
        reason="tag_and_fused_height_disagree"
    elif tag_up_m is None and baro is not None and abs(baro-fused)>BARO_GROSS_M:
        # Without the independent landmark, a gross pressure contradiction
        # is a reason to hold, even though EV still agrees with the EKF.
        reason="gross_pressure_disagreement_without_tag"
    else:
        reason=""
    return HeightCheck(reason,fused,vision,tag_up_m,baro,baro_status)
