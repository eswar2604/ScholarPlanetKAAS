import React, { useState } from 'react';
import { CheckCircle2, Cpu, Loader2, X, XCircle } from 'lucide-react';
import type { LlmConfig, LlmProvider } from '../types/kaas';
import { testLlmConnection } from '../utils/openSourceLlm';

interface LlmSettingsModalProps {
  config: LlmConfig;
  onSave: (next: LlmConfig) => void;
  onClose: () => void;
}

const PRESET_MODELS: Record<LlmProvider, string[]> = {
  ollama: ['llama3.2', 'qwen2.5:7b', 'mistral', 'gemma2:9b', 'deepseek-r1:8b'],
  'openai-compatible': [
    'meta-llama/Llama-3.3-70B-Instruct',
    'Qwen/Qwen2.5-72B-Instruct',
    'mistralai/Mistral-7B-Instruct-v0.3',
  ],
  heuristic: ['built-in-extractive'],
};

export const LlmSettingsModal: React.FC<LlmSettingsModalProps> = ({
  config,
  onSave,
  onClose,
}) => {
  const [draft, setDraft] = useState<LlmConfig>(config);
  const [testing, setTesting] = useState(false);
  const [testResult, setTestResult] = useState<{
    ok: boolean;
    models: string[];
    message: string;
  } | null>(null);

  const handleProviderChange = (provider: LlmProvider) => {
    setTestResult(null);
    if (provider === 'ollama') {
      setDraft({
        provider,
        endpoint: 'http://localhost:11434',
        model: 'llama3.2',
        apiKey: '',
      });
    } else if (provider === 'openai-compatible') {
      setDraft({
        provider,
        endpoint: 'http://localhost:1234/v1',
        model: 'llama3.2',
        apiKey: '',
      });
    } else {
      setDraft({
        provider,
        endpoint: '',
        model: 'built-in-extractive',
        apiKey: '',
      });
    }
  };

  const handleTest = async () => {
    setTesting(true);
    const res = await testLlmConnection(draft);
    setTestResult(res);
    if (res.ok && res.models.length > 0 && !res.models.includes(draft.model)) {
      setDraft((prev) => ({ ...prev, model: res.models[0] }));
    }
    setTesting(false);
  };

  const modelChoices =
    testResult?.models && testResult.models.length > 0
      ? testResult.models
      : PRESET_MODELS[draft.provider];

  return (
    <div className="fixed inset-0 z-50 bg-black/70 backdrop-blur-sm flex items-center justify-center p-4">
      <div className="bg-slate-900 border border-slate-800 rounded-2xl max-w-lg w-full p-6 space-y-5 shadow-2xl">
        <div className="flex items-center justify-between border-b border-slate-800 pb-3.5">
          <div className="flex items-center gap-2.5">
            <Cpu className="w-5 h-5 text-indigo-400" />
            <div>
              <h3 className="text-base font-semibold text-white">Open-Source LLM Engine</h3>
              <p className="text-xs text-slate-400">
                Refine Notes, Keynotes, MCQs, Videos & Podcasts with a local or OSS model
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="text-slate-400 hover:text-white p-1 rounded-lg cursor-pointer"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        {/* Provider Selector */}
        <div className="space-y-1.5">
          <label className="block text-xs font-medium text-slate-400">LLM Provider</label>
          <div className="grid grid-cols-3 gap-2">
            {(
              [
                { id: 'ollama', label: 'Ollama (Local)' },
                { id: 'openai-compatible', label: 'OpenAI-Compat OSS' },
                { id: 'heuristic', label: 'Offline Fallback' },
              ] as const
            ).map((opt) => (
              <button
                key={opt.id}
                type="button"
                onClick={() => handleProviderChange(opt.id)}
                className={`rounded-xl border px-3 py-2 text-xs font-medium transition cursor-pointer ${
                  draft.provider === opt.id
                    ? 'border-indigo-500 bg-indigo-500/20 text-white'
                    : 'border-slate-800 bg-slate-950 text-slate-400 hover:text-slate-200'
                }`}
              >
                {opt.label}
              </button>
            ))}
          </div>
        </div>

        {draft.provider !== 'heuristic' && (
          <>
            <div>
              <label className="block text-xs font-medium text-slate-400 mb-1">
                Endpoint URL
              </label>
              <input
                type="text"
                value={draft.endpoint}
                onChange={(e) => setDraft({ ...draft, endpoint: e.target.value })}
                placeholder={
                  draft.provider === 'ollama'
                    ? 'http://localhost:11434'
                    : 'http://localhost:1234/v1'
                }
                className="w-full rounded-xl bg-slate-950 border border-slate-800 px-3.5 py-2 text-sm text-white focus:outline-none focus:border-indigo-500"
              />
            </div>

            <div>
              <label className="block text-xs font-medium text-slate-400 mb-1">
                Open-Source Model Name
              </label>
              <div className="flex gap-2">
                <input
                  type="text"
                  value={draft.model}
                  onChange={(e) => setDraft({ ...draft, model: e.target.value })}
                  className="flex-1 rounded-xl bg-slate-950 border border-slate-800 px-3.5 py-2 text-sm text-white focus:outline-none focus:border-indigo-500"
                />
                <select
                  value={modelChoices.includes(draft.model) ? draft.model : ''}
                  onChange={(e) => {
                    if (e.target.value) setDraft({ ...draft, model: e.target.value });
                  }}
                  className="rounded-xl bg-slate-950 border border-slate-800 px-2.5 py-2 text-xs text-slate-300 focus:outline-none focus:border-indigo-500"
                >
                  <option value="">Presets...</option>
                  {modelChoices.map((m) => (
                    <option key={m} value={m}>
                      {m}
                    </option>
                  ))}
                </select>
              </div>
            </div>

            {draft.provider === 'openai-compatible' && (
              <div>
                <label className="block text-xs font-medium text-slate-400 mb-1">
                  API Key (Optional for LM Studio / vLLM; required for Groq/Together/OpenRouter)
                </label>
                <input
                  type="password"
                  value={draft.apiKey ?? ''}
                  onChange={(e) => setDraft({ ...draft, apiKey: e.target.value })}
                  placeholder="sk-..."
                  className="w-full rounded-xl bg-slate-950 border border-slate-800 px-3.5 py-2 text-sm text-white focus:outline-none focus:border-indigo-500"
                />
              </div>
            )}

            {draft.provider === 'ollama' && (
              <div className="rounded-xl bg-slate-950/80 border border-slate-800 p-3 text-[11px] text-slate-400 space-y-1">
                <div className="font-semibold text-slate-300">Quick Local Setup (Ollama):</div>
                <div>
                  1. Install Ollama & run:{' '}
                  <code className="text-indigo-300">ollama pull llama3.2</code>
                </div>
                <div>
                  2. If calling from browser, start Ollama with{' '}
                  <code className="text-indigo-300">OLLAMA_ORIGINS=* ollama serve</code>
                </div>
              </div>
            )}
          </>
        )}

        {testResult && (
          <div
            className={`rounded-xl border p-3 text-xs flex items-start gap-2 ${
              testResult.ok
                ? 'border-emerald-500/30 bg-emerald-500/10 text-emerald-200'
                : 'border-rose-500/30 bg-rose-500/10 text-rose-200'
            }`}
          >
            {testResult.ok ? (
              <CheckCircle2 className="w-4 h-4 text-emerald-400 shrink-0 mt-0.5" />
            ) : (
              <XCircle className="w-4 h-4 text-rose-400 shrink-0 mt-0.5" />
            )}
            <span>{testResult.message}</span>
          </div>
        )}

        <div className="flex items-center justify-between pt-2 border-t border-slate-800">
          <button
            type="button"
            onClick={handleTest}
            disabled={testing}
            className="inline-flex items-center gap-1.5 rounded-xl border border-slate-700 bg-slate-800 hover:bg-slate-700 px-3.5 py-2 text-xs font-medium text-slate-200 cursor-pointer"
          >
            {testing && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
            Test Connection
          </button>

          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={onClose}
              className="rounded-xl px-3.5 py-2 text-xs text-slate-400 hover:text-white cursor-pointer"
            >
              Cancel
            </button>
            <button
              type="button"
              onClick={() => {
                onSave(draft);
                onClose();
              }}
              className="rounded-xl bg-indigo-600 hover:bg-indigo-500 px-4 py-2 text-xs font-semibold text-white cursor-pointer"
            >
              Save LLM Engine
            </button>
          </div>
        </div>
      </div>
    </div>
  );
};
