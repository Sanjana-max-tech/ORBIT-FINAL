import { useId, useRef, useState, type FormEvent } from "react";
import { intakeFieldLabels, orbitApi, type IntakeField, type IntakeFields, type IntakeMode } from "../api";
import { FormField } from "../components/index";
import { useApi } from "../hooks/useApi";

const professionalFields: IntakeField[] = [
  "objectives", "outcomes", "users", "stakeholders", "processes", "scope", "success_metrics", "security", "compliance",
  "integrations", "technology_preferences", "technology_restrictions", "deployment", "budget", "timeline", "operations",
];

type Props = {
  onCreated: (id: number, intake: boolean) => void;
  initialMode?: IntakeMode | "standard";
};

export function CreateProjectForm({ onCreated, initialMode = "standard" }: Props) {
  const id = useId();
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [details, setDetails] = useState<IntakeFields>({});
  const [mode, setMode] = useState<IntakeMode | "standard">(initialMode);
  const receipt = useRef<{ input: string; id: string } | null>(null);
  const [{ busy, error }, run] = useApi();

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    if (mode === "standard") {
      const result = await run(() => orbitApi.createProject({ name, description }));
      if (result) onCreated(result.id, false);
      else return;
    } else {
      const input = { description, name: name.trim() || undefined, mode, details: mode === "professional" ? details : undefined };
      const fingerprint = JSON.stringify(input);
      if (!receipt.current || receipt.current.input !== fingerprint) {
        receipt.current = { input: fingerprint, id: crypto.randomUUID() };
      }
      const submission_id = receipt.current.id;
      const result = await run(() => orbitApi.createIntake({ ...input, submission_id }));
      if (result) onCreated(result.project_id, true);
      else return;
    }
    receipt.current = null;
    setName("");
    setDescription("");
    setDetails({});
  };

  return (
    <form className="create-project" onSubmit={submit}>
      <div className="create-project__header">
        <h2 className="create-project__title">New Project</h2>
        <div className="toggle-group intake-mode-group" role="group" aria-label="Build mode">
          {([["quick", "Quick Build"], ["professional", "Professional Build"], ["standard", "Standard project"]] as const)
            .map(([value, label]) => (
              <button key={value} type="button" className={`btn-mode${mode === value ? " btn-mode--active" : ""}`}
                aria-pressed={mode === value} disabled={busy} onClick={() => setMode(value)}>{label}</button>
            ))}
        </div>
      </div>
      <div className="obsidian-intake-guide">
        <strong>{mode === "standard" ? "Create a standard project" : mode === "professional" ? "Start with structured context" : "Start with your project idea"}</strong>
        <span>{mode === "standard" ? "Enter a name and describe the software you want to build."
          : "Save your idea as an intake draft. You can answer questions and review the AI suggestions before confirmation."}</span>
      </div>
      <FormField label={mode === "standard" ? "Project name" : "Project name (optional)"} htmlFor={id + "-name"}>
        <input id={id + "-name"} className="form-input" value={name} maxLength={150}
          minLength={mode === "standard" ? 3 : undefined}
          onChange={(event) => setName(event.target.value)} required={mode === "standard"} disabled={busy} />
      </FormField>
      <FormField label="Project description" htmlFor={id + "-description"}>
        <textarea id={id + "-description"} className="form-textarea" rows={4}
          placeholder="Describe what the application should achieve and who will use it."
          value={description} onChange={(event) => setDescription(event.target.value)}
          minLength={10} maxLength={mode === "standard" ? undefined : 12000} required disabled={busy} />
      </FormField>
      {mode === "professional" && (
        <details>
          <summary>Professional project details (optional)</summary>
          <div className="intake-fields">
            {professionalFields.map((field) => (
              <FormField key={field} label={intakeFieldLabels[field]} htmlFor={id + "-" + field}>
                <input id={id + "-" + field} className="form-input" maxLength={600} disabled={busy}
                  value={details[field]?.[0] ?? ""}
                  onChange={(event) => {
                    const value = event.target.value;
                    setDetails((previous) => ({ ...previous, [field]: value.trim() ? [value] : [] }));
                  }} />
              </FormField>
            ))}
          </div>
        </details>
      )}
      <button className="btn btn--primary" type="submit" disabled={busy}>
        {busy ? "Saving…" : mode === "standard" ? "Create project" : "Save intake draft"}
      </button>
      {error && <p className="form-error" role="alert">{error.message}</p>}
    </form>
  );
}
