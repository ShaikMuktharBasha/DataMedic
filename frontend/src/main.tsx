import { useEffect, useRef, useState, type DragEvent } from "react";
import { createRoot } from "react-dom/client";
import { AnimatePresence, motion, MotionConfig } from "framer-motion";
import { Activity, ArrowDownToLine, ArrowRight, CheckCircle2, ChevronRight, CircleAlert, Database, FileSpreadsheet, FileText, LayoutDashboard, Moon, PanelLeftClose, PanelLeftOpen, ScanLine, Sparkles, Sun, Table2, UploadCloud, X } from "lucide-react";
import { api, download, json, number, upload, type Action, type Dataset, type Preview } from "./api";
import { Anomalies } from "./Anomalies";
import { Cleaning, Reports } from "./Cleaning";
import { Explorer } from "./Explorer";
import { Overview } from "./Overview";
import { Brand, Busy, Button, Empty, Panel, Skeleton, Tag } from "./ui";
import "./styles.css";

const nav = [
  {name:"Overview", icon:LayoutDashboard, text:"Monitor your dataset’s health, quality issues, and unusual records."},
  {name:"Data Explorer", icon:Table2, text:"Inspect records, find issues, and understand your data at row level."},
  {name:"Anomaly Detection", icon:ScanLine, text:"Compare unsupervised models and investigate flagged records."},
  {name:"Data Cleaning", icon:Sparkles, text:"Build a cleaning plan and inspect its effects before applying changes."},
  {name:"Reports", icon:FileText, text:"Track quality improvements and export your results."}
] as const;
type Page = typeof nav[number]["name"];
type Toast = {text: string; error: boolean};

function App() {
  const [page, setPage] = useState<Page>("Overview");
  const [home, setHome] = useState(() => new URLSearchParams(location.search).get("view") === "home");
  const [data, setData] = useState<Dataset | null>(null);
  const [theme, setTheme] = useState(() => localStorage.getItem("datamedic-theme") ?? "light");
  const [collapsed, setCollapsed] = useState(false);
  const [busy, setBusy] = useState("");
  const [failure, setFailure] = useState("");
  const [toast, setToast] = useState<Toast | null>(null);
  const [plan, setPlan] = useState<Action[]>([]);
  const [preview, setPreview] = useState<Preview | null>(null);
  const [issue, setIssue] = useState("all");
  const [uploadOpen, setUploadOpen] = useState(false);
  const [dragging, setDragging] = useState(false);
  const [progress, setProgress] = useState<number | null>(null);
  const [uploadError, setUploadError] = useState("");
  const [maxBytes, setMaxBytes] = useState(5 * 1024 ** 2);
  const fileInput = useRef<HTMLInputElement>(null);
  const dialog = useRef<HTMLDialogElement>(null);
  const transaction = useRef(false);

  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    localStorage.setItem("datamedic-theme", theme);
  }, [theme]);
  useEffect(() => {
    if (uploadOpen && !dialog.current?.open) dialog.current?.showModal();
    else if (!uploadOpen && dialog.current?.open) dialog.current?.close();
  }, [uploadOpen]);
  useEffect(() => {
    if (!toast) return;
    const timer = window.setTimeout(() => setToast(null), 4600);
    return () => window.clearTimeout(timer);
  }, [toast]);
  useEffect(() => {
    api<{maxUploadBytes: number}>("/health").then(v => setMaxBytes(v.maxUploadBytes)).catch(() => {});
    if (!home) void loadSample();
    // Initialize the workspace only on the first mount.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  function navigate(next: Page) {
    setHome(false);
    if (location.search) history.replaceState(null, "", location.pathname);
    if (next !== "Data Explorer") setIssue("all");
    setPage(next);
    window.scrollTo({top:0});
  }
  function showHome() {
    history.replaceState(null, "", "?view=home");
    setHome(true);
    window.scrollTo({top:0});
  }
  function announce(text: string, error = false) { setToast({text,error}); }
  function changePlan(next: Action[]) { setPlan(next);setPreview(null); }
  function showUpload() { setUploadError("");setDragging(false);setUploadOpen(true); }
  function acceptDataset(value: Dataset) {
    setData(value);
    changePlan([]);
    setIssue("all");
    setFailure("");
    navigate("Overview");
  }
  async function execute(label: string, work: () => Promise<void>, onError?: (e: Error) => void) {
    if (transaction.current) return;
    transaction.current = true;
    setBusy(label);
    try { await work(); }
    catch (reason) {
      const e = reason instanceof Error ? reason : new Error("The request could not be completed.");
      if (e.name === "404") {setData(null);changePlan([]);setFailure(e.message);}
      onError?.(e);
      announce(e.message, true);
    } finally { transaction.current = false;setBusy(""); }
  }
  async function loadSample() {
    await execute("Loading sample dataset…", async () => {
      acceptDataset(await api<Dataset>("/sample", {method:"POST"}, data?.id));
    }, e => setFailure(e.message));
  }
  async function acceptFile(file?: File) {
    if (!file || transaction.current) return;
    if (!/\.(csv|xlsx)$/i.test(file.name)) {setUploadError("Choose a CSV or XLSX file.");return;}
    if (!file.size || file.size > maxBytes) {setUploadError(`Choose a nonempty file up to ${maxBytes / 1024**2} MB.`);return;}
    setUploadError("");
    setProgress(0);
    await execute("Profiling your dataset…", async () => {
      acceptDataset(await upload(file, data?.id, setProgress));
      setUploadOpen(false);
      announce("Dataset uploaded and analyzed.");
    }, e => setUploadError(e.message));
    setProgress(null);
  }
  function drop(e: DragEvent) {
    e.preventDefault();setDragging(false);
    if (e.dataTransfer.files.length > 1) { setUploadError("Upload one dataset at a time.");return; }
    void acceptFile(e.dataTransfer.files[0]);
  }
  function update(label: string, path: string, body: unknown, message: string, clearPlan = true) {
    if (!data) return;
    void execute(label, async () => {
      const result = await api<Omit<Dataset,"id">>(path, json(body), data.id);
      setData({...result,id:data.id});
      if (clearPlan) changePlan([]);
      announce(message);
    });
  }

  const active = nav.find(n => n.name === page)!;
  const themeButton = <Button variant="outline" size="icon" aria-label={theme === "light" ? "Switch to dark theme" : "Switch to light theme"} onClick={() => setTheme(theme === "light" ? "dark" : "light")}>{theme === "light" ? <Moon size={17}/> : <Sun size={17}/>}</Button>;
  return <MotionConfig reducedMotion="user">
    {home ? <div className="landing"><header className="landing-nav"><button className="brand-button" onClick={showHome}><Brand/></button>{themeButton}</header><main className="landing-main"><span className="metric-icon green"><Activity size={22}/></span><h1>Know what’s in your data.</h1><p>Profile a spreadsheet, find unusual records with machine learning, and clean it with a preview of every change.</p><div className="landing-actions"><Button onClick={showUpload}><UploadCloud size={18}/> Upload a dataset</Button><Button variant="outline" disabled={!!busy} onClick={() => data?.sample ? navigate("Overview") : void loadSample()}>Open sample workspace <ArrowRight size={16}/></Button>{data && !data.sample && <Button variant="ghost" onClick={() => navigate("Overview")}>Return to dataset</Button>}</div>{busy && <Busy label={busy}/>}</main></div> :
    <div className={collapsed ? "shell collapsed" : "shell"}>
      <aside className="sidebar">
        <button className="brand-button" aria-label="DataMedic home" onClick={showHome}><Brand/></button>
        <div className="side-main"><div className="nav-caption">WORKSPACE</div><nav aria-label="Workspace views">{nav.map(({name,icon:Icon}) => <button key={name} title={collapsed ? name : undefined} onClick={() => navigate(name)} aria-label={name} aria-current={page === name ? "page" : undefined} className={page === name ? "nav-item active" : "nav-item"}><Icon size={18}/><span>{name}</span></button>)}</nav></div>
        <div className="sidebar-bottom">
          <div className="sample-panel"><span className="metric-icon green"><Database size={15}/></span><strong>Sample dataset</strong><p>Explore a labeled retail dataset with injected anomalies.</p><button disabled={!!busy} onClick={() => void loadSample()}>Load sample <ArrowRight size={14}/></button></div>
          <div className="sidebar-foot"><button className="collapse-toggle" aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"} title={collapsed ? "Expand sidebar" : "Collapse sidebar"} onClick={() => setCollapsed(!collapsed)}>{collapsed ? <PanelLeftOpen size={17}/> : <PanelLeftClose size={17}/>}<span>Collapse sidebar</span></button></div>
        </div>
      </aside>
      <div className="workspace">
        <header className="topbar"><div className="breadcrumbs"><span>Workspace</span><ChevronRight size={14}/><strong>{page}</strong></div><div className="top-actions">{themeButton}<Button onClick={showUpload}><UploadCloud size={17}/> <span>Upload dataset</span></Button></div></header>
        <main className="content" id="main">
          <div className="page-title"><div><h1>{page}</h1><p>{active.text}</p></div>{data && <Tag tone="green"><span className="live-dot"/> {data.sample ? "Sample dataset" : "Active dataset"}</Tag>}</div>
          {busy && data && <div className="top-progress"><Busy label={busy}/></div>}
          {!data ? busy ? <Skeleton/> : <Panel><Empty title={failure ? "Dataset unavailable" : "Add a dataset"}>{failure || "Upload a CSV or XLSX file, or open the sample workspace."}</Empty><div className="center-buttons"><Button onClick={showUpload}><UploadCloud size={17}/> Upload dataset</Button><Button variant="outline" onClick={() => void loadSample()}>Load sample</Button></div></Panel> :
          <motion.div className="view" key={page + data.id} initial={{opacity:0,y:5}} animate={{opacity:1,y:0}} transition={{duration:.19}}>
            {page === "Overview" && <><div className="dataset-banner"><div className="dataset-emblem"><FileSpreadsheet size={22}/></div><div className="dataset-meta"><strong>{data.name}</strong><span>{number(data.profile.rows)} records <b>·</b> {data.profile.columns.length} columns</span></div>{data.sample && <Button asChild variant="outline" size="sm" className="sample-download"><a href="/api/sample/download"><ArrowDownToLine size={15}/> Download sample</a></Button>}</div><Overview data={data} open={navigate} filter={next => {setIssue(next);navigate("Data Explorer");}}/></>}
            {page === "Data Explorer" && <Explorer data={data} initialIssue={issue}/>}
            {page === "Anomaly Detection" && <Anomalies data={data} busy={!!busy} run={sensitivity => update("Running detection…","/detect",{sensitivity},"Detection complete.")} review={ids => {changePlan([...plan.filter(a => a.kind !== "remove").slice(0,59),{kind:"remove",ids}]);navigate("Data Cleaning");}}/>}
            {page === "Data Cleaning" && <Cleaning data={data} plan={plan} setPlan={changePlan} preview={preview} busy={!!busy} request={() => void execute("Preparing preview…", async () => {setPreview(await api<Preview>("/clean/preview",json({actions:plan}),data.id));})} apply={approveRemoval => update("Applying changes…","/clean/apply",{token:preview?.token,approveRemoval},"Cleaning changes applied.")} restore={op => update("Restoring data…","/clean/"+op,{},op === "reset" ? "Original dataset restored." : "Last change undone.")}/>}
            {page === "Reports" && <Reports data={data} busy={!!busy} save={kind => void execute("Creating export…",async () => {await download(kind,data.id);announce("Download started.");})}/>}
          </motion.div>}
          <footer className="main-footer"><span>DataMedic</span><a href="/docs" target="_blank" rel="noreferrer">API documentation <ArrowRight size={13}/></a></footer>
        </main>
      </div>
    </div>}
    <dialog ref={dialog} className="upload-dialog" aria-labelledby="upload-title" onCancel={e => {if (progress !== null) e.preventDefault();else setUploadOpen(false);}}>
      <div className="dialog-header"><div><h2 id="upload-title">Upload dataset</h2><p>Choose a CSV or XLSX file to profile and analyze.</p></div><Button variant="ghost" size="icon" aria-label="Close upload" disabled={progress !== null} onClick={() => setUploadOpen(false)}><X size={20}/></Button></div>
      <div className={dragging ? "drop-area dragging" : "drop-area"} onDragOver={e => {e.preventDefault();setDragging(true);}} onDragLeave={() => setDragging(false)} onDrop={drop}>
        <UploadCloud size={28}/><strong>Drag and drop your file here</strong><span>CSV or XLSX · up to {maxBytes / 1024**2} MB</span><Button variant="outline" disabled={!!busy} onClick={() => fileInput.current?.click()}>Browse files</Button><input ref={fileInput} type="file" accept=".csv,.xlsx" hidden onChange={e => {void acceptFile(e.target.files?.[0]);e.target.value = "";}}/>
      </div>
      {progress !== null && <div className="upload-progress"><progress max={1} value={progress === 1 ? undefined : progress}/><span>{progress === 1 ? "Profiling dataset and running models…" : `Uploading… ${Math.round(progress*100)}%`}</span></div>}
      {uploadError && <p className="error-text" role="alert">{uploadError}</p>}
      <p className="upload-note">Datasets are held in temporary server memory.</p>
    </dialog>
    <AnimatePresence>{toast && <motion.div className={toast.error ? "toast error" : "toast"} role={toast.error ? "alert" : "status"} initial={{opacity:0,y:8}} animate={{opacity:1,y:0}} exit={{opacity:0,y:8}}>{toast.error ? <CircleAlert size={18}/> : <CheckCircle2 size={18}/>}<span>{toast.text}</span><Button variant="ghost" size="icon" aria-label="Dismiss notification" onClick={()=>setToast(null)}><X size={15}/></Button></motion.div>}</AnimatePresence>
  </MotionConfig>;
}
createRoot(document.getElementById("root")!).render(<App/>);
