import React, { useEffect, useRef, useState } from "react";

// The two shells share a surface. One draws light ribbons, the other samples the surface as particles.
const vertex = `
uniform float t,energy;
varying vec3 point;
varying vec2 coord;
void main(){
 coord=uv;
 vec3 p=position;
 float wave=sin(p.x*4.+p.y*3.+t)*cos(p.z*4.-t*.7);
 float ripple=sin(p.z*6.+p.x*2.-t)*cos(p.y*5.+t);
 p.y+=.115*wave+.075*ripple;
 p*=1.+.09*wave+.055*ripple+.08*energy;
 point=(modelMatrix*vec4(p,1.)).xyz;
 gl_Position=projectionMatrix*viewMatrix*vec4(point,1.);
 gl_PointSize=1.6+.7*point.z;
}`;
const fragment = `
varying vec3 point;
varying vec2 coord;
uniform float t,energy;
void main(){
 vec3 p=normalize(point);
 float front=smoothstep(-.45,.85,p.z);
 float edge=pow(1.-abs(p.z),3.);
 float y=coord.y+.018*sin(point.x*7.+t+point.z*2.);
 float band=.5+.5*sin(y*30.+t+point.x*3.);
 float flow=pow(band,4.);
 float filament=pow(.5+.5*cos(y*410.),9.);
 float light=.045+.47*edge+.24*flow+filament*(.19+.78*flow);
 vec3 col=mix(vec3(.25,.12,1.),vec3(.03,.94,1.),smoothstep(-.75,.5,p.y-p.x*.48+.28*band));
 #ifdef DUST
 gl_FragColor=vec4(col+.25,.18+.56*front);
 #else
 gl_FragColor=vec4(col+vec3(.32,.25,.1)*flow,light*(.4+.8*front+energy*.4));
 #endif
}`;

export default function Core({ paused, pulse, voiceState = "idle", audioLevel = 0 }) {
  const host = useRef(),
    control = useRef({}),
    [fallback, fail] = useState(false);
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
          antialias: true,
        });
        if (!context) {
          fail(true);
          return;
        }
        const renderer = new T.WebGLRenderer({
          canvas,
          context,
          alpha: true,
          antialias: true,
        });
        el.append(canvas);
        const scene = new T.Scene(),
          camera = new T.OrthographicCamera(-1.83, 1.83, 1.83, -1.83, 0.1, 20);
        camera.position.z = 6;
        const group = new T.Group();
        scene.add(group);
        const uniforms = { t: { value: 0 }, energy: { value: 0 } };
        for (const dust of [false, true]) {
          const geo = new T.SphereGeometry(
            1,
            dust ? 215 : 144,
            dust ? 116 : 100,
          );
          if (dust) geo.setIndex(null);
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
          const path = new T.EllipseCurve(0, 0, radius, radius).getPoints(240);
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
            new T.SphereGeometry(0.021, 12, 10),
            new T.MeshBasicMaterial({ color: 0xbbfcff }),
          );
          dot.position.x = radius;
          orbit.add(dot);
          rings.push(orbit);
        }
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
          rings.forEach(
            (ring, i) =>
              (ring.rotation.z = i * 2.65 + t * (i === 1 ? -0.54 : 0.43)),
          );
          renderer.render(scene, camera);
        }
        function frame(now) {
          if (stopped || document.hidden || disposed) return;
          id = requestAnimationFrame(frame);
          if (now - last < 32) return;
          const dt = Math.min(0.06, (now - last) / 1000);
          last = now;
          uniforms.t.value += dt * 0.86;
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
        const resize = new ResizeObserver(() => {
          const size = el.clientWidth;
          renderer.setSize(
            Math.min(920, Math.round(size * Math.min(1.65, devicePixelRatio))),
            Math.min(920, Math.round(size * Math.min(1.65, devicePixelRatio))),
            false,
          );
          draw();
        });
        resize.observe(el);
        function move(e) {
          const rect = el.getBoundingClientRect();
          x = (e.clientX - rect.left) / rect.width - 0.5;
          y = (e.clientY - rect.top) / rect.height - 0.5;
        }
        el.addEventListener("pointermove", move);
        document.addEventListener("visibilitychange", resume);
        resume();
        clean = () => {
          resize.disconnect();
          cancelAnimationFrame(id);
          el.removeEventListener("pointermove", move);
          document.removeEventListener("visibilitychange", resume);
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
      className={"core voice-" + voiceState + (fallback ? " fallback" : "")}
      ref={host}
      aria-hidden="true"
    >
      <div className="ticks" />
      <div className="voice-waves" style={{ "--audio-level": audioLevel }} />
      <div className="voice-bars" style={{ "--audio-level": audioLevel }} />
    </div>
  );
}
