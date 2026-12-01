import { LivePage } from '../../scripts/live-drive.mjs';
import { readFileSync, readdirSync, writeFileSync, mkdirSync, existsSync } from 'node:fs';
import { join } from 'node:path';
import os from 'node:os';
const regdir=join(os.homedir(),'.qgis-live');
const f=readdirSync(regdir).filter(x=>x.endsWith('-geo_driver.json')).sort().pop();
const reg=JSON.parse(readFileSync(join(regdir,f),'utf8'));
const page=new LivePage(reg.live_dir); await page.reset();
const out=[]; const bs=String.fromCharCode(92);
const root='C:/devin/qgis_live_harness/verify/results/excel-fitimage-verify';
const rootWin=['C:','devin','qgis_live_harness','verify','results','excel-fitimage-verify'].join(bs);
const tplWin=['C:','devin','qgis_live_harness','verify','results','excel-template-verify','fit-image-template.xlsx'].join(bs);
mkdirSync(root,{recursive:true});
async function bc(m,a=[],t=180000){
 try{const r=await page.bridgeCall(m,a,{pluginId:'geo_excel',timeoutMs:t});const bad=!!(r&&r.ok===false);out.push({method:m,status:bad?'fail':'pass',args:a,response:r,error:bad?r?.error:undefined});console.log(bad?'FAIL':'PASS','geo_excel.'+m,bad?r?.error:'');return r}catch(e){out.push({method:m,status:'fail',args:a,error:String(e.message||e)});console.log('FAIL','geo_excel.'+m,e.message)}
}
async function closeExcel(){
 await page.pyeval(`try:
    import win32com.client
    xl=win32com.client.GetObject(Class='Excel.Application')
    for wb in list(xl.Workbooks): wb.Close(False)
    if xl.Workbooks.Count == 0: xl.Quit()
    result='excel-closed'
except Exception as e:
    result='excel-close-skip:'+str(e)`);
}
const lid=await page.pyeval(`from qgis.core import QgsVectorLayer,QgsFeature,QgsGeometry,QgsPointXY,QgsProject
from qgis.utils import iface
for x in QgsProject.instance().mapLayersByName('FV_excel_fitimage'): QgsProject.instance().removeMapLayer(x.id())
l=QgsVectorLayer('Point?crs=EPSG:4326&field=name:string(20)','FV_excel_fitimage','memory')
for i,nm in enumerate(['alpha','beta']):
    f=QgsFeature(l.fields()); f.setGeometry(QgsGeometry.fromPointXY(QgsPointXY(139.7+i,35.7+i))); f.setAttribute('name',nm); l.dataProvider().addFeature(f)
QgsProject.instance().addMapLayer(l); iface.setActiveLayer(l)
result=l.id()`);
await bc('applyDefaults',[lid,null]);
for (const c of [
 {script:'single',subdir:'single',runArgs:['single',1,true],expected:['FV_excel_fitimage_1.xlsx']},
 {script:'bulk',subdir:'bulk',runArgs:['bulk',null,true],expected:['FV_excel_fitimage_1.xlsx','FV_excel_fitimage_2.xlsx']},
]) {
 const dir=join(root,c.subdir); mkdirSync(dir,{recursive:true});
 await bc('setLayerVariables',[{xlsout_template_path:tplWin,xlsout_output_path_fixed:rootWin+bs+c.subdir,xlsout_output_path_variable:"concat('FV_excel_fitimage_', $id, '.xlsx')"},lid]);
 await bc('fieldMapping',[c.script,lid]);
 await bc('validateRun',[c.script,lid,c.script==='single'?1:null]);
 const rr=await bc('run',c.runArgs,300000);
 const files=c.expected.map(x=>join(dir,x)); const exists=files.map(x=>existsSync(x)); const okFiles=exists.every(Boolean) && (rr?.results||[]).every(x=>x.executed);
 out.push({method:'artifact.'+c.script,status:okFiles?'pass':'fail',files,exists,runResults:rr?.results||null});
 console.log(okFiles?'PASS':'FAIL','geo_excel.artifact.'+c.script,files.map((x,i)=>x+':'+exists[i]).join(' '));
 await closeExcel();
}
await page.pyeval(`from qgis.core import QgsProject
for x in QgsProject.instance().mapLayersByName('FV_excel_fitimage'): QgsProject.instance().removeMapLayer(x.id())
result='clean'`);
writeFileSync(join(root,'results.json'),JSON.stringify({generated:new Date().toISOString(),results:out},null,2));
console.log('DONE',join(root,'results.json'));
