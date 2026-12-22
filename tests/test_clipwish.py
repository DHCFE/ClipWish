"""Offline checks. Run from the repository with python -m unittest discover -s tests."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image

import setup_clipwish as setup

sys.path.insert(0, str(setup.SOURCE / 'scripts'))
import check_frames
import critic
import library


def digest(path):
    return hashlib.sha256(setup.content(path)).hexdigest()


class Project(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve()

    def test_update_only_stock_content(self):
        target = setup.install(self.root)
        guide = target / 'SKILL.md'
        guide.write_text('name: clipwish\nlegacy\n',encoding='utf-8')
        local = target / 'references' / 'blender.md'
        local.write_text('custom', encoding='utf-8')
        old = target / 'assets' / 'demo'
        old.mkdir()
        fixture = old / 'unused.py'
        fixture.write_text('legacy',encoding='utf-8')
        personal = old / 'mine.py'
        personal.write_text('my notes',encoding='utf-8')
        with patch.dict(setup.PREVIOUS, {'SKILL.md': {digest(guide)}}), patch.object(setup,'RETIRED',{digest(fixture)}):
            setup.install(self.root)
        self.assertEqual(digest(guide),digest(setup.SOURCE/'SKILL.md'))
        self.assertFalse(fixture.exists())
        self.assertEqual(personal.read_text(encoding='utf-8'), 'my notes')
        self.assertEqual(local.read_text(encoding='utf-8'), 'custom')
        stamp = guide.stat().st_mtime_ns
        setup.install(self.root)
        self.assertEqual(guide.stat().st_mtime_ns,stamp)

    def test_skip_linked_folder(self):
        if sys.platform == 'win32':
            self.skipTest('requires symlink privileges')
        skill = setup.install(self.root)
        refs = skill / 'references'
        elsewhere = self.root / 'other'
        refs.rename(elsewhere)
        refs.symlink_to(elsewhere, target_is_directory=True)
        (elsewhere / 'research.md').unlink()
        self.assertIn('references/research.md', setup.update_skill(skill))
        self.assertFalse((elsewhere / 'research.md').exists())

    def test_receipts(self):
        spec = dict(version='urban-A', start=1, end=5, size=[72,40], pattern='shot_####.png')
        for i in range(1,5):
            Image.new('RGB', (72,40), color=(100,i,50)).save(self.root/f'shot_{i:04}.png')
        source = check_frames.check(self.root, spec)
        self.assertEqual(source['missing'],[5])
        (self.root/'shot_0002.png').write_bytes(b'bad frame')
        (self.root/'shot_0003.png').unlink()
        Image.new('RGB',(72,40)).save(self.root/'shot_0004.png')
        data = check_frames.check(self.root,spec,source)
        self.assertEqual(data['verified'],1)
        self.assertEqual(data['missing'],[3])
        self.assertEqual(set(data['damaged']),{2,4})
        self.assertEqual(data['missing_on_source'],[5])
        self.assertFalse(data['complete'])
        with self.assertRaises(ValueError):
            check_frames.check(self.root, dict(spec, version='urban-B'), source)

    def test_region_checks(self):
        a = Image.new('RGB',(100,50))
        b = a.copy()
        b.putpixel((99,49),(10,0,0))
        rows = {'PREV':[(a,0,0)],'TAKE':[(b,0,0)]}
        for box, expected in [((0,0,0.5,1),0),((0.5,0,0.5,1),10)]:
            _,report = critic.draw(rows,[0],None,box)
            self.assertEqual(report[-1]['lock_delta']['rgb_max'],expected)
        with self.assertRaises(ValueError):
            critic.region(a,(.95,.25,.2,.5))

    @unittest.skipUnless(shutil.which('ffprobe') and shutil.which('ffmpeg'),'needs FFmpeg')
    def test_presentation_times(self):
        video = Path(__file__).resolve().parents[1]/'docs/media/light.mp4'
        pairs = critic.sampling(video,[0,.033,.034,1.0])
        self.assertEqual([i for i,pts in pairs],[0,0,1,29])
        with self.assertRaises(ValueError):
            critic.sampling(video,[60])
        decoded = critic.decode(video,[0,.033,.034],self.root/'sample')
        self.assertIs(decoded[0][0],decoded[1][0])
        self.assertEqual(decoded[-1][1],1)

    def test_local_catalog(self):
        path = self.root/'Cliff Rock.exr'
        path.touch()
        self.assertEqual(library.local(self.root,['cliff','rock'],3),[str(path)])
        with patch.object(library,'metadata',return_value={'slate':{'name':'Dark slate','tags':['cliff']}}):
            self.assertEqual(library.poly_search('texture',['slate','cliff'],1)[0]['id'],'slate')

    def test_skill_paths(self):
        source = setup.install(self.root)
        self.assertTrue((source/'references/modes.md').is_file())
        for name in ['blender_kit','critic','audit_scene','library','check_frames']:
            self.assertTrue((source / 'scripts' / (name+'.py')).is_file())
        self.assertFalse((source/'assets/demo').exists())
        data=json.loads((setup.SOURCE.parents[1]/'plugin.json').read_text(encoding='utf-8'))
        self.assertEqual(data['name'],source.name)

    def test_shared_prompt(self):
        root = Path(__file__).resolve().parents[1]
        readme = (root/'README.md').read_text(encoding='utf-8')
        html = (root/'docs/index.html').read_text(encoding='utf-8')
        blocks = readme.split('```text\n')
        self.assertEqual(len(blocks),2)
        prompt = blocks[1].split('\n```')[0].replace('\n','')
        self.assertEqual(prompt,html.split('<p id="prompt">')[1].split('</p>')[0])
        self.assertIn('https://github.com/DHCFE/ClipWish/blob/main/AGENTS.md',prompt)
        self.assertIn('Hit Me',prompt)


if __name__ == '__main__':
    unittest.main()
