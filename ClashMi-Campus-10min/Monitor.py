# -*- coding: utf-8 -*-
"""Clash Mi campus monitor. Only selected local copies are eligible."""
import os,sys,time,copy,json,ipaddress,re,struct,tempfile,msvcrt
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import quote
import requests,yaml
D=Path(os.environ['APPDATA'])/'clashmi/clashmi'
M=D/'CampusMonitor'
M.mkdir(exist_ok=True)
INTERVAL=600
FULL_INTERVAL=3600
R=D/'service_core_runtime_profile.yaml'
STOP=M/'disabled'
LOG=M/'status.txt'
URL='http://127.0.0.1:9090/'
TEST=['https://www.gstatic.com/generate_204','https://www.google.com/generate_204']
DNS=['dns.alidns.com','doh.pub']
def write(p,b):
    with tempfile.NamedTemporaryFile(dir=p.parent,delete=False) as f:
        f.write(b)
    os.replace(f.name,p)
def log(s):
    line=time.strftime('%Y-%m-%d %H:%M:%S')+'  '+s
    prior=LOG.read_text(encoding='utf-8-sig').splitlines()[-99:] if LOG.exists() else []
    write(LOG,('\n'.join(prior+[line])+'\n').encode('utf-8-sig'))
    if sys.stdout:print(line,flush=True)
def selected():
    j=json.loads((D/'profiles.json').read_bytes())
    for row in j['profiles']:
        key=row['id'];label=row['remark']
        if key!=j['current_id'] or row['url'] or not re.fullmatch(r'\d+\.yaml',key):continue
        if (key,label)==('953680070.yaml','Xiaomi_DFDD.yaml'):return key,label
        if not re.fullmatch(r'[^/\\:]+-校园网-\d+\.yaml',label):continue
        if (D/'Campus'/label).is_file():return key,label
    return None
def domain(h):
    try:ipaddress.ip_address(h);return False
    except ValueError:return bool(re.fullmatch(r'[a-zA-Z0-9.-]{1,253}',h) and '.' in h)
def schedule(now,last):
    return now+INTERVAL, (now if last is None or now-last>=FULL_INTERVAL else last)
def session():
    s=requests.Session();s.trust_env=False;return s
def addresses(host,proxy):
    if not re.fullmatch('[A-Za-z0-9.-]{1,253}',host):return []
    labels=host.rstrip('.').encode().split(b'.')
    if not all(0<len(t)<=63 for t in labels):return []
    q=struct.pack('!6H',0,256,1,0,0,0)+b''.join(bytes([len(t)])+t for t in labels)+b'\0\0\1\0\1'
    result=[]
    for server in DNS:
        try:
            with session() as s:
                if proxy:s.proxies={'https':proxy}
                x=s.post('https://'+server+'/dns-query',data=q,headers={'Content-Type':'application/dns-message','Accept':'application/dns-message'},allow_redirects=False,timeout=4)
                if x.status_code!=200:continue
                b=x.content
            _,flags,qn,an,_,_=struct.unpack('!6H',b[:12])
            if qn!=1 or flags&15 or b[12:len(q)].lower()!=q[12:].lower():continue
            k=len(q)
            for _ in range(an):
                while 0<b[k]<64:k+=1+b[k]
                k+=2 if b[k]>=192 else 1
                t,cl,ttl,n=struct.unpack('!HHIH',b[k:k+10]);k+=10
                if t==cl==1 and n==4:
                    ip=ipaddress.ip_address(b[k:k+4])
                    if ip.is_global and str(ip) not in result:result.append(str(ip))
                k+=n
        except Exception:continue
    return result
def api(cfg,path,data=None):
    if cfg['external-controller']!='127.0.0.1:9090':raise ValueError()
    with session() as s:
        s.headers.update({'Authorization':'Bearer '+cfg['secret']})
        if data is None:
            x=s.get(URL+path,timeout=6,allow_redirects=False)
            x.raise_for_status();return x.json()
        x=s.put(URL+path,json=data,timeout=15,allow_redirects=False)
        if x.status_code!=204:raise RuntimeError()
def parallel(fn,seq):
    with ThreadPoolExecutor(5) as pool:return list(pool.map(fn,seq))
def delay(cfg,name,idx=0):
    try:
        v=api(cfg,'proxies/'+quote(name,safe='')+'/delay?timeout=4000&url='+quote(TEST[idx],safe=''))
        return isinstance(v.get('delay'),int) and v['delay']>0
    except Exception:return False
def apply(cfg,obj):
    api(cfg,'configs',{'payload':yaml.safe_dump(obj,allow_unicode=True,sort_keys=False) if isinstance(obj,dict) else obj.decode('utf-8-sig')})
    time.sleep(1)
def patch(raw,changes):
    obj=yaml.safe_load(raw)
    obj.setdefault('hosts',{}).update(changes)
    return yaml.safe_dump(obj,allow_unicode=True,sort_keys=False).encode()
def alternatives(key,label):
    a={}
    paths=[M/(key+'.bak')]
    if key=='953680070.yaml':
        paths.extend([M/'previous.bak',D/'Campus/953680070-pre-refresh.bak',D/'Xiaomi_DFDD.yaml',*(D/'Campus').glob('*583978771.yaml')])
    else:paths.append((D/'Campus'/label).with_suffix('.bak'))
    for f in paths:
        try:
            for h,v in yaml.safe_load(f.read_bytes())['hosts'].items():
                try:
                    if ipaddress.ip_address(v).is_global and v not in a.setdefault(h,[]):a[h].append(v)
                except ValueError:pass
        except Exception:continue
    return a
def run(full=False,trial=False):
    active=selected()
    if not active:return '待机，未选中校园网副本'
    key,label=active
    P=D/'profiles'/key
    mirror=None if key=='953680070.yaml' else D/'Campus'/label
    raw=R.read_bytes();src=P.read_bytes()
    cfg=yaml.safe_load(raw);profile=yaml.safe_load(src)
    nodes=profile['proxies']
    if cfg['proxies']!=nodes or cfg['mode']!='rule' or cfg['mixed-port']!=7890:return '运行配置不匹配，未修改'
    cfg.setdefault('hosts',{})
    profile.setdefault('hosts',{})
    if any(cfg['hosts'].get(n['server'])!=profile['hosts'].get(n['server']) for n in nodes):return '映射不匹配，重新选择配置后生效'
    state=api(cfg,'proxies')['proxies']
    current=cfg['proxy-groups'][0]['name']
    seen=set()
    while current not in seen and state.get(current,{}).get('now'):
        seen.add(current);current=state[current]['now']
    targets=[n for n in nodes if full or n['name']==current]
    if not targets:return '当前策略未选单个节点，等待全量检测'
    def unchanged():
        return R.read_bytes()==raw and P.read_bytes()==src and selected()==active
    def guard():
        if not unchanged() or STOP.exists():raise InterruptedError()
    dirty=False
    def use(obj):
        nonlocal dirty
        guard();dirty=True;apply(cfg,obj)
    try:
        if trial:use(cfg)
        ok=parallel(lambda n:delay(cfg,n['name']),targets)
        bad=[n for n,x in zip(targets,ok) if not x]
        if trial:bad=targets[:2]
        elif bad:
            time.sleep(3)
            retry=parallel(lambda n:delay(cfg,n['name'],1),bad)
            bad=[n for n,x in zip(bad,retry) if not x]
        if not bad:return '检测通过，节点数 '+str(len(targets))
        guard()
        bad=[n for n in bad if domain(n['server'])]
        if not bad:return '失败节点使用固定 IP，无法通过 DNS 更新'
        backup=alternatives(key,label)
        healthy=[n for n in nodes if n not in bad]
        proxy=None
        if not addresses('example.com',None):
            for n in (healthy[3::12]+healthy[:2])[:4]:
                if ',' in n['name'] or not delay(cfg,n['name']):continue
                temp=copy.deepcopy(cfg)
                temp['rules']=['DOMAIN,'+h+','+n['name'] for h in DNS]+cfg['rules']
                use(temp)
                if addresses('example.com','http://127.0.0.1:7890'):
                    proxy='http://127.0.0.1:7890';break
            else:proxy=False
        fresh=parallel(lambda n:addresses(n['server'],proxy) if proxy is not False else [],bad)
        tmp=copy.deepcopy(cfg);tests=[]
        for n,ips in zip(bad,fresh):
            h=n['server']
            for ip in list(dict.fromkeys(ips+backup.get(h,[])))[:5]:
                if ip==cfg['hosts'].get(h) and not trial:continue
                probe=copy.deepcopy(n)
                probe.update(name='CampusCheck-'+str(len(tests)),server=ip)
                if probe['type'] in ('hysteria2','trojan') and not probe.get('sni'):probe['sni']=h
                if probe['type'] in ('vmess','vless') and probe.get('tls') and not probe.get('servername'):probe['servername']=h
                tmp['proxies'].append(probe);tests.append((h,ip,probe['name']))
        if not tests:return '没有可用的新地址，保留原配置'
        use(tmp)
        results=parallel(lambda t:delay(cfg,t[2]),tests)
        changes={}
        for (h,ip,_),passed in zip(tests,results):
            if passed:changes.setdefault(h,ip)
        if not changes:return '候选地址测试未通过，保留原配置'
        final=copy.deepcopy(cfg);final['hosts'].update(changes)
        use(final)
        chosen=[n for n in nodes if n['server'] in changes]
        verified=parallel(lambda n:delay(cfg,n['name']),chosen)
        if not all(verified):
            for n,passed in zip(chosen,verified):
                if not passed:changes.pop(n['server'],None)
            if not changes:return '重载复测失败，已回退'
            final=copy.deepcopy(cfg);final['hosts'].update(changes)
            use(final)
        if trial:return '模拟修复通过，验证地址数 '+str(len(changes))+'，未写入配置'
        guard()
        out=patch(src,changes);runtime=patch(raw,changes)
        write(M/(key+'.bak'),src)
        guard();write(P,out)
        try:write(R,runtime)
        except Exception:
            write(P,src);raise
        dirty=False
        if mirror and mirror.read_bytes()==src:
            write(mirror.with_suffix('.bak'),src)
            write(mirror,out)
        return '已更新 '+str(len(changes))+' 个节点地址，未修复 '+str(len(bad)-len(changes))+' 个'
    finally:
        if dirty and unchanged():apply(cfg,raw)
def main():
    with open(M/'monitor.lock','a+b') as f:
        try:msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1)
        except OSError:return
        if '--test' in sys.argv:log(run(True,True));return
        if '--start' in sys.argv:STOP.unlink(missing_ok=True)
        if '--once' in sys.argv:log(run(True));return
        previous='';last=None;due=0;identity=None
        while not STOP.exists():
            try:
                active=selected()
                if active!=identity:
                    identity=active;last=None;due=0
                now=time.monotonic()
                if not active:msg='待机，未选中校园网副本'
                elif now>=due:
                    full=last is None or now-last>=FULL_INTERVAL
                    due,last=schedule(now,last)
                    with open(M/'job.lock','a+b') as job:
                        try:msvcrt.locking(job.fileno(),msvcrt.LK_NBLCK,1)
                        except OSError:
                            msg='批量工具运行中，稍后重试';due=now+30;last=None
                        else:msg=active[1]+' '+run(full)
                else:msg=previous
            except Exception as e:
                msg='等待 Clash Mi 或连接恢复 '+type(e).__name__;due=time.monotonic()+INTERVAL
            if msg!=previous:log(msg);previous=msg
            write(M/'heartbeat.txt',(time.strftime('%Y-%m-%d %H:%M:%S')+' 10分钟/全量60分钟 '+msg).encode('utf-8-sig'))
            for _ in range(15):
                if STOP.exists():break
                time.sleep(2)
if __name__=='__main__':main()
