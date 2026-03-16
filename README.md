# Kitsu Publisher for DaVinci Resolve

A DaVinci Resolve script that renders the current timeline and publishes it to [Kitsu](https://www.cg-wire.com/kitsu) in one click — with full shot browsing, project creation, and smart path management.

---

## Install

1. Copy `kitsu_resolve_publisher_v4.py` to:

```
%APPDATA%\Blackmagic Design\DaVinci Resolve\Support\Fusion\Scripts\Comp\
```

2. Dependencies (`gazu` and `requests`) are installed automatically on first run.

3. In Resolve: **Workspace ▸ Scripts ▸ kitsu_resolve_publisher_v4**

---

## Requirements

- DaVinci Resolve Studio (the free version does not expose the render queue API)
- Internet access to your Kitsu server

---

## Workflows

### Workflow A — Fresh shot (create a new Resolve project)

1. Run the script from **Workspace ▸ Scripts**
2. Sign in with your Kitsu server URL, email and password *(saved automatically)*
3. Click **Browse Shot & Create Project**
4. Pick a Kitsu **Project → Sequence → Shot**
5. A new Resolve project is created and opened, named:
   ```
   KitsuProject_Sequence_Shot_v001
   ```
   *(auto-increments to v002, v003 … if that name already exists)*
6. Edit / grade your timeline
7. Set the **Render Root Path** (e.g. `D:/MyProject/2DRenders`)
8. Pick a **Task** and **Status**, add an optional comment
9. Click **Render & Publish to Kitsu**

The rendered file is saved to:
```
<Render Root>/<Sequence>/<Shot>/v001/KitsuProject_Sequence_Shot_v001.mp4
```

---

### Workflow B — Assign shot to an existing Resolve project

Use this when you already have a Resolve project you've been working in and want to link it to a Kitsu shot.

1. Click **Assign Shot to Existing Project**
2. Pick the Resolve project you want to copy from the dropdown
3. Pick the matching Kitsu **Project → Sequence → Shot**
4. The plugin **copies** the chosen project to a new one named `proj_seq_shot_v001`  
   *(the original project is left completely untouched)*
5. Continue from step 6 of Workflow A

---

### Workflow C — Re-open a previously published project

1. Open the Resolve project *(already named `proj_seq_shot_vNNN`)*
2. Run the script — it detects the name and **restores the full Kitsu context automatically**
3. Go straight to **Render & Publish** — the version auto-increments

---

## Render Path Structure

```
<Render Root>/
  <Sequence>/
    <Shot>/
      v001/
        KitsuProject_Sequence_Shot_v001.mp4
      v002/
        KitsuProject_Sequence_Shot_v002.mp4
```

Folders are created automatically. The live path preview in the UI shows exactly where the file will land before you hit Render.

---

## Notes

- **Project copy** uses Resolve's Export (.drp) → Import mechanism. The source project is never modified or deleted.
- **Auto-detect** runs on every login. If the currently open Resolve project matches the `proj_seq_shot_vNNN` naming convention, the Kitsu context (project, sequence, shot, tasks) is restored with no manual selection needed.
- **Large file uploads** may cause nginx to return a 504. This is the server transcoding the video — the file was received. The script handles this gracefully and continues.
- Requires **Resolve Studio**. The free version does not support scripted rendering.
