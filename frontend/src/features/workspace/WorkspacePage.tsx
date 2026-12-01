import { useEffect, useRef, useState } from "react";
import Editor, { loader, type BeforeMount } from "@monaco-editor/react";
import { useTheme } from "next-themes";
import { FilePlus, FolderPlus, Maximize2, Minimize2, RefreshCw } from "lucide-react";
import { workspaceApi, type WorkspaceEntry } from "../../api";
import { useApi } from "../../hooks/useApi";
import { ConfirmationDialog, Empty, ErrorDisplay, FormField } from "../../components/index";
import { ResizeHandle } from "../../components/ContextInspector";

loader.config({ paths: { vs: `${import.meta.env.BASE_URL}monaco/vs` } });

const defineOrbitTheme: BeforeMount = (monaco) => {
  monaco.editor.defineTheme("orbit-obsidian", {
    base: "vs-dark", inherit: true,
    rules: [
      { token: "comment", foreground: "94A9A6" },
      { token: "string", foreground: "BFD59E" },
      { token: "keyword", foreground: "BEA7DB" },
      { token: "number", foreground: "DAC294" },
      { token: "type", foreground: "7FD4C7" },
    ],
    colors: {
      "editor.background": "#080D0E", "editor.foreground": "#EDF4F1",
      "editorCursor.foreground": "#65D8CC", "editorLineNumber.foreground": "#829390",
      "editorLineNumber.activeForeground": "#C7C1AF", "editor.lineHighlightBackground": "#142022",
      "editor.selectionBackground": "#28645F", "editor.inactiveSelectionBackground": "#183B39",
      "editorWidget.background": "#142022", "editorWidget.border": "#293738",
    },
  });
};

type Tab = { path: string; content: string; saved: string };

const LANG: Record<string, string> = {
  py: "python",
  ts: "typescript",
  tsx: "typescript",
  js: "javascript",
  json: "json",
  md: "markdown",
  html: "html",
  css: "css",
  yaml: "yaml",
  yml: "yaml",
  sql: "sql",
  sh: "shell",
};

function language(path: string): string {
  return LANG[path.split(".").pop() ?? ""] ?? "plaintext";
}

type Props = { projectId: number };

export function WorkspacePage({ projectId }: Props) {
  const [{ busy, error, clearError }, run] = useApi();
  const [files, setFiles] = useState<WorkspaceEntry[]>([]);
  const [tabs, setTabs] = useState<Tab[]>([]);
  const [active, setActive] = useState<string | undefined>();
  const [collapsedFolders, setCollapsedFolders] = useState<Record<string, boolean>>({});
  const [showNewFileModal, setShowNewFileModal] = useState(false);
  const [showNewFolderModal, setShowNewFolderModal] = useState(false);
  const [newFilePath, setNewFilePath] = useState("");
  const [newFolderPath, setNewFolderPath] = useState("");
  const [deletingPath, setDeletingPath] = useState<string | null>(null);
  const [closingPath, setClosingPath] = useState<string | null>(null);
  const [fileWidth, setFileWidth] = useState(225);
  const [focused, setFocused] = useState(false);
  const { resolvedTheme } = useTheme();
  const projectRef = useRef(projectId);

  const current = tabs.find((t) => t.path === active);

  const loadFiles = async () => {
    const result = await run(() => workspaceApi.list(projectId));
    if (result && projectRef.current === projectId) {
      setFiles(result.files);
    }
  };

  useEffect(() => {
    projectRef.current = projectId;
    setTabs([]);
    setActive(undefined);
    void loadFiles();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [projectId]);

  // Keyboard shortcut Ctrl+S
  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key === "s") {
        e.preventDefault();
        if (current && current.content !== current.saved) {
          void save();
        }
      }
    };
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [current]);

  const open = async (path: string) => {
    if (tabs.some((t) => t.path === path)) {
      setActive(path);
      return;
    }
    const file = await run(() => workspaceApi.read(projectId, path));
    if (file) {
      setTabs((prev) => [...prev, { path, content: file.content, saved: file.content }]);
      setActive(path);
    }
  };

  const closeTab = (path: string) => {
    setTabs((prev) => {
      const next = prev.filter((t) => t.path !== path);
      if (active === path) setActive(next[next.length - 1]?.path);
      return next;
    });
  };

  const save = async () => {
    if (!current) return;
    const snapshot = current;
    const result = await run(() => workspaceApi.save(projectId, snapshot.path, snapshot.content));
    if (result === undefined || projectRef.current !== projectId) return;
    setTabs((prev) =>
      prev.map((t) => (t.path === snapshot.path ? { ...t, saved: snapshot.content } : t))
    );
  };

  const handleCreateFile = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newFilePath.trim()) return;
    const res = await run(() => workspaceApi.createFile(projectId, newFilePath.trim(), ""));
    if (res !== undefined) {
      setShowNewFileModal(false);
      const createdPath = newFilePath.trim();
      setNewFilePath("");
      await loadFiles();
      void open(createdPath);
    }
  };

  const handleCreateFolder = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newFolderPath.trim()) return;
    const res = await run(() => workspaceApi.createFolder(projectId, newFolderPath.trim()));
    if (res !== undefined) {
      setShowNewFolderModal(false);
      setNewFolderPath("");
      await loadFiles();
    }
  };

  const handleDeleteFile = async () => {
    if (!deletingPath) return;
    await run(() => workspaceApi.deleteFile(projectId, deletingPath));
    closeTab(deletingPath);
    setDeletingPath(null);
    await loadFiles();
  };

  const toggleFolder = (folderPath: string) => {
    setCollapsedFolders((prev) => ({ ...prev, [folderPath]: !prev[folderPath] }));
  };

  const folders = new Set(files.filter((f) => f.type === "folder").map((f) => f.path));

  return (
    <div className="workspace obsidian-engineering" data-focused={focused || undefined}>
      {/* File Explorer Sidebar */}
      <div className="files" style={{ width: fileWidth }}>
        <ResizeHandle className="obsidian-engineering__resize" label="File explorer width" width={fileWidth} min={160} max={410}
          direction="right" onResize={setFileWidth} />
        <div className="files__toolbar">
          <span className="files__title">Files</span>
          <div className="files__actions">
            <button
              type="button"
              className="btn-icon"
              title="New File"
              onClick={() => setShowNewFileModal(true)}
            >
              <FilePlus size={16} aria-hidden="true" />
            </button>
            <button
              type="button"
              className="btn-icon"
              title="New Folder"
              onClick={() => setShowNewFolderModal(true)}
            >
              <FolderPlus size={16} aria-hidden="true" />
            </button>
            <button
              type="button"
              className="btn-icon"
              title="Refresh Files"
              onClick={() => void loadFiles()}
            >
              <RefreshCw size={16} aria-hidden="true" />
            </button>
          </div>
        </div>

        {error && <ErrorDisplay error={error} onDismiss={clearError} />}
        {busy && files.length === 0 && <Empty>Loading…</Empty>}

        <div className="files__tree">
          {files.map((f) => {
            const parts = f.path.split("/");
            const parent = parts.slice(0, -1).join("/");
            if (parent && collapsedFolders[parent]) {
              return null; // Parent folder is collapsed
            }

            if (f.type === "folder") {
              const isCollapsed = collapsedFolders[f.path];
              return (
                <div
                  key={f.path}
                  className="files__folder"
                  onClick={() => toggleFolder(f.path)}
                >
                  <span className="files__folder-icon">{isCollapsed ? "▸" : "▾"}</span>
                  <span className="files__folder-name">{f.path}</span>
                </div>
              );
            }

            return (
              <div key={f.path} className="files__row">
                <button
                  type="button"
                  className={`files__file${active === f.path ? " files__file--active" : ""}`}
                  onClick={() => void open(f.path)}
                  title={f.path}
                >
                  {folders.has(parent) ? "  " : ""}
                  {f.name}
                </button>
                <button
                  type="button"
                  className="files__delete-btn"
                  title={`Delete ${f.path}`}
                  onClick={() => setDeletingPath(f.path)}
                >
                  ×
                </button>
              </div>
            );
          })}
        </div>
      </div>

      {/* Editor Pane */}
      <div className="editor-pane">
        <div className="obsidian-engineering__toolbar">
          <strong>Engineering Studio</strong>
          <button className="obsidian-icon-button" type="button" aria-label={focused ? "Exit editor focus mode" : "Focus editor"} aria-pressed={focused}
            onClick={() => setFocused((value) => !value)}>
            {focused ? <Minimize2 size={16} aria-hidden="true" /> : <Maximize2 size={16} aria-hidden="true" />}
          </button>
        </div>
        {tabs.length > 0 && (
          <div className="tabs" role="group" aria-label="Open files">
            {tabs.map((t) => {
              const fileName = t.path.split("/").pop();
              return (
                <div
                  key={t.path}
                  className={`tab${active === t.path ? " tab--active" : ""}${
                    t.content !== t.saved ? " tab--dirty" : ""
                  }`}
                >
                  <button
                    className="tab__label"
                    type="button"
                    aria-pressed={active === t.path}
                    onClick={() => setActive(t.path)}
                    title={t.path}
                  >
                    {fileName}
                    {t.content !== t.saved ? " •" : ""}
                  </button>
                  <button
                    className="tab__close"
                    type="button"
                    onClick={() => t.content !== t.saved ? setClosingPath(t.path) : closeTab(t.path)}
                    aria-label={`Close ${t.path}`}
                  >
                    ✕
                  </button>
                </div>
              );
            })}
          </div>
        )}

        {current ? (
          <Editor
            height={focused ? "75vh" : "65vh"}
            beforeMount={defineOrbitTheme}
            theme={resolvedTheme === "light" ? "vs" : "orbit-obsidian"}
            language={language(current.path)}
            value={current.content}
            options={{
              minimap: { enabled: false },
              fontSize: 13,
              fontFamily: "'JetBrains Mono', 'Fira Code', Menlo, monospace",
              scrollBeyondLastLine: false,
              wordWrap: "on",
            }}
            onChange={(v) =>
              setTabs((prev) =>
                prev.map((t) =>
                  t.path === current.path ? { ...t, content: v ?? "" } : t
                )
              )
            }
          />
        ) : (
          <Empty>Open a workspace file.</Empty>
        )}

        <div className="editor-pane__footer">
          <button
            className="btn btn--primary btn--sm"
            type="button"
            disabled={!current || current.content === current.saved || busy}
            onClick={() => void save()}
          >
            {busy ? "Saving…" : current ? `Save ${current.path}` : "Save file"}
          </button>
          {current && current.content !== current.saved && (
            <span className="editor-pane__unsaved">Unsaved changes (Ctrl+S to save)</span>
          )}
          {current && current.content === current.saved && <span className="obsidian-engineering__saved" role="status">Saved</span>}
          {current && (
            <span className="editor-pane__path text-muted mono text-sm" style={{ marginLeft: "auto" }}>
              {current.path} ({language(current.path)})
            </span>
          )}
        </div>
      </div>

      <ConfirmationDialog
        open={closingPath !== null}
        title="Discard unsaved changes?"
        description={`Closing ${closingPath ?? "this file"} will discard its unsaved changes.`}
        confirmLabel="Discard changes"
        onConfirm={() => { if (closingPath) closeTab(closingPath); setClosingPath(null); }}
        onCancel={() => setClosingPath(null)}
      />

      {/* New File Modal */}
      {showNewFileModal && (
        <div className="dialog-backdrop">
          <section className="confirm-dialog" role="dialog" aria-labelledby="new-file-title">
            <h2 id="new-file-title">Create Workspace File</h2>
            <form onSubmit={handleCreateFile}>
              <FormField label="Relative File Path" htmlFor="new-file-input">
                <input
                  id="new-file-input"
                  className="form-input"
                  placeholder="e.g. src/services/auth.py"
                  value={newFilePath}
                  onChange={(e) => setNewFilePath(e.target.value)}
                  required
                  autoFocus
                />
              </FormField>
              <div className="confirm-dialog__actions">
                <button
                  type="button"
                  className="btn btn--ghost"
                  onClick={() => setShowNewFileModal(false)}
                >
                  Cancel
                </button>
                <button type="submit" className="btn btn--primary" disabled={busy}>
                  Create
                </button>
              </div>
            </form>
          </section>
        </div>
      )}

      {/* New Folder Modal */}
      {showNewFolderModal && (
        <div className="dialog-backdrop">
          <section className="confirm-dialog" role="dialog" aria-labelledby="new-folder-title">
            <h2 id="new-folder-title">Create Workspace Folder</h2>
            <form onSubmit={handleCreateFolder}>
              <FormField label="Folder Path" htmlFor="new-folder-input">
                <input
                  id="new-folder-input"
                  className="form-input"
                  placeholder="e.g. src/components"
                  value={newFolderPath}
                  onChange={(e) => setNewFolderPath(e.target.value)}
                  required
                  autoFocus
                />
              </FormField>
              <div className="confirm-dialog__actions">
                <button
                  type="button"
                  className="btn btn--ghost"
                  onClick={() => setShowNewFolderModal(false)}
                >
                  Cancel
                </button>
                <button type="submit" className="btn btn--primary" disabled={busy}>
                  Create Folder
                </button>
              </div>
            </form>
          </section>
        </div>
      )}

      {/* Delete Confirmation */}
      <ConfirmationDialog
        open={Boolean(deletingPath)}
        title="Delete workspace file?"
        description={`Are you sure you want to permanently delete ${deletingPath}?`}
        confirmLabel="Delete File"
        busy={busy}
        onConfirm={handleDeleteFile}
        onCancel={() => setDeletingPath(null)}
      />
    </div>
  );
}
