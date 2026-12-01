import { useEffect, useState } from "react";
import { orbitApi, type AIMode, type AIProviderStatus, type AISettings } from "../../api";
import { Empty, ErrorDisplay, FormField } from "../../components/index";
import { useApi } from "../../hooks/useApi";

const STATUS_LABELS = {
  available: "Available",
  unavailable: "Unavailable",
  not_configured: "Not configured",
  disabled_by_policy: "Disabled by policy",
};

export function AISettingsPage() {
  const [{ busy, error, clearError }, run] = useApi();
  const [settings, setSettings] = useState<AISettings | null>(null);
  const [providers, setProviders] = useState<Record<"ollama" | "gemini", AIProviderStatus> | null>(null);
  const [mode, setMode] = useState<AIMode>("local");
  const [cloudEnabled, setCloudEnabled] = useState(false);
  const [consent, setConsent] = useState(false);
  const [fallback, setFallback] = useState(false);
  const [degraded, setDegraded] = useState(true);
  const [message, setMessage] = useState("");

  const load = async () => {
    const data = await run(() => orbitApi.aiSettings());
    if (!data) return;
    setSettings(data);
    setMode(data.mode);
    setCloudEnabled(data.cloud_enabled);
    setFallback(data.allow_cloud_fallback);
    setDegraded(data.allow_degraded);
    setConsent(false);
    const status = await run(() => orbitApi.aiProviders());
    if (status) setProviders(status);
  };

  useEffect(() => { void load(); }, []);

  const save = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!settings) return;
    setMessage("");
    const saved = await run(() => orbitApi.updateAISettings({
      mode, cloud_enabled: cloudEnabled, cloud_consent: consent,
      allow_cloud_fallback: fallback, allow_degraded: degraded, revision: settings.revision,
    }));
    if (saved) {
      setSettings(saved);
      setConsent(false);
      setMessage("AI settings saved. New operations will use this policy.");
      const status = await run(() => orbitApi.aiProviders());
      if (status) setProviders(status);
    }
  };

  return (
    <section className="card" aria-labelledby="ai-settings-title">
      <div className="card__header card__header--split">
        <h2 id="ai-settings-title" className="card__title">AI settings</h2>
        <button type="button" className="btn btn--secondary" disabled={busy} onClick={() => void load()}>Refresh settings</button>
      </div>
      {error && <ErrorDisplay error={error} onDismiss={clearError} />}
      {message && <p role="status">{message}</p>}
      {!settings ? <Empty>Loading AI settings…</Empty> : (
        <>
          <p>Active mode <strong>{settings.mode.toUpperCase()}</strong>. Human review is required for generated work.</p>
          <p>Configured models — Ollama <strong>{settings.models.ollama}</strong>, Gemini <strong>{settings.models.gemini}</strong>.</p>
          {providers && (
            <ul>
              <li>Ollama — {STATUS_LABELS[providers.ollama.status]} · {providers.ollama.model}</li>
              <li>Gemini — {STATUS_LABELS[providers.gemini.status]} · {providers.gemini.model}</li>
            </ul>
          )}
          {!settings.can_manage && <p>AI settings are read-only. A global administrator can change this policy.</p>}
          <form onSubmit={save}>
            <fieldset disabled={!settings.can_manage || busy}>
              <legend>Provider policy</legend>
              <FormField label="AI mode" htmlFor="ai-mode">
                <select id="ai-mode" className="form-select" value={mode} onChange={event => setMode(event.target.value as AIMode)}>
                  <option value="local">Local — Ollama</option>
                  <option value="gemini">Cloud — Gemini</option>
                  <option value="hybrid">Hybrid — Ollama + Gemini</option>
                </select>
              </FormField>
              <p>Choosing a mode does not authorize cloud data transfer. Gemini generation is blocked while cloud processing is disabled. Hybrid can retain local output when degraded operation is allowed.</p>
              <p><label><input type="checkbox" checked={cloudEnabled} onChange={event => { setCloudEnabled(event.target.checked); setConsent(false); }} /> Enable cloud processing</label></p>
              {cloudEnabled && (
                <div role="note">
                  <p>Enabling this global policy permits ORBIT to send minimized project briefs, requirements, and approved design facts to Google Gemini. Saved agent context and workforce records stay local. Confirm you have permission to share this project data.</p>
                  <label><input type="checkbox" checked={consent} onChange={event => setConsent(event.target.checked)} /> I authorize cloud processing of the necessary project data</label>
                </div>
              )}
              <p><label><input type="checkbox" checked={fallback} onChange={event => setFallback(event.target.checked)} /> Allow Gemini fallback when Ollama fails in Hybrid mode</label></p>
              <p><label><input type="checkbox" checked={degraded} onChange={event => setDegraded(event.target.checked)} /> Allow validated local output when Hybrid review is skipped or fails</label></p>
              <button className="btn btn--primary" type="submit" disabled={cloudEnabled && !consent}>Save AI settings</button>
            </fieldset>
          </form>
        </>
      )}
    </section>
  );
}
