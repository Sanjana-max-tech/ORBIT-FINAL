import { useEffect, useRef, useState, type ReactNode } from "react";
import { PanelRightClose } from "lucide-react";

export function ContextInspector({
  title, context, onClose, children,
}: { title: string; context?: string; onClose: () => void; children: ReactNode }) {
  const [width, setWidth] = useState(300);

  return (
    <aside className="obsidian-inspector" aria-label="Context inspector" style={{ width }}>
      <ResizeHandle className="obsidian-inspector__handle" label="Inspector width" width={width} min={250} max={410}
        direction="left" onResize={setWidth} />
      <header className="obsidian-inspector__header">
        <div><p title={context}>{context ?? "Inspector"}</p><h3>{title}</h3></div>
        <button type="button" className="obsidian-icon-button" aria-label="Close inspector" onClick={onClose}>
          <PanelRightClose size={17} aria-hidden="true" />
        </button>
      </header>
      <div className="obsidian-inspector__content">{children}</div>
    </aside>
  );
}

export function ResizeHandle({ className, label, width, min, max, direction, onResize }: {
  className: string; label: string; width: number; min: number; max: number;
  direction: "left" | "right"; onResize: (width: number) => void;
}) {
  const drag = useRef<{ startX: number; width: number; nextWidth: number } | null>(null);
  const frame = useRef(0);
  useEffect(() => () => cancelAnimationFrame(frame.current), []);
  const multiplier = direction === "left" ? -1 : 1;
  const resize = (value: number) => onResize(Math.min(max, Math.max(min, value)));
  return (
    <div
      className={className} role="separator" tabIndex={0} aria-label={label}
      aria-orientation="vertical" aria-valuemin={min} aria-valuemax={max} aria-valuenow={width}
      onPointerDown={(event) => {
        if (event.button !== 0) return;
        drag.current = { startX: event.clientX, width, nextWidth: width };
        event.currentTarget.setPointerCapture(event.pointerId);
      }}
      onPointerMove={(event) => {
        if (!drag.current) return;
        drag.current.nextWidth = drag.current.width + (event.clientX - drag.current.startX) * multiplier;
        if (!frame.current) frame.current = requestAnimationFrame(() => {
          frame.current = 0;
          if (drag.current) resize(drag.current.nextWidth);
        });
      }}
      onLostPointerCapture={() => {
        cancelAnimationFrame(frame.current);
        frame.current = 0;
        if (drag.current) resize(drag.current.nextWidth);
        drag.current = null;
      }}
      onKeyDown={(event) => {
        if (event.key === "ArrowLeft" || event.key === "ArrowRight") {
          event.preventDefault();
          resize(width + (event.key === "ArrowLeft" ? -20 : 20) * multiplier);
        }
      }}
    />
  );
}
