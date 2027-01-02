import React, { useEffect, useRef, useState } from "react";
import { AudioLines, Mic, MicOff, ShieldCheck, Square, X } from "lucide-react";

export function Waveform({ meter }) {
  const bars = useRef();
  useEffect(() => {
    const levels = new Float32Array(28);
    function sample({ detail }) {
      if (document.hidden) return;
      levels.copyWithin(0, 1);
      levels[levels.length - 1] = detail.output || detail.level;
      const items = bars.current.children;
      levels.forEach((level, i) => { items[i].style.height = (2 + 28 * level) + "px"; });
    }
    meter.addEventListener("sample", sample);
    return () => meter.removeEventListener("sample", sample);
  }, [meter]);
  return <div ref={bars} className="amplitude" aria-label="Live audio level">
    {Array.from({ length: 28 }, (_, i) => <span key={i} />)}
  </div>;
}

const states = {
  DISABLED: "Microphone off", STANDBY: "Say “Hey Jarvis”", LISTENING: "Listening…",
  WAKE_DETECTED: "Wake word heard", SPEAKING: "Speaking", TRANSCRIBING: "Transcribing…",
  UNDERSTANDING: "Understanding…", EXECUTING: "Running your command",
  THINKING: "Thinking…", FOLLOW_UP: "Listening for a follow-up",
  CONFIRMATION_REQUIRED: "Review the desktop prompt", ERROR: "Voice paused",
  DISCONNECTED: "Check desktop microphone status",
};

export function LiveVoice({ jarvis }) {
  const { native, openVoice, nativeControl, meter } = jarvis;
  return <div className="live-voice">
    {native.capturing && <Waveform meter={meter} />}
    <div className="live-line">
      <button className="voice-link" onClick={openVoice} disabled={!jarvis.online}>
        {native.capturing ? <Mic /> : <MicOff />}
        {native.enabled && native.state === "DISABLED" ? "Starting…" : states[native.state]}
      </button>
      {native.enabled && <>
        <button title="Interrupt voice" onClick={() => nativeControl("stop")}><Square />Stop</button>
        <button className="disable-native" onClick={() => nativeControl("disable")}><MicOff />Mic off</button>
      </>}
    </div>
    {native.enabled && <div className="voice-copy" aria-live="polite">
      {native.mode && <span>{native.mode} mode · </span>}
      {native.timer && <span>Timer ends {new Date(native.timer*1000).toLocaleTimeString()} · </span>}
      {native.transcript && <span>{native.transcript}</span>}
      {native.response && <div>{native.response}</div>}
      {native.error && <div role="alert">{native.error}</div>}
    </div>}
  </div>;
}

export default function VoicePanel({ jarvis }) {
  const { native, nativeControl, meter, devices, consent, setConsent, voiceError } = jarvis;
  const [device, select] = useState(native.selected || "");
  const [sample, show] = useState({});
  const modal = useRef();
  useEffect(() => {
    modal.current.showModal();
    const update = event => show(event.detail);
    meter.addEventListener("sample", update);
    return () => meter.removeEventListener("sample", update);
  }, [meter]);
  useEffect(() => {
    if (!consent) return;
    const id = setTimeout(() => setConsent(null), 35000);
    return () => clearTimeout(id);
  }, [consent]);
  const close = () => { setConsent(null); jarvis.voicePanel(false); };
  const pct = key => Math.round(100 * (sample[key] || 0)) + "%";
  return <dialog className="voice-settings diagnostics" aria-label="Hands-free voice" ref={modal} onClose={close}>
    <div className="chat-head"><AudioLines />Hands-free voice
      <button title="Close voice" onClick={close}><X /></button>
    </div>
    <p>{states[native.state]} · {native.capturing ? "Mic active" : "Mic off"}</p>
    <label data-ready={devices || voiceError ? "yes" : undefined}>Input device
      <select disabled={native.enabled || !!consent} value={device} onChange={e => select(e.target.value)}>
        <option value="">Follow system default</option>
        {devices?.inputs.map(d => <option key={d.name} value={d.name}>{d.label}</option>)}
      </select>
    </label>
    <small>{devices?.inputs.find(d => d.name === (native.source || device || devices.default))?.label || "Check your input device"}</small>
    <div className="mic-diagnostics">
      <span>Input <b>{pct("level")}</b></span><span>Noise <b>{pct("noise")}</b></span>
      <span>Wake score <b>{pct("score")}</b></span><span>Recognition <b>{native.ms ? native.ms + " ms" : "—"}</b></span>
    </div>
    {sample.clipped && <p>Clipping detected. Lower your microphone gain.</p>}
    {native.transcript && <p>Last heard · {native.transcript}</p>}
    <small><ShieldCheck /> Audio stays on this laptop. A desktop microphone window remains available
      when the dashboard closes. Sensitive changes need a fresh on-screen decision.</small>
    {(voiceError || native.error) && <p role="alert">{voiceError || native.error}</p>}
    {native.enabled ? <button className="done-settings" onClick={() => nativeControl("disable")}>Disable hands-free mode</button> :
      consent ? <>
        <p>Allow continuous background microphone access while JARVIS runs, including after restart?
          Anyone nearby can trigger ordinary commands. Disable here or from the desktop at any time.</p>
        <div className="settings-actions">
          <button onClick={() => setConsent(null)}>Cancel</button>
          <button onClick={() => { nativeControl("enable", { token: consent.token, approve: true }); setConsent(null); }}>Allow background microphone</button>
        </div>
      </> : <button className="done-settings" disabled={!jarvis.online || !devices?.inputs.length || jarvis.busy}
        onClick={() => nativeControl("prepare", {device})}>Enable hands-free mode</button>}
  </dialog>;
}
