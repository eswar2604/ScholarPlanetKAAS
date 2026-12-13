import { SERVICE_CONFIGS } from '../data/seedData';
import type {
  GeneratedArtifact,
  KeynoteSlide,
  KnowledgeSource,
  McqQuestion,
  PodcastTurn,
  ServiceType,
  VideoScene,
} from '../types/kaas';

function extractSentences(sources: KnowledgeSource[]): string[] {
  const combined = sources.map((s) => s.content).join('\n');
  return combined
    .split(/(?<=[.!?])\s+|\n+/)
    .map((s) => s.trim())
    .filter((s) => s.length > 28);
}

function extractTopTerms(sources: KnowledgeSource[]): string[] {
  const stopWords = new Set([
    'about', 'above', 'after', 'again', 'against', 'among', 'because', 'before',
    'being', 'between', 'could', 'every', 'first', 'found', 'other', 'shall',
    'should', 'since', 'their', 'there', 'these', 'those', 'through', 'under',
    'using', 'where', 'which', 'while', 'would', 'platform', 'system', 'systems',
    'based', 'require', 'requires',
  ]);
  const counts = new Map<string, number>();
  for (const src of sources) {
    const words = src.content.toLowerCase().match(/\b[a-z]{5,}\b/g) ?? [];
    for (const w of words) {
      if (!stopWords.has(w)) {
        counts.set(w, (counts.get(w) ?? 0) + 1);
      }
    }
  }
  return [...counts.entries()]
    .sort((a, b) => b[1] - a[1])
    .slice(0, 6)
    .map(([word]) => word.charAt(0).toUpperCase() + word.slice(1));
}

const SLIDE_ACCENTS = [
  'from-indigo-600 to-violet-600',
  'from-cyan-600 to-blue-600',
  'from-emerald-600 to-teal-600',
  'from-amber-600 to-orange-600',
  'from-rose-600 to-pink-600',
];

export function generateArtifactFromSources(
  type: ServiceType,
  sources: KnowledgeSource[]
): GeneratedArtifact {
  const sentences = extractSentences(sources);
  const topTerms = extractTopTerms(sources);
  const primaryTitle = sources[0]?.title.replace(/\.[^.]+$/, '') || 'Selected Knowledge Base';
  const sourceIds = sources.map((s) => s.id);
  const sourceTitles = sources.map((s) => s.title);
  const cost = SERVICE_CONFIGS[type].cost;
  const id = `ART-${Date.now().toString(36).toUpperCase()}`;
  const createdAt = new Date().toISOString();

  const s = (idx: number, fallback: string) => sentences[idx % Math.max(1, sentences.length)] ?? fallback;

  if (type === 'notes') {
    return {
      id,
      type,
      title: `Study Notes: ${primaryTitle}`,
      sourceIds,
      sourceTitles,
      creditsSpent: cost,
      createdAt,
      notesData: {
        summary: `${s(0, 'Synthesized overview from uploaded sources.')} ${s(1, '')}`.trim(),
        keyTakeaways: [
          `${s(0, 'Core concepts extracted from source material.')} [${sourceTitles[0]}]`,
          `${s(2, 'Operational workflow and architecture details.')} [${sourceTitles[0]}]`,
          `${s(3, 'Governance, accuracy, and verification mechanisms.')} [${sourceTitles[sourceTitles.length - 1]}]`,
          `${s(4, 'Resource metering and policy alignment.')} [${sourceTitles[sourceTitles.length - 1]}]`,
        ],
        glossary: (topTerms.length ? topTerms : ['Knowledge', 'Citation', 'Sanction']).slice(0, 4).map((term, i) => ({
          term,
          definition: s(i + 1, `Key concept referenced across ${primaryTitle}.`),
        })),
        citations: sourceTitles.map((t, i) => `Source ${i + 1}: ${t} (${sources[i]?.wordCount ?? 0} words)`),
      },
    };
  }

  if (type === 'keynotes' || type === 'video') {
    const slides: KeynoteSlide[] = [
      {
        slideNumber: 1,
        title: primaryTitle,
        subtitle: `Executive Keynote • Grounded in ${sources.length} Source(s)`,
        bullets: [
          `Core focus: ${topTerms.slice(0, 3).join(', ') || 'Knowledge Synthesis'}`,
          s(0, 'Transforming static documents into interactive intelligence.'),
        ],
        speakerNotes: `Welcome to this presentation on ${primaryTitle}. Today we will walk through the core architecture and operational insights directly grounded in our source library.`,
        accentColor: SLIDE_ACCENTS[0],
      },
      {
        slideNumber: 2,
        title: 'Core Mechanism & Grounding',
        subtitle: 'How source-anchored synthesis prevents drift',
        bullets: [
          s(1, 'Documents are indexed with strict citation metadata.'),
          s(2, 'Outputs trace directly back to verified passages.'),
        ],
        speakerNotes: s(1, 'Let us examine how source grounding anchors every generated artifact to verified passages.'),
        accentColor: SLIDE_ACCENTS[1],
      },
      {
        slideNumber: 3,
        title: 'Operational Workflow & Compute',
        subtitle: 'Balancing text, audio, and video pipelines',
        bullets: [
          s(3, 'Text synthesis vs. multi-modal rendering workloads.'),
          s(4, 'Credit-based metering ensures fair resource allocation.'),
        ],
        speakerNotes: s(3, 'Different outputs carry distinct compute profiles—from lightweight notes to narrated video rendering.'),
        accentColor: SLIDE_ACCENTS[2],
      },
      {
        slideNumber: 4,
        title: 'Governance & Key Takeaways',
        subtitle: 'Actionable next steps',
        bullets: [
          s(5, 'Audit every generation through an immutable credit ledger.'),
          `Key themes: ${topTerms.slice(0, 4).join(' • ') || 'Accuracy • Governance • Scale'}`,
        ],
        speakerNotes: 'To wrap up, pairing grounded AI synthesis with transparent credit sanctioning keeps teams productive and budgets predictable.',
        accentColor: SLIDE_ACCENTS[3],
      },
    ];

    if (type === 'keynotes') {
      return {
        id,
        type,
        title: `Keynote Deck: ${primaryTitle}`,
        sourceIds,
        sourceTitles,
        creditsSpent: cost,
        createdAt,
        keynotesData: slides,
      };
    }

    const scenes: VideoScene[] = slides.map((slide) => ({
      slideNumber: slide.slideNumber,
      title: slide.title,
      bullets: slide.bullets,
      narration: slide.speakerNotes,
      durationSec: 6,
      accentColor: slide.accentColor,
    }));

    return {
      id,
      type: 'video',
      title: `PPT-to-Video: ${primaryTitle}`,
      sourceIds,
      sourceTitles,
      creditsSpent: cost,
      createdAt,
      videoData: {
        totalDurationSec: scenes.reduce((acc, sc) => acc + sc.durationSec, 0),
        resolution: '1080p HD (Simulated Canvas Stream)',
        scenes,
      },
    };
  }

  if (type === 'mcqs') {
    const termA = topTerms[0] ?? 'Grounding';
    const termB = topTerms[1] ?? 'Credits';
    const questions: McqQuestion[] = [
      {
        id: 'q1',
        difficulty: 'Easy',
        question: `According to "${primaryTitle}", what is the primary advantage of source-grounded synthesis?`,
        options: [
          'It relies purely on unverified parametric memory',
          'It anchors outputs to indexed sources with traceable citations',
          'It removes the need for any document ingestion',
          'It only works for short single-word queries',
        ],
        correctIndex: 1,
        explanation: s(0, 'Source-grounded KaaS indexes verified documents and attaches traceable citations.'),
      },
      {
        id: 'q2',
        difficulty: 'Medium',
        question: `Which output pipeline typically carries the highest compute & credit cost?`,
        options: [
          'Structured text notes',
          'Interactive MCQs',
          'PPT-to-Video conversion with slide rendering and narration',
          'Plain keyword search',
        ],
        correctIndex: 2,
        explanation: s(2, 'PPT-to-Video requires layout synthesis, frame timing, and voiceover rendering.'),
      },
      {
        id: 'q3',
        difficulty: 'Medium',
        question: `How does "${termA}" & "${termB}" governance protect multi-tenant KaaS deployments?`,
        options: [
          'By disabling all user access permanently',
          'By requiring workload justification, tier caps, and sanctioner review',
          'By charging zero credits for video rendering',
          'By skipping audit logs',
        ],
        correctIndex: 1,
        explanation: s(3, 'Teams submit workload plans evaluated against tier caps and recorded in an audit ledger.'),
      },
      {
        id: 'q4',
        difficulty: 'Hard',
        question: 'When a credit application exceeds a tier cap or lacks justification, what action can a Sanctioner take?',
        options: [
          'Issue a partial sanction with validity windows or reject with remarks',
          'Delete the user’s uploaded PDFs automatically',
          'Convert all podcasts into MCQs',
          'Bypass the ledger completely',
        ],
        correctIndex: 0,
        explanation: 'Sanctioners can approve in full, issue a partial sanction with a validity window, or reject with remarks.',
      },
    ];

    return {
      id,
      type: 'mcqs',
      title: `MCQ Quiz: ${primaryTitle}`,
      sourceIds,
      sourceTitles,
      creditsSpent: cost,
      createdAt,
      mcqsData: questions,
    };
  }

  // Podcast
  const turns: PodcastTurn[] = [
    {
      speaker: 'Alex',
      role: 'Host',
      timestampSec: 0,
      text: `Welcome back to SPKAAS Deep Dive! Today we're unpacking "${primaryTitle}" across ${sources.length} source document${sources.length > 1 ? 's' : ''}.`,
    },
    {
      speaker: 'Maya',
      role: 'AI Analyst',
      timestampSec: 8,
      text: `Thanks Alex. The big takeaway right from the source is this: ${s(0, 'Source-grounded AI changes how teams turn static files into living knowledge.')}`,
    },
    {
      speaker: 'Alex',
      role: 'Host',
      timestampSec: 18,
      text: `And it's not just Q&A anymore—users want Notes, Keynotes, MCQs, full PPT-to-Video decks, and podcasts like this one. How do you keep compute costs under control?`,
    },
    {
      speaker: 'Maya',
      role: 'AI Analyst',
      timestampSec: 28,
      text: `That's where the Credits Sanctioner comes in. ${s(3, 'Every workload is estimated upfront, reviewed against tier policies, and metered in real time.')}`,
    },
    {
      speaker: 'Alex',
      role: 'Host',
      timestampSec: 38,
      text: `Makes total sense—transparent unit economics paired with NotebookLM-style outputs. Let's wrap with the key terms to remember: ${topTerms.slice(0, 4).join(', ') || 'Grounding, Citations, Sanctioning'}.`,
    },
  ];

  return {
    id,
    type: 'podcast',
    title: `Podcast Overview: ${primaryTitle}`,
    sourceIds,
    sourceTitles,
    creditsSpent: cost,
    createdAt,
    podcastData: {
      totalDurationSec: 46,
      turns,
    },
  };
}
