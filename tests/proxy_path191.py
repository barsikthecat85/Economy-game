"""Real nginx on disposable CI ports, old route stub, prefix and rollback.
No production service is accessed. Run inherited two-user browser acceptance.
"""
import os,subprocess,tempfile,time,urllib.request,sys
from pathlib import Path
from urllib.error import URLError

ORIGIN='http://127.0.0.1:18796'
def get(path):
    with urllib.request.urlopen(ORIGIN+path,timeout=4) as r:return r.read().decode()
def main():
    assert os.environ.get('GITHUB_ACTIONS')=='true'
    root=Path(__file__).resolve().parents[1]
    old=(root/'deploy/economy-location.conf').read_text()
    new=(root/'deploy/game19/economy-location.conf.example').read_text()
    with tempfile.TemporaryDirectory() as tmp:
        d=Path(tmp);conf=d/'nginx.conf'
        def write(location):
            location=location.replace('proxy_set_header Host stocks-lab.ru;','proxy_set_header Host $http_host;').replace('127.0.0.1:8765','127.0.0.1:18765')
            conf.write_text('pid '+str(d/'nginx.pid')+';\nerror_log '+str(d/'error.log')+';\nevents {worker_connections 128;}\nhttp {access_log off; limit_req_zone $binary_remote_addr zone=economy_req_v1:1m rate=100r/s; limit_conn_zone $binary_remote_addr zone=economy_conn_v1:1m; server {listen 127.0.0.1:18765; location / {return 200 "legacy-stub";}} server {listen 127.0.0.1:18796; location / {return 200 "other-site";}\n'+location+'\n}}')
            subprocess.run(['nginx','-t','-p',str(d),'-c',str(conf)],check=True)
        write(old)
        proc=subprocess.Popen(['nginx','-p',str(d),'-c',str(conf),'-g','daemon off;'])
        try:
            def expect(path,value):
                for _ in range(80):
                    try:
                        if get(path)==value:return
                    except (OSError,URLError):pass
                    time.sleep(.1)
                raise AssertionError((path,value))
            expect('/economy','legacy-stub');expect('/','other-site')
            write(new);subprocess.run(['nginx','-p',str(d),'-c',str(conf),'-s','reload'],check=True)
            env=os.environ|{'GAME191_BROWSER_ORIGIN':ORIGIN,'GAME191_BROWSER_PREFIX':'/economy','PYTHONPATH':str(root)}
            subprocess.run([sys.executable,str(root/'tests/browser_research18.py')],env=env,check=True)
            expect('/','other-site');expect('/api/v2/me','other-site');expect('/research18.js','other-site')
            write(old);subprocess.run(['nginx','-p',str(d),'-c',str(conf),'-s','reload'],check=True)
            expect('/economy','legacy-stub');expect('/','other-site')
            print('GAME191 NGINX ROLLBACK PASS: original route restored, unrelated site unchanged')
        finally:proc.terminate();proc.wait(timeout=10)
if __name__=='__main__':main()
