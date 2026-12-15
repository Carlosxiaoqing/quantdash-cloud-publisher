"""Route only future Tencent jobs to the native Markdown adapter."""
import ast
import copy
import hashlib

REVIEWED_LEGACY_SHA256 = '20a0778031ea7e22d3a6feed41b28acd41748fb0c4549356b11895f26672c4d4'
PATCHED_LEGACY_SHA256 = '4cb2cf43bc8c9b1378d7086c636868fa80e640feb467d4876bb02c5690bdec44'
MARKER = '# quantdash-native-markdown-editor-v1'


def patch_source(source):
    if MARKER in source:
        if hashlib.sha256(source.encode()).hexdigest() != PATCHED_LEGACY_SHA256:
            raise ValueError('Previously patched Tencent source changed; stop')
        ast.parse(source)
        return source
    if hashlib.sha256(source.encode()).hexdigest() != REVIEWED_LEGACY_SHA256:
        raise ValueError('Deployed Tencent adapter differs from reviewed source; stop')
    tree = ast.parse(source)
    factory = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == 'publisher_from_environment')
    old = ast.get_source_segment(source, factory)
    anchor = '''    return TencentCloudBrowserPublisher(
        config=TencentCloudBrowserConfig.load(
            platform_directory(root, "tencent-cloud") / "browser.json"
        ),'''
    replacement = '''    # quantdash-native-markdown-editor-v1
    config = TencentCloudBrowserConfig.load(
        platform_directory(root, "tencent-cloud") / "browser.json"
    )
    publisher_class = TencentCloudBrowserPublisher
    if config.editor_url == "https://cloud.tencent.com/developer/article/write-new":
        from .tencent_cloud_new_editor import TencentCloudNewEditorPublisher
        publisher_class = TencentCloudNewEditorPublisher
    return publisher_class(
        config=config,'''
    if old.count(anchor) != 1:
        raise ValueError('Reviewed Tencent factory changed')
    updated = old.replace(anchor, replacement)
    result = source.replace(old, updated, 1)
    ast.parse(result)
    return result


def new_editor_config(original):
    cfg = copy.deepcopy(original)
    cfg['editor_url'] = 'https://cloud.tencent.com/developer/article/write-new'
    # Draft IDs and API paths are the platform's observed supported contracts.
    cfg['draft_api_path'] = '/developer/api/article/addArticleDraft'
    tag = "li.editor-publish-drawer__item:has-text('文章标签')"
    keyword = "li.editor-publish-drawer__item:has-text('自定义关键词')"
    def css(value): return [{'kind': 'css', 'value': value}]
    def role(value): return [{'kind': 'role', 'role': 'button', 'value': value, 'exact': True}]
    cfg['selectors'].update({
        'title': css('textarea.cdc-article-editor__title-input'),
        'body': css('.cm-content[contenteditable=true][data-language=markdown]'),
        'publish': role('去发布'),
        'publish_panel': css('.editor-publish-drawer'),
        'source_original': [{'kind': 'text', 'value': '原创', 'exact': True}],
        'tag_selector': css(tag+' input.cdc-tags-input__input'),
        'tag_option': css(tag+' .cdc-tags-input__dropdown-item'),
        'selected_tag': css(tag+' .cdc-tags-input__tag-text'),
        'keyword_selector': css(keyword+' input.cdc-tags-input__input'),
        'selected_keyword': css(keyword+' .cdc-tags-input__tag-text'),
        'summary': css('.editor-publish-drawer textarea[placeholder="请输入文章摘要"]'),
        'save_draft': role('存草稿'),
        'final_publish': role('确认发布'),
    })
    return cfg
