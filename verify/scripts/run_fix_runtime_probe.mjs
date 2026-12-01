import { LivePage } from '../../scripts/live-drive.mjs';
import { readFileSync, readdirSync } from 'node:fs';
import { join } from 'node:path';
import os from 'node:os';

const regdir = join(os.homedir(), '.qgis-live');
const f = readdirSync(regdir).filter((x) => x.endsWith('-geo_driver.json')).sort().pop();
const reg = JSON.parse(readFileSync(join(regdir, f), 'utf8'));
const page = new LivePage(reg.live_dir);
await page.reset();
const path = 'C:/devin/qgis_live_harness/verify/scripts/fix_runtime_probe.py';
const r = await page.pyeval(`path=${JSON.stringify(path)}
code=open(path,encoding='utf-8').read()
ns={'__file__':path,'__name__':'fix_runtime_probe'}
exec(compile(code,path,'exec'),ns)
result=ns.get('result')`);
console.log(JSON.stringify(r, null, 2));
