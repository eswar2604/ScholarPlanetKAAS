import { useEffect, useState } from 'react';
import {
  Coins,
  FilePlus2,
  Receipt,
  RotateCcw,
  ShieldCheck,
  Sparkles,
} from 'lucide-react';
import { ApplyCreditsView } from './components/ApplyCreditsView';
import { CreditLedgerView } from './components/CreditLedgerView';
import { KaasStudioView } from './components/KaasStudioView';
import { SanctionerConsoleView } from './components/SanctionerConsoleView';
import {
  INITIAL_APPLICATIONS,
  INITIAL_BALANCE,
  INITIAL_SOURCES,
  INITIAL_TRANSACTIONS,
  SERVICE_CONFIGS,
} from './data/seedData';
import type {
  CreditApplication,
  CreditTransaction,
  GeneratedArtifact,
  KnowledgeSource,
  ServiceType,
} from './types/kaas';
import { generateArtifactFromSources } from './utils/generator';

type ActiveTab = 'studio' | 'apply' | 'sanctioner' | 'ledger';

const STORAGE_KEY = 'spkaas_prototype_state_v1';

interface PersistedState {
  balance: number;
  sources: KnowledgeSource[];
  applications: CreditApplication[];
  transactions: CreditTransaction[];
  artifacts: GeneratedArtifact[];
}

function loadInitialState(): PersistedState {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (raw) {
      return JSON.parse(raw) as PersistedState;
    }
  } catch {
    // ignore storage errors
  }
  return {
    balance: INITIAL_BALANCE,
    sources: INITIAL_SOURCES,
    applications: INITIAL_APPLICATIONS,
    transactions: INITIAL_TRANSACTIONS,
    artifacts: [],
  };
}

export function App() {
  const [activeTab, setActiveTab] = useState<ActiveTab>('studio');
  const [state, setState] = useState<PersistedState>(loadInitialState);

  useEffect(() => {
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify(state));
    } catch {
      // ignore storage quota errors
    }
  }, [state]);

  const pendingCount = state.applications.filter((a) => a.status === 'pending').length;

  const handleAddSource = (source: KnowledgeSource) => {
    setState((prev) => ({
      ...prev,
      sources: [source, ...prev.sources],
    }));
  };

  const handleGenerateArtifact = async (
    type: ServiceType,
    selectedSources: KnowledgeSource[]
  ): Promise<GeneratedArtifact | null> => {
    const cfg = SERVICE_CONFIGS[type];
    if (state.balance < cfg.cost || selectedSources.length === 0) {
      return null;
    }

    // Simulate realistic pipeline processing time
    await new Promise((res) => setTimeout(res, Math.round(cfg.etaSeconds * 650)));

    const artifact = generateArtifactFromSources(type, selectedSources);
    const newBalance = state.balance - cfg.cost;
    const txn: CreditTransaction = {
      id: `TXN-${Date.now().toString(36).toUpperCase()}`,
      type: 'usage',
      amount: -cfg.cost,
      balanceAfter: newBalance,
      description: `Generated ${cfg.name} (${selectedSources[0].title})`,
      serviceType: type,
      sourceTitle: selectedSources[0].title,
      timestamp: new Date().toISOString(),
    };

    setState((prev) => ({
      ...prev,
      balance: prev.balance - cfg.cost,
      artifacts: [artifact, ...prev.artifacts],
      transactions: [txn, ...prev.transactions],
    }));

    return artifact;
  };

  const handleSubmitApplication = (
    appInput: Omit<
      CreditApplication,
      'id' | 'status' | 'sanctionedCredits' | 'reviewerRemarks' | 'createdAt' | 'reviewedAt'
    >
  ) => {
    const newApp: CreditApplication = {
      ...appInput,
      id: `APP-2026-${Math.floor(200 + Math.random() * 799)}`,
      status: 'pending',
      sanctionedCredits: null,
      reviewerRemarks: '',
      createdAt: new Date().toISOString(),
      reviewedAt: null,
    };
    setState((prev) => ({
      ...prev,
      applications: [newApp, ...prev.applications],
    }));
  };

  const handleSanctionDecision = (
    applicationId: string,
    decision: 'approved' | 'partial' | 'rejected',
    sanctionedCredits: number,
    remarks: string,
    validityDays: number
  ) => {
    setState((prev) => {
      const target = prev.applications.find((a) => a.id === applicationId);
      if (!target || target.status !== 'pending') return prev;

      const granted = decision === 'rejected' ? 0 : Math.max(0, sanctionedCredits);
      const nextBalance = prev.balance + granted;

      const updatedApps = prev.applications.map((app) =>
        app.id === applicationId
          ? {
              ...app,
              status: decision,
              sanctionedCredits: granted,
              reviewerRemarks: remarks,
              validityDays,
              reviewedAt: new Date().toISOString(),
            }
          : app
      );

      const nextTxns =
        granted > 0
          ? [
              {
                id: `TXN-${Date.now().toString(36).toUpperCase()}`,
                type: 'sanction' as const,
                amount: granted,
                balanceAfter: nextBalance,
                description: `Sanctioned credits for ${applicationId} (${decision})`,
                timestamp: new Date().toISOString(),
              },
              ...prev.transactions,
            ]
          : prev.transactions;

      return {
        ...prev,
        balance: nextBalance,
        applications: updatedApps,
        transactions: nextTxns,
      };
    });
  };

  const handleResetDemo = () => {
    localStorage.removeItem(STORAGE_KEY);
    setState({
      balance: INITIAL_BALANCE,
      sources: INITIAL_SOURCES,
      applications: INITIAL_APPLICATIONS,
      transactions: INITIAL_TRANSACTIONS,
      artifacts: [],
    });
  };

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100 flex flex-col">
      {/* Top Navbar */}
      <header className="sticky top-0 z-30 border-b border-slate-800/90 bg-slate-950/90 backdrop-blur-md">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 h-16 flex items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <div className="w-9 h-9 rounded-xl bg-gradient-to-br from-indigo-500 to-violet-600 flex items-center justify-center shadow-lg shadow-indigo-500/20">
              <Sparkles className="w-5 h-5 text-white" />
            </div>
            <div>
              <div className="text-sm font-bold tracking-tight text-white">
                SPKAAS <span className="text-indigo-400 font-medium">Studio</span>
              </div>
              <div className="text-[11px] text-slate-400 hidden sm:block">
                Knowledge as a Service • Credits Sanctioner Prototype
              </div>
            </div>
          </div>

          {/* Navigation Tabs */}
          <nav className="flex items-center gap-1 bg-slate-900 border border-slate-800 rounded-xl p-1">
            <button
              type="button"
              onClick={() => setActiveTab('studio')}
              className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium transition cursor-pointer ${
                activeTab === 'studio'
                  ? 'bg-indigo-600 text-white'
                  : 'text-slate-400 hover:text-slate-200'
              }`}
            >
              <Sparkles className="w-3.5 h-3.5" />
              <span className="hidden md:inline">KaaS Studio</span>
            </button>

            <button
              type="button"
              onClick={() => setActiveTab('apply')}
              className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium transition cursor-pointer ${
                activeTab === 'apply'
                  ? 'bg-indigo-600 text-white'
                  : 'text-slate-400 hover:text-slate-200'
              }`}
            >
              <FilePlus2 className="w-3.5 h-3.5" />
              <span className="hidden md:inline">Apply Credits</span>
            </button>

            <button
              type="button"
              onClick={() => setActiveTab('sanctioner')}
              className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium transition cursor-pointer ${
                activeTab === 'sanctioner'
                  ? 'bg-indigo-600 text-white'
                  : 'text-slate-400 hover:text-slate-200'
              }`}
            >
              <ShieldCheck className="w-3.5 h-3.5" />
              <span className="hidden md:inline">Sanctioner Console</span>
              {pendingCount > 0 && (
                <span className="ml-0.5 px-1.5 py-0.2 rounded-full bg-amber-500 text-slate-950 text-[10px] font-bold">
                  {pendingCount}
                </span>
              )}
            </button>

            <button
              type="button"
              onClick={() => setActiveTab('ledger')}
              className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium transition cursor-pointer ${
                activeTab === 'ledger'
                  ? 'bg-indigo-600 text-white'
                  : 'text-slate-400 hover:text-slate-200'
              }`}
            >
              <Receipt className="w-3.5 h-3.5" />
              <span className="hidden md:inline">Ledger</span>
            </button>
          </nav>

          {/* Right: Credit Balance + Reset */}
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => setActiveTab('apply')}
              className="inline-flex items-center gap-1.5 rounded-xl border border-indigo-500/30 bg-indigo-500/10 hover:bg-indigo-500/20 px-3 py-1.5 text-xs font-semibold text-indigo-300 cursor-pointer"
              title="Click to apply for more credits"
            >
              <Coins className="w-3.5 h-3.5 text-amber-400" />
              <span>{state.balance.toLocaleString()} cr</span>
            </button>
            <button
              type="button"
              onClick={handleResetDemo}
              className="rounded-xl border border-slate-800 bg-slate-900 hover:bg-slate-800 p-2 text-slate-400 hover:text-slate-200 cursor-pointer"
              title="Reset prototype demo data"
            >
              <RotateCcw className="w-3.5 h-3.5" />
            </button>
          </div>
        </div>
      </header>

      {/* Main Content */}
      <main className="flex-1 max-w-7xl w-full mx-auto px-4 sm:px-6 py-6">
        {activeTab === 'studio' && (
          <KaasStudioView
            sources={state.sources}
            artifacts={state.artifacts}
            balance={state.balance}
            onAddSource={handleAddSource}
            onGenerateArtifact={handleGenerateArtifact}
            onGoToApplyCredits={() => setActiveTab('apply')}
          />
        )}

        {activeTab === 'apply' && (
          <ApplyCreditsView
            applications={state.applications}
            onSubmitApplication={handleSubmitApplication}
            onSwitchToSanctioner={() => setActiveTab('sanctioner')}
          />
        )}

        {activeTab === 'sanctioner' && (
          <SanctionerConsoleView
            applications={state.applications}
            currentBalance={state.balance}
            onSanctionDecision={handleSanctionDecision}
          />
        )}

        {activeTab === 'ledger' && (
          <CreditLedgerView transactions={state.transactions} balance={state.balance} />
        )}
      </main>
    </div>
  );
}

export default App;
