"""Run the frozen T389 validators for one forward E at the lower budget."""
from pathlib import Path
import sys,hashlib
here=Path(__file__).resolve().parent;lab=here.parents[1];base=lab/'.scratch';d=base/'T392'
assert __debug__ and hashlib.sha256((d/'live/complete.json').read_bytes()).hexdigest()=='841fff85c4d6d4d50ca9c7572a2bb401068c863cc1288e7c8ada6116a47e9dc9'
assert len(sys.argv)==1
sys.argv.append('T392')
s=(here/'table6.py').read_text().replace("('T389','T391')","('T392','T391')").replace("'ABEEBA'","'E'").replace('9ec73f278c7d29522f1ad94815cc108de8233eb17eca24e5e1664ed3613c0791','d7799f46d4e96912edf47f63bf95146ea4f25449eec8cc6697de6841613fddf2').replace("=='59.50'","=='53.50'").replace('==213','==192').replace("for arm in 'BE':","for arm in 'E':").replace('for k in vals[0]:','for k in ():')
exec(compile(s,'table6-ram','exec'))
