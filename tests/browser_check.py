"""Exercise the public workspace with synthetic inputs on a GitHub runner."""
from playwright.sync_api import sync_playwright

with sync_playwright() as runtime:
    browser = runtime.chromium.launch()
    page = browser.new_page()
    page.on("pageerror", lambda error: print(error))
    page.on("console", lambda message: print(message.text[:200]) if message.type == "error" else None)
    page.on("requestfailed", lambda request: print(request.url, request.failure))
    page.goto("http://127.0.0.1:8000/")
    try:
        page.locator('select[name="project"]').select_option("new", timeout=60000)
        page.locator('input[name="vms"]').fill("77")
        with page.expect_download() as event:
            page.locator("#save-xml").click()
        assert b"vms=77" in event.value.path().read_bytes()
        page.get_by_text("Calculate assessment", exact=False).first.click()
        page.get_by_text("Open new-build designer", exact=False).first.click()
        rack = page.locator('form:has(input[value="add_rack"])').first
        rack.evaluate("form => { if (form.closest('details')) form.closest('details').open = true }")
        rack.locator('input[name="name"]').fill("Test rack")
        rack.locator("button").click()
        page.locator(".rack-tile").get_by_text("Test rack").first.wait_for()
        with page.expect_download() as event:
            page.locator("#save-xml").click()
        xml = event.value.path().read_bytes()
        assert b"Test rack" in xml and b"vms=77" in xml
        with page.expect_download() as event:
            page.get_by_text("Download PDF").first.click()
        assert event.value.path().read_bytes().startswith(b"%PDF")
        page.reload()
        page.locator("#open-xml").wait_for(timeout=60000)
        assert not page.locator(".rack-tile").count()
        page.locator("#import").set_input_files({"name": "design.xml", "mimeType": "text/xml", "buffer": xml})
        page.locator(".rack-tile").get_by_text("Test rack").first.wait_for()
        page.locator("#import").set_input_files({"name": "bad.xml", "mimeType": "text/xml", "buffer": b"<invalid/>"})
        page.get_by_text("Invalid InfraQ XML", exact=False).wait_for()
        assert page.locator(".rack-tile").get_by_text("Test rack").first.is_visible()
        page.get_by_text("View workload plan", exact=False).first.click()
        page.get_by_text("Edit requirements", exact=False).first.click()
        assert page.locator('input[name="vms"]').input_value() == "77"
        assert not page.evaluate("localStorage.length || sessionStorage.length || document.cookie")
    except Exception:
        print(page.locator("body").inner_text()[:850])
        raise
    finally:
        browser.close()
