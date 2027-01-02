// Run with JARVIS on loopback. Chrome gets an isolated, temporary profile.
import { chromium } from "playwright-core";
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";

const base = "http://127.0.0.1:8765/";
const browser = await chromium.launch({ executablePath: process.env.CHROME_BIN || "/usr/bin/google-chrome", headless: true });
try {
  const page = await browser.newPage({ viewport: { width: 1366, height: 768 } });
  const failures = [];
  page.on("pageerror", err => console.error(err.message));
  page.on("pageerror", error => failures.push(error.message));
  page.on("console", message => {
    if (message.type() === "error") failures.push(message.text().slice(0,300));
  });
  page.setDefaultTimeout(15000);
  await page.addInitScript(() => {
    // Replace capture before app code loads. No microphone permissions.
    window.captures = 0;
    window.draws = 0;
    const gl = window.WebGL2RenderingContext?.prototype;
    if (gl) {
      const draw = gl.drawElements;
      gl.drawElements = function (...args) {
        window.draws++;
        return draw.apply(this, args);
      };
    }
    navigator.mediaDevices.getUserMedia = async () => {
      window.captures++;
      if (!window.synthetic) throw new DOMException("Denied", "NotAllowedError");
      const context = new AudioContext();
      const output = context.createMediaStreamDestination();
      const source = context.createBufferSource();
      source.buffer = await context.decodeAudioData(Uint8Array.from(atob(window.synthetic), c => c.charCodeAt(0)).buffer);
      source.connect(output);
      source.start(context.currentTime + .2);
      return output.stream;
    };
    const Socket = window.WebSocket;
    window.WebSocket = class extends Socket {
      constructor(...args) {
        super(...args);
        window.lastSocket = this;
      }
    };
  });
  const click = title => page.getByTitle(title, { exact: true }).click();
  const type = async text => {
    await page.getByLabel("Command", { exact: true }).fill(text);
    await page.keyboard.press("Enter");
  };
  const checkWidth = async () => assert.ok(await page.evaluate(() =>
    document.documentElement.scrollWidth <= innerWidth));
  await page.goto(base);
  await page.locator(".memory-info").waitFor();
  await page.waitForSelector(".core canvas, .core.fallback");
  await page.evaluate(() => document.fonts.ready);
  await page.waitForSelector(".tag .online");
  await checkWidth();
  await page.screenshot({ path: "/tmp/jarvis-home.png" });
  await click("Hands-free voice");
  await page.locator(".diagnostics").waitFor();
  const enable = page.getByRole("button", { name: "Enable hands-free mode" });
  await page.waitForSelector(".diagnostics [data-ready]");
  if (await enable.isEnabled()) {
    await enable.click();
    await page.getByText(/Allow continuous background/).waitFor();
    await page.getByRole("button", {name:"Cancel",exact:true}).click();
  }
  await click("Close voice");
  assert.equal(await page.evaluate(() => window.captures), 0);
  await click("Laptop controls");
  await page.waitForSelector(".automation .level");
  assert.equal(await page.locator(".automation input[type=range]").count(), 2);
  await page.screenshot({ path: "/tmp/jarvis-controls.png" });
  await page.locator(".device-details summary").click();
  await page.getByText("File manager", { exact: true }).last().waitFor();
  await page.locator(".device-details summary").click();
  await page.getByRole("button", { name: "Eco · 15" }).click();
  await page.waitForSelector('.core[data-quality="Eco"]');
  await page.waitForSelector(".tag .online");
  assert.match(await page.locator(".tag").innerText(), /1.7b/i);
  await page.getByRole("button", { name: "Balanced · 30" }).click();
  await page.getByRole("button", { name: "Study", exact:true }).click();
  await page.getByText(/Start study mode · /).waitFor();
  await page.keyboard.press("Escape");
  await page.getByText(/Cancelled. No steps/).waitFor();
  await type("Restart my laptop");
  await page.getByText("Restart this laptop").waitFor();
  assert.equal(await page.locator(".review button:focus").textContent(), "Cancel");
  await page.getByRole("button", { name: "Cancel", exact: true }).click();
  await page.getByTitle("Run command").waitFor();
  await type("Battery status");
  await page.locator(".assistant").last().getByText(/battery/i).waitFor();
  await click("Laptop controls");
  await page.getByText("Report → battery").waitFor();
  await click("Close controls");
  await click("Clear chat");
  await page.locator(".conversation").waitFor({state:"detached"});
  await click("Assistant settings");
  const quality = page.getByLabel("Animation quality");
  await quality.selectOption("Eco");
  await page.waitForSelector('.core[data-quality="Eco"]');
  assert.equal(await page.getByLabel("Model", {exact:true}).inputValue(), "qwen3:1.7b");
  assert.equal(await page.getByLabel("Model idle timeout").inputValue(), "0");
  await page.getByLabel("Unload immediately in Eco Mode").uncheck();
  await page.getByLabel("Model idle timeout").selectOption("30");
  await quality.selectOption("High");
  await page.waitForSelector('.core[data-quality="High"]');
  await quality.selectOption("Balanced");
  assert.equal(await page.getByLabel("Model idle timeout").inputValue(), "30");
  await page.waitForSelector(".tag .online");
  await page.screenshot({ path: "/tmp/jarvis-settings.png" });
  await click("Close settings");
  await page.evaluate(() => {
    window.lastSocket.onmessage({data: JSON.stringify({type:"metrics",data:{available_mib:900}})});
  });
  await page.getByText(/Low memory/).waitFor();
  if (await page.locator(".core canvas").count()) {
    assert.equal(await page.locator("canvas").count(), 1);
    await page.waitForFunction(() => window.draws > 0);
    await page.evaluate(() => {
      Object.defineProperty(document, "hidden", {value: true, configurable: true});
      document.dispatchEvent(new Event("visibilitychange"));
    });
    const hidden = await page.evaluate(() => window.draws);
    await page.waitForTimeout(400);
    assert.equal(await page.evaluate(() => window.draws), hidden);
    await page.evaluate(() => {
      delete document.hidden;
      document.dispatchEvent(new Event("visibilitychange"));
    });
    await page.waitForFunction(n => window.draws > n, hidden);
  }
  await type("Jarvis eco mode chalu karo");
  await page.getByText("Start eco mode", { exact: true }).waitFor();
  await page.getByRole("button", { name: "Confirm action" }).click();
  await page.waitForSelector('.core[data-quality="Eco"]');
  await page.getByText("Eco mode enabled.", {exact:true}).waitFor();
  await type("Return to normal mode");
  await page.getByText("Start normal mode", {exact:true}).waitFor();
  await page.getByRole("button", { name: "Confirm action" }).click();
  await page.waitForSelector('.core[data-quality="Balanced"]');
  await page.getByTitle("Run command").waitFor();
  await click("Clear chat");
  await page.locator(".conversation").waitFor({state:"detached"});
  await click("Pause animation");
  await click("Resume animation");
  await type("Add a task to learn PostgreSQL.");
  await page.getByText("Task added. learn PostgreSQL").waitFor();
  await page.reload();
  await page.locator(".task .box").click();
  await page.locator(".task .done").waitFor();
  await click("Delete task");
  await page.getByText("No tasks yet").waitFor();
  await page.getByText("System status", { exact: true }).click();
  await page.locator(".assistant").waitFor();
  await click("Assistant settings");
  await page.locator("select").first().selectOption("qwen3:1.7b");
  await page.getByRole("button", { name: "Done" }).click();
  await page.waitForSelector(".tag .online");
  await click("Clear chat");
  await page.locator(".conversation").waitFor({state:"detached"});
  await type("Hello Jarvis, who are you?");
  await page.getByTitle("Stop generating").waitFor();
  await click("Stop generating");
  await page.getByTitle("Run command").waitFor();
  await click("New chat");
  await page.locator(".history-empty").waitFor();
  // Render adversarial Markdown in the actual event handler without running a model.
  await page.evaluate(() => {
    const send = payload => window.lastSocket.onmessage({data: JSON.stringify(payload)});
    send({type:"ai_response_start"});
    const text = "Hello **Ahsan**! <img src=x onerror=alert(1)> [link](javascript:alert(1)) ![photo](https://invalid.invalid/tracker)\n\n" +
      "\x60\x60\x60python\ndef hello():\n    print('Hello')\n\x60\x60\x60";
    send({type:"ai_response_chunk", text});
    send({type:"ai_response_complete"});
  });
  await page.waitForSelector(".hljs-keyword");
  assert.equal(await page.locator(".bubble img,.bubble script,.bubble a").count(), 0);
  await page.context().grantPermissions(["clipboard-read","clipboard-write"], {origin:base});
  await click("Copy code");
  await page.getByText("Copied").waitFor();
  assert.match(await page.evaluate(() => navigator.clipboard.readText()), /^def hello/);
  await click("Copy response");
  await page.waitForFunction(async () => (await navigator.clipboard.readText()).includes("Ahsan"));
  await click("Collapse conversation");
  await checkWidth();
  await page.screenshot({ path: "/tmp/jarvis-chat.png", fullPage:true });
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.waitForSelector(".core.paused");
  for (const width of [320, 390, 768, 1024]) {
    await page.setViewportSize({ width, height: 812 });
    await checkWidth();
    await click("Laptop controls");
    assert.ok(await page.locator(".automation").evaluate(el => el.scrollWidth <= el.clientWidth));
    await click("Close controls");
    await click("Assistant settings");
    assert.ok(await page.locator(".voice-settings").evaluate(el => el.scrollWidth <= el.clientWidth));
    await click("Close settings");
    if (width === 390) await page.screenshot({path:"/tmp/jarvis-mobile.png",fullPage:true});
    await click("Expand conversation");
    await checkWidth();
    await click("Collapse conversation");
  }
  await page.evaluate(() => window.lastSocket.close());
  await page.getByText(/Connection lost/).waitFor();
  await page.waitForSelector(".tag .online");
  assert.equal(await page.locator(".bubble").count(), 0);
  await type("tasks");
  await page.getByText("You have no pending tasks.").waitFor();
  await click("Assistant settings");
  await page.getByRole("button", { name: "Clear history" }).click();
  await page.locator(".conversation").waitFor({state:"detached"});
  assert.equal(await page.evaluate(() => window.captures), 0);
  await click("Push to talk");
  await page.getByText(/permission was denied/).waitFor();
  if (process.env.TEST_PIPER) {
    const wav = execFileSync(".venv/bin/python", ["-c", "from backend.voice.text_to_speech import TextToSpeech; import base64; print(base64.b64encode(TextToSpeech().synthesize('What time is it?')).decode())"]).toString().trim();
    await page.evaluate(data => { window.synthetic = data; }, wav);
    await click("Speak responses");
    await click("Push to talk");
    await page.getByTitle("Stop listening").waitFor();
    await page.getByText(/The time is/).waitFor();
    await click("Stop speaking");
    await page.getByTitle("Stop speaking").waitFor({ state: "hidden" });
    assert.equal(await page.evaluate(() => window.captures), 2);
  }
  // Feed test-only native status events to the browser without granting capture.
  await page.evaluate(() => {
    const data = { enabled: true, state: "FOLLOW_UP", capturing: true, transcript: "Current input",
      response: "Current reply", level: .4, output: 0 };
    window.lastSocket.onmessage({ data: JSON.stringify({ type: "native_state", data }) });
  });
  await page.getByText("Listening for a follow-up").waitFor();
  await page.getByText("Current reply").waitFor();
  assert.equal(await page.getByTitle("Push to talk").isDisabled(), true);
  assert.equal(await page.locator(".amplitude span").count(), 28);
  await checkWidth();
  await page.setViewportSize({width:1366, height:768});
  await page.screenshot({path:"/tmp/jarvis65-layout.png"});
  await click("Hands-free voice");
  await page.getByRole("button", {name:"Disable hands-free mode"}).waitFor();
  await click("Close voice");
  assert.deepEqual(failures, []);
  console.log("Browser dashboard, controls, Eco, approval cancellation, tasks, settings, cancel, simulated Markdown, copy, responsive layout and reconnect OK.");
} finally {
  await browser.close();
}
