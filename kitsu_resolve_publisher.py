"""
Kitsu Publisher for DaVinci Resolve
=====================================
Renders the current timeline and publishes to Kitsu.

Install
-------
Copy to:
  Windows: %APPDATA%\\Blackmagic Design\\DaVinci Resolve\\Support\\Fusion\\Scripts\\Comp\\
  macOS:   ~/Library/Application Support/Blackmagic Design/DaVinci Resolve/Fusion/Scripts/Comp/

Run from Resolve: Workspace > Scripts > kitsu_resolve_publisher
"""

import sys, os, json, re, time

print("[kitsu] Python:", sys.version)
print("[kitsu] sys.executable:", sys.executable)
print("[kitsu] sys.path:")
for p in sys.path:
    print("  ", p)

# Try to install gazu using fuscript itself calling pip
import subprocess
pip_result = subprocess.run(
    [sys.executable, "-m", "pip", "install", "gazu", "requests"],
    capture_output=True, text=True
)
print("[pip stdout]", pip_result.stdout)
print("[pip stderr]", pip_result.stderr)
print("[pip returncode]", pip_result.returncode)

import gazu
print("[kitsu] gazu version:", gazu.__version__)
print("[kitsu] gazu file:", gazu.__file__)

import requests
print("[kitsu] requests version:", requests.__version__)

# ── Settings ──────────────────────────────────────────────────────────────────
SETTINGS_FILE = os.path.join(os.path.expanduser("~"), ".kitsu_resolve.json")

def load_settings():
    try:
        with open(SETTINGS_FILE) as f: return json.load(f)
    except Exception: return {}

def save_settings(d):
    try:
        with open(SETTINGS_FILE,"w") as f: json.dump(d, f, indent=2)
    except Exception as e: print(f"[settings] {e}")

# ── Kitsu client (from kitsu_publisher.py) ────────────────────────────────────
class KitsuClient:
    def __init__(self, server_url):
        import gazu
        self.gazu = gazu
        self.base = server_url.rstrip("/")
        gazu.set_host(f"{self.base}/api")

    def login(self, email, password):
        return self.gazu.log_in(email, password)

    def get_projects(self):
        return self.gazu.project.all_open_projects()

    def get_sequences(self, project_id):
        return self.gazu.shot.all_sequences_for_project({"id": project_id})

    def get_shots(self, sequence_id):
        return self.gazu.shot.all_shots_for_sequence({"id": sequence_id})

    def get_task_types(self):
        return self.gazu.task.all_task_types()

    def get_shot_tasks(self, shot_id):
        return self.gazu.task.all_tasks_for_shot({"id": shot_id})

    def get_task_statuses(self):
        return self.gazu.task.all_task_statuses()

    def upload_preview_with_status(self, task_id, file_path, comment, task_status_id, log=print):
        import mimetypes, time as _time
        t0 = _time.time()
        def T(): return "%.1fs" % (_time.time()-t0)

        task        = {"id": task_id, "type": "Task"}
        task_status = {"id": task_status_id} if task_status_id else None
        if task_status is None:
            task_data   = self.gazu.task.get_task(task_id)
            task_status = {"id": task_data["task_status_id"]}

        log("[publish] posting comment...")
        comment_obj = self.gazu.task.add_comment(task, task_status, comment=comment or "")
        log(f"[publish] comment posted ({T()})")

        log("[publish] creating preview record...")
        preview_obj = self.gazu.raw.post(
            "actions/tasks/%s/comments/%s/add-preview" % (task_id, comment_obj["id"]), {})
        log(f"[publish] preview record created ({T()})")

        mime_type, _ = mimetypes.guess_type(file_path)
        mime_type = mime_type or "application/octet-stream"
        url = "%s/pictures/preview-files/%s" % (self.gazu.client.get_host(), preview_obj["id"])
        auth = self.gazu.client.default_client.tokens.get("access_token","")

        log(f"[publish] uploading {os.path.getsize(file_path)//1024//1024}MB ...")
        try:
            with open(file_path,"rb") as fh:
                resp = requests.post(url,
                    headers={"Authorization": "Bearer "+auth},
                    files={"file": (os.path.basename(file_path), fh, mime_type)},
                    stream=True, timeout=(10,3600))
            log(f"[publish] upload done  status={resp.status_code} ({T()})")
            if resp.status_code not in (200,201):
                raise RuntimeError("Upload failed: HTTP %d" % resp.status_code)
            preview_obj = resp.json()
        except Exception as e:
            es = str(e)
            if "504" in es or "JSONDecodeError" in es or "Expecting value" in es:
                log("[publish] nginx 504 — file likely received, continuing")
            else:
                raise

        if preview_obj and preview_obj.get("id"):
            try:
                self.gazu.task.set_main_preview(preview_obj)
                log(f"[publish] main preview set ({T()})")
            except Exception as e:
                log(f"[publish] set_main_preview: {e} (non-fatal)")

        log(f"[publish] done  total={T()}")
        return {"comment": comment_obj, "preview": preview_obj}

# ── Resolve helpers ───────────────────────────────────────────────────────────
def get_resolve():
    return bmd.scriptapp("Resolve")  # noqa: F821  bmd injected by Resolve

def get_current_project():
    return get_resolve().GetProjectManager().GetCurrentProject()

def sanitize(name):
    return re.sub(r'[^\w\-_. ]','_', name).strip()

def setup_render_job(project, folder, preset_name=None):
    tl = project.GetCurrentTimeline()
    if not tl: raise RuntimeError("No active timeline.")
    name = sanitize(tl.GetName())
    if preset_name:
        project.LoadRenderPreset(preset_name)
    else:
        project.SetCurrentRenderFormatAndCodec("mp4","H264")
    project.SetRenderSettings({
        "SelectAllFrames": True,
        "TargetDir": folder,
        "CustomName": name,
        "UniqueFilenameStyle": 0,
    })
    job_id = project.AddRenderJob()
    if not job_id: raise RuntimeError("Failed to add render job.")
    return job_id, os.path.join(folder, name+".mp4")

def wait_for_render(project, job_id, log=print):
    project.StartRendering(job_id)
    while project.IsRenderingInProgress():
        st  = project.GetRenderJobStatus(job_id)
        pct = st.get("CompletionPercentage",0)
        log(f"[render] {pct:.0f}%")
        time.sleep(1.5)
    st = project.GetRenderJobStatus(job_id)
    if st.get("JobStatus") != "Complete":
        raise RuntimeError("Render failed: "+st.get("JobStatus","unknown"))

# ── Main ──────────────────────────────────────────────────────────────────────
def main():
    resolve = get_resolve()
    if not resolve:
        print("ERROR: run from inside Resolve  Workspace > Scripts"); return

    fusion = resolve.Fusion()
    ui     = fusion.UIManager
    disp   = bmd.UIDispatcher(ui)  # noqa: F821

    s = load_settings()

    state = {
        "client":     None,
        "projects":   [], "sequences": [], "shots": [],
        "task_types": [], "shot_tasks": [], "statuses": [],
        "folder":     s.get("render_folder", os.path.expanduser("~")),
    }

    win = disp.AddWindow(
        {"ID":"KitsuWin","WindowTitle":"Kitsu Publisher","Geometry":[120,120,440,760]},
        [ui.VGroup({"Spacing":5},[
            ui.Label({"Text":"SERVER","StyleSheet":"color:#6e7a9a;font-size:10px;font-weight:bold;"}),
            ui.LineEdit({"ID":"Server","Text":s.get("server",""),"PlaceholderText":"http://192.168.x.x"}),
            ui.Label({"Text":"EMAIL","StyleSheet":"color:#6e7a9a;font-size:10px;font-weight:bold;"}),
            ui.LineEdit({"ID":"Email","Text":s.get("email",""),"PlaceholderText":"artist@studio.com"}),
            ui.Label({"Text":"PASSWORD","StyleSheet":"color:#6e7a9a;font-size:10px;font-weight:bold;"}),
            ui.LineEdit({"ID":"Pwd","EchoMode":"Password","Text":s.get("password",""),"PlaceholderText":"password"}),
            ui.Button({"ID":"LoginBtn","Text":"Sign in",
                "StyleSheet":"background:#3a6ff7;color:#fff;font-weight:bold;padding:7px;border-radius:4px;"}),
            ui.Label({"ID":"StatusLbl","Text":"","WordWrap":True,"StyleSheet":"color:#e05a6a;font-size:11px;"}),
            ui.Label({"Text":"PROJECT","StyleSheet":"color:#6e7a9a;font-size:10px;font-weight:bold;"}),
            ui.ComboBox({"ID":"Project","Enabled":False}),
            ui.Label({"Text":"SEQUENCE","StyleSheet":"color:#6e7a9a;font-size:10px;font-weight:bold;"}),
            ui.ComboBox({"ID":"Seq","Enabled":False}),
            ui.Label({"Text":"SHOT","StyleSheet":"color:#6e7a9a;font-size:10px;font-weight:bold;"}),
            ui.ComboBox({"ID":"Shot","Enabled":False}),
            ui.Label({"Text":"TASK","StyleSheet":"color:#6e7a9a;font-size:10px;font-weight:bold;"}),
            ui.ComboBox({"ID":"Task","Enabled":False}),
            ui.Label({"Text":"STATUS","StyleSheet":"color:#6e7a9a;font-size:10px;font-weight:bold;"}),
            ui.ComboBox({"ID":"TaskStatus","Enabled":False}),
            ui.Label({"Text":"RENDER PRESET","StyleSheet":"color:#6e7a9a;font-size:10px;font-weight:bold;"}),
            ui.ComboBox({"ID":"Preset"}),
            ui.Label({"Text":"OUTPUT FOLDER","StyleSheet":"color:#6e7a9a;font-size:10px;font-weight:bold;"}),
            ui.HGroup({"Spacing":4},[
                ui.LineEdit({"ID":"Folder","Text":state["folder"],"Weight":1}),
                ui.Button({"ID":"Browse","Text":"...","FixedWidth":28}),
            ]),
            ui.Label({"Text":"COMMENT","StyleSheet":"color:#6e7a9a;font-size:10px;font-weight:bold;"}),
            ui.TextEdit({"ID":"Comment","MinimumSize":[0,50]}),
            ui.Button({"ID":"PublishBtn","Text":"Render & Publish to Kitsu","Enabled":False,
                "StyleSheet":"background:#3a6ff7;color:#fff;font-weight:bold;font-size:13px;padding:10px;border-radius:5px;"}),
            ui.TextEdit({"ID":"Log","ReadOnly":True,"MinimumSize":[0,100],
                "StyleSheet":"background:#111318;color:#7a8aaa;font-family:monospace;font-size:11px;"}),
        ])]
    )

    itm = win.GetItems()

    def log(msg):
        print(msg)
        cur = itm["Log"].PlainText
        itm["Log"].PlainText = (cur + "\n" + msg).lstrip("\n")

    def setstatus(msg, ok=False):
        itm["StatusLbl"].Text = msg
        itm["StatusLbl"].StyleSheet = (
            "color:#4fbb6a;font-size:11px;" if ok else "color:#e05a6a;font-size:11px;")

    def update_btn():
        itm["PublishBtn"].Enabled = bool(
            state["client"]
            and itm["Project"].CurrentIndex > 0
            and itm["Seq"].CurrentIndex > 0
            and itm["Shot"].CurrentIndex > 0
            and itm["Task"].CurrentIndex > 0)

    def fill(cb_id, lst, key="name", placeholder="select"):
        cb = itm[cb_id]
        cb.Clear(); cb.AddItem(placeholder)
        for x in lst: cb.AddItem(x[key])
        cb.Enabled = bool(lst)

    def pick(cb_id, lst):
        idx = itm[cb_id].CurrentIndex - 1
        return lst[idx] if 0 <= idx < len(lst) else None

    def restore(cb_id, lst, saved_id):
        for i, x in enumerate(lst):
            if x.get("id") == saved_id:
                itm[cb_id].CurrentIndex = i + 1; return True
        return False

    def presets():
        try: p = get_current_project().GetRenderPresetList() or []
        except Exception: p = []
        itm["Preset"].Clear(); itm["Preset"].AddItem("H.264 default")
        for x in p: itm["Preset"].AddItem(x)
    presets()

    # ── All calls are synchronous — no threads ────────────────────────────────

    def do_login():
        server = itm["Server"].Text.strip()
        email  = itm["Email"].Text.strip()
        pwd    = itm["Pwd"].Text.strip()
        log(f"[login] server={server!r}  email={email!r}  pwd={'*'*len(pwd)}")
        if not all([server, email, pwd]):
            setstatus("Fill in all fields."); return
        setstatus("Signing in...")
        log("[login] creating KitsuClient...")
        try:
            c = KitsuClient(server)
            log(f"[login] gazu host set to {c.base}/api")
            log("[login] calling gazu.log_in...")
            c.login(email, pwd)
            log("[login] gazu.log_in returned OK")
        except Exception as e:
            import traceback
            setstatus("Login failed: " + str(e))
            log("[login error] " + str(e))
            log("[login traceback] " + traceback.format_exc()); return
        state["client"] = c
        setstatus("Connected", ok=True)
        log("[kitsu] logged in")
        sv = load_settings()
        sv.update({"server": server, "email": email, "password": pwd})
        save_settings(sv)
        _load_initial()

    def _load_initial():
        c = state["client"]
        log("[kitsu] loading projects...")
        try:
            state["projects"]   = c.get_projects()
            state["task_types"] = c.get_task_types()
            state["statuses"]   = c.get_task_statuses()
        except Exception as e:
            log("[kitsu] error: " + str(e)); return
        fill("Project",    state["projects"],  placeholder="select project")
        fill("TaskStatus", state["statuses"],  placeholder="no change")
        itm["TaskStatus"].Enabled = True
        for i, x in enumerate(state["statuses"]):
            if x.get("short_name","").upper() in ("WFA","WAITING FOR APPROVAL"):
                itm["TaskStatus"].CurrentIndex = i + 1; break
        sv = load_settings()
        if restore("Project", state["projects"], sv.get("last_project")):
            _load_seqs(auto=True)
        log(f"[kitsu] {len(state['projects'])} project(s)")

    def _load_seqs(auto=False):
        proj = pick("Project", state["projects"])
        if not proj: return
        sv = load_settings(); sv["last_project"] = proj["id"]; save_settings(sv)
        log("[kitsu] loading sequences...")
        try:
            state["sequences"] = state["client"].get_sequences(proj["id"])
        except Exception as e:
            log("[kitsu] error: " + str(e)); return
        fill("Seq", state["sequences"], placeholder="select sequence")
        sv2 = load_settings()
        if restore("Seq", state["sequences"], sv2.get("last_sequence")):
            _load_shots(auto=True)

    def _load_shots(auto=False):
        seq = pick("Seq", state["sequences"])
        if not seq: return
        sv = load_settings(); sv["last_sequence"] = seq["id"]; save_settings(sv)
        log("[kitsu] loading shots...")
        try:
            state["shots"] = state["client"].get_shots(seq["id"])
        except Exception as e:
            log("[kitsu] error: " + str(e)); return
        fill("Shot", state["shots"], placeholder="select shot")
        sv2 = load_settings()
        if restore("Shot", state["shots"], sv2.get("last_shot")):
            _load_tasks(auto=True)

    def _load_tasks(auto=False):
        shot = pick("Shot", state["shots"])
        if not shot: return
        sv = load_settings(); sv["last_shot"] = shot["id"]; save_settings(sv)
        if not auto:
            try:
                tl = get_current_project().GetCurrentTimeline()
                if tl: tl.SetName(shot["name"]); log(f"[resolve] timeline -> {shot['name']}")
            except Exception as e: log(f"[resolve] rename: {e}")
        log("[kitsu] loading tasks...")
        try:
            state["shot_tasks"] = state["client"].get_shot_tasks(shot["id"])
        except Exception as e:
            log("[kitsu] error: " + str(e)); return
        itm["Task"].Clear()
        tasks = state["shot_tasks"]
        if not tasks: itm["Task"].AddItem("no tasks"); return
        itm["Task"].AddItem("select task")
        tt = {t["id"]: t["name"] for t in state["task_types"]}
        for t in tasks: itm["Task"].AddItem(tt.get(t.get("task_type_id"), "?"))
        itm["Task"].Enabled = True
        restore("Task", tasks, load_settings().get("last_task"))
        update_btn()

    def do_publish():
        task   = pick("Task",       state["shot_tasks"])
        status = pick("TaskStatus", state["statuses"])
        folder = itm["Folder"].Text.strip()
        comment = itm["Comment"].PlainText.strip()
        pi     = itm["Preset"].CurrentIndex
        preset = itm["Preset"].GetItem(pi) if pi > 0 else None
        if not task or not folder: log("[error] missing task or folder"); return
        os.makedirs(folder, exist_ok=True)
        sv = load_settings(); sv["render_folder"] = folder
        sv["last_task"] = task["id"]; save_settings(sv)
        itm["PublishBtn"].Enabled = False
        project = get_current_project()
        try:
            log(f"[resolve] render  preset={preset or 'H.264'}  folder={folder}")
            job_id, out_file = setup_render_job(project, folder, preset)
            wait_for_render(project, job_id, log=log)
            actual = None
            base = os.path.splitext(out_file)[0]
            for c in [out_file, base+"_1.mp4"]:
                if os.path.exists(c): actual = c; break
            if not actual:
                tl_name = sanitize(project.GetCurrentTimeline().GetName())
                for fn in sorted(os.listdir(folder), reverse=True):
                    if fn.startswith(tl_name) and fn.endswith(".mp4"):
                        actual = os.path.join(folder, fn); break
            if not actual: raise RuntimeError("Rendered file not found near: " + out_file)
            log(f"[resolve] file={actual}")
            state["client"].upload_preview_with_status(
                task["id"], actual, comment,
                status["id"] if status else None, log=log)
            log("[kitsu] published!")
        except Exception as e:
            log("[error] " + str(e))
        itm["PublishBtn"].Enabled = True

    def on_close(ev): disp.ExitLoop()

    def on_click(ev):
        w = ev["who"]
        if   w == "LoginBtn":   do_login()
        elif w == "PublishBtn": do_publish()
        elif w == "Browse":
            d = fusion.RequestDir(state["folder"])
            if d: itm["Folder"].Text = str(d); state["folder"] = str(d)

    def on_combo(ev):
        w = ev["who"]
        if   w == "Project": _load_seqs()
        elif w == "Seq":     _load_shots()
        elif w == "Shot":    _load_tasks()
        elif w == "Task":
            t = pick("Task", state["shot_tasks"])
            if t:
                sv = load_settings(); sv["last_task"] = t["id"]; save_settings(sv)
            update_btn()

    win.On.KitsuWin.Close              = on_close
    win.On.LoginBtn.Clicked            = on_click
    win.On.PublishBtn.Clicked          = on_click
    win.On.Browse.Clicked              = on_click
    win.On.Project.CurrentIndexChanged = on_combo
    win.On.Seq.CurrentIndexChanged     = on_combo
    win.On.Shot.CurrentIndexChanged    = on_combo
    win.On.Task.CurrentIndexChanged    = on_combo

    if s.get("server") and s.get("email") and s.get("password"):
        log("[kitsu] auto-signing in...")
        do_login()

    win.Show()
    disp.RunLoop()
    win.Hide()


if __name__ == "__main__":
    main()
