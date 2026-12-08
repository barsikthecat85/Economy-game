"""Offline calibration of public central-bank observations; no network calls."""
from datetime import date
from pathlib import Path
import json, math, statistics
from functools import lru_cache

def fit(rows, as_of):
    cutoff=date.fromisoformat(as_of)
    seen=set(); spreads=[]
    for day,published,policy,rate in rows:
        day,published=date.fromisoformat(day),date.fromisoformat(published)
        if day in seen or day>published or published>cutoff:
            raise ValueError('duplicate or unavailable observation')
        if any(isinstance(v,bool) or not isinstance(v,(int,float)) or not math.isfinite(v) or not 0<=v<=100 for v in (policy,rate)):
            raise ValueError('invalid rate')
        seen.add(day); spreads.append(rate-policy)
    if len(spreads)<5: raise ValueError('minimum five observations')
    return {'n':len(spreads),'mean_spread_pp':statistics.mean(spreads),'sigma_pp':statistics.stdev(spreads)}

@lru_cache(maxsize=1)
def _load():
    path=Path(__file__).resolve().parents[1]/'data/ruonia_calibration.json'
    data=json.loads(path.read_text(encoding='utf-8'))
    result=fit(data['rows'],data['as_of'])
    return tuple(result.items())

def calibration(): return dict(_load())
