"""Read-only inspection and verified backup for a real-user campaign (no DDL)."""
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import text

from app.core.config import settings
from app.database.session import engine
from scripts.retain_original_database import backup_database, quote


def main():
    root = Path(__file__).resolve().parents[2]
    stamp = datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')
    folder = root / 'documentation' / 'real-user-e2e' / stamp
    folder.mkdir(parents=True, exist_ok=False)
    result = {'campaign': stamp, 'evidence': str(folder), 'configured_database': settings.DB_NAME,
              'env_sha256': hashlib.sha256((root / 'backend/.env').read_bytes()).hexdigest(),
              'ai': {'mode': settings.ORBIT_LLM_MODE, 'cloud_enabled': settings.ORBIT_CLOUD_AI_ENABLED,
                     'gemini_key_present': bool(settings.GEMINI_API_KEY and settings.GEMINI_API_KEY.get_secret_value()),
                     'gemini_model': settings.GEMINI_MODEL, 'ollama_model': settings.OLLAMA_MODEL},
              'auth_required': settings.ORBIT_AUTH_REQUIRED,
              'principals': list(json.loads(settings.ORBIT_API_KEYS_JSON).values())}
    config = Config(str(root / 'backend/alembic.ini'))
    config.set_main_option('script_location', str(root / 'backend/migrations'))
    result['migration_heads'] = ScriptDirectory.from_config(config).get_heads()
    with engine.connect() as conn:
        result['selected_database'] = conn.execute(text('SELECT DATABASE()')).scalar()
        assert result['selected_database'] == 'orbit_db', 'Wrong database; no writes permitted'
        result['revision'] = list(conn.execute(text('SELECT version_num FROM alembic_version')).scalars())
        result['databases'] = list(conn.exec_driver_sql('SHOW DATABASES').scalars())
        result['connections'] = [dict(zip(['id','user','host','db','command','seconds','state'], tuple(row)[:7]))
                                 for row in conn.exec_driver_sql('SHOW PROCESSLIST')]
        result['counts'] = {}
        for table in conn.exec_driver_sql('SHOW TABLES').scalars():
            result['counts'][table] = conn.exec_driver_sql('SELECT COUNT(*) FROM ' + quote(table)).scalar()
        result['projects'] = [dict(row._mapping) for row in conn.execute(text('SELECT id,name,status,created_at FROM projects'))]
        if 'ai_configurations' in result['counts']:
            result['saved_ai_policy'] = [dict(row._mapping) for row in conn.execute(text('SELECT * FROM ai_configurations'))]
    backup_folder = root / 'database_backups' / ('real_user_' + stamp)
    backup_folder.mkdir(parents=True)
    archive = backup_folder / 'orbit_db.sql.gz'
    counts = backup_database('orbit_db', archive)
    result['backup'] = {'path': str(archive), 'bytes': archive.stat().st_size,
                        'sha256': hashlib.sha256(archive.read_bytes()).hexdigest(), 'counts': counts,
                        'gzip_crc_verified': True, 'restore_tested': False}
    (backup_folder / 'manifest.json').write_text(json.dumps(result['backup'], indent=2), encoding='utf-8')
    (folder / 'preflight.json').write_text(json.dumps(result, indent=2, default=str), encoding='utf-8')
    print(json.dumps(result, default=str))


if __name__ == '__main__':
    main()
