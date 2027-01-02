import React, { memo, useEffect, useRef, useState } from "react";
import Markdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { createLowlight } from "lowlight";
import python from "highlight.js/lib/languages/python";
import javascript from "highlight.js/lib/languages/javascript";
import typescript from "highlight.js/lib/languages/typescript";
import sql from "highlight.js/lib/languages/sql";
import bash from "highlight.js/lib/languages/bash";
import java from "highlight.js/lib/languages/java";
import cpp from "highlight.js/lib/languages/cpp";
import json from "highlight.js/lib/languages/json";
import { Check, Copy, Maximize2, Minimize2, MessageSquarePlus, RotateCcw, Trash2 } from "lucide-react";

const highlighter = createLowlight({ python, javascript, typescript, sql, bash, java, cpp, json });
const elements = ["p", "strong", "em", "del", "ul", "ol", "li", "blockquote", "br", "hr", "h1", "h2", "h3", "h4", "pre", "code", "table", "thead", "tbody", "tr", "th", "td"];

function CopyButton({ text, label }) {
  const [result, setResult] = useState("");
  return <button title={label} aria-label={label} onClick={async () => {
    try {
      await navigator.clipboard.writeText(text);
      setResult("Copied");
    } catch {
      setResult("Select text to copy");
    }
    setTimeout(() => setResult(""), 1700);
  }}>{result === "Copied" ? <Check /> : <Copy />}{result || (label === "Copy code" && label)}</button>;
}

// Only render text nodes and token spans. No HTML insertion, links or media.
function highlight(nodes) {
  return nodes.map((node, index) => node.type === "text" ? node.value :
    <span key={index} className={node.properties?.className?.join(" ")}>{highlight(node.children)}</span>);
}

function CodeBlock({ children }) {
  const language = children.props.className?.match(/language-([\w+-]+)/)?.[1] || "text";
  const text = String(children.props.children).replace(/\n$/, "");
  let content = text;
  if (text.length < 16000 && highlighter.registered(language)) {
    content = highlight(highlighter.highlight(language, text).children);
  }
  return <div className="snippet">
    <div>{language}<CopyButton text={text} label="Copy code" /></div>
    <pre><code>{content}</code></pre>
  </div>;
}

const Bubble = memo(function Bubble({ item, retry }) {
  const user = item.role === "user";
  return <div className={"bubble " + item.role}>
    <div className="bubble-head">
      {user ? "YOU" : "JARVIS"}
      {!user && item.text && <CopyButton text={item.text} label="Copy response" />}
      {retry && <button title="Regenerate response" onClick={retry}><RotateCcw /></button>}
    </div>
    {item.ai ? <Markdown skipHtml allowedElements={elements} unwrapDisallowed
      remarkPlugins={[remarkGfm]} components={item.done ? { pre: CodeBlock } : {}}>
      {item.text}
    </Markdown> : <div className="plain">{item.text}</div>}
    {item.timing && <div className="timing">
      {item.timing.model} · {(item.timing.first_ms / 1000).toFixed(1)}s to first text
      {" · " + (item.timing.total_ms / 1000).toFixed(1) + "s total"}
      {item.timing.tokens_per_second && " · " + item.timing.tokens_per_second + " tokens/s"}
      {item.timing.voice_ms && " · " + (item.timing.voice_ms / 1000).toFixed(1) + "s from voice"}
    </div>}
    {item.note && <div className="note">{item.note}</div>}
  </div>;
});

export default function Chat({ messages, expanded, expand, reset, retry, busy }) {
  const list = useRef();
  const follow = useRef(true);
  useEffect(() => {
    const el = list.current;
    if (follow.current || messages.at(-1)?.role === "user") el.scrollTop = el.scrollHeight;
  }, [messages, expanded]);
  return <section className="conversation" aria-label="Conversation">
    <div className="chat-head">
      <span>Conversation</span>
      <button title="New chat" onClick={() => reset("new_chat")}><MessageSquarePlus />New chat</button>
      <button title="Clear chat" onClick={() => reset("clear_chat")}><Trash2 /></button>
      <button title={expanded ? "Collapse conversation" : "Expand conversation"} onClick={() => expand(!expanded)}>
        {expanded ? <Minimize2 /> : <Maximize2 />}
      </button>
    </div>
    <div className="conversation-list" ref={list} role="log" aria-live="off" onScroll={({ currentTarget: el }) => {
      follow.current = el.scrollHeight - el.scrollTop - el.clientHeight < 54;
    }}>
      {!messages.length && <div className="history-empty">Ask a question to begin.</div>}
      {messages.map((item, i) => <Bubble key={i} item={item} retry={
        !busy && item.done && item.ai && i === messages.length - 1 ? retry : undefined
      } />)}
    </div>
  </section>;
}
