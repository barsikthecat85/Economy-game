"""Long-campaign benchmark and concurrent authenticated reads, disposable PostgreSQL."""
import os,time,json,statistics
from uuid import uuid4
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
from economy.storage16 import ResearchDB
from economy.checkpoints16 import make_checkpoint,restore_fast,INTERVAL
from economy.saves16 import Campaign,empty,restore_private
from psycopg.conninfo import conninfo_to_dict

def measure(fn,n):
    times=[]
    for _ in range(n):
        start=time.perf_counter();fn();times.append(time.perf_counter()-start)
    return {'min_ms':round(min(times)*1000,2),'median_ms':round(statistics.median(times)*1000,2),'max_ms':round(max(times)*1000,2)}
def main():
    dsn=os.environ['ECONOMY_RESEARCH16_TEST_DSN']
    cfg=conninfo_to_dict(dsn);assert cfg.get('dbname')=='economy_research16_test' and cfg.get('host')=='127.0.0.1'
    db=ResearchDB(dsn);db.init()
    a=db.create_user('load16a_'+uuid4().hex[:12],'load-only-password')
    b=db.create_user('load16b_'+uuid4().hex[:12],'load-only-password')
    gid=db.create(a['id'],str(uuid4()),'Long fixture','cb','credit_crisis',b['login'])['id']
    with db.tx() as c:c.execute('UPDATE r16_campaigns SET seed=1000 WHERE id=%s',(gid,))
    db.accept(b['id'],gid)
    with db.tx() as c:
        row=db.member(c,gid,a['id'],True);x=db.load(c,row)
    moves={'cb':empty('cb'),'fin':empty('fin')}
    packed=None
    # Private fixture construction only; no production API or user records.
    for i in range(131):
        assert not x.session.finished()
        x._commit(moves)
        if x.revision%INTERVAL==0:packed=make_checkpoint(x)
    raw=x.export_private();anchor=x.revision-x.revision%INTERVAL
    original=Campaign._commit;calls=[]
    def count(obj,m):calls.append(obj.revision);return original(obj,m)
    with patch.object(Campaign,'_commit',count):y=restore_fast(raw,packed)
    assert len(calls)==x.revision-anchor and y.export_private()==raw
    assert restore_private(raw).export_private()==raw
    replay=measure(lambda:restore_private(raw),2);fast=measure(lambda:restore_fast(raw,packed),3)
    print('GAME163_RESTORE '+json.dumps({'revision':x.revision,'checkpoint_revision':anchor,'suffix_transitions':len(calls),'full_replay':replay,'checkpoint_restore':fast},sort_keys=True),flush=True)
    with db.tx() as c:
        c.execute('UPDATE r16_campaigns SET envelope=%s,revision=%s WHERE id=%s',(raw,x.revision,gid))
        c.execute('INSERT INTO r16_checkpoints(campaign_id,revision,packed) VALUES(%s,%s,%s)',(gid,anchor,packed))
    def read(i):
        start=time.perf_counter();view=db.view(a['id'] if i%2==0 else b['id'],gid)
        assert view['revision']==x.revision
        return time.perf_counter()-start
    with ThreadPoolExecutor(max_workers=3) as pool:times=list(pool.map(read,range(12)))
    report={'revision':x.revision,'checkpoint_revision':anchor,'suffix_transitions':len(calls),
        'envelope_bytes':len(raw.encode()),'checkpoint_bytes':len(packed),'full_replay':replay,'checkpoint_restore':fast,
        'speedup_median':round(replay['median_ms']/max(fast['median_ms'],.01),2),
        'concurrent_reads':len(times),'workers':3,'read_median_ms':round(statistics.median(times)*1000,2),
        'read_max_ms':round(max(times)*1000,2)}
    print('GAME163_LOAD '+json.dumps(report,sort_keys=True))
    assert len(times)==12
if __name__=='__main__':main()
