// Test-only, isolated Chrome. No automation browser is launched by the product.
import { chromium } from "playwright-core";
import { readFileSync } from "node:fs";
const browser = await chromium.launch({ executablePath: process.env.CHROME_BIN || "/usr/bin/google-chrome" });
try {
  const page = await browser.newPage({ viewport: { width: 1366, height: 768 } });
  await page.addInitScript(() => {
    // The one indexed Points mesh is drawn once per frame.
    window.orbFrames = 0;
    const gl = WebGL2RenderingContext.prototype;
    const draw = gl.drawElements;
    gl.drawElements = function (mode, ...args) {
      if (mode === this.POINTS) window.orbFrames++;
      return draw.call(this, mode, ...args);
    };
  });
  await page.goto("http://127.0.0.1:8765/");
  await page.waitForSelector(".core canvas");
  const canvas = page.locator(".core canvas");
  console.log("Backend", await canvas.evaluate(el => {
    const gl = el.getContext("webgl2");
    const info = gl.getExtension("WEBGL_debug_renderer_info");
    return info ? gl.getParameter(info.UNMASKED_RENDERER_WEBGL) : "unknown";
  }));
  if (process.env.TEST_ECO) {
    await page.getByTitle("Assistant settings").click();
    await page.getByLabel("Animation quality").selectOption("Eco");
    await page.getByTitle("Close settings").click();
  }
  if (process.env.TEST_PAUSED) await page.getByTitle("Pause animation").click();
  console.log("Quality", await canvas.getAttribute("data-quality"), "size", await canvas.getAttribute("width"));
  const cdp = await browser.newBrowserCDPSession();
  const sample = async () => {
    const { processInfo } = await cdp.send("SystemInfo.getProcessInfo");
    const totals = {};
    for (const p of processInfo) {
      if (!["renderer","GPU"].includes(p.type)) continue;
      const m = totals[p.type] ||= { cpu: 0, rss: 0 };
      m.cpu += p.cpuTime;
      m.rss += Number(readFileSync("/proc/"+p.id+"/status","utf8").match(/VmRSS:\s+(\d+)/)[1])/1024;
    }
    return totals;
  };
  await page.waitForTimeout(2500);
  const first = await sample();
  const frames = await page.evaluate(() => window.orbFrames);
  const start = Date.now();
  await page.waitForTimeout(8000);
  const end = await sample();
  const drawn = await page.evaluate(() => window.orbFrames) - frames;
  console.log("Orb FPS", (1000 * drawn / (Date.now() - start)).toFixed(1));
  if (process.env.TEST_PAUSED ? drawn !== 0 : drawn === 0) throw new Error("Unexpected animation state");
  for (const [type, value] of Object.entries(end)) {
    console.log(type, "RSS MiB", value.rss.toFixed(1), "CPU % of one core", ((value.cpu-first[type].cpu)*100000/(Date.now()-start)).toFixed(1));
  }
  console.log("JS heap MiB", await page.evaluate(() => performance.memory.usedJSHeapSize / 2**20));
} finally { await browser.close(); }
