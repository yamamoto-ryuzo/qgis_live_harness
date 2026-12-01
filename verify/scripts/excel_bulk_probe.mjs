import { LivePage } from '../../scripts/live-drive.mjs';
import { readFileSync, readdirSync, writeFileSync, mkdirSync } from 'node:fs';
import { join } from 'node:path';
import os from 'node:os';

const regdir = join(os.homedir(), '.qgis-live');
const f = readdirSync(regdir).filter((x) => x.endsWith('-geo_driver.json')).sort().pop();
const reg = JSON.parse(readFileSync(join(regdir, f), 'utf8'));
const page = new LivePage(reg.live_dir);
await page.reset();
const out = [];

async function bc(pl, m, a = [], t = 120000) {
  try {
    const r = await page.bridgeCall(m, a, { pluginId: pl, timeoutMs: t });
    const ok = !(r && r.ok === false);
    out.push({ plugin: pl, method: m, status: ok ? 'pass' : 'fail', args: a, response: r, error: ok ? undefined : r?.error });
    console.log(ok ? 'PASS' : 'FAIL', `${pl}.${m}`, ok ? '' : r?.error);
    return r;
  } catch (e) {
    out.push({ plugin: pl, method: m, status: 'fail', args: a, error: String(e.message || e) });
    console.log('FAIL', `${pl}.${m}`, e.message);
    return null;
  }
}

const outdir = 'C:/devin/qgis_live_harness/verify/results/excel-bulk-probe';
const outdirWin = ['C:', 'devin', 'qgis_live_harness', 'verify', 'results', 'excel-bulk-probe'].join(String.fromCharCode(92));
mkdirSync(outdir, { recursive: true });

const lid = await page.pyeval(`from qgis.core import QgsVectorLayer,QgsFeature,QgsGeometry,QgsPointXY,QgsProject
from qgis.utils import iface
l=QgsVectorLayer('Point?crs=EPSG:4326&field=name:string(20)','FV_bulk_excel','memory')
for i,nm in enumerate(['a','b']):
    f=QgsFeature(l.fields()); f.setGeometry(QgsGeometry.fromPointXY(QgsPointXY(139.7+i,35.7+i))); f.setAttribute('name',nm); l.dataProvider().addFeature(f)
QgsProject.instance().addMapLayer(l); iface.setActiveLayer(l)
result=l.id()`);

await bc('geo_excel', 'applyDefaults', [lid, 'bulk']);
await bc('geo_excel', 'regenerateTemplates', [lid], 180000);
await bc('geo_excel', 'setLayerVariables', [{ xlsout_output_path_fixed: outdirWin }, lid]);
await bc('geo_excel', 'validateRun', ['bulk', lid, null]);
await bc('geo_excel', 'run', ['bulk', null, true], 240000);
await bc('geo_excel', 'setLayerVariables', [{ xlsout_output_path_fixed: null }, lid]);
await page.pyeval(`from qgis.core import QgsProject
for x in QgsProject.instance().mapLayersByName('FV_bulk_excel'): QgsProject.instance().removeMapLayer(x.id())
result='clean'`);

writeFileSync(join(outdir, 'results.json'), JSON.stringify({ generated: new Date().toISOString(), results: out }, null, 2));
console.log('DONE', join(outdir, 'results.json'));
