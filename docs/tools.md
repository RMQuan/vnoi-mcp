# Tool reference

[← Back to the README](../README.md)

## Read

These work without logging in, as long as the page is public.

| Tool | What it does |
|---|---|
| `vnoi_search_problems` | Finds problems by name, code, topic, source and points; optionally only those with an editorial or that you haven't solved |
| `vnoi_list_contests` | Lists running, upcoming and finished contests, filtered by name or tag |
| `vnoi_list_problems` | Lists the problems of a contest with their limits and points, which ones you have solved, and the organisers' announcements |
| `vnoi_get_ranking` | Returns the ranking of a contest and where you stand in it, see [Rankings](#rankings) |
| `vnoi_get_problem` | Returns the full statement as Markdown: limits, I/O files, formulas, samples, image links. PDF statements are read too, see [PDF statements](#pdf-statements) |
| `vnoi_view_images` | Shows the drawings of a statement, or the pages of a PDF statement, as images |
| `vnoi_get_samples` | Returns the samples exactly as written (in PDFs, spacing may differ), or saves them as `.in` and `.out` files so your code can be tested before submitting |
| `vnoi_get_editorial` | Returns the editorial |
| `vnoi_problem_submissions` | Lists everyone's submissions to a problem, filtered by verdict or language |

## Submit and review

| Tool | What it does |
|---|---|
| `vnoi_login` | Opens your default browser so you can log in |
| `vnoi_check_login` | Shows which account is logged in |
| `vnoi_submit` | Submits a file or pasted code, waits up to 45 seconds, and returns the result |
| `vnoi_get_result` | Returns a result, partial results while judging, or the details of one test |
| `vnoi_my_submissions` | Lists your submissions, filtered by problem, verdict or language |
| `vnoi_get_source` | Returns the source code of a submission |
| `vnoi_abort_submission` | Stops one of your submissions that is still being judged |

### Reading a result

Runs of accepted or skipped tests are merged to keep a result short:

```
Submission 1234567: WA | 40/100 điểm | sai đầu tiên: batch 2, test 6 (WA)
abc | C++17 | Dec. 24, 2026, 5:34 p.m.
Batch #1 (40/40 điểm)
  Test 1-12: AC | tối đa 0.012s | tối đa 2.31 MB
Batch #2 (0/60 điểm)
  Test 1-5: AC | tối đa 0.041s | tối đa 4.18 MB
  Test 6: WA | 0.043s | 4.18 MB
  Test 7-30: SC (bỏ qua)
```

| In the result | Meaning |
|---|---|
| `sai đầu tiên` | The first failing test |
| `tối đa` | The slowest time and highest memory use in that run of tests |
| `SC (bỏ qua)` | Skipped, because an earlier test had already failed |
| `(VNOI tính 0.000/500.000)` | The points VNOI awards, shown when they differ from the points of the tests |
| `(mới chấm pretest)` | Only the pretests have run, so the result can still change |

If VNOI lets your account see the test data, the input, answer and output of the first failing test follow. Judge feedback and compiler warnings are included when they help.

### Languages

Pass a short name, the name shown on VNOI, or its ID. If you leave it out, the file extension decides, and pasted code is treated as C++17.

| Name | ID | | Name | ID |
|---|---|---|---|---|
| `cpp17` | 4 | | `python3` | 9 |
| `cpp20` | 14 | | `pypy3` | 17 |
| `cpp23` | 23 | | `java` | 18 |
| `c` | 5 | | `rust` | 22 |

## Contests

| Tool | What it does |
|---|---|
| `vnoi_join_contest` | Joins a finished contest virtually, or a running one as its author or tester |
| `vnoi_leave_contest` | Leaves the current contest |

See [Contest rules](../README.md#contest-rules) for what is blocked and why.

## Check a test set

| Tool | What it does |
|---|---|
| `vnoi_preview_solutions` | Shows what the check below would do, without submitting |
| `vnoi_verify_solutions` | Submits every solution and compares its verdict with the one you expect |
| `vnoi_compare_submissions` | Compares submissions that already exist, by ID |

See [For problem setters](problem-setters.md) for a full example.

## Rankings

`vnoi_get_ranking` shows the top of the table, you with the people right around you, anyone you name, and how many people solved each problem.

```
Bảng xếp hạng vnoicup25_r1 lúc 1:03:00 / 3:20:00 của lượt thi ảo: 1959 người thi thật và bạn, điểm của ai cũng tính tới đúng thời điểm này

1. huyhau6a2 | 6000 điểm | 1:00:45 | 1: 500 (0:24:51) | 2: 1250 (0:24:56) | 3: 1500 (0:33:38) | 5: 2750 (1:00:45)
...
22. you (BẠN) | 3250 điểm | 0:49:15 | 1: 500 (0:25:06) | 2: 1250 (0:29:25) | 3: 1500 (0:39:15, sai 2 lần)
```

- **In a virtual contest**, everyone is scored up to the minute you have reached, so the comparison is fair. VNOI only provides the data for this once the original contest is over and its ranking is public.
- **After a virtual contest**, it tells you which place that run would have earned.
- **In a running contest**, you see what the website shows you. If the organisers hide or freeze the ranking, the reply says so.
- Teams that competed on site, as in ICPC regionals, are included.

## PDF statements

Many VNOI problems, such as those from Free Contest, ICPC and the student olympiad, are only a PDF. The tool rebuilds the text from where each character sits on the page, because plain text extraction turns `10^9` into `109` and mixes up the two columns of a sample table.

- Exponents and indices come out as `10^9` and `a_i`, fractions as `(a/b)`, and tables as Markdown.
- If one file holds a whole contest, you get only the part for your problem. If the tool can't tell which part that is, it returns everything and no samples.
- `�` marks a symbol the file itself doesn't identify, common in PDFs made by Word. The assistant is told not to guess but to look at the page.
- `vnoi_view_images` returns the pages themselves as images, so the assistant can see drawings, scans and those formulas. It picks the pages of your problem and sends up to 5 at a time.

## Drawings

`vnoi_view_images` also sends the drawings of an ordinary statement, and `vnoi_get_problem` says when there are any. In a PDF statement that has extra pictures next to the file, they are numbered after its last page.

It needs a client and a model that accept images, and images use more tokens than text. Pictures stored outside VNOI's own sites, such as on Imgur, are returned as a link.

## Prompts

Clients that support MCP prompts also get `giai_bai` (solve a problem step by step) and `kiem_tra_de` (review a problem as a tester).
