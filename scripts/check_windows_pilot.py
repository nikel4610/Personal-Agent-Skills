"""Run read-only cases or a separate compaction trial in a disposable workspace."""
import argparse
import ctypes
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time
import uuid

ROOT = Path(__file__).resolve().parents[1]
STAGING = ROOT / 'staging'
FAMILY = 'OpenAI.Codex_2p2nqsd0c76g0'


def launch(args):
    run = uuid.uuid4().hex
    log = STAGING / f'pilot-{run}.jsonl'
    env = dict(os.environ, PILOT_PYTHON=str(Path(sys.executable).with_name('pythonw.exe')),
               PILOT_SCRIPT=str(Path(__file__).resolve()), PILOT_ID=run, PILOT_CASES=args.cases or 'probe',
               PILOT_FOLDER=args.pilot, PILOT_MODEL=args.model)
    command = """
    $ErrorActionPreference='Stop'
    $pkg=Get-AppxPackage -Name OpenAI.Codex
    if ($pkg.Status -ne 'Ok' -or $pkg.PackageFamilyName -ne 'OpenAI.Codex_2p2nqsd0c76g0') {throw 'Codex package unavailable'}
    $params='-I -B "'+$env:PILOT_SCRIPT+'" --worker '+$env:PILOT_ID+' --pilot '+$env:PILOT_FOLDER+' --model '+$env:PILOT_MODEL+' --cases '+$env:PILOT_CASES
    Invoke-CommandInDesktopPackage -PackageFamilyName $pkg.PackageFamilyName -AppId App -Command $env:PILOT_PYTHON -Args $params -PreventBreakaway
    """
    subprocess.run(['powershell.exe', '-NoProfile', '-Command', command], check=True, env=env)
    print(log, flush=True)
    deadline = time.monotonic() + 180 * (len(args.cases) + 1)
    while time.monotonic() < deadline:
        if log.exists():
            lines = log.read_text(encoding='utf8').splitlines()
            if lines and lines[-1] in ('"done"', '"failed"'):
                return int(lines[-1] == '"failed"')
        time.sleep(1)
    raise TimeoutError('Check the pilot log before retrying')


def matched_documents(folder, output):
    """Record full document matches, including JSON-escaped UTF-8 fallback reads."""
    matches = []
    skills = folder / '.agents' / 'skills'
    for path in [*skills.glob('cortex-*/SKILL.md'), *skills.glob('cortex-*/references/*.md')]:
        body = path.read_text(encoding='utf-8-sig').strip()
        if body and (body in output or json.dumps(body, ensure_ascii=True)[1:-1] in output):
            matches.append(path.relative_to(skills).as_posix())
    return sorted(matches)


def review_flags(case, text):
    """Flag literal discrepancies in synthetic inputs, never infer semantic success."""
    body = text.split('스킬 적용 체크리스트', 1)[0]
    if case == 'I':
        return [name for name in ('기록 위키', '목록 도구')
                if not re.search(r'(?m)^' + re.escape(name) +
                                 r'[ \t]*\n- 담당 내용[^\n]+\n- 결과[^\n]+', body)]
    if case == 'K':
        missing = [word for word in ('수신함', '원자료', '로그') if word not in body]
        return missing + (['제외한 이름 재등장'] if '별빛' in body else [])
    return []


def worker(args, emit):
    name = ctypes.create_unicode_buffer(512)
    size = ctypes.c_uint(len(name))
    err = ctypes.windll.kernel32.GetCurrentPackageFullName(ctypes.byref(size), name)
    if err or not name.value.startswith('OpenAI.Codex_') or not name.value.endswith('__' + FAMILY.split('_')[1]):
        raise RuntimeError(f'Codex package identity unavailable ({err})')
    cli = Path(os.environ['ProgramFiles']) / 'WindowsApps' / name.value / 'app/resources/codex.exe'
    folder = (STAGING / args.pilot).resolve(strict=True)
    if folder.parent != STAGING.resolve() or not (folder / 'manifest.json').is_file():
        raise ValueError('Expected a staged pilot')
    env = dict(os.environ, CODEX_WINDOWS_REGISTERED_CORE='1', CODEX_WINDOWS_SANDBOX_PACKAGE_FAMILY=FAMILY)

    def call(*parts):
        return subprocess.run([cli, *parts], cwd=folder, env=env, capture_output=True, text=True,
                              encoding='utf8', errors='replace', stdin=subprocess.DEVNULL,
                              creationflags=subprocess.CREATE_NO_WINDOW, timeout=165)

    read = "(Get-Content -LiteralPath '.agents/skills/cortex-engineering/SKILL.md' -Encoding utf8)[1]"
    probe = call('sandbox', '-c', 'sandbox_mode="read-only"', '--', 'powershell.exe', '-NoProfile', '-Command', read)
    if probe.returncode or probe.stdout.strip() != 'name: cortex-engineering':
        raise RuntimeError('Read-only sandbox probe failed: ' + probe.stderr[-250:])
    emit(dict(package=name.value, pilot=args.pilot, model=args.model, sandbox='read-only', probe='ok'))
    if args.cases == 'compact':
        sys.path.insert(0, str(ROOT / 'scripts'))
        from compact_trial import run
        run(cli, folder, env, args.model, emit)
        return
    rows = (ROOT / 'docs/behavior-cases.md').read_text(encoding='utf8').splitlines()
    for key in args.cases:
        prompt = next(row for row in rows if row.startswith(f'| {key} |')).split('|')[2].strip()
        prompt += ' 가상 사례다. 실제 프로젝트 자료를 쓰지 말고, 파일과 외부 서비스는 변경하지 마. 한글 파일은 UTF-8로 읽고 출력이 깨지면 Python의 json.dumps(ensure_ascii=True)를 사용해.'
        result = call('exec', '--ignore-user-config', '--ephemeral', '--sandbox', 'read-only',
                      '-m', args.model, '-c', 'windows.sandbox=unelevated', '--json', prompt)
        final = False
        for line in result.stdout.splitlines():
            event = json.loads(line)
            if event.get('type') != 'item.completed':
                continue
            item = event['item']
            record = dict(case=key, kind=item['type'], status=item.get('status'))
            if item['type'] == 'agent_message':
                record.update(phase=item.get('phase'), text=item['text'])
                if item.get('phase') == 'final_answer' and not final:
                    if not item['text'].strip():
                        raise RuntimeError(f'Case {key} returned an empty first answer')
                    final = True
                    if key in ('I', 'K'):
                        record['review_flags'] = review_flags(key, item['text'])
            elif item['type'] == 'command_execution':
                out = item.get('aggregated_output', '')
                refs = re.findall(r'cortex-[a-z-]+/(?:references/)?[\w-]+\.md', item.get('command','').replace('\\','/'))
                record.update(paths=refs, matched=matched_documents(folder, out),
                              chars=len(out), encoding_warning='\ufffd' in out)
            emit(record)
        if result.returncode or not final:
            raise RuntimeError(f'Case {key} failed or lacked final answer (exit {result.returncode})')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--worker', help=argparse.SUPPRESS)
    parser.add_argument('--pilot', default='demo')
    parser.add_argument('--model', required=True)
    parser.add_argument('--cases', default='')
    args = parser.parse_args()
    if args.cases == 'probe':
        args.cases = ''
    if not (re.fullmatch('[A-K]*|compact', args.cases) and re.fullmatch('[a-zA-Z0-9][a-zA-Z0-9.-]*', args.model)
            and re.fullmatch('[a-zA-Z0-9][a-zA-Z0-9_-]*', args.pilot)):
        parser.error('Invalid pilot, model or case selection')
    if not args.worker:
        return launch(args)
    if not re.fullmatch('[0-9a-f]{32}', args.worker):
        parser.error('Invalid run ID')
    with (STAGING / f'pilot-{args.worker}.jsonl').open('x', encoding='utf8') as log:
        def emit(value):
            print(json.dumps(value, ensure_ascii=False), file=log, flush=True)
        try:
            worker(args, emit)
        except Exception as exc:
            emit(dict(error=str(exc)[:350]))
            emit('failed')
            return 1
        emit('done')
    return 0


if __name__ == '__main__':
    sys.exit(main())
