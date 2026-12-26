from pathlib import Path
import os,sys,time,msvcrt,subprocess,shutil
d=Path(os.environ['APPDATA'])/'clashmi/clashmi/CampusMonitor'
f=d/'Monitor.py';src=Path(__file__).with_name('Monitor.py')
stop=d/'disabled'
if not f.exists():sys.exit('未找到本机已有的监测程序。')
data=src.read_bytes();compile(data,'Monitor.py','exec')
paused=stop.exists()
stop.touch()
try:
    with open(d/'monitor.lock','a+b') as lock:
        for _ in range(120):
            try:msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1);break
            except OSError:time.sleep(1)
        else:sys.exit('监测任务仍在运行，稍后重试。')
        if f.read_bytes()!=data:
            shutil.copyfile(f,d/'Monitor.previous.py')
            tmp=d/'Monitor.pending'
            tmp.write_bytes(data);os.replace(tmp,f)
finally:
    if not paused:stop.unlink(missing_ok=True)
if not paused:
    subprocess.Popen([str(Path(sys.executable).with_name('pythonw.exe')),str(f)],cwd=d,creationflags=subprocess.CREATE_NO_WINDOW,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
print('已安装多机场版。当前节点每 10 分钟检测一次，全部节点每小时一次。')
