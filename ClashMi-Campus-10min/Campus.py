# -*- coding: utf-8 -*-
"""Local Clash Mi campus copies. No subscription URLs are downloaded."""
import sys,os,re,json,yaml,ipaddress,struct,socket,time,tempfile,concurrent.futures as cf
from pathlib import Path
from contextlib import contextmanager
import requests,threading
thread=threading.local()
D=Path(os.environ['APPDATA'])/'clashmi/clashmi'
P=D/'profiles'
OUT=D/'Campus'
R=D/'service_core_runtime_profile.yaml'
def save(path,b):
    with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as tmp:tmp.write(b)
    os.replace(tmp.name,path)
def load(p):return json.loads(p.read_bytes())
def hosts(c):
    if c.get('proxy-providers') or not c.get('proxies'):raise ValueError('external providers')
    for n in c['proxies']:
        h=n['server']
        try:ipaddress.ip_address(h);continue
        except ValueError:pass
        if not re.fullmatch(r'[a-zA-Z0-9._-]{1,253}',h) or '.' not in h:raise ValueError('domain')
        if h not in (c.get('hosts') or {}):yield h
def addr(h,proxy=None):
    for server in ['dns.alidns.com','doh.pub']:
        try:
            b=struct.pack('!6H',0,256,1,0,0,0)+b''.join(bytes([len(t)])+t for t in h.rstrip('.').encode('ascii').split(b'.'))+b'\0\0\1\0\1'
            if not hasattr(thread,'client'):thread.client=requests.Session()
            client=thread.client
            if client is not None:
                client.trust_env=False
                if proxy:client.proxies={'https':proxy}
                rr=client.post('https://'+server+'/dns-query',headers={'Content-Type':'application/dns-message','Accept':'application/dns-message'},data=b,timeout=3,allow_redirects=False)
                rr.raise_for_status()
                body=rr.content
            _,flags,q,count,_,_=struct.unpack('!6H',body[:12])
            if flags&15 or q!=1 or body[12:len(b)].lower()!=b[12:].lower():continue
            k=len(b)
            for _ in range(count):
                while body[k] and body[k]<64:k+=1+body[k]
                k+=2 if body[k]>=192 else 1
                t,cl,ttl,size=struct.unpack('!HHIH',body[k:k+10]);k+=10
                if t==1 and cl==1 and size==4:
                    ip=ipaddress.ip_address(body[k:k+4])
                    if ip.is_global:return str(ip)
                k+=size
        except Exception:continue
    return None
@contextmanager
def route():
    if addr('example.com'):
        yield None;return
    raw=R.read_bytes()
    c=yaml.safe_load(raw)
    if c['external-controller']!='127.0.0.1:9090' or c['mode']!='rule':raise RuntimeError('local controller')
    proxy='http://127.0.0.1:'+str(int(c['mixed-port']))
    s=requests.Session();s.trust_env=False
    s.headers['Authorization']='Bearer '+str(c['secret'])
    def apply(b):
        res=s.put('http://127.0.0.1:9090/configs',json={'payload':b.decode('utf-8-sig')},timeout=15,allow_redirects=False)
        if res.status_code!=204:raise RuntimeError('reload')
    rules=c['rules']
    try:
        for n in (c['proxies'][15::12]+c['proxies'][3::12]+c['proxies'][:1])[:5]:
            if ',' in n['name']:continue
            c['rules']=['DOMAIN,'+h+','+n['name'] for h in ['dns.alidns.com','doh.pub']]+rules
            apply(yaml.safe_dump(c,allow_unicode=True,sort_keys=False).encode())
            time.sleep(1)
            if addr('example.com',proxy):
                yield proxy;return
        raise RuntimeError('DNS')
    finally:
        if R.read_bytes()==raw:apply(raw)
        s.close()
def generate(b,mapping):
    c=yaml.safe_load(b)
    h=c.get('hosts') or {}
    h.update(mapping);c['hosts']=h
    if re.search(rb'(?m)^hosts:[ \t]*\r?$',b):
        out=b.replace(b'hosts:',b'hosts:\n'+b'\n'.join(('  '+json.dumps(k)+': '+json.dumps(v)).encode() for k,v in mapping.items()),1)
    elif not re.search(rb'(?m)^hosts:',b):
        out=b.rstrip()+b'\n'+yaml.safe_dump({'hosts':h}).encode()
    else:out=yaml.safe_dump(c,allow_unicode=True,sort_keys=False).encode()
    if yaml.safe_load(out)!=c:raise ValueError('YAML')
    return out
def main():
    OUT.mkdir(exist_ok=True)
    j=load(D/'profiles.json')
    items=[];allh=set();found=set();errors=0
    for row in j['profiles']:
        if not row['url']:continue
        name=re.sub(r'[<>:"/\\|?*\x00-\x1f]','_',row['remark']).strip() or 'Clash'
        try:
            if not re.fullmatch(r'\d+\.ya?ml',row['id']):raise ValueError()
            b=(P/row['id']).read_bytes()
            c=yaml.safe_load(b);hs=sorted(set(hosts(c)))
            label=name+'-校园网-'+row['id'].split('.')[0]+'.yaml'
            if label in found:raise ValueError()
            found.add(label)
            items.append((label,b,hs));allh.update(hs)
            print(name,len(c['proxies']),'个节点，需解析',len(hs),'个域名')
        except Exception:print(name,'格式不支持，已跳过');errors+=1
    if not items:raise RuntimeError('empty')
    answers={}
    if allh:
        print('正在检查 DNS，请保持当前配置，勿切换或关闭窗口……',flush=True)
        with route() as proxy:
            with cf.ThreadPoolExecutor(6) as pool:
                for attempt in range(3):
                    remaining=sorted(allh-answers.keys())
                    if not remaining:break
                    for h,v in zip(remaining,pool.map(lambda h:addr(h,proxy),remaining)):
                        if v:answers[h]=v
                    print('本轮已解析',len(answers),'/',len(allh),flush=True)
        print('解析成功',len(answers),'/',len(allh))
    for label,b,hs in items:
        target=OUT/label
        old=yaml.safe_load(target.read_bytes()).get('hosts',{}) if target.exists() else {}
        if label.endswith('-583978771.yaml') and not old:
            for row in j['profiles']:
                if row['remark']=='Xiaomi_DFDD.yaml' and not row['url'] and re.fullmatch(r'\d+\.yaml',row['id']):
                    old=yaml.safe_load((P/row['id']).read_bytes()).get('hosts',{})
        mapping={h:answers.get(h) or old.get(h) for h in hs}
        missing=sum(not v for v in mapping.values())
        if missing:
            errors+=1
            if missing==len(mapping) or (target.exists() and any(h not in hosts(yaml.safe_load(target.read_bytes())) for h,v in mapping.items() if not v)):
                print(label,'未解析',missing,'个，保留原文件');continue
            print(label,'有',missing,'个域名保留原始解析方式')
            mapping={h:v for h,v in mapping.items() if v}
        out=generate(b,mapping)
        prior=target.read_bytes() if target.exists() else None
        if prior and prior!=out:save(target.with_suffix('.bak'),prior)
        rows=load(D/'profiles.json')['profiles']
        for row in rows:
            if row['url'] or row['remark']!=label or not re.fullmatch(r'\d+\.yaml',row['id']):continue
            dest=P/row['id']
            if not prior or dest.read_bytes()!=prior:
                print(label,'客户端副本与上次生成结果不同，未覆盖');errors+=1;continue
            if out!=prior:save(dest,out)
        save(target,out)
        print(label,'已生成，沿用旧地址',sum(h not in answers for h in mapping),'个')
    print('目录',OUT,'\n首次使用请导入文件。已导入的同名副本请重新选择以加载新地址。')
    return int(bool(errors))
if __name__=='__main__':
    try:
        import msvcrt
        folder=D/'CampusMonitor'
        folder.mkdir(exist_ok=True)
        with open(folder/'job.lock','a+b') as lock:
            try:msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
            except OSError:print('自动检测正在进行，请稍后重试。');sys.exit(1)
            sys.exit(main())
    except Exception as e:print('更新中止，请检查已连接的 Clash Mi、网络和配置。错误类型',type(e).__name__);sys.exit(2)
