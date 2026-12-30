import os, subprocess, sys
cases=[]
for mode in ('treatment','control','disabled'):
 for case in ('positive','reverse','reuse','ordinary','disjoint','bypass','other'): cases.append((mode,case,0))
for mode in ('treatment','control'):
 for case,code in [('geometry',118),('fp',118),('duplicate',121),('duplicate_enum',121),('missing_prepare',121),('missing',123),('isa',119),('bounds',119),('null',119),('overlap',122),('partial',124),('empty',124),('join',124),('no_pool',124),('closed',114),('no_expected',124),('wide',124),('unprepared',124),('bad_nt',114)]: cases.append((mode,case,code))
cases.extend([('treatment','pack',120),('invalid','positive',116)])
for mode,case,code in cases:
 env=os.environ.copy(); env.pop('LAB266_IQ1S_DOWN',None)
 if mode!='disabled':env['LAB266_IQ1S_DOWN']=mode
 p=subprocess.run(['.scratch/T269/test',case],env=env,capture_output=True,text=True,timeout=30)
 print(f'{mode:9} {case:16} exit={p.returncode} expected={code} {p.stdout.strip()} {p.stderr.strip()}',flush=True)
 if p.returncode!=code: sys.exit(1)
 if code==0 and case not in ('bypass',) and mode!='disabled':
  jobs=2 if case=='reuse' else 1
  tasks={'ordinary':1,'disjoint':3}.get(case,2)*jobs
  expected=f'LAB266 mode={mode} joined=1 other={1 if case=='other' else 0} wide=0 expected={jobs} prepared={jobs} jobs={jobs} tasks={tasks} rows={5120*jobs} treated={5120*jobs if mode=="treatment" else 0}'
  if expected not in p.stderr: sys.exit('ledger mismatch: '+expected)
print('ALL PASS')
