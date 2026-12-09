"""Read-only deployment validation. No compose up, DB writes or nginx changes."""
from pathlib import Path
from urllib.parse import urlsplit
import argparse,os,re,stat,subprocess
def main():
    parser=argparse.ArgumentParser();parser.add_argument('env',type=Path);args=parser.parse_args()
    p=args.env
    if not p.is_file() or p.is_symlink() or stat.S_IMODE(p.stat().st_mode)&0o077:
        raise SystemExit('dedicated regular env file with permissions 0600 required')
    env={}
    for line in p.read_text().splitlines():
        if not line.strip() or line.lstrip().startswith('#'):continue
        k,sep,v=line.partition('=')
        if not sep or k in env or k not in ('GAME19_DB_PASSWORD','GAME19_ORIGIN','GAME19_PREFIX'):
            raise SystemExit('unexpected env entry')
        env[k]=v
    if not re.fullmatch(r'[0-9a-f]{64}',env.get('GAME19_DB_PASSWORD','')):
        raise SystemExit('generate dedicated 64 hex character secret')
    origin=env.get('GAME19_ORIGIN','');u=urlsplit(origin)
    prefix=env.get('GAME19_PREFIX','')
    if prefix not in ('','/economy'):raise SystemExit('unsupported mount path')
    if prefix and origin!='https://stocks-lab.ru':raise SystemExit('economy path requires exact stocks-lab.ru HTTPS origin')
    if not prefix and u.hostname=='stocks-lab.ru':raise SystemExit('main site requires /economy prefix')
    if u.scheme!='https' or not u.hostname or u.hostname.endswith('.invalid') or u.hostname in ('localhost','127.0.0.1','www.stocks-lab.ru','portfolio.stocks-lab.ru','bonds.stocks-lab.ru') or u.username or u.password or u.port or u.path or u.query or u.fragment or origin!=f'https://{u.hostname}' or not re.fullmatch(r'[a-z0-9.-]+',u.hostname):
        raise SystemExit('approved separate HTTPS hostname required')
    # Explicit environment prevents inherited variables overriding validated file.
    child={k:v for k,v in os.environ.items() if not k.startswith(('GAME19_','COMPOSE_'))}
    child.update(env)
    compose=Path(__file__).with_name('compose.yml')
    subprocess.run(['docker','compose','--project-name','economy-game19-beta','--env-file',str(p.resolve()),'-f',str(compose),'config','--quiet'],env=child,check=True)
    print('GAME19 PREFLIGHT PASS: syntax and isolated configuration only; no service started')
if __name__=='__main__':main()
