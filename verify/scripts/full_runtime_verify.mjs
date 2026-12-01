// feature-verify runtime driver: exercises plugin bridge methods against real QGIS.
// Writes verify/results/full-runtime-<timestamp>/results.json.
// Explicitly destructive/system-wide operations are recorded as skip.
import { LivePage } from '../../scripts/live-drive.mjs';
import { readFileSync, readdirSync, writeFileSync, mkdirSync } from 'node:fs';
import { join, resolve } from 'node:path';
import os from 'node:os';

const TS = new Date().toISOString().replace(/[:.]/g,'-');
const OUTDIR = resolve('verify','results','full-runtime-'+TS);
mkdirSync(OUTDIR,{recursive:true});

function findLiveDir(){
  if(process.env.QGIS_LIVE_DIR) return process.env.QGIS_LIVE_DIR;
  const dir=join(os.homedir(),'.qgis-live');
  const files=readdirSync(dir).filter(f=>f.endsWith('-geo_driver.json'))
    .map(f=>({f,m:Number(JSON.parse(readFileSync(join(dir,f),'utf8')).started||0)}))
    .sort((a,b)=>b.m-a.m);
  if(!files.length) throw new Error('no geo_driver registry');
  return JSON.parse(readFileSync(join(dir,files[0].f),'utf8')).live_dir;
}
const liveDir=findLiveDir();
const page=new LivePage(liveDir);
await page.reset();
const results=[];
const artifacts={outdir:OUTDIR,liveDir};
function add(plugin,method,status,rec={}){
  const r={plugin,method,status,ts:new Date().toISOString(),...rec};
  results.push(r);
  console.log(`${status.toUpperCase()} ${plugin}.${method}${rec.error?' — '+String(rec.error).slice(0,180):''}`);
}
function trunc(x){
  try{const s=JSON.stringify(x);return s.length>2200?{__truncated:true,text:s.slice(0,2200)}:x}
  catch{return String(x).slice(0,2200)}
}
async function py(code,timeoutMs=60000){return page.pyeval(code,{timeoutMs})}
async function bc(plugin,method,args=[],timeoutMs=90000){
  try{
    const r=await page.bridgeCall(method,args,{pluginId:plugin,timeoutMs});
    const ok=!(r&&typeof r==='object'&&r.ok===false);
    add(plugin,method,ok?'pass':'fail',{args,response:trunc(r),error:ok?undefined:(r?.error||JSON.stringify(r).slice(0,300))});
    return r;
  }catch(e){add(plugin,method,'fail',{args,error:String(e.message||e)});return null}
}
function skip(plugin,method,reason){add(plugin,method,'skip',{reason})}
async function closeAuxWindows(){
  await py(`from qgis.PyQt.QtWidgets import QApplication,QMessageBox\nfor w in list(QApplication.topLevelWidgets()):\n    if w is iface.mainWindow() or not w.isVisible():\n        continue\n    cn=w.__class__.__name__\n    if isinstance(w,QMessageBox) or cn in ('GeoExcelSettingsDialog','GeoLauncherDialog','GeoUserfuncManagerDialog','ModeSwitchDialog','ConnInfoDialog'):\n        try: w.close()\n        except Exception: pass\nresult='closed'`,20000).catch(()=>{});
}
function esc(s){return String(s).replace(/\\/g,'/')}

// controlled state: backup dirty project copy, remember current project, use disposable memory layers
const prior=await py(`from qgis.core import QgsProject\np=QgsProject.instance()\nresult={'file':p.fileName(),'dirty':p.isDirty(),'layers':list(p.mapLayers().keys())}`);
artifacts.priorProject=prior;
if(prior?.dirty){
  const backup=esc(OUTDIR)+'/preverify-project-backup.qgs';
  await py(`from qgis.core import QgsProject\np=QgsProject.instance()\np.write(r'''${backup}''')\nresult='backup'`,60000);
  artifacts.projectBackup=backup;
}
await py(`from qgis.core import QgsProject\nQgsProject.instance().clear()\nresult='cleared'`);
const created=await py(`from qgis.core import QgsVectorLayer,QgsFeature,QgsGeometry,QgsPointXY,QgsFields,QgsField,QgsProject\nfrom qgis.PyQt.QtCore import QVariant\nfrom qgis.utils import iface\n\ndef fields():\n    fs=QgsFields()\n    for n,t in [('name',QVariant.String),('市区町村名',QVariant.String),('地目',QVariant.String),('population',QVariant.Int),('n',QVariant.Int),('city',QVariant.String)]:\n        fs.append(QgsField(n,t))\n    return fs\n\ndef make(name,geomkind,coords):\n    lyr=QgsVectorLayer(geomkind+'?crs=EPSG:4326',name,'memory')\n    pr=lyr.dataProvider(); pr.addAttributes(fields()); lyr.updateFields()\n    vals=[('渋谷区','渋谷区','宅地',230000,5,'東京'),('新宿区','新宿区','宅地',340000,15,'東京'),('港区','港区','森林',250000,25,'東京')]\n    fs=[]\n    for i,v in enumerate(vals):\n        f=QgsFeature(lyr.fields())\n        if geomkind=='LineString':\n            f.setGeometry(QgsGeometry.fromPolylineXY([QgsPointXY(139.70+i*.01,35.68),QgsPointXY(139.705+i*.01,35.685)]))\n        else:\n            x,y=coords[i%len(coords)]; f.setGeometry(QgsGeometry.fromPointXY(QgsPointXY(x,y)))\n        f.setAttributes(list(v)); fs.append(f)\n    pr.addFeatures(fs); lyr.updateExtents(); QgsProject.instance().addMapLayer(lyr)\n    return lyr\nl1=make('layer1','Point',[(139.70,35.68),(139.71,35.69),(139.72,35.70)])\nroad=make('道路','LineString',[])\ncity=make('市区町村','Point',[(139.70,35.68),(139.71,35.69),(139.72,35.70)])\nfuden=make('筆','Point',[(139.70,35.68),(139.71,35.69),(139.72,35.70)])\ncity2=make('市区町村界','Point',[(139.70,35.68),(139.71,35.69),(139.72,35.70)])\niface.setActiveLayer(l1)\nmt=QgsProject.instance().mapThemeCollection()\nroot=QgsProject.instance().layerTreeRoot()\nmodel=iface.layerTreeView().layerTreeModel()\nfor nm in ('概況図','検索前','verify_theme'):\n    if nm not in mt.mapThemes(): mt.insert(nm,mt.createThemeFromCurrentState(root,model))\nresult={'layer1':l1.id(),'road':road.id(),'city':city.id(),'fuden':fuden.id(),'city2':city2.id(),'fid':1}`);
Object.assign(artifacts,created);

// geo_driver
{
 const p='geo_driver';
 const prof=await bc(p,'layerOrgProfiles');
 const active=prof?.active||'default';
 await bc(p,'pluginInfo'); await bc(p,'status'); await bc(p,'deployMode');
 await bc(p,'layerOrgRules',[active]); await bc(p,'setLayerOrgProfile',[active]);
 await bc(p,'organizeLayers',[active,true]);
 await bc(p,'placeLayer',[artifacts.layer1,{plugin_id:'verify',format:'memory'}]);
 await bc(p,'scaleStyleProfiles'); await bc(p,'scaleStyleTable',['default']);
 await bc(p,'setScaleStyleProfile',['default']);
 await bc(p,'suggestScaleWidth',[artifacts.road,'road',5000,'default']);
 await bc(p,'applyScaleWidth',[artifacts.road,'road',5000,'mm','default',true]);
 await bc(p,'applyScaleWidth',[artifacts.road,'road',5000,'meters','default',false]);
 await bc(p,'openAiPanel'); await closeAuxWindows();
 await bc(p,'openConnInfo'); await closeAuxWindows();
 await bc(p,'openDeployMode'); await closeAuxWindows();
 await bc(p,'listDevPlugins'); await bc(p,'hotReload',[[]]);
 await bc(p,'remoteControl',[]);
 await bc(p,'auditLog',[5,null]); await bc(p,'auditSettings',[]);
}

// geo_excel
{
 const p='geo_excel';
 const before=await page.bridgeCall('settings',[],{pluginId:p,timeoutMs:30000}).catch(()=>null);
 await bc(p,'pluginInfo'); await bc(p,'status'); await bc(p,'listScripts'); await bc(p,'settings'); await bc(p,'checkExcel');
 await bc(p,'setSettings',[{output_dir:esc(OUTDIR)+'/excel',dpi:'150',auto_apply:true}]);
 await bc(p,'applyDefaults',[artifacts.layer1,null]);
 await bc(p,'regenerateTemplates',[artifacts.layer1]);
 await bc(p,'layerVariables',[artifacts.layer1]);
 await bc(p,'setLayerVariables',[{xlsout_output_path_fixed:esc(OUTDIR)+'/excel/single.xlsx'},artifacts.layer1]);
 await bc(p,'validateRun',['list',artifacts.layer1,null]);
 await bc(p,'validateRun',['single',artifacts.layer1,1]);
 await bc(p,'fieldMapping',['single',artifacts.layer1]);
 await bc(p,'run',['list',null,true],180000);
 await bc(p,'run',['single',1,true],180000);
 await bc(p,'openSettings'); await closeAuxWindows();
 if(before) await bc(p,'setSettings',[before.defaults||before]);
 await bc(p,'setLayerVariables',[{xlsout_output_path_fixed:null},artifacts.layer1]);
}

// geo_import: real Tokyo CKAN import path
{
 const p='geo_import';
 const st0=await page.bridgeCall('getSettings',[],{pluginId:p,timeoutMs:30000}).catch(()=>null);
 await bc(p,'pluginInfo'); await bc(p,'status'); await bc(p,'openDialog');
 await new Promise(r=>setTimeout(r,800));
 await bc(p,'listServers'); await bc(p,'getSettings'); await bc(p,'listGroups'); await bc(p,'results');
 await bc(p,'addServer',['verifyTokyo','https://catalog.data.metro.tokyo.lg.jp/api/3/']);
 await bc(p,'selectServers',[['verifyTokyo']]);
 await bc(p,'testServer',['https://catalog.data.metro.tokyo.lg.jp/api/3/'],120000);
 await bc(p,'search',['避難所'],180000);
 const res=await bc(p,'results');
 await bc(p,'gotoPage',[1],120000); await bc(p,'nextPage',[],120000); await bc(p,'prevPage',[],120000);
 const items=res?.items||[];
 const picked=Math.max(0,items.findIndex(x=>String(x.title).includes('避難所')));
 await bc(p,'selectResult',[picked]); await bc(p,'selectResults',[[picked]]);
 await bc(p,'datasetDetails',[picked]);
 const resources=await bc(p,'resources');
 const rs=resources?.resources||[];
 const candi=rs.findIndex(r=>/csv|geojson/i.test(String(r.format||r.name||r.url||'')));
 const ri=candi>=0?candi:0;
 await bc(p,'checkResources',[[ri]]);
 const beforeLayers=await py(`result=list(QgsProject.instance().mapLayers().keys())`);
 await bc(p,'loadSelected',[],180000);
 const afterLayers=await py(`result=list(QgsProject.instance().mapLayers().keys())`);
 artifacts.importedLayers=(afterLayers||[]).filter(x=>!(beforeLayers||[]).includes(x));
 await bc(p,'link',[false]);
 await bc(p,'formatFilter',['GeoJSON']); await bc(p,'formatFilter',[null]);
 await bc(p,'localCache',[]); await bc(p,'checkGroups',['all'],180000);
 skip(p,'refreshCache','全件キャッシュ再構築は長時間・サーバ負荷が大きいため非実行');
 await bc(p,'reload',[],180000);
 await bc(p,'openDisclaimer'); await closeAuxWindows();
 await bc(p,'openProviders'); await closeAuxWindows();
 await bc(p,'openSettings'); await closeAuxWindows();
 await bc(p,'removeServer',['verifyTokyo']);
 if(st0) await bc(p,'setSettings',[pick(st0,['ckan_url','cache_dir','results_limit','request_timeout','use_local_cache_all','local_cache_sites','debug','authcfg','auth_propagate','boxdrive_support','long_path_support'])]);
 await bc(p,'closeDialog');
 if(artifacts.importedLayers?.length) await py(`from qgis.core import QgsProject\np=QgsProject.instance()\nfor lid in ${JSON.stringify(artifacts.importedLayers)}:\n    if p.mapLayer(lid): p.removeMapLayer(lid)\nresult='removed'`);
}

// geo_launcher
{
 const p='geo_launcher';
 const st=await page.bridgeCall('getSettings',[],{pluginId:p,timeoutMs:30000}).catch(()=>null);
 await bc(p,'pluginInfo'); await bc(p,'status'); await bc(p,'isInstalled'); await bc(p,'installStatus'); await bc(p,'getSettings');
 await bc(p,'setSettings',[{silent_install:true}]);
 await bc(p,'openDialog'); await closeAuxWindows();
 await bc(p,'openSettings'); await closeAuxWindows();
 await bc(p,'openDocs');
 await bc(p,'launch');
 skip(p,'install','既にインストール済み。インストーラ実行はシステム状態を変えるため非実行');
 skip(p,'uninstall','アンインストールは破壊的なシステム変更のため非実行');
 if(st) await bc(p,'setSettings',[{exe_path:st.exe_path??st.exe_path_setting??'',silent_install:st.silent_install}]);
}

// geo_legend
{
 const p='geo_legend';
 await bc(p,'pluginInfo'); await bc(p,'status'); await bc(p,'openDock');
 await new Promise(r=>setTimeout(r,500));
 await bc(p,'refresh'); await bc(p,'selectCurrentLayer');
 const ds=await bc(p,'listDatasets');
 const sel=(ds?.datasets||[]).find(d=>d.layer_id===artifacts.city)||ds?.datasets?.[0];
 if(sel) await bc(p,'selectDataset',[sel.text]);
 await bc(p,'legend'); await bc(p,'legendSpec',[artifacts.city]); await bc(p,'listStyles');
 const op=await bc(p,'opacity',[]); await bc(p,'opacity',[0.5]); if(op?.opacity!=null) await bc(p,'opacity',[op.opacity]);
 await bc(p,'applyCategories',[artifacts.city,'地目','Spectral',null,null]);
 await bc(p,'applyGraduated',[artifacts.city,'population',3,'Viridis','equal']);
 await bc(p,'applyRules',[artifacts.city,[{filter:'"n" >= 10',label:'大',color:'#e31a1c',width:0.5}],'その他']);
 await bc(p,'applySingleSymbol',[artifacts.city,'#1f78b4']);
 const styles=await bc(p,'listStyles'); if(styles?.current) await bc(p,'setStyle',[styles.current]);
 await bc(p,'registerLayer',[artifacts.city,91]);
 const vars=await bc(p,'legendVariables');
 const vn=(vars?.variables||[]).find(v=>v.layer_id===artifacts.city)?.name;
 if(vn){await bc(p,'setLegendVariable',[vn,'92']);await bc(p,'deleteLegendVariable',[vn])}
 await bc(p,'registerCurrentLayer',[93]);
 const vars2=await bc(p,'legendVariables');
 for(const v of (vars2?.variables||[]).filter(v=>v.value==='93'||v.layer_id===artifacts.layer1)) await bc(p,'deleteLegendVariable',[v.name]);
 await py(`from qgis.core import QgsProject,QgsPrintLayout
p=QgsProject.instance(); mgr=p.layoutManager()
ly=mgr.layoutByName('__verify_legend_layout__')
if ly is None:
    ly=QgsPrintLayout(p); ly.initializeDefaults(); ly.setName('__verify_legend_layout__'); mgr.addLayout(ly)
result=ly.name()`);
 await bc(p,'addLayoutLegend',['__verify_legend_layout__','凡例',10,10,50,30,[artifacts.city],null,false]);
 const lp=esc(OUTDIR);
 await bc(p,'exportLegendImage',[lp+'/legend.png',[artifacts.city],'凡例',96]);
 await bc(p,'exportLegend',[lp+'/legend.svg',[artifacts.city],'凡例',96,'svg']);
 await bc(p,'exportLegendHtml',[lp+'/legend.html',[artifacts.city],'凡例',null]);
 await bc(p,'closeDock');
}

// geo_report
{
 const p='geo_report';
 await bc(p,'pluginInfo'); await bc(p,'status'); await bc(p,'openPanel');
 await bc(p,'listLayouts'); await bc(p,'listStandardLayouts'); await bc(p,'listPropertyFiles');
 await bc(p,'addStandardLayout',['A4縦']);
 await bc(p,'selectLayout',['A4縦']);
 await bc(p,'refresh'); await bc(p,'layoutInfo'); await bc(p,'listItems');
 const items=await bc(p,'listItems');
 const item=(items?.items||[]).find(x=>/title|タイトル|label/i.test(String(x.name||x.id||'')))||items?.items?.[0];
 if(item){
   const key=item.id||item.name||item.uuid;
   await bc(p,'itemProperties',[key]);
   await bc(p,'setItemProperties',[key,{text:'検証タイトル'}]);
 }
 const lp=esc(OUTDIR)+'/report';
 mkdirSync(lp,{recursive:true});
 const saved=await bc(p,'saveLayoutProperties',[lp+'/props.json']);
 if(saved?.path) await bc(p,'loadLayoutProperties',[saved.path]);
 const po=await bc(p,'printOptions',[]);
 await bc(p,'printOptions',[{scale:2500,angle:0}]);
 if(po) await bc(p,'printOptions',[{scale:po.scale,angle:po.angle}]);
 await bc(p,'showPrintArea',[true]); await bc(p,'showPrintArea',[false]);
 await bc(p,'previewLayout',['A4縦','png',50,lp,true]);
 await bc(p,'previewLayout',['A4縦','pdf',null,lp,false]);
 await bc(p,'previewThumbnails',[['A4縦'],40]);
 await bc(p,'duplicateLayout',['A4縦','__verify_dup']);
 await bc(p,'renameLayout',['__verify_dup','__verify_renamed']);
 await bc(p,'createLayout',['__verify_empty']);
 await bc(p,'removeLayout',['__verify_empty']);
 await bc(p,'openLayoutManager'); await closeAuxWindows();
 await bc(p,'manageLayouts'); await closeAuxWindows();
 await bc(p,'removeLayout',['__verify_renamed']);
 await bc(p,'closePanel');
}

// geo_search
{
 const p='geo_search';
 await bc(p,'pluginInfo'); await bc(p,'status'); await bc(p,'openDialog');
 await bc(p,'listTabs'); await bc(p,'listThemes'); await bc(p,'getSettings');
 const cfg={Title:'__verify_search',group:'各種レイヤ',Layer:{LayerType:'Name',Name:'layer1'},SearchField:{Field:'市区町村名'},ViewFields:['name','市区町村名','population']};
 await bc(p,'addTab',[cfg,'project',true]);
 await bc(p,'selectTab',['__verify_search']);
 await bc(p,'tabSetting',['__verify_search']);
 await bc(p,'setTabSetting',['__verify_search',{SearchField:{Field:'市区町村名'}},true]);
 await bc(p,'suggest',['__verify_search','市区町村名',10]);
 await bc(p,'search',['渋谷区','__verify_search',true,true,20],120000);
 await bc(p,'results',[20]);
 const res=await bc(p,'results',[20]);
 const fid=(res?.layers?.[0]?.features?.[0]?.id)||1;
 await bc(p,'zoom',[[fid],0]);
 await bc(p,'resultPage',[1]); await bc(p,'resultDisplayMode',['form']); await bc(p,'resultDisplayMode',['table']);
 await bc(p,'searchAddress',['35.6812,139.7671','gsi',true,false],120000);
 await bc(p,'searchOptions',[{pan_mode:6}]); await bc(p,'tabOptions',['__verify_search',{match:'fuzzy'}]);
 await bc(p,'themeAdditive',[true]); await bc(p,'themeAdditive',[false]);
 await bc(p,'applyTheme',['検索前',false]);
 const tp=esc(OUTDIR)+'/search/theme.usertheme.json';
 await bc(p,'saveUserTheme',[tp]); await bc(p,'loadUserTheme',[tp]);
 await bc(p,'reloadDialog',[true]);
 await bc(p,'removeTab',['__verify_search',true]);
 await bc(p,'openSettings'); await closeAuxWindows();
 await bc(p,'closeDialog');
 await bc(p,'openDialog'); await bc(p,'addTabFromCurrentLayer',['__verify_current',true]); await bc(p,'removeTab',['__verify_current',true]); await bc(p,'closeDialog');
 skip(p,'setSettings','検索設定ファイル差替えはユーザ設定へ影響するため今回は非実行');
}

// geo_userfunc
{
 const p='geo_userfunc';
 await bc(p,'pluginInfo'); await bc(p,'status'); await bc(p,'listFunctions'); await bc(p,'expansions'); await bc(p,'listMacros'); await bc(p,'listSources');
 await bc(p,'evalExpression',["zen2han('ＡＢＣ１２３')"]);
 await bc(p,'evalExpression',['1+1',artifacts.layer1,1]);
 const src="from qgis.core import *\n\ndef main(context):\n    return {'verify': True, 'args': context.get('args')}\n";
 await bc(p,'saveFunction',['verify_macro.py',src]);
 await bc(p,'reload');
 await bc(p,'readFunction',['verify_macro.py']);
 await bc(p,'dependencies',['verify_macro.py']);
 await bc(p,'testFunction',['zen2han',[{args:['ＡＢＣ'],expect:'abc'}]]);
 await bc(p,'run',['verify_macro',null,null,{x:1},false]);
 await bc(p,'history',['verify_macro',20]);
 await bc(p,'setEnabled',['verify_macro.py',false]); await bc(p,'setEnabled',['verify_macro.py',true]);
 await bc(p,'addSource',['verify_macro.py','https://example.com/verify_macro.py']);
 await bc(p,'removeSource',['verify_macro.py']);
 await bc(p,'deleteFunction',['verify_macro.py']);
 await bc(p,'openManager'); await closeAuxWindows();
 await bc(p,'openLibraryDir');
 skip(p,'fetchFromUrl','外部URL取得でライブラリを変更するため、今回はsaveFunction相当で代替');
 skip(p,'updateFromUpstream','登録済みupstreamを上書き取得するためユーザー環境では非実行');
}

// geo_webview
{
 const p='geo_webview';
 const st=await page.bridgeCall('getSettings',[],{pluginId:p,timeoutMs:30000}).catch(()=>null);
 await bc(p,'pluginInfo'); await bc(p,'status'); await bc(p,'openPanel');
 await bc(p,'serverStatus',[false]); await bc(p,'endpoints'); await bc(p,'checkAccess'); await bc(p,'getSettings'); await bc(p,'receivedHistory'); await bc(p,'cmsStatus');
 await bc(p,'cmsSettings',[{workspace:'verify_ws',project:'verify_pj',model:'verify_model'}]);
 skip(p,'cmsSchema','Re:Earth CMS token 未設定のため実API検証不可');
 skip(p,'cmsRegisterLayer','Re:Earth CMS token 未設定のため実API検証不可');
 skip(p,'cmsUploadKasc','Re:Earth CMS token 未設定のため実API検証不可');
 await bc(p,'listThemes'); await bc(p,'listBookmarks'); await bc(p,'liveControls');
 await bc(p,'liveSetControls',[{follow:true,selection:true,qgis_follow:true}]);
 await bc(p,'liveSyncStatus'); await bc(p,'liveSyncStart'); await bc(p,'liveSyncFlush'); await bc(p,'liveSyncStatus');
 await bc(p,'liveAddToCanvas',['layer1']);
 await bc(p,'liveWriteback',[{layers:[{title:'道路',visible:true}],theme:null}]);
 await bc(p,'liveAddFeatures',['__verify_live_add',{type:'FeatureCollection',features:[{type:'Feature',properties:{a:1},geometry:{type:'Point',coordinates:[139.7,35.68]}}]},true]);
 await bc(p,'externalControl',[]);
 await bc(p,'generatePermalink',[null]); await bc(p,'copyPermalink');
 const before=await py(`from qgis.utils import iface\nc=iface.mapCanvas()\nresult={'x':c.center().x(),'y':c.center().y(),'scale':c.scale()}`);
 await bc(p,'navigateTo',[{lat:35.681,lon:139.767,scale:5000}]);
 await bc(p,'navigate',['http://localhost:8089/qgis-map?x=139.767&y=35.681&scale=5000&crs=EPSG:4326']);
 if(before) await py(`from qgis.utils import iface\nfrom qgis.core import QgsPointXY\nc=iface.mapCanvas()\nc.setCenter(QgsPointXY(${before.x},${before.y}))\nc.zoomScale(${before.scale})\nc.refresh()\nresult='restored'`);
 await bc(p,'saveTheme',['verify_theme',true]); await bc(p,'applyTheme',['verify_theme']); await bc(p,'deleteTheme',['verify_theme']);
 const out=esc(OUTDIR)+'/kasc_export';
 await bc(p,'kasugaiExport',[out,false,true,true,true,true,true,false,null,false,null,false,false,null,null,null,true,null,null,null,null],240000);
 const kasc=out+'/kasugai_canvas.kasc';
 await bc(p,'kascInspect',[kasc]);
 await bc(p,'kascImport',[kasc,false,false,false,'__verify_import__',false],180000);
 await bc(p,'xyzExport',[['道路'],10,11,esc(OUTDIR)+'/xyz',false,null],180000);
 await bc(p,'openExportFolder'); await bc(p,'openPresent'); await bc(p,'openKasugaiAdmin'); await bc(p,'openExternal',['maplibre']);
 await bc(p,'liveView',['status','cesium']);
 skip(p,'liveView(open)','既定ブラウザに新規タブを開く操作。HTTP /live/kasc は別途実確認済みのため今回は status 検証');
 await bc(p,'macAuth',[]);
 await bc(p,'setPort',[8089]);
 await bc(p,'startServer',[8089]);
 skip(p,'addFirewallRule','Windowsファイアウォール変更は管理者権限・システム変更のため非実行');
 await bc(p,'stopServer'); await bc(p,'startServer',[8089]); await bc(p,'serverStatus',[false]);
 if(st) await bc(p,'setSettings',[{kasugai_output_path:st.kasugai_output_path??'',kasugai_install_path:st.kasugai_install_path??'',kasugai_port:st.kasugai_port??8510,kasugai_hosted_channel:st.kasugai_hosted_channel??'stable',kasugai_engine:st.kasugai_engine??'cesium',mac_auth_enabled:st.mac_auth_enabled??'false',mac_auth_allowed:st.mac_auth_allowed??'',port:st.preferred_port??8089}]);
 await bc(p,'liveSyncStop');
 await bc(p,'closePanel');
}

// HTTP endpoint assertions for geo_webview after restart
{
 const base='http://localhost:8089';
 for(const [name,url] of [['http.liveState',base+'/live/state'],['http.liveLayers',base+'/live/layers'],['http.received',base+'/received'],['http.liveKasc',base+'/live/kasc']]){
   try{
     const r=await fetch(url,{signal:AbortSignal.timeout(10000)});
     const text=await r.text();
     add('geo_webview',name,r.ok?'pass':'fail',{status:r.status,sample:text.slice(0,500)});
   }catch(e){add('geo_webview',name,'fail',{error:String(e)})}
 }
}

// cleanup disposable layers/layouts, then reopen the pre-verification project when one existed
const ids=[artifacts.layer1,artifacts.road,artifacts.city,artifacts.fuden,artifacts.city2].filter(Boolean);
await py(`from qgis.core import QgsProject\np=QgsProject.instance()\nfor lid in ${JSON.stringify(ids)}:\n    if p.mapLayer(lid): p.removeMapLayer(lid)\nmgr=p.layoutManager()\nfor ly in list(mgr.layouts()):\n    if ly.name().startswith('__verify') or ly.name().startswith('A4縦'):\n        mgr.removeLayout(ly)\nresult='cleanup'`,30000).catch(()=>{});
await closeAuxWindows();
if(prior?.file){
  await py(`from qgis.core import QgsProject\nQgsProject.instance().read(r'''${prior.file}''')\nresult='reopened'`,60000).catch(()=>{});
}
const summary={generated:new Date().toISOString(),liveDir,outdir:OUTDIR,counts:{pass:results.filter(r=>r.status==='pass').length,fail:results.filter(r=>r.status==='fail').length,skip:results.filter(r=>r.status==='skip').length},results,artifacts};
writeFileSync(join(OUTDIR,'results.json'),JSON.stringify(summary,null,2));
writeFileSync('verify/results/full-runtime-latest.json',JSON.stringify(summary,null,2));
console.log(`SUMMARY pass=${summary.counts.pass} fail=${summary.counts.fail} skip=${summary.counts.skip} total=${results.length}`);
process.exit(summary.counts.fail?1:0);
