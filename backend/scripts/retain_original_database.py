"""Archive ORBIT databases, then remove only the explicitly listed test schemas.

Run from backend with its virtual environment. The original and unrelated
databases are never dropped. Each backup is a compressed, restorable SQL file.
"""

import argparse
import gzip
import json
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import create_engine

from app.database.session import DATABASE_URL


ORIGINAL = "orbit_db"
TEST_DATABASES = [
    "orbit_ai_live_20261117_999acfa3",
    "orbit_allocation_test_5315335aaf",
    "orbit_fresh_test_db",
    "orbit_test_db",
    "orbit_workforce_concurrency_20261117",
]


def quote(name):
    return "`" + name.replace("`", "``") + "`"


def backup_database(name, destination):
    engine = create_engine(DATABASE_URL.set(database=name))
    connection = engine.raw_connection()
    counts = {}
    try:
        cursor = connection.cursor()
        cursor.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ")
        cursor.execute("START TRANSACTION WITH CONSISTENT SNAPSHOT")
        cursor.execute("SHOW FULL TABLES WHERE Table_type = 'BASE TABLE'")
        tables = [row[0] for row in cursor.fetchall()]
        with gzip.open(destination, "wt", encoding="utf-8", newline="\n") as output:
            output.write("-- ORBIT archive; restore only to a reviewed destination.\n")
            output.write("SET NAMES utf8mb4;\nSET FOREIGN_KEY_CHECKS=0;\n")
            output.write(f"CREATE DATABASE IF NOT EXISTS {quote(name)} CHARACTER SET utf8mb4;\n")
            output.write(f"USE {quote(name)};\n")
            for table in tables:
                cursor.execute("SHOW CREATE TABLE " + quote(table))
                ddl = cursor.fetchone()[1]
                output.write(f"DROP TABLE IF EXISTS {quote(table)};\n{ddl};\n")
                cursor.execute("SELECT * FROM " + quote(table))
                columns = [column[0] for column in cursor.description]
                placeholders = ", ".join(["%s"] * len(columns))
                insert = f"INSERT INTO {quote(table)} ({', '.join(quote(c) for c in columns)}) VALUES ({placeholders})"
                counts[table] = 0
                while True:
                    rows = cursor.fetchmany(500)
                    if not rows:
                        break
                    for row in rows:
                        output.write(cursor.mogrify(insert, row) + ";\n")
                    counts[table] += len(rows)
            output.write("SET FOREIGN_KEY_CHECKS=1;\n")
        connection.rollback()
    finally:
        connection.close()
        engine.dispose()
    # Read the entire archive to verify its checksum before any schema removal.
    with gzip.open(destination, "rb") as archive:
        while archive.read(1024 * 1024):
            pass
    return counts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="Back up and drop the five named test schemas")
    args = parser.parse_args()
    if DATABASE_URL.database != ORIGINAL:
        raise SystemExit("Refusing cleanup: configured database must be orbit_db")
    engine = create_engine(DATABASE_URL)
    with engine.connect() as connection:
        available = set(connection.exec_driver_sql("SHOW DATABASES").scalars())
    targets = [name for name in TEST_DATABASES if name in available]
    if not args.apply:
        print(json.dumps({"retained": ORIGINAL, "test_schemas_to_archive_and_drop": targets}))
        return
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    folder = Path(__file__).resolve().parents[2] / "database_backups" / timestamp
    folder.mkdir(parents=True, exist_ok=False)
    manifest = {"original": ORIGINAL, "backups": {}, "removed": []}
    for name in [ORIGINAL] + targets:
        manifest["backups"][name] = backup_database(name, folder / f"{name}.sql.gz")
    manifest_path = folder / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    for name in targets:
        if name == ORIGINAL or name not in TEST_DATABASES:
            raise RuntimeError("Invalid cleanup target")
        with engine.begin() as connection:
            active = connection.exec_driver_sql(
                "SELECT COUNT(*) FROM information_schema.PROCESSLIST WHERE DB=%s", (name,)
            ).scalar()
            if active:
                raise RuntimeError(f"Refusing to remove {name}: it still has active connections")
            connection.exec_driver_sql("DROP DATABASE " + quote(name))
        manifest["removed"].append(name)
        manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    with engine.connect() as connection:
        remaining = [name for name in connection.exec_driver_sql("SHOW DATABASES").scalars() if name.startswith("orbit")]
    print(json.dumps({"backup_folder": str(folder), "removed": manifest["removed"], "remaining_orbit_schemas": remaining}))


if __name__ == "__main__":
    main()
