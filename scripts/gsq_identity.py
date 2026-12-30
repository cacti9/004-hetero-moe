"""T354 pin set for the shared serial identity checks."""
from functools import partial
import ista_cache_identity as shared
from ista_cache_identity import STOCK,LAB
BASE=LAB/'.scratch/T353'
ENGINE=BASE/'bin/basalt'
BUILD='930e8c3672c24ede597303819940fb37f80f3b02ba169c8fc10c0479f10f282c'
INODES={STOCK:10392672,ENGINE:10533041}
FILES={k:v for k,v in shared.FILES.items() if k.is_relative_to(STOCK.parent.parent)}
FILES[ENGINE]='092ccd7d950d5bbb44b9cd6ade541e20327d100b8f02340d60eb0b9bccd618fe'
for path,digest in list(FILES.items()):
    if path.suffix=='.prof':FILES[BASE/path.relative_to(STOCK.parent.parent)]=digest
identity=partial(shared.identity,BASE,BUILD,FILES,INODES,LAB/'.scratch/T348',
                 '6f9844c363a2231027fc8020a4745b8cbba909bafd5df29091ebdcc43025d84e')
watch=partial(shared.watch,INODES=INODES,FILES=FILES)
sample=partial(shared.sample,INODES=INODES)
confirm=partial(shared.confirm,INODES=INODES)
