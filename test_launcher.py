"""Local non-Windows smoke tests; uses only disposable mock install files."""
import launcher as l
from pathlib import Path
import tempfile, json, threading, http.client
with tempfile.TemporaryDirectory() as td:
    d=Path(td);l.HOME=d/'vice';l.HOME.mkdir();l.DB={'prefs':{},'versions':{},'history':[]}
    a=d/'releaseA';b=d/'releaseB'
    for root in (a,b):
        root.mkdir();(root/'vodka.exe').write_bytes(b'mock');(root/'vodka-launcher.exe').write_bytes(b'mock');(root/'shader-replace').mkdir()
    game=d/'game';game.mkdir();(game/l.GAME).touch()
    data=d/'data';(data/'7952987A').mkdir(parents=True);ini=data/'7952987A/settings.ini';ini.write_text('[picture]\nframe_rate = 30\nuntouched = 123\n')
    cache=d/'cache';cache.mkdir()
    conf=a/'launcher-config.json';l.write_json(conf,{'paths':{},'launch':{'unrelated':123},'unrelated':'keep'})
    p={'gamePath':str(a/'vodka.exe'),'officialPath':str(a/'vodka-launcher.exe'),'configPath':str(conf),'gameDir':str(game),'dataPath':str(data),'shaderPath':str(cache),'gameVersion':'v0.7.1','profile':'Series X','cap':'60','backup':True}
    l.DB['prefs']=p.copy()
    l.apply(p,['profile','cap'])
    assert l.read_json(conf)['launch']=={'unrelated':123,'console':'series-x'}
    assert 'frame_rate = 60' in ini.read_text() and 'untouched = 123' in ini.read_text()
    imp=l.import_config(p);assert imp['cap']=='60' and imp['profile']=='Series X'
    assert list((l.HOME/'config-backups').glob('*/*'))
    snap=l.snapshot(p);assert (Path(snap)/'7952987A/settings.ini').is_file()
    l.register(p,'v0.7.1',str(a));l.register(p,'v0.7.6',str(b))
    p.update(l.activate(p,'v0.7.6'));assert p['gamePath']==str(b/'vodka.exe') and p['previousVersion']=='v0.7.1'
    p.update(l.activate(p,'v0.7.1'));assert p['gamePath']==str(a/'vodka.exe') and (b/'vodka.exe').read_bytes()==b'mock'
    assert len(l.DB['history'])==2
    restored=l.api('restore',p,{'name':Path(snap).name})['prefs']['dataPath'];assert Path(restored).is_dir() and ini.exists()
    overlay=d/'overlay';overlay.mkdir();(overlay/'ViceTelemetry-Classic.exe').touch()
    overlay_cfg=overlay/'studio-settings.txt';overlay_cfg.write_text('18 18 1 100 0 0 1 2 3\n0 33\n0 34\n2 33\n0 45\n0 119\n')
    p.update(overlayPath=str(overlay/'ViceTelemetry-Classic.exe'),opacity=80,compact=True,keyShow='PageUp',keyPage='PageDown',keyExit='Ctrl+PageUp',keyCursor='Insert',keyCompact='Ctrl+F8')
    l.overlay_settings(p);assert overlay_cfg.read_text().split()[:5]==['18','18','1','80','1']
    server=l.ThreadingHTTPServer(('127.0.0.1',0),l.Handler);port=server.server_port
    threading.Thread(target=server.serve_forever,daemon=True).start()
    def post(headers):
        c=http.client.HTTPConnection('127.0.0.1',port);c.request('POST','/'+l.TOKEN+'/api',json.dumps({'action':'status','prefs':p}),headers);res=c.getresponse();body=res.read();c.close();return res.status,body
    assert post({'Origin':'http://evil.test','X-Vice-Token':l.TOKEN})[0]==403
    assert post({'Origin':f'http://127.0.0.1:{port}','X-Vice-Token':'bad'})[0]==403
    status,body=post({'Origin':f'http://127.0.0.1:{port}','X-Vice-Token':l.TOKEN});assert status==200 and json.loads(body)['checks']
    c=http.client.HTTPConnection('127.0.0.1',port);c.request('GET','/'+l.TOKEN+'/');res=c.getresponse();assert res.status==200 and b'boot();' in res.read();c.close()
    server.shutdown();server.server_close()
    print('PASS: configuration preservation, backups, import, version switching and rollback, non-destructive restore, overlay settings, HTTP serving, and origin/token checks.')
