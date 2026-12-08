"""In-memory game session; network and persistence are separate."""
from dataclasses import dataclass, field
from .core import CB, Fin, State, advance, npc, start, validate

@dataclass
class Session:
    state: State
    mode: str
    players: dict[str,str]
    pending: dict = field(default_factory=dict)
    history: list = field(default_factory=list)

    @classmethod
    def create(cls, mode, owner, role, seed=20261208):
        if mode not in ('solo','cooperative') or role not in ('cb','fin') or not owner: raise ValueError('invalid session')
        return cls(start(seed),mode,{role:owner})

    def join(self, player, role):
        if self.mode!='cooperative' or role not in ('cb','fin') or role in self.players or player in self.players.values() or not player or self.state.turn or self.pending: raise ValueError('cannot join')
        self.players[role]=player

    def active_players(self):
        return {r:p for r,p in self.players.items() if not (self.state.institutions.cb_departed if r=='cb' else self.state.institutions.fin_departed)}

    def submit(self, player, role, turn, decision):
        if turn!=self.state.turn or self.active_players().get(role)!=player or not player: raise ValueError('stale or unauthorized')
        if self.state.turn>=49: raise ValueError('campaign ended')
        if self.mode=='cooperative' and len(self.players)!=2: raise ValueError('waiting for second player')
        if role in self.pending: raise ValueError('already submitted')
        if role=='cb' and type(decision) is CB: validate(decision,Fin())
        elif role=='fin' and type(decision) is Fin: validate(CB(self.state.rate),decision)
        else: raise ValueError('wrong decision type')
        pending={**self.pending,role:decision}
        active=self.active_players()
        for other in ('cb','fin'):
            if other not in active: pending[other]=npc(self.state,other)
        if len(pending)<2:
            self.pending=pending; return None
        next_state, ledger=advance(self.state,pending['cb'],pending['fin'])
        self.history.append({'turn':turn,'decisions':pending,'ledger':ledger,'state':next_state})
        self.state=next_state; self.pending={}
        return ledger
