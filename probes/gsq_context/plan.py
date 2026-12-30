"""T349 synthetic, untemplated forced-CLI contexts; tokenizer reads only on build()."""
import hashlib
import json
from probes.ista_panel.panel import _codec

PLAN_SHA256 = '5bee5d7338b8bed1d6e737dbb633810ec2289e09198c0d03cf82de8a557cb28b'

# Independently authored synthetic source passages. These are not chat templates.
TEXTS = (
    "At dawn the orchard keeper walked between rows of quince trees, noting where the night's fog had settled. A crooked ladder leaned against the shed, and a basket of fallen leaves waited beside the gate. She planned to mend a loose hinge before the first cart arrived. Beyond the fence, a narrow stream carried yellow petals around smooth stones. The work was quiet enough to hear sparrows calling from the roof. By midday the clouds would lift, so she marked the dampest branches with bits of blue string. Each mark was a reminder to inspect the fruit carefully rather than hurry through the harvest. The afternoon promised clear weather and an opportunity to repair the path near the well.",
    "A ventilation survey begins by measuring pressure at the inlet and at three downstream junctions. Record the instrument zero before opening the damper; a drifting reference can masquerade as leakage. The duct has a removable inspection panel, a fine mesh screen, and an adjustable branch feeding the workshop. Compare repeated readings after the fan reaches steady speed. If the spread exceeds the stated gauge resolution, inspect the tubing for kinks and repeat the sequence in reverse order. Label each observation with its location and operating state. This procedure describes a bench experiment only and does not establish that a building meets any safety standard. Keep the raw observations separate from the derived pressure differences.",
    "def collect_paths(tree, root):\n    pending = [root]\n    visited = set()\n    result = []\n    while pending:\n        current = pending.pop()\n        if current in visited:\n            continue\n        visited.add(current)\n        result.append(current)\n        children = tree.get(current, ())\n        for child in reversed(children):\n            if child not in visited:\n                pending.append(child)\n    return result\n\nexample = {'oak': ['elm', 'ash'], 'elm': ['birch'], 'ash': [], 'birch': []}\norder = collect_paths(example, 'oak')\nassert len(order) == 4\n# This small traversal visits nodes once even when edges form a cycle.\n",
    "Inventory worksheet: a pottery stall starts with 47 cups, 23 plates, and 18 bowls. On Tuesday it sells 9 cups and receives another 14 plates. The next morning, 6 bowls are set aside for a display and 5 cups are returned from a cancelled order. Compute the remaining saleable quantity by category, then multiply the three counts by prices of 12, 19, and 16 credits respectively. Keep returned stock distinct from damaged stock; this example has no damaged items. A second ledger lists shipping as 28 credits and packaging as 11 credits. These amounts are expenses rather than extra inventory. Round nothing until the final arithmetic has been checked.",
    "The lighthouse museum closed early when rain swept across the harbor. Inside, a volunteer unfolded a faded chart and placed glass weights along its corners. Visitors had left questions about the old signal flags, so he arranged a small exhibit using replicas cut from colored cloth. The harbor master later delivered a wooden box containing blank labels and a reel of twine. Nobody knew who had painted the tiny gull on its lid. As evening approached, the volunteer locked the gallery and carried the chart upstairs to a dry room. A soft bell sounded from a boat beyond the breakwater, almost lost beneath the wind. The keeper watched its lantern disappear behind a curtain of rain, then returned to the empty gallery.",
    "For a ceramic glaze trial, prepare separate sample tiles and identify each one before applying the mixture. Vary the holding time while keeping the peak temperature and cooling schedule fixed. A thermocouple placed near the samples provides a local reading, but it cannot guarantee identical temperatures throughout the kiln. After cooling, examine each surface under the same diffuse lamp and record whether the finish is matte, glossy, or uneven. Photograph a reference tile alongside every sample. Do not infer food safety from appearance alone; the trial is intended only to compare surface texture. Repeat the measurements on another firing before drawing a conclusion about reproducibility. Store the labeled tiles in padded boxes so their surfaces remain available for later comparison.",
    "class MovingWindow:\n    def __init__(self, capacity):\n        if capacity < 1:\n            raise ValueError('capacity must be positive')\n        self.capacity = capacity\n        self.values = []\n\n    def push(self, value):\n        self.values.append(value)\n        if len(self.values) > self.capacity:\n            self.values.pop(0)\n\n    def mean(self):\n        if not self.values:\n            return None\n        return sum(self.values) / len(self.values)\n\nsensor = MovingWindow(3)\nfor reading in [2.5, 4.0, 3.5, 8.0]:\n    sensor.push(reading)\nprint(sensor.mean())\n# The oldest reading drops out when the window fills.\n",
    "A garden map uses a scale of 1 to 250. A rectangular bed measures 8.4 centimeters by 5.6 centimeters on paper, while a nearby circular pond has a drawn radius of 1.2 centimeters. Convert each dimension to meters before calculating areas. For the pond use 3.14 as an approximation to pi, and show intermediate units clearly. A path occupies 3.75 square meters outside the bed. If mulch covers 2.5 square meters per bag, estimate the whole number of bags needed for the bed and path together, without adding the pond. These figures describe a made-up planning exercise rather than a surveyed property.",
)


def blob(plan):
    return (json.dumps(plan, sort_keys=True, separators=(',', ':'), allow_nan=False) + '\n').encode('ascii')


def build():
    tok, enc, split, oracle, source = _codec()
    assert tok.ids[enc.bos_token] == 0 and tok.ids[enc.eos_token] == 1
    cases = []
    for index, text in enumerate(TEXTS):
        # The independently checked splitter accepts printable ASCII spans only.
        text = ' '.join(text.split())
        assert text.isascii()
        pieces = split(text)
        assert tok._split(text) == pieces
        ordinary = tok.encode(text, parse_special=True)
        assert len(ordinary) >= 127 and all(tok.token_types[i] == 1 for i in ordinary)
        assert tok.decode(ordinary, errors='strict') == text
        assert oracle(pieces) == ordinary
        ids = [0] + ordinary[:127]
        assert len(ids) == 128 and 1 not in ids and all(tok.token_types[i] == 1 for i in ids[1:])
        cases.append({'case': index, 'ids': ids, 'eos_indices': [], 'split': 'train' if index < 4 else 'test'})
    assert len({tuple(c['ids']) for c in cases}) == 8
    plan = {'cases': cases, 'tokenizer_sha256': source}
    if hashlib.sha256(blob(plan)).hexdigest() != PLAN_SHA256:
        raise ValueError('T349 plan drift')
    return plan
