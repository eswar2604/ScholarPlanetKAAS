export type ServiceType = 'notes' | 'keynotes' | 'mcqs' | 'video' | 'podcast';

export type LlmProvider = 'ollama' | 'openai-compatible' | 'heuristic';

export interface LlmConfig {
  provider: LlmProvider;
  endpoint: string;
  model: string;
  apiKey?: string;
}

export interface ServiceConfig {
  id: ServiceType;
  name: string;
  shortName: string;
  cost: number;
  description: string;
  computeProfile: string;
  etaSeconds: number;
}

export type ApplicationTier = 'Academic' | 'Startup' | 'Enterprise' | 'Individual';
export type ApplicationStatus = 'pending' | 'approved' | 'partial' | 'rejected';

export interface WorkloadPlan {
  notes: number;
  keynotes: number;
  mcqs: number;
  video: number;
  podcast: number;
}

export interface CreditApplication {
  id: string;
  applicantName: string;
  organization: string;
  department: string;
  email: string;
  tier: ApplicationTier;
  plannedWorkload: WorkloadPlan;
  requestedCredits: number;
  sanctionedCredits: number | null;
  justification: string;
  status: ApplicationStatus;
  reviewerRemarks: string;
  validityDays: number;
  createdAt: string;
  reviewedAt: string | null;
}

export interface CreditTransaction {
  id: string;
  type: 'sanction' | 'usage';
  amount: number;
  balanceAfter: number;
  description: string;
  serviceType?: ServiceType;
  sourceTitle?: string;
  timestamp: string;
}

export interface KnowledgeSource {
  id: string;
  title: string;
  type: 'pdf' | 'url' | 'text' | 'transcript';
  content: string;
  wordCount: number;
  addedAt: string;
}

export interface NoteArtifactData {
  summary: string;
  keyTakeaways: string[];
  glossary: { term: string; definition: string }[];
  citations: string[];
}

export interface KeynoteSlide {
  slideNumber: number;
  title: string;
  subtitle: string;
  bullets: string[];
  speakerNotes: string;
  accentColor: string;
}

export interface McqQuestion {
  id: string;
  question: string;
  options: string[];
  correctIndex: number;
  explanation: string;
  difficulty: 'Easy' | 'Medium' | 'Hard';
}

export interface VideoScene {
  slideNumber: number;
  title: string;
  bullets: string[];
  narration: string;
  durationSec: number;
  accentColor: string;
}

export interface PodcastTurn {
  speaker: 'Alex' | 'Maya';
  role: 'Host' | 'AI Analyst';
  text: string;
  timestampSec: number;
}

export interface GeneratedArtifact {
  id: string;
  type: ServiceType;
  title: string;
  sourceIds: string[];
  sourceTitles: string[];
  creditsSpent: number;
  createdAt: string;
  generatedBy?: string;
  notesData?: NoteArtifactData;
  keynotesData?: KeynoteSlide[];
  mcqsData?: McqQuestion[];
  videoData?: {
    totalDurationSec: number;
    resolution: string;
    scenes: VideoScene[];
  };
  podcastData?: {
    totalDurationSec: number;
    turns: PodcastTurn[];
  };
}
