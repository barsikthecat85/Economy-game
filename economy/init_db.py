import os
from .persistence import DB
if __name__=='__main__':
    DB(os.environ['ECONOMY_DATABASE_URL']).init()
    print('Economy Game schema ready')
