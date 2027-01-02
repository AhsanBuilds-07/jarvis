import React, { useEffect, useRef } from "react";
import { X, RefreshCw, SlidersHorizontal } from "lucide-react";

function Range({ label, value, min, max, step, change }) {
  return <label>{label}<output>{value.toFixed(2)}</output>
    <input type="range" min={min} max={max} step={step} value={value} onChange={e => change(+e.target.value)} />
  </label>;
}

export default function Settings({ jarvis, close }) {
  const { ai, options, configure, wake, voice, changeVoice, refresh } = jarvis;
  const eco = jarvis.quality === "Eco";
  const modal = useRef();
  useEffect(() => { modal.current.showModal(); }, []);
  const set = change => configure({ ...options, ...change });
  const speak = change => changeVoice({ ...voice, ...change });
  return <dialog className="voice-settings" ref={modal} onClose={close} aria-label="Assistant settings">
    <div className="chat-head"><SlidersHorizontal />Assistant settings
      <button title="Close settings" onClick={close}><X /></button>
    </div>
    <div className="settings-title">Local AI <button title="Refresh models" onClick={refresh}><RefreshCw /></button></div>
    <div className="model-state" role="status">
      {jarvis.status} · {jarvis.model}
      {ai?.ready && jarvis.loaded != null && !jarvis.busy && (jarvis.loaded ? " · In memory" : " · Unloaded")}
    </div>
    {eco && <small>Eco uses qwen3:1.7b, 2048 tokens and direct replies. Your model, context and thinking preferences resume when you leave Eco.</small>}
    {options && <>
      <label>Model
        <select aria-label="Model" disabled={eco} value={eco ? "qwen3:1.7b" : options.model} onChange={e => set({ model: e.target.value, thinking: false })}>
          {[...new Set([eco ? "qwen3:1.7b" : options.model, ...(ai?.models || [])])].map(m => <option key={m}>{m}</option>)}
        </select>
      </label>
      <div className="settings-grid">
        {[
          ["language", "Response language", ["Auto", "English", "Hindi", "Hinglish"]],
          ["length", "Response length", ["Auto", "Brief", "Detailed"]],
          ["context", "Context tokens", [2048, 4096, 8192]],
          ["personality", "Personality", ["Professional", "Friendly", "Tutor"]],
        ].map(([key, label, values]) => <label key={key}>{label}
          <select disabled={eco && key === "context"} value={eco && key === "context" ? 2048 : options[key]} onChange={e => set({ [key]: key === "context" ? +e.target.value : e.target.value })}>
            {values.map(v => <option key={v}>{v}</option>)}
          </select>
        </label>)}
      </div>
      <Range label="Temperature" value={options.temperature} min={0} max={1} step={.05} change={temperature => set({temperature})} />
      <label className="wake-toggle"><input type="checkbox" checked={!eco && (ai?.direct_model ? options.thinking : !!(ai?.required || (ai?.thinking && options.thinking)))}
        disabled={eco || (!ai?.thinking && !ai?.direct_model)} onChange={e => set({ thinking: e.target.checked })} />Thinking mode</label>
      {ai?.direct_model ? <small>This 4B release requires thinking. With thinking off, JARVIS uses the installed {ai.direct_model}.</small> :
        ai?.required && <small>This model requires thinking. Select qwen3:1.7b for faster replies.</small>}
    </>}
    {!ai?.ready && <small>{ai?.message || "Checking local models…"}</small>}
    <div className="settings-title">Performance</div>
    <div className="settings-grid">
      <label>Animation quality
        <select value={jarvis.quality} onChange={e => jarvis.changeQuality(e.target.value)}>
          {["Eco", "Balanced", "High"].map((name, i) =>
            <option key={name} value={name}>{name} · {15 * 2 ** i} FPS</option>)}
        </select>
      </label>
      {options && <label>Model idle timeout
        <select disabled={eco && options.eco_unload} value={eco && options.eco_unload ? 0 : options.keep_alive}
          onChange={e => set({ keep_alive: +e.target.value })}>
          {[...new Set([0, 15, 30, 60, 120, 300, 600, 900, options.keep_alive])].sort((a,b) => a-b).map(s =>
            <option value={s} key={s}>{!s ? "Immediate" : s % 60 ? s + " seconds" : s/60 + " min"}</option>)}
        </select>
      </label>}
    </div>
    {options && eco && <label className="wake-toggle">
      <input type="checkbox" checked={options.eco_unload} onChange={e => set({ eco_unload: e.target.checked })} />
      Unload immediately in Eco Mode
    </label>}
    <small>Changes apply to the next request. The core slows during inference.</small>
    {jarvis.stats && <small>{jarvis.stats.available_mib} MiB available · Python {jarvis.stats.jarvis_mib} MiB</small>}
    <div className="settings-actions">
      <button onClick={jarvis.unload} disabled={!ai?.ready || jarvis.busy || jarvis.loaded === false}>Unload model</button>
      <button onClick={() => { jarvis.reset("clear_chat"); close(); }} disabled={!jarvis.messages.length}>Clear history</button>
    </div>
    {jarvis.modelNotice && <small role="status">{jarvis.modelNotice}</small>}
    <div className="settings-title">Voice</div>
    <label className="wake-toggle"><input type="checkbox" checked={voice.enabled} onChange={e => speak({ enabled: e.target.checked })} />Speak responses</label>
    <div className="settings-grid">
      <Range label="Speed" value={voice.rate} min={.6} max={1.4} step={.1} change={rate => speak({rate})} />
      <Range label="Volume" value={voice.volume} min={0} max={1} step={.05} change={volume => speak({volume})} />
    </div>
    <button className="voice-link" onClick={() => { close(); jarvis.openVoice(); }}>Hands-free voice and microphone</button>
    <small>{jarvis.native.enabled ? "Background voice uses local Piper settings from .env." : wake}</small>
    <button className="done-settings" onClick={close}>Done</button>
  </dialog>;
}
