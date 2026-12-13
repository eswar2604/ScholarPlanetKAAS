import React, { useState } from 'react';
import {
  Calculator,
  CheckCircle2,
  Clock,
  Send,
  ShieldAlert,
  Sparkles,
  XCircle,
} from 'lucide-react';
import { SERVICE_LIST } from '../data/seedData';
import type {
  ApplicationTier,
  CreditApplication,
  WorkloadPlan,
} from '../types/kaas';
import {
  TIER_CAPS,
  calculateWorkloadCredits,
  evaluatePolicyRisk,
} from '../utils/creditRules';

interface ApplyCreditsViewProps {
  applications: CreditApplication[];
  onSubmitApplication: (app: Omit<CreditApplication, 'id' | 'status' | 'sanctionedCredits' | 'reviewerRemarks' | 'createdAt' | 'reviewedAt'>) => void;
  onSwitchToSanctioner: () => void;
}

const DEFAULT_WORKLOAD: WorkloadPlan = {
  notes: 4,
  keynotes: 2,
  mcqs: 3,
  video: 1,
  podcast: 1,
};

export const ApplyCreditsView: React.FC<ApplyCreditsViewProps> = ({
  applications,
  onSubmitApplication,
  onSwitchToSanctioner,
}) => {
  const [applicantName, setApplicantName] = useState('Elena Vance');
  const [email, setEmail] = useState('elena@spkaas.ai');
  const [organization, setOrganization] = useState('SPKAAS Workspace');
  const [department, setDepartment] = useState('AI Curriculum & Research');
  const [tier, setTier] = useState<ApplicationTier>('Academic');
  const [validityDays, setValidityDays] = useState(60);
  const [workload, setWorkload] = useState<WorkloadPlan>(DEFAULT_WORKLOAD);
  const [justification, setJustification] = useState(
    'Generating grounded study notes, keynote decks, MCQs, and PPT-to-Video modules for our upcoming AI Systems cohort.'
  );
  const [submittedId, setSubmittedId] = useState<string | null>(null);

  const requestedCredits = calculateWorkloadCredits(workload);
  const risk = evaluatePolicyRisk(tier, requestedCredits);

  const updateWorkloadCount = (key: keyof WorkloadPlan, delta: number) => {
    setWorkload((prev) => ({
      ...prev,
      [key]: Math.max(0, prev[key] + delta),
    }));
  };

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (requestedCredits <= 0) return;

    onSubmitApplication({
      applicantName: applicantName.trim() || 'Workspace User',
      email: email.trim() || 'user@spkaas.ai',
      organization: organization.trim() || 'SPKAAS',
      department: department.trim() || 'General',
      tier,
      plannedWorkload: { ...workload },
      requestedCredits,
      justification: justification.trim() || 'Standard KaaS studio workload.',
      validityDays,
    });
    setSubmittedId(`Submitted (${requestedCredits} credits)`);
    setTimeout(() => setSubmittedId(null), 5000);
  };

  const statusBadge = (status: CreditApplication['status']) => {
    switch (status) {
      case 'approved':
        return (
          <span className="inline-flex items-center gap-1 rounded-full bg-emerald-500/15 px-2.5 py-0.5 text-xs font-medium text-emerald-300 border border-emerald-500/30">
            <CheckCircle2 className="w-3 h-3" /> Approved
          </span>
        );
      case 'partial':
        return (
          <span className="inline-flex items-center gap-1 rounded-full bg-amber-500/15 px-2.5 py-0.5 text-xs font-medium text-amber-300 border border-amber-500/30">
            <Sparkles className="w-3 h-3" /> Partial Sanction
          </span>
        );
      case 'rejected':
        return (
          <span className="inline-flex items-center gap-1 rounded-full bg-rose-500/15 px-2.5 py-0.5 text-xs font-medium text-rose-300 border border-rose-500/30">
            <XCircle className="w-3 h-3" /> Rejected
          </span>
        );
      default:
        return (
          <span className="inline-flex items-center gap-1 rounded-full bg-indigo-500/15 px-2.5 py-0.5 text-xs font-medium text-indigo-300 border border-indigo-500/30">
            <Clock className="w-3 h-3" /> Pending Review
          </span>
        );
    }
  };

  return (
    <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
      {/* Left: Application Form */}
      <form
        onSubmit={handleSubmit}
        className="lg:col-span-7 bg-slate-900/80 border border-slate-800 rounded-2xl p-6 space-y-6"
      >
        <div className="flex items-start justify-between gap-4 border-b border-slate-800 pb-4">
          <div>
            <h2 className="text-xl font-semibold text-white">Apply for KaaS Credits</h2>
            <p className="text-sm text-slate-400 mt-1">
              Estimate your NotebookLM-style workload across Notes, Keynotes, MCQs, PPT-to-Video, and Podcasts, then submit for Sanctioner approval.
            </p>
          </div>
          <div className="text-right shrink-0">
            <div className="text-xs uppercase tracking-wider text-slate-400">Estimated Request</div>
            <div className="text-2xl font-bold text-indigo-400">{requestedCredits} cr</div>
          </div>
        </div>

        {/* Applicant Details */}
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <div>
            <label className="block text-xs font-medium text-slate-400 mb-1.5">Applicant Name</label>
            <input
              type="text"
              required
              value={applicantName}
              onChange={(e) => setApplicantName(e.target.value)}
              className="w-full rounded-xl bg-slate-950 border border-slate-800 px-3.5 py-2 text-sm text-slate-100 focus:outline-none focus:border-indigo-500"
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-400 mb-1.5">Email</label>
            <input
              type="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              className="w-full rounded-xl bg-slate-950 border border-slate-800 px-3.5 py-2 text-sm text-slate-100 focus:outline-none focus:border-indigo-500"
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-400 mb-1.5">Organization / Institution</label>
            <input
              type="text"
              required
              value={organization}
              onChange={(e) => setOrganization(e.target.value)}
              className="w-full rounded-xl bg-slate-950 border border-slate-800 px-3.5 py-2 text-sm text-slate-100 focus:outline-none focus:border-indigo-500"
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-400 mb-1.5">Department / Team</label>
            <input
              type="text"
              required
              value={department}
              onChange={(e) => setDepartment(e.target.value)}
              className="w-full rounded-xl bg-slate-950 border border-slate-800 px-3.5 py-2 text-sm text-slate-100 focus:outline-none focus:border-indigo-500"
            />
          </div>
        </div>

        {/* Tier & Validity */}
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <div>
            <label className="block text-xs font-medium text-slate-400 mb-1.5">
              Sanction Tier (Policy Cap)
            </label>
            <select
              value={tier}
              onChange={(e) => setTier(e.target.value as ApplicationTier)}
              className="w-full rounded-xl bg-slate-950 border border-slate-800 px-3.5 py-2 text-sm text-slate-100 focus:outline-none focus:border-indigo-500"
            >
              {(Object.keys(TIER_CAPS) as ApplicationTier[]).map((t) => (
                <option key={t} value={t}>
                  {t} (Cap: {TIER_CAPS[t].toLocaleString()} credits)
                </option>
              ))}
            </select>
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-400 mb-1.5">Requested Validity Window</label>
            <select
              value={validityDays}
              onChange={(e) => setValidityDays(Number(e.target.value))}
              className="w-full rounded-xl bg-slate-950 border border-slate-800 px-3.5 py-2 text-sm text-slate-100 focus:outline-none focus:border-indigo-500"
            >
              <option value={30}>30 Days</option>
              <option value={60}>60 Days</option>
              <option value={90}>90 Days</option>
            </select>
          </div>
        </div>

        {/* Workload Estimator */}
        <div className="bg-slate-950/70 border border-slate-800 rounded-xl p-4 space-y-3">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2 text-sm font-medium text-slate-200">
              <Calculator className="w-4 h-4 text-indigo-400" />
              KaaS Workload Estimator
            </div>
            <span className="text-xs text-slate-400">Adjust planned outputs</span>
          </div>

          <div className="divide-y divide-slate-800/80">
            {SERVICE_LIST.map((svc) => {
              const count = workload[svc.id];
              const subtotal = count * svc.cost;
              return (
                <div key={svc.id} className="py-2.5 flex items-center justify-between gap-3">
                  <div className="min-w-0">
                    <div className="flex items-center gap-2">
                      <span className="text-sm font-medium text-slate-200">{svc.name}</span>
                      <span className="text-xs text-slate-400">({svc.cost} cr/run)</span>
                    </div>
                    <p className="text-xs text-slate-500 truncate">{svc.computeProfile}</p>
                  </div>

                  <div className="flex items-center gap-3 shrink-0">
                    <div className="flex items-center rounded-lg border border-slate-800 bg-slate-900">
                      <button
                        type="button"
                        onClick={() => updateWorkloadCount(svc.id, -1)}
                        className="px-2.5 py-1 text-sm text-slate-300 hover:bg-slate-800 rounded-l-lg"
                      >
                        -
                      </button>
                      <span className="w-8 text-center text-sm font-semibold text-white">{count}</span>
                      <button
                        type="button"
                        onClick={() => updateWorkloadCount(svc.id, 1)}
                        className="px-2.5 py-1 text-sm text-slate-300 hover:bg-slate-800 rounded-r-lg"
                      >
                        +
                      </button>
                    </div>
                    <div className="w-16 text-right text-sm font-medium text-indigo-300">
                      {subtotal} cr
                    </div>
                  </div>
                </div>
              );
            })}
          </div>
        </div>

        {/* Policy Check Banner */}
        <div
          className={`rounded-xl border p-3.5 flex items-start gap-3 text-sm ${
            risk.level === 'High'
              ? 'bg-rose-500/10 border-rose-500/30 text-rose-200'
              : risk.level === 'Moderate'
              ? 'bg-amber-500/10 border-amber-500/30 text-amber-200'
              : 'bg-emerald-500/10 border-emerald-500/30 text-emerald-200'
          }`}
        >
          <ShieldAlert className="w-4 h-4 mt-0.5 shrink-0" />
          <div>
            <div className="font-medium">Policy Pre-Check: {risk.level} Risk</div>
            <div className="text-xs opacity-90 mt-0.5">{risk.message}</div>
          </div>
        </div>

        {/* Justification */}
        <div>
          <label className="block text-xs font-medium text-slate-400 mb-1.5">
            Use-Case & Source Material Justification
          </label>
          <textarea
            rows={3}
            required
            value={justification}
            onChange={(e) => setJustification(e.target.value)}
            placeholder="Describe the documents/sources you will ingest and why these outputs are needed..."
            className="w-full rounded-xl bg-slate-950 border border-slate-800 px-3.5 py-2.5 text-sm text-slate-100 focus:outline-none focus:border-indigo-500"
          />
        </div>

        <div className="flex flex-wrap items-center justify-between gap-3 pt-2">
          {submittedId ? (
            <div className="flex items-center gap-2 text-sm text-emerald-400">
              <CheckCircle2 className="w-4 h-4" />
              <span>Application {submittedId} queued!</span>
              <button
                type="button"
                onClick={onSwitchToSanctioner}
                className="underline font-medium text-indigo-300 hover:text-indigo-200 ml-1"
              >
                Open Sanctioner Console →
              </button>
            </div>
          ) : (
            <span className="text-xs text-slate-500">
              Submitted applications appear immediately in the Sanctioner Console.
            </span>
          )}

          <button
            type="submit"
            disabled={requestedCredits <= 0}
            className="inline-flex items-center gap-2 rounded-xl bg-indigo-600 hover:bg-indigo-500 disabled:opacity-40 px-5 py-2.5 text-sm font-semibold text-white transition cursor-pointer"
          >
            <Send className="w-4 h-4" />
            Submit Credit Application ({requestedCredits} cr)
          </button>
        </div>
      </form>

      {/* Right: Application History */}
      <div className="lg:col-span-5 bg-slate-900/80 border border-slate-800 rounded-2xl p-6 flex flex-col">
        <div className="flex items-center justify-between border-b border-slate-800 pb-4 mb-4">
          <div>
            <h3 className="text-lg font-semibold text-white">Your Applications</h3>
            <p className="text-xs text-slate-400">Track pending & sanctioned credit requests</p>
          </div>
          <button
            type="button"
            onClick={onSwitchToSanctioner}
            className="text-xs font-medium text-indigo-400 hover:text-indigo-300"
          >
            Review as Sanctioner →
          </button>
        </div>

        <div className="space-y-3 overflow-y-auto max-h-[680px] pr-1">
          {applications.map((app) => (
            <div
              key={app.id}
              className="rounded-xl border border-slate-800 bg-slate-950/70 p-4 space-y-2.5"
            >
              <div className="flex items-center justify-between gap-2">
                <span className="text-xs font-mono text-slate-400">{app.id}</span>
                {statusBadge(app.status)}
              </div>
              <div className="flex items-baseline justify-between">
                <div>
                  <div className="text-sm font-semibold text-slate-100">{app.applicantName}</div>
                  <div className="text-xs text-slate-400">
                    {app.organization} • {app.tier}
                  </div>
                </div>
                <div className="text-right">
                  <div className="text-sm font-bold text-indigo-300">
                    {app.sanctionedCredits !== null
                      ? `${app.sanctionedCredits} / ${app.requestedCredits} cr`
                      : `${app.requestedCredits} cr`}
                  </div>
                  <div className="text-[11px] text-slate-500">{app.validityDays}d validity</div>
                </div>
              </div>

              <div className="flex flex-wrap gap-1.5 pt-1">
                {app.plannedWorkload.notes > 0 && (
                  <span className="text-[11px] px-2 py-0.5 rounded bg-slate-900 text-slate-300 border border-slate-800">
                    {app.plannedWorkload.notes} Notes
                  </span>
                )}
                {app.plannedWorkload.keynotes > 0 && (
                  <span className="text-[11px] px-2 py-0.5 rounded bg-slate-900 text-slate-300 border border-slate-800">
                    {app.plannedWorkload.keynotes} Keynotes
                  </span>
                )}
                {app.plannedWorkload.mcqs > 0 && (
                  <span className="text-[11px] px-2 py-0.5 rounded bg-slate-900 text-slate-300 border border-slate-800">
                    {app.plannedWorkload.mcqs} MCQs
                  </span>
                )}
                {app.plannedWorkload.video > 0 && (
                  <span className="text-[11px] px-2 py-0.5 rounded bg-slate-900 text-slate-300 border border-slate-800">
                    {app.plannedWorkload.video} Videos
                  </span>
                )}
                {app.plannedWorkload.podcast > 0 && (
                  <span className="text-[11px] px-2 py-0.5 rounded bg-slate-900 text-slate-300 border border-slate-800">
                    {app.plannedWorkload.podcast} Podcasts
                  </span>
                )}
              </div>

              {app.reviewerRemarks && (
                <div className="text-xs text-slate-300 bg-slate-900/90 border border-slate-800 rounded-lg p-2.5">
                  <span className="text-slate-500 font-medium">Sanctioner Note: </span>
                  {app.reviewerRemarks}
                </div>
              )}
            </div>
          ))}
        </div>
      </div>
    </div>
  );
};
