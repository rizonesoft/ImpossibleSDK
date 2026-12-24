# Changelog

No version has been released. What `main` has so far:

- The kit: start-up, memory, text, files, console, one window.
- Tiers 0 to 6 and the import check.
- The pinned toolchain, on Windows and in WSL, and proofs on Windows.
- Impossible UI: WinUI's theme values, the drawing core and the button, compared with real WinUI.
- New programs (`new_app.py`), building them with a pinned SDK (`app_build.py`) and contributing from them (`contribute.py`).
- The identity.
- The documentation at sdk.impossibleos.co, made from the code.
- Sound out: a player that calls the program for samples (`impossible/sound.h`), a mixer and a rate changer (`parts/mix`).
- `im_window_paint_now` paints what a program has asked for at once, so that an answer shows before slow work such as saving (D07 T01 §47).
