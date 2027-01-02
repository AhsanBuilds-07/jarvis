import React, { useEffect, useRef, useState } from "react";
import {
  Battery, BookOpen, Camera, Check, Code2, Cpu, Focus, Gauge, Globe, History,
  Laptop, Leaf, MemoryStick, ShieldCheck, Square, Sun, Timer, Volume2, X, Zap,
  FolderDown, HardDrive, ChevronDown, Monitor, Music, Power, RefreshCw, VolumeX,
} from "lucide-react";

function useCountdown(deadline) {
  const [now, setNow] = useState(Date.now);
  useEffect(() => {
    if (!deadline) return;
    let id;
    function update() {
      clearInterval(id);
      setNow(Date.now());
      if (!document.hidden) id = setInterval(() => setNow(Date.now()), 1000);
    }
    update();
    document.addEventListener("visibilitychange", update);
    return () => {
      clearInterval(id);
      document.removeEventListener("visibilitychange", update);
    };
  }, [deadline]);
  return Math.max(0, Math.ceil((deadline - now) / 1000));
}

export function ModeBadge({ mode, open }) {
  const left = useCountdown(mode.until * 1000);
  return <button className="mode-badge" onClick={open}>
    <Timer />{mode.mode} mode {mode.until && Math.floor(left / 60) + ":" + String(left % 60).padStart(2, "0")}
  </button>;
}

export function ConfirmationDialog({ request, decide }) {
  const dialog = useRef();
  const left = useCountdown(request.deadline);
  useEffect(() => { dialog.current.showModal(); }, []);
  return <dialog className="review" ref={dialog} aria-label="Review laptop action"
    onCancel={e => { e.preventDefault(); decide(false); }}>
    <small><ShieldCheck />Review laptop action</small>
    <p className="hint">Check each step before allowing JARVIS to continue.</p>
    <ol>{request.actions.map((line, i) => <li key={i}>{line}</li>)}</ol>
    <div className="approval-time"><Timer />Expires in {left}s</div>
    <progress aria-label="Time left to confirm" max={request.seconds} value={left} />
    <div className="review-buttons">
      <button autoFocus onClick={() => decide(false)}>Cancel</button>
      <button disabled={!left} onClick={() => decide(true)}>Confirm action</button>
    </div>
  </dialog>;
}

function Slider({ name, min, value, muted, run, disabled, icon: Icon }) {
  const [next, set] = useState(value);
  useEffect(() => set(value), [value]);
  return <div className="level">
    <label><Icon />{name}{muted && " (muted)"}
      <output>{value == null ? "Unavailable" : next + "%"}</output>
      <input type="range" aria-label={name} min={min} max={100} value={next ?? min}
        disabled={disabled || value == null} onChange={e => set(+e.target.value)} />
    </label>
    <button title={"Apply " + name} disabled={disabled || next == null || next === value}
      onClick={() => run("Set " + name + " to " + next + " percent")}><Check /></button>
  </div>;
}

const shortcuts = [
  [BookOpen, "Study", "Start study mode"], [Code2, "Coding", "Start coding mode"],
  [Focus, "Focus", "Start focus mode"], [Laptop, "Develop", "Open my Jarvis development environment"],
  [Camera, "Screenshot", "Take a screenshot"], [Globe, "Network", "Network status"],
  [Gauge, "Top memory", "Top memory"], [History, "Recent files", "Show recent files"],
];

export function AutomationPanel({ jarvis, close }) {
  const { quality, changeQuality, stats, mode, capabilities, actions, controls, busy, online } = jarvis;
  const dialog = useRef();
  useEffect(() => {
    dialog.current.showModal();
    jarvis.requestControls();
  }, []);
  const disabled = busy || !online;
  const run = command => { close(); jarvis.run(command); };
  const info = { disabled, run };
  return <dialog className="automation" ref={dialog} onClose={close} aria-label="Laptop controls">
    <div className="chat-head"><Zap />Laptop controls
      <button title="Close controls" onClick={close}><X /></button>
    </div>
    <div className="hint">{capabilities.distro} · {capabilities.desktop} · {capabilities.session}</div>
    <div className="device-line">
      <span><MemoryStick />{stats ? (stats.available_mib / 1024).toFixed(1) + " GiB available" : "Reading RAM…"}</span>
      <span><HardDrive />{stats?.free_gib ?? "—"} GiB free</span>
    </div>
    <div className="readings">
      {[[Cpu,"CPU",stats?.cpu],[MemoryStick,"RAM",stats?.ram],[Battery,stats?.charging || "Battery",stats?.battery]]
        .map(([Icon,name,value]) => <div key={name}><Icon />{name}<b>{value == null ? "—" : value+"%"}</b></div>)}
    </div>
    <div className="settings-title">Device controls
      <button disabled={disabled || !controls} title="Refresh controls" onClick={jarvis.requestControls}><RefreshCw /></button>
    </div>
    <div className="levels">
      {controls ? <>
        <Slider {...info} name="Volume" icon={Volume2} value={controls.volume} muted={controls.muted} min={0} />
        <Slider {...info} name="Brightness" icon={Sun} value={controls.brightness} min={10} />
      </> : <div className="hint">{online ? "Reading device controls…" : "Waiting for connection…"}</div>}
    </div>
    <div className="command-strip">
      <button disabled={disabled || controls?.volume == null} onClick={() => run(controls.muted ? "Unmute volume" : "Mute volume")}>
        {controls?.muted ? <Volume2 /> : <VolumeX />}{controls?.muted ? "Unmute" : "Mute"}</button>
      <button disabled={disabled} onClick={() => run("Open Downloads")}><FolderDown />Downloads</button>
      <button disabled={disabled} onClick={() => run("Now playing")}><Music />Media</button>
      <button disabled={disabled} onClick={() => run("Lock my laptop")}><Power />Lock</button>
    </div>
    {busy && <button className="abort" onClick={jarvis.cancel}><Square />Cancel operation</button>}
    <div className="settings-title">Shortcuts
      {mode && <button disabled={disabled} onClick={() => run("End mode")}>End {mode.mode} mode</button>}
    </div>
    <div className="quick">{shortcuts.map(([Icon, title, command], i) =>
      <button key={title} disabled={disabled || (i < 4 && !!mode) || (title === "Screenshot" && !capabilities.screenshot)} onClick={() => run(command)}>
        <Icon />{title}
      </button>)}
    </div>
    <div className="settings-title">Applications · {capabilities.apps?.length || 0}</div>
    <div className="launch">{capabilities.apps?.map(name =>
      <button key={name} disabled={disabled} onClick={() => run("Open " + name)}>{name}</button>)}</div>
    <div className="settings-title">Performance
      <button disabled={disabled} onClick={() => run("Unload model")}>Unload model</button>
    </div>
    <div className="profiles">{["Eco", "Balanced", "High"].map((name, i) =>
      <button key={name} disabled={disabled} aria-pressed={name === quality} onClick={() => changeQuality(name)}>
        {!i && <Leaf />}{name} · {[15,30,60][i]}
      </button>)}</div>
    <div className="hint">{quality === "Eco"
      ? "Low power · 1.7B model, 2048 tokens and slower metrics."
      : "Target frames per second. The core slows down during AI replies."}</div>
    <details className="device-details">
      <summary><Monitor />Desktop support<ChevronDown /></summary>
      <dl>
        {[
          ["Browser", capabilities.default_browser], ["File manager", capabilities.default_manager],
          ["Terminal", capabilities.default_terminal], ["Audio", capabilities.audio],
          ["Brightness", capabilities.brightness], ["Media", capabilities.media],
          ["Capture", capabilities.screenshot ? "Interactive portal" : "Needs portal and python3-gi"],
        ].map(([name, value]) => <div key={name}><dt>{name}</dt><dd>{value || "Not detected"}</dd></div>)}
      </dl>
      <div className="hint">Detected tools may still require desktop permissions. See README for setup.</div>
    </details>
    <div className="settings-title">Recent actions</div>
    {!actions.length && <div className="hint">No laptop actions in this chat.</div>}
    {actions.map((item, i) => <div className="action-log" key={i}>
      {item.ok ? <Check /> : <X />}<div>{item.label}<div className="hint">{item.detail}</div></div>
    </div>)}
  </dialog>;
}
