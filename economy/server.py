"""GAME-07 production candidate, mounted under /economy/. PostgreSQL authoritative."""
from dataclasses import asdict
from pathlib import Path
from threading import BoundedSemaphore
from typing import Literal
import os, secrets, json
from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field
from psycopg.errors import LockNotAvailable, QueryCanceled, TooManyConnections
from psycopg.types.json import Jsonb
from .core import CB,Fin,VERSION,validate,encode
from .web import snapshot, Entry
from .persistence import (DB,DBBusy,LOGIN,token,digest,valid_token,lock_user,quota,create_game,game_row,load_session,state,jsonstate,decision,finished,score)

PREFIX='/economy'
COOKIE='economy_auth_v1'
WEB_VERSION='0.7.0'
ASSETS=Path(__file__).with_name('ui')
class Strict(BaseModel):
    model_config=ConfigDict(extra='forbid',strict=True)
class Credentials(Strict):
    login:str=Field(min_length=3,max_length=32)
    password:str=Field(min_length=12,max_length=128)
class New(Strict):
    name:str=Field(min_length=1,max_length=64)
    role:Literal['cb','fin']
    mode:Literal['solo','cooperative','competition']='solo'
class Join(Strict):
    invite:str=Field(min_length=43,max_length=43)
class Move(Strict):
    turn:int=Field(ge=0,le=48)
    values:dict[str,float]=Field(max_length=16)

def build_app(dsn=None,secure=None):
    db=DB(dsn or os.environ.get('ECONOMY_DATABASE_URL'))
    secure=os.getenv('ECONOMY_SECURE_COOKIE','1')=='1' if secure is None else secure
    origin=os.getenv('ECONOMY_ORIGIN','')
    root=FastAPI(docs_url=None,redoc_url=None,openapi_url=None)
    app=FastAPI(docs_url=None,redoc_url=None,openapi_url=None)
    auth_slots=BoundedSemaphore(2)
    @root.middleware('http')
    async def headers(req,call_next):
        r=await call_next(req)
        r.headers.update({'Cache-Control':'no-store','X-Content-Type-Options':'nosniff','X-Frame-Options':'DENY','Referrer-Policy':'no-referrer','Content-Security-Policy':"default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'"})
        return r
    @app.exception_handler(DBBusy)
    @app.exception_handler(TooManyConnections)
    @app.exception_handler(LockNotAvailable)
    @app.exception_handler(QueryCanceled)
    async def busy(req,exc):
        from fastapi.responses import JSONResponse
        return JSONResponse({'detail':'Сервер занят, повторите запрос'},status_code=503)
    def mutation(req):
        if req.headers.get('x-economy-action')!='1' or req.headers.get('sec-fetch-site')=='cross-site' or (origin and req.headers.get('origin')!=origin):
            raise HTTPException(403,'Недопустимый источник запроса')
    def user(req):
        u=db.user(req.cookies.get(COOKIE))
        if not u: raise HTTPException(401,'Войдите в аккаунт')
        return u
    def auth(req,body,response,register):
        mutation(req)
        login=body.login.lower()
        if not LOGIN.fullmatch(login): raise HTTPException(422,'Логин: 3–32 латинских символа, цифры или _')
        if not auth_slots.acquire(blocking=False): raise HTTPException(429,'Повторите позже')
        try:
            # Bound expensive operations globally as well as by login. Proxy address not trusted.
            if not db.rate_limit('global:'+('register' if register else 'login'),60 if register else 240) or not db.rate_limit('login:'+digest(login),12):
                raise HTTPException(429,'Слишком много попыток')
            u=db.create_user(login,body.password) if register else db.authenticate(login,body.password)
            if not u: raise HTTPException(409 if register else 401,'Регистрация недоступна' if register else 'Неверный логин или пароль')
            raw=db.issue_session(u['id'])
            response.set_cookie(COOKIE,raw,httponly=True,secure=secure,samesite='strict',max_age=604800,path=PREFIX+'/')
            return {'login':u['login']}
        finally: auth_slots.release()
    def entry(c,row,uid):
        g=load_session(c,row)
        out=snapshot(row['id'],Entry(uid,row['name'],row['role'],g,state(row['initial_state']),0))
        out.update(web_version=WEB_VERSION,mode=row['mode'],waiting_for_partner=g.mode=='cooperative' and len(g.players)<2,
                   submitted=row['role'] in g.pending,contest_id=row['contest_id'],can_delete=row['mode']=='solo')
        # Never expose pending choices or seed.
        return out
    def member(c,key,uid,lock=False):
        row=game_row(c,key,uid,lock)
        if not row: raise HTTPException(404,'Кампания не найдена')
        if row['engine']!=VERSION: raise HTTPException(409,'Версия кампании несовместима')
        return row

    @app.get('/')
    def index(): return FileResponse(ASSETS/'index.html')
    @app.get('/healthz')
    def health():
        with db.tx() as c: c.execute("SELECT 1 FROM eg_users LIMIT 1")
        return {'status':'ok','web_version':WEB_VERSION,'engine_version':VERSION,'storage':'postgresql'}
    @app.get('/api/me')
    def me(req:Request): return {'login':user(req)['login']}
    @app.post('/api/register',status_code=201)
    def register(body:Credentials,req:Request,response:Response): return auth(req,body,response,True)
    @app.post('/api/login')
    def login(body:Credentials,req:Request,response:Response): return auth(req,body,response,False)
    @app.post('/api/logout',status_code=204)
    def logout(req:Request):
        mutation(req); db.logout(req.cookies.get(COOKIE))
        r=Response(status_code=204); r.delete_cookie(COOKIE,path=PREFIX+'/',secure=secure,httponly=True,samesite='strict'); return r
    @app.get('/api/games')
    def games(req:Request):
        u=user(req)
        with db.tx() as c:
            rows=c.execute("""SELECT g.id,g.name,g.mode,g.turn,g.state,p.role FROM eg_games g JOIN eg_players p ON p.game_id=g.id
                WHERE p.user_id=%s ORDER BY g.created_at DESC""",(u['id'],)).fetchall()
            return {'games':[{'id':r['id'],'name':r['name'],'mode':r['mode'],'turn':r['turn'],'role':r['role'],'ended':finished(state(r['state']),r['role']),'can_delete':r['mode']=='solo'} for r in rows]}
    @app.post('/api/games',status_code=201)
    def new(body:New,req:Request):
        mutation(req); u=user(req); uid=u['id']; name=body.name.strip()
        if not name: raise HTTPException(422,'Введите название')
        with db.tx() as c:
            lock_user(c,uid)
            if not quota(c,uid): raise HTTPException(409,'Лимит: 8 кампаний')
            seed=secrets.randbits(53); invite=token() if body.mode!='solo' else None; contest=None
            if body.mode=='competition':
                contest=token()
                c.execute("INSERT INTO eg_contests(id,owner_id,name,role,seed,engine,invite_hash) VALUES(%s,%s,%s,%s,%s,%s,%s)",(contest,uid,name,body.role,seed,VERSION,digest(invite)))
            key=create_game(c,uid,name,body.role,body.mode,seed,contest,invite if body.mode=='cooperative' else None)
            out=entry(c,member(c,key,uid),uid)
            if invite: out['invite']=invite
            return out
    @app.post('/api/join',status_code=201)
    def join(body:Join,req:Request):
        mutation(req); uid=user(req)['id']
        if not valid_token(body.invite): raise HTTPException(404,'Приглашение недействительно')
        h=digest(body.invite)
        with db.tx() as c:
            lock_user(c,uid)
            if not quota(c,uid): raise HTTPException(409,'Лимит: 8 кампаний')
            g=c.execute("SELECT * FROM eg_games WHERE invite_hash=%s AND mode='cooperative' FOR UPDATE",(h,)).fetchone()
            if g:
                if g['engine']!=VERSION: raise HTTPException(409,'Версия кампании несовместима')
                s=load_session(c,g,False)
                role='fin' if 'cb' in s.players else 'cb'
                try: s.join(uid,role)
                except ValueError: raise HTTPException(409,'Приглашение уже использовано или роль занята')
                c.execute("INSERT INTO eg_players VALUES(%s,%s,%s)",(g['id'],role,uid))
                c.execute("UPDATE eg_games SET invite_hash=NULL WHERE id=%s",(g['id'],))
                return entry(c,member(c,g['id'],uid),uid)
            contest=c.execute("SELECT * FROM eg_contests WHERE invite_hash=%s FOR UPDATE",(h,)).fetchone()
            if not contest or contest['engine']!=VERSION: raise HTTPException(404,'Приглашение недействительно')
            if c.execute("SELECT 1 FROM eg_games WHERE contest_id=%s AND owner_id=%s",(contest['id'],uid)).fetchone(): raise HTTPException(409,'Вы уже участвуете')
            key=create_game(c,uid,contest['name'],contest['role'],'competition',contest['seed'],contest['id'])
            return entry(c,member(c,key,uid),uid)
    @app.post('/api/games/{key}/invite')
    def invite(key:str,req:Request):
        mutation(req); uid=user(req)['id']
        with db.tx() as c:
            row=member(c,key,uid,True)
            if row['owner_id']!=uid: raise HTTPException(403,'Только организатор')
            raw=token()
            if row['mode']=='cooperative' and row['turn']==0 and row['invite_hash']:
                c.execute("UPDATE eg_games SET invite_hash=%s WHERE id=%s",(digest(raw),key))
            elif row['mode']=='competition':
                c.execute("UPDATE eg_contests SET invite_hash=%s WHERE id=%s AND owner_id=%s",(digest(raw),row['contest_id'],uid))
            else: raise HTTPException(409,'Приглашение недоступно')
            return {'invite':raw}
    @app.get('/api/games/{key}')
    def game(key:str,req:Request):
        uid=user(req)['id']
        with db.tx() as c:
            # Lock makes snapshot consistent across multiple queries.
            return entry(c,member(c,key,uid,True),uid)
    @app.post('/api/games/{key}/decision')
    def move(key:str,body:Move,req:Request):
        mutation(req); uid=user(req)['id']
        with db.tx() as c:
            row=member(c,key,uid,True)
            s=load_session(c,row,False); role=row['role']
            if body.turn!=s.state.turn or finished(s.state,role) or role in s.pending: raise HTTPException(409,'Решение уже принято или кампания окончена')
            allowed=set((CB if role=='cb' else Fin).__dataclass_fields__)
            if set(body.values)-allowed or role=='cb' and 'rate' not in body.values: raise HTTPException(422,'Недопустимые параметры должности')
            try:
                d=decision(role,body.values)
                if role=='cb': validate(d,Fin())
                else: validate(CB(s.state.rate),d)
            except (TypeError,ValueError) as exc: raise HTTPException(422,str(exc))
            try: ledger=s.submit(uid,role,body.turn,d)
            except ValueError as exc: raise HTTPException(409,str(exc))
            c.execute("INSERT INTO eg_decisions VALUES(%s,%s,%s,%s)",(key,body.turn,role,Jsonb(asdict(d))))
            if ledger is not None:
                h=s.history[-1]
                decisions={k:asdict(v) for k,v in h['decisions'].items()}
                c.execute("INSERT INTO eg_turns VALUES(%s,%s,%s,%s,%s,%s)",(key,s.state.turn,jsonstate(s.state),Jsonb(ledger),Jsonb(decisions),digest(encode(s.state))))
                c.execute("UPDATE eg_games SET state=%s,turn=%s WHERE id=%s",(jsonstate(s.state),s.state.turn,key))
            return entry(c,member(c,key,uid),uid)
    @app.delete('/api/games/{key}',status_code=204)
    def delete(key:str,req:Request):
        mutation(req); uid=user(req)['id']
        with db.tx() as c:
            row=member(c,key,uid,True)
            if row['mode']!='solo': raise HTTPException(409,'Удаление совместных и турнирных игр отключено')
            c.execute("DELETE FROM eg_games WHERE id=%s",(key,))
        return Response(status_code=204)
    @app.get('/api/games/{key}/results')
    def results(key:str,req:Request):
        uid=user(req)['id']
        with db.tx() as c:
            row=member(c,key,uid,True)
            if not row['contest_id']: raise HTTPException(404,'Не турнир')
            # Do not expose opponents' paths or scores before own campaign ends.
            if not finished(state(row['state']),row['role']): raise HTTPException(409,'Результаты доступны после завершения вашей кампании')
            rows=c.execute("""SELECT u.login,g.state,g.turn,p.role FROM eg_games g JOIN eg_players p ON p.game_id=g.id
              JOIN eg_users u ON u.id=p.user_id WHERE g.contest_id=%s""",(row['contest_id'],)).fetchall()
            scores=[]
            for r in rows:
                s=state(r['state'])
                if finished(s,r['role']): scores.append({'login':r['login'],'turn':s.turn,'completed':s.turn==49,'score':score(s,r['role'])})
            return {'results':sorted(scores,key=lambda x:(not x['completed'],-x['score'],x['login']))}
    app.mount('/assets',StaticFiles(directory=ASSETS),name='assets')
    root.mount(PREFIX,app)
    return root

def factory(): return build_app()
