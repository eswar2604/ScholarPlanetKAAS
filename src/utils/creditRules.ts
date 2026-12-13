import { SERVICE_CONFIGS } from '../data/seedData';
import type { ApplicationTier, WorkloadPlan } from '../types/kaas';

export const TIER_CAPS: Record<ApplicationTier, number> = {
  Individual: 250,
  Academic: 1000,
  Startup: 2500,
  Enterprise: 10000,
};

export function calculateWorkloadCredits(plan: WorkloadPlan): number {
  return (
    plan.notes * SERVICE_CONFIGS.notes.cost +
    plan.keynotes * SERVICE_CONFIGS.keynotes.cost +
    plan.mcqs * SERVICE_CONFIGS.mcqs.cost +
    plan.video * SERVICE_CONFIGS.video.cost +
    plan.podcast * SERVICE_CONFIGS.podcast.cost
  );
}

export function evaluatePolicyRisk(tier: ApplicationTier, requestedCredits: number): {
  level: 'Low' | 'Moderate' | 'High';
  message: string;
  cap: number;
  utilizationPct: number;
} {
  const cap = TIER_CAPS[tier];
  const utilizationPct = Math.round((requestedCredits / cap) * 100);

  if (requestedCredits > cap) {
    return {
      level: 'High',
      message: `Exceeds ${tier} tier cap (${cap} credits). Requires partial sanction or tier upgrade.`,
      cap,
      utilizationPct,
    };
  }
  if (utilizationPct >= 80) {
    return {
      level: 'Moderate',
      message: `High utilization (${utilizationPct}% of ${tier} cap). Verify workload justification.`,
      cap,
      utilizationPct,
    };
  }
  return {
    level: 'Low',
    message: `Within ${tier} policy bounds (${utilizationPct}% of ${cap} cap). Eligible for full sanction.`,
    cap,
    utilizationPct,
  };
}
