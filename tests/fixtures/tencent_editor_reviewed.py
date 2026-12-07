from typing import Any
import time
import re
from urllib.parse import urlparse

class Publisher:
    def _ensure_legacy_editor(self, page: Any) -> None:
        """Use the supported old-editor switch before filling a blank compose page."""
        new_title = page.locator("textarea.cdc-article-editor__title-input:visible")

        def old_ready() -> bool:
            return (
                new_title.count() == 0
                and self._maybe_first_visible(page, "title") is not None
                and self._maybe_first_visible(page, "save_draft") is not None
            )

        deadline = time.monotonic() + 14
        while time.monotonic() < deadline:
            if old_ready():
                return
            if new_title.count() == 1:
                break
            page.wait_for_timeout(200)
        else:
            raise RuntimeError("Tencent Cloud could not identify the old or new editor")

        location = urlparse(page.url)
        new_body = page.locator(".cm-content[contenteditable=true]:visible")
        if (
            location.scheme != "https"
            or location.hostname != "cloud.tencent.com"
            or location.path.rstrip("/") != "/developer/article/write-new"
            or location.query
            or new_title.input_value(timeout=2500).strip()
            or new_body.count() != 1
            or new_body.inner_text(timeout=2500).strip()
        ):
            raise RuntimeError("Tencent Cloud refused to switch a non-blank or unverified editor")

        # The control itself can be the text-bearing div rather than a child.
        switch = page.locator("div.header-btn:visible").filter(
            has_text=re.compile(r"^\s*使用旧版编辑器\s*$")
        )
        if switch.count() != 1:
            raise RuntimeError("Tencent Cloud new editor did not expose one old-editor switch")
        switch.click(timeout=5000)
        modal = page.locator(".cdc-modal__inner:visible").filter(
            has=page.get_by_text("切换旧版编辑器", exact=True)
        )
        modal.wait_for(state="visible", timeout=7000)
        option = modal.locator('input[type="radio"][value="仅切换旧版编辑器"]')
        if option.count() != 1:
            raise RuntimeError("Tencent Cloud old-editor dialog changed; no preference submitted")
        if not option.is_checked(timeout=2500):
            modal.get_by_text("仅切换旧版编辑器", exact=True).click(timeout=3500)
        if not option.is_checked(timeout=2500):
            raise RuntimeError("Tencent Cloud could not confirm the switch-only choice")
        modal.get_by_role("button", name="确认", exact=True).click(timeout=5000)

        deadline = time.monotonic() + 14
        while time.monotonic() < deadline:
            if old_ready():
                return
            page.wait_for_timeout(200)
        raise RuntimeError("Tencent Cloud did not reach the old editor after its supported switch")
