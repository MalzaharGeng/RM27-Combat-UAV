"""Quarantine discontinuous EV before PX4, preserving original samples and timestamps."""

from dataclasses import dataclass
import math

RAW_BASE = "/rm27/vio_guard/raw"
STATUS_TOPIC = "/rm27/vio_guard/status"
GUARD_NODE = "rm27_vio_continuity_guard"
QUARANTINE_S = .65
MAX_REFERENCE_GAP_S = .78
RESUME_MIN_US = 90_000


@dataclass(frozen=True)
class Sample:
    stamp: int
    epoch: int
    position: tuple
    velocity: tuple


@dataclass(frozen=True)
class Decision:
    action: str
    reason: str
    residual_m: float | None = None
    limit_m: float | None = None


class Continuity:
    def __init__(self):
        self.base = self.resume = self.blocked_at = None
        self.last_seen = 0
        self.recovery_count = 0
        self.failed = ""

    def unlocked(self, sample):
        self.base = sample
        self.last_seen = sample.stamp
        return Decision("PASS","bootstrap_passthrough")

    def compare(self, first, next_sample):
        dt = (next_sample.stamp-first.stamp)/1e6
        if not 0 < dt <= MAX_REFERENCE_GAP_S:
            return False,None,None
        predicted = tuple(p+.5*(v+w)*dt for p,v,w in
                          zip(first.position,first.velocity,next_sample.velocity,strict=True))
        residual = math.dist(predicted,next_sample.position)
        # Use exposure time, not transport cadence. Bound the radius even
        # when quarantining consecutive samples, so a new offset cannot
        # silently become the reference after a long interval.
        limit = min(.12,.065+.20*dt+.35*dt**2)
        return residual<=limit,residual,limit

    def step(self, sample, now, *, active):
        if not active:
            return self.unlocked(sample)
        if self.failed:
            return Decision("LOCKED",self.failed)
        if self.base is None or sample.epoch!=self.base.epoch:
            self.failed = "unguarded_reference" if self.base is None else "reset_counter_changed"
        elif self.blocked_at is not None and now-self.blocked_at>=QUARANTINE_S:
            self.failed = "continuity_recovery_timeout"
        if self.failed:
            return Decision("LOCKED",self.failed)

        valid = (sample.stamp > self.last_seen and
                 all(map(math.isfinite,(*sample.position,*sample.velocity))))
        if sample.stamp > self.last_seen:
            self.last_seen = sample.stamp
        matches,residual,limit = self.compare(self.base,sample) if valid else (False,None,None)
        if not matches:
            if self.blocked_at is None:
                self.blocked_at = now
            self.resume = None
            self.recovery_count = 0
            return Decision("HOLD","position_velocity_discontinuity" if valid else "invalid_sample",residual,limit)
        if self.blocked_at is not None:
            if self.resume is None or not self.compare(self.resume,sample)[0]:
                self.resume = sample
                self.recovery_count = 0
            self.recovery_count += 1
            if self.recovery_count<3 or sample.stamp-self.resume.stamp<RESUME_MIN_US:
                return Decision("HOLD","requalifying_original_reference",residual,limit)
            self.blocked_at = self.resume = None
            self.base = sample
            return Decision("PASS","original_reference_requalified",residual,limit)
        self.base = sample
        return Decision("PASS","continuous",residual,limit)
