"""Check source skills and assemble a local Codex pilot. No global installation."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def document_links(content: str):
    """Yield local or external link destinations from prose, excluding fenced examples."""
    fence = ''
    for line in content.splitlines():
        marker = re.match(r'^ {0,3}(`{3,}|~{3,})(.*)$', line)
        if fence:
            if marker and marker[1].startswith(fence) and not marker[2].strip():
                fence = ''
        elif marker:
            fence = marker[1]
        else:
            yield from re.findall(r'\]\(([^)]+)\)', line)


def check() -> list[str]:
    skills = sorted((ROOT / 'skills').glob('*/'))
    if not skills:
        raise ValueError('No source skills found')
    names = []
    for folder in skills:
        entry = folder / 'SKILL.md'
        if not entry.is_file():
            raise ValueError(f'{folder}: missing SKILL.md')
        text = entry.read_text(encoding='utf-8')
        front = re.match(r'\A---\n(.*?)\n---\n', text, re.S)
        if not front:
            raise ValueError(f'{entry}: missing frontmatter')
        fields = {}
        # This project intentionally uses only two single-line scalar fields.
        for line in front.group(1).splitlines():
            key, separator, value = line.partition(':')
            if not separator or key in fields or key not in {'name', 'description'}:
                raise ValueError(f'{entry}: unsupported or duplicate frontmatter field')
            fields[key] = value.strip()
        name = fields.get('name', '')
        if not re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*', name) or len(name) >= 64 or name != entry.parent.name:
            raise ValueError(f'{entry}: invalid name')
        if not fields.get('description') or name in names:
            raise ValueError(f'{entry}: empty description or duplicate name')
        names.append(name)
        for document in entry.parent.rglob('*.md'):
            content = document.read_text(encoding='utf-8')
            if re.search(r'\.codex[/\\]plugins[/\\]cache', content, re.I):
                raise ValueError(f'{document}: plugin cache dependency')
            for target in document_links(content):
                if target.startswith(('https://', 'http://', '#')):
                    continue
                linked = (document.parent / target.split('#', 1)[0]).resolve()
                if not linked.is_relative_to(entry.parent.resolve()) or not linked.is_file():
                    raise ValueError(f'{document}: missing or external local reference: {target}')
    sources = json.loads((ROOT / 'docs/upstream-sources.json').read_text(encoding='utf-8'))
    for source in sources['sources']:
        if not re.fullmatch(r'[0-9a-f]{40}', source['revision']):
            raise ValueError('Upstream revision is not pinned')
        if source['path'].endswith('LICENSE'):
            license_path = ROOT / 'third_party' / source['project'] / 'LICENSE'
            if digest(license_path.read_bytes()) != source['sha256']:
                raise ValueError(f'License drift: {license_path}')
    return names


def payload() -> dict[str, bytes]:
    check()
    common = (ROOT / 'personal-instructions.md').read_text(encoding='utf-8').rstrip()
    routing = (ROOT / 'adapters/codex/routing.md').read_text(encoding='utf-8').rstrip()
    result = {'AGENTS.md': (common + '\n\n' + routing + '\n').encode('utf-8')}
    for path in (ROOT / 'skills').rglob('*'):
        if path.is_file():
            result['.agents/skills/' + path.relative_to(ROOT / 'skills').as_posix()] = path.read_bytes()
    for relative in ['THIRD_PARTY_NOTICES.md', 'third_party/pstack/LICENSE', 'third_party/mattpocock/LICENSE', 'docs/upstream-sources.json']:
        result[relative] = (ROOT / relative).read_bytes()
    return result


def destination(path: Path) -> Path:
    resolved = (ROOT / path).resolve() if not path.is_absolute() else path.resolve()
    staging_root = (ROOT / 'staging').resolve()
    if resolved == staging_root or not resolved.is_relative_to(staging_root):
        raise ValueError('Pilot output must be a child of this repository staging directory')
    return resolved


def manifest(files: dict[str, bytes]) -> bytes:
    value = {'schema_version': 1, 'files': {key: digest(data) for key, data in sorted(files.items())}}
    return (json.dumps(value, ensure_ascii=False, indent=2) + '\n').encode('utf-8')


def stage(path: Path) -> Path:
    output = destination(path)
    files = payload()
    if output.exists():
        raise ValueError(f'Refusing to overwrite existing pilot: {output}')
    output.mkdir(parents=True)
    for relative, data in files.items():
        target = output / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    (output / 'manifest.json').write_bytes(manifest(files))
    verify(output)
    return output


def verify(path: Path) -> None:
    output = destination(path)
    files = payload()
    expected = set(files) | {'manifest.json'}
    present = {p.relative_to(output).as_posix() for p in output.rglob('*') if p.is_file()}
    if present != expected:
        raise ValueError(f'Pilot file inventory differs: missing={sorted(expected-present)}, extra={sorted(present-expected)}')
    for relative, data in files.items():
        if (output / relative).read_bytes() != data:
            raise ValueError(f'Pilot drift or stale source: {relative}')
    if (output / 'manifest.json').read_bytes() != manifest(files):
        raise ValueError('Pilot manifest differs from current source')


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    sub.add_parser('check')
    for name in ['stage', 'verify']:
        sub.add_parser(name).add_argument('path', type=Path)
    args = parser.parse_args()
    try:
        if args.command == 'check':
            print(json.dumps({'valid_skills': check()}, ensure_ascii=False))
        elif args.command == 'stage':
            print(f'Staged and verified: {stage(args.path)}')
        else:
            verify(args.path)
            print(f'Verified against current source: {destination(args.path)}')
    except (ValueError, OSError, KeyError) as error:
        parser.exit(1, f'{error}\n')


if __name__ == '__main__':
    main()
