"""Fictional FX settlement sleeve. USD-equivalent bn, RUB trn.
Not actual available Russian reserves or actual budget-rule entitlement.
"""
from dataclasses import dataclass,field
from math import exp
from .core import clamp

@dataclass
class FXBook:
    cb_fx:float=40.
    fin_fx:float=3.
    fin_rub:float=.20
    bank_fx:float=15.
    cb_rub_issued:float=0.
    log:list=field(default_factory=list)
    def trade(self,role,amount,quote,facilities,day,stress):
        # Positive: authority buys FX; negative: authority sells FX.
        # All quantities executed against pre-trade indicative exchange rate.
        fx_attr='cb_fx' if role=='cb' else 'fin_fx'
        stock=getattr(self,fx_attr)
        conversion=quote/1000
        if amount>0:
            limit=self.bank_fx
            if role=='fin':limit=min(limit,self.fin_rub/conversion)
            qty=min(amount,limit)
        else:
            qty=-min(-amount,stock,max(0,facilities.cash-facilities.reserve_floor)/conversion)
        if abs(qty)<1e-10:return 0.,0.
        rub=qty*conversion
        setattr(self,fx_attr,stock+qty);self.bank_fx-=qty
        facilities.cash+=rub
        if role=='cb':self.cb_rub_issued+=rub
        else:self.fin_rub-=rub
        impact=clamp(.004*qty*(1+stress),-.012,.012)
        entry=dict(date=day.isoformat(),role=role,kind='fx_trade',fx_bn=qty,rub_trn=rub,quote=quote,log_impact=impact)
        self.log.append(entry);facilities.log.append(dict(entry))
        return qty,impact
    def view(self):
        return {k:getattr(self,k) for k in ('cb_fx','fin_fx','fin_rub','bank_fx','cb_rub_issued')}|{'fx_transactions':[dict(t) for t in self.log[-20:]]}
