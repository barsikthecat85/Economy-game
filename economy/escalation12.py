"""Synthetic abstract severe-war hazard. Not a real-world probability estimate."""
from dataclasses import dataclass
from datetime import timedelta
from .calendar_lab import rng
from .core import clamp

DAILY_HAZARD=.00015
@dataclass
class Escalation:
    start:object=None
    end:object=None
    duration:int=0
    def update(self,seed,d):
        # At most one severe episode per campaign. No player decision enters RNG.
        if self.start is None and rng(seed,d,'severe-escalation-v1').random()<DAILY_HAZARD:
            self.start=d;self.duration=rng(seed,d,'severe-duration-v1').randint(90,240)
            self.end=d+timedelta(days=self.duration)
            return 'onset'
        if self.end==d:return 'deescalation'
        return None
    def active(self,d):return self.start is not None and self.start<=d<self.end
    def view(self,d):return {'severe_conflict_active':self.active(d),'severe_conflict_occurred':self.start is not None,
        'severe_conflict_start':self.start.isoformat() if self.start is not None else None}
