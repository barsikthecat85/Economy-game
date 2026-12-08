import importlib.util
from pathlib import Path
import subprocess, unittest
ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('nginx_target',ROOT/'deploy/nginx_target.py')
ng=importlib.util.module_from_spec(spec); spec.loader.exec_module(ng)

class DeployTests(unittest.TestCase):
    def test_shell_syntax(self):
        for p in (ROOT/'deploy').glob('*.sh'):
            subprocess.run(['bash','-n',str(p)],check=True)
    def test_nginx_exact_block(self):
        text="""server {
            listen 80; server_name stocks-lab.ru;
            return 301 https://$host$request_uri;
        }
        server {
            listen 443 ssl; server_name stocks-lab.ru www.stocks-lab.ru;
            location / { proxy_pass http://127.0.0.1:8000; }
            # } not closing
            location ~ "foo{2}" { return 200 "}"; }
        }
        server { listen 443 ssl; server_name portfolio.stocks-lab.ru; }"""
        blocks=ng.blocks(text)
        self.assertEqual(len(blocks),3)
        second=blocks[1]
        new=ng.insert(text,second['close'])
        self.assertIn(ng.INCLUDE,new)
        self.assertEqual(new.replace('\n    '+ng.INCLUDE+'\n',''),text)
        with self.assertRaises(ValueError): ng.insert(new,second['close'])
    def test_ambiguous_parser(self):
        with self.assertRaises(ValueError): ng.blocks('server { listen 443;')
    def test_configuration_scope(self):
        p=(ROOT/'deploy/economy-location.conf').read_text()
        self.assertIn('location ^~ /economy/',p)
        self.assertIn('proxy_pass http://127.0.0.1:8765;',p)
        self.assertNotIn('proxy_pass http://127.0.0.1:8765/;',p)
        self.assertIn('client_max_body_size 32k',p)
        u=(ROOT/'deploy/economy-game.service').read_text()
        for value in ('MemoryMax=350M','MemoryHigh=280M','CPUQuota=50%','--workers 1','--limit-concurrency 12','User=economy_game'):
            self.assertIn(value,u)
