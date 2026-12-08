"""Static offline briefing preview. No forms, server or production integration."""
from html import escape
from .game12 import AuthoritySession

def briefing(session,role):
    if role not in ('cb','fin'):raise ValueError('role')
    v=session.view();h=v['context_help']
    def info(label,body):
        return '<details class="help"><summary aria-label="'+escape('Справка: '+label,quote=True)+'">ⓘ</summary><p>'+escape(body)+'</p></details>'
    rows=[]
    for k,t in h['actions'].items():
        if t['role']==role:rows.append('<li><strong>'+escape(t['label'])+'</strong> '+info(t['label'],t['help'])+'<small>Ресурс: '+str(t['staff_cost'])+'; рассмотрение: '+str(t['review_days'])+' дн.</small></li>')
    a=v['authority'];metrics={**a['facilities'],**{k:x for k,x in a.items() if isinstance(x,(int,float))},**{k:x for k,x in v['capitalization'].items() if k in h['metrics']}}
    stats=[]
    for k,x in metrics.items():
        stats.append('<li>'+escape(k)+' '+info(k,h['metrics'][k]['help'])+'<strong>'+escape(str(round(x,4) if type(x) is float else x))+'</strong></li>')
    return '<!doctype html><html lang="ru"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>GAME-12</title><style>body{font:16px system-ui;background:#111a24;color:#eef3f6;max-width:760px;margin:auto;padding:16px}li{padding:10px;border-bottom:1px solid #456;list-style:none}small,strong{display:block}details{display:inline-block}summary{cursor:pointer;color:#76c8d1}p{line-height:1.5}ul{padding:0}</style><h1>GAME-12 · исследовательская сводка</h1><p>'+escape(v['date'])+' · Только просмотр, не совершает операции.</p><h2>Инструменты</h2><ul>'+''.join(rows)+'</ul><h2>Показатели</h2><ul>'+''.join(stats)+'</ul></html>'
if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser();p.add_argument('--role',choices=['cb','fin'],default='cb')
    print(briefing(AuthoritySession.create(),p.parse_args().role))
