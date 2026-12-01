import { LivePage } from '../../scripts/live-drive.mjs';
import { readFileSync, readdirSync, writeFileSync, mkdirSync } from 'node:fs';
import { join } from 'node:path';
import os from 'node:os';
function findLiveDir(){
 const dir=join(os.homedir(),'.qgis-live');
 const files=readdirSync(dir).filter(f=>f.endsWith('-geo_driver.json')).map(f=>({f,m:Number(JSON.parse(readFileSync(join(dir,f),'utf8')).started||0)})).sort((a,b)=>b.m-a.m);
 return JSON.parse(readFileSync(join(dir,files[0].f),'utf8')).live_dir;
}
const page=new LivePage(findLiveDir()); await page.reset();
const out=[];
async function bc(plugin,method,args=[],timeoutMs=90000){
 try{const r=await page.bridgeCall(method,args,{pluginId:plugin,timeoutMs});const ok=!(r&&typeof r==='object'&&r.ok===false);out.push({plugin,method,status:ok?'pass':'fail',args,response:r,error:ok?undefined:r?.error});console.log((ok?'PASS ':'FAIL ')+plugin+'.'+method+(ok?'':' — '+r?.error));return r}catch(e){out.push({plugin,method,status:'fail',args,error:String(e.message||e)});console.log('FAIL '+plugin+'.'+method+' — '+e.message);return null}
}
function pick(obj,keys){const o={};for(const k of keys)if(obj&&obj[k]!==undefined)o[k]=obj[k];return o}
// Restore user settings polluted by the first runner (filtered to setter schemas).
await bc('geo_excel','setSettings',[{output_dir:'C:\Users\ryu.RYU-NOTE\Documents\geo_excel',dpi:'',template_list:'',template_single:'',auto_apply:true}]);
await bc('geo_import','setSettings',[{ckan_url:'https://catalog.data.metro.tokyo.lg.jp/api/3/',cache_dir:'C:\Users\ryu.RYU-NOTE\.geo_import_cache',results_limit:50,request_timeout:15,use_local_cache_all:false,local_cache_sites:[],debug:false,authcfg:'',auth_propagate:false,boxdrive_support:true,long_path_support:true}]);
await bc('geo_launcher','setSettings',[{exe_path:'',silent_install:true}]);
await bc('geo_webview','setSettings',[{kasugai_output_path:'',kasugai_install_path:'C:\kasugai\kasugai_canvas',kasugai_port:8510,kasugai_hosted_channel:'custom',kasugai_engine:'cesium',mac_auth_enabled:'false',mac_auth_allowed:'',port:8089}]);
await bc('geo_webview','cmsSettings',[{workspace:'wstest',project:'pjtest',model:'mdtest'}]);
// Corrected probes for runner false negatives.
mkdirSync('verify/results/full-runtime-repair/report',{recursive:true});
await bc('geo_report','openPanel');
await bc('geo_report','listLayouts');
const layouts=await bc('geo_report','listLayouts');
if(!(layouts?.layouts||[]).some(x=>x.name==='A4縦')) await bc('geo_report','addStandardLayout',['A4縦']);
await bc('geo_report','selectLayout',['A4縦']);
await bc('geo_report','saveLayoutProperties',['verify/results/full-runtime-repair/report/props.json']);
await bc('geo_report','loadLayoutProperties',['verify/results/full-runtime-repair/report/props.json']);
await page.pyeval(`from qgis.core import QgsProject,QgsPrintLayout\np=QgsProject.instance(); mgr=p.layoutManager()\nif not mgr.layoutByName('__verify_legend_layout__'):\n    ly=QgsPrintLayout(p); ly.initializeDefaults(); ly.setName('__verify_legend_layout__'); mgr.addLayout(ly)\nresult='layout-ready'`);
const lid=await page.pyeval(`ls=QgsProject.instance().mapLayersByName('市区町村') or QgsProject.instance().mapLayersByName('layer1')\nresult=ls[0].id() if ls else None`);
if(lid) await bc('geo_legend','addLayoutLegend',['__verify_legend_layout__','凡例',10,10,50,30,[lid],null,false]);
await page.pyeval(`from qgis.core import QgsProject\np=QgsProject.instance(); mgr=p.layoutManager(); ly=mgr.layoutByName('__verify_legend_layout__')\nmgr.removeLayout(ly) if ly else None\nresult='layout-cleaned'`);
// isolate geo_import server add/remove and persistence behavior
await bc('geo_import','openDialog');
await bc('geo_import','addServer',['verifyTemp','https://catalog.data.metro.tokyo.lg.jp/api/3/']);
await bc('geo_import','removeServer',['verifyTemp']);
await bc('geo_import','addServer',['verifyTemp2','https://catalog.data.metro.tokyo.lg.jp/api/3/']);
await bc('geo_import','reload',[],120000);
const st=await bc('geo_import','getSettings');
const persisted=!!(st?.custom_servers&&st.custom_servers.verifyTemp2);
out.push({plugin:'geo_import',method:'addServer.persistenceAfterReload',status:persisted?'pass':'fail',response:{custom_servers:st?.custom_servers||{}},error:persisted?undefined:'custom server lost after reload'});
console.log((persisted?'PASS ':'FAIL ')+'geo_import.addServer.persistenceAfterReload');
await bc('geo_import','closeDialog');
// retry Canvas admin now that local server responds on /api/capabilities
try{const caps=await fetch('http://127.0.0.1:8510/api/capabilities',{signal:AbortSignal.timeout(5000)});console.log('caps',caps.status)}catch(e){console.log('caps err',e.message)}
await bc('geo_webview','openKasugaiAdmin');
writeFileSync('verify/results/full-runtime-repair/results.json',JSON.stringify({generated:new Date().toISOString(),results:out},null,2));
