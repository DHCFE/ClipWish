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

# Only migrate the two stock 0.4.0 documents affected by the Blender default.
# Never replace a customized document or a user-supplied Blender guide.
V040 = {
    'SKILL.md': 'b9bf9034792d7a33f77f59cc639825ef99607581464e1c6e49f1e8506b8c445f',
    'references/shots.md': '837ec56acdb58cf382b5f1bb2cb67d5d4bff120e8faf4eb6e71220b97a0e5002',
}

def run(*args, **kwargs):
    return subprocess.run([str(arg) for arg in args], check=True, **kwargs)

def update_guides(path):
    refs = path / 'references'
    if path.is_symlink() or refs.is_symlink() or not refs.is_dir():
        return False
    changes = []
    # Install the new guide before any links to it. Interrupted updates can resume.
    for name in ('references/blender.md', 'references/shots.md', 'SKILL.md'):
        dest = path / name
        if dest.is_symlink():
            return False
        if dest.is_file():
            data = dest.read_bytes().replace(b'\r\n', b'\n')
            if data == (SOURCE / name).read_bytes().replace(b'\r\n', b'\n'):
                continue
            if hashlib.sha256(data).hexdigest() != V040.get(name):
                return False
        elif dest.exists() or name in V040:
            return False
        changes.append(name)
    if changes:
        with tempfile.TemporaryDirectory(dir=path) as tmp:
            for name in changes:
                staged = Path(tmp) / Path(name).name
                shutil.copyfile(SOURCE / name, staged)
                staged.replace(path / name)
        print('Updated ClipWish guides', path)
    return True

def install(project):
    path = project / '.agents/skills/clipwish'
    if not path.resolve().is_relative_to(project):
        raise SystemExit('Skill folder points outside the current project')
    if path.exists():
        if not (path / 'SKILL.md').is_file() or 'name: clipwish' not in (path/'SKILL.md').read_text(encoding='utf-8'):
            raise SystemExit('Existing folder belongs to another project. Leave it intact.')
        if update_guides(path):
            print('Reusing',path)
        else:
            print('Kept local guides unchanged. Read Blender defaults from', SOURCE / 'references/blender.md')
    else:
        path.parent.mkdir(parents=True,exist_ok=True)
        with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
            clone=Path(tmp)/'skill'
            shutil.copytree(SOURCE,clone,ignore=shutil.ignore_patterns('__pycache__','*.pyc','.DS_Store'))
            clone.rename(path)
    return path

def runtime(project):
    work = project / '.clipwish'
    if work.is_symlink():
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

def demo(path,py,project):
    dst=project/'五音试拍'
    n=1
    while dst.exists():
        n+=1
        dst=project/f'五音试拍-{n}'
    shutil.copytree(path/'assets/demo',dst)
    mp4=dst/'暖金色.mp4'
    run(py,dst/'gold.py','--out',mp4,cwd=dst)
    run('ffmpeg','-nostdin','-v','error','-xerror','-i',mp4,'-f','null','-')
    print('参考',dst/'五音.mp4')
    print('成片',mp4)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--project',type=Path,required=True)
    parser.add_argument('--demo',action='store_true')
    args=parser.parse_args()
    project=args.project.expanduser().resolve(strict=True)
    if not project.is_dir() or project in (Path.home().resolve(),Path(project.anchor)):
        parser.error('Choose a project directory')
    path=install(project)
    py=runtime(project)
    print('Skill',path/'SKILL.md')
    if args.demo:
        demo(path,py,project)
if __name__=='__main__':
    main()
