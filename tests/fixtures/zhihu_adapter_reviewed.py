"""Reviewed server adapter methods for offline regression tests.

Snapshot of source SHA256 452cbc2fa2fafc1795045941920e02f01ecb64551a501606c11fd8c555eba8f4.
No browser or network operations occur by importing this fixture.
"""

from __future__ import annotations

def _normalized_text(value: str) -> str:
    return re.sub(r"\s+", "", str(value)).strip()

def _expected_topics_covered(observed: list[str], expected: list[str]) -> bool:
    """Allow Zhihu auto-suggested extra topics as long as all expected ones remain."""
    if not expected:
        return True
    obs = {_normalized_text(item).casefold() for item in observed}
    exp = {_normalized_text(item).casefold() for item in expected}
    return exp.issubset(obs)

class ZhihuBrowserPublisher:
    def _run_existing_draft_publish(
        self,
        article: ArticleDraft,
        edit_url: str,
        *,
        commit: bool,
        before_click: Callable[[], None] | None = None,
    ) -> PublishResult | dict[str, Any]:
        _validate_zhihu_edit_url(edit_url)
        required = (
            "title",
            "body",
            "publish",
            "publish_settings",
            "cover_add",
            "question_selector",
            "question_search",
            "question_search_submit",
            "question_first_select",
            "question_confirm",
            "declaration_selector",
            "declaration_option",
            "topic_add",
            "topic_search",
            "topic_option",
            "selected_topic_remove",
            "selected_topic",
        )
        if commit:
            required += ("final_publish",)
        require_calibrated_selectors(self.config, required)
        remote_id = _draft_id_from_url(edit_url)

        with self._open_page() as page:
            self._load_existing_draft(page, article, edit_url)
            self._open_publish_settings(page)
            settings = self._fill_publish_settings(page, article)
            checked = self._assert_publish_settings(page, article, settings)
            self.artifacts_dir.mkdir(parents=True, exist_ok=True)
            prefix = "publish-preflight" if not commit else "prepublish"
            screenshot = self.artifacts_dir / (
                f"{article.job_id}-zhihu-{prefix}-{_timestamp()}.png"
            )
            page.screenshot(path=str(screenshot), full_page=True)
            if not commit:
                return {
                    "status": "publish_controls_validated",
                    "remote_id": remote_id,
                    "edit_url": _safe_page_url(page.url),
                    "settings": checked,
                    "screenshot": str(screenshot),
                    "final_button_clicked": False,
                    "publish_session_settings_verified": True,
                    "publish_session_settings_persisted": False,
                    "missing_topics": list(checked.get("missing_topics", [])),
                }

            final_button = self._final_publish_button(page)
            if final_button.is_disabled():
                raise RuntimeError("Zhihu final publish button is disabled")
            page.wait_for_timeout(500)
            checked = self._assert_publish_settings(page, article, settings)
            final_button.click(trial=True)

            requests: list[Any] = []
            responses: list[Any] = []
            outcomes: list[tuple[str, str | None, str]] = []

            def remember_request(request: Any) -> None:
                if _is_configured_api_url(
                    request.url, self.config.publish_api_paths
                ) and request.method.upper() not in {"GET", "HEAD", "OPTIONS"}:
                    requests.append(request)

            def remember_response(response: Any) -> None:
                if _is_configured_api_url(
                    response.url, self.config.publish_api_paths
                ):
                    responses.append(response)
                    outcomes.append(_zhihu_publish_api_outcome(response))

            page.on("request", remember_request)
            page.on("response", remember_response)
            if before_click is not None:
                before_click()
            # This is the only non-trial final publish click. There is no DOM
            # fallback and no retry after this line, regardless of outcome.
            final_button.click()
            result = self._wait_for_publication(
                page,
                article,
                remote_id=remote_id,
                requests=requests,
                responses=responses,
                outcomes=outcomes,
                settings=checked,
            )
            return PublishResult(
                result.remote_id,
                result.public_url,
                result.status,
                missing_topics=tuple(checked.get("missing_topics", [])),
            )

    def _fill_publish_settings(
        self, page: Any, article: ArticleDraft
    ) -> dict[str, Any]:
        if article.add_cover:
            raise ValueError("Zhihu cover upload must remain disabled")
        self._wait_visible(page, "cover_add")
        question = self._select_question(page, article.question_query)
        declaration = self._select_declaration(
            page, article.creation_declaration
        )
        missing_topics = self._select_topics(page, article.topics)
        return {
            "cover_added": False,
            "question_query": article.question_query,
            "selected_question": question,
            "creation_declaration": declaration,
            "topics": self._visible_texts(page, "selected_topic"),
            "missing_topics": missing_topics,
        }

    def _select_question(self, page: Any, query: str) -> str:
        if not query.strip():
            raise ValueError("Zhihu question query is required")
        selector = self._wait_visible(page, "question_selector")
        selector.click()
        search = self._wait_visible(page, "question_search")
        search.fill(query)
        self._wait_visible(page, "question_search_submit").click()
        deadline = time.monotonic() + 8
        selects: list[Any] = []
        while time.monotonic() < deadline:
            selects = self._visible_locators(page, "question_first_select")
            if selects:
                break
            page.wait_for_timeout(100)
        if not selects:
            raise RuntimeError("Zhihu question search returned no selectable result")
        first = selects[0]
        row_text = str(
            first.evaluate(
                """node => {
                  let current = node;
                  for (let depth = 0; depth < 6 && current; depth += 1) {
                    const text = (current.innerText || '').trim();
                    if (text && text !== '选择') return text;
                    current = current.parentElement;
                  }
                  return '';
                }"""
            )
        )
        first.click()
        selected_deadline = time.monotonic() + 5
        while time.monotonic() < selected_deadline:
            modal_text = page.locator(".QuestionSearchModal").inner_text()
            if "已选择 1 个" in modal_text:
                break
            page.wait_for_timeout(100)
        else:
            raise RuntimeError(
                "Zhihu first question result did not become selected"
            )
        self._wait_visible(page, "question_confirm").click()
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            selector = self._maybe_first_visible(page, "question_selector")
            if selector is not None:
                selected = re.sub(
                    r"\s+", " ", str(selector.inner_text())
                ).strip()
                if selected and _normalized_text(selected) != "未选择":
                    return re.sub(r"\s+", " ", row_text).strip()[:500]
            page.wait_for_timeout(100)
        raise RuntimeError(
            "Zhihu question selection did not read back after choosing "
            + re.sub(r"\s+", " ", row_text).strip()[:500]
        )

    def _select_declaration(self, page: Any, expected: str) -> str:
        if not expected.strip():
            raise ValueError("Zhihu creation declaration is required")
        selector = self._wait_visible(page, "declaration_selector")
        current = re.sub(r"\s+", " ", str(selector.inner_text())).strip()
        if _normalized_text(current) != _normalized_text(expected):
            selector.click()
            self._wait_visible(page, "declaration_option").click()
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            selector = self._maybe_first_visible(page, "declaration_selector")
            if selector is not None:
                current = re.sub(
                    r"\s+", " ", str(selector.inner_text())
                ).strip()
                if _normalized_text(current) == _normalized_text(expected):
                    return current
            page.wait_for_timeout(100)
        raise RuntimeError("Zhihu creation declaration read-back did not match")

    def _assert_publish_settings(
        self,
        page: Any,
        article: ArticleDraft,
        expected: dict[str, Any],
    ) -> dict[str, Any]:
        if article.add_cover or self._maybe_first_visible(page, "cover_add") is None:
            raise RuntimeError("Zhihu preflight could not prove that no cover was added")
        question = self._wait_visible(page, "question_selector")
        observed_question = re.sub(
            r"\s+", " ", str(question.inner_text())
        ).strip()
        if (
            not observed_question
            or _normalized_text(observed_question) == "未选择"
        ):
            raise RuntimeError("Zhihu question read-back did not match")
        declaration = self._wait_visible(page, "declaration_selector")
        observed_declaration = re.sub(
            r"\s+", " ", str(declaration.inner_text())
        ).strip()
        if _normalized_text(observed_declaration) != _normalized_text(
            article.creation_declaration
        ):
            raise RuntimeError("Zhihu creation declaration read-back did not match")
        selected_topics = self._visible_texts(page, "selected_topic")
        expected_topics = list(expected.get("topics", article.topics))
        if not _expected_topics_covered(selected_topics, expected_topics):
            raise RuntimeError(
                "Zhihu topic read-back did not match selected topics: "
                f"observed={selected_topics!r}; expected={expected_topics!r}"
            )
        if not expected.get("selected_question"):
            raise RuntimeError("Zhihu question selection was not confirmed")
        return {
            **expected,
            "question_control": observed_question,
            "creation_declaration": observed_declaration,
            "topics": selected_topics,
            "verified": True,
        }
