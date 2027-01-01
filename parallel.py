"""One editor root per writer. Reads the existing relay, never claims tasks."""
import argparse
import json
import os
import sqlite3
import sys
from pathlib import Path
from relay import ROOT, repos, git

ENG = ROOT.parents[1]
WORK = ENG / 'Workspaces'


def layout(key, path, paths):
    hidden = {x.name: True for x in paths.values() if x.parent == ROOT} if key == 'CTRL' else {}
    hidden.update({'.relay': True, '**/__pycache__': True})
    return {'folders': [{'name': key+' · '+path.name,
                         'path': Path(os.path.relpath(path, WORK)).as_posix()}],
            'settings': {'files.exclude': hidden, 'git.autoRepositoryDetection': 'openEditors',
                         'git.openRepositoryInParentFolders': 'never',
                         'git.autofetch': False, 'search.exclude': {'**/.venv': True, '**/node_modules': True}}}


def verify(key, path, paths):
    if Path(git(path, 'rev-parse','--show-toplevel').decode().strip()).resolve() != path:
        raise ValueError(key+' Git 根错误')
    if not (path/'AGENTS.md').is_file():
        raise ValueError(key+' 无规则')
    if key != 'CTRL' and not (path/'docs/handoff.md').is_file():
        raise ValueError(key+' 无交接')
    if key in ('P01','P02','P03','P04'):
        git(ROOT,'check-ignore',path.name+'/')
    if key == 'P05' and not (path/'project/RoboEval').is_dir():
        raise ValueError('毕业项目入口错误')


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf8")
    parser = argparse.ArgumentParser()
    parser.add_argument('action', choices=['init','check','status'])
    args = parser.parse_args()
    paths = repos()
    if set(paths) != {'CTRL','P01','P02','P03','P04','P05'} or len(set(paths.values())) != 6:
        raise ValueError('项目编号或仓库路径冲突')
    if args.action == 'init':
        WORK.mkdir(exist_ok=True)
    if WORK.resolve() != WORK:
        raise ValueError('工作区入口不能重定向')
    db = sqlite3.connect((ROOT/'.relay/events.sqlite').as_uri()+'?mode=ro', uri=True)
    for key,path in paths.items():
        verify(key,path,paths)
        file = WORK/(key+'.code-workspace')
        expected = layout(key,path,paths)
        if args.action == 'init' and not file.exists():
            with file.open('x',encoding='utf8') as f:
                json.dump(expected, f, ensure_ascii=False, indent=2)
        if args.action != 'status' and json.loads(file.read_text(encoding='utf8')) != expected:
            raise ValueError(str(file)+' 已有差异，请审阅，不自动覆盖')
        row = db.execute('SELECT id,action,owner FROM log WHERE repo=? ORDER BY id DESC LIMIT 1',(key,)).fetchone()
        state = '无记录，先核查交接' if not row else f'rev {row[0]} {row[1]} {row[2]}'
        print(key, state, git(path,'status','-sb').decode().splitlines()[0], path)
    for item in ('Platform/scripts/bootstrap_env.py','Platform/infra/docker-compose.yml',
                 'Archive/Plans/INDEX.md','Archive/Retired','Archive/Paused','Projects/f01_labs',
                 'Projects/ScholarLens','Reproductions','docs/handoff.md'):
        if not (ENG/item).exists():
            raise ValueError('缺少 '+item)


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, sqlite3.Error) as err:
        sys.exit(str(err))
