"""Local Foundry HTTP asset cache manager. Python 3.10+, Docker Compose."""
import argparse
import ipaddress
import json
import os
from pathlib import Path
import subprocess
import sys
from urllib.parse import urlsplit

ROOT = Path(os.environ.get('FOUNDRY_CACHE_HOME', Path.home() / '.foundry-cache')).resolve()
DEFAULT = {'servers': [], 'quota_mib': 20480, 'max_object_mib': 2048}


def origin(value):
    u = urlsplit(value)
    if u.scheme != 'http' or not u.hostname or u.username or u.password or u.path not in ('', '/') or u.query or u.fragment:
        raise ValueError('Provide an HTTP origin only, e.g. http://192.0.2.10:30000')
    # MVP deliberately limits origins to IPv4 to keep ACLs exact and predictable.
    host = str(ipaddress.IPv4Address(u.hostname))
    port = u.port if u.port is not None else 80
    if not 1 <= port <= 65535:
        raise ValueError('Invalid port')
    return f'http://{host}:{port}'


def load():
    p = ROOT / 'config.json'
    return json.loads(p.read_text()) if p.exists() else dict(DEFAULT)


def atomic(path, content):
    tmp = path.with_suffix(path.suffix + '.tmp')
    tmp.write_text(content, encoding='utf-8')
    tmp.replace(path)


def render(c):
    servers = sorted(set(origin(s) for s in c['servers']))
    quota, maximum = int(c['quota_mib']), int(c['max_object_mib'])
    if not 128 <= maximum <= quota <= 1048576:
        raise ValueError('Require 128 <= max object MiB <= quota MiB <= 1048576')
    lines = ['http_port 3128', 'acl assets urlpath_regex ^/assets/', 'acl methods method GET HEAD']
    for i, server in enumerate(servers):
        u = urlsplit(server)
        lines += [f'acl host{i} dst {u.hostname}/32', f'acl port{i} port {u.port}', f'http_access allow host{i} port{i} assets methods']
    lines += ['http_access deny all', 'cache_mem 128 MB', 'maximum_object_size_in_memory 512 KB', f'maximum_object_size {maximum} MB', f'cache_dir ufs /var/spool/squid {quota} 16 256', 'cache_swap_low 90', 'cache_swap_high 95', 'cache_replacement_policy lru', 'refresh_pattern . 0 0% 0', 'access_log stdio:/var/log/squid/access.log', 'visible_hostname foundry-cache']
    pac = 'function FindProxyForURL(url, host) {\n  var servers = ' + json.dumps(servers) + ';\n  for (var i=0; i<servers.length; i++) {\n    if (url.indexOf(servers[i]+"/assets/") === 0) return "PROXY 127.0.0.1:3128; DIRECT";\n  }\n  return "DIRECT";\n}\n'
    return '\n'.join(lines)+'\n', pac

COMPOSE = '''services:
  squid:
    image: ubuntu/squid:latest
    restart: unless-stopped
    ports:
      - "127.0.0.1:3128:3128"
    volumes:
      - ./generated/squid.conf:/etc/squid/squid.conf:ro
      - cache:/var/spool/squid
      - logs:/var/log/squid
  pac:
    image: nginx:alpine
    restart: unless-stopped
    ports:
      - "127.0.0.1:8089:80"
    volumes:
      - ./generated:/usr/share/nginx/html:ro
volumes:
  cache:
  logs:
'''
# Use the already demonstrated image tag by default; allow pinning a verified tag.
COMPOSE = COMPOSE.replace('ubuntu/squid:6.13-24.04_beta', 'ubuntu/squid:latest')


def compose(*args, check=True):
    return subprocess.run(['docker', 'compose', '-p', 'foundry-cache-cli', '-f', str(ROOT/'compose.yml'), *args], check=check)


def generate(c):
    squid, pac = render(c)
    ROOT.mkdir(parents=True, exist_ok=True)
    (ROOT/'generated').mkdir(exist_ok=True)
    atomic(ROOT/'config.json', json.dumps(c, indent=2)+'\n')
    atomic(ROOT/'generated'/'squid.conf', squid)
    atomic(ROOT/'generated'/'proxy.pac', pac)
    atomic(ROOT/'compose.yml', COMPOSE)


def apply(c):
    # No implicit restart or installation. Explicit start applies pending config.
    generate(c)
    print('Saved. Run foundry-cache start to apply changes.')


def main():
    p = argparse.ArgumentParser(prog='foundry-cache')
    sub = p.add_subparsers(dest='cmd', required=True)
    for name in ['install','start','stop','status','list','doctor','browser','restart']:
        sub.add_parser(name)
    for name in ['add','remove','test']:
        sub.add_parser(name).add_argument('url')
    s = sub.add_parser('config'); s.add_argument('--quota-mib', type=int); s.add_argument('--max-object-mib', type=int)
    s = sub.add_parser('logs'); s.add_argument('--follow', action='store_true')
    a = p.parse_args(); c = load()
    if a.cmd == 'install':
        generate(c); compose('pull'); print('Ready. Add a server, then start. Existing Docker installations are not modified.')
    elif a.cmd in ('add','remove'):
        u = origin(a.url); servers = set(c['servers']); (servers.add if a.cmd=='add' else servers.discard)(u); c['servers'] = sorted(servers); apply(c)
    elif a.cmd == 'list':
        print('\n'.join(c['servers']) or 'No servers registered')
    elif a.cmd == 'config':
        if a.quota_mib is None and a.max_object_mib is None: print(json.dumps(c, indent=2)); return
        if a.quota_mib is not None: c['quota_mib'] = a.quota_mib
        if a.max_object_mib is not None: c['max_object_mib'] = a.max_object_mib
        apply(c)
    elif a.cmd in ('start','restart'):
        generate(c); compose('run','--rm','--no-deps','--entrypoint','squid','squid','-k','parse'); compose('up','-d','--force-recreate')
    elif a.cmd == 'stop': compose('stop')
    elif a.cmd == 'status': compose('ps')
    elif a.cmd == 'logs': compose('exec','-T','squid','tail', *(['-f'] if a.follow else ['-n','30']), '/var/log/squid/access.log')
    elif a.cmd == 'browser': print('--proxy-pac-url="http://127.0.0.1:8089/proxy.pac"')
    elif a.cmd == 'doctor':
        print(f'Config: {ROOT}'); subprocess.run(['docker','info','--format','{{.ServerVersion}}'],check=True); compose('ps'); subprocess.run(['curl.exe' if os.name=='nt' else 'curl','--fail','--max-time','5','http://127.0.0.1:8089/proxy.pac'],check=True)
    elif a.cmd == 'test':
        u=urlsplit(a.url); base=origin(f'{u.scheme}://{u.netloc}')
        if base not in c['servers'] or not u.path.startswith('/assets/'): raise ValueError('Use an authorized asset URL from a registered server')
        subprocess.run(['curl.exe' if os.name=='nt' else 'curl','--fail','--max-time','15','-x','http://127.0.0.1:3128','--range','0-1023','-D','-','-o',os.devnull,a.url],check=True)

if __name__ == '__main__':
    try: main()
    except (ValueError, OSError, subprocess.CalledProcessError) as e:
        print(f'Error: {e}', file=sys.stderr); sys.exit(1)
