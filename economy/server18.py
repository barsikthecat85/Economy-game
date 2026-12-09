"""Versioned cooperative research API. Not mounted by economy.server."""
from pathlib import Path
from threading import BoundedSemaphore
from urllib.parse import urlsplit
import json,os
from fastapi import FastAPI,Depends,HTTPException,Request,Response
from fastapi.responses import FileResponse,JSONResponse,HTMLResponse,RedirectResponse
from .terminal18 import CooperativeHeadquarters
from .terminal17 import RESPONSIVE17
from .headquarters15 import CSS,JS
from starlette.middleware.trustedhost import TrustedHostMiddleware
from psycopg import OperationalError
from psycopg.errors import LockNotAvailable,QueryCanceled,TooManyConnections,UndefinedTable
from .persistence import LOGIN,DBBusy,digest
from .saves18 import exact,no_duplicates,reject_constant,VERSION
from .storage18 import ResearchDB,Conflict,Missing,Unavailable

COOKIE='economy_research18_v2'
API='/api/v2'
ASSETS=Path(__file__).with_name('ui18')
MAX_BODY=16384

def build_app(dsn=None,origin=None,secure=None,base_path=None):
    prefix=os.environ.get('ECONOMY_RESEARCH18_PREFIX','') if base_path is None else base_path
    if prefix not in ('','/economy'):raise ValueError('unsupported research path')
    api=prefix+API;cookie_path=prefix+'/'
    db=ResearchDB(dsn if dsn is not None else os.environ.get('ECONOMY_RESEARCH18_DSN'))
    origin=origin if origin is not None else os.environ.get('ECONOMY_RESEARCH18_ORIGIN','')
    parsed=urlsplit(origin)
    if parsed.scheme not in ('http','https') or not parsed.hostname or parsed.path or parsed.query or parsed.fragment or parsed.username or parsed.password:
        raise ValueError('explicit research origin required')
    if parsed.scheme=='http' and parsed.hostname not in ('127.0.0.1','localhost','::1'):
        raise ValueError('HTTP allowed only on loopback')
    if secure is None:secure=parsed.scheme=='https'
    if parsed.scheme=='https' and not secure:raise ValueError('HTTPS requires secure cookie')
    if parsed.scheme=='http' and secure:raise ValueError('loopback HTTP requires non-secure test cookie')
    app=FastAPI(docs_url=None,redoc_url=None,openapi_url=None)
    if prefix:app.router.redirect_slashes=False
    app.add_middleware(TrustedHostMiddleware,allowed_hosts=[parsed.hostname])
    auth_slots=BoundedSemaphore(2)

    @app.middleware('http')
    async def headers(req,call_next):
        r=await call_next(req)
        r.headers.update({'Cache-Control':'no-store','X-Content-Type-Options':'nosniff','X-Frame-Options':'DENY',
            'Referrer-Policy':'no-referrer','Content-Security-Policy':"default-src 'self'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src 'self' data:; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'"})
        return r
    @app.exception_handler(Conflict)
    async def conflict(req,exc):return JSONResponse({'detail':'Конфликт решения, версии или приглашения'},409)
    @app.exception_handler(Missing)
    async def missing(req,exc):return JSONResponse({'detail':'Кампания не найдена'},404)
    @app.exception_handler(ValueError)
    @app.exception_handler(TypeError)
    @app.exception_handler(OverflowError)
    async def invalid(req,exc):return JSONResponse({'detail':'Недопустимые параметры'},422)
    @app.exception_handler(DBBusy)
    @app.exception_handler(Unavailable)
    @app.exception_handler(OperationalError)
    @app.exception_handler(LockNotAvailable)
    @app.exception_handler(QueryCanceled)
    @app.exception_handler(TooManyConnections)
    @app.exception_handler(UndefinedTable)
    async def busy(req,exc):return JSONResponse({'detail':'Хранилище недоступно, повторите запрос с тем же идентификатором'},503)

    async def body(req:Request):
        if req.headers.get('origin')!=origin or req.headers.get('x-economy-action')!='1' or req.headers.get('sec-fetch-site')=='cross-site':
            raise HTTPException(403,'Недопустимый источник запроса')
        if req.headers.get('content-type','').split(';',1)[0].strip().lower()!='application/json':
            raise HTTPException(415,'Требуется JSON')
        data=bytearray()
        async for part in req.stream():
            if len(data)+len(part)>MAX_BODY:raise HTTPException(413,'Запрос слишком велик')
            data.extend(part)
        try:
            result=json.loads(data.decode('utf-8'),object_pairs_hook=no_duplicates,parse_constant=reject_constant)
        except (ValueError,UnicodeError,RecursionError):raise HTTPException(422,'Недопустимый JSON') from None
        if type(result) is not dict:raise HTTPException(422,'Требуется объект JSON')
        return result

    def user(req:Request):
        u=db.user(req.cookies.get(COOKIE))
        if not u:raise HTTPException(401,'Войдите в аккаунт')
        return u
    def auth(data,response,register):
        exact(data,('login','password'))
        login=data['login'];password=data['password']
        if type(login) is not str or not LOGIN.fullmatch(login.lower()) or type(password) is not str or not 12<=len(password)<=128:
            raise HTTPException(422,'Недопустимый логин или пароль')
        login=login.lower()
        if not auth_slots.acquire(blocking=False):raise HTTPException(429,'Повторите позже')
        try:
            if not db.rate_limit('global:'+('register' if register else 'login'),60 if register else 240) or not db.rate_limit('login:'+digest(login),12):
                raise HTTPException(429,'Слишком много попыток')
            u=db.create_user(login,password) if register else db.authenticate(login,password)
            if not u:raise HTTPException(409 if register else 401,'Регистрация недоступна' if register else 'Неверный логин или пароль')
            raw=db.issue_session(u['id'])
            response.set_cookie(COOKIE,raw,httponly=True,secure=secure,samesite='strict',max_age=604800,path=cookie_path)
            return {'login':u['login']}
        finally:auth_slots.release()

    if prefix:
        @app.get(prefix,include_in_schema=False)
        def canonical_index():return RedirectResponse(prefix+'/',status_code=308)
    @app.get(prefix+'/')
    def index():
        return lobby('solo.html')
    @app.get(prefix+'/cooperative/')
    def cooperative_index():return lobby('index.html')
    def lobby(filename):
        if not prefix:return FileResponse(ASSETS/filename)
        page=(ASSETS/filename).read_text(encoding='utf-8')
        return HTMLResponse(page.replace('href="/research18.css"','href="'+prefix+'/research18.css"').replace('src="/research18.js"','src="'+prefix+'/research18.js"').replace('href="/cooperative/"','href="'+prefix+'/cooperative/"').replace('href="/"','href="'+prefix+'/"'))
    @app.get(prefix+'/research18.js')
    def js():return FileResponse(ASSETS/'research18.js',media_type='application/javascript')
    @app.get(prefix+'/research18.css')
    def css():return FileResponse(ASSETS/'research18.css',media_type='text/css')
    @app.get(prefix+'/terminal18.css')
    def terminal_css():return Response(CSS+RESPONSIVE17+(ASSETS/'command21.css').read_text(encoding='utf-8')+'\n.cap-actual{color:#62d5a5}.cap-goal{color:#f5bd71}#network-context{padding:10px 0;border-bottom:1px solid var(--line)}',media_type='text/css')
    @app.get(prefix+'/terminal18.js')
    def terminal_js():return Response(JS+'\n'+(ASSETS/'terminal18.js').read_text(encoding='utf-8'),media_type='application/javascript')
    @app.get(prefix+'/healthz')
    def health():
        db.health()
        return {'status':'ok','api_version':2,'engine':VERSION,'storage':'isolated-postgresql'}
    @app.get(api+'/me')
    def me(u=Depends(user)):return {'login':u['login']}
    @app.post(api+'/register',status_code=201)
    def register(response:Response,data=Depends(body)):return auth(data,response,True)
    @app.post(api+'/login')
    def login(response:Response,data=Depends(body)):return auth(data,response,False)
    @app.post(api+'/logout',status_code=204)
    def logout(req:Request,data=Depends(body)):
        exact(data,())
        db.logout(req.cookies.get(COOKIE))
        r=Response(status_code=204);r.delete_cookie(COOKIE,path=cookie_path,secure=secure,httponly=True,samesite='strict')
        return r
    @app.get(api+'/campaigns')
    def campaigns(u=Depends(user)):return {'campaigns':db.list(u['id'])}
    @app.post(api+'/solo',status_code=201)
    def solo(data=Depends(body),u=Depends(user)):
        exact(data,('request_id','name','role'))
        return db.create_solo(u['id'],data['request_id'],data['name'],data['role'])
    @app.post(api+'/campaigns',status_code=201)
    def create(data=Depends(body),u=Depends(user)):
        exact(data,('request_id','name','role','scenario','partner_login'))
        return db.create(u['id'],data['request_id'],data['name'],data['role'],data['scenario'],data['partner_login'])
    @app.post(api+'/campaigns/{key}/accept')
    def accept(key:str,data=Depends(body),u=Depends(user)):
        exact(data,())
        return db.accept(u['id'],key)
    @app.post(api+'/campaigns/{key}/invitation')
    def invitation(key:str,data=Depends(body),u=Depends(user)):
        exact(data,('action',))
        return db.invitation(u['id'],key,data['action'])
    @app.post(api+'/campaigns/{key}/renew')
    def renew(key:str,data=Depends(body),u=Depends(user)):
        exact(data,('revision','deadline'))
        return db.renew(u['id'],key,data['revision'],data['deadline'])
    @app.get(api+'/campaigns/{key}/terminal',response_class=HTMLResponse)
    def terminal(key:str,u=Depends(user)):
        with db.tx() as c:
            row=db.member(c,key,u['id'],True)
            status=db.summary(row,u['id'])
            x=db.load(c,row);role=row['role']
            h=CooperativeHeadquarters(role,session=x.session);h.revision=x.revision
            h.journal=[{'date':record['date'],'role':role,'rate':record['moves'][role]['decision'].get('rate') if role=='cb' else None,
                        'actions':', '.join(o['kind'] for o in record['moves'][role]['orders']) or 'Нет заявок',
                        'fiscal_changes':record['moves'][role]['decision'] if role=='fin' else {},
                        'next_date':record['next_date']} for record in x.history]
            page=h.page(network=status|{'submitted':role in x.pending,'observation_only':not x.session.finished() and (role not in x._active() if status['mode']=='solo' else not x._active())})
            if status['mode']=='cooperative':page=page.replace('href="/"','href="/cooperative/"')
            if prefix:
                page=page.replace('href="/terminal18.css"','href="'+prefix+'/terminal18.css"').replace('src="/terminal18.js"','src="'+prefix+'/terminal18.js"').replace('href="/"','href="'+prefix+'/"').replace('href="/cooperative/"','href="'+prefix+'/cooperative/"')
            return HTMLResponse(page)
    @app.get(api+'/campaigns/{key}')
    def game(key:str,u=Depends(user)):return db.view(u['id'],key)
    @app.post(api+'/campaigns/{key}/decisions')
    def move(key:str,data=Depends(body),u=Depends(user)):
        exact(data,('request_id','revision','move'))
        return db.submit(u['id'],key,data['request_id'],data['revision'],data['move'])
    @app.post(api+'/campaigns/{key}/observe')
    def observe(key:str,data=Depends(body),u=Depends(user)):
        exact(data,('request_id','revision'))
        return db.observe(u['id'],key,data['request_id'],data['revision'])
    return app

def factory():return build_app()
