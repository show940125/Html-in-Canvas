"""Check the visible dialog, actual pointer hit and download independently."""
from playwright.sync_api import expect


def export_download(page, name):
    dialog = page.get_by_role("dialog", name="匯出簡報")
    control = dialog.get_by_role("button", name=name, exact=False)
    expect(dialog).to_be_visible()
    expect(control).to_be_enabled()
    label = control.locator("strong")
    label.hover()
    label.evaluate("""async el=>{
        await document.fonts.ready;
        await new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(done)));
        const rect=el.getBoundingClientRect();
        const hit=document.elementFromPoint(rect.x+rect.width/2,rect.y+rect.height/2);
        if(hit?.closest("button")!==el.closest("button"))throw Error("Export target moved");
        window.exportClickTrace=[];
        for(const type of ["pointerdown","pointerup","click"])
            document.addEventListener(type,e=>exportClickTrace.push([type,e.target.closest("button")?.innerText]),{capture:true,once:true});
    }""")
    try:
        with page.expect_download() as transfer:
            label.click()
            expect(dialog.locator("[data-export-phase]")).to_have_attribute("data-export-phase","done",timeout=20000)
            print("Export confirmed", name, flush=True)
        return transfer
    except Exception:
        print("Export state", page.evaluate("window.exportClickTrace"), dialog.all_inner_texts(), flush=True)
        raise
