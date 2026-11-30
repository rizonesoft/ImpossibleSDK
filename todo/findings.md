# Findings

Unscheduled defects noticed while working on another section. Record each entry with `file:line` and strike it with its `DNN TNN §N` reference once scheduled via `add-todo`.

- `src/file.c` `im_write` (the temporary `<path>.<unique>.part` made with `CREATE_NEW`, closed, then renamed and on failure deleted by name): found 2026-11-30 in the review of Heliograph's contribution (time-bounded waits, `docs/reviews/contributions/heliograph-file-wait.md`, Rounds 2 to 5), and older than it. (1) A temporary file whose cleanup another program's hold refused stays, and the next write with the same unique part fails at `CREATE_NEW`. (2) Between the close and the rename the temporary file is reached by name, so a program that replaces it there gets its bytes published, or deleted. A fix needs the temporary file kept open and renamed through its handle (`SetFileInformationByHandle` with `FileRenameInfo`, outside Tier 0 today) or a staging name no other program can take; two attempts inside the contribution (removing a leftover, a name of its own per write) each brought a new defect and were withdrawn.

