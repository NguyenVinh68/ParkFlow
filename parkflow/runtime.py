"""Identify the local installation before sharing its API between two windows."""
import hashlib
import os
from pathlib import Path

def service_id():
    package=Path(__file__).resolve().parent
    database=Path(os.environ.get("PARKFLOW_DB",package.parent/"data"/"parkflow.sqlite3")).resolve()
    digest=hashlib.sha256(os.fsencode(str(database)))
    for path in (package,package/"backend.py",package/"schema.sql"):
        digest.update(os.fsencode(str(path)) if path.is_dir() else path.read_bytes())
    return digest.hexdigest()
