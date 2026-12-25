<!-- page: group="Guide" order=6 sources=tools/contribute.py reviewed=2026-12-25 -->
# Adding to the SDK from a program

What if your program needs something a second program could use? Build it in the SDK, then move your program's pin.

## How do you make the change?

`contribute.py` gives you a folder of your own with the newest SDK, so that you never work in a checkout another session may be using. Run it from your program's folder.

```sh
python3 ../SDK/tools/contribute.py start
python3 ../SDK/tools/contribute.py finish <folder>
```

Make and commit the change in the folder that `start` prints. `finish` puts it together with the newest main, builds it, makes the generated plan and the sizes in `README.md` again and runs the checks that take a moment. No test runs on your machine. Then it pushes the result to a branch of its own, where GitHub builds it and runs the whole suite. That takes about half an hour once GitHub has machines free, so let it wait in the background, and never inside `bosun run`: there it would hold a place in your computer's queue all that time. Its own build takes a place by itself. If a job fails, `finish` stops and names what failed. When all is green, it puts the commit on main and pins your program to it.

Is another contribution being proven that has to do with yours? Then they stand in line. That is one that changes a file you changed too, a file that names one of yours, or one that yours names (by its path, or by its bare name where only one file has it). `finish` builds yours on top of the last such one, so each needs one proof, and yours goes to main right after it. Only when the other one fails, or was stopped and not started again for ten minutes, is yours proven once more without it. A failure of the two together is told to you once the other one is on main, because until then it may be the other one's fault.

Do you push to main yourself? `python3 tools/contribute.py waiting` prints the line, and ends with 1 when your unpushed commits have to do with a contribution in it: your push would send that one back to a second proof. It ends with 2 when it cannot tell, because GitHub does not answer for example: try again before you push.

If other code reached main in the meantime that has to do with yours, GitHub proves the two together first. With any other code, both are built together on your machine and the sizes are brought up to date once more. The push is one at a time, and so is what a moment before it decides whether the push fits; nobody waits while another one builds or asks GitHub for the newest `main`. Your commits reach main as they are: where main has moved, a merge puts the two together, so a review record that names a commit still leads to it. Where they do not fit, `finish` says so, and you merge `origin/main` in your folder. Your folder stays as you left it. A `finish` that was stopped goes on where it was when you run it again.

## What does a change need?

A test that fails before it and passes after it. The rest is in [Contributing](site:contributing.html).
