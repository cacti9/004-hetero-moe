import os, subprocess, sys
cases=[]
for mode in ('treatment','control','disabled'):
 for case in ('positive','ordinary','disjoint','bypass'): cases.append((mode,case,0))
for case,code in [('geometry',118),('fp',118),('duplicate',121),('missing',123),('isa',119),('bounds',119),('null',119),('pack',120),('overlap',122),('partial',124),('empty',124)]: cases.append(('treatment',case,code))
for case,code in [('geometry',118),('fp',118),('duplicate',121),('missing',123),('isa',119),('bounds',119),('null',119),('overlap',122),('partial',124),('empty',124)]: cases.append(('control',case,code))
cases.append(('invalid','positive',116))
for mode,case,code in cases:
 env=os.environ.copy(); env.pop('LAB259_IQ1S_DOWN',None)
 if mode!='disabled':env['LAB259_IQ1S_DOWN']=mode
 p=subprocess.run(['.scratch/T264/test',case],env=env,capture_output=True,text=True,timeout=30)
 print(f'{mode:9} {case:10} exit={p.returncode} expected={code} {p.stdout.strip()} {p.stderr.strip()}',flush=True)
 if p.returncode!=code: sys.exit(1)
 if code == 0 and case in ('positive','ordinary','disjoint') and mode!='disabled':
  tasks={'positive':2,'ordinary':1,'disjoint':3}[case]
  expected=f'LAB259 mode={mode} jobs=1 tasks={tasks} rows=5120 treated={5120 if mode=="treatment" else 0}'
  if expected not in p.stderr: sys.exit('ledger mismatch')
print('ALL PASS')
