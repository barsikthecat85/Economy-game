"""GAME-06 browser MVP. One process; server-owned isolated temporary sessions."""
from dataclasses import dataclass, asdict
from hashlib import sha256
from pathlib import Path
from threading import RLock
from time import monotonic
from typing import Literal
import json, os, re, secrets

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, FiniteFloat, Field

from .core import CB, Fin, VERSION, validate
from .session import Session
from .markets import market_snapshot
from .credit import firm_balance, bank_balances
from .fiscal import game_month, plan, debt_due
from . import __version__

ROOT=Path(__file__).resolve().parents[1]
ASSETS=ROOT/'economy'/'ui'
COOKIE='economy_browser'
WEB_VERSION='0.6.0'
TOKEN=re.compile(r'^[A-Za-z0-9_-]{43}$')

class NewGame(BaseModel):
    model_config=ConfigDict(extra='forbid',strict=True)
    role:Literal['cb','fin']
    name:str=Field(default='Новая кампания',min_length=1,max_length=64)
    seed:int|None=Field(default=None,ge=0,le=2**53-1)

class Decision(BaseModel):
    model_config=ConfigDict(extra='forbid',strict=True)
    turn:int=Field(ge=0,le=48)
    values:dict[str,FiniteFloat]

@dataclass
class Entry:
    owner:str
    name:str
    role:str
    session:Session
    initial:object
    touched:float

def owner_id(token):
    return sha256(token.encode()).hexdigest() if token and TOKEN.fullmatch(token) else None

def observed():
    return json.loads((ROOT/'data'/'start.json').read_text(encoding='utf-8'))['observed']

def period(turn):
    y,m=game_month(turn if turn<49 else 48)
    return f'{y:04d}-{m:02d}'

def series_point(s):
    return {'turn':s.turn,'period':'2026-12-08' if s.turn==0 else period(s.turn-1),
            **{k:getattr(s,k) for k in ('rate','inflation','gdp_growth','usd','stock_index','bond_index','corp_index','debt','fund','ruonia','unemployment','real_income')}}

def summary(key,e):
    s=e.session.state
    departed=e.role not in e.session.active_players()
    return {'id':key,'name':e.name,'role':e.role,'turn':s.turn,'period':period(s.turn),
            'ended':departed or s.turn>=49,'end_reason':'office_departure' if departed else 'completed' if s.turn>=49 else None}

def snapshot(key,e):
    g=e.session; s=g.state
    latest=g.history[-1]['ledger'] if g.history else None
    state=asdict(s)
    for k in ('seed','firms','banks','debt_lots','rate_lag','sector_indices'): state.pop(k,None)
    y,_=game_month(min(s.turn,48))
    principal,coupon=debt_due(s.debt_lots)
    return {**summary(key,e),'origin':'SIMULATED','engine_version':VERSION,'web_version':WEB_VERSION,
        'state':state,'observed':observed() if s.turn==0 else {},
        'market':market_snapshot(s),'firms':[{'name':f.name,**firm_balance(f)} for f in s.firms],
        'banks':bank_balances(s.banks,s.bank_liquidity,s.repo_outstanding),
        'budget_plan':plan(y),'debt_due_next':{'principal':principal,'coupon':coupon},
        'debt_calendar':[{'year':y+(i-1)//12,'bucket':i,'principal':sum(x.principal for x in s.debt_lots if (i-1)*12<x.months<=i*12)} for i in range(1,11)],
        'overdue_principal':sum(x.principal for x in s.debt_lots if x.months<=0),
        'latest':latest,'timeline':[series_point(e.initial)]+[series_point(h['state']) for h in g.history],
        'journal':[{'turn':h['state'].turn,'period':period(h['turn']),'decisions':{k:asdict(v) for k,v in h['decisions'].items()},
                    'events':h['ledger']['events'],'deficit':h['ledger']['deficit'],'board':h['ledger']['politics']['board'],
                    'bill':h['ledger']['politics']['fiscal_bill']} for h in g.history]}

def create_app(max_games=32,ttl=86400,secure_cookie=None):
    if max_games<1 or ttl<=0: raise ValueError('invalid session limits')
    if secure_cookie is None: secure_cookie=os.getenv('ECONOMY_SECURE_COOKIE','0')=='1'
    app=FastAPI(title='Economy Game',version=WEB_VERSION,docs_url=None,redoc_url=None,openapi_url=None)
    store={}; lock=RLock()

    @app.middleware('http')
    async def headers(request,call_next):
        response=await call_next(request)
        response.headers['Cache-Control']='no-store'
        response.headers['X-Content-Type-Options']='nosniff'
        response.headers['X-Frame-Options']='DENY'
        response.headers['Referrer-Policy']='no-referrer'
        response.headers['Content-Security-Policy']="default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'"
        return response

    def prune():
        now=monotonic()
        for k in [k for k,e in store.items() if now-e.touched>ttl]: del store[k]

    def mutation(request):
        # No CORS; browsers cannot send this custom header cross-site without preflight.
        if request.headers.get('x-economy-action')!='1' or request.headers.get('sec-fetch-site')=='cross-site':
            raise HTTPException(403,'Недопустимый источник запроса')

    def get_entry(key,request):
        prune(); e=store.get(key)
        if not e or e.owner!=owner_id(request.cookies.get(COOKIE)):
            raise HTTPException(404,'Кампания не найдена или истекла')
        e.touched=monotonic()
        return e

    @app.get('/')
    def index(): return FileResponse(ASSETS/'index.html')

    @app.get('/healthz')
    def health(): return {'status':'ok','web_version':WEB_VERSION,'engine_version':VERSION,'storage':'memory'}

    @app.get('/api/games')
    def games(request:Request):
        with lock:
            prune(); owner=owner_id(request.cookies.get(COOKIE))
            return {'games':[summary(k,e) for k,e in store.items() if e.owner==owner]}

    @app.post('/api/games',status_code=201)
    def create(body:NewGame,request:Request,response:Response):
        mutation(request)
        with lock:
            prune()
            if len(store)>=max_games: raise HTTPException(503,'Достигнут лимит временных кампаний')
            name=body.name.strip()
            if not name: raise HTTPException(422,'Введите название кампании')
            token=request.cookies.get(COOKIE)
            owner=owner_id(token)
            if owner is None:
                token=secrets.token_urlsafe(32); owner=owner_id(token)
            if sum(e.owner==owner for e in store.values())>=8: raise HTTPException(409,'Не более восьми кампаний на браузер')
            key=secrets.token_urlsafe(18)
            seed=body.seed if body.seed is not None else secrets.randbits(53)
            g=Session.create('solo',owner,body.role,seed)
            e=Entry(owner,name,body.role,g,g.state,monotonic())
            result=snapshot(key,e)
            store[key]=e
            response.set_cookie(COOKIE,token,httponly=True,secure=secure_cookie,samesite='strict',max_age=int(ttl),path='/')
            return result

    @app.get('/api/games/{key}')
    def game(key:str,request:Request):
        with lock: return snapshot(key,get_entry(key,request))

    @app.post('/api/games/{key}/decision')
    def decision(key:str,body:Decision,request:Request):
        mutation(request)
        with lock:
            e=get_entry(key,request); g=e.session
            if body.turn!=g.state.turn or summary(key,e)['ended']:
                raise HTTPException(409,'Ход уже завершён или кампания окончена')
            allowed=set(CB.__dataclass_fields__ if e.role=='cb' else Fin.__dataclass_fields__)
            if set(body.values)-allowed: raise HTTPException(422,'Недопустимые параметры должности')
            if e.role=='cb' and 'rate' not in body.values: raise HTTPException(422,'Укажите ключевую ставку')
            try:
                # All economic logic and role checks remain in existing Session/core.
                d=CB(**body.values) if e.role=='cb' else Fin(**body.values)
                if e.role=='cb': validate(d,Fin())
                else: validate(CB(g.state.rate),d)
            except (TypeError,ValueError) as exc: raise HTTPException(422,str(exc)) from exc
            g.submit(e.owner,e.role,body.turn,d)
            return snapshot(key,e)

    @app.delete('/api/games/{key}',status_code=204)
    def remove(key:str,request:Request):
        mutation(request)
        with lock:
            get_entry(key,request); del store[key]
        return Response(status_code=204)

    app.mount('/assets',StaticFiles(directory=ASSETS),name='assets')
    return app

app=create_app()
