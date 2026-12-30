"""Offline relocatable only. Reuse archived M8 writer CB0/16 geometry."""
from pathlib import Path
import sys

src = Path(__file__).resolve().parent
sys.path.insert(0, str(src.parent/'gate_overlap'))
import cross_compile as base

base.SRC = src
base.cross.OUT = src.parents[1]/'.scratch/T122'
base.data('merge', 'brisc', 0, '2,512,2,1024', base.cross.OUT/'obj', base.captured('writer'))
