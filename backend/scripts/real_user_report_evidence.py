"""Summarize this campaign's recorded evidence, without issuing application writes."""
import csv
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path
from urllib.parse import urlsplit

root = Path(__file__).resolve().parents[2]
folder = root / 'documentation/real-user-e2e/20261117_160404'
events = [json.loads(line) for line in (folder / 'network.jsonl').read_text(encoding='utf-8').splitlines() if line]
grouped = defaultdict(Counter)
for event in events:
    grouped[(event['method'], urlsplit(event['url']).path)][event['status']] += 1
with (folder / 'api-matrix.csv').open('w', newline='', encoding='utf-8') as output:
    writer = csv.writer(output)
    writer.writerow(['method', 'path', 'observed_status_counts', 'evidence'])
    for (method, path), counts in sorted(grouped.items()):
        writer.writerow([method, path, json.dumps(dict(counts)), 'network.jsonl; persistence.json; screenshots'])

features = [
    ('Project creation', 'Projects/New Project', 'Submit fresh name and description; reject empty required form', '201; new project 384', 'PASS', 'projects:384', '02-campusflow-created.png'),
    ('LOCAL analysis', 'Dashboard', 'Re-Analyze Project', 'Initial inference success; subsequent analysis ValueError', 'PARTIAL', 'requirements:3; project_analysis:3', 'persistence.json'),
    ('GEMINI analysis', 'Dashboard', 'Re-Analyze Project', '503 rate_limit; no success claimed', 'BLOCKED', 'error trace persisted', 'persistence.json'),
    ('Requirements', 'Requirements', 'Search; category/priority; include superseded', 'Expected matching cards; stored relational status still identified', 'PARTIAL', 'requirements:3', '16-requirements-filters.png'),
    ('Clarifications', 'Clarifications', 'Answer both generated questions', '200; both answered', 'PASS', 'clarifications:183,184', '04-clarifications-answered.png'),
    ('Specification review', 'Specification', 'Edit, save, submit, approve as synthetic reviewer', '201/200; version 3 approved', 'PASS', 'project_analysis:567', '08-specification-approved.png'),
    ('Architecture AI', 'Architecture', 'Generate architecture', 'LOCAL timeouts; Gemini503 rate_limit', 'BLOCKED', 'failure traces persisted', 'persistence.json'),
    ('Manual architecture', 'Architecture', 'Save draft, revise contracts, submit, approve', '201/200; v2 zero validation issues', 'PASS', 'architecture_designs:2', '13-architecture-approved-rendered.png'),
    ('Implementation planning', 'Planning', 'Generate plan and open task details', '3 tasks; mapped requirements and execution order', 'PASS', 'implementation_plans:1; tasks:3', 'persistence.json'),
    ('Allocation', 'Allocation', 'Approve three recommended human resources', '200 each after fixes', 'PASS', 'allocation_decisions:3', '11-plan-allocations-approved.png'),
    ('Project decisions', 'Decisions', 'Record scope boundary using reviewer identity', '201; approved scope decision', 'PASS', 'project_decisions:1', 'persistence.json'),
    ('Workforce team', 'Workforce', 'Create fictional profiles; edit skills; add future leave', '3 members, 1 leave; persisted', 'PASS', 'workforce_members:3; leave:1', '05-workforce-team.png'),
    ('Workforce capacity', 'Workforce/Task allocation', 'Recommend at 1000h then8h', 'No eligible at excessive demand; eligible scored candidate at8h', 'PASS', 'recommendation read; assignment persisted', '12-workforce-completed-history.png'),
    ('Workforce lifecycle', 'Workforce', 'Assign; start; progress; blocker; resolve; review; changes; resubmit; approve; history', 'Completed synthetic documentation demonstration', 'PASS', 'assignment:1; events:12', '12-workforce-completed-history.png'),
    ('Workforce dependencies', 'Workforce', 'Inspect dependency readiness', 'No dependency edges generated; negative restriction untested', 'NOT TESTED', 'task graph has no edges', 'persistence.json'),
    ('Workspace', 'Workspace', 'Create folders/files; edit Monaco; save; tabs; refresh/reopen', 'Four starter files persist', 'PASS', 'ORBIT_WORKSPACES/project_384/campusflow', '17-workspace-reopened.png'),
    ('Workspace safety', 'Workspace', 'Dirty-tab close cancelled; delete cancelled; ../escape.py rejected', 'Unsaved warning; delete warning;400 traversal rejection', 'PASS', 'No file deleted or path escape written', '18-path-traversal-rejected.png'),
    ('Workspace failed-save race', 'Workspace', 'Code inspection/fix of async save bookkeeping', 'Result/snapshot guard implemented; not fault-injected live', 'NOT TESTED LIVE', 'No fabricated response', 'WorkspacePage.tsx'),
    ('Deterministic agent', 'Agents', 'Start planner and approve checkpoint as dedicated reviewer', '201 then200; completed', 'PASS', 'agent_execution:2', '10-agent-approved.png'),
    ('OpenHands', 'Development', 'Bounded single-file health-response proposal', '201; later failed RuntimeError; no changes applied', 'BLOCKED', 'agent_execution:3 failed', '14-openhands-failed.png'),
    ('MCP listing/auth', 'MCP', 'List registered servers anonymously and authenticated', '401 anonymously;200 authenticated empty collection', 'PASS (LIST ONLY)', 'No servers/tools/executions', 'network.jsonl'),
    ('MCP operation', 'MCP', 'Trusted tool discovery/execution', 'No registered trusted fixture; not run', 'BLOCKED', 'mcp_tool_executions:0', 'persistence.json'),
    ('Background jobs', 'Jobs', 'Open UI; start idle worker after checking no active jobs', 'Startup log; no campaign job processed', 'PARTIAL', 'background_jobs:0 for384', 'worker-error.log'),
    ('AI Settings', 'Settings', 'Authorized Gemini enable/consent; temporary local; restore Gemini', '200; final Gemini/cloud enabled; read-only for scoped editor', 'PASS (POLICY)', 'ai_configuration persisted', '03-gemini-policy.png'),
    ('HYBRID inference', 'Settings', 'Inspect offered mode only', 'No transition or both-provider inference', 'NOT TESTED', 'No hybrid success', 'persistence.json'),
    ('Evaluations', 'Evaluations', 'Open current list and cases; regression for object summary', 'UI crash fixed; no benchmark result used as CampusFlow proof', 'PASS (VIEW ONLY)', 'Existing benchmark unchanged by UI campaign', '07-evaluations-fixed.png'),
    ('Activity/telemetry', 'Activity/AIExecutions', 'Navigate and inspect project-scoped events and traces', 'Real failures/successes recorded', 'PASS', 'audit:53; traces:12', 'persistence.json'),
    ('Dashboard', 'Dashboard', 'Fresh browser; inspect stages, errors, actions, links', 'Saved approvals visible; failed execution prioritized; requirement status inconsistency remains', 'PARTIAL', 'Project384 survives browser restart', '20-browser-reopened.png'),
    ('Navigation', 'All implemented destinations', 'Click; back; forward; reload; project switching', '21 stage destinations passed history checks', 'PASS', 'No state injection', 'routes-retest.json'),
    ('Responsive', 'Dashboard/Workspace', '1440,1280,768,390 widths; mobile sidebar/editor', 'No document overflow; content loaded for screenshots', 'PASS (SAMPLED)', 'No database change', 'responsive-390.png'),
    ('Header controls', 'Global header', 'Theme; menus; command search; Copilot', 'Menus fixed; search filters; Copilot says chat not connected', 'PASS (AVAILABLE CONTROLS)', 'Theme is browser-local', 'AppShell.test.tsx; live observations'),
    ('Authorization', 'Scoped frontend', 'Editor denied decision; read other project377; scoped selector', '403/404; no other-project writes', 'PASS (SAMPLED)', 'Original dev service remains auth-disabled', '19-other-project-access-denied.png'),
    ('Testing/Deployment/Monitoring lifecycle', 'Testing/Deployment', 'Navigate placeholders', 'Clearly unimplemented; no deployed workflow claimed', 'UNAVAILABLE', 'No simulated completion', 'route-Testing.png'),
]
with (folder / 'feature-matrix.csv').open('w', newline='', encoding='utf-8') as output:
    writer = csv.writer(output)
    writer.writerow(['feature','UI route','user action','actual result/API status','status','database persistence','evidence'])
    writer.writerows(features)

hashes = {}
for parent in [root / 'backend/app', root / 'backend/migrations', root / 'frontend/src']:
    for path in parent.rglob('*'):
        if path.is_file() and '__pycache__' not in path.parts and 'venv' not in path.parts and path.suffix in {'.py','.ts','.tsx','.css'}:
            hashes[str(path.relative_to(root))] = hashlib.sha256(path.read_bytes()).hexdigest()
(folder / 'source-hashes.json').write_text(json.dumps(hashes, indent=2), encoding='utf-8')
(folder / 'regression-results.json').write_text(json.dumps({'backend_runs':[{'suite':'specification/workspace/agent','passed':24},{'suite':'allocation/authorization','passed':98},{'suite':'architecture/specification','passed':23}], 'backend_runs_overlap':True,'frontend_final_tests_passed':3,'production_build':'passed with optional Mermaid chunk-size warnings','python_compile':'passed','live_inference_is_not_mocked':True},indent=2),encoding='utf-8')
print(json.dumps({'feature_rows':len(features),'observed_api_routes':len(grouped),'network_events':len(events),'source_hashes':len(hashes)}))
