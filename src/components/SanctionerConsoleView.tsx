import React, { useState } from 'react';
import {
  CheckCircle2,
  Clock,
  ShieldCheck,
  SlidersHorizontal,
  XCircle,
} from 'lucide-react';
import type { ApplicationStatus, CreditApplication } from '../types/kaas';
import { evaluatePolicyRisk } from '../utils/creditRules';

interface SanctionerConsoleViewProps {
  applications: CreditApplication[];
  currentBalance: number;
  onSanctionDecision: (
    applicationId: string,
    decision: 'approved' | 'partial' | 'rejected',
    sanctionedCredits: number,
    remarks: string,
    validityDays: number
  ) => void;
}

export const SanctionerConsoleView: React.FC<SanctionerConsoleViewProps> = ({
  applications,
  currentBalance,
  onSanctionDecision,
}) => {
  const [filter, setFilter] = useState<'all' | ApplicationStatus>('all');
  const [partialAmounts, setPartialAmounts] = useState<Record<string, number>>({});
  const [remarksMap, setRemarksMap] = useState<Record<string, string>>({});
  const [validityMap, setValidityMap] = useState<Record<string, number>>({});

  const filtered = applications.filter((a) => (filter === 'all' ? true : a.status === filter));
  const pendingCount = applications.filter((a) => a.status === 'pending').length;
  const totalSanctioned = applications.reduce((sum, a) => sum + (a.sanctionedCredits ?? 0), 0);

  return (
    <div className="space-y-6">
      {/* KPI Header */}
      <div className="grid grid-cols-1 sm:grid-cols-4 gap-4">
        <div className="bg-slate-900/80 border border-slate-800 rounded-2xl p-4">
          <div className="text-xs text-slate-400">Pending Applications</div>
          <div className="text-2xl font-bold text-indigo-400 mt-1">{pendingCount}</div>
        </div>
        <div className="bg-slate-900/80 border border-slate-800 rounded-2xl p-4">
          <div className="text-xs text-slate-400">Total Applications</div>
          <div className="text-2xl font-bold text-white mt-1">{applications.length}</div>
        </div>
        <div className="bg-slate-900/80 border border-slate-800 rounded-2xl p-4">
          <div className="text-xs text-slate-400">Total Sanctioned</div>
          <div className="text-2xl font-bold text-emerald-400 mt-1">
            {totalSanctioned.toLocaleString()} cr
          </div>
        </div>
        <div className="bg-slate-900/80 border border-slate-800 rounded-2xl p-4">
          <div className="text-xs text-slate-400">Workspace Active Balance</div>
          <div className="text-2xl font-bold text-amber-300 mt-1">
            {currentBalance.toLocaleString()} cr
          </div>
        </div>
      </div>

      {/* Filter Bar */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2">
          <ShieldCheck className="w-5 h-5 text-indigo-400" />
          <h2 className="text-lg font-semibold text-white">Credits Sanctioner Queue</h2>
        </div>
        <div className="flex items-center gap-1.5 bg-slate-900 border border-slate-800 rounded-xl p-1">
          {(['all', 'pending', 'approved', 'partial', 'rejected'] as const).map((tab) => (
            <button
              key={tab}
              onClick={() => setFilter(tab)}
              className={`px-3 py-1.5 rounded-lg text-xs font-medium capitalize transition cursor-pointer ${
                filter === tab
                  ? 'bg-indigo-600 text-white'
                  : 'text-slate-400 hover:text-slate-200'
              }`}
            >
              {tab}
            </button>
          ))}
        </div>
      </div>

      {/* Queue List */}
      <div className="space-y-4">
        {filtered.length === 0 && (
          <div className="bg-slate-900/60 border border-slate-800 rounded-2xl p-10 text-center text-slate-400 text-sm">
            No credit applications match the selected filter.
          </div>
        )}

        {filtered.map((app) => {
          const risk = evaluatePolicyRisk(app.tier, app.requestedCredits);
          const partialVal =
            partialAmounts[app.id] ?? Math.min(app.requestedCredits, Math.round(risk.cap * 0.7));
          const remarksVal = remarksMap[app.id] ?? '';
          const validityVal = validityMap[app.id] ?? app.validityDays;

          return (
            <div
              key={app.id}
              className="bg-slate-900/80 border border-slate-800 rounded-2xl p-5 space-y-4"
            >
              <div className="flex flex-wrap items-start justify-between gap-4">
                <div>
                  <div className="flex items-center gap-2.5">
                    <span className="font-mono text-xs text-slate-400">{app.id}</span>
                    <span className="text-xs px-2 py-0.5 rounded-full bg-slate-800 text-slate-300">
                      {app.tier} Tier
                    </span>
                    <span
                      className={`text-xs px-2 py-0.5 rounded-full font-medium ${
                        risk.level === 'High'
                          ? 'bg-rose-500/15 text-rose-300'
                          : risk.level === 'Moderate'
                          ? 'bg-amber-500/15 text-amber-300'
                          : 'bg-emerald-500/15 text-emerald-300'
                      }`}
                    >
                      {risk.level} Risk ({risk.utilizationPct}% of {risk.cap} cap)
                    </span>
                  </div>
                  <h3 className="text-base font-semibold text-white mt-1.5">
                    {app.applicantName}{' '}
                    <span className="text-slate-400 font-normal text-sm">
                      — {app.organization} ({app.department})
                    </span>
                  </h3>
                </div>

                <div className="text-right">
                  <div className="text-xs text-slate-400">Requested Credits</div>
                  <div className="text-xl font-bold text-indigo-300">{app.requestedCredits} cr</div>
                </div>
              </div>

              <p className="text-sm text-slate-300 bg-slate-950/60 border border-slate-800/80 rounded-xl p-3">
                {app.justification}
              </p>

              {/* Planned Workload Breakdown */}
              <div className="grid grid-cols-2 sm:grid-cols-5 gap-2 text-xs">
                <div className="bg-slate-950 border border-slate-800 rounded-lg p-2.5">
                  <div className="text-slate-400">Notes (10 cr)</div>
                  <div className="text-sm font-semibold text-white">{app.plannedWorkload.notes} runs</div>
                </div>
                <div className="bg-slate-950 border border-slate-800 rounded-lg p-2.5">
                  <div className="text-slate-400">Keynotes (25 cr)</div>
                  <div className="text-sm font-semibold text-white">{app.plannedWorkload.keynotes} runs</div>
                </div>
                <div className="bg-slate-950 border border-slate-800 rounded-lg p-2.5">
                  <div className="text-slate-400">MCQs (15 cr)</div>
                  <div className="text-sm font-semibold text-white">{app.plannedWorkload.mcqs} runs</div>
                </div>
                <div className="bg-slate-950 border border-slate-800 rounded-lg p-2.5">
                  <div className="text-slate-400">PPT→Video (60 cr)</div>
                  <div className="text-sm font-semibold text-white">{app.plannedWorkload.video} runs</div>
                </div>
                <div className="bg-slate-950 border border-slate-800 rounded-lg p-2.5">
                  <div className="text-slate-400">Podcast (45 cr)</div>
                  <div className="text-sm font-semibold text-white">{app.plannedWorkload.podcast} runs</div>
                </div>
              </div>

              {app.status === 'pending' ? (
                <div className="border-t border-slate-800 pt-4 space-y-3">
                  <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
                    <div>
                      <label className="flex items-center gap-1.5 text-xs text-slate-400 mb-1">
                        <SlidersHorizontal className="w-3.5 h-3.5" />
                        Partial Sanction Amount (cr)
                      </label>
                      <input
                        type="number"
                        min={10}
                        max={app.requestedCredits}
                        value={partialVal}
                        onChange={(e) =>
                          setPartialAmounts((prev) => ({
                            ...prev,
                            [app.id]: Math.max(0, Number(e.target.value)),
                          }))
                        }
                        className="w-full rounded-xl bg-slate-950 border border-slate-800 px-3 py-2 text-sm text-white focus:outline-none focus:border-indigo-500"
                      />
                    </div>
                    <div>
                      <label className="block text-xs text-slate-400 mb-1">Validity Window</label>
                      <select
                        value={validityVal}
                        onChange={(e) =>
                          setValidityMap((prev) => ({ ...prev, [app.id]: Number(e.target.value) }))
                        }
                        className="w-full rounded-xl bg-slate-950 border border-slate-800 px-3 py-2 text-sm text-white focus:outline-none focus:border-indigo-500"
                      >
                        <option value={30}>30 Days</option>
                        <option value={60}>60 Days</option>
                        <option value={90}>90 Days</option>
                      </select>
                    </div>
                    <div>
                      <label className="block text-xs text-slate-400 mb-1">Sanctioner Remarks</label>
                      <input
                        type="text"
                        placeholder="Optional policy note..."
                        value={remarksVal}
                        onChange={(e) =>
                          setRemarksMap((prev) => ({ ...prev, [app.id]: e.target.value }))
                        }
                        className="w-full rounded-xl bg-slate-950 border border-slate-800 px-3 py-2 text-sm text-white focus:outline-none focus:border-indigo-500"
                      />
                    </div>
                  </div>

                  <div className="flex flex-wrap items-center justify-end gap-2.5 pt-1">
                    <button
                      type="button"
                      onClick={() =>
                        onSanctionDecision(
                          app.id,
                          'rejected',
                          0,
                          remarksVal || 'Rejected: Insufficient workload alignment with tier policy.',
                          validityVal
                        )
                      }
                      className="inline-flex items-center gap-1.5 rounded-xl border border-rose-500/40 bg-rose-500/10 hover:bg-rose-500/20 px-3.5 py-2 text-xs font-semibold text-rose-300 cursor-pointer"
                    >
                      <XCircle className="w-4 h-4" /> Reject
                    </button>

                    <button
                      type="button"
                      onClick={() =>
                        onSanctionDecision(
                          app.id,
                          'partial',
                          partialVal,
                          remarksVal || `Partially sanctioned ${partialVal} credits for ${validityVal} days.`,
                          validityVal
                        )
                      }
                      className="inline-flex items-center gap-1.5 rounded-xl border border-amber-500/40 bg-amber-500/10 hover:bg-amber-500/20 px-3.5 py-2 text-xs font-semibold text-amber-300 cursor-pointer"
                    >
                      <Clock className="w-4 h-4" /> Partial Sanction ({partialVal} cr)
                    </button>

                    <button
                      type="button"
                      onClick={() =>
                        onSanctionDecision(
                          app.id,
                          'approved',
                          app.requestedCredits,
                          remarksVal || `Full sanction of ${app.requestedCredits} credits approved.`,
                          validityVal
                        )
                      }
                      className="inline-flex items-center gap-1.5 rounded-xl bg-emerald-600 hover:bg-emerald-500 px-4 py-2 text-xs font-semibold text-white cursor-pointer"
                    >
                      <CheckCircle2 className="w-4 h-4" /> Approve Full ({app.requestedCredits} cr)
                    </button>
                  </div>
                </div>
              ) : (
                <div className="border-t border-slate-800 pt-3 flex flex-wrap items-center justify-between gap-2 text-xs">
                  <div className="text-slate-400">
                    Decision:{' '}
                    <span className="font-semibold text-slate-200 uppercase">{app.status}</span> —{' '}
                    <span className="text-emerald-300 font-semibold">
                      {app.sanctionedCredits ?? 0} credits sanctioned
                    </span>
                  </div>
                  {app.reviewerRemarks && (
                    <div className="text-slate-400 italic">"{app.reviewerRemarks}"</div>
                  )}
                </div>
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
};
