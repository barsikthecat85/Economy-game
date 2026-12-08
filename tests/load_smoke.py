"""Bounded load test against isolated CI PostgreSQL, never run against live production."""
import os, subprocess, sys, time, json, statistics, secrets
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import httpx
URL='http://127.0.0.1:8766/economy'
H={'X-Economy-Action':'1'}

def rss(pid):
    for line in Path(f'/proc/{pid}/status').read_text().splitlines():
        if line.startswith('VmRSS:'): return int(line.split()[1])/1024
    return 0

def test():
    if not os.environ.get('ECONOMY_TEST_DATABASE_URL') or os.environ.get('ECONOMY_DATABASE_URL')!=os.environ['ECONOMY_TEST_DATABASE_URL']:
        raise SystemExit('isolated test database required')
    env={**os.environ,'ECONOMY_SECURE_COOKIE':'0','ECONOMY_ORIGIN':''}
    p=subprocess.Popen([sys.executable,'-m','uvicorn','economy.server:factory','--factory','--host','127.0.0.1','--port','8766','--workers','1','--limit-concurrency','12','--no-access-log'],env=env)
    clients=[]
    try:
        for i in range(100):
            try:
                if httpx.get(URL+'/healthz',timeout=.5).status_code==200: break
            except httpx.HTTPError: pass
            time.sleep(.15)
        else: raise RuntimeError('server did not start')
        prefix=secrets.token_hex(4)
        for i in range(4):
            c=httpx.Client(base_url=URL,headers=H,timeout=15)
            clients.append(c)
            r=c.post('/api/register',json={'login':'load_'+prefix+str(i),'password':'local-ci-load-password'})
            r.raise_for_status()
        def create(c):
            r=c.post('/api/games',json={'role':'cb','mode':'solo','name':'CI load'});r.raise_for_status();return r.json()
        games=[create(c) for c in clients]
        initial=rss(p.pid); peak=initial; times=[]; turns=0
        def move(pair):
            c,g=pair
            if g['ended']: return g,None
            t=time.perf_counter()
            r=c.post('/api/games/'+g['id']+'/decision',json={'turn':g['turn'],'values':{'rate':14}})
            r.raise_for_status(); n=r.json()
            assert n['turn']==g['turn']+1
            return n,(time.perf_counter()-t)*1000
        with ThreadPoolExecutor(max_workers=4) as pool:
            for i in range(20):
                results=list(pool.map(move,zip(clients,games)))
                games=[r[0] for r in results]
                times.extend(r[1] for r in results if r[1] is not None)
                peak=max(peak,rss(p.pid))
        assert len(times)>=40, len(times)
        p95=sorted(times)[int(.95*(len(times)-1))]
        report={'clients':4,'completed_requests':len(times),'median_ms':round(statistics.median(times),2),'p95_ms':round(p95,2),'rss_idle_mib':round(initial,2),'rss_sampled_peak_mib':round(peak,2),'engine':'0.5.0','environment':'CI PostgreSQL, not VPS'}
        print('LOAD REPORT '+json.dumps(report))
        assert peak<280,report
        assert p95<5000,report
    finally:
        for c in clients:c.close()
        p.terminate();p.wait(timeout=15)

if __name__=='__main__':test()
