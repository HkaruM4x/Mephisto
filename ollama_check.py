"""S14: refuse to start on an outdated Ollama or a changed model.

model_hashes.json is committed to git, so any change to it shows up in git diff.
After a model change you made on purpose, run: python ollama_check.py
"""
import json
import os
import re

import ollama

MIN_VERSION = (0, 35, 0)  # CVE-2026-103663: file write through model pulls, fixed in 0.35.0
HASH_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'model_hashes.json')


def ollama_state():
    client = ollama.Client()
    try:
        version = client._client.get('/api/version').json()['version']
        digests = {m.model: m.digest for m in client.list().models}
    except Exception as e:
        raise SystemExit(f'Cannot check Ollama. Is it running? ({type(e).__name__})')
    return version, digests


def check_version(version):
    if tuple(int(n) for n in re.findall(r'\d+', version)[:3]) < MIN_VERSION:
        needed = '.'.join(str(n) for n in MIN_VERSION)
        raise SystemExit(f'Ollama {version} is too old. Update to {needed} or newer.')


def find_digest(name, digests):
    digest = digests.get(name) or digests.get(name + ':latest')
    if not digest:
        raise SystemExit(f'Model {name} is not installed.')
    return digest


def save_models(names):
    version, digests = ollama_state()
    check_version(version)
    with open(HASH_FILE, 'w') as f:
        json.dump({name: find_digest(name, digests) for name in names}, f, indent=2)
        f.write('\n')


def verify_ollama(names):
    version, digests = ollama_state()
    check_version(version)
    if not os.path.exists(HASH_FILE):
        raise SystemExit('model_hashes.json is missing. If you trust these models, run: python ollama_check.py')
    with open(HASH_FILE) as f:
        expected = json.load(f)
    for name in names:
        if find_digest(name, digests) != expected.get(name):
            raise SystemExit(f'Model {name} does not match model_hashes.json. Refusing to start.')
    print(f'Ollama {version} and models verified.')


if __name__ == '__main__':
    from tools import EMBEDDING_MODEL, LANGUAGE_MODEL
    save_models([LANGUAGE_MODEL, EMBEDDING_MODEL])
    print('Saved model hashes to model_hashes.json')
