# For problem setters

[← Back to the README](../README.md)

A test set is only as good as the wrong solutions it rejects. Write down the verdict you expect from each solution in a `.toml` file next to them:

```toml
problem = "abc"

[solutions]
"std.cpp"    = "AC"
"brute.cpp"  = {B1 = "AC", B2 = "TLE"}                         # one verdict per batch
"greedy.cpp" = "!AC"                                           # any wrong verdict will do
"slow.py"    = {expect = ["TLE", "MLE"], language = "pypy3"}
```

## Run the check

Ask your assistant to verify the file. `vnoi_preview_solutions` first shows the account, the languages and how many real submissions it will take. `vnoi_verify_solutions` then submits each solution, reports every mismatch, and compares them side by side:

```
| Submission | Loại | Verdict | B1 | B2 | Test sai | Chậm nhất |
|---|---|---|---|---|---|---|
| 101 (std.cpp) | đúng | AC | AC | AC | 0/20 | 0.412s |
| 102 (brute.cpp) | sai | TLE | AC | TLE | 9/20 | >TL |
| 103 (greedy.cpp) | sai | AC | AC | AC | 0/20 | 0.310s |

⚠ Lời giải sai 103 (greedy.cpp) vẫn AC: cần thêm test để loại nó.
• Lời giải đúng chậm nhất dùng 0.412s / 2s (21% time limit).

| Test | 102 (brute.cpp) | 103 (greedy.cpp) |
|---|---|---|
| B1: 1-10 | AC | AC |
| B2: 1 | AC | AC |
| B2: 2-10 | TLE | AC |
```

Here the greedy solution is wrong but still gets AC, so the tests need another case. The last table shows which tests reject which wrong solution.

## Good to know

- **Every solution is a real submission.** They are sent one at a time, because VNOJ limits how many can wait in the queue.
- **It can be interrupted.** Progress is saved in a `.state.json` file next to the `.toml`, so calling it again continues where it stopped. If a reply was lost, the solution is sent again only when a minute has passed and your history shows it never arrived. Two runs of the same file can't overlap.
- **Pretests are not final.** In a contest that only runs pretests, the report says so. Call it again after the system tests to get the final result; nothing is submitted again.
- **A partial expectation is fine.** With only `{B1 = "AC"}`, the solution is checked but counted as neither correct nor wrong.
- **After changing the tests**, run it with `rerun` to submit everything again.
- **Already submitted by hand?** `vnoi_compare_submissions` makes the same comparison from submission IDs.
