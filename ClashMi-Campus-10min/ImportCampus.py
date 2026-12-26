# -*- coding: utf-8 -*-
import datetime,json,re,secrets,subprocess,sys
from Campus import D,P,OUT,save,yaml
def is_open():
    data=subprocess.check_output(['tasklist.exe','/FI','IMAGENAME eq clashmi.exe','/FO','CSV','/NH'])
    return b'clashmi.exe' in data.lower()
def install(d,p,out,guard):
    if guard():raise RuntimeError('请先从系统托盘退出 Clash Mi，再双击导入。')
    index=d/'profiles.json'
    before=index.read_bytes()
    j=json.loads(before)
    template=next(r for r in j['profiles'] if not r['url'] and r['remark']=='Xiaomi_DFDD.yaml')
    names={r['remark'] for r in j['profiles']}
    originals={r['id'] for r in j['profiles'] if r['url']}
    updates=[]
    for f in sorted(out.glob('*.yaml')):
        m=re.search(r'-校园网-(\d+\.yaml)$',f.name)
        if not m or m[1] not in originals or f.name in names:continue
        b=f.read_bytes()
        source=yaml.safe_load((p/m[1]).read_bytes())
        target=yaml.safe_load(b)
        if source['proxies']!=target['proxies']:raise RuntimeError('原订阅已变化，请先运行 Campus.cmd 重新生成。')
        row=template.copy()
        while True:
            key=str(100000000+secrets.randbelow(900000000))+'.yaml'
            if not (p/key).exists() and key not in {r['id'] for r in j['profiles']}:break
        row.update(id=key,remark=f.name,update=datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S.%f'))
        j['profiles'].append(row)
        updates.append((key,b))
    if not updates:print('没有需要新增的校园网副本。');return
    backup=d/'Campus'/'profiles-before-import.bak'
    if not backup.exists():save(backup,before)
    for key,b in updates:
        with (p/key).open('xb') as stream:stream.write(b)
    if guard() or index.read_bytes()!=before:raise RuntimeError('配置正在使用，已停止写入索引。')
    save(index,json.dumps(j,ensure_ascii=False,indent=2).encode())
    print('新增本地配置',len(updates),'份，原选择保持不变。请启动 Clash Mi，在我的配置中选择。')
if __name__=='__main__':
    try:install(D,P,OUT,is_open)
    except RuntimeError as e:print(e);sys.exit(1)
    except Exception as e:print('导入未完成',type(e).__name__);sys.exit(2)
