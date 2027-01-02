import React, { useEffect, useRef, useState } from "react";

// The two shells share a surface. One draws light ribbons, the other samples the surface as particles.
const vertex = `
uniform float t,energy,stream,level;
uniform vec3 base,tint;
varying vec3 point;
varying vec2 coord;
void main(){
 coord=uv;
 vec3 p=position;
 float wave=sin(p.x*4.+p.y*3.+t)*cos(p.z*4.-t*.7);
 float ripple=sin(p.z*6.+p.x*2.-t)*cos(p.y*5.+t);
 p.y+=.115*wave+.075*ripple+level*.1*sin(p.x*12.+t*6.);
 #ifdef DUST
 float arc=.5+.5*cos(uv.y*48.+t*4.+p.x*2.);
 arc*=arc;
 arc=arc*arc*arc;
 p*=1.+stream*arc*.24;
 #endif
 p*=1.+.09*wave+.055*ripple+.08*energy;
 point=(modelMatrix*vec4(p,1.)).xyz;
 gl_Position=projectionMatrix*viewMatrix*vec4(point,1.);
 gl_PointSize=1.6+.7*point.z+stream*1.2;
}`;
const fragment = `
varying vec3 point;
varying vec2 coord;
uniform float t,energy,stream,level;
uniform vec3 base,tint;
void main(){
 vec3 p=normalize(point);
 float front=smoothstep(-.45,.85,p.z);
 float y=coord.y+.018*sin(point.x*7.+t+point.z*2.);
 float band=.5+.5*sin(y*30.+t+point.x*3.);
 float flow=band*band;
 flow*=flow;
 vec3 col=mix(base,tint,smoothstep(-.75,.5,p.y-p.x*.48+.28*band));
 #ifdef DUST
 gl_FragColor=vec4(col+.23,.17+.55*front+stream*flow*.4);
 #else
 float edge=1.-abs(p.z);
 edge=edge*edge*edge;
 float filament=.5+.5*cos(y*410.);
 filament=filament*filament*filament;
 filament=filament*filament*filament;
 float light=.045+.47*edge+.24*flow+filament*(.19+.78*flow);
 gl_FragColor=vec4(col+vec3(.32,.25,.1)*flow,light*(.4+.8*front+energy*.4));
 #endif
}`;

// Target colour, highlight, rotation speed, ring tilt and luminous streams.
const modes = {
  standby:       [0x116bad, 0x4ee8ff, .28, 0, 0],
  wake_detected: [0x00cfff, 0xd7ffff, 1.9, .33, .85],
  follow_up:     [0x1180cf, 0x61eaff, .7, .1, .07],
  transcribing:  [0x447dff, 0x9ceeff, 1.32, .4, .6],
  executing:     [0x1263ff, 0xffb14f, 1.5, .27, .55],
  confirmation_required: [0x145eef, 0xffbf72, .57, .12, 0],
  idle:          [0x324fff, 0x39f6ff, .64, 0, 0],
  listening:     [0x138fff, 0x73ffff, 1.1, .12, 0],
  understanding: [0x546fff, 0x8bfcff, 1.5, .6, .2],
  thinking:      [0x4824fb, 0xcc72ff, 1.7, .3, .35],
  generating:    [0x5365ff, 0x5afffe, 1.5, .13, 1],
  speaking:      [0x0299ae, 0x59ffcf, 1.2, .1, .15],
  error:         [0xc12456, 0xff866d, .68, .08, 0],
};

// FPS, drawing buffer cap, DPR, visible particle count.
const profiles = {
  Eco: [15, 330, 1, 3800], Balanced: [30, 640, 1.25, 9600], High: [60, 900, 1.6, 15600],
};
const angles = [1.23, 1.32, .36];

function Core({ paused, pulse, quality, voiceState = "idle", audioLevel }) {
  const host = useRef(),
    control = useRef({}),
    [fallback, fail] = useState(false);
  useEffect(() => {
    control.current.mode = modes[voiceState] || modes.idle;
  }, [voiceState]);
  useEffect(() => {
    control.current.quality = quality;
    control.current.configure?.();
  }, [quality]);
  useEffect(() => {
    control.current.stopped = paused;
    control.current.pause?.(paused);
  }, [paused]);
  useEffect(() => {
    if (pulse) control.current.flash?.();
  }, [pulse]);
  useEffect(() => {
    const el = host.current;
    let disposed = false,
      clean;
    import("three")
      .then((T) => {
        if (disposed) return;
        const canvas = document.createElement("canvas");
        const context = canvas.getContext("webgl2", {
          alpha: true,
          antialias: false,
          powerPreference: "low-power",
        });
        if (!context) {
          fail(true);
          return;
        }
        const renderer = new T.WebGLRenderer({
          canvas,
          context,
          alpha: true,
          antialias: false,
          powerPreference: "low-power",
        });
        const debug = context.getExtension("WEBGL_debug_renderer_info");
        const software = debug && /swiftshader|llvmpipe|software/i.test(context.getParameter(debug.UNMASKED_RENDERER_WEBGL));
        // CPU rasterizers share cores with Ollama. Keep the same scene at lower cost.
        canvas.dataset.software = String(!!software);
        el.append(canvas);
        const scene = new T.Scene(),
          camera = new T.OrthographicCamera(-1.83, 1.83, 1.83, -1.83, 0.1, 20);
        camera.position.z = 6;
        const group = new T.Group();
        scene.add(group);
        const uniforms = {
          t: { value: 0 }, energy: { value: 0 }, level: { value: 0 }, stream: { value: 0 },
          base: { value: new T.Color(modes.idle[0]) }, tint: { value: new T.Color(modes.idle[1]) },
        };
        const target = new T.Color();
        let speed = .64, tilt = 0;
        for (const dust of [false, true]) {
          const geo = new T.SphereGeometry(
            1,
            dust ? (software ? 100 : 168) : (software ? 32 : 72),
            dust ? (software ? 52 : 92) : (software ? 20 : 52),
          );
          if (dust) {
            // A coprime stride keeps every prefix spread across both hemispheres.
            const count = geo.attributes.position.count;
            const index = new Uint16Array(count);
            for (let i = 0; i < count; i++) index[i] = i * 7919 % count;
            geo.setIndex(new T.BufferAttribute(index, 1));
          }
          geo.deleteAttribute("normal");
          const material = new T.ShaderMaterial({
            uniforms,
            defines: dust ? { DUST: 1 } : {},
            vertexShader: vertex,
            fragmentShader: fragment,
            transparent: true,
            side: T.DoubleSide,
            depthWrite: false,
            blending: T.AdditiveBlending,
          });
          material.forceSinglePass = true;
          group.add(
            dust ? new T.Points(geo, material) : new T.Mesh(geo, material),
          );
        }
        const rings = [];
        for (let i = 0; i < 3; i++) {
          const ring = new T.Group();
          ring.rotation.set(0, 0, [-0.44, 0.42, 0.08][i]);
          const orbit = new T.Group();
          orbit.rotation.x = [1.23, 1.32, 0.36][i];
          ring.add(orbit);
          scene.add(ring);
          const radius = [1.73, 1.58, 1.3][i];
          const path = new T.EllipseCurve(0, 0, radius, radius).getPoints(software ? 100 : 240);
          orbit.add(
            new T.Line(
              new T.BufferGeometry().setFromPoints(path),
              new T.LineBasicMaterial({
                color: i === 1 ? 0x9984ff : 0x65eaff,
                transparent: true,
                opacity: i === 2 ? 0.17 : 0.39,
              }),
            ),
          );
          const dot = new T.Mesh(
            new T.SphereGeometry(0.021, software ? 6 : 12, software ? 4 : 10),
            new T.MeshBasicMaterial({ color: 0xbbfcff }),
          );
          dot.position.x = radius;
          orbit.add(dot);
          rings.push(orbit);
        }
        let interval = 1000 / 30, width = 0, inView = true;
        let id,
          last = 0,
          x = 0,
          y = 0,
          stopped = control.current.stopped;
        function draw() {
          const t = uniforms.t.value;
          group.rotation.set(
            0.23 + 0.17 * Math.sin(t * 0.61) + y,
            t * 0.23 + x,
            -0.32 + 0.22 * Math.sin(t * 0.42),
          );
          for (let i = 0; i < rings.length; i++) {
            const ring = rings[i];
            ring.rotation.x = angles[i] + tilt * Math.sin(t * 2 + i);
            ring.rotation.z = i * 2.65 + t * (i === 1 ? -.54 : .43);
          }
          renderer.render(scene, camera);
        }
        function frame(now) {
          if (stopped || document.hidden || disposed || !inView) return;
          id = requestAnimationFrame(frame);
          if (!width || now - last < interval - 1) return;
          const dt = Math.min(0.1, (now - last) / 1000);
          last = now;
          const [base, tint, velocity, ringTilt, stream] = control.current.mode || modes.idle;
          const step = dt * 5;
          speed += step * (velocity - speed);
          tilt += step * (ringTilt - tilt);
          const level = audioLevel.current;
          if (control.current.level !== level) {
            el.style.setProperty("--audio-level", level);
            control.current.level = level;
          }
          uniforms.level.value += step * (level - uniforms.level.value);
          uniforms.base.value.lerp(target.set(base), step);
          uniforms.tint.value.lerp(target.set(tint), step);
          uniforms.stream.value += step * (stream - uniforms.stream.value);
          uniforms.t.value += dt * speed;
          uniforms.energy.value = Math.max(
            0,
            uniforms.energy.value - dt * 1.45,
          );
          draw();
        }
        function resume() {
          cancelAnimationFrame(id);
          frame(performance.now());
        }
        control.current.pause = (v) => {
          stopped = v;
          resume();
        };
        control.current.flash = () => {
          if (!stopped) uniforms.energy.value = 1;
        };
        function configure() {
          let profile = control.current.quality;
          if (software && profile === "High") profile = "Balanced";
          const [fps, cap, dpr, count] = profiles[profile] || profiles.Balanced;
          const eco = profile === "Eco";
          interval = 1000 / (software ? (eco ? 6 : 12) : fps);
          group.children[1].geometry.setDrawRange(0, software ? Math.floor(count * .32) : count);
          rings[2].visible = !eco;
          canvas.dataset.quality = profile;
          width = el.clientWidth;
          if (!width || document.hidden || !inView) return;
          const size = Math.min(software ? (eco ? 152 : 224) : cap, Math.round(width * Math.min(dpr, devicePixelRatio)));
          if (canvas.width !== size) renderer.setSize(size, size, false);
          draw();
        }
        control.current.configure = configure;
        const resize = new ResizeObserver(configure);
        resize.observe(el);
        function move(e) {
          const rect = el.getBoundingClientRect();
          x = (e.clientX - rect.left) / rect.width - 0.5;
          y = (e.clientY - rect.top) / rect.height - 0.5;
        }
        el.addEventListener("pointermove", move);
        function visibility() {
          configure();
          resume();
        }
        // On small screens the orb may scroll entirely out of view.
        const viewport = new IntersectionObserver(([entry]) => {
          if (disposed || entry.isIntersecting === inView) return;
          inView = entry.isIntersecting;
          visibility();
        });
        viewport.observe(el);
        document.addEventListener("visibilitychange", visibility);
        resume();
        clean = () => {
          resize.disconnect();
          viewport.disconnect();
          cancelAnimationFrame(id);
          el.removeEventListener("pointermove", move);
          document.removeEventListener("visibilitychange", visibility);
          scene.traverse((o) => {
            o.geometry?.dispose();
            o.material?.dispose();
          });
          renderer.dispose();
          canvas.remove();
        };
      })
      .catch(() => {
        if (!disposed) fail(true);
      });
    return () => {
      disposed = true;
      clean?.();
    };
  }, []);
  return (
    <div
      className={"core voice-" + voiceState + (paused ? " paused" : "") + (fallback ? " fallback" : "")}
      data-quality={quality}
      ref={host}
      aria-hidden="true"
    >
      <div className="ticks" />
      <div className="voice-waves" />
      <div className="voice-bars" />
    </div>
  );
}

export default React.memo(Core);
