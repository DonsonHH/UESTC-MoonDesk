"""Optional browser test. Route all traffic to disposable local WSGI clients."""

import os
import tempfile
import time
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright
from werkzeug.test import Client
from werkzeug.wrappers import Response

from moondesk.qq_inbox import Inbox
from moondesk.staff import bootstrap, create_desk
from tests.test_desktop import LOCAL_ORIGIN, private_client
from tests.test_qq_inbox import ORIGIN


def open_page(browser, origin, client, width, errors):
    context = browser.new_context(
        viewport={"width": width, "height": 840},
        service_workers="block",
        timezone_id="Asia/Shanghai",
    )
    page = context.new_page()
    page.set_default_timeout(6000)
    page.on("pageerror", lambda exc: errors.append(str(exc)))

    def handle(route):
        request = route.request
        target = urlsplit(request.url)
        if f"{target.scheme}://{target.netloc}" != origin:
            errors.append("Unexpected external request")
            route.abort()
            return
        headers = {
            key: value for key, value in request.headers.items()
            if key in {"origin", "content-type", "x-moon-account", "x-moon-desk"}
        }
        with client.open(
            target.path, base_url=origin, method=request.method,
            headers=headers, data=request.post_data,
        ) as response:
            route.fulfill(
                status=response.status_code, body=response.get_data(),
                headers={
                    key: value for key, value in response.headers.items()
                    if key.lower() in {"content-type", "cache-control", "content-security-policy"}
                },
            )

    context.route("**/*", handle)
    return page


def run():
    with tempfile.TemporaryDirectory() as folder, sync_playwright() as playwright:
        root = Path(folder)
        bootstrap(root, time.time())
        operator = private_client(root, time.time)
        site = Client(create_desk(root, ORIGIN, None, Inbox(root)), Response)
        browser = playwright.chromium.launch(
            headless=True, executable_path=os.environ.get("MOONDESK_TEST_CHROME") or None,
        )
        errors = []
        try:
            admin = open_page(browser, LOCAL_ORIGIN, operator, 1280, errors)
            admin.goto(LOCAL_ORIGIN + "/admin")
            admin.locator("#open").click()
            admin.locator("#create [name=label]").fill("示例组长")
            admin.locator("#create [name=user]").fill("example-a")
            admin.locator("#accept").click()
            expect(admin.locator("#invite")).to_be_visible()
            invitation = admin.locator("#invite").inner_text()
            admin.locator("#cancel").click()

            staff = open_page(browser, ORIGIN, site, 390, errors)
            staff.goto(ORIGIN + "/desk/activate")
            staff.locator("#login [name=user]").fill("example-a")
            staff.locator("#login [name=code]").fill(invitation)
            staff.locator("#workPassword").fill("synthetic-password-only")
            staff.locator("#loginButton").click()
            expect(staff.locator("#rows .empty")).to_be_visible()
            staff.locator("#newEntry").click()
            staff.locator("#entryText").fill("示例甲 示例乙")
            staff.locator("#add [type=submit]").click()
            expect(staff.locator("#rows .row")).to_have_count(2)
            staff.locator("#listSearch").fill("示例乙")
            staff.locator("#rows button").first.click()
            staff.locator("#choices [value=normal]").check()
            staff.locator("#accept").click()
            expect(staff.locator("#rows .tag")).to_have_text("情况正常")
            expect(staff.locator("#progressCard .ring")).to_contain_text("50%")
            staff.locator('#nav [data-view="help"]').click()
            staff.locator("#workspace .brand").click()
            expect(staff.locator("#listSearch")).to_have_value("示例乙")
            staff.locator("#rows button").last.click()
            staff.locator("#accept").click()
            expect(staff.locator("#rows .empty")).to_be_visible()
            staff.locator("#rows button").click()
            expect(staff.locator("#rows .person strong")).to_have_text("示例甲")
            assert staff.evaluate("document.documentElement.scrollWidth <= innerWidth")
            admin.reload()
            expect(admin.locator("#users .tag")).to_have_text("已启用")
            admin.locator("#users .danger").click()
            admin.locator("#accept").click()
            expect(admin.locator("#users .tag")).to_have_text("已停用")
            staff.locator("#refresh").click()
            expect(staff.locator("#loginButton")).to_be_visible()
            expect(staff.locator("#rows .row")).to_have_count(0)
            assert not errors, errors
        finally:
            browser.close()
    print("Browser checks passed with isolated admin and staff clients.")


if __name__ == "__main__":
    run()
