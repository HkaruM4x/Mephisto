"""S13: detect changes to the doctrine database.

db_hashes.json is committed to git, so any change to it shows up in git diff.
After a change you made on purpose, run: python integrity.py
"""
import hashlib
import json
import os

PROJECT_DIR = os.path.dirname(os.path.abspath(__file__))
HASH_FILE = os.path.join(PROJECT_DIR, 'db_hashes.json')
DB_FILES = ['vector_db.json', 'vector_db.faiss']


def file_hash(name):
    digest = hashlib.sha256()
    with open(os.path.join(PROJECT_DIR, name), 'rb') as f:
        for block in iter(lambda: f.read(1024 * 1024), b''):
            digest.update(block)
    return digest.hexdigest()


def save_hashes():
    with open(HASH_FILE, 'w') as f:
        json.dump({name: file_hash(name) for name in DB_FILES}, f, indent=2)
        f.write('\n')


def verify_hashes():
    if not os.path.exists(HASH_FILE):
        raise SystemExit('db_hashes.json is missing. If you trust this database, run: python integrity.py')
    with open(HASH_FILE) as f:
        expected = json.load(f)
    for name in DB_FILES:
        if file_hash(name) != expected.get(name):
            raise SystemExit(f'{name} does not match db_hashes.json. Refusing to start.')


if __name__ == '__main__':
    save_hashes()
    print('Saved hashes to db_hashes.json')
