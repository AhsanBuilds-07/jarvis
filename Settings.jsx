import React, { useEffect, useRef } from "react";
import { X, RefreshCw, SlidersHorizontal } from "lucide-react";

function Range({ label, value, min, max, step, change }) {
  return <label>{label}<output>{value.toFixed(2)}</output>
    <input type="range" min={min} max={max} step={step} value={value} onChange={e => change(+e.target.value)} />
  </label>;
}

export default function Settings({ jarvis, close }) {
  const { ai, options, configure, wake, voice, changeVoice, refresh } = jarvis;
  const modal = useRef();
  useEffect(() => { modal.current.showModal(); }, []);
  const set = change => configure({ ...options, ...change });
  const speak = change => changeVoice({ ...voice, ...change });
  return <dialog className="voice-settings" ref={modal} onClose={close} aria-label="Assistant settings">
    <div className="chat-head"><SlidersHorizontal />Assistant settings
      <button title="Close settings" onClick={close}><X /></button>
    </div>
    <div className="settings-title">Local AI <button title="Refresh models" onClick={refresh}><RefreshCw /></button></div>
    {options && <>
      <label>Model
        <select value={options.model} onChange={e => set({ model: e.target.value, thinking: false })}>
          {[...new Set([options.model, ...(ai?.models || [])])].map(m => <option key={m}>{m}</option>)}
        </select>
      </label>
      <div className="settings-grid">
        {[
          ["language", "Response language", ["Auto", "English", "Hindi", "Hinglish"]],
          ["length", "Response length", ["Auto", "Brief", "Detailed"]],
          ["context", "Context tokens", [2048, 4096, 8192]],
          ["personality", "Personality", ["Professional", "Friendly", "Tutor"]],
        ].map(([key, label, values]) => <label key={key}>{label}
          <select value={options[key]} onChange={e => set({ [key]: key === "context" ? +e.target.value : e.target.value })}>
            {values.map(v => <option key={v}>{v}</option>)}
          </select>
        </label>)}
      </div>
      <Range label="Temperature" value={options.temperature} min={0} max={1} step={.05} change={temperature => set({temperature})} />
      <label className="wake-toggle"><input type="checkbox" checked={ai?.direct_model ? options.thinking : !!(ai?.required || (ai?.thinking && options.thinking))}
        disabled={!ai?.thinking && !ai?.direct_model} onChange={e => set({ thinking: e.target.checked })} />Thinking mode</label>
      {ai?.direct_model ? <small>This 4B release requires thinking. With thinking off, JARVIS uses the installed {ai.direct_model}.</small> :
        ai?.required && <small>This model requires thinking. Select qwen3:1.7b for faster replies.</small>}
    </>}
    {!ai?.ready && <small>{ai?.message || "Checking local models…"}</small>}
    <div className="settings-title">Voice</div>
    <label className="wake-toggle"><input type="checkbox" checked={voice.enabled} onChange={e => speak({ enabled: e.target.checked })} />Speak responses</label>
    <div className="settings-grid">
      <Range label="Speed" value={voice.rate} min={.6} max={1.4} step={.1} change={rate => speak({rate})} />
      <Range label="Volume" value={voice.volume} min={0} max={1} step={.05} change={volume => speak({volume})} />
    </div>
    <label className="wake-toggle"><input type="checkbox" disabled />“Hey Jarvis” wake word</label>
    <small>{wake || "Push-to-talk only."}</small>
    <button className="done-settings" onClick={close}>Done</button>
  </dialog>;
}
