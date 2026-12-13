import type {
  CreditApplication,
  CreditTransaction,
  KnowledgeSource,
  ServiceConfig,
  ServiceType,
} from '../types/kaas';

export const SERVICE_CONFIGS: Record<ServiceType, ServiceConfig> = {
  notes: {
    id: 'notes',
    name: 'Structured Notes',
    shortName: 'Notes',
    cost: 10,
    description: 'Source-grounded study notes, key takeaways, glossary, and inline citations.',
    computeProfile: 'LLM Synthesis (Standard Context)',
    etaSeconds: 1.2,
  },
  keynotes: {
    id: 'keynotes',
    name: 'Keynote / PPT Deck',
    shortName: 'Keynotes',
    cost: 25,
    description: 'Multi-slide presentation deck with structured bullets and speaker notes.',
    computeProfile: 'LLM + Slide Layout Engine',
    etaSeconds: 1.8,
  },
  mcqs: {
    id: 'mcqs',
    name: 'Interactive MCQs',
    shortName: 'MCQs',
    cost: 15,
    description: 'Graded multiple-choice quiz with difficulty tiers and grounded explanations.',
    computeProfile: 'Reasoning + Verification Pass',
    etaSeconds: 1.5,
  },
  video: {
    id: 'video',
    name: 'PPT-to-Video Studio',
    shortName: 'Videos',
    cost: 60,
    description: 'Converts keynote slides into an animated, narrated video presentation.',
    computeProfile: 'Slide Renderer + Voiceover Pipeline',
    etaSeconds: 2.6,
  },
  podcast: {
    id: 'podcast',
    name: 'AI Podcast Overview',
    shortName: 'Podcast',
    cost: 45,
    description: 'Two-host conversational audio deep dive grounded in your selected sources.',
    computeProfile: 'Dialogue Script + Multi-Voice TTS',
    etaSeconds: 2.2,
  },
};

export const SERVICE_LIST: ServiceConfig[] = [
  SERVICE_CONFIGS.notes,
  SERVICE_CONFIGS.keynotes,
  SERVICE_CONFIGS.mcqs,
  SERVICE_CONFIGS.video,
  SERVICE_CONFIGS.podcast,
];

export const INITIAL_SOURCES: KnowledgeSource[] = [
  {
    id: 'src-rag-01',
    title: 'Grounded RAG & Knowledge-as-a-Service Architecture.pdf',
    type: 'pdf',
    wordCount: 245,
    addedAt: '2026-12-10T09:30:00Z',
    content: `Knowledge as a Service (KaaS) transforms static organizational documents into interactive, source-grounded intelligence. Unlike generic chatbots that rely on parametric memory and risk hallucination, a KaaS platform indexes verified sources—PDFs, lecture transcripts, research papers, and internal wikis—into chunked vector and keyword stores with strict citation metadata.

When a user requests an output such as structured Notes, Keynote slide decks, MCQs, PPT-to-Video conversions, or a two-host Podcast, the orchestration layer retrieves relevant passages, synthesizes them through constrained prompts, and attaches traceable source anchors.

A critical operational challenge in KaaS is compute heterogeneity. Generating text notes consumes minimal tokens, whereas converting a Keynote PPT into a narrated video requires slide layout synthesis, frame timing, and text-to-speech rendering. Similarly, podcast generation requires multi-turn dialogue scripting and dual-voice audio synthesis.

To govern this fairly, KaaS platforms implement a Credits Sanctioner workflow: teams or learners submit credit applications detailing their expected workload across Notes, Keynotes, MCQs, Videos, and Podcasts. Designated sanctioners evaluate the justification, tier policy, and budget caps before sanctioning full or partial credits with an auditable ledger.`,
  },
  {
    id: 'src-finops-02',
    title: 'AI Compute Metering & Credit Sanctioning Policy.md',
    type: 'text',
    wordCount: 198,
    addedAt: '2026-12-11T14:15:00Z',
    content: `Enterprise AI platforms require transparent unit economics to prevent runaway GPU and API costs. Under the SPKAAS Credit Policy, every knowledge artifact is priced in standardized compute credits: Structured Notes cost 10 credits, Interactive MCQs cost 15 credits, Keynote PPT decks cost 25 credits, AI Podcasts cost 45 credits, and PPT-to-Video conversions cost 60 credits.

Credit applications are categorized into four tiers: Individual (cap 250 credits), Academic (cap 1,000 credits), Startup (cap 2,500 credits), and Enterprise (cap 10,000 credits). Applications exceeding 80% of a tier cap require detailed workload breakdowns and department sign-off.

Sanctioners may approve the full requested amount, issue a partial sanction with validity windows (e.g., 30 or 90 days), or reject requests lacking clear source-material alignment. Every credit disbursement and artifact generation is recorded in an immutable transaction ledger for FinOps auditing.`,
  },
];

export const INITIAL_APPLICATIONS: CreditApplication[] = [
  {
    id: 'APP-2026-104',
    applicantName: 'Dr. Ananya Sharma',
    organization: 'National Institute of AI',
    department: 'Computer Science & EdTech',
    email: 'ananya.sharma@niai.edu',
    tier: 'Academic',
    plannedWorkload: {
      notes: 8,
      keynotes: 4,
      mcqs: 6,
      video: 3,
      podcast: 2,
    },
    requestedCredits: 540,
    sanctionedCredits: null,
    justification:
      'Preparing interactive semester modules for 120 graduate students: converting 3 core lecture PPTs into narrated videos, generating weekly MCQs, and 2 podcast summaries.',
    status: 'pending',
    reviewerRemarks: '',
    validityDays: 90,
    createdAt: '2026-12-12T08:45:00Z',
    reviewedAt: null,
  },
  {
    id: 'APP-2026-103',
    applicantName: 'Rohan Mehta',
    organization: 'FinSight Labs',
    department: 'Product Enablement',
    email: 'rohan@finsight.io',
    tier: 'Startup',
    plannedWorkload: {
      notes: 10,
      keynotes: 5,
      mcqs: 4,
      video: 2,
      podcast: 2,
    },
    requestedCredits: 495,
    sanctionedCredits: 350,
    justification:
      'Onboarding knowledge base for compliance analysts using internal policy PDFs, PPT-to-video walkthroughs, and audio briefings.',
    status: 'partial',
    reviewerRemarks: 'Approved 350 credits for Phase 1 pilot; remaining 145 eligible after 30-day review.',
    validityDays: 30,
    createdAt: '2026-12-11T11:20:00Z',
    reviewedAt: '2026-12-11T16:05:00Z',
  },
  {
    id: 'APP-2026-101',
    applicantName: 'Elena Vance',
    organization: 'SPKAAS Workspace',
    department: 'Core R&D',
    email: 'elena@spkaas.ai',
    tier: 'Individual',
    plannedWorkload: {
      notes: 3,
      keynotes: 1,
      mcqs: 2,
      video: 0,
      podcast: 1,
    },
    requestedCredits: 130,
    sanctionedCredits: 130,
    justification: 'Initial sandbox allocation for testing KaaS studio outputs.',
    status: 'approved',
    reviewerRemarks: 'Auto-approved starter allocation.',
    validityDays: 60,
    createdAt: '2026-12-10T09:00:00Z',
    reviewedAt: '2026-12-10T09:10:00Z',
  },
];

export const INITIAL_BALANCE = 130;

export const INITIAL_TRANSACTIONS: CreditTransaction[] = [
  {
    id: 'TXN-9001',
    type: 'sanction',
    amount: 130,
    balanceAfter: 130,
    description: 'Sanctioned starter credits (APP-2026-101)',
    timestamp: '2026-12-10T09:10:00Z',
  },
];
