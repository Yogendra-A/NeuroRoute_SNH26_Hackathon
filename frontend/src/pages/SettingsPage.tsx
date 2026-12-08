import { useEffect, useState } from "react";
import { Check, Save } from "lucide-react";
import { fetchSettings, updateSettings } from "../api";
import type { RuntimeSettings } from "../types";

interface SettingsPageProps {
  onSettingsUpdated: (s: RuntimeSettings) => void;
}

export function SettingsPage({ onSettingsUpdated }: SettingsPageProps) {
  const [settings, setSettings] = useState<RuntimeSettings | null>(null);
  const [saving, setSaving] = useState(false);
  const [savedMsg, setSavedMsg] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    fetchSettings()
      .then(setSettings)
      .catch((err) => setError((err as Error).message));
  }, []);

  async function handleSave(e: React.FormEvent) {
    e.preventDefault();
    if (!settings) return;
    setSaving(true);
    setSavedMsg(null);
    setError(null);
    try {
      const updated = await updateSettings({
        provider: settings.provider,
        fallback_provider: settings.fallback_provider ?? null,
        lightweight_model: settings.lightweight_model,
        advanced_model: settings.advanced_model,
        vision_model: settings.vision_model,
        default_max_model_calls: settings.default_max_model_calls,
        default_token_budget: settings.default_token_budget,
        confidence_threshold: settings.confidence_threshold,
        request_timeout_s: settings.request_timeout_s,
        max_retries: settings.max_retries,
      });
      setSettings(updated);
      onSettingsUpdated(updated);
      setSavedMsg("Runtime configuration updated.");
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setSaving(false);
    }
  }

  if (!settings) {
    return (
      <div className="rounded-md border border-[#232830] bg-[#111418] p-4 text-[13px] text-[#9AA4B2]">
        {error ? error : "Loading configuration..."}
      </div>
    );
  }

  return (
    <form onSubmit={handleSave} className="space-y-4 max-w-[920px]">
      {/* Provider Status */}
      <section className="rounded-md border border-[#232830] bg-[#111418] p-4 space-y-3">
        <h2 className="text-[12px] uppercase tracking-wider font-medium text-[#9AA4B2]">
          Provider Status
        </h2>
        <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
          {Object.entries(settings.provider_status).map(([name, info]) => (
            <div
              key={name}
              className="rounded border border-[#232830] bg-[#0B0D10] p-3 flex items-start justify-between gap-2"
            >
              <div>
                <div className="font-mono text-[12px] uppercase font-medium text-[#E6EAF0]">{name}</div>
                <div className="mt-0.5 text-[11px] text-[#9AA4B2]">{info.detail}</div>
              </div>
              <span
                className={`font-mono text-[10px] uppercase px-1.5 py-0.5 rounded border ${
                  info.available
                    ? "border-[#22C55E]/40 text-[#22C55E]"
                    : "border-[#303742] text-[#636D7B]"
                }`}
              >
                {info.available ? "ready" : "unconfigured"}
              </span>
            </div>
          ))}
        </div>
      </section>

      {/* Model & Budget Configuration */}
      <section className="rounded-md border border-[#232830] bg-[#111418] p-4 space-y-4">
        <h2 className="text-[12px] uppercase tracking-wider font-medium text-[#9AA4B2]">
          Model & Budget Defaults
        </h2>

        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-5 gap-3">
          <div>
            <label className="block text-[11px] text-[#9AA4B2] mb-1">Active Provider</label>
            <select
              value={settings.provider}
              onChange={(e) =>
                setSettings({ ...settings, provider: e.target.value as RuntimeSettings["provider"] })
              }
              className="w-full rounded border border-[#232830] bg-[#0B0D10] px-2.5 py-1.5 font-mono text-[12px] text-[#E6EAF0]"
            >
              <option value="mock">mock (offline simulated)</option>
              <option value="groq">groq</option>
              <option value="gemini">gemini</option>
            </select>
          </div>
          <div>
            <label className="block text-[11px] text-[#9AA4B2] mb-1">Fallback Provider</label>
            <select
              value={settings.fallback_provider ?? ""}
              onChange={(e) =>
                setSettings({
                  ...settings,
                  fallback_provider: (e.target.value || null) as RuntimeSettings["fallback_provider"],
                })
              }
              className="w-full rounded border border-[#232830] bg-[#0B0D10] px-2.5 py-1.5 font-mono text-[12px] text-[#E6EAF0]"
            >
              <option value="">none (explicit)</option>
              <option value="groq">groq</option>
              <option value="gemini">gemini</option>
            </select>
          </div>
          <div>
            <label className="block text-[11px] text-[#9AA4B2] mb-1">Lightweight Model ID</label>
            <input
              type="text"
              value={settings.lightweight_model}
              onChange={(e) => setSettings({ ...settings, lightweight_model: e.target.value })}
              className="w-full rounded border border-[#232830] bg-[#0B0D10] px-2.5 py-1.5 font-mono text-[12px] text-[#E6EAF0]"
            />
          </div>
          <div>
            <label className="block text-[11px] text-[#9AA4B2] mb-1">Advanced Model ID</label>
            <input
              type="text"
              value={settings.advanced_model}
              onChange={(e) => setSettings({ ...settings, advanced_model: e.target.value })}
              className="w-full rounded border border-[#232830] bg-[#0B0D10] px-2.5 py-1.5 font-mono text-[12px] text-[#E6EAF0]"
            />
          </div>
          <div>
            <label className="block text-[11px] text-[#9AA4B2] mb-1">Vision Model ID</label>
            <input
              type="text"
              value={settings.vision_model ?? "gemini-3.5-flash-lite"}
              onChange={(e) => setSettings({ ...settings, vision_model: e.target.value })}
              className="w-full rounded border border-[#232830] bg-[#0B0D10] px-2.5 py-1.5 font-mono text-[12px] text-[#E6EAF0]"
            />
          </div>
        </div>

        <div className="grid grid-cols-2 md:grid-cols-5 gap-3">
          <div>
            <label className="block text-[11px] text-[#9AA4B2] mb-1">Max Model Calls</label>
            <input
              type="number"
              min={1}
              max={20}
              value={settings.default_max_model_calls}
              onChange={(e) =>
                setSettings({ ...settings, default_max_model_calls: Number(e.target.value) })
              }
              className="w-full rounded border border-[#232830] bg-[#0B0D10] px-2.5 py-1.5 font-mono text-[12px] text-[#E6EAF0]"
            />
          </div>
          <div>
            <label className="block text-[11px] text-[#9AA4B2] mb-1">Token Budget</label>
            <input
              type="number"
              min={256}
              step={256}
              value={settings.default_token_budget}
              onChange={(e) =>
                setSettings({ ...settings, default_token_budget: Number(e.target.value) })
              }
              className="w-full rounded border border-[#232830] bg-[#0B0D10] px-2.5 py-1.5 font-mono text-[12px] text-[#E6EAF0]"
            />
          </div>
          <div>
            <label className="block text-[11px] text-[#9AA4B2] mb-1">Confidence Threshold</label>
            <input
              type="number"
              min={0.1}
              max={0.99}
              step={0.05}
              value={settings.confidence_threshold}
              onChange={(e) =>
                setSettings({ ...settings, confidence_threshold: Number(e.target.value) })
              }
              className="w-full rounded border border-[#232830] bg-[#0B0D10] px-2.5 py-1.5 font-mono text-[12px] text-[#E6EAF0]"
            />
          </div>
          <div>
            <label className="block text-[11px] text-[#9AA4B2] mb-1">Timeout (s)</label>
            <input
              type="number"
              min={1}
              max={120}
              value={settings.request_timeout_s}
              onChange={(e) =>
                setSettings({ ...settings, request_timeout_s: Number(e.target.value) })
              }
              className="w-full rounded border border-[#232830] bg-[#0B0D10] px-2.5 py-1.5 font-mono text-[12px] text-[#E6EAF0]"
            />
          </div>
          <div>
            <label className="block text-[11px] text-[#9AA4B2] mb-1">Max Retries</label>
            <input
              type="number"
              min={0}
              max={5}
              value={settings.max_retries}
              onChange={(e) => setSettings({ ...settings, max_retries: Number(e.target.value) })}
              className="w-full rounded border border-[#232830] bg-[#0B0D10] px-2.5 py-1.5 font-mono text-[12px] text-[#E6EAF0]"
            />
          </div>
        </div>

        <div className="flex items-center justify-between pt-2">
          <div className="text-[12px]">
            {savedMsg && (
              <span className="text-[#22C55E] flex items-center gap-1.5">
                <Check className="h-3.5 w-3.5" />
                {savedMsg}
              </span>
            )}
            {error && <span className="text-[#EF4444]">{error}</span>}
          </div>

          <button
            type="submit"
            disabled={saving}
            className="flex items-center gap-1.5 px-3.5 py-1.5 rounded bg-[#14B8A6] hover:bg-[#0D9488] disabled:opacity-50 text-[#0B0D10] text-[12px] font-semibold cursor-pointer"
          >
            <Save className="h-3.5 w-3.5" />
            {saving ? "Saving..." : "Apply Settings"}
          </button>
        </div>
      </section>
    </form>
  );
}
