"""Launch temporary authenticated campaign services; leave .env untouched."""
import json
import argparse
import os
import secrets
import subprocess
import sys
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--mcp-admin', action='store_true', help='Explicitly approved project-384-only MCP management test')
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[2]
    folder = root / 'documentation/real-user-e2e/20261117_160404'
    project = '384'
    identities = {
        'editor': {'actor_id': 'campusflow-e2e-editor', 'projects': {project: ['editor']}},
        'reviewer': {'actor_id': 'campusflow-e2e-reviewer', 'projects': {project: ['approver']}},
        'settings': {'actor_id': 'campusflow-e2e-settings-operator', 'projects': {'*': ['admin']}},
    }
    if args.mcp_admin:
        identities['reviewer']['projects'][project] = ['admin']
    keys = {role: secrets.token_urlsafe(32) for role in identities}
    environment = dict(os.environ, PYTHONIOENCODING='utf-8', ORBIT_AUTH_REQUIRED='true',
                       ORBIT_API_KEYS_JSON=json.dumps({keys[r]: p for r, p in identities.items()}))
    processes = {}
    def start(name, command, cwd, env):
        process = subprocess.Popen(command, cwd=cwd, env=env,
            stdout=open(folder / (name + '.log'), 'a', encoding='utf-8'),
            stderr=subprocess.STDOUT, creationflags=subprocess.CREATE_NO_WINDOW)
        processes[name] = process.pid
    start('backend', [sys.executable, '-m', 'uvicorn', 'app.main:app', '--host', '127.0.0.1', '--port', '8871'], root / 'backend', environment)
    for role, port in [('editor', 5270), ('reviewer', 5271), ('settings', 5272)]:
        env = dict(os.environ, ORBIT_API_TARGET='http://127.0.0.1:8871', ORBIT_DEV_API_KEY=keys[role])
        # Keep concurrent source edits from aborting long inference requests.
        # Explicit reloads still load the current real frontend source.
        vite = "import { createServer } from 'vite'; const server = await createServer({configLoader:'runner',server:{host:'127.0.0.1',port:" + str(port) + ",strictPort:true,hmr:false}}); await server.listen();"
        start(role, ['node', '--input-type=module', '-e', vite], root / 'frontend', env)
    (folder / 'processes.json').write_text(json.dumps(processes, indent=2), encoding='utf-8')
    print(json.dumps(processes))


if __name__ == '__main__':
    main()
