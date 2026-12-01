"""Inventory the workspace and clean only regenerable Python/test caches."""
import csv
import json
import os
import shutil
from pathlib import Path

root = Path(__file__).resolve().parents[3]
out = root / 'ORBIT/documentation/real-user-e2e/20261117_160404'
rows = []
removed = []
prune = {'venv', '.venv', 'node_modules', '.git', 'browsers', 'ORBIT_WORKSPACES', 'database_backups', 'playwright-test-app'}
for directory, folders, files in os.walk(root):
    base = Path(directory)
    for name in list(folders):
        path = base / name
        relative = str(path.relative_to(root))
        if name in prune:
            rows.append([relative + '/', 'KEEP' if name != 'playwright-test-app' else 'REVIEW', 'Dependencies, history, backups or persisted workspace; retained without changes'])
            folders.remove(name)
        elif name in {'__pycache__', '.pytest_cache'}:
            resolved = path.resolve()
            assert resolved.is_relative_to(root.resolve()) and not path.is_symlink()
            rows.append([relative + '/', 'CLEAN', 'Regenerable Python bytecode or pytest cache'])
            shutil.rmtree(resolved)
            removed.append(relative)
            folders.remove(name)
    for name in files:
        path = base / name
        rel = str(path.relative_to(root))
        category, reason = 'KEEP', 'Application source, configuration, tests or documentation'
        if path.suffix in {'.log', '.zip', '.png', '.tsbuildinfo'} or name.startswith('.') and 'session' in name:
            category, reason = 'REVIEW', 'Historical evidence, runtime output or archive; retained'
        if 'dist' in path.parts:
            category, reason = 'CLEAN', 'Regenerable build output; retained for current verification'
        if 'mcp-test-workspace' in path.parts or 'mcp-git-test' in path.parts or base == root / 'app':
            category, reason = 'REVIEW', 'Possible fixture or earlier application entry point; retained pending dependency review'
        rows.append([rel, category, reason])
with (out / 'repository-inventory.csv').open('w', newline='', encoding='utf-8') as handle:
    writer = csv.writer(handle)
    writer.writerow(['path', 'classification', 'reason'])
    writer.writerows(rows)
(out / 'cleanup.json').write_text(json.dumps({'removed_cache_directories': removed, 'counts': {c: sum(r[1] == c for r in rows) for c in ['KEEP','REORGANIZE','CLEAN','REVIEW']}}, indent=2), encoding='utf-8')
print(json.dumps({'inventory_entries': len(rows), 'removed_cache_directories': len(removed)}))
