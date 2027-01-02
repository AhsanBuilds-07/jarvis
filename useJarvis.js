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
  const [native, setNative] = useState({ state: "DISABLED" });
  const [devices, setDevices] = useState(null);
  const [consent, setConsent] = useState(null);
  const [voiceError, setVoiceError] = useState("");
  const [showVoice, voicePanel] = useState(false);
  const [meter] = useState(() => new EventTarget());
  const background = useRef({});
  function nativeControl(control, fields = {}) {
    setVoiceError("");
    send({ type: "native_control", control, ...fields });
  }
  function openVoice() {
    voicePanel(true);
    setConsent(null);
    nativeControl("devices");
  }
  const [messages, setMessages] = useState([]);
  const [tasks, setTasks] = useState(savedTasks);
  const [phase, setPhase] = useState("idle");
  const [speaking, setSpeaking] = useState(false);
  const [error, setError] = useState("");
  // Keep meter samples out of React's render cycle. Only the core needs them.
  const level = useRef(0);
  const [modelNotice, setModelNotice] = useState("");
  const previousReply = useRef(null);
  const [pulse, trigger] = useState(0);
  const [quality, setQuality] = useState("Balanced");
  const selected = useRef();
  const normalQuality = useRef("Balanced");
  const [capabilities, setCapabilities] = useState({});
  const [controls, setControls] = useState(null);
  const [approval, setApproval] = useState(null);
  const [actions, setActions] = useState([]);
  const [mode, setMode] = useState(null);
  const socket = useRef();
  const current = useRef(0);
  const pending = useRef(false);
  const silent = useRef(true);
  const taskList = useRef(tasks);
  const preferences = useRef();
  preferences.current = { options, voice };
  const [audio] = useState(() => createVoice(setSpeaking, value => { level.current = value; }, setError));

  function send(request) {
    if (socket.current?.readyState === WebSocket.OPEN) socket.current.send(JSON.stringify(request));
  }
  function save(items) {
    try {
      localStorage.setItem("jarvis.tasks", JSON.stringify(items));
      setTasks(items);
      taskList.current = items;
      if (background.current.enabled) nativeControl("tasks", { tasks: items });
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
    else { silence(); audio.release(); }
    setVoice(next);
  }
  function finish() {
    setApproval(null);
    previousReply.current = null;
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
  function restoreReply() {
    const previous = previousReply.current;
    if (previous) amend(() => previous);
  }
  function changeQuality(value) {
    setModelNotice("");
    const eco = value === "Eco";
    if ((selected.current === "Eco") !== eco) {
      setAI(null);
      send({ type: "quality", eco, options: preferences.current.options || undefined });
    }
    if (!eco) normalQuality.current = value;
    selected.current = value;
    setQuality(value);
  }
  function decide(approve) {
    if (approval) {
      send({ type: "confirm_action", token: approval.token, approve });
      setPhase("acting");
    }
    setApproval(null);
  }
  function requestControls() {
    setControls(null);
    send({ type: "controls_status" });
  }
  function remember(event) {
    setActions(items => [event, ...items.slice(0, 9)]);
  }
  function handle(event) {
    const { type, data, text } = event;
    if (type === "input_devices") return setDevices(data);
    if (type === "native_consent") return setConsent(event);
    if (type === "native_error") return setVoiceError(event.message);
    if (type === "native_tasks") {
      const local = taskList.current;
      const additions = data.filter(item => String(item.id).startsWith("native-") && !local.some(t => t.id === item.id));
      if (additions.length && local.length + additions.length <= 300) save([...local, ...additions]);
      return;
    }
    if (type === "native_state") {
      const before = background.current;
      if (data.enabled && !before.enabled) {
        audio.stop();
        audio.end(true);
        silent.current = true;
        nativeControl("tasks", { tasks: taskList.current });
      }
      if (data.enabled || before.enabled) level.current = data.output || data.level || 0;
      if (data.state === "WAKE_DETECTED" && before.state !== data.state) trigger(p => p + 1);
      meter.dispatchEvent(new CustomEvent("sample", { detail: data }));
      const { level: input, output, score, noise, clipped, ...state } = data;
      if (Object.keys(state).some(key => before[key] !== state[key])) {
        background.current = state;
        setNative(state);
      }
      return;
    }
    if (type === "connected") {
      setCapabilities(event.capabilities);
      selected.current ||= event.eco ? "Eco" : "Balanced";
      setQuality(selected.current);
      if ((selected.current === "Eco") !== event.eco || preferences.current.options)
        send({ type: "quality", eco: selected.current === "Eco", options: preferences.current.options || undefined });
      return;
    }
    if (type === "profile") {
      selected.current = event.eco ? "Eco" : normalQuality.current;
      setQuality(selected.current);
      setAI(null);
      return;
    }
    if (type === "controls") return setControls(data);
    if (type === "mode_state") {
      setMode(event.mode ? event : null);
      if (event.message) remember({ label: "Timer", detail: event.message, ok: true });
      return;
    }
    if (type === "action_result") return event.id === current.current && remember(event);
    if (type === "ai_unload_result") return setModelNotice(event.message);
    if (type === "metrics") return setStats(data);
    if (type === "voice_status") return setWake(data.wake_word_reason);
    if (type === "ai_ready" || type === "ai_unavailable") {
      if (event.defaults && !preferences.current.options) {
        setOptions(event.defaults);
        setVoice(v => ({ ...event.voice_defaults, enabled: v.enabled }));
      }
      const expected = selected.current === "Eco" ? "qwen3:1.7b" : preferences.current.options?.model;
      if (!expected || expected === data.model) setAI(data);
      return;
    }
    if (type === "chat_cleared") {
      setMessages([]);
      setActions([]);
      setError("");
      finish();
      return;
    }
    if (event.id != null && event.id !== current.current) return;
    switch (type) {
      case "automation_processing":
        setPhase("acting");
        break;
      case "confirmation_required":
        setApproval({ ...event, deadline: Date.now() + event.seconds * 1000 });
        setPhase("review");
        break;
      case "transcription":
        add({ role: "user", text });
        break;
      case "ai_processing":
        setPhase("thinking");
        break;
      case "ai_response_start":
        setPhase("generating");
        if (previousReply.current) amend(() => ({ role: "assistant", ai: true, text: "" }));
        else add({ role: "assistant", ai: true, text: "" });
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
        if (previousReply.current) restoreReply();
        else amend(item => item.done ? item : { ...item, note: "Stopped" });
        finish();
        break;
      case "request_error":
      case "voice_error":
      case "ai_error":
        restoreReply();
        audio.stop();
        audio.end(true);
        setError(event.message);
        finish();
        break;
    }
  }
  useEffect(() => {
    let alive = true, retry;
    const visibility = () => send({ type: "visibility", hidden: document.hidden });
    document.addEventListener("visibilitychange", visibility);
    function connect() {
      const ws = new WebSocket("ws://" + location.host + "/ws");
      socket.current = ws;
      ws.onopen = () => {
        setOnline(true);
        if (document.hidden) visibility();
      };
      ws.onmessage = e => handle(JSON.parse(e.data));
      ws.onclose = () => {
        if (!alive) return;
        audio.stop();
        audio.end(true);
        setOnline(false);
        setConsent(null);
        background.current = {};
        setNative({ state: "DISCONNECTED" });
        setMode(null);
        setControls(null);
        setActions([]);
        setModelNotice("");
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
      document.removeEventListener("visibilitychange", visibility);
      audio.release();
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
    if (/^enable hands[ -]free mode$/.test(control)) return openVoice();
    if (/^disable hands[ -]free mode$/.test(control)) return nativeControl("disable");
    if (native.enabled && /^(stop|stop speaking|wait|bas|ruk jao|chup ho jao)$/.test(control)) return nativeControl("stop");
    if (/^(stop speaking|stop talking|mute|chup ho jao|be quiet|(?:bolna )?band karo|चुप हो जाओ)$/.test(control)) return silence();
    if (approval && /^cancel (shutdown|restart|suspend)$/.test(control)) return decide(false);
    if (/^(stop|stop generating|cancel generation|stop generation|cancel(?: operation| (?:pending )?power action)?|रुको)$/.test(control)) return cancel();
    if (/^(clear|clear chat|new chat)$/.test(control)) return reset(control === "new chat" ? "new_chat" : "clear_chat");
    if (pending.current) return;
    pending.current = true;
    audio.stop();
    if (voice.enabled) audio.unlock();
    silent.current = !voice.enabled;
    setError("");
    setModelNotice("");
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
    if (type === "regenerate") previousReply.current = messages.at(-1);
    else add({ role: "user", text: command });
    setPhase("understanding");
    send(request);
  }
  function configure(next) {
    setOptions(next);
    setModelNotice("");
    if (options.model !== next.model) {
      setAI(null);
      send({ type: "ai_status", options: next });
    }
  }
  function unload() {
    setModelNotice("Checking model…");
    send({ type: "ai_unload", options });
  }
  const model = ai?.direct_model && !options?.thinking && quality !== "Eco" ? ai.direct_model :
    quality === "Eco" ? "qwen3:1.7b" : options?.model || ai?.model;
  const loaded = ai?.loaded?.includes(model);
  const status = !online ? "Reconnecting" : !ai ? "Checking AI" :
    !ai.running ? "Offline" : !ai.ready ? "Model unavailable" :
    phase === "thinking" ? (loaded ? "Thinking" : "Loading") :
    phase === "generating" ? "Generating" : "Online";
  return { native, devices, meter, nativeControl, voiceError, consent, setConsent, openVoice, showVoice, voicePanel, capabilities, controls, requestControls, approval, decide, actions, mode, quality, changeQuality, model, status, loaded, unload, modelNotice,
    stats, online, ai, options, configure, voice, changeVoice, wake, messages, tasks,
    save, phase, busy: phase !== "idle", speaking, error, level, pulse, silence, cancel, reset, run,
    end: () => audio.end(), refresh: () => send({ type: "ai_status", options: options || undefined }) };
}
