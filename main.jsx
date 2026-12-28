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
} from "lucide-react";
import "./styles.css";

import Core from "./Core";
import "@fontsource/space-grotesk/latin-400.css";
import "@fontsource/space-grotesk/latin-500.css";
import "@fontsource/space-grotesk/latin-600.css";
import "@fontsource/ibm-plex-mono/latin-400.css";
function App() {
  const [now, time] = useState(new Date()),
    [stats, update] = useState(null);
  const [connection, setConnection] = useState("connecting");
  const [tasks, setTasks] = useState(() =>
    JSON.parse(localStorage.getItem("jarvis.tasks") || "[]"),
  );
  const [value, set] = useState(""),
    [reply, say] = useState(""),
    [voice, toggle] = useState(false);
  const input = useRef();
  const [pulse, trigger] = useState(0);
  const [paused, pause] = useState(
    () => matchMedia("(prefers-reduced-motion: reduce)").matches,
  );
  useEffect(() => {
    const query = matchMedia("(prefers-reduced-motion: reduce)");
    const change = (e) => pause(e.matches);
    query.addEventListener("change", change);
    return () => query.removeEventListener("change", change);
  }, []);
  useEffect(() => {
    let alive = true;
    let socket;
    let retry;
    const connect = () => {
      if (!alive) return;
      setConnection("connecting");
      const protocol = location.protocol === "https:" ? "wss" : "ws";
      socket = new WebSocket(`${protocol}://${location.host}/ws`);
      window.jarvisSocket = socket;
      socket.onopen = () => setConnection("online");
      socket.onmessage = ({ data }) => {
        const event = JSON.parse(data);
        if (event.type === "metrics") update(event.data);
        if (event.type === "connected") setConnection("online");
      };
      socket.onerror = () => setConnection("offline");
      socket.onclose = () => {
        if (alive) {
          setConnection("offline");
          retry = setTimeout(connect, 2500);
        }
      };
    };
    connect();
    const clockTimer = setInterval(() => time(new Date()), 1000);
    return () => {
      alive = false;
      clearInterval(clockTimer);
      clearTimeout(retry);
      socket?.close();
      delete window.jarvisSocket;
    };
  }, []);
  useEffect(
    () => localStorage.setItem("jarvis.tasks", JSON.stringify(tasks)),
    [tasks],
  );
  const pending = tasks.filter((x) => !x.done);
  const clock = now.toLocaleTimeString("en-GB");
  function run(raw) {
    const cmd = raw.trim(),
      task = cmd.match(/^add task\s+(.+)/i);
    if (!cmd) return;
    let answer =
      "Try “time”, “date”, “system”, “tasks” or “add task Revise Python”.";
    if (task) {
      setTasks([...tasks, { id: Date.now(), name: task[1], done: false }]);
      answer = "Task added. " + task[1];
    } else if (/^(tasks|my tasks)$/i.test(cmd))
      answer = pending.length
        ? pending.map((x) => x.name).join(" • ")
        : "All clear. You have no pending tasks.";
    else if (/^(system|system status)$/i.test(cmd))
      answer = stats
        ? "CPU " +
          stats.cpu +
          "%, memory " +
          stats.ram +
          "%, disk " +
          stats.disk +
          "% used."
        : "Start the Python server to see system usage.";
    else if (/^time$/i.test(cmd)) answer = "The time is " + clock + ".";
    else if (/^date$/i.test(cmd)) answer = now.toDateString();
    else if (/^clear$/i.test(cmd)) answer = "";
    trigger((p) => p + 1);
    say(answer);
    set("");
    if (connection === "online") {
      window.jarvisSocket?.send(JSON.stringify({ type: "command", command: cmd }));
    }
    if (voice) {
      speechSynthesis.cancel();
      if (answer) speechSynthesis.speak(new SpeechSynthesisUtterance(answer));
    }
  }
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
          {"speechSynthesis" in window && (
            <button
              title={voice ? "Mute responses" : "Speak responses"}
              onClick={() => {
                speechSynthesis.cancel();
                toggle(!voice);
              }}
            >
              {voice ? <Volume2 /> : <VolumeX />}
            </button>
          )}
          <span className="avatar">A</span>
        </div>
      </header>
      <main>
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
          <div className="tag">
            <i className={connection === "online" ? "online" : "offline"} />
            {connection === "online" ? "LIVE LINK" : "LOCAL MODE"}
          </div>
          <Core paused={paused} pulse={pulse} />
          <h1>
            Good {h < 12 ? "morning" : h < 17 ? "afternoon" : "evening"},{" "}
            <em>Ahsan.</em>
          </h1>
          <p role="status">{reply || "How can I help you today?"}</p>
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
                      setTasks(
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
                    onClick={() => setTasks(tasks.filter((y) => y !== x))}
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
      <aside>
        <form
          onSubmit={(e) => {
            e.preventDefault();
            run(value);
          }}
        >
          <AudioLines className="wave" />
          <input
            maxLength="180"
            ref={input}
            aria-label="Command"
            value={value}
            onChange={(e) => set(e.target.value)}
            placeholder="Type a command…"
          />
          <button title="Run command">
            <ArrowUp />
          </button>
        </form>
        <nav>
          {[
            [Activity, "System status"],
            [ListChecks, "My tasks"],
            [Plus, "Add task"],
            [CircleHelp, "Help"],
          ].map(([Icon, x]) => (
            <button key={x} onClick={() => (x === "Add task" ? add() : run(x))}>
              <Icon />
              {x}
            </button>
          ))}
        </nav>
      </aside>
    </>
  );
}
createRoot(document.getElementById("root")).render(<App />);
