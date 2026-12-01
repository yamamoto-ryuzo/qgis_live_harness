import { LivePage } from '../../scripts/live-drive.mjs';
import { readFileSync, readdirSync, writeFileSync, mkdirSync, existsSync } from 'node:fs';
import { join } from 'node:path';
import os from 'node:os';

const regdir = join(os.homedir(), '.qgis-live');
const f = readdirSync(regdir).filter((x) => x.endsWith('-geo_driver.json')).sort().pop();
const reg = JSON.parse(readFileSync(join(regdir, f), 'utf8'));
const page = new LivePage(reg.live_dir);
await page.reset();
const out = [];
const bs = String.fromCharCode(92);
const root = 'C:/devin/qgis_live_harness/verify/results/excel-template-verify';
const rootWin = ['C:','devin','qgis_live_harness','verify','results','excel-template-verify'].join(bs);
mkdirSync(root, { recursive: true });

async function bc(pl, m, a = [], t = 180000) {
  try {
    const r = await page.bridgeCall(m, a, { pluginId: pl, timeoutMs: t });
    const bad = !!(r && r.ok === false);
    out.push({ plugin: pl, method: m, status: bad ? 'fail' : 'pass', args: a, response: r, error: bad ? r?.error : undefined });
    console.log(bad ? 'FAIL' : 'PASS', `${pl}.${m}`, bad ? r?.error : '');
    return r;
  } catch (e) {
    out.push({ plugin: pl, method: m, status: 'fail', args: a, error: String(e.message || e) });
    console.log('FAIL', `${pl}.${m}`, e.message);
    return null;
  }
}

const lid = await page.pyeval(`from qgis.core import QgsVectorLayer,QgsFeature,QgsGeometry,QgsPointXY,QgsProject
from qgis.utils import iface
for x in QgsProject.instance().mapLayersByName('FV_excel_templates'): QgsProject.instance().removeMapLayer(x.id())
l=QgsVectorLayer('Point?crs=EPSG:4326&field=name:string(20)','FV_excel_templates','memory')
for i,nm in enumerate(['alpha','beta']):
    f=QgsFeature(l.fields()); f.setGeometry(QgsGeometry.fromPointXY(QgsPointXY(139.7+i,35.7+i))); f.setAttribute('name',nm); l.dataProvider().addFeature(f)
QgsProject.instance().addMapLayer(l); iface.setActiveLayer(l)
result=l.id()`);
console.log('layer', lid);

await bc('geo_excel', 'applyDefaults', [lid, null]);
await bc('geo_excel', 'regenerateTemplates', [lid], 240000);

const cases = [
  { script: 'list', subdir: 'list', vars: { xlsout_list_output_path_fixed: rootWin + bs + 'list', xlsout_list_output_path_variable: 'FV_excel_templates_list.xlsx' }, runArgs: ['list', null, true], expected: ['FV_excel_templates_list.xlsx'] },
  { script: 'single', subdir: 'single', vars: { xlsout_output_path_fixed: rootWin + bs + 'single' }, runArgs: ['single', 1, true], expected: ['FV_excel_templates_1.xlsx'] },
  { script: 'bulk', subdir: 'bulk', vars: { xlsout_output_path_fixed: rootWin + bs + 'bulk' }, runArgs: ['bulk', null, true], expected: ['FV_excel_templates_1.xlsx', 'FV_excel_templates_2.xlsx'] },
];

for (const c of cases) {
  const dir = join(root, c.subdir);
  mkdirSync(dir, { recursive: true });
  await bc('geo_excel', 'setLayerVariables', [c.vars, lid]);
  await bc('geo_excel', 'validateRun', [c.script, lid, c.script === 'single' ? 1 : null]);
  const rr = await bc('geo_excel', 'run', c.runArgs, 300000);
  const files = c.expected.map((x) => join(dir, x));
  const exists = files.map((x) => existsSync(x));
  const okFiles = exists.every(Boolean);
  out.push({ plugin: 'geo_excel', method: `artifact.${c.script}`, status: okFiles ? 'pass' : 'fail', files, exists, runResults: rr?.results || null });
  console.log(okFiles ? 'PASS' : 'FAIL', `geo_excel.artifact.${c.script}`, files.map((x,i)=>`${x}:${exists[i]}`).join(' '));
  await page.pyeval(`try:
    import win32com.client
    xl=win32com.client.GetObject(Class='Excel.Application')
    for wb in list(xl.Workbooks): wb.Close(False)
    if xl.Workbooks.Count == 0: xl.Quit()
    result='excel-closed'
except Exception as e:
    result='excel-close-skip:'+str(e)`);
}

await page.pyeval(`from qgis.core import QgsProject
for x in QgsProject.instance().mapLayersByName('FV_excel_templates'): QgsProject.instance().removeMapLayer(x.id())
result='clean'`);
writeFileSync(join(root, 'results.json'), JSON.stringify({ generated: new Date().toISOString(), results: out }, null, 2));
console.log('DONE', join(root, 'results.json'));
