import React, { useState, useRef, useEffect } from "react";
import { createRoot } from "react-dom/client";
import {
  Hexagon,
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
  Clock3,
  Volume2,
  VolumeX,
  Terminal,
} from "lucide-react";
import "./styles.css";

function Core() {
  const canvas = useRef();
  useEffect(() => {
    const ctx = canvas.current.getContext("2d");
    const still = matchMedia("(prefers-reduced-motion: reduce)").matches;
    let id,
      last = -100;
    function paint(ms) {
      if (!still) id = requestAnimationFrame(paint);
      if (ms - last < 60) return;
      last = ms;
      const t = ms / 1900;
      ctx.clearRect(0, 0, 800, 800);
      ctx.globalCompositeOperation = "lighter";
      for (let j = 0; j < 95; j++) {
        let a = (j * Math.PI) / 94;
        ctx.fillStyle = j % 4 === 0 ? "#47ebff" : "#247cbb";
        for (let k = 0; k < 175; k++) {
          let b = (k * Math.PI * 2) / 175 + t * 0.22;
          let r =
            266 +
            18 * Math.sin(5 * a + t * 2 + 3 * b) * Math.sin(a) +
            11 * Math.cos(8 * a - 2 * b + t);
          let x = r * Math.sin(a) * Math.cos(b),
            y = r * Math.cos(a),
            z = r * Math.sin(a) * Math.sin(b);
          let size = 1.2 + (1.7 * (z / 300 + 1)) / 2;
          ctx.globalAlpha = 0.18 + (0.68 * (z / 300 + 1)) / 2;
          ctx.fillRect(
            400 + 0.91 * x - 0.41 * y,
            400 + 0.41 * x + 0.91 * y,
            size,
            size,
          );
        }
      }
      ctx.globalAlpha = 1;
      for (let i = 0; i < 180; i++) {
        let a = (Math.PI * i) / 90;
        ctx.strokeStyle = i % 15 ? "#246080" : "#79efff";
        ctx.lineWidth = i % 15 ? 1 : 3;
        let r = i % 15 ? 337 : 350;
        ctx.beginPath();
        ctx.moveTo(330 * Math.cos(a) + 400, 330 * Math.sin(a) + 400);
        ctx.lineTo(r * Math.cos(a) + 400, r * Math.sin(a) + 400);
        ctx.stroke();
      }
      for (let i = 0; i < 4; i++) {
        ctx.strokeStyle = i % 2 ? "#28789a" : "#68efff";
        ctx.lineWidth = i % 2 ? 2 : 5;
        let a = t * 0.28 + (i * Math.PI) / 2;
        ctx.beginPath();
        ctx.arc(400, 400, 359, a, a + 1);
        ctx.stroke();
      }
    }
    paint(0);
    return () => cancelAnimationFrame(id);
  }, []);
  return <canvas width="800" height="800" ref={canvas} aria-hidden="true" />;
}

function App() {
  const [now, time] = useState(new Date()),
    [stats, update] = useState(null);
  const [tasks, setTasks] = useState(() =>
    JSON.parse(localStorage.getItem("jarvis.tasks") || "[]"),
  );
  const [value, set] = useState(""),
    [reply, say] = useState(""),
    [voice, toggle] = useState(false);
  const input = useRef();
  useEffect(() => {
    let alive = true;
    async function poll() {
      try {
        const r = await fetch("/metrics");
        const data = await r.json();
        if (alive) update(data);
      } catch {
        if (alive) update(null);
      }
    }
    poll();
    let a = setInterval(() => time(new Date()), 1000),
      b = setInterval(poll, 4000);
    return () => {
      alive = false;
      clearInterval(a);
      clearInterval(b);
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
    say(answer);
    set("");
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
          <span className="logo">
            <Hexagon size={38} />
            <AudioLines size={20} />
          </span>
          JARVIS
        </strong>
        <div className="top">
          <span className="tag">
            <i /> LOCAL MODE
          </span>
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
        </div>
      </header>
      <main>
        <section>
          <small>
            <Activity /> SYSTEM USAGE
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
          <div className="clock">
            <Clock3 />
            {clock} <span> / </span>
            {now
              .toLocaleDateString("en-GB", { day: "2-digit", month: "short" })
              .toUpperCase()}
          </div>
          <Core />
          <h1>
            Good {h < 12 ? "morning" : h < 17 ? "afternoon" : "evening"},{" "}
            <em>Ahsan.</em>
          </h1>
          <p role="status">{reply || "What would you like to do?"}</p>
        </article>
        <section>
          <small>
            <ListChecks /> MY TASKS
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
          <Terminal />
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
          {["System status", "My tasks", "Add task", "Help"].map((x) => (
            <button key={x} onClick={() => (x === "Add task" ? add() : run(x))}>
              {x}
            </button>
          ))}
        </nav>
      </aside>
    </>
  );
}
createRoot(document.getElementById("root")).render(<App />);
