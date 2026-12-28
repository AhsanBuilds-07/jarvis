import React, { useState, useRef, useEffect } from "react";
import { createRoot } from "react-dom/client";
import {
  Pause,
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
import "@fontsource/space-grotesk/latin-400.css";
import "@fontsource/space-grotesk/latin-500.css";
import "@fontsource/space-grotesk/latin-600.css";
import "@fontsource/ibm-plex-mono/latin-400.css";
import Settings from "./Settings";
import useJarvis from "./useJarvis";
const Chat = React.lazy(() => import("./Chat"));

const labels = {
  permission: "Waiting for microphone permission…", listening: "Listening…",
  understanding: "Understanding…", thinking: "Thinking…", generating: "Generating…", speaking: "Speaking…",
};
function App() {
  const jarvis = useJarvis();
  const { stats, tasks, save, online, ai, phase, busy, voice, speaking, level, messages, run, error } = jarvis;
  const [now, time] = useState(new Date());
  const [value, set] = useState("");
  const [settings, showSettings] = useState(false);
  const [expanded, expand] = useState(false);
  const input = useRef();
  const state = speaking ? "speaking" : error ? "error" : phase;
  const pending = tasks.filter(t => !t.done);
  const chat = messages.length > 0 || expanded;
  const clock = now.toLocaleTimeString("en-GB");
  useEffect(() => {
    const timer = setInterval(() => time(new Date()), 1000);
    return () => clearInterval(timer);
  }, []);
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
  const h = now.getHours();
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
        <div className="top">
          <button
            title={paused ? "Resume animation" : "Pause animation"}
            onClick={() => pause(!paused)}
          >
            {paused ? <Play /> : <Pause />}
          </button>
          <button title={voice.enabled ? "Mute responses" : "Speak responses"}
            onClick={() => jarvis.changeVoice({...voice, enabled: !voice.enabled})}>
            {voice.enabled ? <Volume2 /> : <VolumeX />}
          </button>
          <button title="Assistant settings" onClick={() => showSettings(true)}><SlidersHorizontal /></button>
          <span className="avatar">A</span>
        </div>
      </header>
      <main className={expanded ? "hidden" : chat ? "chatting" : ""}>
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
            {stats ? "Linux  /  Live readings" : "Waiting for Linux server"}
          </footer>
        </section>
        <article>
          <button className="tag" onClick={() => showSettings(true)} title={ai?.message || "Local AI settings"}>
            <i className={ai?.ready ? "online" : "offline"} />
            {ai?.ready ? "LOCAL AI ONLINE" : !online ? "RECONNECTING" : ai ? "LOCAL AI OFFLINE" : "CHECKING AI"}
            <span>{ai?.direct_model && !jarvis.options?.thinking ? ai.direct_model : jarvis.options?.model}</span>
          </button>
          <Core paused={paused || expanded} pulse={jarvis.pulse} voiceState={state} audioLevel={level} />
          {!chat && <>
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
        <div className="voice-status" role="status">
          {(error || busy || speaking) && <>
            <span className={"state-dot " + state} />{error || labels[state]}
            {speaking && <button onClick={jarvis.silence} title="Stop speaking"><VolumeX />Stop speaking</button>}
          </>}
        </div>
        <form onSubmit={e => {
          e.preventDefault();
          if (!busy || /^(?:jarvis,? )?(?:stop|cancel|chup)/i.test(value)) {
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
            disabled={!online || (busy && phase !== "listening")}
            onClick={() => phase === "listening" ? jarvis.end() : run("", "audio_start")}>
            {phase === "listening" ? <Square /> : <Mic />}
            <span>{phase === "listening" ? "Finish" : "Push to talk"}</span>
          </button>
          {busy && phase !== "listening" ?
            <button type="button" className="stop" title="Stop generating" aria-label="Stop generating" onClick={jarvis.cancel}><Square /></button> :
            <button disabled={!online || busy} title="Run command"><ArrowUp /></button>}
        </form>
        {!expanded && <nav>
          {[[Activity, "System status"], [ListChecks, "My tasks"], [Plus, "Add task"], [CircleHelp, "Help"]].map(([Icon, name]) =>
            <button key={name} disabled={busy || !online} onClick={() => name === "Add task" ? add() : run(name)}>
              <Icon />{name}
            </button>)}
        </nav>}
      </aside>
      {settings && <Settings jarvis={jarvis} close={() => showSettings(false)} />}
    </>
  );
}
createRoot(document.getElementById("root")).render(<App />);
