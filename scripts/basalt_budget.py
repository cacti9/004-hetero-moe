#!/usr/bin/env python3
"""Offline T181 crossover plan. Never starts a service or reads hardware."""
import argparse
import json
from pathlib import Path

LAB = Path(__file__).resolve().parents[1]
UUID = 'GPU-6921f86b-a356-b03d-cd71-fc39c4a56bca'
PACK = LAB / '.scratch/T050/DeepSeek-V4.1-Flash-1214-GSQ-RCO-IQ1_M.basalt'
ENGINE = LAB / '.scratch/T041/bin/basalt'
PYTHON = LAB / '.scratch/T042/venv/bin/python'
BUDGETS = {'a1': '62.00', 'b1': '57.00', 'b2': '57.00', 'a2': '62.00'}


def plan(label):
    budget = BUDGETS[label]
    return {
        'label': label, 'requested_budget_gib': budget,
        'requested_budget_bytes': int(float(budget) * 2**30),
        'cuda_visible_devices': UUID,
        'engine_sha256': '303f6aba860d258598dd2326c1c3eb796aa7bdd007a2be461c2785a58ba61422',
        'pack_sha256_receipt': '8b7aef957db85df14a46eda3703c6d3d996c48ecf016897adbf22715f6a7afae',
        'argv': [str(ENGINE), 'serve', str(PACK), '--python', str(PYTHON),
                 '--host', '127.0.0.1', '--port', '18942', '--alias', 'basalt',
                 '--gpu', '0', '--vision', 'off', '--max-running', '1',
                 '--max-context', '8192', '--ple-io', 'direct', '--kv', 'fp8',
                 '--ram-reserve-mib', '8192', '--vram-reserve-mib', '2304',
                 '--resident-budget-gib', budget],
        'warmup_max_tokens': 512, 'held_max_tokens': 2048,
        'sampling': 'greedy', 'draft': 'stock default DSpark',
        'status': 'OFFLINE PLAN ONLY; NOT AUTHORIZED OR RUNNABLE',
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('label', choices=BUDGETS)
    args = parser.parse_args()
    print(json.dumps(plan(args.label), indent=2))


if __name__ == '__main__':
    main()
