"""Verify an unpacked upgrade in a disposable Chrome profile and install path."""
import argparse
import json
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory

from playwright.sync_api import expect, sync_playwright


def run(baseline: Path, candidate: Path):
    before = json.loads((baseline / "manifest.json").read_text(encoding="utf-8"))
    after = json.loads((candidate / "manifest.json").read_text(encoding="utf-8"))
    assert before["key"] == after["key"], "An extension key change would fork storage."
    assert before["version"] != after["version"], "Use two different builds."

    chrome = Path(r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe")
    launch = {"executable_path": str(chrome)} if chrome.is_file() else {"channel": "chromium"}
    title = "升級驗收 · 維他命 C"
    note = "升級前已儲存的中文提詞"
    from random import Random
    rng=Random(310071)
    extra={i:''.join(rng.choices('繁中🍊abc語音',k=i*5))+'\n第二行' for i in [2,4,1,3]}
    def other_pages(page,write):
        if tuple(map(int,before['version'].split('.'))) < (0,2,0):
            return
        for i,content in extra.items():
            page.locator('.slide-thumb').nth(i).click()
            page.wait_for_function('i=>document.querySelectorAll(".slide-thumb")[i].classList.contains("active")&&!document.querySelector("[aria-label=播放]").disabled',arg=i)
            field=page.get_by_role("textbox",name="講者提詞")
            if write:
                field.fill(content)
            else:
                expect(field).to_have_value(content)
        page.locator('.slide-thumb').first.click()
        expect(page.get_by_role("textbox",name="講者提詞")).to_have_value(note)
    extension_id = "ehmlgpnbnkmfggnamoknkaadeojokeki"

    with TemporaryDirectory(prefix="canvas-slides-upgrade-") as folder, sync_playwright() as p:
        root = Path(folder)
        install = root / "extension"
        profile = root / "profile"

        def open_editor(context):
            cdp = context.browser.new_browser_cdp_session()
            loaded = cdp.send("Extensions.loadUnpacked", {"path": str(install)})["id"]
            assert loaded == extension_id, f"Unexpected extension ID {loaded}"
            page = context.new_page()
            page.goto(f"chrome-extension://{loaded}/index.html")
            return page

        def start():
            return p.chromium.launch_persistent_context(
                profile, **launch, headless=True,
                ignore_default_args=["--disable-extensions"],
                args=["--enable-unsafe-extension-debugging"],
            )

        shutil.copytree(baseline, install)
        context = start()
        try:
            page = open_editor(context)
            if tuple(map(int, before["version"].split("."))) >= (0, 2, 0):
                page.get_by_role("button", name="開啟範例", exact=True).click()
                expect(page.locator(".slide-thumb")).to_have_count(5)
            expect(page.get_by_label("簡報名稱", exact=True)).to_be_visible()
            page.get_by_label("簡報名稱", exact=True).fill(title)
            page.get_by_role("button", name="講者備註", exact=False).click()
            page.get_by_role("textbox", name="講者提詞").fill(note)
            other_pages(page,True)
            page.get_by_label("簡報名稱", exact=True).click()
            expect(page.get_by_text("已存到此瀏覽器", exact=True)).to_be_visible()
            project_id = page.evaluate("localStorage.getItem('canvas-slides-last')")
            assert project_id
        finally:
            context.close()

        install.rename(root / "baseline")
        shutil.copytree(candidate, install)
        context = start()
        try:
            page = open_editor(context)
            expect(page.get_by_label("簡報名稱", exact=True)).to_have_value(title)
            assert page.evaluate("localStorage.getItem('canvas-slides-last')") == project_id
            page.get_by_role("button", name="講者備註", exact=False).click()
            expect(page.get_by_role("textbox", name="講者提詞")).to_have_value(note)
            other_pages(page,False)
            page.get_by_role("button", name="操作說明").click()
            expect(page.get_by_role("dialog").get_by_text(f"Canvas Slides v{after['version']}", exact=True)).to_be_visible()
            assert page.evaluate("chrome.runtime.getManifest().version") == after["version"]
        finally:
            context.close()
    print(f"PASS {before['version']} → {after['version']}: extension ID, project, title, notes and UI version")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", required=True, type=Path)
    parser.add_argument("--candidate", required=True, type=Path)
    options = parser.parse_args()
    run(options.baseline, options.candidate)
