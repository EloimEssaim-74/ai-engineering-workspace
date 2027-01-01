"""Shared, local writer handoff. No index or worktree mutations."""
import argparse
import hashlib
import json
import sqlite3
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def repos():
    data = json.loads((ROOT/'00_control/tasks.yaml').read_text(encoding='utf8'))
    return {'CTRL': ROOT, **{p['id']: (ROOT/p['path']).resolve() for p in data['projects']}}


def git(path, *args):
    return subprocess.check_output(['git', '--no-optional-locks', '-C', str(path), *args])


def digest(path):
    h = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1048576), b''):
            h.update(block)
    return h.hexdigest()


def snapshot(path):
    if Path(git(path, 'rev-parse', '--show-toplevel').decode().strip()).resolve() != path:
        raise ValueError('Git 根不匹配')
    status = git(path, 'status', '--porcelain=v2', '--branch', '-z', '-uall')
    files = git(path, 'ls-files', '-z', '-m', '-o', '--exclude-standard')
    result = {'branch': status.split(b'\0', 2)[:2][0].decode() + ' ' +
              status.split(b'\0', 2)[1].decode(),
              'index': hashlib.sha256(git(path, 'ls-files', '-s', '-z')).hexdigest(),
              'status': hashlib.sha256(status).hexdigest()}
    for name in set(files.decode().split('\0')) - {''}:
        f = path/name
        result['file:'+name] = digest(f) if f.is_file() and not f.is_symlink() else 'missing/link'
    for f in [ROOT/'AGENTS.md', ROOT/'06_shared/standards/done.md',
              ROOT/'00_control/relay.md', ROOT.parents[2]/'AGENTS.md', path/'AGENTS.md']:
        if f.exists():
            result['rule:'+str(f)] = digest(f)
    return result


def event(db, repo, path, action, owner='', note='', revision=None):
    db.execute('BEGIN IMMEDIATE')
    try:
        db.execute('CREATE TABLE IF NOT EXISTS log (id INTEGER PRIMARY KEY, repo, owner, action, note, snap, stamp DEFAULT CURRENT_TIMESTAMP)')
        row = db.execute('SELECT id,owner,action,snap FROM log WHERE repo=? ORDER BY id DESC LIMIT 1', (repo,)).fetchone()
        current = snapshot(path)
        if not owner.strip() or not note.strip():
            raise ValueError('必须指定唯一会话和交接说明')
        if row:
            rev, previous, state, saved = row
            if revision != rev:
                raise ValueError('版本过期，重新 show')
            if state == 'release':
                if action == 'reconcile' and owner == previous:
                    pass
                elif action != 'claim':
                    raise ValueError('先 claim')
                elif json.loads(saved) != current:
                    raise ValueError('交接后有变化，先核对，再由原交出方 reconcile')
            elif action in ('claim','reconcile') or owner != previous:
                raise ValueError('已有写入者 '+previous)
        elif action != 'claim' or revision != 0:
            raise ValueError('首次领取需要 --rev 0')
        db.execute('INSERT INTO log(repo,owner,action,note,snap) VALUES(?,?,?,?,?)',
                   (repo, owner, action, note, json.dumps(current, ensure_ascii=False)))
        db.commit()
    except Exception:
        db.rollback()
        raise


def main():
    sys.stdout.reconfigure(encoding='utf8')
    paths = repos()
    parser = argparse.ArgumentParser()
    parser.add_argument('action', choices=['show','claim','save','release','reconcile','history'])
    parser.add_argument('repo', choices=paths)
    parser.add_argument('--owner', default='')
    parser.add_argument('--note', default='')
    parser.add_argument('--rev', type=int)
    a = parser.parse_args()
    file = ROOT/'.relay/events.sqlite'
    path = paths[a.repo]
    if a.action in ('show','history'):
        print(path)
        if not file.exists():
            print('rev 0 | 尚无记录，先读项目交接')
            return
        db = sqlite3.connect(file.as_uri()+'?mode=ro', uri=True)
        rows = db.execute('SELECT id,stamp,owner,action,note,snap FROM log WHERE repo=? ORDER BY id DESC', (a.repo,))
        latest = rows.fetchone()
        if not latest:
            print('rev 0 | 尚无记录，先读项目交接')
            return
        print(*latest[:5])
        if a.action == 'history':
            for row in rows:
                print(*row[:5])
        else:
            old, now = json.loads(latest[5]), snapshot(path)
            print(now['branch'])
            print('变化', sorted(k for k in old.keys() | now.keys() if old.get(k) != now.get(k)))
        return
    file.parent.mkdir(exist_ok=True)
    db = sqlite3.connect(file, timeout=30)
    event(db, a.repo, path, a.action, a.owner, a.note, a.rev)
    print('rev', db.execute('SELECT last_insert_rowid()').fetchone()[0])


if __name__ == '__main__':
    try:
        main()
    except (ValueError, sqlite3.Error, OSError, subprocess.CalledProcessError) as exc:
        sys.exit(str(exc))
