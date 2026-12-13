import { SERVICE_CONFIGS } from '../data/seedData';
import type {
  GeneratedArtifact,
  KeynoteSlide,
  KnowledgeSource,
  LlmConfig,
  McqQuestion,
  PodcastTurn,
  ServiceType,
  VideoScene,
} from '../types/kaas';
import { generateArtifactFromSources } from './generator';

const SLIDE_ACCENTS = [
  'from-indigo-600 to-violet-600',
  'from-cyan-600 to-blue-600',
  'from-emerald-600 to-teal-600',
  'from-amber-600 to-orange-600',
  'from-rose-600 to-pink-600',
];

export async function testLlmConnection(config: LlmConfig): Promise<{
  ok: boolean;
  models: string[];
  message: string;
}> {
  if (config.provider === 'heuristic') {
    return {
      ok: true,
      models: [],
      message: 'Using built-in offline heuristic engine (no external LLM required).',
    };
  }

  const base = config.endpoint.replace(/\/+$/, '');

  try {
    if (config.provider === 'ollama') {
      const res = await fetch(`${base}/api/tags`);
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const data = (await res.json()) as { models?: { name: string }[] };
      const models = (data.models ?? []).map((m) => m.name);
      return {
        ok: true,
        models,
        message:
          models.length > 0
            ? `Connected to Ollama! Found ${models.length} local model(s).`
            : 'Connected to Ollama, but no models installed yet (run: ollama pull llama3.2).',
      };
    }

    // OpenAI-compatible endpoint
    const headers: Record<string, string> = {};
    if (config.apiKey?.trim()) {
      headers['Authorization'] = `Bearer ${config.apiKey.trim()}`;
    }
    const res = await fetch(`${base}/models`, { headers });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const data = (await res.json()) as { data?: { id: string }[] };
    const models = (data.data ?? []).map((m) => m.id).slice(0, 20);
    return {
      ok: true,
      models,
      message: `Connected to OpenAI-compatible endpoint (${models.length} models listed).`,
    };
  } catch (err) {
    const msg = err instanceof Error ? err.message : 'Connection failed';
    return {
      ok: false,
      models: [],
      message: `Could not reach ${base} (${msg}). Ensure Ollama/LM Studio is running with CORS enabled.`,
    };
  }
}

function buildPromptForService(type: ServiceType, sources: KnowledgeSource[]): string {
  const combinedText = sources
    .map((s, idx) => `--- SOURCE ${idx + 1}: ${s.title} ---\n${s.content.slice(0, 5000)}`)
    .join('\n\n');

  const schemaInstructions: Record<ServiceType, string> = {
    notes: `Return ONLY valid JSON with this exact shape:
{
  "summary": "Clear 2-3 sentence executive summary grounded strictly in the sources.",
  "keyTakeaways": ["Takeaway 1 with [Source Title]", "Takeaway 2", "Takeaway 3", "Takeaway 4"],
  "glossary": [{"term": "Term 1", "definition": "Concise definition from source"}, {"term": "Term 2", "definition": "..."}]
}`,
    keynotes: `Return ONLY valid JSON with this exact shape:
{
  "slides": [
    {
      "slideNumber": 1,
      "title": "Slide Title",
      "subtitle": "Short subtitle",
      "bullets": ["Concise point 1", "Concise point 2", "Concise point 3"],
      "speakerNotes": "2-3 sentences for the presenter."
    }
  ]
}
Generate 5 well-structured slides.`,
    mcqs: `Return ONLY valid JSON with this exact shape:
{
  "questions": [
    {
      "id": "q1",
      "difficulty": "Easy",
      "question": "Clear question grounded in the source?",
      "options": ["Option A", "Option B", "Option C", "Option D"],
      "correctIndex": 0,
      "explanation": "Why this answer is correct based on the source."
    }
  ]
}
Generate 4 high-quality questions with difficulty Easy, Medium, or Hard.`,
    video: `Return ONLY valid JSON for a narrated PPT-to-Video presentation with this exact shape:
{
  "scenes": [
    {
      "slideNumber": 1,
      "title": "Scene Title",
      "bullets": ["Visual bullet 1", "Visual bullet 2"],
      "narration": "Clear spoken voiceover script (2 sentences) for this slide.",
      "durationSec": 7
    }
  ]
}
Generate 5 scenes.`,
    podcast: `Return ONLY valid JSON for a two-host podcast (Alex = Host, Maya = AI Analyst) with this exact shape:
{
  "turns": [
    {
      "speaker": "Alex",
      "role": "Host",
      "text": "Engaging conversational line grounded in the source.",
      "timestampSec": 0
    },
    {
      "speaker": "Maya",
      "role": "AI Analyst",
      "text": "Insightful response explaining the source.",
      "timestampSec": 10
    }
  ]
}
Generate 6 alternating turns.`,
  };

  return `You are SPKAAS, an expert Knowledge-as-a-Service AI like Google NotebookLM.
Strictly use ONLY the provided source documents below. Do not invent facts or include raw PDF metadata.

${schemaInstructions[type]}

SOURCES:
${combinedText}`;
}

function extractJsonObject(raw: string): unknown {
  const cleaned = raw
    .trim()
    .replace(/^```json\s*/i, '')
    .replace(/^```\s*/i, '')
    .replace(/```$/i, '')
    .trim();
  return JSON.parse(cleaned);
}

async function callOpenSourceModel(prompt: string, config: LlmConfig): Promise<string> {
  const base = config.endpoint.replace(/\/+$/, '');

  if (config.provider === 'ollama') {
    const res = await fetch(`${base}/api/chat`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        model: config.model,
        stream: false,
        format: 'json',
        messages: [
          {
            role: 'system',
            content: 'You output strictly valid JSON with no markdown or extra commentary.',
          },
          { role: 'user', content: prompt },
        ],
      }),
    });
    if (!res.ok) throw new Error(`Ollama HTTP ${res.status}`);
    const data = (await res.json()) as { message?: { content?: string } };
    if (!data.message?.content) throw new Error('Empty response from Ollama');
    return data.message.content;
  }

  // OpenAI-compatible
  const headers: Record<string, string> = { 'Content-Type': 'application/json' };
  if (config.apiKey?.trim()) {
    headers['Authorization'] = `Bearer ${config.apiKey.trim()}`;
  }

  const res = await fetch(`${base}/chat/completions`, {
    method: 'POST',
    headers,
    body: JSON.stringify({
      model: config.model,
      temperature: 0.3,
      messages: [
        {
          role: 'system',
          content: 'You output strictly valid JSON with no markdown or extra commentary.',
        },
        { role: 'user', content: prompt },
      ],
    }),
  });
  if (!res.ok) throw new Error(`LLM HTTP ${res.status}`);
  const data = (await res.json()) as {
    choices?: { message?: { content?: string } }[];
  };
  const content = data.choices?.[0]?.message?.content;
  if (!content) throw new Error('Empty response from LLM');
  return content;
}

export async function generateRefinedArtifact(
  type: ServiceType,
  sources: KnowledgeSource[],
  config: LlmConfig
): Promise<{ artifact: GeneratedArtifact; warning?: string }> {
  if (config.provider === 'heuristic') {
    const art = generateArtifactFromSources(type, sources);
    art.generatedBy = 'Built-in Local Heuristic';
    return { artifact: art };
  }

  try {
    const prompt = buildPromptForService(type, sources);
    const raw = await callOpenSourceModel(prompt, config);
    // eslint-disable-next-line @typescript-eslint/no-explicit-any
    const parsed = extractJsonObject(raw) as any;

    const primaryTitle = sources[0]?.title.replace(/\.[^.]+$/, '') || 'Selected Knowledge Base';
    const baseArtifact: GeneratedArtifact = {
      id: `ART-${Date.now().toString(36).toUpperCase()}`,
      type,
      title: `${SERVICE_CONFIGS[type].shortName}: ${primaryTitle}`,
      sourceIds: sources.map((s) => s.id),
      sourceTitles: sources.map((s) => s.title),
      creditsSpent: SERVICE_CONFIGS[type].cost,
      createdAt: new Date().toISOString(),
      generatedBy: `${config.provider === 'ollama' ? 'Ollama' : 'OSS LLM'} (${config.model})`,
    };

    if (type === 'notes' && parsed?.summary) {
      baseArtifact.notesData = {
        summary: String(parsed.summary),
        keyTakeaways: Array.isArray(parsed.keyTakeaways)
          ? parsed.keyTakeaways.map(String)
          : [],
        glossary: Array.isArray(parsed.glossary) ? parsed.glossary : [],
        citations: sources.map((s, i) => `Source ${i + 1}: ${s.title} (${s.wordCount} words)`),
      };
      return { artifact: baseArtifact };
    }

    if (type === 'keynotes' && Array.isArray(parsed?.slides)) {
      baseArtifact.keynotesData = parsed.slides.map(
        (sl: Partial<KeynoteSlide>, idx: number): KeynoteSlide => ({
          slideNumber: sl.slideNumber ?? idx + 1,
          title: sl.title ?? `Slide ${idx + 1}`,
          subtitle: sl.subtitle ?? primaryTitle,
          bullets: Array.isArray(sl.bullets) ? sl.bullets.map(String) : [],
          speakerNotes: sl.speakerNotes ?? '',
          accentColor: SLIDE_ACCENTS[idx % SLIDE_ACCENTS.length],
        })
      );
      return { artifact: baseArtifact };
    }

    if (type === 'mcqs' && Array.isArray(parsed?.questions)) {
      baseArtifact.mcqsData = parsed.questions.map(
        (q: Partial<McqQuestion>, idx: number): McqQuestion => ({
          id: q.id ?? `q${idx + 1}`,
          difficulty:
            q.difficulty === 'Easy' || q.difficulty === 'Hard' ? q.difficulty : 'Medium',
          question: q.question ?? 'Question',
          options: Array.isArray(q.options) ? q.options.map(String) : ['A', 'B', 'C', 'D'],
          correctIndex: typeof q.correctIndex === 'number' ? q.correctIndex : 0,
          explanation: q.explanation ?? '',
        })
      );
      return { artifact: baseArtifact };
    }

    if (type === 'video' && Array.isArray(parsed?.scenes)) {
      const scenes: VideoScene[] = parsed.scenes.map(
        (sc: Partial<VideoScene>, idx: number): VideoScene => ({
          slideNumber: sc.slideNumber ?? idx + 1,
          title: sc.title ?? `Scene ${idx + 1}`,
          bullets: Array.isArray(sc.bullets) ? sc.bullets.map(String) : [],
          narration: sc.narration ?? '',
          durationSec: typeof sc.durationSec === 'number' ? sc.durationSec : 7,
          accentColor: SLIDE_ACCENTS[idx % SLIDE_ACCENTS.length],
        })
      );
      baseArtifact.videoData = {
        totalDurationSec: scenes.reduce((sum, s) => sum + s.durationSec, 0),
        resolution: '1080p HD (OSS LLM Refined)',
        scenes,
      };
      return { artifact: baseArtifact };
    }

    if (type === 'podcast' && Array.isArray(parsed?.turns)) {
      const turns: PodcastTurn[] = parsed.turns.map(
        (t: Partial<PodcastTurn>, idx: number): PodcastTurn => ({
          speaker: t.speaker === 'Maya' ? 'Maya' : 'Alex',
          role: t.speaker === 'Maya' ? 'AI Analyst' : 'Host',
          text: t.text ?? '',
          timestampSec: typeof t.timestampSec === 'number' ? t.timestampSec : idx * 10,
        })
      );
      baseArtifact.podcastData = {
        totalDurationSec: turns.length * 10,
        turns,
      };
      return { artifact: baseArtifact };
    }

    throw new Error('Unexpected JSON shape from LLM');
  } catch (err) {
    const fallback = generateArtifactFromSources(type, sources);
    fallback.generatedBy = 'Built-in Fallback (LLM unreachable)';
    const msg = err instanceof Error ? err.message : 'LLM error';
    return {
      artifact: fallback,
      warning: `Open-source LLM (${config.model}) could not be reached (${msg}). Used built-in local generator instead.`,
    };
  }
}
