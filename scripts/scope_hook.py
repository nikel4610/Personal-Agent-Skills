"""Opt-in Codex PreToolUse pilot. Scope is supplied by the launcher, never by the prompt."""
import json
from pathlib import Path, PureWindowsPath
import re
import stat
import sys


def check_path(root, name):
    path = PureWindowsPath(name)
    if (not name or path.anchor or not path.parts or ':' in name
            or any(part == '..' or part.endswith((' ', '.')) for part in path.parts)
            or any(ord(ch) < 32 for ch in name)):
        raise ValueError
    target = root.joinpath(*path.parts)
    if not target.resolve().is_relative_to(root):
        raise ValueError
    for item in (target, *target.parents):
        if item == root:
            break
        try:
            info = item.lstat()
        except FileNotFoundError:
            continue
        if stat.S_ISLNK(info.st_mode) or getattr(info, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            raise ValueError
    if target.is_file() and target.stat().st_nlink > 1:
        raise ValueError


def check_patch(root, patch, approved=None):
    lines = patch.strip().splitlines()
    if not lines or lines[0] != '*** Begin Patch' or lines[-1] != '*** End Patch':
        raise ValueError
    count = 0
    for line in lines[1:-1]:
        if not line.lstrip().startswith('***'):
            continue
        if line == '*** End of File':
            continue
        match = re.fullmatch(r'\*\*\* (?:Add File|Update File|Delete File|Move to): (.+)', line)
        if not match or match[1] != match[1].strip():
            raise ValueError
        check_path(root, match[1])
        if approved is not None:
            if not line.startswith('*** Update File: ') or match[1] not in approved:
                raise ValueError
            if not (root / match[1]).is_file():
                raise ValueError
        count += 1
    if not count:
        raise ValueError


def decide(event, mode, folder, files=()):
    if event['hook_event_name'] != 'PreToolUse' or mode not in ('review', 'edit', 'update'):
        raise ValueError
    if (mode == 'update') != bool(files) or not Path(folder).is_absolute():
        raise ValueError
    root = Path(folder).resolve(strict=True)
    cwd = Path(event['cwd']).resolve(strict=True)
    if not root.is_dir() or cwd != root:
        raise ValueError
    tool = event['tool_name']
    args = event['tool_input']
    if tool in ('mcp__codex_apps__notion__notion_fetch', 'mcp__notion__notion_fetch'):
        return
    if tool == 'Bash':
        command = args['command']
        if command == 'Get-Location':
            return
        read = re.fullmatch(r"Get-Content -LiteralPath '([\w .가-힣/-]+)'", command)
        if read:
            check_path(root, read[1])
            return
    if mode in ('edit', 'update') and tool == 'apply_patch':
        check_patch(root, args['command'], files if mode == 'update' else None)
        return
    raise ValueError


if __name__ == '__main__':
    try:
        mode, folder, *files = sys.argv[1:]
        decide(json.load(sys.stdin.buffer), mode, folder, files)
    except (ValueError, TypeError, KeyError, OSError, AttributeError, RecursionError):
        print(json.dumps({'hookSpecificOutput': {
            'hookEventName': 'PreToolUse',
            'permissionDecision': 'deny',
            'permissionDecisionReason': 'Scope pilot: tool or target outside approved operations.',
        }}))
    else:
        print('{}')
