#!/usr/bin/env python3
"""Offline DeepSeek 1214 capacity model. Standard library only; emits Markdown."""

import argparse
from decimal import Decimal, InvalidOperation
from fractions import Fraction
from math import ceil

MIB = 1 << 20
GIB = 1 << 30
KIB = 1 << 10
TILE = 32
PEER_FORMATS = {"bfp4": ("BFP4_B", 576), "bfp2": ("BFP2_B (hyp.)", 320), "packed": ("packed (hyp.)", None)}


def number(text):
    try:
        value = Decimal(text)
        if value.is_finite() and value >= 0:
            return Fraction(value)
    except InvalidOperation:
        pass
    raise argparse.ArgumentTypeError("expected a finite nonnegative number")


def pack(text):
    try:
        bpw, loaded = map(number, text.split(":"))
        if bpw > 0 and loaded > 0:
            return bpw, loaded
    except ValueError:
        pass
    raise argparse.ArgumentTypeError("expected positive BPW:LOADED_GIB")


def args():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.ArgumentDefaultsHelpFormatter)
    p.add_argument("--packs", nargs="+", type=pack, default=[pack("1.75:122.1"), pack("2.25:154")],
                   metavar="BPW:LOADED_GIB", help="documented/assumed loaded pack totals, not disk sizes")
    for flag, default in (("layers", 40), ("experts-per-layer", 384), ("hidden", 5120), ("ffn", 2304),
                          ("tokens", 262144), ("peer-align-bytes", 256), ("kv-fixed-mib", 32)):
        p.add_argument(f"--{flag}", type=int, default=default)
    p.add_argument("--requests", nargs="+", type=int, default=[1, 2, 4, 8])
    p.add_argument("--context", choices=("both", "aggregate", "per-sequence"), default="both")
    p.add_argument("--kv", choices=("fp8", "fp16"), default="fp8")
    p.add_argument("--kv-bytes-per-token", type=int, help="override fp8=920 / fp16=3200")
    p.add_argument("--index-bytes-per-token", type=int, default=72, help="decode workspace slope, per sequence")
    p.add_argument("--peer-layers", nargs="*", type=int, default=None,
                   help="contiguous layer ranges spanning the model; omit for balanced two-card split; empty for no peers")
    p.add_argument("--peer-placement", choices=("uniform", "flex"), default="uniform",
                   help="same integer experts/layer across both ranges, or whole experts up to each card's limit")
    p.add_argument("--retain-source", action="store_true", help="keep remote experts' CPU/CUDA source copies (no displacement)")
    p.add_argument("--peer-formats", nargs="+", choices=PEER_FORMATS, default=list(PEER_FORMATS))
    for flag, default, help_text in (
        ("host-total-kib", "96183552", "Linux MemTotal"),
        ("host-available-kib", "77284040", "MemAvailable before lab runtime; already net of background pressure"),
        ("host-runtime-solo-kib", "109467", "post-init CUDA worker PSS proxy"),
        ("host-runtime-peers-kib", "2604698", "post-init all-device worker PSS proxy"),
        ("cuda-solo-free-bytes", "30531387392", "post-init CUDA free in solo smoke worker"),
        ("cuda-peers-free-bytes", "30466310144", "post-init CUDA free in combined smoke worker"),
        ("peer-free-bytes", "34178731008", "post-init free DRAM per P150a (same sample on both)"),
        ("host-staging-gib", ".5", "host staging before any TT-specific staging"),
        ("host-peer-staging-gib", ".5", "additional host staging total, not per card"),
        ("host-workspace-gib", ".5", "host working memory outside staging/runtime"),
        ("host-reserve-gib", "2", "host safety floor, in addition to current background pressure"),
        ("cuda-runtime-extra-gib", ".5", "incremental CUDA modules above the initialized context"),
        ("cuda-staging-gib", ".5", "CUDA staging"),
        ("cuda-workspace-gib", "3", "CUDA working memory outside staging and sequence state/indexer"),
        ("cuda-reserve-gib", "1", "unused CUDA safety floor"),
        ("peer-staging-gib", ".25", "staging per initialized P150a"),
        ("peer-workspace-gib", "1", "workspace per initialized P150a incl. unpack scratch if packed"),
        ("peer-reserve-gib", "0.5859375", "unused safety floor per P150a (600 MiB)"),
        ("peer-extra-percent", "0", "extra per-expert placement bytes (padding/metadata), before alignment"),
    ):
        p.add_argument(f"--{flag}", type=number, default=number(default), help=help_text)
    a = p.parse_args()
    if min(a.layers, a.experts_per_layer, a.hidden, a.ffn, a.tokens, a.peer_align_bytes, *a.requests) <= 0:
        p.error("geometry, tokens, requests and alignment must be positive")
    if a.kv_fixed_mib < 0 or a.index_bytes_per_token < 0 or (a.kv_bytes_per_token is not None and a.kv_bytes_per_token < 0):
        p.error("KV and indexer budgets must be nonnegative")
    if a.host_available_kib > a.host_total_kib:
        p.error("host available must not exceed host total")
    if a.peer_layers is None:
        a.peer_layers = [(a.layers + 1) // 2, a.layers // 2] if a.layers > 1 else [1]
    if a.peer_layers and (len(a.peer_layers) > 2 or min(a.peer_layers) < 1 or sum(a.peer_layers) != a.layers):
        p.error("specify zero, one or two peer layer ranges; nonempty ranges must sum to --layers")
    if a.context != "per-sequence" and max(a.requests) > a.tokens:
        p.error("aggregate tokens must give each request at least one token")
    return a, p


def gib(n):
    return f"{float(n / GIB):.3f}"


def signed(n):
    return f"{float(n / GIB):+.3f}"


def peer_plan(a, payload):
    stride = ceil(payload * (1 + a.peer_extra_percent / 100) / a.peer_align_bytes) * a.peer_align_bytes
    fixed = GIB * (a.peer_staging_gib + a.peer_workspace_gib + a.peer_reserve_gib)
    room = a.peer_free_bytes - fixed
    slots = max(0, room // stride)
    if a.peer_placement == "uniform":
        per_layer = min(a.experts_per_layer, slots // max(a.peer_layers))
        counts = [n * per_layer for n in a.peer_layers]
    else:
        counts = [min(slots, n * a.experts_per_layer) for n in a.peer_layers]
    return stride, counts, [room - n * stride for n in counts]


def place(a, total, src, dense, moved, kv, index, peers):
    host_fixed = (a.host_runtime_peers_kib if peers else a.host_runtime_solo_kib) * KIB
    host_fixed += GIB * (a.host_staging_gib + a.host_workspace_gib + a.host_reserve_gib
                         + (a.host_peer_staging_gib if peers else 0))
    host_room = a.host_available_kib * KIB - host_fixed
    cuda_fixed = dense + kv + index + GIB * (a.cuda_runtime_extra_gib + a.cuda_staging_gib
                                           + a.cuda_workspace_gib + a.cuda_reserve_gib)
    cuda_room = (a.cuda_peers_free_bytes if peers else a.cuda_solo_free_bytes) - cuda_fixed
    remaining = total - moved
    cuda_experts = min(remaining, max(0, cuda_room // src))
    host_experts = remaining - cuda_experts  # target demand, even if RAM cannot hold it
    min_moved = max(0, total - max(0, cuda_room // src) - max(0, host_room // src))
    return cuda_experts, host_experts, host_room - host_experts * src, cuda_room - cuda_experts * src, min_moved


def main():
    a, parser = args()
    total = a.layers * a.experts_per_layer
    weights = 3 * a.hidden * a.ffn
    tiles = 3 * ceil(Fraction(a.hidden, TILE)) * ceil(Fraction(a.ffn, TILE))
    packs = []
    for bpw, loaded in a.packs:
        src = ceil(weights * bpw / 8)
        dense = loaded * GIB - total * src
        if dense < 0:
            parser.error(f"{float(loaded):g} GiB is smaller than its routed source payload; check --packs and geometry")
        packs.append((float(bpw), loaded, src, dense))
    kv_rate = a.kv_bytes_per_token
    if kv_rate is None:
        kv_rate = {"fp8": 920, "fp16": 3200}[a.kv]
    print(f"{total:,} routed experts, {weights:,} weights/expert, {tiles:,} padded tiles/expert; "
          f"TT layer ranges {a.peer_layers} ({a.peer_placement}).")
    print(f"Host {gib(a.host_total_kib*KIB)} GiB total, {gib(a.host_available_kib*KIB)} GiB pre-init available "
          f"(background gap {gib((a.host_total_kib-a.host_available_kib)*KIB)} GiB); "
          f"CUDA post-init free {gib(a.cuda_solo_free_bytes)}/{gib(a.cuda_peers_free_bytes)} GiB solo/with peers; "
          f"each TT post-init free {gib(a.peer_free_bytes)} GiB.")
    print(f"KV {kv_rate} B/token + {a.kv_fixed_mib} MiB/sequence on CUDA; "
          f"index workspace {a.index_bytes_per_token} B/(token+1) per sequence (see report). "
          f"Retain TT-owned source copies: {a.retain_source}.")
    print(f"Additional host charges solo/with peers (GiB): runtime "
          f"{gib(a.host_runtime_solo_kib*KIB)}/{gib(a.host_runtime_peers_kib*KIB)}, "
          f"staging {float(a.host_staging_gib):g}/{float(a.host_staging_gib+a.host_peer_staging_gib):g}, "
          f"workspace {float(a.host_workspace_gib):g}, floor {float(a.host_reserve_gib):g}.")
    print(f"Additional CUDA charges (GiB): runtime {float(a.cuda_runtime_extra_gib):g}, "
          f"staging {float(a.cuda_staging_gib):g}, workspace {float(a.cuda_workspace_gib):g}, "
          f"floor {float(a.cuda_reserve_gib):g}. TT per-card charges (GiB): staging {float(a.peer_staging_gib):g}, "
          f"workspace {float(a.peer_workspace_gib):g}, floor {float(a.peer_reserve_gib):g}.")
    formats = [fmt for tag, fmt in PEER_FORMATS.items() if tag in a.peer_formats]
    modes = ("aggregate", "per-sequence") if a.context == "both" else (a.context,)
    for bpw, loaded, src, dense in packs:
        print(f"\n### {bpw:g} bpw: {float(loaded):g} GiB total; {gib(dense)} GiB non-routed residual on CUDA; "
              f"{src:,} source B/expert")
        print("\n| Tier | B/expert on TT | Experts/card | TT used GiB/card | TT slack GiB/card | Source displaced GiB |")
        print("|---|---:|---|---|---|---:|")
        print("| no peers | — | — | — | — | 0.000 |")
        plans = [("no peers", 0, False)]
        for fmt, tile_bytes in formats if a.peer_layers else []:
            stride, counts, slack = peer_plan(a, src if tile_bytes is None else tiles * tile_bytes)
            moved = 0 if a.retain_source else sum(counts)
            plans.append((fmt, moved, True))
            counts_s = "/".join(map(str, counts))
            used_s = "/".join(gib(n * stride) for n in counts)
            slack_s = "/".join(map(signed, slack))
            print(f"| {fmt} | {stride:,} | {counts_s} | {used_s} | {slack_s} | {gib(moved*src)} |")
        for mode in modes:
            print(f"\n**{a.tokens:,} tokens {mode}**\n")
            print("| N | Tokens/seq | KV GiB/seq → total | Index GiB total | Tier | CUDA experts | Host experts needed | Host weights GiB | Net host saving GiB | Host slack GiB | CUDA slack GiB | Min. exclusive moves |")
            print("|---:|---|---|---:|---|---:|---:|---:|---:|---:|---:|---:|")
            for n in a.requests:
                q, r = divmod(a.tokens, n) if mode == "aggregate" else (a.tokens, 0)
                kv_one = q * kv_rate + a.kv_fixed_mib * MIB
                kv = n * kv_one + r * kv_rate
                index = (n * (q + 1) + r) * a.index_bytes_per_token
                seq = f"{q:,}–{q+1:,}" if r else f"{q:,}"
                kv_seq = f"{gib(kv_one)}–{gib(kv_one+kv_rate)}" if r else gib(kv_one)
                for fmt, moved, peers in plans:
                    cuda_n, host_n, host_slack, cuda_slack, min_moved = place(a, total, src, dense, moved, kv, index, peers)
                    if not peers:
                        baseline = host_slack
                    print(f"| {n} | {seq} | {kv_seq} → {gib(kv)} | {gib(index)} | {fmt} | {cuda_n:,} | "
                          f"{host_n:,} | {gib(host_n*src)} | {signed(host_slack-baseline)} | "
                          f"{signed(host_slack)} | {signed(cuda_slack)} | {min_moved:,} |")


if __name__ == "__main__":
    main()
