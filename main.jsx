import React, { useState, useRef, useEffect } from "react";
import { createRoot } from "react-dom/client";
import {
  Pause,
  Zap,
  Play,
  CircleHelp,
  ClipboardCheck,
  AudioLines,
  ArrowUp,
  Activity,
  Cpu,
  MemoryStick,
  HardDrive,
  Plus,
  Check,
  X,
  ListChecks,
  Volume2,
  VolumeX,
  Mic,
  Square,
  SlidersHorizontal,
} from "lucide-react";
import "./styles.css";

import Core from "./Core";
import VoicePanel, { LiveVoice } from "./VoicePanel";
import "@fontsource/space-grotesk/latin-400.css";
import "@fontsource/space-grotesk/latin-500.css";
import "@fontsource/space-grotesk/latin-600.css";
import "@fontsource/ibm-plex-mono/latin-400.css";
import { AutomationPanel, ConfirmationDialog, ModeBadge } from "./AutomationPanel";
import Settings from "./Settings";
import useJarvis from "./useJarvis";
const Chat = React.lazy(() => import("./Chat"));

const labels = {
  acting: "Running local action…", review: "Waiting for approval…", permission: "Waiting for microphone permission…", listening: "Listening…",
  understanding: "Understanding…", thinking: "Thinking…", generating: "Generating…", speaking: "Speaking…",
};
function Clock() {
  const [now, time] = useState(new Date());
  useEffect(() => {
    let timer;
    function sync() {
      clearInterval(timer);
      if (document.hidden) return;
      time(new Date());
      timer = setInterval(() => time(new Date()), 1000);
    }
    sync();
    document.addEventListener("visibilitychange", sync);
    return () => {
      clearInterval(timer);
      document.removeEventListener("visibilitychange", sync);
    };
  }, []);
  const clock = now.toLocaleTimeString("en-GB");
  return (
        <div className="clock">
          {clock}
          <span>
            {now
              .toLocaleDateString("en-GB", {
                weekday: "short",
                day: "numeric",
                month: "short",
              })
              .toUpperCase()}
          </span>
        </div>
  );
}

function App() {
  const jarvis = useJarvis();
  const { stats, tasks, save, online, ai, phase, busy, voice, speaking, level, messages, run, error } = jarvis;
  const [panel, showPanel] = useState(false);
  const focus = jarvis.mode?.mode === "focus";
  const quiet = focus || jarvis.mode?.mode === "study";
  const stopLabel = phase === "acting" || phase === "review" ? "Cancel operation" : "Stop generating";
  const [value, set] = useState("");
  const [settings, showSettings] = useState(false);
  const [expanded, expand] = useState(false);
  const input = useRef();
  const { native } = jarvis;
  const [panels, togglePanels] = useState(false);
  const state = native.enabled ? native.state.toLowerCase() : speaking ? "speaking" : error ? "error" : phase;
  const pending = tasks.filter(t => !t.done);
  const chat = messages.length > 0 || expanded;
  const lowMemory = stats?.available_mib < 1536;
  const [paused, pause] = useState(
    () => matchMedia("(prefers-reduced-motion: reduce)").matches,
  );
  useEffect(() => {
    const query = matchMedia("(prefers-reduced-motion: reduce)");
    const change = (e) => pause(e.matches);
    query.addEventListener("change", change);
    return () => query.removeEventListener("change", change);
  }, []);
  function add() {
    set("Add task ");
    input.current.focus();
  }
  const h = new Date().getHours();
  return (
    <>
      <header>
        <strong>
          <svg
            className="logo"
            width="42"
            height="42"
            viewBox="0 0 44 44"
            aria-hidden="true"
          >
            <path
              fill="currentColor"
              d="M22 1 42 36 34 36 22 15 14 29 22 29 26 36 2 36Z"
            />
            <path fill="#928bff" d="M22 21 33 40 25 40 18 28Z" />
          </svg>
          JARVIS
        </strong>
        <Clock />
        <div className="top">
          <button className={"voice-header" + (native.capturing ? " armed" : "")} title="Hands-free voice"
            disabled={!online} onClick={jarvis.openVoice}><AudioLines /><span>Voice</span></button>
          <button className="open-controls" title="Laptop controls" disabled={!online} onClick={() => showPanel(true)}>
            <Zap /><span>{jarvis.quality === "Eco" ? "Eco" : "Controls"}</span>
          </button>
          <button
            title={paused ? "Resume animation" : "Pause animation"}
            onClick={() => pause(!paused)}
          >
            {paused ? <Play /> : <Pause />}
          </button>
          <button disabled={native.enabled} title={voice.enabled ? "Mute responses" : "Speak responses"}
            onClick={() => jarvis.changeVoice({...voice, enabled: !voice.enabled})}>
            {voice.enabled ? <Volume2 /> : <VolumeX />}
          </button>
          <button title="Assistant settings" onClick={() => showSettings(true)}><SlidersHorizontal /></button>
          <span className="avatar">A</span>
        </div>
      </header>
      {jarvis.mode && <ModeBadge mode={jarvis.mode} open={() => showPanel(true)} />}
      <main className={(expanded ? "hidden" : chat ? "chatting" : "") + (focus ? " focus" : "") + (native.enabled ? " handsfree" + (panels ? "" : " compact") : "")}>
        <section className="metrics">
          <small>
            <Activity /> System usage
          </small>
          {[
            [Cpu, "Processor", "cpu"],
            [MemoryStick, "Memory", "ram"],
            [HardDrive, "Storage", "disk"],
          ].map(([Icon, name, key]) => (
            <div className="metric" key={key}>
              <div>
                <Icon />
                {name}
                <b>{stats ? stats[key] + "%" : "—"}</b>
              </div>
              <div className="bar">
                <div style={{ width: (stats?.[key] || 0) + "%" }} />
              </div>
            </div>
          ))}
          <footer>
            {stats ? <div className="memory-info">
              <span>{(stats.available_mib / 1024).toFixed(1)} GiB available</span>
              <button title="Performance settings" onClick={() => showSettings(true)}>{jarvis.quality}</button>
            </div> : "Waiting for Linux server"}
          </footer>
        </section>
        <article>
          <button className="tag" onClick={() => showSettings(true)} title={ai?.message || "Local AI settings"}>
            <i className={ai?.ready ? "online" : "offline"} />
            Local AI · {jarvis.status}
            {jarvis.model && <span>{jarvis.model}</span>}
          </button>
          <Core quality={quiet || native.enabled && native.eco || ["thinking","generating"].includes(state) ? "Eco" : jarvis.quality}
            paused={paused || expanded || jarvis.showVoice || panel || settings || !!jarvis.approval} pulse={jarvis.pulse} voiceState={state === "acting" ? "understanding" : state} audioLevel={level} />
          {native.enabled && <button className="panel-toggle" onClick={() => togglePanels(!panels)}>
            {panels ? "Hide panels" : "CPU " + (stats?.cpu ?? "—") + "% · RAM " + (stats?.ram ?? "—") + "% · Show panels"}</button>}
          {!native.enabled && !chat && <>
            <h1>Good {h < 12 ? "morning" : h < 17 ? "afternoon" : "evening"}, <em>Ahsan.</em></h1>
            <p>{ai && !ai.ready ? ai.message : "How can I help you today?"}</p>
          </>}
        </article>
        <section>
          <small>
            <ListChecks /> My tasks
            <button title="New task" onClick={add}>
              <Plus />
            </button>
          </small>
          <div className="list">
            {tasks.length ? (
              tasks.map((x) => (
                <div className="task" key={x.id}>
                  <button
                    className="box"
                    aria-label={"Toggle " + x.name}
                    onClick={() =>
                      save(
                        tasks.map((y) =>
                          y === x ? { ...x, done: !x.done } : y,
                        ),
                      )
                    }
                  >
                    {x.done && <Check />}
                  </button>
                  <span className={x.done ? "done" : ""}>{x.name}</span>
                  <button
                    title="Delete task"
                    onClick={() => save(tasks.filter((y) => y !== x))}
                  >
                    <X />
                  </button>
                </div>
              ))
            ) : (
              <div className="empty">
                <ClipboardCheck size={38} />
                No tasks yet<button onClick={add}>+ Add your first task</button>
              </div>
            )}
          </div>
          <footer>
            {pending.length} pending · {tasks.length - pending.length} complete
          </footer>
        </section>
      </main>
      <aside className={expanded ? "expanded" : ""}>
        {chat && <React.Suspense fallback={<div className="voice-status">Opening chat…</div>}>
          <Chat messages={messages} expanded={expanded} expand={expand}
            reset={type => { jarvis.reset(type); if (type === "new_chat") expand(true); input.current.focus(); }}
            retry={() => run("", "regenerate")} busy={busy} />
        </React.Suspense>}
        {lowMemory && <div className="memory-alert" role="alert">
          Low memory · {stats.available_mib} MiB available
          {jarvis.loaded && !busy && <button onClick={jarvis.unload}>Unload {jarvis.model}</button>}
          {jarvis.modelNotice}
        </div>}
        {(native.enabled || !online) && <LiveVoice jarvis={jarvis} />}
        <div className="voice-status" role="status">
          {(error || busy || speaking) && <>
            <span className={"state-dot " + state} />{error || labels[state]}
            {speaking && <button onClick={jarvis.silence} title="Stop speaking"><VolumeX />Stop speaking</button>}
          </>}
        </div>
        <form onSubmit={e => {
          e.preventDefault();
          if (!busy || /^(?:(?:hey )?jarvis,? )?(?:please )?(?:stop|cancel|chup|mute|be quiet|band karo|रुको|चुप)/i.test(value.trim())) {
            run(value);
            set("");
          }
        }}>
          <AudioLines className="wave" />
          <textarea rows={1} maxLength={4096} ref={input} aria-label="Command"
            value={value} onChange={e => set(e.target.value)} placeholder="Ask JARVIS anything…"
            onKeyDown={e => {
              if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
                e.preventDefault();
                e.currentTarget.form.requestSubmit();
              }
            }} />
          <button type="button" className={"mic-button voice-" + phase}
            title={phase === "listening" ? "Stop listening" : "Push to talk"}
            disabled={!online || native.enabled || (busy && phase !== "listening")}
            onClick={() => phase === "listening" ? jarvis.end() : run("", "audio_start")}>
            {phase === "listening" ? <Square /> : <Mic />}
            <span>{phase === "listening" ? "Finish" : "Push to talk"}</span>
          </button>
          {busy && phase !== "listening" ?
            <button type="button" className="stop" title={stopLabel} aria-label={stopLabel} onClick={jarvis.cancel}><Square /></button> :
            <button disabled={!online || busy} title="Run command"><ArrowUp /></button>}
        </form>
        {!expanded && (!native.enabled || panels) && <nav>
          {[[Activity, "System status"], [ListChecks, "My tasks"], [Plus, "Add task"], [CircleHelp, "Help"]].map(([Icon, name]) =>
            <button key={name} disabled={busy || !online} onClick={() => name === "Add task" ? add() : run(name)}>
              <Icon />{name}
            </button>)}
        </nav>}
      </aside>
      {jarvis.approval && <ConfirmationDialog request={jarvis.approval} decide={jarvis.decide} />}
      {panel && !jarvis.approval && <AutomationPanel jarvis={jarvis} close={() => showPanel(false)} />}
      {jarvis.showVoice && <VoicePanel jarvis={jarvis} />}
      {settings && <Settings jarvis={jarvis} close={() => showSettings(false)} />}
    </>
  );
}
createRoot(document.getElementById("root")).render(<App />);
