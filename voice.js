// A new turn invalidates queued audio, including callbacks from old playback.
export function createVoice(setSpeaking, setLevel, setError) {
  let context, player, queue = [], busy = false, epoch = 0, frame;
  let recording, stream, capture, timer, captureFrame, captureEpoch = 0;
  function meter(node, record = false) {
    const analyser = node.context.createAnalyser();
    analyser.fftSize = 256;
    node.connect(analyser);
    const values = new Uint8Array(analyser.fftSize);
    let quiet = 0, previous = 0;
    function tick(now) {
      if (record) captureFrame = requestAnimationFrame(tick);
      else frame = requestAnimationFrame(tick);
      if (now - previous < 48) return;
      previous = now;
      analyser.getByteTimeDomainData(values);
      const level = Math.min(1, values.reduce((sum, value) => sum + Math.abs(value - 128), 0) / values.length / 36);
      setLevel(level);
      if (record) {
        if (level > .035) quiet = 0;
        else quiet ||= now;
        if (quiet && now - quiet > 1400) end();
      }
    }
    tick(performance.now());
  }
  function unlock() {
    if (window.AudioContext) {
      context ||= new AudioContext();
      context.resume().catch(() => {});
    }
  }
  function stop() {
    epoch++;
    queue = [];
    busy = false;
    cancelAnimationFrame(frame);
    player?.stop();
    player?.disconnect();
    player = null;
    window.speechSynthesis?.cancel();
    setSpeaking(false);
    setLevel(0);
  }
  async function next() {
    if (busy || !queue.length) return;
    const { event, options } = queue.shift();
    const current = epoch;
    busy = true;
    const finished = () => {
      if (epoch !== current) return;
      cancelAnimationFrame(frame);
      player?.disconnect();
      player = null;
      setLevel(0);
      setSpeaking(false);
      busy = false;
      next();
    };
    if (event.data && context?.state === "running") {
      try {
        const bytes = Uint8Array.from(atob(event.data), c => c.charCodeAt(0));
        const buffer = await context.decodeAudioData(bytes.buffer);
        if (current !== epoch) return;
        player = context.createBufferSource();
        player.buffer = buffer;
        player.connect(context.destination);
        player.onended = finished;
        player.start();
        meter(player);
        setSpeaking(true);
        return;
      } catch {
        if (current !== epoch) return;
      }
    }
    const lang = /[\u0900-\u097f]/.test(event.text) ? "hi" : "en";
    const local = window.speechSynthesis?.getVoices().find(v => v.localService && v.lang.startsWith(lang));
    if (!local) {
      setError("No local " + (lang === "hi" ? "Hindi" : "English") + " voice. Check Piper or your browser voices.");
      finished();
      return;
    }
    const utterance = new SpeechSynthesisUtterance(event.text);
    utterance.voice = local;
    utterance.rate = options.rate;
    utterance.volume = options.volume;
    utterance.onend = utterance.onerror = finished;
    utterance.onstart = () => current === epoch && setSpeaking(true);
    utterance.onboundary = () => current === epoch && setLevel(.45);
    window.speechSynthesis.speak(utterance);
  }
  function end(discard = false) {
    clearTimeout(timer);
    cancelAnimationFrame(captureFrame);
    if (discard) captureEpoch++;
    if (recording?.state === "recording") recording.stop();
    stream?.getTracks().forEach(track => track.stop());
    capture?.close();
    stream = capture = recording = null;
    setLevel(0);
  }
  async function listen(start, submit, fail) {
    stop();
    const ticket = ++captureEpoch;
    try {
      const mic = await navigator.mediaDevices.getUserMedia({
        audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true },
      });
      if (ticket !== captureEpoch) {
        mic.getTracks().forEach(t => t.stop());
        return;
      }
      stream = mic;
      capture = new AudioContext();
      const chunks = [];
      recording = new MediaRecorder(mic);
      recording.ondataavailable = e => e.data.size && chunks.push(e.data);
      recording.onstop = async () => {
        if (ticket !== captureEpoch) return;
        const data = await new Blob(chunks).arrayBuffer();
        chunks.length = 0;
        if (ticket === captureEpoch) submit(data);
      };
      recording.onerror = () => {
        end(true);
        fail("Recording failed.");
      };
      recording.start(250);
      start();
      meter(capture.createMediaStreamSource(mic), true);
      timer = setTimeout(() => end(), 60000);
    } catch (error) {
      if (ticket !== captureEpoch) return;
      end(true);
      fail(error.name === "NotAllowedError" ? "Microphone permission was denied." : "Microphone is unavailable.");
    }
  }
  function release() {
    context?.close();
    context = null;
  }
  return { unlock, listen, end, stop, release, enqueue(event, options) {
    if (queue.length >= 16) return;
    queue.push({ event, options });
    next();
  }};
}
