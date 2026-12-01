import { useState } from "react";

function inline(text: string) {
  return text.split(/(`[^`\n]+`|\*\*[^*\n]+\*\*)/g).map((part, index) => {
    if (index % 2 === 0) return part;
    return part.startsWith("`") ? <code key={index}>{part.slice(1, -1)}</code>
      : <strong key={index}>{part.slice(2, -2)}</strong>;
  });
}

function CodeBlock({ language, code }: { language: string; code: string }) {
  const [status, setStatus] = useState("");
  async function copy() {
    try {
      await navigator.clipboard.writeText(code);
      setStatus("Code copied");
    } catch {
      setStatus("Copy failed. Select and copy the code manually.");
    }
  }
  return <div className="obsidian-copilot__code">
    <div><span>{language || "Code"}</span><button type="button" onClick={() => void copy()}>Copy code</button></div>
    <pre><code>{code}</code></pre>
    <span role="status" className="obsidian-copilot__copy-status">{status}</span>
  </div>;
}

const fence = /^\s*```([\w+-]*)\s*$/;
const heading = /^#{1,6}\s+(.+)$/;
const unordered = /^\s*[-*+]\s+(.+)$/;
const ordered = /^\s*\d+[.)]\s+(.+)$/;

export function CopilotMessage({ text }: { text: string }) {
  const lines = text.split(/\r?\n/);
  const blocks = [];
  let index = 0;
  while (index < lines.length) {
    const start = index;
    const line = lines[index++];
    const code = line.match(fence);
    const title = line.match(heading);
    const bullet = unordered.test(line) ? unordered : ordered.test(line) ? ordered : null;
    if (code) {
      while (index < lines.length && !/^\s*```\s*$/.test(lines[index])) index++;
      blocks.push(<CodeBlock key={start} language={code[1]} code={lines.slice(start + 1, index).join("\n")} />);
      index++;
    } else if (title) {
      blocks.push(<h3 key={start}>{inline(title[1])}</h3>);
    } else if (bullet) {
      const List = bullet === unordered ? "ul" : "ol";
      while (index < lines.length && bullet.test(lines[index])) index++;
      blocks.push(<List key={start}>{lines.slice(start, index).map((item, number) =>
        <li key={number}>{inline(item.match(bullet)?.[1] ?? item)}</li>
      )}</List>);
    } else if (line.trim()) {
      while (index < lines.length && lines[index].trim() && ![fence, heading, ordered, unordered].some((pattern) => pattern.test(lines[index]))) index++;
      blocks.push(<p key={start}>{inline(lines.slice(start, index).join("\n"))}</p>);
    }
  }
  return <div className="obsidian-copilot__markdown">{blocks}</div>;
}
