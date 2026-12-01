"""Summarize resumed campaign evidence without writing application records."""
import csv
import hashlib
import json
import os
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

root = Path(__file__).resolve().parents[2]
folder = root / 'documentation/real-user-e2e/20261118_041510'
data = json.loads((folder / 'persistence.json').read_text(encoding='utf-8'))
events = [json.loads(line) for line in (folder / 'network.jsonl').read_text(encoding='utf-8').splitlines() if line]
routes = defaultdict(Counter)
for event in events:
    routes[(event['method'], urlsplit(event['url']).path)][event['status']] += 1
with (folder / 'api-matrix.csv').open('w', newline='', encoding='utf-8') as handle:
    writer = csv.writer(handle)
    writer.writerow(['method', 'path', 'observed_http_status_counts'])
    for (method, path), counts in sorted(routes.items()):
        writer.writerow([method, path, json.dumps(dict(counts))])
checks = [
    ['Specification revision and approval', 'Specification', '201/200', 'PASS', '569 / version4', 'specification-revision.json'],
    ['Approval synchronizes requirement rows', 'Requirements', '200 GET after approval', 'PASS', '3 validated', '01-requirements-validated.png'],
    ['Gemini architecture generation', 'Architecture', '201', 'PASS', 'architecture4 / version3 / spec569', 'gemini-architecture-result.json'],
    ['Architecture content review and approval', 'Architecture', '201/200', 'PASS', 'architecture5 / version4 / zero validation issues', 'architecture-reviewed.json'],
    ['Current implementation plan / approvals', 'Planning/Allocation', '200', 'PASS', 'plan d5dbb376-001d-4c45-a075-6b9796071016 / 3 tasks', 'implementation-plan.json'],
    ['Hybrid inference and checkpoint', 'Agents', '201/200', 'PASS EXECUTION; QUALITY ISSUES RECORDED', 'execution11 / Ollama generation + Gemini review', 'hybrid-proposal-reviewed.txt'],
    ['OpenHands cloud attempt', 'Development', '201; recorded failure', 'BLOCKED BY QUOTA', 'execution12 / LLMRateLimitError', '07-openhands-quota-diagnostics.png'],
    ['OpenHands local proposal and reviewed application', 'Development', '201/200', 'PASS', 'execution14 / qwen2.5:7b / one allowed file changed', 'coding-applied.json'],
    ['Generated health endpoint', 'http://127.0.0.1:8094/health', '200', 'PASS', 'actual generated app / version0.1.0', 'health-http-result.json'],
    ['Explicitly approved MCP fixture', 'MCP', '201/200', 'PASS; LEFT DISABLED', 'server1 / one echo call', 'mcp-echo-result.json'],
    ['Testing / local preview configuration', 'Testing/Deployment', '200 status, configured false', 'BLOCKED BY MISSING PROJECT CONFIGURATION', 'No runnable profile / no fake completion', '16-delivery-not-configured.png'],
]
with (folder / 'feature-matrix.csv').open('w', newline='', encoding='utf-8') as handle:
    writer = csv.writer(handle)
    writer.writerow(['feature', 'route', 'HTTP', 'status', 'persistence/result', 'evidence'])
    writer.writerows(checks)
summary = {
    'snapshot_utc': datetime.now(timezone.utc).isoformat(), 'project_id': 384,
    'database': data['selected_database'], 'counts': {k: len(v) for k,v in data['project_tables'].items()},
    'foreign_key_checks': len(data['foreign_keys']),
    'orphan_count': sum(check['orphan_count'] for check in data['foreign_keys']),
    'final_policy': data['ai_policy'], 'project_row_status': data['project']['status'],
    'original_project_rows': data['original_rows'].get('projects'),
    'env_hash_matches_resumption': data['env_unchanged'], 'campaign_did_not_edit_env': True,
    'backend_regression_runs': [{'suite':'agent/specification','passed':19}, {'suite':'project intelligence/allocation/authorization','passed':103}],
    'frontend_tests': {'files':4,'passed':6}, 'production_build':'passed', 'python_compile':'passed',
    'api_route_count': len(routes), 'network_response_count': len(events),
}
(folder / 'summary.json').write_text(json.dumps(summary, indent=2), encoding='utf-8')
hashes = {}
inventory = []
for parent in [root / 'backend/app', root / 'backend/migrations', root / 'frontend/src']:
    for directory, folders, files in os.walk(parent):
        folders[:] = [name for name in folders if name not in {'venv','.venv','__pycache__','node_modules'}]
        for name in files:
            path = Path(directory) / name
            if path.suffix in {'.py','.ts','.tsx','.css'}:
                hashes[str(path.relative_to(root))] = hashlib.sha256(path.read_bytes()).hexdigest()
(folder / 'source-hashes.json').write_text(json.dumps(hashes, indent=2), encoding='utf-8')
print(json.dumps({key: summary[key] for key in ['counts','foreign_key_checks','orphan_count','env_hash_matches_resumption','api_route_count']}, indent=2))
