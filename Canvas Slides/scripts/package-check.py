"""Compare every installed runtime file to the candidate ZIP and verify its digest."""
from pathlib import Path
from hashlib import sha256
import zipfile
import json

version=json.loads(Path('package.json').read_text(encoding='utf8'))['version']
path=Path('release')/f'Canvas-Slides-v{version}-preview.zip'
digest=sha256(path.read_bytes()).hexdigest()
assert digest==Path(str(path)+'.sha256').read_text(encoding='utf8').split()[0]
manifest=json.loads(Path('public/manifest.json').read_text(encoding='utf8'))
lock=json.loads(Path('package-lock.json').read_text(encoding='utf8'))
assert manifest['version']==lock['version']==lock['packages']['']['version']==version
files={f.relative_to('dist').as_posix():f for f in Path('dist').rglob('*') if f.is_file()}
with zipfile.ZipFile(path) as z:
    assert z.testzip() is None
    assert len(set(z.namelist()))==len(z.namelist())
    assert set(z.namelist())==set(files)|{'GUIDE.html','README.md','ACCEPTANCE.md','TECHNICAL.md','SOURCES.md'}
    assert json.loads(z.read('manifest.json'))==manifest
    for name,f in files.items():
        assert z.read(name)==f.read_bytes(),name
    result=dict(version=version,sha256=digest,size=path.stat().st_size,entries=len(z.namelist()),runtime=len(files))
    print(result)
    Path('output/package.json').write_text(json.dumps(result,indent=2),encoding='utf8')
