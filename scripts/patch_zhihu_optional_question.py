"""Version-checked adapter patch: an unmatched Zhihu question is optional.

This module only transforms source. It does not open a browser, create drafts,
change receipts or publish. The deployment step must back up and verify the
target independently.
"""
import ast
import hashlib


BASELINE_QUESTION_METHOD_SHA256 = 'd39ffb3294157845f263ecc192edc0c63afe013770c78fd8ccebb038405254c7'
QUESTION_METHOD = '''    def _select_question(self, page: Any, query: str) -> str:
        if not query.strip():
            return ""
        selector = self._wait_visible(page, "question_selector")
        selector.click()
        search = self._wait_visible(page, "question_search")
        search.fill(query)
        # Scope the action to the observed modal, not other page search bars.
        page.locator(".QuestionSearchModal").get_by_role(
            "button", name="搜索", exact=True
        ).click()
        deadline = time.monotonic() + 8
        normalized_query = _normalized_text(query).casefold()
        first = None
        row_text = ""
        while time.monotonic() < deadline:
            for candidate in self._visible_locators(page, "question_first_select"):
                candidate_text = str(candidate.evaluate(
                    """node => {
                      let current = node;
                      for (let depth = 0; depth < 6 && current; depth += 1) {
                        const text = (current.innerText || '').trim();
                        if (text && text !== '选择') return text;
                        current = current.parentElement;
                      }
                      return '';
                    }"""
                ))
                # Recommended rows may remain visible during/after searching.
                # An unrelated recommendation is not a matched question.
                if normalized_query in _normalized_text(candidate_text).casefold():
                    first, row_text = candidate, candidate_text
                    break
            if first is not None:
                break
            page.wait_for_timeout(100)
        if first is None:
            self._dismiss_question_search(page)
            return ""
        first.click()
        selected_deadline = time.monotonic() + 5
        while time.monotonic() < selected_deadline:
            modal_text = page.locator(".QuestionSearchModal").inner_text()
            if "已选择 1 个" in modal_text:
                break
            page.wait_for_timeout(100)
        else:
            raise RuntimeError("Zhihu first question result did not become selected")
        self._wait_visible(page, "question_confirm").click()
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            selector = self._maybe_first_visible(page, "question_selector")
            if selector is not None:
                selected = re.sub(r"\\s+", " ", str(selector.inner_text())).strip()
                if selected and _normalized_text(selected) != "未选择":
                    return re.sub(r"\\s+", " ", row_text).strip()[:500]
            page.wait_for_timeout(100)
        raise RuntimeError(
            "Zhihu question selection did not read back after choosing "
            + re.sub(r"\\s+", " ", row_text).strip()[:500]
        )'''


REPLACEMENTS = (
    (
        '''            "selected_question": question,
            "creation_declaration": declaration,''',
        '''            "selected_question": question,
            "question_selection_skipped": not bool(question),
            "question_skip_reason": (
                "no_selectable_result" if article.question_query.strip()
                else "no_query"
            ) if not question else "",
            "creation_declaration": declaration,''',
    ),
    (
        '''    def _select_declaration(self, page: Any, expected: str) -> str:''',
        '''    def _dismiss_question_search(self, page: Any) -> None:
        # Escape was verified against the existing QuestionSearchModal.
        # A dismissal failure is a UI error, not an empty search result.
        page.keyboard.press("Escape")
        page.locator(".QuestionSearchModal").wait_for(
            state="hidden", timeout=5000
        )

    def _select_declaration(self, page: Any, expected: str) -> str:''',
    ),
    (
        '''        if (
            not observed_question
            or _normalized_text(observed_question) == "未选择"
        ):
            raise RuntimeError("Zhihu question read-back did not match")''',
        '''        question_skipped = expected.get("question_selection_skipped") is True
        if not observed_question:
            raise RuntimeError("Zhihu question control could not be read")
        unselected = _normalized_text(observed_question) == "未选择"
        if question_skipped:
            if expected.get("selected_question") or not unselected:
                raise RuntimeError("Zhihu skipped question state did not read back")
        elif unselected:
            raise RuntimeError("Zhihu question read-back did not match")''',
    ),
    (
        '''        if not expected.get("selected_question"):
            raise RuntimeError("Zhihu question selection was not confirmed")''',
        '''        if not question_skipped and not expected.get("selected_question"):
            raise RuntimeError("Zhihu question selection was not confirmed")''',
    ),
)


def patched_source(source: str) -> str:
    tree = ast.parse(source)
    publisher = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == 'ZhihuBrowserPublisher')
    method = next(n for n in publisher.body if isinstance(n, ast.FunctionDef) and n.name == '_select_question')
    current = '\n'.join(source.splitlines()[method.lineno - 1:method.end_lineno])
    if hashlib.sha256(current.encode()).hexdigest() != BASELINE_QUESTION_METHOD_SHA256:
        raise ValueError("Adapter source differs from reviewed version; stop")
    source = source.replace(current, QUESTION_METHOD, 1)
    for before, after in REPLACEMENTS:
        if source.count(before) != 1:
            raise ValueError("Adapter source differs from reviewed version; stop")
        source = source.replace(before, after, 1)
    ast.parse(source)
    return source
