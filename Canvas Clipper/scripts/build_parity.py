"""Bug 004. Rebuild from differing source line endings in a disposable copy."""
import hashlib, json, shutil, subprocess, tempfile
from pathlib import Path

root=Path(__file__).resolve().parents[1]
def hashes(folder):
    return {p.relative_to(folder).as_posix():hashlib.sha256(p.read_bytes()).hexdigest()
            for p in folder.rglob('*') if p.is_file()}

def main():
    before=hashes(root/'dist')
    if not before:raise RuntimeError('Build the primary candidate first')
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temp:
        base=Path(temp)
        copy=base/'Canvas Clipper'
        copy.mkdir()
        for file in ['index.html','popup.html','package-lock.json','package.json','tsconfig.json','vite.config.ts','GUIDE.html']:
            shutil.copyfile(root/file,copy/file)
        for file in ['LICENSE','NOTICE','THIRD_PARTY_NOTICES.md']:
            shutil.copyfile(root.parent/file,base/file)
        for folder in ['src','public','scripts','tests','../shared/html-in-canvas','../examples']:
            shutil.copytree(root/folder,copy/folder,ignore=shutil.ignore_patterns('node_modules','output','__pycache__'))
        npm=shutil.which('npm')
        subprocess.run([npm,'ci','--prefer-offline','--no-audit','--no-fund'],cwd=copy,check=True)
        for ending in ['\\n','\\r\\n']:
            for f in [copy/'public/manifest.json',copy/'index.html',copy/'popup.html',copy/'GUIDE.html',base/'NOTICE']:
                text=f.read_text(encoding='utf-8')
                f.write_bytes(text.replace('\\n',ending).encode())
            subprocess.run([npm,'run','build'],cwd=copy,check=True)
            after=hashes(copy/'dist')
            changed=[key for key in set(before)|set(after) if before.get(key)!=after.get(key)]
            print(json.dumps(dict(end=repr(ending),files=len(after),changed=changed)))
            if changed:raise AssertionError('Build differs across checkout styles')
if __name__=='__main__':main()
