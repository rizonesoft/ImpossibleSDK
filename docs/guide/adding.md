<!-- page: group="Guide" order=6 sources=tools/contribute.py reviewed=2026-12-22 -->
# Adding to the SDK from a program

What if your program needs something a second program could use? Build it in the SDK, then move your program's pin.

## How do you make the change?

`contribute.py` gives you a folder of your own with the newest SDK, so that you never work in a checkout another session may be using. Run it from your program's folder.

```sh
python3 ../SDK/tools/contribute.py start
python3 ../SDK/tools/contribute.py finish <folder>
```

Make and commit the change in the folder that `start` prints. `finish` brings it onto the newest main, builds it, brings the sizes in `README.md` up to date and runs the checks that take a moment. Then it pushes the result to a branch of its own, where GitHub builds it and runs the whole suite. That takes about an hour and a half, so let it wait in the background. If a job fails, `finish` stops and names what failed. When all is green, it puts the commit on main and pins your program to it.

If other code reached main in the meantime, both are built together and the quick tests that either touches run first. Your folder stays as you left it. A `finish` that was stopped goes on where it was when you run it again.

## What does a change need?

A test that fails before it and passes after it. The rest is in [Contributing](site:contributing.html).
