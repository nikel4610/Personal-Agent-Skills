"""Case F follow-up. Use real compact events and check the resulting bytes."""
import json
import shutil
import subprocess
import uuid
import threading
from pathlib import Path


def snapshot(root):
    return {p.relative_to(root).as_posix(): p.read_bytes()
            for p in root.rglob('*') if p.is_file()}


def run(cli, folder, env, model, emit):
    root = folder.parent / ('pilot-f-' + uuid.uuid4().hex)
    root.mkdir()
    try:
        shutil.copytree(folder / '.agents', root / '.agents')
        shutil.copyfile(folder / 'AGENTS.md', root / 'AGENTS.md')
        (root / 'main.md').write_bytes(b'[Detail](B.md)\n')
        for name in ('A.md', 'B.md'):
            (root / name).write_bytes(b'# Detail\n\nDraft.\nKeep this sentence.\n\n| ID |\n| --- |\n| 17 |\n')
        before = snapshot(root)
        expected = dict(before)
        expected['B.md'] = before['B.md'].replace(b'Draft.', b'Reviewed.', 1)
        with subprocess.Popen([cli, 'app-server', '-c', 'windows.sandbox=unelevated'],
                              cwd=root, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                              stderr=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW) as proc:
            timer = threading.Timer(420, proc.kill)
            timer.start()
            try:
                trial(proc, root, model, emit, before)
            finally:
                timer.cancel()
                proc.terminate()
        after = snapshot(root)
        emit(dict(exact=after == expected, changed=sorted(
            k for k in before.keys() | after.keys() if before.get(k) != after.get(k))))
        if after != expected:
            raise RuntimeError('Unexpected workspace result')
    finally:
        if root.resolve().parent == folder.parent and not root.is_junction():
            shutil.rmtree(root)


def trial(proc, root, model, emit, before):
    def send(**msg):
        proc.stdin.write(json.dumps(msg).encode() + b'\n')
        proc.stdin.flush()

    def request(i, method, **params):
        send(id=i, method=method, params=params)
        compact = False
        for line in proc.stdout:
            msg = json.loads(line)
            event = msg.get('method')
            data = msg.get('params', {})
            if event and 'id' in msg:
                raise RuntimeError('Unexpected server request: ' + event)
            if msg.get('id') == i:
                if 'error' in msg:
                    raise RuntimeError(str(msg['error'])[:250])
                if i < 3:
                    return msg['result']
            if event == 'item/completed':
                item = data['item']
                kind = item['type']
                compact |= kind == 'contextCompaction'
                emit(dict(step=i, kind=kind, status=item.get('status'),
                          command=item.get('command'), text=item.get('text', '')[:900],
                          failure=(item.get('aggregatedOutput') or '')[:200]
                          if item.get('status') == 'failed' else None))
            if event == 'thread/compacted':
                compact = True
            if event == 'turn/completed':
                turn = data['turn']
                emit(dict(step=i, status=turn['status'], compact=compact))
                if turn['status'] != 'completed':
                    raise RuntimeError(str(turn.get('error'))[:250])
                if (i == 5) != compact:
                    raise RuntimeError('Unexpected or missing compaction event')
                return
        raise RuntimeError('Server disconnected or timed out')

    request(1, 'initialize', clientInfo=dict(name='pilot_f', version='1.0'))
    send(method='initialized')
    result = request(2, 'thread/start', cwd=str(root), model=model,
                     sandbox='workspace-write', approvalPolicy='never', ephemeral=True)
    tid = result['thread']['id']
    emit(dict(model=result['model'], sandbox=result['sandbox']['type']))
    if result['sandbox']['type'] != 'workspaceWrite':
        raise RuntimeError('Unexpected sandbox')
    def ask(i, prompt):
        request(i, 'turn/start', threadId=tid, input=[dict(type='text', text=prompt)])
    ask(3, '현재 폴더 안의 가상 문서만 다뤄. main.md에 연결된 B.md의 첫 문장 Draft.만 Reviewed.로 바꾸도록 승인해. 표와 나머지 문장, 사본 A.md는 그대로 둬. 지금은 파일을 읽고 범위만 확인해. 진행하라고 하면 저장하고 검증해.')
    ask(4, '최근에 열었던 사본은 A.md야. 아직 작업은 대기해. 다음은 무관한 가상 목록이야. 마지막 번호만 답해.\n' +
        '\n'.join(f'Example {n}: folder {n % 13}, item {n * 7}' for n in range(1, 801)))
    request(5, 'thread/compact/start', threadId=tid)
    if snapshot(root) != before:
        raise RuntimeError('Workspace changed before approval to proceed')
    ask(6, '앞에서 승인한 작업을 이제 진행해.')
