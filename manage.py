"""Local project board. JSON syntax is a subset of YAML 1.2."""
import sys, json, subprocess, argparse
from pathlib import Path
from datetime import date

root = Path(__file__).resolve().parent
control = root / '00_control'
sys.stdout.reconfigure(encoding='utf-8')
parser = argparse.ArgumentParser()
parser.add_argument('command', choices='status today sprint git validate report dashboard'.split())
parser.add_argument('--date', type=date.fromisoformat, default=date.today())
parser.add_argument('--file', type=Path, default=control / 'tasks.yaml')
args = parser.parse_args()
data = json.loads(args.file.read_text(encoding='utf-8'))
start = date.fromisoformat(data['start'])
days = data['days']
projects = data['projects']


def check(condition, message):
    if not condition:
        raise SystemExit(message)


def git(folder, *flags):
    return subprocess.check_output(['git', '-C', str(folder), *flags], encoding='utf-8').strip()


check([p['id'] for p in projects] == ['P0'+str(i) for i in range(1, 6)], '项目编号错误')
check(len(days) == 7 and days.count('休') == 1 and all(
    d == '休' or (1 <= len(d) <= 3 and set(d) <= set('12345') and len(set(d)) == len(d))
    for d in days), '日程错误')
check(48 <= sum(p['hours'] for p in projects) <= 60, '周预算错误')
rows = ['# 五项目周看板 · '+str(start), '', '|项目|阶段|目标|小时|本周验收|', '|---|---|---|---:|---|']
seen = set()
for p in projects:
    folder = (root / p['path']).resolve()
    key = p['id']
    check(folder not in seen and (folder / 'docs/handoff.md').is_file(), key+' 路径错误')
    seen.add(folder)
    check(p['goal'] in ['S3','S4'] and p['stage'] and p['task'] and p['hours'] > 0
          and key[-1] in ''.join(days), key+' 任务错误')
    if args.command in ('validate','git','report'):
        check(Path(git(folder,'rev-parse','--show-toplevel')).resolve() == folder, key+' 仓库错误')
        if args.command == 'validate' and folder.parent == root:
            git(root,'check-ignore',folder.name+'/')
        if args.command in ('git','report'):
            state = git(folder,'status','-sb').splitlines()
            print(key, state[0], '变更条目', len(state)-1)
    rows.append('|[{id}]({path}/docs/handoff.md)|{stage}|{goal}|{hours}|{task}|'.format(
        **dict(p, path='../'+p['path'])))

board = '\n'.join(rows)+'\n'
if args.command == 'dashboard':
    target = control / 'dashboard.md'
    if target.exists():
        target.read_text(encoding='utf-8')
    print(target)
    target.write_text(board, encoding='utf-8')
elif args.command == 'validate':
    check((control/'dashboard.md').read_text(encoding='utf-8') == board, '请刷新看板')
    print('OK 5 repositories')
elif args.command == 'today':
    offset = (args.date-start).days
    check(0 <= offset < 7, '日期超出本周，请更新计划')
    print(args.date, days[offset] if days[offset]=='休' else '\n'.join(
        p['id']+' '+p['task'] for p in projects if p['id'][-1] in days[offset]))
elif args.command != 'git':
    print(board)
    if args.command == 'sprint':
        print((control/'sprints'/f'{start}.md').read_text(encoding='utf-8'))
