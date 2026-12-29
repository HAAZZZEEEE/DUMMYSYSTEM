"""Small adapter to the installed MindIE Agent. Only the requested record crosses the pipe."""
import json
import subprocess

from .platform_runtime import mindie_python

# The desktop bundle uses a different Python from MA. Keep its format, ID and lock logic in MA.
# Never use a command line argument, environment variable or temporary file for a secret.
_WORKER = r'''
import json, sys
from mindie_agent.coord.machines import load_machines, upsert_machine
from mindie_agent.remote import auth

def perform(req):
    m = load_machines().machines.get(req['alias'])
    if not m or 'needs-review' in m.tags:
        raise SystemExit(3)
    target = m.ssh_host, m.ssh_port, m.ssh_user
    if target != (req['address'], req['port'], req['user']):
        raise SystemExit(3)
    action = req['action']
    if action == 'account':
        if req['new_user'] != m.ssh_user:
            upsert_machine(alias=m.alias, patch={'ssh_user': req['new_user']},
                           clear_fields=('auth_ref', 'identity_file'))
        return {'status': 'changed'}
    key = m.auth_ref or auth.compute_auth_id(*target)
    profile = auth.load_auth_profile(key)
    if m.auth_ref and not profile:
        raise SystemExit(3)
    if profile and (profile.host, profile.port, profile.user) != target:
        raise SystemExit(3)
    exists = key in auth._read_credentials_table()
    if action == 'status':
        return {'status': 'saved' if exists else 'empty'}
    if action == 'show':
        if not exists:
            raise SystemExit(3)
        value = auth.load_stored_secret(key)
        if value is None:
            raise SystemExit(4)
        return {'status': 'saved', 'password': value}
    if action not in ('add', 'update') or (action == 'update') != exists:
        raise SystemExit(3)
    # A legacy flat table is not recognized by MA v2. Never silently replace it.
    path = auth.auth_dir() / 'credentials.json'
    if path.exists():
        table = json.loads(path.read_text(encoding='utf-8-sig'))
        if table and (set(table) - {'entries', 'version'} or table.get('version', 1) != 1):
            raise SystemExit(4)
    auth.store_secret(key, req['password'])
    if auth.load_stored_secret(key) != req['password']:
        raise SystemExit(4)
    return {'status': 'saved'}

print(json.dumps(perform(json.load(sys.stdin))))
'''


def invoke(request):
    try:
        child = subprocess.run(
            [str(mindie_python()), '-I', '-B', '-X', 'utf8', '-c', _WORKER],
            input=json.dumps(request).encode(), stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=12,
        )
        if child.returncode == 3:
            raise LookupError
        if child.returncode:
            raise OSError
        data = json.loads(child.stdout)
        if data['status'] not in ('saved', 'empty', 'changed'):
            raise OSError
        if request['action'] == 'show':
            if not isinstance(data.get('password'), str):
                raise OSError
            return {'status': 'saved', 'password': data['password']}
        return {'status': data['status']}
    except (ValueError, KeyError, TypeError, subprocess.TimeoutExpired):
        raise OSError from None
