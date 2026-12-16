"""Vice Launcher: a local-only companion for an existing VODKA installation."""
from __future__ import annotations
import os, sys, json, secrets, threading, subprocess, shutil, tempfile, time, re, stat
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit
import updater

ASSETS=Path(getattr(sys,'_MEIPASS',Path(__file__).parent))
APP_VERSION=(ASSETS/'VERSION').read_text(encoding='utf-8').strip()
HOME=Path(os.environ.get('LOCALAPPDATA',str(Path.home()))) / 'ViceLauncher'
TOKEN=secrets.token_urlsafe(32)
LOCK=threading.RLock()
TAG=re.compile(r'^v\d+\.\d+\.\d+(?:[-+][A-Za-z0-9.-]+)?$')
GAME='game_scarlett_master.exe'
# Only source-verified launcher config fields and settings.ini keys are mapped.
LAUNCH={'profile':('console',{'Series S':'series-s','Series X':'series-x'}),
'resolution':('resolution',lambda v:v.replace(' × ','x')),
'ultrawide':('ultrawide',None),'tearing':('allowTearing',None),'vsync':('vsync',None),
'skip':('skipIntro',None),'weather':('weatherFix',None),'minimize':('autoMinimize',None),
'mods':('disableNativeMods',lambda v:not v),'ps':('dsInput',lambda v:v.lower()),
'trigger':('dsTriggers',None),'strength':('dsTriggerStrength',lambda v:v.lower()),
'light':('dsLightbar',lambda v:v.lower()),'haptics':('dsHaptics',None)}
def lower(v):return str(v).lower()
def onoff(v):return 'on' if v else 'off'
INI={'window':('display_mode',lower),'hdr':('hdr',onoff),'cap':('frame_rate',lower),
'upscaler':('upscaler',lambda v:'off' if v=='TAAU' else lower(v)),
'quality':('upscaler_mode',lower),'fg':('frame_generation',lambda v:lower(v).replace('×','x')),
'generator':('frame_generator',lower),'rr':('ray_reconstruction',onoff),'sharp':('upscaler_sharpening',lambda v:'off' if v==0 else str(v)),
'reflex':('reflex',lower),'texture':('texture_detail',{'Full':'full','−1 Level':'1 level down','−2 Levels':'2 levels down'}),
'firstperson':('first_person',onoff),'fov':('first_person_fov',lambda v:str(max(70,min(120,int(v))))),
'motion':('motion_blur',lower),'dof':('depth_of_field',lower),'vignette':('vignette',lower),
'aimVignette':('aim_vignette',lower),'edges':('dark_edges',lower),'heat':('heat_haze',lower),
'distance':('draw_scale',str),'crowd':('crowd_density',str),'traffic':('traffic_density',str),
'gamma':('gamma',lambda v:str(max(0,min(30,round((float(v)-1.6)/.0533)))))}
def convert(fn,v):return fn[v] if isinstance(fn,dict) else fn(v) if fn else v
def read_json(p):return json.loads(p.read_text(encoding='utf-8-sig'))
def atomic(p,data):
    p.parent.mkdir(parents=True,exist_ok=True)
    fd,n=tempfile.mkstemp(dir=p.parent,prefix='.vice-')
    try:
        with os.fdopen(fd,'wb') as f:f.write(data);f.flush();os.fsync(f.fileno())
        os.replace(n,p)
    finally:
        if os.path.exists(n):os.unlink(n)
def write_json(p,d):atomic(p,(json.dumps(d,indent=2,ensure_ascii=False)+'\n').encode())
def load():
    try:return read_json(HOME/'state.json')
    except FileNotFoundError:return {'prefs':{},'versions':{},'history':[]}
    except Exception as e:raise RuntimeError('Cannot read Vice settings: '+str(e))
def store():write_json(HOME/'state.json',DB)
def stamp():return time.strftime('%Y%m%d-%H%M%S')+'-'+secrets.token_hex(3)
def log(s):
    HOME.mkdir(parents=True,exist_ok=True)
    with (HOME/'vice.log').open('a',encoding='utf-8') as f:f.write(time.strftime('%H:%M:%S')+' '+str(s)+'\n')
def require(ok,msg):
    if not ok:raise ValueError(msg)
def absolute(s):
    p=Path(s)
    require(bool(s) and p.is_absolute(),'Enter a full Windows path.')
    return p
def folder(s):
    p=absolute(s);require(p.is_dir(),'Folder not found: '+str(p));return p
def exe(s,name=None):
    p=absolute(s);require(p.is_file() and p.suffix.lower()=='.exe','Executable not found: '+str(p))
    if name:require(p.name.lower()==name,'Select '+name)
    return p
def active_root(p):
    core=exe(p.get('gamePath',''),'vodka.exe')
    return core.parent
def official(p):
    return exe(p.get('officialPath',''),'vodka-launcher.exe')
def config_path(p):
    root=official(p).parent
    explicit=p.get('configPath','')
    if explicit:
        path=absolute(explicit);require(path.name=='launcher-config.json','Select launcher-config.json');return path
    if (root/'launcher-config.json').is_file() or (root/'vodka-portable.txt').exists():return root/'launcher-config.json'
    return Path(os.environ.get('APPDATA',str(Path.home())))/'app.skuza.vodka'/'launcher-config.json'
def safe_data(p):
    original=folder(p.get('dataPath',''));require(not is_link(original),'Choose a real data directory, not a link or junction.');d=original.resolve()
    require(d.parent!=d,'Choose the actual saves directory, not a drive root.')
    require(not d.is_symlink(),'Choose a real data directory.')
    require(not HOME.resolve().is_relative_to(d) and not d.is_relative_to(HOME.resolve()/'backups'),'Data folder overlaps Vice backups.')
    return d
def ensure_idle():
    if os.name=='nt':
        r=subprocess.run(['tasklist','/FO','CSV','/NH'],capture_output=True,text=True,errors='replace',creationflags=0x08000000,timeout=15)
        require(r.returncode==0,'Could not check for running game processes.')
        require(not any(('"'+name+'"') in r.stdout.lower() for name in ('vodka.exe','vodka-launcher.exe','game_scarlett_master.exe')),'Close game and official launcher, then try again.')
def is_link(p):
    st=p.lstat();return p.is_symlink() or bool(getattr(st,'st_file_attributes',0)&getattr(stat,'FILE_ATTRIBUTE_REPARSE_POINT',1024))
def snapshot(p):
    d=safe_data(p);dest=HOME/'backups'/stamp()
    def ignore(path,names):
        return [n for n in names if is_link(Path(path)/n)]
    try:shutil.copytree(d,dest,ignore=ignore)
    except Exception:
        if dest.exists():shutil.rmtree(dest)
        raise
    log('Save snapshot: '+str(dest));return str(dest)
def backup_file(p):
    if p.is_file():
        dest=HOME/'config-backups'/stamp()/p.name;dest.parent.mkdir(parents=True);shutil.copy2(p,dest)
def ini_patch(text,changes):
    # Maintain unrelated keys and sections; replace last active occurrence of changed keys.
    lines=text.splitlines(); last={}
    for i,line in enumerate(lines):
        m=re.match(r'^\s*([^;#\[=]+?)\s*=',line)
        if m and m.group(1) in changes:last[m.group(1)]=i
    out=[]
    for i,line in enumerate(lines):
        m=re.match(r'^\s*([^;#\[=]+?)\s*=',line)
        k=m.group(1) if m else None
        if k not in changes:out.append(line)
        elif i==last[k] and changes[k] not in ('auto','default'):
            suffix=re.search(r'([;#].*)$',line);out.append(k+' = '+str(changes[k])+(' '+suffix[1] if suffix else ''))
    add=[k+' = '+str(v) for k,v in changes.items() if k not in last and v not in ('auto','default')]
    if add:out+=['','[picture]']+add
    return '\r\n'.join(out)+'\r\n'
def apply(p,dirty):
    ensure_idle()
    root=active_root(p); off=official(p)
    require(off.parent==root,'Official launcher and vodka.exe must belong to the same release folder.')
    gd=folder(p.get('gameDir',''));require((gd/GAME).is_file(),'Game folder must contain '+GAME)
    d=safe_data(p);cache=folder(p.get('shaderPath',''));cp=config_path(p)
    require((root/'shader-replace').is_dir(),'Extract the complete release including shader-replace.')
    require(cp.is_file(),'Open the official launcher once and configure it first, or enter its existing launcher-config.json path.')
    cfg=read_json(cp);require(isinstance(cfg,dict),'Invalid official config.')
    # Preserve all unrelated configuration. Only user-edited settings are written.
    paths=cfg.setdefault('paths',{});paths.update(gameDir=str(gd),larpExe=str(root/'vodka.exe'),dataDir=str(d),cacheDir=str(cache),shaderReplace=str(root/'shader-replace'))
    if p.get('bindings'):paths['bindings']=str(absolute(p['bindings']))
    launch=cfg.setdefault('launch',{})
    for k in dirty:
        if k in LAUNCH:
            name,fn=LAUNCH[k];launch[name]=convert(fn,p[k])
    changes={}
    for k in dirty:
        if k in INI:
            name,fn=INI[k];changes[name]=convert(fn,p[k])
    ip=d/'7952987A'/'settings.ini'
    old=ip.read_text(encoding='utf-8-sig') if ip.is_file() else ''
    new=ini_patch(old,changes) if changes else None
    backup_file(cp);backup_file(ip)
    existed=ip.is_file();old_bytes=ip.read_bytes() if existed else b''
    if new is not None:atomic(ip,new.encode('utf-8'))
    try:write_json(cp,cfg)
    except Exception:
        if new is not None:
            if existed:atomic(ip,old_bytes)
            else:ip.unlink(missing_ok=True)
        raise
    log('Applied '+str(len(changes))+' picture preferences and verified paths to '+str(cp))
    DB['dirty']=[];store()
def import_config(p):
    cp=config_path(p);require(cp.is_file(),'Official launcher config was not found. Enter the config path in Paths.')
    cfg=read_json(cp);ps=cfg.get('paths',{});l=cfg.get('launch',{})
    out={'configPath':str(cp)}
    for key,k in [('gameDir','gameDir'),('larpExe','gamePath'),('dataDir','dataPath'),('cacheDir','shaderPath'),('bindings','bindings')]:
        if ps.get(key):out[k]=ps[key]
    for k,(name,fn) in LAUNCH.items():
        if name not in l:continue
        v=l[name]
        if isinstance(fn,dict):out[k]=next((a for a,b in fn.items() if b==v),v)
        elif k=='resolution':out[k]=v.replace('x',' × ')
        elif k=='mods':out[k]=not v
        elif k=='ps':out[k]={'auto':'Auto','native':'Native','sdl':'SDL'}.get(v,'Auto')
        elif k in ('strength','light'):out[k]=v.capitalize()
        else:out[k]=v
    ip=Path(out.get('dataPath',p.get('dataPath','')))/'7952987A'/'settings.ini'
    if ip.is_file():
        vals={}
        for line in ip.read_text(encoding='utf-8-sig').splitlines():
            m=re.match(r'^\s*([^;#\[=]+?)\s*=\s*([^;#]*)',line)
            if m:vals[m.group(1)]=m.group(2).strip().lower()
        reverse={'window':['Borderless','Windowed'],'hdr':[True,False],'cap':['Auto','20','30','40','60'],
            'upscaler':['Auto','TAAU','DLSS','FSR','XeSS'],'quality':['Performance','Balanced','Quality','Native'],
            'fg':['Off','2×','3×','4×'],'generator':['Auto','DLSS','FSR','XeSS'],'rr':[True,False],
            'sharp':[x/10 for x in range(11)],'reflex':['Auto','Off','On','Boost'],'texture':['Full','−1 Level','−2 Levels'],
            'firstperson':[True,False],'fov':list(range(70,121)),'motion':['Auto','Off','On'],'dof':['Auto','Off','On'],
            'vignette':['Auto','Off','On'],'aimVignette':['Auto','Off','On'],'edges':['Auto','Off','On'],'heat':['Auto','Off','On'],
            'distance':['50%','75%','100%','125%','150%'],'crowd':['50%','75%','100%','125%','150%'],'traffic':['50%','75%','100%','125%','150%']}
        for k,choices in reverse.items():
            name,fn=INI[k]
            if name in vals:
                for choice in choices:
                    if str(convert(fn,choice)).lower()==vals[name]:
                        out[k]=choice;break
        if 'gamma' in vals:
            try:out['gamma']=round(1.6+int(vals['gamma'])*.0533,1)
            except ValueError:pass
    return out
def spawn(path,args=(),env=None,record=None):
    opts={'cwd':str(path.parent),'env':env}
    if record:
        stream=open(record,'ab');opts.update(stdout=stream,stderr=subprocess.STDOUT)
    else:stream=None
    if os.name=='nt':opts['creationflags']=0x08000000 if record else 0
    try:return subprocess.Popen([str(path),*args],**opts)
    finally:
        if stream:stream.close()
def start_overlay(p):
    target=exe(p.get('overlayPath',''))
    if os.name=='nt':os.startfile(str(target))
    else:spawn(target)
def overlay_settings(p):
    target=exe(p.get('overlayPath',''),'vicetelemetry-classic.exe')
    if os.name=='nt':
        r=subprocess.run(['tasklist','/FO','CSV','/NH'],capture_output=True,text=True,errors='replace',creationflags=0x08000000,timeout=15)
        require(r.returncode==0 and '"vicetelemetry-classic.exe"' not in r.stdout.lower(),'Close Vice Telemetry before applying these settings.')
    path=target.parent/'studio-settings.txt'
    require(path.is_file(),'Start your existing Classic overlay once, change a setting and close it to create studio-settings.txt.')
    vals=path.read_text().split();require(len(vals)==19 and all(re.fullmatch(r'\d+',v) for v in vals),'Overlay settings format does not match Vice Classic.')
    vals=list(map(int,vals));vals[3]=max(35,min(100,int(p.get('opacity',100))));vals[4]=int(bool(p.get('compact')))
    hotkeys=[]
    for k in ['keyShow','keyPage','keyExit','keyCursor','keyCompact']:
        parts=p.get(k,'').split('+');mods=0
        for m in parts[:-1]:
            require(m in {'Ctrl','Shift','Alt'},'Unsupported modifier: '+m);mods|={'Ctrl':2,'Shift':4,'Alt':1}[m]
        key=parts[-1].upper();named={'PAGEUP':33,'PAGEDOWN':34,'INSERT':45,'HOME':36,'END':35,'DELETE':46,'SPACE':32,'TAB':9}
        if key in named:vk=named[key]
        elif re.fullmatch(r'F(?:[1-9]|1[0-9]|2[0-4])',key):vk=111+int(key[1:])
        elif len(key)==1 and key.isascii() and key.isalnum():vk=ord(key)
        else:raise ValueError('Unsupported hotkey: '+key)
        require(vk!=123,'F12 is reserved.');hotkeys.append((mods,vk))
    require(len(set(hotkeys))==5,'Overlay hotkeys must be unique.')
    text=' '.join(map(str,vals[:9]))+'\n'+'\n'.join(f'{m} {v}' for m,v in hotkeys)+'\n'
    backup_file(path);atomic(path,text.encode());return 'Classic overlay settings saved. Start or restart the overlay.'
def launch(p,dirty):
    apply(p,dirty)
    if p.get('backup'):snapshot(p)
    if p.get('overlay') and p.get('overlayPath'):
        try:start_overlay(p)
        except Exception as e:log('Overlay could not start: '+str(e))
    child=spawn(official(p),['--play']);log('Official launcher started --play PID '+str(child.pid))
    return 'Official launcher started. If this version opens its window instead of quick play, press Play there.'
def shader(p):
    global JOB
    ensure_idle();root=active_root(p);gd=folder(p.get('gameDir',''));require((gd/GAME).is_file(),'Game folder is not ready.')
    cache=folder(p.get('shaderPath',''));(cache/'shaders').mkdir(exist_ok=True);sr=root/'shader-replace';require(sr.is_dir(),'Full release missing shader-replace folder.')
    d=safe_data(p);env={k:v for k,v in os.environ.items() if not k.upper().startswith('LARP_')}
    env.update(LARP_GAME_DIR=str(gd),LARP_CACHE_DIR=str(cache),LARP_SHADER_REPLACE=str(sr),LARP_DATA_DIR=str(d),LARP_LOG='info',NO_COLOR='1')
    logpath=HOME/'shader.log';logpath.write_text('',encoding='utf-8')
    JOB=spawn(root/'vodka.exe',['prepare-shaders',str(gd),'--pipelines'],env,logpath)
    log('Shader preparation started');return 'Shader preparation started. Check System → Console for output.'
def register(p,tag,root):
    require(TAG.fullmatch(tag),'Invalid release tag.')
    d=folder(root).resolve();require((d/'vodka.exe').is_file() and (d/'vodka-launcher.exe').is_file() and (d/'shader-replace').is_dir(),'Select an extracted full VODKA release folder (both executables and shader-replace).')
    DB.setdefault('versions',{})[tag]=str(d);store();return str(d)
def activate(p,tag):
    ensure_idle();root=DB.get('versions',{}).get(tag);require(root,'Register a full release folder for this version first.')
    d=folder(root);exe(str(d/'vodka.exe'),'vodka.exe');exe(str(d/'vodka-launcher.exe'),'vodka-launcher.exe')
    old=p.get('gameVersion','');oldroot=p.get('gamePath','')
    if TAG.fullmatch(old or '') and oldroot and Path(oldroot).is_file() and (Path(oldroot).parent/'vodka-launcher.exe').is_file():
        DB.setdefault('versions',{}).setdefault(old,str(Path(oldroot).parent))
    if p.get('backup'):snapshot(p)
    # Keep config path if this version shares global configuration, otherwise use its portable file.
    cp=d/'launcher-config.json';out={'gamePath':str(d/'vodka.exe'),'officialPath':str(d/'vodka-launcher.exe'),'configPath':str(cp) if cp.is_file() else '', 'gameVersion':tag,'previousVersion':old if TAG.fullmatch(old or '') else '', 'targetVersion':tag}
    DB['history']=[{'from':old,'to':tag,'action':'Folder switch'}]+DB.get('history',[])[:19]
    DB['prefs'].update(out);store();log('Activated registered version '+tag);return out
def tail(path):
    try:
        with path.open('rb') as f:f.seek(0,2);f.seek(max(0,f.tell()-12000));return f.read().decode('utf-8','replace')
    except OSError:return ''
def status(p):
    root=Path(p.get('gamePath','')).parent
    checks=[['VODKA core',Path(p.get('gamePath','')).is_file()],['Official launcher',Path(p.get('officialPath','')).is_file()],['Game executable',(Path(p.get('gameDir',''))/GAME).is_file()],['Shader replacements',(root/'shader-replace').is_dir()],['Data directory',bool(p.get('dataPath')) and Path(p['dataPath']).is_dir()],['Shader cache',bool(p.get('shaderPath')) and Path(p['shaderPath']).is_dir()]]
    return {'checks':checks,'versions':DB.get('versions',{}),'history':DB.get('history',[]),'backups':sorted([x.name for x in (HOME/'backups').glob('*') if x.is_dir()],reverse=True),'shader':('Not started' if JOB is None else 'Running' if JOB.poll() is None else 'Exited with code '+str(JOB.returncode)),'logs':tail(HOME/'vice.log')+'\n'+tail(HOME/'shader.log')}
def open_folder(s):
    folder(s);require(os.name=='nt','Windows only');os.startfile(s)
def api(action,p,data):
    if action=='updateCheck':return MONITOR.snapshot(bool(data.get('manual')))
    if action=='updateInstall':
        info=updater.check(APP_VERSION)
        require(info.get('available') and data.get('version')==info.get('latest'),'Release changed; check for updates again.')
        ensure_idle();require(JOB is None or JOB.poll() is not None,'Shader preparation is running; wait until it finishes.')
        DB['prefs']=p;DB['dirty']=data.get('dirty',DB.get('dirty',[]));store()
        updater.install(info,HOME)
        threading.Timer(1.5,SERVER.shutdown).start()
        return {'message':'Verified update staged. Launcher will restart.'}
    if action=='save':
        DB['prefs']=p;DB['dirty']=data.get('dirty',DB.get('dirty',[]));store();return {}
    if action=='status':return status(p)
    if action=='load':return {'appVersion':APP_VERSION,'standalone':bool(getattr(sys,'frozen',False)),'prefs':DB['prefs'],'dirty':DB.get('dirty',[]),'status':status(DB['prefs'])}
    if action=='import':return {'prefs':import_config(p)}
    if action=='apply':apply(p,data.get('dirty',[]));return {'message':'Official configuration saved; original files backed up.'}
    if action=='play':return {'message':launch(p,data.get('dirty',[]))}
    if action=='official':spawn(official(p));return {'message':'Official launcher opened.'}
    if action=='shaders':
        require(JOB is None or JOB.poll() is not None,'Shader preparation already running.')
        if data.get('dirty'):apply(p,data.get('dirty',[]))
        return {'message':shader(p)}
    if action=='overlay':start_overlay(p);return {'message':'Overlay start requested. Approve the Windows elevation prompt if shown.'}
    if action=='overlaySettings':return {'message':overlay_settings(p)}
    if action=='backup':ensure_idle();return {'message':'Snapshot saved: '+snapshot(p)}
    if action=='openBackups':(HOME/'backups').mkdir(exist_ok=True);open_folder(str(HOME/'backups'));return {}
    if action=='restore':
        ensure_idle();tag=data.get('name','');require(re.fullmatch(r'\d{8}-\d{6}-[a-f0-9]{6}',tag),'Invalid snapshot.')
        src=folder(str(HOME/'backups'/tag));dest=HOME/'restored'/stamp();shutil.copytree(src,dest);return {'prefs':{'dataPath':str(dest)},'message':'Restored into a new folder; original saves unchanged.'}
    if action=='register':return {'message':'Release folder registered: '+register(p,data.get('tag',''),data.get('root',''))}
    if action=='switch':return {'prefs':activate(p,data.get('tag','')),'message':'Working release folder selected.'}
    if action=='openCache':open_folder(p.get('shaderPath',''));return {}
    if action=='openMods':root=active_root(p);(root/'mods').mkdir(exist_ok=True);open_folder(str(root/'mods'));return {}
    if action=='openLogs':open_folder(str(HOME));return {}
    if action=='shutdown':threading.Thread(target=SERVER.shutdown,daemon=True).start();return {}
    raise ValueError('Unknown launcher action.')
class Handler(BaseHTTPRequestHandler):
    def log_message(self,*a):pass
    def valid(self):return self.headers.get('Host')==f'127.0.0.1:{self.server.server_port}'
    def reply(self,code,body,typ='application/json'):
        self.send_response(code);self.send_header('Content-Type',typ);self.send_header('Content-Length',str(len(body)));self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff');self.send_header('X-Frame-Options','DENY');self.send_header('Referrer-Policy','no-referrer');self.end_headers();self.wfile.write(body)
    def do_GET(self):
        if not self.valid() or urlsplit(self.path).path!='/'+TOKEN+'/':self.reply(404,b'Not found','text/plain');return
        self.reply(200,(ASSETS/'ui.html').read_bytes(),'text/html; charset=utf-8')
    def do_POST(self):
        if not self.valid() or self.headers.get('Origin')!=f'http://127.0.0.1:{self.server.server_port}' or self.headers.get('X-Vice-Token')!=TOKEN or self.path!='/'+TOKEN+'/api':
            self.reply(403,b'{"error":"Forbidden"}');return
        try:
            n=int(self.headers.get('Content-Length','0'));require(0<n<=512000,'Invalid request size.')
            data=json.loads(self.rfile.read(n));p=data.get('prefs',{});require(isinstance(p,dict),'Invalid preferences.')
            with LOCK:res=api(data.get('action'),p,data)
            self.reply(200,json.dumps(res).encode())
        except Exception as e:
            log('Error: '+str(e));self.reply(400,json.dumps({'error':str(e)}).encode())
def run():
    global DB,JOB,SERVER,MONITOR
    import webview
    HOME.mkdir(parents=True,exist_ok=True);DB=load();JOB=None
    SERVER=ThreadingHTTPServer(('127.0.0.1',0),Handler)
    url=f'http://127.0.0.1:{SERVER.server_port}/{TOKEN}/'
    MONITOR=updater.UpdateMonitor(APP_VERSION)
    threading.Thread(target=MONITOR.run,daemon=True).start()
    window=webview.create_window('Vice Launcher',url,width=1350,height=850,min_size=(850,560))
    closed=threading.Event()
    window.events.closed += closed.set
    def serve():
        SERVER.serve_forever()
        if not closed.is_set():
            try:window.destroy()
            except Exception:pass
    thread=threading.Thread(target=serve,daemon=True);thread.start()
    try:
        log('Vice Launcher desktop window started')
        webview.start(gui='edgechromium',private_mode=False,storage_path=str(HOME/'webview-profile'))
    finally:
        closed.set();MONITOR.close();SERVER.shutdown();thread.join(timeout=2);SERVER.server_close()
DB={};JOB=None;SERVER=None;MONITOR=None
if __name__=='__main__':
    try:
        if '--self-test' in sys.argv:
            import webview
            from webview.platforms import winforms
            assert (ASSETS/'ui.html').is_file() and APP_VERSION
        else:run()
    except Exception as exc:
        HOME.mkdir(parents=True,exist_ok=True);log('Startup error: '+str(exc))
        if sys.platform=='win32' and '--self-test' not in sys.argv:
            import ctypes
            ctypes.windll.user32.MessageBoxW(None,'Vice Launcher could not start. Install Microsoft Edge WebView2 Runtime if missing. See launcher log.\n\n'+str(exc),'Vice Launcher',0x10)
        raise
