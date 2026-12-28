import { useEffect, useRef, useState } from "react";
import { createVoice } from "./voice";

function savedTasks() {
  try {
    const tasks = JSON.parse(localStorage.getItem("jarvis.tasks") || "[]");
    return Array.isArray(tasks) ? tasks.filter(t => typeof t?.name === "string") : [];
  } catch { return []; }
}

export default function useJarvis() {
  const [stats, setStats] = useState(null);
  const [online, setOnline] = useState(false);
  const [ai, setAI] = useState(null);
  const [options, setOptions] = useState(null);
  const [voice, setVoice] = useState({ enabled: false, rate: 1, volume: 1 });
  const [wake, setWake] = useState("");
  const [messages, setMessages] = useState([]);
  const [tasks, setTasks] = useState(savedTasks);
  const [phase, setPhase] = useState("idle");
  const [speaking, setSpeaking] = useState(false);
  const [error, setError] = useState("");
  const [level, setLevel] = useState(0);
  const [pulse, trigger] = useState(0);
  const socket = useRef();
  const current = useRef(0);
  const pending = useRef(false);
  const silent = useRef(true);
  const taskList = useRef(tasks);
  const preferences = useRef();
  preferences.current = { options, voice };
  const [audio] = useState(() => createVoice(setSpeaking, setLevel, setError));

  function send(request) {
    if (socket.current?.readyState === WebSocket.OPEN) socket.current.send(JSON.stringify(request));
  }
  function save(items) {
    try {
      localStorage.setItem("jarvis.tasks", JSON.stringify(items));
      setTasks(items);
      taskList.current = items;
      return true;
    } catch {
      setError("Could not save tasks in this browser.");
      return false;
    }
  }
  function silence() {
    silent.current = true;
    audio.stop();
    send({ type: "speaking_stopped" });
  }
  function changeVoice(next) {
    if (next.enabled) audio.unlock();
    else silence();
    setVoice(next);
  }
  function finish() {
    pending.current = false;
    setPhase("idle");
  }
  function amend(change) {
    setMessages(items => {
      const last = items.at(-1);
      return last?.role === "assistant" ? [...items.slice(0,-1), change(last)] : items;
    });
  }
  function add(item) {
    setMessages(items => [...items.slice(-39), item]);
  }
  function handle(event) {
    const { type, data, text } = event;
    if (type === "metrics") return setStats(data);
    if (type === "voice_status") return setWake(data.wake_word_reason);
    if (type === "ai_ready" || type === "ai_unavailable") {
      if (event.defaults && !preferences.current.options) {
        setOptions(event.defaults);
        setVoice(v => ({ ...event.voice_defaults, enabled: v.enabled }));
      }
      if (!preferences.current.options || preferences.current.options.model === data.model) setAI(data);
      return;
    }
    if (type === "chat_cleared") {
      setMessages([]);
      setError("");
      finish();
      return;
    }
    if (event.id != null && event.id !== current.current) return;
    switch (type) {
      case "transcription":
        add({ role: "user", text });
        break;
      case "ai_processing":
        setPhase("thinking");
        break;
      case "ai_response_start":
        setPhase("generating");
        add({ role: "assistant", ai: true, text: "" });
        break;
      case "ai_response_chunk":
        amend(item => ({ ...item, text: item.text + text }));
        break;
      case "ai_response_complete":
        amend(item => ({ ...item, timing: event.timing, done: true,
          note: event.truncated ? "Response limit reached. Ask for a shorter answer or increase the length." : "" }));
        finish();
        break;
      case "response": {
        let reply = text;
        if (event.action === "add_task" && event.task) {
          const list = taskList.current;
          reply = list.length >= 300 ? "Task list is full." :
            save([...list, { name: event.task, done: false, id: Date.now() }])
              ? "Task added. " + event.task : "Could not save this task.";
        }
        add({ role: "assistant", text: reply });
        finish();
        break;
      }
      case "speech_text":
      case "speech_audio":
        if (!silent.current) audio.enqueue(event, preferences.current.voice);
        break;
      case "speaking_stopped":
        if (silent.current) audio.stop();
        break;
      case "ai_cancelled":
        amend(item => item.done ? item : { ...item, note: "Stopped" });
        finish();
        break;
      case "request_error":
      case "voice_error":
      case "ai_error":
        audio.stop();
        audio.end(true);
        setError(event.message);
        finish();
        break;
    }
  }
  useEffect(() => {
    let alive = true, retry;
    function connect() {
      const ws = new WebSocket("ws://" + location.host + "/ws");
      socket.current = ws;
      ws.onopen = () => {
        setOnline(true);
        if (preferences.current.options) send({ type: "ai_status", options: preferences.current.options });
      };
      ws.onmessage = e => handle(JSON.parse(e.data));
      ws.onclose = () => {
        if (!alive) return;
        audio.stop();
        audio.end(true);
        setOnline(false);
        setStats(null);
        setAI(null);
        setMessages([]);
        setError("Connection lost. Reconnecting in a fresh chat…");
        finish();
        retry = setTimeout(() => { setError(""); connect(); }, 2500);
      };
    }
    connect();
    return () => {
      alive = false;
      clearTimeout(retry);
      socket.current?.close();
      audio.end(true);
      audio.stop();
    };
  }, []);

  function cancel() {
    silence();
    audio.end(true);
    send({ type: "ai_cancel", id: current.current });
  }
  function reset(type) {
    silence();
    audio.end(true);
    current.current++;
    pending.current = true;
    setPhase("understanding");
    send({ type });
  }
  function run(raw = "", type = "command") {
    const command = raw.trim();
    if (!online || (!command && type === "command")) return;
    const control = command.toLowerCase().replace(/^(?:hey )?jarvis[ ,]+/, "")
      .replace(/^(?:please |can you |could you |would you )+/, "").replace(/[.!?।]+$/, "");
    if (/^(stop speaking|stop talking|mute|chup ho jao|be quiet|(?:bolna )?band karo|चुप हो जाओ)$/.test(control)) return silence();
    if (/^(stop|stop generating|cancel generation|stop generation|रुको)$/.test(control)) return cancel();
    if (/^(clear|clear chat|new chat)$/.test(control)) return reset(control === "new chat" ? "new_chat" : "clear_chat");
    if (pending.current) return;
    pending.current = true;
    audio.stop();
    if (voice.enabled) audio.unlock();
    silent.current = !voice.enabled;
    setError("");
    trigger(p => p + 1);
    const request = { type, command, id: ++current.current, tasks: taskList.current, voice_options: voice, options: options || undefined };
    if (type === "audio_start") {
      setPhase("permission");
      audio.listen(() => {
        send(request);
        setPhase("listening");
      }, bytes => {
        if (socket.current?.readyState !== WebSocket.OPEN) return;
        setPhase("understanding");
        socket.current.send(bytes);
        send({ type: "audio_end" });
      }, message => {
        send({ type: "ai_cancel" });
        setError(message);
        finish();
      });
      return;
    }
    if (type === "regenerate") setMessages(items => items.slice(0,-1));
    else add({ role: "user", text: command });
    setPhase("understanding");
    send(request);
  }
  function configure(next) {
    setOptions(next);
    if (options.model !== next.model) {
      setAI(null);
      send({ type: "ai_status", options: next });
    }
  }
  return { stats, online, ai, options, configure, voice, changeVoice, wake, messages, tasks,
    save, phase, busy: phase !== "idle", speaking, error, level, pulse, silence, cancel, reset, run,
    end: () => audio.end(), refresh: () => send({ type: "ai_status", options: options || undefined }) };
}
