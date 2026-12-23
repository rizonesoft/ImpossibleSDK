<!-- page: group="Guide" order=6 sources=tools/contribute.py reviewed=2026-12-23 -->
# Adding to the SDK from a program

What if your program needs something a second program could use? Build it in the SDK, then move your program's pin.

## How do you make the change?

`contribute.py` gives you a folder of your own with the newest SDK, so that you never work in a checkout another session may be using. Run it from your program's folder.

```sh
python3 ../SDK/tools/contribute.py start
python3 ../SDK/tools/contribute.py finish <folder>
```

Make and commit the change in the folder that `start` prints. `finish` puts it together with the newest main, builds it, makes the generated plan and the sizes in `README.md` again and runs the checks that take a moment. No test runs on your machine. Then it pushes the result to a branch of its own, where GitHub builds it and runs the whole suite. That takes about an hour and a half, so let it wait in the background, and never inside `bosun run`: there it would hold a place in your computer's queue all that time. Its own build takes a place by itself. If a job fails, `finish` stops and names what failed. When all is green, it puts the commit on main and pins your program to it.

If other code reached main in the meantime that has to do with yours, GitHub proves the two together first. That is code in a file you changed too, in a file that names one of yours, or in one that yours names. With any other code, both are built together on your machine and the sizes are brought up to date once more. Only the push itself is one at a time. Your commits reach main as they are: where main has moved, a merge puts the two together, so a review record that names a commit still leads to it. Where they do not fit, `finish` says so, and you merge `origin/main` in your folder. Your folder stays as you left it. A `finish` that was stopped goes on where it was when you run it again.

## What does a change need?

A test that fails before it and passes after it. The rest is in [Contributing](site:contributing.html).
