from pathlib import Path
import concurrent.futures,fnmatch,os,subprocess,sys,time,winreg
from urllib.parse import urlsplit

root=Path(os.environ['LOCALAPPDATA'])/'DevProxySync'
key='http.https://github.com.proxy'
targets=[
 ('discord.com/api/v10/gateway',(200,)),
 ('github.com/',(200,)),
 ('chatgpt.com/',(200,)),
 ('api.openai.com/v1/models',(401,200)),
 ('accounts.google.com/',(200,301,302)),
 ('antigravity.google/',(200,)),
 ('daily-cloudcode-pa.googleapis.com/',(200,401,403,404)),
]
if sys.stdout and not sys.stdout.isatty():sys.stdout.reconfigure(encoding='utf-8')
def require(ok,msg):
    if not ok:raise RuntimeError(msg)
def system():
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER,r'Software\Microsoft\Windows\CurrentVersion\Internet Settings') as k:
        def read(n,default=None):
            try:return winreg.QueryValueEx(k,n)[0]
            except FileNotFoundError:return default
        require(read('ProxyEnable')==1 and not read('AutoConfigURL'),'需要已启用的 Windows 手动代理。')
        value=read('ProxyServer','').strip()
        rules=read('ProxyOverride','').lower().split(';')
    if '=' in value:
        value=dict(x.split('=',1) for x in value.split(';') if '=' in x).get('https','')
    u=urlsplit(value if '://' in value else 'http://'+value)
    require(u.scheme=='http' and u.hostname in ('localhost','127.0.0.1','::1') and u.port and u.username is None and not u.query and not u.fragment and u.path in ('','/'),'需要无凭据的本机 HTTP 代理。')
    for path,_ in targets:
        h=path.split('/')[0]
        require(not any(fnmatch.fnmatchcase(h,x.strip()) for x in rules if x),h+' 已列入系统直连例外，请检查。')
    require(u.netloc.lower() in (f'localhost:{u.port}',f'127.0.0.1:{u.port}',f'[::1]:{u.port}'),'无效的本机地址。')
    return 'http://'+u.netloc.lower()
def git(scope,*args):
    repo,level=scope
    p=subprocess.run(['git.exe','-C',str(repo),'config',level,*args],capture_output=True)
    require(p.returncode==0 or (p.returncode==1 and args[0]=='--get-all'),'Git 配置操作失败。')
    return p.stdout.decode().splitlines()
def scopes():
    result=[(Path.home(),'--global')]
    for line in ((root/'repositories.txt').read_text('utf-8-sig') if (root/'repositories.txt').exists() else '').splitlines():
        if not line.strip():continue
        path=Path(line.strip())
        if (path/'.git/config').is_file() and (path,'--local') not in result:result.append((path,'--local'))
    return result
def probe(entry):
    path,expected=entry
    last='无响应'
    for attempt in range(3):
        if attempt:time.sleep(1)
        cmd=[str(Path(os.environ['SystemRoot'])/'System32/curl.exe'),'-q','--proxy',uri,'--noproxy','localhost,127.0.0.1,::1','--silent','--connect-timeout','6','--max-time','12','--output','NUL','--write-out','%{http_connect}|%{http_code}|%{ssl_verify_result}']
        if path in ('github.com/','chatgpt.com/','api.openai.com/v1/models','accounts.google.com/'):cmd.append('--head')
        p=subprocess.run(cmd+['https://'+path],capture_output=True)
        last=(p.stdout.decode(errors='replace') if p.returncode==0 else 'exit '+str(p.returncode))
        if p.returncode==0 and p.stdout in [f'200|{n}|0'.encode() for n in expected]:return path+'  '+p.stdout.decode()
    raise RuntimeError(path+' 代理探测未通过（'+last+'），未直连重试。')

discord=Path(os.environ['LOCALAPPDATA'])/'Discord'
agy=Path(os.environ['LOCALAPPDATA'])/'Programs/antigravity'
codex=Path(os.environ.get('CODEX_HOME') or Path.home()/'.codex')
envfiles={'Discord':discord/'.env','Antigravity':root/'Antigravity.env','Codex':codex/'.env'}
script=Path(__file__).resolve()
pythonw=Path(sys.executable).with_name('pythonw.exe')
def content(addr):
    return f'HTTP_PROXY={addr}\nHTTPS_PROXY={addr}\nNO_PROXY=localhost,127.0.0.1,::1\n'
def readenv(envfile):
    import re
    raw=envfile.read_text('utf-8-sig') if envfile.exists() else ''
    if raw:
        addr=raw.splitlines()[0].partition('=')[2]
        require(re.fullmatch(r'http://(?:localhost|127\.0\.0\.1|\[::1\]):[0-9]{1,5}',addr) and raw==content(addr),str(envfile)+' 包含其他配置，已保留。')
    return raw
def launch():
    ant='--antigravity' in sys.argv
    raw=readenv(envfiles['Antigravity' if ant else 'Discord'])
    require(raw,'请先执行开发环境统一代理配置。')
    settings=dict(x.split('=',1) for x in raw.splitlines())
    env=os.environ.copy()
    env.update(settings)
    if ant:
        subprocess.Popen([str(agy/'Antigravity.exe'),'--proxy-server='+settings['HTTPS_PROXY']],cwd=agy,env=env)
        return
    subprocess.Popen([str(discord/'Discord.exe'),'--processStart','Discord.exe','--processStartArgs','--proxy-server='+settings['HTTPS_PROXY']],cwd=discord,env=env)
    # Discord recreates its default Start menu shortcut on startup.
    for wait in (2, 5, 10):
        time.sleep(wait)
        update_links(list(shortcuts(True)))
def update_links(links):
    for link,app,args in links:
        link.IconLocation=str(discord/'app.ico' if app=='Discord' else agy/'Antigravity.exe')+',0'
        link.TargetPath=str(pythonw)
        link.Arguments=args
        link.WorkingDirectory=str(discord if app=='Discord' else agy)
        link.Save()
def installed_apps():
    return {
        'Discord': (discord/'Discord.exe').is_file(),
        'Antigravity': (agy/'Antigravity.exe').is_file(),
        'Codex': codex.is_dir(),
    }

def active_targets(installed):
    selected=[]
    for entry in targets:
        host=entry[0].split('/')[0]
        if host=='discord.com' and not installed['Discord']:continue
        if host in ('accounts.google.com','antigravity.google','daily-cloudcode-pa.googleapis.com') and not installed['Antigravity']:continue
        if host=='api.openai.com' and not installed['Codex']:continue
        selected.append(entry)
    return selected

def shortcuts(discord_only=False):
    installed=installed_apps()
    if not any(installed[app] for app in ('Discord','Antigravity')):return
    import win32com.client
    shell=win32com.client.Dispatch('WScript.Shell')
    programs=Path(shell.SpecialFolders('Programs'))
    desk=Path(shell.SpecialFolders('Desktop'))
    for app,folder in [('Discord',discord),('Antigravity',agy)]:
        if not installed[app]:continue
        if discord_only and app!='Discord':continue
        args=f'-I "{script}" --{app.lower()}'
        count=0
        for base in [desk,programs]+([programs/'Discord Inc'] if app=='Discord' else []):
            path=base/(app+'.lnk')
            if not path.exists():continue
            link=shell.CreateShortcut(str(path))
            target=Path(link.TargetPath)
            count+=1
            if target==pythonw and link.Arguments==args:continue
            original=target==folder/(app+'.exe') and (not link.Arguments or (app=='Discord' and link.Arguments=='--processStart Discord.exe'))
            managed={f'-I "{root/name}" --{app.lower()}' for name in ('sync_v3_1.py','sync_v4.py')}
            prior=target.name.lower()=='pythonw.exe' and target.is_file() and link.Arguments in managed
            require(original or prior,str(path)+' 为自定义入口，已保留。')
            yield link,app,args
        require(count>0,app+' 未找到启动入口。')
def main():
    global uri, targets
    print('开发环境统一代理配置 v6.0\nDiscord、Codex 后端、Antigravity 桌面版使用专用环境。GitHub 使用 HTTPS 专属配置。\nChatGPT 界面和 Antigravity 扩展沿用系统代理。')
    installed=installed_apps()
    for app,present in installed.items():
        print(app+('：已检测到，将检查代理配置。' if present else '：未检测到，跳过。'))
    print('ChatGPT 界面：沿用系统代理，不写入专用环境文件。')
    targets=active_targets(installed)
    active_envfiles={app:path for app,path in envfiles.items() if installed[app]}
    if installed['Discord'] or installed['Antigravity']:
        require(pythonw.is_file(),'已安装客户端的快捷方式需要同目录 pythonw.exe。')
        try:import win32com.client
        except ImportError:raise RuntimeError('已安装 Discord 或 Antigravity，处理快捷方式需要当前 Python 安装 pywin32。')
    uri=system()
    import socket
    addr=urlsplit(uri)
    with socket.create_connection((addr.hostname,addr.port),timeout=3):pass
    for token in os.environ.get('NO_PROXY','').lower().split(','):
        require(token.strip().lstrip('*.') not in ('github.com','com') and token.strip()!='*','GitHub 命中绕过列表。')
    print('检测代理隧道 | HTTP | TLS，不验证账户登录状态')
    failures=[]
    with concurrent.futures.ThreadPoolExecutor(6) as pool:
        futures=[pool.submit(probe,entry) for entry in targets]
        for future in futures:
            try:print(future.result())
            except RuntimeError as error:
                failures.append(error)
                print(str(error))
    require(not failures,'部分服务代理探测未通过，未写入任何配置。')
    plan={}
    for scope in scopes():
        old=git(scope,'--get-all',key)
        require(len(old)<=1 and all(urlsplit(v).hostname in ('127.0.0.1','localhost','::1') and urlsplit(v).username is None for v in old),'GitHub 存在自定义配置，已保留。')
        if old!=[uri]:plan[scope]=old
    changes={p:raw for p in active_envfiles.values() if (raw:=readenv(p))!=content(uri)}
    links=list(shortcuts())
    print('待更新环境文件',len(changes),'快捷方式',len(links),'Git 配置',len(plan))
    if not (changes or links or plan):
        print('配置一致，无需写入。')
        return
    if '--preview' in sys.argv:return
    if '--apply' not in sys.argv and input('是否继续？（Y/N）').strip() not in ('y','Y'):return
    require(system()==uri,'代理发生变化，请重试。')
    root.mkdir(parents=True,exist_ok=True)
    done=[]
    files={}
    saved=[]
    try:
        for scope,old in plan.items():
            require(git(scope,'--get-all',key)==old,'Git 设置已变化。')
            git(scope,'--replace-all',key,uri)
            done.append(scope)
            require(git(scope,'--get-all',key)==[uri],'Git 校验失败。')
        for p,raw in changes.items():
            require(readenv(p)==raw,'环境文件已变化。')
            files[p]=p.read_bytes() if p.exists() else None
            p.write_bytes(content(uri).encode())
            require(readenv(p)==content(uri),'环境文件校验失败。')
        for link,app,args in links:
            saved.append((link,link.TargetPath,link.Arguments,link.IconLocation,link.WorkingDirectory))
            update_links([(link,app,args)])
        require(not list(shortcuts()),'启动入口校验失败。')
        require(system()==uri,'系统代理发生变化。')
    except Exception:
        for l,t,a,i,w in reversed(saved):
            l.TargetPath=t
            l.Arguments=a
            l.IconLocation=i
            l.WorkingDirectory=w
            l.Save()
        for p,data in files.items():
            if p.read_bytes()==content(uri).encode():
                if data is None:p.unlink()
                else:p.write_bytes(data)
        for scope in reversed(done):
            if git(scope,'--get-all',key)==[uri]:
                if plan[scope]:git(scope,'--replace-all',key,plan[scope][0])
                else:git(scope,'--unset-all',key)
        raise
    print('配置完成。请完全退出并重新打开已运行的相关客户端及 VS Code。')
if __name__=='__main__':
    if '--discord' in sys.argv or '--antigravity' in sys.argv:
        try:launch()
        except Exception:
            import ctypes
            ctypes.windll.user32.MessageBoxW(None,'请重新执行开发环境统一代理配置。','开发环境统一代理配置',16)
        sys.exit()
    start=time.monotonic()
    rc=0
    try:main()
    except Exception as e:
        print('已停止。',str(e) if isinstance(e,RuntimeError) else type(e).__name__)
        rc=1
    print('耗时 %.1f 秒'%(time.monotonic()-start))
    if '--pause' in sys.argv:input('按回车关闭窗口。')
    sys.exit(rc)
