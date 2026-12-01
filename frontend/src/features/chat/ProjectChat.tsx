import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import { createPortal } from "react-dom";
import { ArrowUpRight, Maximize2, Minimize2, Send, Sparkles, Square, X } from "lucide-react";
import { orbitApi, type ProjectChatResponse, type ProjectChatTurn } from "../../api";
import { Button } from "../../components/ui/button";
import { Textarea } from "../../components/ui/textarea";
import { CopilotMessage } from "./CopilotMessage";

type DraftStatus = "ready" | "saving" | "saved";
type Draft = {
  title: string;
  description: string;
  details?: string;
  save: () => Promise<unknown>;
  status?: DraftStatus;
  error?: string;
};

function DraftCard({ draft, onSave }: { draft: Draft; onSave: () => void }) {
  const status = draft.status ?? "ready";
  return (
    <div className="obsidian-copilot__draft">
      <span>AI draft</span>
      <p className="font-medium">{draft.title}</p>
      {draft.details && <p className="text-xs text-muted-foreground">{draft.details}</p>}
      <p className="my-2 whitespace-pre-wrap break-words">{draft.description}</p>
      <Button size="sm" className="obsidian-outline" variant="outline" type="button" onClick={onSave} disabled={status !== "ready"}>
        {status === "saved" ? "Saved" : status === "saving" ? "Saving…" : "Save to project"}
      </Button>
      {draft.error && <p role="alert" className="obsidian-copilot__error">{draft.error}</p>}
    </div>
  );
}

type Message = ProjectChatTurn & { id: number; drafts?: Draft[] };

function draftsFor(projectId: number, response: ProjectChatResponse): Draft[] {
  return [
    ...response.requirements.map((draft) => ({
      title: draft.title,
      description: draft.description,
      details: `${draft.category.replaceAll("_", " ")} · ${draft.priority} priority`,
      save: () => orbitApi.createRequirement(projectId, draft),
    })),
    ...response.answers.map((draft) => ({
      title: `Answer to clarification #${draft.clarification_id}`,
      description: draft.answer,
      save: () => orbitApi.answerClarification(draft.clarification_id, draft.answer),
    })),
  ];
}

export function ProjectChat({ projectId, projectName, workspace, onOpenExecutions }: {
  projectId: number; projectName?: string; workspace?: string; onOpenExecutions?: () => void;
}) {
  const [open, setOpen] = useState(false);
  const [full, setFull] = useState(false);
  const [conversations, setConversations] = useState<Record<number, Message[]>>({});
  const messages = conversations[projectId] ?? [];
  const [input, setInput] = useState("");
  const [pending, setPending] = useState<{ projectId: number; message: Message } | null>(null);
  const pendingMessage = pending?.projectId === projectId ? pending.message : null;
  const busy = pendingMessage !== null;
  const [error, setError] = useState("");
  const restoreComposerFocus = useRef(false);
  const composer = useRef<HTMLTextAreaElement>(null);
  const launcher = useRef<HTMLButtonElement>(null);
  const transcript = useRef<HTMLDivElement>(null);
  const request = useRef<AbortController | null>(null);
  const nextMessageId = useRef(0);

  const cancelRequest = useCallback(() => {
    const controller = request.current;
    request.current = null;
    controller?.abort();
  }, []);

  useEffect(() => cancelRequest, [projectId, cancelRequest]);

  useEffect(() => {
    setPending(null);
    setInput("");
    setError("");
  }, [projectId]);

  useEffect(() => {
    if (open) composer.current?.focus();
  }, [open]);

  useEffect(() => {
    if (!busy && restoreComposerFocus.current) {
      restoreComposerFocus.current = false;
      composer.current?.focus();
    }
  }, [busy]);

  useEffect(() => {
    const openCopilot = () => { setOpen(true); composer.current?.focus(); };
    window.addEventListener("orbit-open-copilot", openCopilot);
    return () => window.removeEventListener("orbit-open-copilot", openCopilot);
  }, []);

  useEffect(() => {
    if (transcript.current) transcript.current.scrollTop = transcript.current.scrollHeight;
  }, [open, messages, busy, error]);

  function close() {
    cancelRequest();
    setPending(null);
    setOpen(false);
    launcher.current?.focus();
  }

  function stop() {
    if (pendingMessage) setInput(pendingMessage.text);
    restoreComposerFocus.current = true;
    cancelRequest();
    setPending(null);
  }

  async function saveDraft(messageId: number, draftIndex: number, draft: Draft) {
    if (draft.status && draft.status !== "ready") return;
    const update = (status: DraftStatus, error = "") => {
      setConversations((current) => ({
        ...current,
        [projectId]: (current[projectId] ?? []).map((message) => message.id === messageId ? {
          ...message, drafts: message.drafts?.map((item, index) => index === draftIndex ? { ...item, status, error } : item),
        } : message),
      }));
    };
    update("saving");
    try {
      await draft.save();
      update("saved");
      window.dispatchEvent(new CustomEvent("orbit-project-updated", { detail: projectId }));
    } catch (failure) {
      update("ready", failure instanceof Error ? failure.message : "Could not save this draft.");
    }
  }

  async function send(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const text = input.trim();
    if (!projectId || !text || request.current) return;
    const history = messages.slice(-6).map(({ role, text }) => ({ role, text: text.slice(0, 1200) }));
    const userMessage: Message = { id: ++nextMessageId.current, role: "user", text };
    setInput("");
    setError("");
    setPending({ projectId, message: userMessage });
    const controller = new AbortController();
    request.current = controller;
    const timeout = window.setTimeout(() => {
      if (request.current !== controller) return;
      cancelRequest();
      setPending(null);
      setInput(text);
      setError("ORBIT Copilot timed out. Please try again.");
    }, 305_000);
    controller.signal.addEventListener("abort", () => window.clearTimeout(timeout), { once: true });
    try {
      const response = await orbitApi.projectChat(projectId, text, history, controller.signal);
      if (request.current !== controller) return;
      const assistantMessage: Message = {
        id: ++nextMessageId.current, role: "assistant", text: response.reply, drafts: draftsFor(projectId, response),
      };
      setConversations((current) => ({
        ...current, [projectId]: [...(current[projectId] ?? []), userMessage, assistantMessage].slice(-100),
      }));
    } catch (failure) {
      if (request.current !== controller) return;
      setInput(text);
      setError(failure instanceof Error ? failure.message : "ORBIT Copilot could not reply.");
    } finally {
      window.clearTimeout(timeout);
      if (request.current === controller) {
        request.current = null;
        setPending(null);
      }
    }
  }

  return createPortal(
    <div className="obsidian-copilot" data-full={open && full || undefined}>
        <section
          id="project-chat"
          aria-labelledby="project-chat-title"
          className="obsidian-copilot__panel"
          hidden={!open}
          onKeyDown={(event) => { if (event.key === "Escape") close(); }}
        >
          <header className="obsidian-copilot__header">
            <span className="obsidian-copilot__mark"><Sparkles size={19} aria-hidden="true" /></span>
            <div className="min-w-0">
              <h2 id="project-chat-title" className="font-semibold">ORBIT Copilot</h2>
              {projectId > 0 && <p><span>{projectName ?? `Project #${projectId}`}</span>{workspace && <> · {workspace}</>}</p>}
            </div>
            <button type="button" className="obsidian-icon-button" onClick={() => setFull((value) => !value)}
              aria-label={full ? "Return to compact conversation" : "Expand conversation"} aria-pressed={full}>
              {full ? <Minimize2 size={16} aria-hidden="true" /> : <Maximize2 size={16} aria-hidden="true" />}
            </button>
            <button type="button" className="obsidian-icon-button" onClick={close} aria-label="Close ORBIT Copilot">
              <X size={16} aria-hidden="true" />
            </button>
          </header>
          <div ref={transcript} role="log" aria-label="Conversation" className="obsidian-copilot__transcript">
            {!messages.length && !pendingMessage && (
              <div className="obsidian-copilot__start">
                <strong>{projectId ? "What are you working on?" : "Select a project to start chatting."}</strong>
                {projectId > 0 && <div className="obsidian-copilot__suggestions">
                  {["Summarize project readiness", "Review unresolved clarifications", "Explain the current architecture"].map((text) => (
                    <button type="button" key={text} onClick={() => { setInput(text); composer.current?.focus(); }}>{text}</button>
                  ))}
                </div>}
              </div>
            )}
            {(pendingMessage ? [...messages, pendingMessage] : messages).map((message) => (
              <div key={message.id} className="space-y-2">
                <div className="obsidian-copilot__message" data-role={message.role}>
                  <span className="sr-only">{message.role === "user" ? "You: " : "ORBIT Copilot: "}</span>
                  {message.role === "assistant" ? <CopilotMessage text={message.text} />
                    : <span className="whitespace-pre-wrap break-words">{message.text}</span>}
                </div>
                {message.drafts?.map((draft, draftIndex) => <DraftCard key={draftIndex} draft={draft}
                  onSave={() => void saveDraft(message.id, draftIndex, draft)} />)}
              </div>
            ))}
            {busy && <p className="obsidian-copilot__status" role="status"><span aria-hidden="true" /> ORBIT Copilot is responding…</p>}
            {error && <p role="alert" className="obsidian-copilot__error">{error}</p>}
          </div>
          <form onSubmit={send} className="obsidian-copilot__composer">
          <Textarea ref={composer} aria-label="Message ORBIT Copilot" placeholder="Ask about this project…" value={input}
              maxLength={2500} onChange={(event) => setInput(event.target.value)} disabled={!projectId || busy}
              className="obsidian-copilot__input" rows={2}
              onKeyDown={(event) => {
                if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
                  event.preventDefault();
                  event.currentTarget.form?.requestSubmit();
                }
              }}
            />
            {busy
              ? <button type="button" className="obsidian-icon-button" aria-label="Stop response" title="Cancel waiting for the reply" onClick={stop}><Square size={15} aria-hidden="true" /></button>
              : <Button className="obsidian-copilot__send" type="submit" size="icon" aria-label="Send message" disabled={!projectId || !input.trim()}><Send aria-hidden="true" /></Button>}
          </form>
          {projectId > 0 && onOpenExecutions && <button type="button" className="obsidian-copilot__telemetry" onClick={() => { onOpenExecutions(); close(); }}>
            AI execution details <ArrowUpRight size={13} aria-hidden="true" />
          </button>}
        </section>
      <Button ref={launcher} type="button" className="obsidian-copilot__launcher" aria-expanded={open}
        aria-controls="project-chat" onClick={() => open ? close() : setOpen(true)}>
        <Sparkles aria-hidden="true" /> Copilot
      </Button>
    </div>,
    document.body,
  );
}
