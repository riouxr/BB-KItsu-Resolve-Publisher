# Kitsu Publisher for DaVinci Resolve

A DaVinci Resolve script that renders the current timeline and publishes it to [Kitsu](https://www.cg-wire.com/kitsu) in one click.

---

## Install

1. Copy `kitsu_resolve_publisher.py` to:

```
%APPDATA%\Blackmagic Design\DaVinci Resolve\Support\Fusion\Scripts\Comp\
```

2. Install dependencies into Resolve's Python. Run the script once — it will print the Python path in the console. Then in a regular command prompt:

```
C:\Users\YourName\AppData\Local\Programs\Python\Python312\python.exe -m pip install gazu requests
```

> The exact path will be shown in the Resolve console when you first run the script. Look for the `sys.path` lines — find the one ending in `site-packages` under your user profile and use the `python.exe` one level above it.

3. In Resolve: **Workspace ▸ Scripts ▸ kitsu_resolve_publisher**

---

## Requirements

- DaVinci Resolve Studio (the free version does not expose the render queue API)
- `gazu` and `requests` installed into Resolve's Python (see above)

---

## Workflow

1. Open the panel from **Workspace ▸ Scripts**
2. Sign in with your Kitsu server URL, email and password
3. Select **Project → Sequence → Shot → Task**
   - The current Resolve timeline is automatically renamed to match the selected shot
4. Choose a render preset or leave on H.264 default
5. Set the output folder
6. Optionally add a comment and change the task status
7. Click **Render & Publish** — Resolve renders the timeline, then uploads it to Kitsu

Credentials and all selections are saved and restored automatically on next launch.

---

## Notes

- Large files may cause nginx to return a 504 during upload. This is the server transcoding the video — the file was received. The script handles this and continues normally.
- Requires Resolve Studio. The free version does not support scripted rendering.
