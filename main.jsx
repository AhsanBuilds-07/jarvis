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
  Settings,
  MessageCircle,
  Trash2,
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
  const [voiceState, setVoiceState] = useState("idle");
  const [transcript, setTranscript] = useState("");
  const [voiceError, setVoiceError] = useState("");
  const [history, setHistory] = useState([]);
  const [voiceSettings, setVoiceSettings] = useState(false);
  const [wakeEnabled, setWakeEnabled] = useState(false);
  const [wakeAvailable, setWakeAvailable] = useState(false);
  const [wakeReason, setWakeReason] = useState("Checking wake-word support…");
  const [speechRate, setSpeechRate] = useState(1);
  const [speechVolume, setSpeechVolume] = useState(1);
  const [audioLevel, setAudioLevel] = useState(0);
  const [tasks, setTasks] = useState(() =>
    JSON.parse(localStorage.getItem("jarvis.tasks") || "[]"),
  );
  const [value, set] = useState(""),
    [reply, say] = useState(""),
    [voice, toggle] = useState(false);
  const input = useRef();
  const recorder = useRef();
  const mediaStream = useRef();
  const audioContext = useRef();
  const analyser = useRef();
  const silenceTimer = useRef();
  const speakingAudio = useRef();
  const muted = useRef(true);
  const pendingSpeech = useRef("");
  const socketRef = useRef();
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
      socketRef.current = socket;
      socket.onopen = () => setConnection("online");
      socket.onmessage = ({ data }) => {
        const event = JSON.parse(data);
        if (event.type === "metrics") update(event.data);
        if (event.type === "connected") setConnection("online");
        if (event.type === "voice_status") {
          setWakeAvailable(Boolean(event.data.wake_word_available));
          setWakeReason(event.data.wake_word_reason || "Wake word unavailable.");
        }
        if (event.type === "listening_started") {
          setVoiceError("");
          setVoiceState("listening");
        }
        if (event.type === "listening_stopped") setVoiceState("processing");
        if (event.type === "processing") setVoiceState("processing");
        if (event.type === "speaking_started") setVoiceState("speaking");
        if (event.type === "speaking_stopped") setVoiceState("idle");
        if (event.type === "transcription") {
          setTranscript(event.text || "");
          if (event.text) setHistory((items) => [...items.slice(-19), { role: "YOU", text: event.text }]);
          setVoiceState("processing");
        }
        if (event.type === "response") {
          const text = event.text || "";
          say(text);
          setVoiceState(event.action === "stop_speaking" ? "idle" : "speaking");
          setHistory((items) => [...items.slice(-19), { role: "JARVIS", text }]);
          if (event.action === "add_task" && event.task) {
            setTasks((items) => [...items, { id: Date.now(), name: event.task, done: false }]);
          }
          if (event.action === "stop_speaking") stopSpeaking();
          else {
            pendingSpeech.current = text;
            window.setTimeout(() => {
              if (pendingSpeech.current === text) {
                pendingSpeech.current = "";
                speak(text);
              }
            }, 150);
          }
        }
        if (event.type === "speech_audio") {
          pendingSpeech.current = "";
          playSpeech(event.data, event.mime || "audio/wav");
        }
        if (event.type === "voice_error") {
          setVoiceState("error");
          setVoiceError(event.message || "Voice input failed.");
          say(event.message || "Voice input failed.");
        }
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
      socketRef.current = null;
      delete window.jarvisSocket;
    };
  }, []);
  useEffect(
    () => localStorage.setItem("jarvis.tasks", JSON.stringify(tasks)),
    [tasks],
  );
  const pending = tasks.filter((x) => !x.done);
  const clock = now.toLocaleTimeString("en-GB");
  function stopSpeaking() {
    pendingSpeech.current = "";
    speechSynthesis?.cancel();
    speakingAudio.current?.pause();
    speakingAudio.current = null;
    setVoiceState("idle");
    if (socketRef.current?.readyState === WebSocket.OPEN) {
      socketRef.current.send(JSON.stringify({ type: "speaking_stopped" }));
    }
  }
  function speak(text) {
    if (!text || muted.current || !("speechSynthesis" in window)) {
      setVoiceState("idle");
      return;
    }
    speechSynthesis.cancel();
    const utterance = new SpeechSynthesisUtterance(text);
    utterance.rate = speechRate;
    utterance.volume = speechVolume;
    utterance.onend = () => setVoiceState("idle");
    utterance.onerror = () => setVoiceState("idle");
    speechSynthesis.speak(utterance);
  }
  function playSpeech(data, mime) {
    if (muted.current) {
      setVoiceState("idle");
      return;
    }
    const audio = new Audio(`data:${mime};base64,${data}`);
    speakingAudio.current = audio;
    audio.onended = () => {
      speakingAudio.current = null;
      setVoiceState("idle");
    };
    audio.onerror = () => speak(reply);
    audio.play().catch(() => speak(reply));
  }
  function stopListening() {
    cancelAnimationFrame(silenceTimer.current);
    if (recorder.current?.state === "recording") recorder.current.stop();
    mediaStream.current?.getTracks().forEach((track) => track.stop());
    mediaStream.current = null;
    audioContext.current?.close();
    audioContext.current = null;
    setAudioLevel(0);
  }
  async function startListening() {
    if (voiceState === "listening" || connection !== "online") return;
    stopSpeaking();
    setVoiceError("");
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true },
      });
      mediaStream.current = stream;
      const type = MediaRecorder.isTypeSupported("audio/webm;codecs=opus")
        ? "audio/webm;codecs=opus"
        : "audio/webm";
      const chunks = [];
      const media = new MediaRecorder(stream, { mimeType: type });
      recorder.current = media;
      media.ondataavailable = (event) => event.data.size && chunks.push(event.data);
      media.onstop = async () => {
        const blob = new Blob(chunks, { type });
        const bytes = await blob.arrayBuffer();
        if (socketRef.current?.readyState === WebSocket.OPEN) {
          socketRef.current.send(bytes);
          socketRef.current.send(JSON.stringify({ type: "audio_end" }));
        }
        chunks.length = 0;
      };
      socketRef.current.send(JSON.stringify({
        type: "audio_start",
        tasks,
        voice_options: { rate: speechRate, volume: speechVolume },
      }));
      media.start(250);
      setVoiceState("listening");
      const context = new AudioContext();
      const source = context.createMediaStreamSource(stream);
      const meter = context.createAnalyser();
      meter.fftSize = 256;
      source.connect(meter);
      audioContext.current = context;
      analyser.current = meter;
      const levels = new Uint8Array(meter.fftSize);
      const started = performance.now();
      let quietSince = 0;
      const monitor = () => {
        if (recorder.current?.state !== "recording") return;
        meter.getByteTimeDomainData(levels);
        const level = Math.min(1, levels.reduce((sum, value) => sum + Math.abs(value - 128), 0) / levels.length / 40);
        setAudioLevel(level);
        const nowMs = performance.now();
        if (level < 0.035) quietSince ||= nowMs;
        else quietSince = 0;
        if (nowMs - started > 900 && quietSince && nowMs - quietSince > 1200) {
          stopListening();
          return;
        }
        silenceTimer.current = requestAnimationFrame(monitor);
      };
      silenceTimer.current = requestAnimationFrame(monitor);
    } catch (error) {
      setVoiceState("error");
      setVoiceError(error?.name === "NotAllowedError" ? "Microphone permission was denied." : "Microphone is unavailable.");
    }
  }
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
    if (voice) {
      speak(answer);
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
                const enabled = !voice;
                muted.current = !enabled;
                toggle(enabled);
                if (!enabled) stopSpeaking();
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
          <Core paused={paused} pulse={pulse} voiceState={voiceState} audioLevel={audioLevel} />
          <h1>
            Good {h < 12 ? "morning" : h < 17 ? "afternoon" : "evening"},{" "}
            <em>Ahsan.</em>
          </h1>
          <p role="status">{voiceError || transcript || reply || "How can I help you today?"}</p>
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
        <div className="voice-controls" aria-label="Voice controls">
          <button
            className={"mic-button voice-" + voiceState}
            title={voiceState === "listening" ? "Stop listening" : "Push to talk"}
            onClick={voiceState === "listening" ? stopListening : startListening}
            disabled={connection !== "online" || voiceState === "processing"}
          >
            {voiceState === "listening" ? <Square /> : <Mic />}
            <span>{voiceState === "listening" ? "Stop listening" : "Push to talk"}</span>
          </button>
          <button title="Stop speaking" onClick={stopSpeaking}>
            <VolumeX /> Stop speaking
          </button>
          <button title="Voice settings" onClick={() => setVoiceSettings(!voiceSettings)}>
            <Settings />
          </button>
        </div>
        <div className="voice-status" aria-live="polite">
          <span className={"state-dot " + voiceState} />
          {voiceState === "listening" ? "Listening… speak now" : voiceState === "processing" ? "Processing locally…" : voiceState === "speaking" ? "Speaking…" : voiceState === "error" ? voiceError : "Push-to-talk is ready"}
          {voiceState === "listening" && <b>{Math.round(audioLevel * 100)}%</b>}
        </div>
        {voiceSettings && (
          <div className="voice-settings">
            <label>
              Speech speed <output>{speechRate.toFixed(1)}×</output>
              <input type="range" min="0.6" max="1.4" step="0.1" value={speechRate} onChange={(e) => setSpeechRate(Number(e.target.value))} />
            </label>
            <label>
              Speech volume <output>{Math.round(speechVolume * 100)}%</output>
              <input type="range" min="0" max="1" step="0.05" value={speechVolume} onChange={(e) => setSpeechVolume(Number(e.target.value))} />
            </label>
            <label className="wake-toggle">
              <input type="checkbox" checked={wakeEnabled} disabled={!wakeAvailable} onChange={(e) => setWakeEnabled(e.target.checked)} />
              Enable “Hey Jarvis” wake word
            </label>
            <small>{wakeAvailable ? "Continuous listening is opt-in." : wakeReason}</small>
          </div>
        )}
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
        <section className="conversation">
          <small><MessageCircle /> Conversation history <button title="Clear conversation" onClick={() => setHistory([])}><Trash2 /></button></small>
          <div className="conversation-list">
            {history.length ? history.map((item, index) => <p key={index}><b>{item.role}</b>{item.text}</p>) : <p className="history-empty">Voice replies will appear here.</p>}
          </div>
        </section>
      </aside>
    </>
  );
}
createRoot(document.getElementById("root")).render(<App />);
