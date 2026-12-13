import React from 'react';
import { ArrowDownRight, ArrowUpRight, Receipt } from 'lucide-react';
import { SERVICE_LIST } from '../data/seedData';
import type { CreditTransaction, ServiceType } from '../types/kaas';

interface CreditLedgerViewProps {
  transactions: CreditTransaction[];
  balance: number;
}

export const CreditLedgerView: React.FC<CreditLedgerViewProps> = ({
  transactions,
  balance,
}) => {
  const totalSanctioned = transactions
    .filter((t) => t.type === 'sanction')
    .reduce((sum, t) => sum + t.amount, 0);

  const totalSpent = transactions
    .filter((t) => t.type === 'usage')
    .reduce((sum, t) => sum + Math.abs(t.amount), 0);

  const spendByService = SERVICE_LIST.map((svc) => {
    const spent = transactions
      .filter((t) => t.type === 'usage' && t.serviceType === (svc.id as ServiceType))
      .reduce((sum, t) => sum + Math.abs(t.amount), 0);
    return { ...svc, spent };
  });

  return (
    <div className="space-y-6">
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
        <div className="bg-slate-900/80 border border-slate-800 rounded-2xl p-4">
          <div className="text-xs text-slate-400">Total Sanctioned Credits</div>
          <div className="text-2xl font-bold text-emerald-400 mt-1">
            +{totalSanctioned.toLocaleString()} cr
          </div>
        </div>
        <div className="bg-slate-900/80 border border-slate-800 rounded-2xl p-4">
          <div className="text-xs text-slate-400">Total Consumed in Studio</div>
          <div className="text-2xl font-bold text-rose-400 mt-1">
            -{totalSpent.toLocaleString()} cr
          </div>
        </div>
        <div className="bg-slate-900/80 border border-slate-800 rounded-2xl p-4">
          <div className="text-xs text-slate-400">Current Available Balance</div>
          <div className="text-2xl font-bold text-indigo-400 mt-1">
            {balance.toLocaleString()} cr
          </div>
        </div>
      </div>

      {/* Spend Breakdown */}
      <div className="bg-slate-900/80 border border-slate-800 rounded-2xl p-5 space-y-3">
        <h3 className="text-sm font-semibold text-white">Consumption by KaaS Service</h3>
        <div className="grid grid-cols-2 sm:grid-cols-5 gap-3">
          {spendByService.map((item) => (
            <div
              key={item.id}
              className="bg-slate-950 border border-slate-800 rounded-xl p-3"
            >
              <div className="text-xs text-slate-400">{item.shortName}</div>
              <div className="text-lg font-bold text-white mt-0.5">{item.spent} cr</div>
              <div className="text-[11px] text-slate-500">{item.cost} cr / run</div>
            </div>
          ))}
        </div>
      </div>

      {/* Transactions Table */}
      <div className="bg-slate-900/80 border border-slate-800 rounded-2xl overflow-hidden">
        <div className="px-5 py-4 border-b border-slate-800 flex items-center gap-2">
          <Receipt className="w-4 h-4 text-indigo-400" />
          <h3 className="text-sm font-semibold text-white">Immutable Credit Audit Ledger</h3>
        </div>
        <div className="divide-y divide-slate-800/80">
          {transactions.map((txn) => (
            <div
              key={txn.id}
              className="px-5 py-3.5 flex flex-wrap items-center justify-between gap-3 text-sm"
            >
              <div className="flex items-center gap-3">
                <div
                  className={`w-8 h-8 rounded-lg flex items-center justify-center ${
                    txn.type === 'sanction'
                      ? 'bg-emerald-500/15 text-emerald-400'
                      : 'bg-rose-500/15 text-rose-400'
                  }`}
                >
                  {txn.type === 'sanction' ? (
                    <ArrowUpRight className="w-4 h-4" />
                  ) : (
                    <ArrowDownRight className="w-4 h-4" />
                  )}
                </div>
                <div>
                  <div className="font-medium text-slate-200">{txn.description}</div>
                  <div className="text-xs text-slate-500">
                    {txn.id} • {new Date(txn.timestamp).toLocaleString()}
                  </div>
                </div>
              </div>

              <div className="text-right">
                <div
                  className={`font-bold ${
                    txn.type === 'sanction' ? 'text-emerald-400' : 'text-rose-400'
                  }`}
                >
                  {txn.type === 'sanction' ? `+${txn.amount}` : `-${Math.abs(txn.amount)}`} cr
                </div>
                <div className="text-xs text-slate-500">Balance: {txn.balanceAfter} cr</div>
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
};
