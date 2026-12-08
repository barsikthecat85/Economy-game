"""Conservative Nginx server discovery; only active configs from nginx -T."""
import re, pathlib, sys, json, os, stat, tempfile

# Match comments/quoted tokens before structural braces; fail on ambiguous configs.
TOKEN=re.compile(r"""\s+|\#[^\n]*|'(?:\\.|[^'\\])*'|"(?:\\.|[^"\\])*"|[{};]|(?:\\.|[^\s{};#'"\\])+""")
MARK=re.compile(r'^# configuration file (/.+):\s*$',re.M)
INCLUDE='include /etc/nginx/economy-game/location.conf;'

def lex(s):
    end=0
    for m in TOKEN.finditer(s):
        if m.start()!=end: raise ValueError('unsupported nginx syntax')
        end=m.end(); t=m.group()
        if not t.isspace() and not t.startswith('#'): yield t,m.start(),m.end()
    if end!=len(s): raise ValueError('unsupported nginx syntax')

def plain(t): return t[1:-1] if t.startswith(("'",'"')) else t

def blocks(s):
    stack=[]; words=[]; found=[]
    for t,a,b in lex(s):
        if t=='{':
            if not words: raise ValueError('anonymous block')
            stack.append({'name':words[0],'args':words[1:],'open':b,'direct':[]})
            words=[]
        elif t==';':
            if stack and words: stack[-1]['direct'].append(tuple(map(plain,words)))
            words=[]
        elif t=='}':
            if words or not stack: raise ValueError('invalid block')
            block=stack.pop()
            if block['name']=='server':
                block['close']=a; found.append(block)
            words=[]
        else: words.append(t)
    if stack or words: raise ValueError('incomplete config')
    return found

def discover(dump):
    markers=list(MARK.finditer(dump))
    if not markers: raise ValueError('nginx -T did not list configuration files')
    candidates=[]; seen=set()
    for i,m in enumerate(markers):
        path=pathlib.Path(m.group(1)).resolve()
        if path in seen: continue
        seen.add(path)
        # Read actual active file rather than parsing concatenation separators.
        # Read external active includes (e.g. Certbot options), never edit them.
        content=path.read_text()
        # Refuse any explicit existing path or zone; no guessing precedence.
        if re.search(r'/economy(?:/|\s|[;"\']|$)|economy_(?:req|conn)_v1',content):
            raise ValueError('existing economy route or zone; manual review required')
        for b in blocks(content):
            names=[v for d in b['direct'] if d[0]=='server_name' for v in d[1:]]
            listens=[d[1] for d in b['direct'] if d[0]=='listen' and len(d)>1]
            ssl=any(re.search(r'(?:^|:)443$',x) for x in listens)
            if 'stocks-lab.ru' in names and ssl:
                if not path.is_relative_to('/etc/nginx'): raise ValueError('HTTPS target outside /etc/nginx; manual review required')
                candidates.append((path,b['close']))
    if len(candidates)!=1: raise ValueError('expected exactly one explicit HTTPS stocks-lab.ru server block')
    return candidates[0]

def insert(s,offset):
    if s[offset]!='}': raise ValueError('server close not found')
    if INCLUDE in s: raise ValueError('already configured')
    return s[:offset]+'\n    '+INCLUDE+'\n'+s[offset:]

def atomic(path,content):
    p=pathlib.Path(path); st=p.stat()
    if not stat.S_ISREG(st.st_mode): raise ValueError('not regular file')
    fd,tmp=tempfile.mkstemp(prefix='.economy-',dir=p.parent)
    try:
        with os.fdopen(fd,'wb') as f:
            f.write(content); f.flush(); os.fsync(f.fileno())
        os.chown(tmp,st.st_uid,st.st_gid); os.chmod(tmp,stat.S_IMODE(st.st_mode))
        os.replace(tmp,p)
    finally:
        if os.path.exists(tmp): os.unlink(tmp)

if __name__=='__main__':
    cmd=sys.argv[1]
    if cmd=='discover':
        path,offset=discover(pathlib.Path(sys.argv[2]).read_text())
        print(json.dumps({'path':str(path),'offset':offset}))
    elif cmd=='insert':
        path,offset=discover(pathlib.Path(sys.argv[2]).read_text())
        atomic(path,insert(path.read_text(),offset).encode())
    else: raise SystemExit('unsupported command')
