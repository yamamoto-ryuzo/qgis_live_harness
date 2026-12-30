"""developer-workspace テンプレートの export 展開テスト。"""

import json
import zipfile
from pathlib import Path

from geo_webview import kasugai_export as ke


def _make_template(root):
    (root / '.agents' / 'skills' / 'demo').mkdir(parents=True)
    (root / 'canvas_data' / 'plugins').mkdir(parents=True)
    (root / 'AGENTS.md').write_text('# original\n', encoding='utf-8')
    (root / '.agents' / 'manifest.json').write_text(
        json.dumps({'files': [
            'AGENTS.md',
            '.agents/manifest.json',
            '.agents/skills/demo/SKILL.md',
            'canvas_data/plugins/README.md',
        ]}, ensure_ascii=False),
        encoding='utf-8')
    (root / '.agents' / 'skills' / 'demo' / 'SKILL.md').write_text(
        '---\nname: demo\ndescription: demo\n---\n\noriginal skill\n',
        encoding='utf-8')
    (root / 'canvas_data' / 'plugins' / 'README.md').write_text(
        'plugins\n', encoding='utf-8')


class _FakeSettings:
    def __init__(self, values=None):
        self._values = dict(values or {})

    def value(self, key, default=None):
        return self._values.get(key, default)

    def setValue(self, key, value):
        self._values[key] = value


def _disable_launchers_and_fixed_zip_name(monkeypatch):
    monkeypatch.setattr(ke, '_ensure_engine_launchers',
                        lambda *_args, **_kwargs: [])
    monkeypatch.setattr(ke, 'export_zip_name', lambda *_args,
                        **_kwargs: 'kasugai_canvas_test.zip')


def test_copy_developer_workspace_initial_copy(tmp_path):
    template = tmp_path / 'template'
    out = tmp_path / 'out'
    _make_template(template)
    out.mkdir()
    result = ke.copy_developer_workspace(
        str(out), template_dir=str(template), allow_remote=False)
    assert result['ok'] is True
    assert 'AGENTS.md' in result['copied']
    assert '.agents/skills/demo/SKILL.md' in result['copied']
    assert (out / 'AGENTS.md').read_text(encoding='utf-8') == '# original\n'
    assert (out / '.agents' / 'kasugai-template-state.json').is_file()


def test_copy_developer_workspace_preserves_user_delete(tmp_path):
    template = tmp_path / 'template'
    out = tmp_path / 'out'
    _make_template(template)
    out.mkdir()
    ke.copy_developer_workspace(
        str(out), template_dir=str(template), allow_remote=False)
    (out / 'AGENTS.md').unlink()
    result = ke.copy_developer_workspace(
        str(out), template_dir=str(template), allow_remote=False)
    assert 'AGENTS.md' in result['preserved']
    assert not (out / 'AGENTS.md').exists()


def test_copy_developer_workspace_preserves_user_edit_and_updates_unmodified(tmp_path):
    template = tmp_path / 'template'
    out = tmp_path / 'out'
    _make_template(template)
    out.mkdir()
    ke.copy_developer_workspace(
        str(out), template_dir=str(template), allow_remote=False)
    (out / 'AGENTS.md').write_text('# user customized\n', encoding='utf-8')
    (template / 'AGENTS.md').write_text('# template v2\n', encoding='utf-8')
    (template / '.agents' / 'skills' / 'demo' / 'SKILL.md').write_text(
        '---\nname: demo\ndescription: demo\n---\n\nupdated skill\n',
        encoding='utf-8')
    result = ke.copy_developer_workspace(
        str(out), template_dir=str(template), allow_remote=False)
    assert 'AGENTS.md' in result['preserved']
    assert '.agents/skills/demo/SKILL.md' in result['updated']
    assert (out / 'AGENTS.md').read_text(encoding='utf-8') == '# user customized\n'
    skill_path = out / '.agents' / 'skills' / 'demo' / 'SKILL.md'
    assert 'updated skill' in skill_path.read_text(encoding='utf-8')


def test_export_zip_contains_agents_and_hidden_skills(monkeypatch, tmp_path):
    template = tmp_path / 'template'
    out = tmp_path / 'out'
    _make_template(template)
    out.mkdir()
    ke.copy_developer_workspace(
        str(out), template_dir=str(template), allow_remote=False)
    _disable_launchers_and_fixed_zip_name(monkeypatch)
    zip_path = ke._write_export_zip(str(out))
    with zipfile.ZipFile(zip_path) as zf:
        names = set(zf.namelist())
    assert 'AGENTS.md' in names
    assert '.agents/manifest.json' in names
    assert '.agents/skills/demo/SKILL.md' in names
    assert 'canvas_data/plugins/README.md' in names


def test_safe_workspace_relpath_rejects_traversal():
    assert ke._developer_workspace_safe_relpath('../x') is None
    assert ke._developer_workspace_safe_relpath('a/../x') is None
    assert ke._developer_workspace_safe_relpath('/x') is None
    assert ke._developer_workspace_safe_relpath('C:/x') is None
    assert ke._developer_workspace_safe_relpath(
        '.agents/skills/a/SKILL.md') == '.agents/skills/a/SKILL.md'


def test_download_developer_workspace_template_reads_manifest(monkeypatch):
    base = 'https://example.test/stable/'
    root = base + 'developer-workspace/'
    payloads = {
        root + '.agents/manifest.json': json.dumps({
            'files': ['AGENTS.md', '.agents/manifest.json'],
        }).encode('utf-8'),
        root + 'AGENTS.md': b'# remote\n',
    }
    monkeypatch.setattr(
        ke, '_download_url_bytes',
        lambda url, *args, **kwargs: payloads[url])
    files = ke._download_developer_workspace_template(base)
    assert files['AGENTS.md'] == b'# remote\n'
    assert '.agents/manifest.json' in files


def test_download_developer_workspace_template_excludes_state_file(monkeypatch):
    base = 'https://example.test/stable/'
    root = base + 'developer-workspace/'
    payloads = {
        root + '.agents/manifest.json': json.dumps({
            'files': [
                'AGENTS.md',
                '.agents/manifest.json',
                '.agents/kasugai-template-state.json',
            ],
        }).encode('utf-8'),
        root + 'AGENTS.md': b'# remote\n',
        root + '.agents/kasugai-template-state.json': b'{}\n',
    }
    monkeypatch.setattr(
        ke, '_download_url_bytes',
        lambda url, *args, **kwargs: payloads[url])
    files = ke._download_developer_workspace_template(base)
    assert '.agents/kasugai-template-state.json' not in files


def test_download_developer_workspace_template_rejects_traversal(monkeypatch):
    base = 'https://example.test/stable/'
    root = base + 'developer-workspace/'
    payloads = {
        root + '.agents/manifest.json': json.dumps({'files': ['../evil.js']}).encode('utf-8'),
    }
    monkeypatch.setattr(
        ke, '_download_url_bytes',
        lambda url, *args, **kwargs: payloads[url])
    try:
        ke._download_developer_workspace_template(base)
    except ValueError as exc:
        assert '不正なパス' in str(exc)
    else:
        raise AssertionError('traversal path was accepted')


def test_local_template_ignores_files_outside_workspace_namespace(tmp_path):
    template = tmp_path / 'template'
    out = tmp_path / 'out'
    _make_template(template)
    (template / 'index.html').write_text('bad launcher\n', encoding='utf-8')
    (template / 'evil.txt').write_text('bad\n', encoding='utf-8')
    out.mkdir()
    result = ke.copy_developer_workspace(
        str(out), template_dir=str(template), allow_remote=False)
    assert result['ok'] is True
    assert 'index.html' not in result['copied']
    assert 'evil.txt' not in result['copied']
    assert not (out / 'index.html').exists()
    assert not (out / 'evil.txt').exists()


def test_download_template_does_not_fetch_outside_workspace_namespace(monkeypatch):
    base = 'https://example.test/stable/'
    root = base + 'developer-workspace/'
    payloads = {
        root + '.agents/manifest.json': json.dumps({
            'files': [
                'AGENTS.md',
                '.agents/manifest.json',
                'index.html',
                'canvas_data/evil.geojson',
            ],
        }).encode('utf-8'),
        root + 'AGENTS.md': b'# remote\n',
    }
    fetched = []

    def fake_download(url, *args, **kwargs):
        fetched.append(url)
        return payloads[url]

    monkeypatch.setattr(ke, '_download_url_bytes', fake_download)
    files = ke._download_developer_workspace_template(base)
    assert sorted(files) == ['.agents/manifest.json', 'AGENTS.md']
    assert root + 'index.html' not in fetched
    assert root + 'canvas_data/evil.geojson' not in fetched


def test_write_export_zip_does_not_copy_workspace_when_missing(monkeypatch, tmp_path):
    out = tmp_path / 'out'
    out.mkdir()
    calls = []

    def fake_copy(*_args, **_kwargs):
        calls.append('called')

    monkeypatch.setattr(ke, '_qsettings', lambda: _FakeSettings())
    monkeypatch.setattr(ke, 'copy_developer_workspace', fake_copy)
    monkeypatch.setattr(ke, 'hosted_engine_base', lambda: 'https://example.test/stable/')
    monkeypatch.setattr(ke, 'export_zip_name', lambda: 'kasugai_canvas_test.zip')
    zip_path = ke._write_export_zip(str(out))
    assert calls == []
    with zipfile.ZipFile(zip_path) as zf:
        names = set(zf.namelist())
        index = zf.read('index.html').decode('utf-8')
    assert 'AGENTS.md' not in names
    assert not any(name.startswith('.agents/') for name in names)
    assert 'ui.config.sample.json' not in names
    assert 'id="setup-aiws-btn"' in index
    assert 'id="setup-uiconf-btn"' in index
    assert 'canvas-developer-workspace.zip' in index


def test_write_export_zip_explicit_workspace_overrides_disabled_setting_in_launcher(
        monkeypatch, tmp_path):
    out = tmp_path / 'out'
    (out / '.agents' / 'skills' / 'demo').mkdir(parents=True)
    (out / 'AGENTS.md').write_text('# agents\n', encoding='utf-8')
    (out / '.agents' / 'skills' / 'demo' / 'SKILL.md').write_text(
        'skill\n', encoding='utf-8')
    monkeypatch.setattr(
        ke, '_qsettings',
        lambda: _FakeSettings({ke.SETTINGS_KEY_DEVELOPER_WORKSPACE: '0'}))
    monkeypatch.setattr(
        ke, 'copy_developer_workspace',
        lambda *_args, **_kwargs: {'ok': True, 'copied': [], 'updated': [],
                                   'unchanged': [], 'preserved': []})
    monkeypatch.setattr(ke, 'hosted_engine_base', lambda: 'https://example.test/stable/')
    monkeypatch.setattr(ke, 'export_zip_name', lambda: 'kasugai_canvas_test.zip')
    zip_path = ke._write_export_zip(
        str(out), include_developer_workspace=True)
    with zipfile.ZipFile(zip_path) as zf:
        index = zf.read('index.html').decode('utf-8')
        assert 'AGENTS.md' in zf.namelist()
    assert 'href="AGENTS.md"' in index


def test_write_export_zip_explicit_disabled_keeps_index_fallback(
        monkeypatch, tmp_path):
    out = tmp_path / 'out'
    (out / '.agents').mkdir(parents=True)
    (out / 'AGENTS.md').write_text('# agents\n', encoding='utf-8')
    monkeypatch.setattr(ke, '_qsettings', lambda: _FakeSettings())
    monkeypatch.setattr(
        ke, 'copy_developer_workspace',
        lambda *_args, **_kwargs: (_ for _ in ()).throw(
            AssertionError('workspace copy must not run while explicitly disabled')))
    monkeypatch.setattr(ke, 'hosted_engine_base', lambda: 'https://example.test/stable/')
    monkeypatch.setattr(ke, 'export_zip_name', lambda: 'kasugai_canvas_test.zip')
    zip_path = ke._write_export_zip(
        str(out), include_developer_workspace=False)
    with zipfile.ZipFile(zip_path) as zf:
        names = set(zf.namelist())
        index = zf.read('index.html').decode('utf-8')
    assert 'AGENTS.md' not in names
    assert not any(name.startswith('.agents/') for name in names)
    # ZIP からは除外するが、index.html からは後取得できる。
    assert 'href="AGENTS.md"' in index
    assert 'id="setup-aiws-btn"' in index


def test_developer_workspace_setting_defaults_on_and_roundtrips(monkeypatch):
    settings = _FakeSettings()
    monkeypatch.setattr(ke, '_qsettings', lambda: settings)
    assert ke.get_developer_workspace_enabled() is True
    ke.set_developer_workspace_enabled(False)
    assert settings.value(ke.SETTINGS_KEY_DEVELOPER_WORKSPACE) == '0'
    assert ke.get_developer_workspace_enabled() is False
    ke.set_developer_workspace_enabled(True)
    assert ke.get_developer_workspace_enabled() is True


def test_write_export_zip_respects_disabled_workspace(monkeypatch, tmp_path):
    template = tmp_path / 'template'
    out = tmp_path / 'out'
    _make_template(template)
    out.mkdir()
    ke.copy_developer_workspace(
        str(out), template_dir=str(template), allow_remote=False)
    (out / 'canvas_data' / 'plugins' / 'user-plugin.js').write_text(
        'plugin\n', encoding='utf-8')
    monkeypatch.setattr(
        ke, '_qsettings',
        lambda: _FakeSettings({ke.SETTINGS_KEY_DEVELOPER_WORKSPACE: '0'}))
    _disable_launchers_and_fixed_zip_name(monkeypatch)

    def fail_copy(*_args, **_kwargs):
        raise AssertionError('workspace copy must not run while disabled')

    monkeypatch.setattr(ke, 'copy_developer_workspace', fail_copy)
    zip_path = ke._write_export_zip(str(out))
    with zipfile.ZipFile(zip_path) as zf:
        names = set(zf.namelist())
    assert 'AGENTS.md' not in names
    assert not any(name.startswith('.agents/') for name in names)
    assert 'canvas_data/plugins/README.md' not in names
    assert 'canvas_data/plugins/user-plugin.js' in names


def test_downloaded_template_state_marks_plugins_readme_as_template(tmp_path):
    out = tmp_path / 'out'
    readme = out / 'canvas_data' / 'plugins' / 'README.md'
    readme.parent.mkdir(parents=True)
    data = b'plugins\n'
    readme.write_bytes(data)
    state = {
        'name': 'kasugai-canvas-developer-workspace',
        'version': 1,
        'files': {'canvas_data/plugins/README.md': ke._sha256_bytes(data)},
    }
    state_path = out / '.agents' / 'kasugai-template-state.json'
    state_path.parent.mkdir(parents=True, exist_ok=True)
    state_path.write_text(json.dumps(state), encoding='utf-8')
    assert ke._is_workspace_template_plugins_readme(str(out)) is True


def test_disabled_workspace_zip_keeps_user_edited_plugins_readme(
        monkeypatch, tmp_path):
    template = tmp_path / 'template'
    out = tmp_path / 'out'
    _make_template(template)
    out.mkdir()
    ke.copy_developer_workspace(
        str(out), template_dir=str(template), allow_remote=False)
    (out / 'canvas_data' / 'plugins' / 'README.md').write_text(
        'user plugin documentation\n', encoding='utf-8')
    monkeypatch.setattr(
        ke, '_qsettings',
        lambda: _FakeSettings({ke.SETTINGS_KEY_DEVELOPER_WORKSPACE: '0'}))
    _disable_launchers_and_fixed_zip_name(monkeypatch)
    monkeypatch.setattr(
        ke, 'copy_developer_workspace',
        lambda *_args, **_kwargs: (_ for _ in ()).throw(
            AssertionError('workspace copy must not run while disabled')))
    zip_path = ke._write_export_zip(str(out))
    with zipfile.ZipFile(zip_path) as zf:
        names = set(zf.namelist())
        readme = zf.read('canvas_data/plugins/README.md').decode('utf-8')
    assert 'AGENTS.md' not in names
    assert not any(name.startswith('.agents/') for name in names)
    assert 'canvas_data/plugins/README.md' in names
    assert readme.replace('\r\n', '\n') == 'user plugin documentation\n'


def test_launcher_index_keeps_ai_workspace_download_when_disabled():
    enabled = ke._launcher_index_html(True)
    disabled = ke._launcher_index_html(False)
    for html in (enabled, disabled):
        assert '__T_AIWORK_TITLE__' in html
        assert 'AGENTS.md' in html
        assert 'href="AGENTS.md"' in html
        assert 'id="setup-aiws-btn"' in html
    assert '__T_UICONF_TITLE__' in disabled
    assert '__T_PACKAGEZIP__' in disabled


def test_launcher_ai_workspace_section_is_visible_outside_admin_details():
    html = ke._launcher_index_html(True)
    assert html.index('__T_AIWORK_TITLE__') < html.index('<section class="engine-picker"')
    assert html.index('__T_AIWORK_TITLE__') < html.index('<details class="admin-block">')
    assert html.index('__T_UICONF_TITLE__') > html.index('<details class="admin-block">')


def test_ensure_engine_launchers_shows_workspace_download_before_files_exist(
        monkeypatch, tmp_path):
    out = tmp_path / 'out'
    out.mkdir()
    for engine in ke._LAUNCHER_ENGINES:
        (out / '{0}.html'.format(engine)).write_text('old\n', encoding='utf-8')
    (out / 'index.html').write_text(
        '<a href="AGENTS.md">old ai link</a>\n', encoding='utf-8')
    monkeypatch.setattr(ke, '_qsettings', lambda: _FakeSettings())
    monkeypatch.setattr(ke, 'hosted_engine_base', lambda: 'https://example.test/stable/')
    monkeypatch.setattr(ke, 'export_zip_name', lambda: 'kasugai_canvas_test.zip')
    written = ke._ensure_engine_launchers(str(out))
    index = (out / 'index.html').read_text(encoding='utf-8')
    assert written
    assert 'id="setup-aiws-btn"' in index
    assert 'canvas-developer-workspace.zip' in index
    assert 'manual.href = "/api/" + apiName + "/download";' in index
    assert 'kasugai_canvas_test.zip' in index
    assert not (out / 'AGENTS.md').exists()
    assert not (out / 'ui.config.sample.json').exists()


def test_ensure_engine_launchers_includes_ai_section_when_enabled(
        monkeypatch, tmp_path):
    out = tmp_path / 'out'
    (out / '.agents').mkdir(parents=True)
    (out / 'AGENTS.md').write_text('# agents\n', encoding='utf-8')
    monkeypatch.setattr(ke, '_qsettings', lambda: _FakeSettings())
    monkeypatch.setattr(ke, 'hosted_engine_base', lambda: 'https://example.test/stable/')
    monkeypatch.setattr(ke, 'export_zip_name', lambda: 'kasugai_canvas_test.zip')
    ke._ensure_engine_launchers(str(out))
    index = (out / 'index.html').read_text(encoding='utf-8')
    assert 'href="AGENTS.md"' in index


def test_find_workspace_template_falls_back_to_adjacent_canvas_repo(monkeypatch, tmp_path):
    harness = tmp_path / 'qgis_live_harness'
    plugin_dir = harness / 'qgis-plugin' / 'geo_webview'
    plugin_dir.mkdir(parents=True)
    template = tmp_path / 'kasugai_canvas' / 'web' / 'developer-workspace'
    _make_template(template)
    monkeypatch.setattr(ke, 'find_kasugai_web_dir', lambda: None)
    monkeypatch.setattr(ke, '__file__', str(plugin_dir / 'kasugai_export.py'))
    assert ke.find_developer_workspace_template_dir() == str(template)


def test_export_data_server_serves_markdown_as_utf8():
    source = (Path(__file__).resolve().parents[2] /
              'qgis-plugin' / 'geo_webview' / 'server_manager.py').read_text(
                  encoding='utf-8')
    assert "'.md': 'text/markdown; charset=utf-8'" in source
    assert "'.markdown': 'text/markdown; charset=utf-8'" in source


def test_engine_distribution_setting_defaults_on_and_roundtrips(monkeypatch):
    settings = _FakeSettings()
    monkeypatch.setattr(ke, '_qsettings', lambda: settings)
    assert ke.get_engine_distribution_enabled() is True
    ke.set_engine_distribution_enabled(False)
    assert settings.value(ke.SETTINGS_KEY_ENGINE_DISTRIBUTION) == '0'
    assert ke.get_engine_distribution_enabled() is False
    ke.set_engine_distribution_enabled(True)
    assert ke.get_engine_distribution_enabled() is True


def test_engine_launcher_omits_setup_distribution_when_disabled():
    enabled = ke._engine_launcher_html(True)
    disabled = ke._engine_launcher_html(False)
    assert '__T_NF_SETUP_TITLE__' in enabled
    assert 'id="setup-engine-btn"' in enabled
    assert 'canvas-engine.zip' in enabled
    assert '__T_NF_SETUP_TITLE__' not in disabled
    assert 'id="setup-engine-btn"' not in disabled
    assert 'canvas-engine.zip' not in disabled
    assert '__T_NF_HOSTED_TITLE__' in disabled
    # セットアップ節が無い生成でも probing 用 JS が null 参照で止まらない
    assert 'if (btn && st) btn.onclick' in ke._ENGINE_LAUNCHER_HTML
    assert 'if (tried) tried.appendChild(li)' in ke._ENGINE_LAUNCHER_HTML


def test_engine_distribution_relpath_detection():
    assert ke._is_engine_distribution_relpath('cesium/index.html') is True
    assert ke._is_engine_distribution_relpath('shared/utils/x.js') is True
    assert ke._is_engine_distribution_relpath('favicon.ico') is True
    assert ke._is_engine_distribution_relpath('sw-duckdb.js') is True
    assert ke._is_engine_distribution_relpath('vendor-proxy-sw.js') is True
    assert ke._is_engine_distribution_relpath('index.html') is False
    assert ke._is_engine_distribution_relpath('cesium.html') is False
    assert ke._is_engine_distribution_relpath('canvas_data/shared/x.js') is False


def _make_export_with_downloaded_engine(root):
    root.mkdir(parents=True)
    (root / 'cesium').mkdir()
    (root / 'cesium' / 'index.html').write_text('engine\n', encoding='utf-8')
    (root / 'shared').mkdir()
    (root / 'shared' / 'app.js').write_text('shared\n', encoding='utf-8')
    (root / 'canvas_data').mkdir()
    (root / 'canvas_data' / 'data.txt').write_text('data\n', encoding='utf-8')
    (root / 'favicon.ico').write_bytes(b'ico')
    (root / 'sw-duckdb.js').write_text('sw\n', encoding='utf-8')
    (root / 'vendor-proxy-sw.js').write_text('proxy\n', encoding='utf-8')
    (root / 'kasugai_canvas.kasc').write_text('title: test\n', encoding='utf-8')


def test_write_export_zip_engine_disabled_excludes_runtime_but_keeps_project(
        monkeypatch, tmp_path):
    out = tmp_path / 'out'
    _make_export_with_downloaded_engine(out)
    monkeypatch.setattr(ke, '_qsettings', lambda: _FakeSettings())
    monkeypatch.setattr(ke, 'hosted_engine_base', lambda: 'https://example.test/stable/')
    monkeypatch.setattr(ke, 'export_zip_name', lambda: 'kasugai_canvas_test.zip')
    zip_path = ke._write_export_zip(
        str(out), include_engine_distribution=False)
    with zipfile.ZipFile(zip_path) as zf:
        names = set(zf.namelist())
        cesium_launcher = zf.read('cesium.html').decode('utf-8')
    assert 'cesium/index.html' not in names
    assert 'shared/app.js' not in names
    assert 'favicon.ico' not in names
    assert 'sw-duckdb.js' not in names
    assert 'vendor-proxy-sw.js' not in names
    assert 'cesium.html' in names
    assert 'index.html' in names
    assert 'kasugai_canvas.kasc' in names
    assert 'canvas_data/data.txt' in names
    assert 'id="setup-engine-btn"' not in cesium_launcher
    assert 'canvas-engine.zip' not in cesium_launcher
    # ファイル自体は配布抑制でも削除しない
    assert (out / 'cesium' / 'index.html').is_file()


def test_write_export_zip_explicit_engine_enabled_overrides_disabled_setting(
        monkeypatch, tmp_path):
    out = tmp_path / 'out'
    _make_export_with_downloaded_engine(out)
    monkeypatch.setattr(
        ke, '_qsettings',
        lambda: _FakeSettings({ke.SETTINGS_KEY_ENGINE_DISTRIBUTION: '0'}))
    monkeypatch.setattr(ke, 'hosted_engine_base', lambda: 'https://example.test/stable/')
    monkeypatch.setattr(ke, 'export_zip_name', lambda: 'kasugai_canvas_test.zip')
    zip_path = ke._write_export_zip(
        str(out), include_engine_distribution=True)
    with zipfile.ZipFile(zip_path) as zf:
        names = set(zf.namelist())
        cesium_launcher = zf.read('cesium.html').decode('utf-8')
    assert 'cesium/index.html' in names
    assert 'shared/app.js' in names
    assert 'favicon.ico' in names
    assert 'id="setup-engine-btn"' in cesium_launcher
    assert 'canvas-engine.zip' in cesium_launcher


def test_build_export_zip_respects_engine_distribution_setting(
        monkeypatch, tmp_path):
    out = tmp_path / 'out'
    _make_export_with_downloaded_engine(out)
    monkeypatch.setattr(
        ke, '_qsettings',
        lambda: _FakeSettings({ke.SETTINGS_KEY_ENGINE_DISTRIBUTION: '0'}))
    monkeypatch.setattr(ke, 'hosted_engine_base', lambda: 'https://example.test/stable/')
    monkeypatch.setattr(ke, 'export_zip_name', lambda: 'kasugai_canvas_test.zip')
    data = ke.build_export_zip(str(out))
    mem = tmp_path / 'memory.zip'
    mem.write_bytes(data)
    with zipfile.ZipFile(mem) as zf:
        names = set(zf.namelist())
        cesium_launcher = zf.read('cesium.html').decode('utf-8')
    assert 'cesium/index.html' not in names
    assert 'shared/app.js' not in names
    assert 'canvas_data/data.txt' in names
    assert 'id="setup-engine-btn"' not in cesium_launcher


def _make_engine_web(root):
    """install_engine_distribution 用の最小 Canvas web/ ツリーを作る。"""
    for engine in ke._LAUNCHER_ENGINES:
        (root / engine).mkdir(parents=True)
        (root / engine / 'index.html').write_text(
            '<html>{0}</html>'.format(engine), encoding='utf-8')
    (root / 'shared').mkdir()
    (root / 'shared' / 'app.js').write_text('shared', encoding='utf-8')
    for name in ke._ENGINE_DISTRIBUTION_FILES:
        (root / name).write_text(name, encoding='utf-8')
    (root / 'index.html').write_text('engine portal', encoding='utf-8')


def test_launcher_index_keeps_batch_download_buttons_when_disabled():
    for ai_enabled, engine_enabled in (
            (True, True), (True, False), (False, True), (False, False)):
        html = ke._launcher_index_html(ai_enabled, engine_enabled)
        assert 'id="setup-aiws-btn"' in html
        assert 'id="setup-engine-btn"' in html
        assert '__T_AIWORK_TITLE__' in html
        assert '__T_NF_SETUP_TITLE__' in html
        # index.html のエンジン取得は6エンジン個別ではなく canvas-engine.zip 一括。
        assert html.count('id="setup-engine-btn"') == 1
        assert 'canvas-engine.zip' in html


def test_install_engine_distribution_copies_web_and_preserves_root_index(
        monkeypatch, tmp_path):
    web = tmp_path / 'web'
    out = tmp_path / 'out'
    _make_engine_web(web)
    out.mkdir()
    (out / 'index.html').write_text('export launcher', encoding='utf-8')
    monkeypatch.setattr(
        ke, '_engine_distribution_web_candidates', lambda: [str(web)])
    monkeypatch.setattr(ke, '_local_engine_zip_candidates', lambda: [])

    result = ke.install_engine_distribution(str(out), allow_remote=False)

    assert result['ok'] is True
    assert result['source'] == str(web)
    assert result['preserved_root_index'] is True
    assert (out / 'index.html').read_text(
        encoding='utf-8') == 'export launcher'
    assert (out / 'cesium' / 'index.html').is_file()
    assert (out / 'shared' / 'app.js').is_file()
    assert ke._engine_distribution_complete(str(out)) is True

    second = ke.install_engine_distribution(str(out), allow_remote=False)
    assert second['ok'] is True
    assert second['source'] == 'existing'


def test_extract_engine_distribution_zip_filters_and_preserves_root_index(
        tmp_path):
    import io

    out = tmp_path / 'out'
    out.mkdir()
    (out / 'index.html').write_text('export launcher', encoding='utf-8')
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w') as zf:
        zf.writestr('index.html', 'engine portal')
        for engine in ke._LAUNCHER_ENGINES:
            zf.writestr('{0}/index.html'.format(engine), engine)
        zf.writestr('shared/app.js', 'shared')
        for name in ke._ENGINE_DISTRIBUTION_FILES:
            zf.writestr(name, name)
        zf.writestr('developer-workspace/AGENTS.md', 'not engine')
        zf.writestr('../evil.txt', 'evil')
    result = ke._extract_engine_distribution_zip_bytes(
        buf.getvalue(), str(out))

    assert result['ok'] is True
    assert result['preserved_root_index'] is True
    assert (out / 'index.html').read_text(
        encoding='utf-8') == 'export launcher'
    assert (out / 'cesium' / 'index.html').read_text(
        encoding='utf-8') == 'cesium'
    assert not (out / 'developer-workspace').exists()
    assert not (out.parent / 'evil.txt').exists()
    assert '../evil.txt' in result['skipped']


def test_install_engine_distribution_uses_local_zip_fallback(
        monkeypatch, tmp_path):
    web_zip = tmp_path / 'canvas-engine.zip'
    out = tmp_path / 'out'
    out.mkdir()
    (out / 'index.html').write_text('export launcher', encoding='utf-8')
    with zipfile.ZipFile(web_zip, 'w') as zf:
        for engine in ke._LAUNCHER_ENGINES:
            zf.writestr('{0}/index.html'.format(engine), engine)
        zf.writestr('shared/app.js', 'shared')
        for name in ke._ENGINE_DISTRIBUTION_FILES:
            zf.writestr(name, name)
        zf.writestr('index.html', 'engine portal')
    monkeypatch.setattr(ke, '_engine_distribution_web_candidates', lambda: [])
    monkeypatch.setattr(
        ke, '_local_engine_zip_candidates', lambda: [str(web_zip)])

    result = ke.install_engine_distribution(str(out), allow_remote=False)

    assert result['ok'] is True
    assert result['source'] == str(web_zip)
    assert result['preserved_root_index'] is True
    assert (out / 'index.html').read_text(
        encoding='utf-8') == 'export launcher'
    assert ke._engine_distribution_complete(str(out)) is True


def test_install_engine_distribution_incomplete_zip_is_not_success(
        monkeypatch, tmp_path):
    partial_zip = tmp_path / 'canvas-engine.zip'
    out = tmp_path / 'out'
    out.mkdir()
    with zipfile.ZipFile(partial_zip, 'w') as zf:
        zf.writestr('cesium/index.html', 'cesium')
    monkeypatch.setattr(ke, '_engine_distribution_web_candidates', lambda: [])
    monkeypatch.setattr(
        ke, '_local_engine_zip_candidates', lambda: [str(partial_zip)])

    result = ke.install_engine_distribution(str(out), allow_remote=False)

    assert result['ok'] is False
    assert ke._engine_distribution_complete(str(out)) is False
    # 部分展開のファイルは残し、後続候補や後取得で補完できるようにする。
    assert (out / 'cesium' / 'index.html').is_file()


def test_install_engine_distribution_incomplete_web_falls_back_to_zip(
        monkeypatch, tmp_path):
    web = tmp_path / 'web'
    out = tmp_path / 'out'
    complete_zip = tmp_path / 'canvas-engine.zip'
    (web / 'cesium').mkdir(parents=True)
    (web / 'cesium' / 'index.html').write_text('cesium', encoding='utf-8')
    out.mkdir()
    with zipfile.ZipFile(complete_zip, 'w') as zf:
        for engine in ke._LAUNCHER_ENGINES:
            zf.writestr('{0}/index.html'.format(engine), engine)
        zf.writestr('shared/app.js', 'shared')
        for name in ke._ENGINE_DISTRIBUTION_FILES:
            zf.writestr(name, name)
    monkeypatch.setattr(
        ke, '_engine_distribution_web_candidates', lambda: [str(web)])
    monkeypatch.setattr(
        ke, '_local_engine_zip_candidates', lambda: [str(complete_zip)])

    result = ke.install_engine_distribution(str(out), allow_remote=False)

    assert result['ok'] is True
    assert result['source'] == str(complete_zip)
    assert ke._engine_distribution_complete(str(out)) is True


def test_install_ui_config_sample_copies_once(monkeypatch, tmp_path):
    src = tmp_path / 'ui.config.sample.json'
    out = tmp_path / 'out'
    out.mkdir()
    src.write_text('{"sample": true}\n', encoding='utf-8')
    monkeypatch.setattr(
        ke, '_local_ui_config_sample_candidates', lambda: [str(src)])

    result = ke.install_ui_config_sample(str(out), allow_remote=False)
    assert result['ok'] is True
    assert result['source'] == str(src)
    assert (out / 'ui.config.sample.json').read_text(
        encoding='utf-8') == '{"sample": true}\n'

    src.write_text('{"sample": false}\n', encoding='utf-8')
    second = ke.install_ui_config_sample(str(out), allow_remote=False)
    assert second['ok'] is True
    assert second['source'] == 'existing'
    assert (out / 'ui.config.sample.json').read_text(
        encoding='utf-8') == '{"sample": true}\n'


def test_copy_developer_workspace_uses_bundled_zip_when_local_and_cdn_missing(
        monkeypatch, tmp_path):
    monkeypatch.setattr(ke, 'find_developer_workspace_template_dir', lambda: None)

    def _no_remote():
        raise RuntimeError('remote unavailable')

    monkeypatch.setattr(ke, '_download_developer_workspace_template', _no_remote)
    out = tmp_path / 'out'
    result = ke.copy_developer_workspace(str(out), allow_remote=True)

    assert result['ok'] is True
    assert result['source'].endswith('canvas-developer-workspace.zip')
    assert (out / 'AGENTS.md').is_file()
    assert (out / '.agents' / 'manifest.json').is_file()
    assert (out / '.agents' / 'kasugai-template-state.json').is_file()


def test_install_ui_config_sample_uses_bundled_file(monkeypatch, tmp_path):
    monkeypatch.setattr(ke, '_local_ui_config_sample_candidates', lambda: [])
    out = tmp_path / 'out'
    out.mkdir()
    result = ke.install_ui_config_sample(str(out), allow_remote=False)

    assert result['ok'] is True
    assert result['source'].endswith('ui.config.sample.json')
    assert (out / 'ui.config.sample.json').is_file()
