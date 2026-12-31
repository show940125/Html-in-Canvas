"""Exercise a new install from the release ZIP and a return to a separate v0.6 profile."""
import json, hashlib, sys, tempfile, zipfile
from pathlib import Path
from browser_support import open_backup_dialog,restore_project,choose_backup_file
from mv3_roundtrip import installed, sync_playwright, ROOT

def read_backup(page,target):
    open_backup_dialog(page)
    with page.expect_download() as dl:
        page.get_by_role('button',name='下載目前專案 ZIP',exact=True).click()
    dl.value.save_as(target)
    with zipfile.ZipFile(target) as z:
        data=json.loads(z.read('manifest.json'))
        assert data['version']==3
        return data['projects'][0],sorted(k for k in z.namelist() if k.startswith('assets/'))

def contents(project):
    ids={c['id']:i for i,c in enumerate(project['cards'])}
    return dict(cards=[{k:c[k] for k in ['title','note','originalDoc','editedDoc','originalText','workingText','x','y']} for c in project['cards']],
        order=[ids[i] for i in project['outline']['cardIds']],
        edges=[(ids[e['from']],ids[e['to']],e['kind']) for e in project['relations']])

def run(lab):
    current=lab/'Pack'/'Canvas Clipper'
    out=lab/'results/rollback-pack'
    out.mkdir(exist_ok=True,parents=True)
    version=json.loads((current/'package.json').read_text(encoding='utf8'))['version']
    archive=current/'release'/f'canvas-clipper-v{version}.zip'
    digest=hashlib.sha256(archive.read_bytes()).hexdigest()
    assert digest==archive.with_suffix('.zip.sha256').read_text().split()[0]
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp, sync_playwright() as pw:
        build=Path(tmp)
        with zipfile.ZipFile(archive) as z:
            assert z.testzip() is None
            z.extractall(build)
        for rel,expected in json.loads((current/'output/v07/build-hashes.json').read_text()).items():
            assert hashlib.sha256((build/rel).read_bytes()).hexdigest()==expected
        with installed(pw,build) as page:
            assert page.get_by_text('互動式閱讀桌 · '+version,exact=True).is_visible()
            choose_backup_file(page,lab/'results/A/undo.zip')
            page.locator('.import-result.complete').wait_for()
            assert '已略過 1 個' in page.locator('.import-result').inner_text()
            page.keyboard.press('Escape')
            restore_project(page,lab/'results/paired/seed.zip')
            page.locator('.card-list-select').first.click()
            field=page.get_by_role('textbox',name='卡片筆記 1',exact=True)
            field.fill('候選版的新筆記')
            page.locator('.save-state.saved').wait_for(state='attached')
            page.reload()
            page.locator('.card-list-select').first.wait_for()
            assert field.input_value()=='候選版的新筆記'
            project,assets=read_backup(page,out/'candidate.zip')
            assert len(assets)==6 and len(project['cards'])==20 and len(project['relations'])==20
        with installed(pw,lab/'A'/'Canvas Clipper'/'dist') as page:
            restore_project(page,out/'candidate.zip')
            page.reload()
            page.locator('.card-list-select').first.wait_for()
            reloaded,old_assets=read_backup(page,out/'returned.zip')
            assert contents(project)==contents(reloaded) and old_assets==assets
            page.keyboard.press('Escape')
            field=page.get_by_role('textbox',name='卡片筆記 1',exact=True)
            field.fill('還原後再編輯')
            page.locator('.save-state.saved').wait_for(state='attached')
            edited,_=read_backup(page,out/'edited.zip')
            assert edited['cards'][0]['note']=='還原後再編輯'
        with installed(pw,build) as page:
            restore_project(page,out/'edited.zip')
            assert page.get_by_role('textbox',name='卡片筆記 1',exact=True).input_value()=='還原後再編輯'
        result=dict(passed=True,sha256=digest,version=version,staleBookmarkRecovered=True,
            rollback='0.6.0',cards=20,images=6,edges=20,reimported=True,zoom=project['view']['zoom'])
        (out/'rollback.json').write_text(json.dumps(result,indent=2))
        print(result)
if __name__=='__main__':run(Path(sys.argv[1]).resolve())
