# T155 · Three matched official 1214 FP4 experts

User authorized only the three [T153](ista-anchor-exposure.md) matched experts under 60,000,000 bytes. Acquired **57,185,664 range-body bytes** including 56,401,920 weight/scale bytes and 783,744 header/length bytes. No other tensors or full shards. Same official revision `1589ebaad349c28fa53ee02584ff0b48c1728522` as T133. [Script](../probes/iq_source/matched.py) derives private sorted mapping from the frozen T099-first 32 ∩ T097, checks all shard keys against local pinned index and uses T126 pinned LFS sizes/digests with the [T133 range client](../probes/iq_source/get_fixture.py) (header count parameterized; default unchanged). Each shard capped at 19,849,224 bytes, 24 reserved requests total. Whole-file hashes identify linked objects, not independently computed full-shard hashes.

One-shot `umask 077; python3 -IB probes/iq_source/matched.py --authorized-t155` consumed. Offline recheck `python3 -IB probes/iq_source/matched.py` passed, as did original T133 offline check. `.scratch/T155/{0,1,2}` ordered by `matched.keys()`; 0700 directories, 0600 files. SHA256 of respective `ranges.jsonl`:

```
4a87092d5a22d8de5fb64ac92d3afd56b7e8c92ecfafcb7407fd32a09d04d287
123ea9135df471f4fdd3b6d3fdf65c320f1fceaeefbc1ca220603709ab58e235
1727e1b7e35e028023699359bfcd19ce2ad3e272dd5deadb5345dee542cf4b23
```

These are the three observed experts, not all 32. Validate decoded arithmetic and matching coordinates separately. No hardware or quality claims.
