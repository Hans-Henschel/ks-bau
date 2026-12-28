"""Misst, ob ein Windows-Job die CPU-Zeit eines beendeten Kindes sofort vollstaendig nennt (Messung, landet nicht)."""
import collections, concurrent.futures as cf, subprocess, sys, time
import win32api, win32con, win32job, win32process, win32event
TICK = 156250
def runde(i):
    last = [0, 0, 40, 300][i % 4]
    code = "import time\ne=time.process_time()+%f\nwhile time.process_time()<e: pass" % (last / 1000)
    job = win32job.CreateJobObject(None, "")
    si = win32process.STARTUPINFO()
    h, t, pid, tid = win32process.CreateProcess(None, '"%s" -S -c "exec(%r)"' % (sys._base_executable, code), None, None, False, win32con.CREATE_SUSPENDED | win32con.CREATE_NO_WINDOW, None, None, si)
    win32job.AssignProcessToJobObject(job, h); win32process.ResumeThread(t)
    win32event.WaitForSingleObject(h, win32event.INFINITE)
    def j():
        a = win32job.QueryInformationJobObject(job, win32job.JobObjectBasicAccountingInformation); return a["TotalUserTime"], a["TotalKernelTime"], a["ActiveProcesses"]
    def p():
        a = win32process.GetProcessTimes(h); return a["UserTime"], a["KernelTime"]
    werte = []
    s = time.perf_counter()
    for warte in (0, .002, .02, .1, .5):
        time.sleep(warte); a, b = j(), p()
        werte.append(((b[0] - a[0]) // TICK, (b[1] - a[1]) // TICK, a[2], b[0] // TICK, b[1] // TICK))
    return last, werte
def brennen(sek):
    e = time.time() + sek
    while time.time() < e: pass
if __name__ == "__main__":
    import multiprocessing as mp
    stoer = [mp.Process(target=brennen, args=(420,)) for _ in range(4)]
    [x.start() for x in stoer]
    ende = time.time() + 400; z = collections.Counter(); bsp = []; n = 0
    with cf.ThreadPoolExecutor(8) as ex:
        while time.time() < ende:
            for last, w in ex.map(runde, range(64)):
                n += 1; k = tuple((a, b) for a, b, *_ in w)
                z[(last, k[0], k[-1])] += 1
                if k[0] != (0, 0) and len(bsp) < 25: bsp.append((last, w))
    [x.terminate() for x in stoer]
    print("TICKS Runden", n, "| Schluessel: Last ms, Fehlbetrag (user, kernel) sofort, nach 0,6 s")
    for k, v in z.most_common(40): print("TICKS", v, k)
    for b in bsp: print("TICKS Beispiel", b)
