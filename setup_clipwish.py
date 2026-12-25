"""Local, project-scoped ClipWish setup. Run only for an explicit install request."""
import argparse
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import venv

SOURCE = Path(__file__).resolve().parent / 'plugins/clipwish/skills/clipwish'

# Only replace known stock files. Leave all other project data alone.
PREVIOUS = {
    'SKILL.md': {
        '52a13b00987e811ce5cfdcf8c68d688c6c35767c9c41ff18bee7afe660f9a64a',
        '59d33cc7b40ca52abbc7a648f7c675778339b1898366fd5215ebd138a84014f1',
        'b9bf9034792d7a33f77f59cc639825ef99607581464e1c6e49f1e8506b8c445f',
        '5b8dae557a16e835c6cd68b3da89d0bf6b0636c145dbb09fd75c41d21fb2aee8',
        '256b1f80216a5745c469c21ecf2657fe3e345a85dafab5b157d11cd70631b9cd',
    },
    'references/modes.md': {'5cbe3861618c5199cd85e14aed05b5e57fb19e66cd23503f9c67b5f27b04f125'},
    'agents/openai.yaml': {'4eec0315739c3225a08aa732fc2b4273e5ba86f904a37f9726b5d90b7b0bcd3f', 'e5ec44ae443e9a5d179303ab5495f9db3bdb32a83a02055f23027e8ff0f0ab72'},
    'references/shots.md': {
        '837ec56acdb58cf382b5f1bb2cb67d5d4bff120e8faf4eb6e71220b97a0e5002',
        '6d4b65a26b0a8f412b8d61a52833228a85c72284c59e8488f27eadb4501a7022',
    },
    'references/blender.md': {
        'bde33412a3859a50bbd5758c0356b945ae000835708d12f1d3649fcbb3f96edb',
        '52232770260115a73247b27999cf062bf9083eabfe32ca1376dbf9ed407b81e4',
    },
    'references/cloud.md': {'0534764fe1757a291b2cd6913e562ef8ba91ea79abe1c9f20865b32c9f1edafc'},
    'references/materials.md': {'8207856aa95eae2b4a22b998152cee34dd844e805dc4fce59e3515e8fb5dd0f5'},
    'scripts/materials.py': {'c65f9ee52a95462fdd66c6185ee6614925e059f5fc1826d34c56c727b50ab1ae'},
}
RETIRED = {
    '95636064d6301a5e8d526b8d171c1e7818a82da1b95e2f48a531a62793c31300',
    '0ffada9d11c2e916bf7cdc4a6ac4e38b9afec5127bb2ebf515ab63807b3c16a1',
}

def run(*args, **kwargs):
    return subprocess.run([str(arg) for arg in args], check=True, **kwargs)

def content(path):
    data = path.read_bytes()
    if path.suffix in ('.md', '.py', '.yaml', '.js', '.html'):
        return data.replace(b'\r\n', b'\n')
    return data

def update_skill(path):
    if path.is_symlink():
        return ['linked skill']
    keep, changes = [], []
    for src in SOURCE.rglob('*'):
        rel = src.relative_to(SOURCE)
        if not src.is_file() or src.is_symlink() or '__pycache__' in rel.parts or src.name == '.DS_Store' or src.suffix == '.pyc':
            continue
        dest = path / rel
        if any((path / p).is_symlink() for p in [rel, *rel.parents]):
            keep.append(str(rel))
            continue
        if dest.is_file():
            data = content(dest)
            if data == content(src):
                continue
            if hashlib.sha256(data).hexdigest() not in PREVIOUS.get(rel.as_posix(), ()):
                keep.append(str(rel))
                continue
        elif dest.exists():
            keep.append(str(rel))
            continue
        changes.append((src,dest))
    # Put referenced files in place first. Interrupted updates can resume.
    for src,dest in sorted(changes, key=lambda pair: pair[0].name == 'SKILL.md'):
        dest.parent.mkdir(parents=True,exist_ok=True)
        with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
            staged = Path(tmp) / 'new'
            shutil.copyfile(src, staged)
            staged.replace(dest)
    old = path / 'assets' / 'demo'
    if not old.parent.is_symlink() and not old.is_symlink() and old.is_dir():
        for file in old.iterdir():
            if file.is_symlink() or not file.is_file() or file.suffix not in ('.py','.mp4'):
                continue
            if file.stat().st_size < 1024**2 and hashlib.sha256(content(file)).hexdigest() in RETIRED:
                file.unlink()
        if not any(old.iterdir()):
            old.rmdir()
    return keep

def install(project):
    path = project / '.agents/skills/clipwish'
    if not path.resolve().is_relative_to(project):
        raise SystemExit('Skill folder points outside the current project')
    if path.exists():
        if not (path / 'SKILL.md').is_file() or 'name: clipwish' not in (path/'SKILL.md').read_text(encoding='utf-8'):
            raise SystemExit('Existing folder belongs to another project. Leave it intact.')
        kept = update_skill(path)
        if kept:
            print('Preserved custom files:', ', '.join(kept))
            print('Use bundled guidance for missing features:', SOURCE)
        print('Reusing',path)
    else:
        path.parent.mkdir(parents=True,exist_ok=True)
        with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
            clone=Path(tmp)/'skill'
            shutil.copytree(SOURCE,clone,ignore=shutil.ignore_patterns('__pycache__','*.pyc','.DS_Store'))
            clone.rename(path)
    return path

def runtime(project):
    work = project / '.clipwish'
    if work.is_symlink() or (work / 'venv').is_symlink():
        raise SystemExit('Use a regular local .clipwish folder')
    env = work / 'venv'
    local = env / ('Scripts/python.exe' if os.name=='nt' else 'bin/python')
    missing = [tool for tool in ('ffmpeg','ffprobe') if not shutil.which(tool)]
    check = 'import numpy, PIL' + (', static_ffmpeg' if missing else '')
    def ok(exe):
        return subprocess.run([str(exe),'-c',check],capture_output=True).returncode==0
    py=Path(sys.executable)
    if not ok(py):
        if not local.exists():
            venv.create(env,with_pip=True)
        if not ok(local):
            packages=['numpy>=1.20','Pillow']
            if missing:
                packages.append('static-ffmpeg')
            run(local,'-m','pip','install',*packages)
        py=local
    if missing:
        code='import static_ffmpeg,shutil;static_ffmpeg.add_paths();print(shutil.which("ffmpeg"));print(shutil.which("ffprobe"))'
        bins=run(py,'-c',code,capture_output=True,text=True).stdout.splitlines()[-2:]
        os.environ['PATH']=os.pathsep.join([*(str(Path(p).parent) for p in bins),os.environ.get('PATH','')])
    for tool in ('ffmpeg','ffprobe'):
        run(tool,'-version',stdout=subprocess.DEVNULL)
        print(tool,shutil.which(tool))
    print('Python',py)
    return py

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--project',type=Path,required=True)
    args=parser.parse_args()
    project=args.project.expanduser().resolve(strict=True)
    if not project.is_dir() or project in (Path.home().resolve(),Path(project.anchor)):
        parser.error('Choose a project directory')
    path=install(project)
    runtime(project)
    print('Skill',path/'SKILL.md')
if __name__=='__main__':
    main()
