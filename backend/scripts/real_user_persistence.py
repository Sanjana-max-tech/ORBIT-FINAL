"""Fresh read-only persistence and original-row preservation verification."""
import gzip
import argparse
import hashlib
import json
from pathlib import Path

from sqlalchemy import inspect, text
from app.database.session import engine
from scripts.retain_original_database import quote

root = Path(__file__).resolve().parents[2]
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--campaign', default='20261117_160404', help='Existing campaign evidence folder')
args = parser.parse_args()
if len(args.campaign) != 15 or not args.campaign.replace('_', '').isdigit():
    parser.error('Use a YYYYMMDD_HHMMSS campaign folder')
folder = root / 'documentation/real-user-e2e' / args.campaign
baseline = json.loads((folder / 'preflight.json').read_text(encoding='utf-8'))
original = {}
with gzip.open(baseline['backup']['path'], 'rt', encoding='utf-8') as handle:
    for line in handle:
        if line.startswith('INSERT INTO '):
            table = line.split('`', 2)[1]
            original.setdefault(table, set()).add(line.rstrip('\n'))
result = {'project_id': 384, 'original_rows': {}, 'project_tables': {}, 'foreign_keys': []}
raw = engine.raw_connection()
try:
    cursor = raw.cursor()
    cursor.execute('SELECT DATABASE()')
    result['selected_database'] = cursor.fetchone()[0]
    assert result['selected_database'] == 'orbit_db'
    for table, statements in original.items():
        cursor.execute('SELECT * FROM ' + quote(table))
        columns = [column[0] for column in cursor.description]
        insert = f"INSERT INTO {quote(table)} ({', '.join(quote(c) for c in columns)}) VALUES ({', '.join(['%s'] * len(columns))})"
        present = {cursor.mogrify(insert, row) + ';' for row in cursor.fetchall()}
        missing = statements - present
        result['original_rows'][table] = {'before': len(statements), 'unchanged': len(statements) - len(missing),
            'changed_or_missing': len(missing), 'authorized_global_policy_exception': table == 'ai_configuration'}
finally:
    raw.rollback()
    raw.close()
inspector = inspect(engine)
with engine.connect() as conn:
    result['project'] = dict(conn.execute(text('SELECT * FROM projects WHERE id=384')).first()._mapping)
    result['revision'] = list(conn.execute(text('SELECT version_num FROM alembic_version')).scalars())
    result['ai_policy'] = [dict(row._mapping) for row in conn.execute(text('SELECT * FROM ai_configuration'))]
    for table in inspector.get_table_names():
        columns = {column['name'] for column in inspector.get_columns(table)}
        if 'project_id' in columns:
            result['project_tables'][table] = [dict(row._mapping) for row in conn.exec_driver_sql('SELECT * FROM ' + quote(table) + ' WHERE project_id=384')]
        for fk in inspector.get_foreign_keys(table):
            if fk.get('referred_table'):
                columns, parent, parent_columns = fk['constrained_columns'], fk['referred_table'], fk['referred_columns']
                join = ' AND '.join(f'c.{quote(column)}=p.{quote(parent_column)}' for column,parent_column in zip(columns,parent_columns))
                nonnull = ' AND '.join(f'c.{quote(column)} IS NOT NULL' for column in columns)
                sql = f'SELECT COUNT(*) FROM {quote(table)} c LEFT JOIN {quote(parent)} p ON {join} WHERE {nonnull} AND p.{quote(parent_columns[0])} IS NULL'
                result['foreign_keys'].append({'table': table, 'columns': columns, 'parent': parent, 'orphan_count': conn.exec_driver_sql(sql).scalar()})
    for table, sql in {
        'implementation_tasks': 'SELECT t.* FROM implementation_tasks t JOIN implementation_plans p ON p.id=t.plan_id WHERE p.project_id=384',
        'allocation_decisions': 'SELECT d.* FROM allocation_decisions d JOIN implementation_tasks t ON t.id=d.task_id JOIN implementation_plans p ON p.id=t.plan_id WHERE p.project_id=384',
        'agent_tasks': 'SELECT t.* FROM agent_tasks t JOIN agent_executions e ON e.id=t.execution_id WHERE e.project_id=384',
        'workforce_employees': 'SELECT e.* FROM workforce_employees e JOIN workforce_members m ON m.employee_id=e.id WHERE m.project_id=384',
        'workforce_leave': 'SELECT l.* FROM workforce_leave l JOIN workforce_members m ON m.employee_id=l.employee_id WHERE m.project_id=384',
        'workforce_assignments': 'SELECT a.* FROM workforce_assignments a JOIN implementation_tasks t ON t.id=a.task_id JOIN implementation_plans p ON p.id=t.plan_id WHERE p.project_id=384',
        'workforce_assignment_events': 'SELECT e.* FROM workforce_assignment_events e JOIN implementation_tasks t ON t.id=e.task_id JOIN implementation_plans p ON p.id=t.plan_id WHERE p.project_id=384',
    }.items():
        result['project_tables'][table] = [dict(row._mapping) for row in conn.execute(text(sql))]
result['env_unchanged'] = hashlib.sha256((root / 'backend/.env').read_bytes()).hexdigest() == baseline['env_sha256']
result['workspace'] = {str(path.relative_to(root / 'ORBIT_WORKSPACES/project_384')): {'bytes': path.stat().st_size, 'sha256': hashlib.sha256(path.read_bytes()).hexdigest()}
    for path in (root / 'ORBIT_WORKSPACES/project_384').rglob('*') if path.is_file()}
(folder / 'persistence.json').write_text(json.dumps(result, indent=2, default=str), encoding='utf-8')
print(json.dumps({'project': result['project'], 'counts': {key: len(value) for key,value in result['project_tables'].items()},
                  'env_unchanged': result['env_unchanged'], 'changed_original_rows': {k:v for k,v in result['original_rows'].items() if v['changed_or_missing']},
                  'orphan_foreign_keys': [x for x in result['foreign_keys'] if x['orphan_count']]}, default=str))
