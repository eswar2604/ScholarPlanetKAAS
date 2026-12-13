import React, { useState } from 'react';
import {
  AlertTriangle,
  BookOpen,
  CheckSquare,
  Cpu,
  FileText,
  Film,
  HelpCircle,
  Loader2,
  Mic,
  Plus,
  Presentation,
  Sparkles,
  Square,
  Upload,
} from 'lucide-react';
import { SERVICE_LIST } from '../data/seedData';
import type { GeneratedArtifact, KnowledgeSource, LlmConfig, ServiceType } from '../types/kaas';
import { extractTextFromFile } from '../utils/pdfParser';
import { ArtifactViewer } from './ArtifactViewer';

interface KaasStudioViewProps {
  sources: KnowledgeSource[];
  artifacts: GeneratedArtifact[];
  balance: number;
  llmConfig: LlmConfig;
  llmWarning: string | null;
  onAddSource: (source: KnowledgeSource) => void;
  onGenerateArtifact: (type: ServiceType, selectedSources: KnowledgeSource[]) => Promise<GeneratedArtifact | null>;
  onGoToApplyCredits: () => void;
  onOpenLlmSettings: () => void;
}

const SERVICE_ICONS: Record<ServiceType, React.ReactNode> = {
  notes: <FileText className="w-4 h-4" />,
  keynotes: <Presentation className="w-4 h-4" />,
  mcqs: <HelpCircle className="w-4 h-4" />,
  video: <Film className="w-4 h-4" />,
  podcast: <Mic className="w-4 h-4" />,
};

export const KaasStudioView: React.FC<KaasStudioViewProps> = ({
  sources,
  artifacts,
  balance,
  llmConfig,
  llmWarning,
  onAddSource,
  onGenerateArtifact,
  onGoToApplyCredits,
  onOpenLlmSettings,
}) => {
  const [selectedSourceIds, setSelectedSourceIds] = useState<string[]>(
    sources.map((s) => s.id)
  );
  const [activeArtifactId, setActiveArtifactId] = useState<string | null>(
    artifacts[0]?.id ?? null
  );
  const [generatingType, setGeneratingType] = useState<ServiceType | null>(null);
  const [parsingFile, setParsingFile] = useState(false);
  const [parseMessage, setParseMessage] = useState<string | null>(null);
  const [showAddModal, setShowAddModal] = useState(false);
  const [newTitle, setNewTitle] = useState('');
  const [newContent, setNewContent] = useState('');

  const selectedSources = sources.filter((s) => selectedSourceIds.includes(s.id));
  const activeArtifact = artifacts.find((a) => a.id === activeArtifactId) ?? artifacts[0] ?? null;

  const toggleSource = (id: string) => {
    setSelectedSourceIds((prev) =>
      prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]
    );
  };

  const handleFileUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setParsingFile(true);
    setParseMessage(null);
    try {
      const parsed = await extractTextFromFile(file);
      const src: KnowledgeSource = {
        id: `src-${Date.now().toString(36)}`,
        title: file.name,
        type: file.name.toLowerCase().endsWith('.pdf') ? 'pdf' : 'text',
        content: parsed.text,
        wordCount: parsed.wordCount,
        addedAt: new Date().toISOString(),
      };
      onAddSource(src);
      setSelectedSourceIds((prev) => [...prev, src.id]);
      setParseMessage(
        parsed.pageCount
          ? `Extracted ${parsed.wordCount} words across ${parsed.pageCount} PDF page(s).`
          : `Loaded ${parsed.wordCount} words from ${file.name}.`
      );
    } catch (err) {
      setParseMessage(
        `Failed to parse ${file.name}: ${err instanceof Error ? err.message : 'Unknown error'}`
      );
    } finally {
      setParsingFile(false);
      e.target.value = '';
    }
  };

  const handleAddTextSource = (e: React.FormEvent) => {
    e.preventDefault();
    if (!newTitle.trim() || !newContent.trim()) return;
    const src: KnowledgeSource = {
      id: `src-${Date.now().toString(36)}`,
      title: newTitle.trim(),
      type: 'text',
      content: newContent.trim(),
      wordCount: newContent.trim().split(/\s+/).filter(Boolean).length,
      addedAt: new Date().toISOString(),
    };
    onAddSource(src);
    setSelectedSourceIds((prev) => [...prev, src.id]);
    setNewTitle('');
    setNewContent('');
    setShowAddModal(false);
  };

  const handleGenerate = async (type: ServiceType) => {
    if (selectedSources.length === 0 || generatingType) return;
    setGeneratingType(type);
    const created = await onGenerateArtifact(type, selectedSources);
    setGeneratingType(null);
    if (created) {
      setActiveArtifactId(created.id);
    }
  };

  return (
    <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
      {/* Left Column: Knowledge Sources */}
      <div className="lg:col-span-4 space-y-4">
        <div className="bg-slate-900/80 border border-slate-800 rounded-2xl p-4 space-y-4">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2">
              <BookOpen className="w-4 h-4 text-indigo-400" />
              <h2 className="text-sm font-semibold text-white">Knowledge Sources</h2>
            </div>
            <span className="text-xs text-slate-400">{selectedSources.length} selected</span>
          </div>

          <div className="flex gap-2">
            <button
              type="button"
              onClick={() => setShowAddModal((v) => !v)}
              className="flex-1 inline-flex items-center justify-center gap-1.5 rounded-xl bg-slate-800 hover:bg-slate-700 px-3 py-2 text-xs font-medium text-slate-100 cursor-pointer"
            >
              <Plus className="w-3.5 h-3.5" /> Add Text / Note
            </button>
            <label className="flex-1 inline-flex items-center justify-center gap-1.5 rounded-xl border border-slate-700 hover:bg-slate-800 px-3 py-2 text-xs font-medium text-slate-200 cursor-pointer">
              {parsingFile ? (
                <Loader2 className="w-3.5 h-3.5 animate-spin" />
              ) : (
                <Upload className="w-3.5 h-3.5" />
              )}
              {parsingFile ? 'Parsing PDF...' : 'Upload PDF / .txt'}
              <input
                type="file"
                accept=".pdf,.txt,.md,.csv,.json"
                onChange={handleFileUpload}
                className="hidden"
              />
            </label>
          </div>

          {parseMessage && (
            <div className="text-[11px] text-emerald-300 bg-emerald-500/10 border border-emerald-500/30 rounded-lg px-2.5 py-1.5">
              {parseMessage}
            </div>
          )}

          {showAddModal && (
            <form
              onSubmit={handleAddTextSource}
              className="bg-slate-950 border border-slate-800 rounded-xl p-3 space-y-2.5"
            >
              <input
                type="text"
                required
                placeholder="Source title (e.g. Lecture 4 Notes)"
                value={newTitle}
                onChange={(e) => setNewTitle(e.target.value)}
                className="w-full rounded-lg bg-slate-900 border border-slate-800 px-3 py-1.5 text-xs text-white focus:outline-none focus:border-indigo-500"
              />
              <textarea
                rows={4}
                required
                placeholder="Paste source text, transcript, or article content..."
                value={newContent}
                onChange={(e) => setNewContent(e.target.value)}
                className="w-full rounded-lg bg-slate-900 border border-slate-800 px-3 py-1.5 text-xs text-white focus:outline-none focus:border-indigo-500"
              />
              <div className="flex justify-end gap-2">
                <button
                  type="button"
                  onClick={() => setShowAddModal(false)}
                  className="text-xs text-slate-400 hover:text-slate-200 px-2 py-1"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  className="rounded-lg bg-indigo-600 hover:bg-indigo-500 px-3 py-1 text-xs font-semibold text-white cursor-pointer"
                >
                  Save Source
                </button>
              </div>
            </form>
          )}

          <div className="space-y-2 max-h-[340px] overflow-y-auto pr-1">
            {sources.map((src) => {
              const checked = selectedSourceIds.includes(src.id);
              return (
                <button
                  key={src.id}
                  type="button"
                  onClick={() => toggleSource(src.id)}
                  className={`w-full text-left rounded-xl border p-3 flex items-start gap-2.5 transition cursor-pointer ${
                    checked
                      ? 'border-indigo-500/50 bg-indigo-500/10'
                      : 'border-slate-800 bg-slate-950/60 hover:border-slate-700'
                  }`}
                >
                  {checked ? (
                    <CheckSquare className="w-4 h-4 text-indigo-400 mt-0.5 shrink-0" />
                  ) : (
                    <Square className="w-4 h-4 text-slate-500 mt-0.5 shrink-0" />
                  )}
                  <div className="min-w-0">
                    <div className="text-xs font-medium text-slate-100 truncate">{src.title}</div>
                    <div className="text-[11px] text-slate-400 mt-0.5">
                      {src.type.toUpperCase()} • {src.wordCount} words
                    </div>
                  </div>
                </button>
              );
            })}
          </div>
        </div>

        {/* Generated Artifacts History */}
        <div className="bg-slate-900/80 border border-slate-800 rounded-2xl p-4 space-y-3">
          <h3 className="text-sm font-semibold text-white">Studio Outputs ({artifacts.length})</h3>
          {artifacts.length === 0 ? (
            <p className="text-xs text-slate-500">
              Select a source above and click any KaaS output button on the right to generate your first artifact.
            </p>
          ) : (
            <div className="space-y-2 max-h-[260px] overflow-y-auto pr-1">
              {artifacts.map((art) => (
                <button
                  key={art.id}
                  type="button"
                  onClick={() => setActiveArtifactId(art.id)}
                  className={`w-full text-left rounded-xl border p-2.5 flex items-center justify-between gap-2 transition cursor-pointer ${
                    activeArtifact?.id === art.id
                      ? 'border-indigo-500 bg-indigo-500/15'
                      : 'border-slate-800 bg-slate-950/60 hover:border-slate-700'
                  }`}
                >
                  <div className="flex items-center gap-2 min-w-0">
                    <span className="text-indigo-400 shrink-0">{SERVICE_ICONS[art.type]}</span>
                    <span className="text-xs font-medium text-slate-200 truncate">{art.title}</span>
                  </div>
                  <span className="text-[11px] text-slate-400 shrink-0">-{art.creditsSpent} cr</span>
                </button>
              ))}
            </div>
          )}
        </div>
      </div>

      {/* Right Column: Studio Generators + Active Viewer */}
      <div className="lg:col-span-8 space-y-5">
        <div className="bg-slate-900/80 border border-slate-800 rounded-2xl p-4 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <Sparkles className="w-4 h-4 text-indigo-400" />
              <h2 className="text-sm font-semibold text-white">
                Generate KaaS Outputs (NotebookLM Studio)
              </h2>
            </div>
            <div className="flex items-center gap-3">
              <button
                type="button"
                onClick={onOpenLlmSettings}
                className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-950 hover:border-indigo-500 px-2.5 py-1 text-[11px] font-medium text-slate-200 cursor-pointer"
              >
                <Cpu className="w-3.5 h-3.5 text-indigo-400" />
                {llmConfig.provider === 'heuristic'
                  ? 'Engine: Local Heuristic'
                  : `OSS LLM: ${llmConfig.model}`}
              </button>
              <div className="text-xs text-slate-400">
                Available Balance:{' '}
                <span className="font-bold text-indigo-300">{balance} credits</span>
              </div>
            </div>
          </div>

          {llmWarning && (
            <div className="rounded-xl border border-amber-500/30 bg-amber-500/10 px-3.5 py-2 text-xs text-amber-200 flex items-center justify-between gap-2">
              <span>{llmWarning}</span>
              <button
                type="button"
                onClick={onOpenLlmSettings}
                className="underline font-semibold text-amber-300 shrink-0 cursor-pointer"
              >
                Configure LLM
              </button>
            </div>
          )}

          <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-5 gap-2.5">
            {SERVICE_LIST.map((svc) => {
              const affordable = balance >= svc.cost;
              const isBusy = generatingType === svc.id;
              return (
                <button
                  key={svc.id}
                  type="button"
                  disabled={!affordable || selectedSources.length === 0 || Boolean(generatingType)}
                  onClick={() => handleGenerate(svc.id)}
                  className={`rounded-xl border p-3 text-left flex flex-col justify-between gap-2 transition ${
                    affordable && selectedSources.length > 0
                      ? 'border-slate-700 bg-slate-950/80 hover:border-indigo-500 hover:bg-indigo-500/10 cursor-pointer'
                      : 'border-slate-800/70 bg-slate-950/40 opacity-50 cursor-not-allowed'
                  }`}
                >
                  <div className="flex items-center justify-between text-indigo-300">
                    {isBusy ? (
                      <Loader2 className="w-4 h-4 animate-spin" />
                    ) : (
                      SERVICE_ICONS[svc.id]
                    )}
                    <span className="text-xs font-bold px-2 py-0.5 rounded-full bg-indigo-500/15 text-indigo-300">
                      {svc.cost} cr
                    </span>
                  </div>
                  <div>
                    <div className="text-xs font-semibold text-white">{svc.shortName}</div>
                    <div className="text-[11px] text-slate-400 line-clamp-2 mt-0.5">
                      {svc.description}
                    </div>
                  </div>
                </button>
              );
            })}
          </div>

          {balance < 60 && (
            <div className="rounded-xl border border-amber-500/30 bg-amber-500/10 px-3.5 py-2.5 flex flex-wrap items-center justify-between gap-2 text-xs text-amber-200">
              <div className="flex items-center gap-2">
                <AlertTriangle className="w-4 h-4 text-amber-400 shrink-0" />
                <span>
                  Low credits ({balance} cr remaining). Some heavy pipelines like PPT-to-Video (60 cr) require additional credits.
                </span>
              </div>
              <button
                type="button"
                onClick={onGoToApplyCredits}
                className="font-semibold underline text-amber-300 hover:text-amber-200 cursor-pointer"
              >
                Apply for Credits →
              </button>
            </div>
          )}
        </div>

        {activeArtifact ? (
          <ArtifactViewer artifact={activeArtifact} />
        ) : (
          <div className="bg-slate-900/50 border border-dashed border-slate-800 rounded-2xl p-12 text-center space-y-2">
            <Sparkles className="w-8 h-8 text-indigo-400/70 mx-auto" />
            <h3 className="text-base font-semibold text-slate-200">
              Your KaaS Studio Canvas is Ready
            </h3>
            <p className="text-xs text-slate-400 max-w-md mx-auto">
              Choose one or more knowledge sources on the left and click <strong>Notes</strong>,{' '}
              <strong>Keynotes</strong>, <strong>MCQs</strong>, <strong>Videos (PPT→Video)</strong>, or{' '}
              <strong>Podcast</strong> above to generate grounded outputs.
            </p>
          </div>
        )}
      </div>
    </div>
  );
};
