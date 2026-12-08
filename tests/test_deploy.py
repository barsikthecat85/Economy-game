import importlib.util
from pathlib import Path
import subprocess, unittest
ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('nginx_target',ROOT/'deploy/nginx_target.py')
ng=importlib.util.module_from_spec(spec); spec.loader.exec_module(ng)

class DeployTests(unittest.TestCase):
    def test_shell_syntax(self):
        for p in (ROOT/'deploy').glob('*.sh'):
            subprocess.run(['bash','-n',str(p)],check=True)
    def test_nginx_exact_block(self):
        text="""server {
            listen 80; server_name stocks-lab.ru;
            return 301 https://$host$request_uri;
        }
        server {
            listen 443 ssl; server_name stocks-lab.ru www.stocks-lab.ru;
            location / { proxy_pass http://127.0.0.1:8000; }
            # } not closing
            location ~ "foo{2}" { return 200 "}"; }
        }
        server { listen 443 ssl; server_name portfolio.stocks-lab.ru; }"""
        blocks=ng.blocks(text)
        self.assertEqual(len(blocks),3)
        second=blocks[1]
        new=ng.insert(text,second['close'])
        self.assertIn(ng.INCLUDE,new)
        self.assertEqual(new.replace('\n    '+ng.INCLUDE+'\n',''),text)
        with self.assertRaises(ValueError): ng.insert(new,second['close'])
    def test_ambiguous_parser(self):
        with self.assertRaises(ValueError): ng.blocks('server { listen 443;')
    def test_configuration_scope(self):
        p=(ROOT/'deploy/economy-location.conf').read_text()
        self.assertIn('location ^~ /economy/',p)
        self.assertIn('proxy_pass http://127.0.0.1:8765;',p)
        self.assertNotIn('proxy_pass http://127.0.0.1:8765/;',p)
        self.assertIn('client_max_body_size 32k',p)
        u=(ROOT/'deploy/economy-game.service').read_text()
        for value in ('MemoryMax=350M','MemoryHigh=280M','CPUQuota=50%','--workers 1','--limit-concurrency 8','ECONOMY_DB_CONCURRENCY=3','User=economy_game'):
            self.assertIn(value,u)

    def test_connection_budget(self):
        for args,ok in (('20 3 0 2',True),('20 3 0 5',True),('20 3 0 6',False),('20 3 2 4',False),('100 3 0 80',True)):
            r=subprocess.run(['bash','-c','source deploy/db_backend.sh; db_connection_budget '+args],cwd=ROOT,capture_output=True,text=True)
            self.assertEqual(r.returncode==0,ok,r.stdout)

    def test_db_semaphore_releases_on_failure(self):
        from unittest.mock import patch
        from economy.persistence import DB,DBBusy
        with patch.dict('os.environ',{'ECONOMY_DB_CONCURRENCY':'1'}):
            db=DB('unused')
        with patch.object(db.slots,'acquire',return_value=False):
            with self.assertRaises(DBBusy):
                with db.tx(): pass
        with patch('economy.persistence.psycopg.connect',side_effect=RuntimeError('test')):
            with self.assertRaises(RuntimeError):
                with db.tx(): pass
        self.assertTrue(db.slots.acquire(blocking=False))
        db.slots.release()

    def test_https_reload_retry(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            script = r'''
source deploy/route_health.sh
count=0
curl(){
    count=$((count+1))
    # Counter persisted because curl is invoked in a command substitution.
    n=$(cat "$1.counter" 2>/dev/null || echo 0)
}
sleep(){ :; }
curl(){
    local out
    while [[ $# -gt 0 ]]; do
        if [[ "$1" == -o ]]; then out=$2; shift 2; else shift; fi
    done
    n=$(cat "$out.counter" 2>/dev/null || echo 0)
    n=$((n+1))
    echo "$n" >"$out.counter"
    if [[ $n == 1 ]]; then echo 'old upstream' >"$out"; printf 404
    elif [[ $n == 2 ]]; then echo '{}' >"$out"; printf 200
    else echo '{"status":"ok","storage":"postgresql","engine_version":"0.5.0"}' >"$out"; printf 200
    fi
}
wait_economy_https "$1"
'''
            r=subprocess.run(['bash','-ec',script,'test',d],cwd=ROOT,capture_output=True,text=True)
            self.assertEqual(r.returncode,0,r.stdout+r.stderr)
            self.assertIn('HTTPS HEALTH PASS (attempt 3)',r.stdout)
            self.assertIn('postgresql',(Path(d)/'public-health.json').read_text())
