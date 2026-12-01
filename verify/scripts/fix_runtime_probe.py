import importlib
import json
import os
import shutil
import sys
import tempfile
import types

from qgis.core import (QgsExpressionContextUtils, QgsFeature, QgsGeometry,
                       QgsPointXY, QgsProject, QgsVectorLayer)
from qgis.PyQt.QtCore import QSettings
from qgis.utils import iface

REPO = r'C:/devin/qgis_live_harness/qgis-plugin'
OUTROOT = r'C:/devin/qgis_live_harness/verify/results/fix-runtime-probe'
os.makedirs(OUTROOT, exist_ok=True)
result = {'geo_import': {}, 'geo_userfunc': {}, 'geo_excel': {}}
cleanup_layer_ids = []


def load_alias_package(alias, pkgdir):
    pkg = types.ModuleType(alias)
    pkg.__path__ = [pkgdir]
    sys.modules[alias] = pkg
    return pkg


def load_alias_module(alias, modname, pkgdir):
    load_alias_package(alias, pkgdir)
    return importlib.import_module(alias + '.' + modname)


def close_excel():
    try:
        import win32com.client
        xl = win32com.client.GetObject(Class='Excel.Application')
        for wb in list(xl.Workbooks):
            wb.Close(False)
        if xl.Workbooks.Count == 0:
            xl.Quit()
    except Exception:
        pass


def make_layer(name, count=2):
    layer = QgsVectorLayer(
        'Point?crs=EPSG:4326&field=name:string(20)', name, 'memory')
    for i, nm in enumerate(['alpha', 'beta'][:count]):
        f = QgsFeature(layer.fields())
        f.setGeometry(QgsGeometry.fromPointXY(QgsPointXY(139.7 + i, 35.7 + i)))
        f.setAttribute('name', nm)
        layer.dataProvider().addFeature(f)
    QgsProject.instance().addMapLayer(layer)
    iface.setActiveLayer(layer)
    cleanup_layer_ids.append(layer.id())
    return layer

try:
    gi_pkgdir = os.path.join(REPO, 'geo_import')
    gi_settings = load_alias_module('geo_import_fix', 'settings', gi_pkgdir)
    gi_bridge = load_alias_module('geo_import_fix', 'bridge', gi_pkgdir)

    tmpdir = tempfile.mkdtemp(prefix='geo_import_fix_')
    qs = QSettings()
    keys = [
        'geo_import/cache_dir', 'geo_import/ckan_api', 'geo_import/authcfg',
        'geo_import/auth_propagate', 'geo_import/show_debug_info',
        'geo_import/boxdrive_support', 'geo_import/long_path_support',
        'geo_import/use_local_cache_all',
    ]
    backup = {k: qs.value(k) for k in keys}
    try:
        st = gi_settings.Settings()
        st.load()
        st.cache_dir = tmpdir
        plugin = types.SimpleNamespace(settings=st, dlg=None)
        bridge = gi_bridge.GeoImportBridge(plugin)

        r1 = json.loads(bridge.addServer(
            'FV_remote', 'https://example.com/api/3/'))
        r2 = json.loads(bridge.addServer('FV_local', tmpdir))

        st2 = gi_settings.Settings()
        st2.cache_dir = tmpdir
        st2.load()
        persisted = st2.custom_servers
        result['geo_import'] = {
            'remote_response': r1,
            'local_response': r2,
            'persisted': persisted,
            'pass': bool(
                r1.get('ok') and r1.get('type') == 'CKAN'
                and r2.get('ok') and r2.get('type') == 'LOCAL'
                and persisted.get('FV_remote', {}).get('type') == 'CKAN'
                and persisted.get('FV_remote', {}).get('url')
                == 'https://example.com/api/3/'
                and persisted.get('FV_local', {}).get('type') == 'LOCAL'
                and persisted.get('FV_local', {}).get('url')
                == os.path.abspath(tmpdir)
            ),
        }
    finally:
        for k, v in backup.items():
            if v is None:
                qs.remove(k)
            else:
                qs.setValue(k, v)
        shutil.rmtree(tmpdir, ignore_errors=True)
except Exception as e:
    result['geo_import'] = {'pass': False, 'error': str(e)}

try:
    uf_pkgdir = os.path.join(REPO, 'geo_userfunc')
    uf_bridge = load_alias_module('geo_userfunc_fix', 'bridge', uf_pkgdir)
    layer = make_layer('FV_fix_userfunc', 1)
    fid = next(layer.getFeatures()).id()
    plugin = types.SimpleNamespace(iface=iface)
    bridge = uf_bridge.GeoUserfuncBridge(plugin)
    raw = bridge._eval_expression('"name"', layer.id(), fid)
    resp = json.loads(raw)
    result['geo_userfunc'] = {
        'response': resp,
        'feature_id': fid,
        'pass': bool(resp.get('ok') and resp.get('value') == 'alpha'),
    }
except Exception as e:
    result['geo_userfunc'] = {'pass': False, 'error': str(e)}

try:
    ge_pkgdir = os.path.join(REPO, 'geo_excel')
    ge_settings = load_alias_module('geo_excel_fix', 'settings', ge_pkgdir)
    ge_bridge = load_alias_module('geo_excel_fix', 'bridge', ge_pkgdir)

    class RepoExcelPlugin:
        def __init__(self):
            self.iface = iface

        def tr(self, text):
            return text

        def _exec_script(self, script_name, layer_id, fid):
            path = os.path.join(ge_pkgdir, script_name)
            with open(path, encoding='utf-8') as f:
                src = f.read()
            src = src.replace('[% @layer_id %]', layer_id)
            if fid is not None:
                src = src.replace('[% $id %]', str(fid))
            ns = {'__name__': 'geo_excel_fix.' + script_name,
                  '__file__': path}
            try:
                exec(compile(src, path, 'exec'), ns)
            except Exception as e:
                return {'ok': False, 'error': str(e), 'ns': ns}
            return {'ok': True, 'ns': ns}

    layer = make_layer('FV_fix_excel', 2)
    fids = sorted(f.id() for f in layer.getFeatures())
    fid = fids[0]
    templdir = os.path.join(OUTROOT, 'templates')
    os.makedirs(templdir, exist_ok=True)
    list_tpl = os.path.join(templdir, 'list_template.xlsx')
    single_tpl = os.path.join(templdir, 'single_template.xlsx')
    ge_settings.generate_template(list_tpl, layer, 'list')
    ge_settings.generate_template(single_tpl, layer, 'single')
    list_tpl_fwd = list_tpl.replace(os.sep, '/')
    single_tpl_fwd = single_tpl.replace(os.sep, '/')

    def setvars(mapping):
        for k, v in mapping.items():
            QgsExpressionContextUtils.setLayerVariable(layer, k, v)

    plugin = RepoExcelPlugin()
    bridge = ge_bridge.GeoExcelBridge(plugin)
    runs = {}
    expected = []

    cases = [
        ('list', None, {
            'xlsout_list_template_path': list_tpl_fwd,
            'xlsout_list_output_path_fixed': OUTROOT + '/list',
            'xlsout_list_output_path_variable': 'fix_list.xlsx',
        }, os.path.join(OUTROOT, 'list', 'fix_list.xlsx')),
        ('single', fid, {
            'xlsout_template_path': single_tpl_fwd,
            'xlsout_output_path_fixed': OUTROOT + '/single',
            'xlsout_output_path_variable':
                "concat('fix_single_', $id, '.xlsx')",
        }, os.path.join(OUTROOT, 'single', f'fix_single_{fid}.xlsx')),
        ('bulk', None, {
            'xlsout_template_path': single_tpl_fwd,
            'xlsout_output_path_fixed': OUTROOT + '/bulk',
            'xlsout_output_path_variable':
                "concat('fix_bulk_', $id, '.xlsx')",
        }, os.path.join(OUTROOT, 'bulk', f'fix_bulk_{fids[0]}.xlsx')),
    ]
    for script, run_fid, vars_, expected_path in cases:
        os.makedirs(os.path.dirname(expected_path), exist_ok=True)
        setvars(vars_)
        resp = json.loads(bridge.run(script, run_fid, True))
        runs[script] = resp
        expected.append((script, expected_path, os.path.exists(expected_path)))
        close_excel()

    missing = os.path.join(OUTROOT, 'missing-dir')
    shutil.rmtree(missing, ignore_errors=True)
    setvars({'xlsout_list_output_path_fixed': missing.replace(os.sep, '/')})
    failresp = json.loads(bridge.run('list', None, True))
    close_excel()

    result['geo_excel'] = {
        'runs': runs,
        'artifacts': expected,
        'failure_response': failresp,
        'pass': bool(
            all(x[2] for x in expected)
            and all(runs[s].get('ok') and runs[s].get('executed')
                    for s in runs)
            and failresp.get('ok') is False
            and failresp.get('failed_count') == 1
            and failresp.get('executed') is False
        ),
    }
except Exception as e:
    result['geo_excel'] = {'pass': False, 'error': str(e)}
finally:
    close_excel()
    for lid in cleanup_layer_ids:
        layer = QgsProject.instance().mapLayer(lid)
        if layer is not None:
            QgsProject.instance().removeMapLayer(layer.id())
    QgsProject.instance().setDirty(False)

result['pass'] = all(
    result.get(k, {}).get('pass')
    for k in ('geo_import', 'geo_userfunc', 'geo_excel'))
with open(os.path.join(OUTROOT, 'results.json'), 'w', encoding='utf-8') as f:
    json.dump(result, f, ensure_ascii=False, indent=2)
