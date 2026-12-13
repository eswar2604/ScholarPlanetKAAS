import React, { useEffect, useRef, useState } from 'react';
import {
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  Copy,
  Download,
  Film,
  HelpCircle,
  Mic,
  Pause,
  Play,
  Presentation,
  RotateCcw,
  Volume2,
  VolumeX,
  XCircle,
} from 'lucide-react';
import type { GeneratedArtifact } from '../types/kaas';

interface ArtifactViewerProps {
  artifact: GeneratedArtifact;
}

export const ArtifactViewer: React.FC<ArtifactViewerProps> = ({ artifact }) => {
  // Keynote state
  const [slideIdx, setSlideIdx] = useState(0);

  // MCQ state
  const [selectedAnswers, setSelectedAnswers] = useState<Record<string, number>>({});
  const [submittedQuiz, setSubmittedQuiz] = useState(false);

  // Video player state
  const [videoPlaying, setVideoPlaying] = useState(false);
  const [videoElapsed, setVideoElapsed] = useState(0);
  const [voiceEnabled, setVoiceEnabled] = useState(true);
  const lastSpokenSceneRef = useRef<number>(-1);

  // Podcast player state
  const [podcastPlaying, setPodcastPlaying] = useState(false);
  const [activeTurnIdx, setActiveTurnIdx] = useState(0);

  useEffect(() => {
    setSlideIdx(0);
    setSelectedAnswers({});
    setSubmittedQuiz(false);
    setVideoPlaying(false);
    setVideoElapsed(0);
    setPodcastPlaying(false);
    setActiveTurnIdx(0);
    lastSpokenSceneRef.current = -1;
    if (typeof window !== 'undefined' && 'speechSynthesis' in window) {
      window.speechSynthesis.cancel();
    }
  }, [artifact.id]);

  // Cleanup speech synthesis on unmount
  useEffect(() => {
    return () => {
      if (typeof window !== 'undefined' && 'speechSynthesis' in window) {
        window.speechSynthesis.cancel();
      }
    };
  }, []);

  // Video timer loop
  useEffect(() => {
    if (!videoPlaying || !artifact.videoData) return;
    const total = artifact.videoData.totalDurationSec;
    const timer = setInterval(() => {
      setVideoElapsed((prev) => {
        if (prev + 0.25 >= total) {
          setVideoPlaying(false);
          return total;
        }
        return prev + 0.25;
      });
    }, 250);
    return () => clearInterval(timer);
  }, [videoPlaying, artifact.videoData]);

  // Compute current video scene
  const currentVideoSceneInfo = (() => {
    if (!artifact.videoData) return null;
    let acc = 0;
    for (let i = 0; i < artifact.videoData.scenes.length; i++) {
      const sc = artifact.videoData.scenes[i];
      if (videoElapsed < acc + sc.durationSec || i === artifact.videoData.scenes.length - 1) {
        return { scene: sc, index: i, sceneProgress: (videoElapsed - acc) / sc.durationSec };
      }
      acc += sc.durationSec;
    }
    return null;
  })();

  // Speak video narration when scene changes
  useEffect(() => {
    if (!videoPlaying || !voiceEnabled || !currentVideoSceneInfo) {
      if (!videoPlaying && typeof window !== 'undefined' && 'speechSynthesis' in window) {
        window.speechSynthesis.cancel();
      }
      return;
    }
    if (lastSpokenSceneRef.current !== currentVideoSceneInfo.index) {
      lastSpokenSceneRef.current = currentVideoSceneInfo.index;
      if ('speechSynthesis' in window) {
        window.speechSynthesis.cancel();
        const utter = new SpeechSynthesisUtterance(currentVideoSceneInfo.scene.narration);
        utter.rate = 1.05;
        window.speechSynthesis.speak(utter);
      }
    }
  }, [videoPlaying, voiceEnabled, currentVideoSceneInfo]);

  // Podcast playback loop
  useEffect(() => {
    if (!podcastPlaying || !artifact.podcastData) {
      if (!podcastPlaying && typeof window !== 'undefined' && 'speechSynthesis' in window) {
        window.speechSynthesis.cancel();
      }
      return;
    }
    const turns = artifact.podcastData.turns;
    const currentTurn = turns[activeTurnIdx];
    if (!currentTurn) {
      setPodcastPlaying(false);
      return;
    }

    if ('speechSynthesis' in window) {
      window.speechSynthesis.cancel();
      const utter = new SpeechSynthesisUtterance(currentTurn.text);
      utter.pitch = currentTurn.speaker === 'Maya' ? 1.15 : 0.92;
      utter.rate = 1.05;
      utter.onend = () => {
        if (activeTurnIdx + 1 < turns.length) {
          setActiveTurnIdx((i) => i + 1);
        } else {
          setPodcastPlaying(false);
        }
      };
      window.speechSynthesis.speak(utter);
    } else {
      const t = setTimeout(() => {
        if (activeTurnIdx + 1 < turns.length) {
          setActiveTurnIdx((i) => i + 1);
        } else {
          setPodcastPlaying(false);
        }
      }, 4500);
      return () => clearTimeout(t);
    }
  }, [podcastPlaying, activeTurnIdx, artifact.podcastData]);

  const downloadText = (filename: string, text: string) => {
    const blob = new Blob([text], { type: 'text/markdown;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = filename;
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="bg-slate-900/90 border border-slate-800 rounded-2xl p-5 space-y-5">
      <div className="flex flex-wrap items-start justify-between gap-3 border-b border-slate-800 pb-4">
        <div>
          <div className="flex flex-wrap items-center gap-2 text-xs text-indigo-400 font-medium uppercase tracking-wider">
            <span>{artifact.type}</span>
            <span>•</span>
            <span>{artifact.creditsSpent} credits spent</span>
            {artifact.generatedBy && (
              <>
                <span>•</span>
                <span className="normal-case px-2 py-0.5 rounded-full bg-slate-800 text-slate-300 border border-slate-700">
                  {artifact.generatedBy}
                </span>
              </>
            )}
          </div>
          <h3 className="text-lg font-semibold text-white mt-0.5">{artifact.title}</h3>
          <p className="text-xs text-slate-400 mt-0.5">
            Grounded in: {artifact.sourceTitles.join(', ')}
          </p>
        </div>

        {artifact.notesData && (
          <button
            type="button"
            onClick={() =>
              downloadText(
                `${artifact.id}-notes.md`,
                `# ${artifact.title}\n\n## Summary\n${artifact.notesData!.summary}\n\n## Key Takeaways\n${artifact.notesData!.keyTakeaways.map((k) => `- ${k}`).join('\n')}`
              )
            }
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-800 hover:bg-slate-700 px-3 py-1.5 text-xs text-slate-200 cursor-pointer"
          >
            <Download className="w-3.5 h-3.5" /> Export .md
          </button>
        )}

        {artifact.keynotesData && (
          <button
            type="button"
            onClick={() =>
              downloadText(
                `${artifact.id}-keynote-deck.md`,
                artifact.keynotesData!
                  .map(
                    (sl) =>
                      `## Slide ${sl.slideNumber}: ${sl.title}\n_${sl.subtitle}_\n\n${sl.bullets.map((b) => `- ${b}`).join('\n')}\n\n**Speaker Notes:** ${sl.speakerNotes}\n`
                  )
                  .join('\n---\n\n')
              )
            }
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-800 hover:bg-slate-700 px-3 py-1.5 text-xs text-slate-200 cursor-pointer"
          >
            <Download className="w-3.5 h-3.5" /> Export Deck Outline
          </button>
        )}
      </div>

      {/* 1. NOTES VIEW */}
      {artifact.notesData && (
        <div className="space-y-5">
          <div className="bg-slate-950/70 border border-slate-800 rounded-xl p-4">
            <div className="flex items-center justify-between mb-2">
              <h4 className="text-sm font-semibold text-indigo-300">Executive Summary</h4>
              <button
                type="button"
                onClick={() => navigator.clipboard?.writeText(artifact.notesData!.summary)}
                className="text-xs text-slate-400 hover:text-slate-200 inline-flex items-center gap-1 cursor-pointer"
              >
                <Copy className="w-3 h-3" /> Copy
              </button>
            </div>
            <p className="text-sm text-slate-200 leading-relaxed">{artifact.notesData.summary}</p>
          </div>

          <div>
            <h4 className="text-sm font-semibold text-slate-200 mb-2.5">Key Takeaways & Citations</h4>
            <ul className="space-y-2">
              {artifact.notesData.keyTakeaways.map((item, idx) => (
                <li
                  key={idx}
                  className="text-sm text-slate-300 bg-slate-950/50 border border-slate-800/80 rounded-xl p-3 flex items-start gap-2.5"
                >
                  <span className="text-xs font-bold text-indigo-400 mt-0.5">{idx + 1}.</span>
                  <span>{item}</span>
                </li>
              ))}
            </ul>
          </div>

          <div>
            <h4 className="text-sm font-semibold text-slate-200 mb-2.5">Key Concepts Glossary</h4>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              {artifact.notesData.glossary.map((g, i) => (
                <div key={i} className="bg-slate-950/60 border border-slate-800 rounded-xl p-3">
                  <div className="text-xs font-semibold text-cyan-300">{g.term}</div>
                  <div className="text-xs text-slate-400 mt-1 leading-relaxed">{g.definition}</div>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}

      {/* 2. KEYNOTES (PPT DECK) VIEW */}
      {artifact.keynotesData && (
        <div className="space-y-4">
          {(() => {
            const slides = artifact.keynotesData!;
            const slide = slides[slideIdx] ?? slides[0];
            return (
              <>
                <div
                  className={`rounded-2xl bg-gradient-to-br ${slide.accentColor} p-6 sm:p-8 min-h-[250px] flex flex-col justify-between shadow-lg`}
                >
                  <div className="flex items-center justify-between text-xs text-white/80 font-medium">
                    <span className="inline-flex items-center gap-1.5">
                      <Presentation className="w-4 h-4" /> SPKAAS Keynote Deck
                    </span>
                    <span>
                      Slide {slide.slideNumber} / {slides.length}
                    </span>
                  </div>

                  <div className="my-4 space-y-3">
                    <h4 className="text-2xl font-bold text-white">{slide.title}</h4>
                    <p className="text-sm text-white/85">{slide.subtitle}</p>
                    <ul className="space-y-2 pt-2">
                      {slide.bullets.map((b, i) => (
                        <li key={i} className="flex items-start gap-2 text-sm text-white/95">
                          <span className="mt-1.5 w-1.5 h-1.5 rounded-full bg-white shrink-0" />
                          <span>{b}</span>
                        </li>
                      ))}
                    </ul>
                  </div>
                </div>

                {/* Slide Controls */}
                <div className="flex items-center justify-between gap-2">
                  <button
                    type="button"
                    disabled={slideIdx === 0}
                    onClick={() => setSlideIdx((i) => Math.max(0, i - 1))}
                    className="inline-flex items-center gap-1 rounded-xl border border-slate-800 bg-slate-950 px-3 py-1.5 text-xs text-slate-200 disabled:opacity-40 cursor-pointer"
                  >
                    <ChevronLeft className="w-4 h-4" /> Prev Slide
                  </button>

                  <div className="flex items-center gap-1.5">
                    {slides.map((s, idx) => (
                      <button
                        key={s.slideNumber}
                        type="button"
                        onClick={() => setSlideIdx(idx)}
                        className={`w-7 h-7 rounded-lg text-xs font-semibold cursor-pointer ${
                          idx === slideIdx
                            ? 'bg-indigo-600 text-white'
                            : 'bg-slate-800 text-slate-400 hover:text-white'
                        }`}
                      >
                        {s.slideNumber}
                      </button>
                    ))}
                  </div>

                  <button
                    type="button"
                    disabled={slideIdx === slides.length - 1}
                    onClick={() => setSlideIdx((i) => Math.min(slides.length - 1, i + 1))}
                    className="inline-flex items-center gap-1 rounded-xl border border-slate-800 bg-slate-950 px-3 py-1.5 text-xs text-slate-200 disabled:opacity-40 cursor-pointer"
                  >
                    Next Slide <ChevronRight className="w-4 h-4" />
                  </button>
                </div>

                <div className="bg-slate-950/70 border border-slate-800 rounded-xl p-3.5 text-xs text-slate-300">
                  <span className="font-semibold text-indigo-300">Speaker Notes: </span>
                  {slide.speakerNotes}
                </div>
              </>
            );
          })()}
        </div>
      )}

      {/* 3. MCQs VIEW */}
      {artifact.mcqsData && (
        <div className="space-y-4">
          {artifact.mcqsData.map((q, qIdx) => {
            const chosen = selectedAnswers[q.id];
            return (
              <div
                key={q.id}
                className="bg-slate-950/70 border border-slate-800 rounded-xl p-4 space-y-3"
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="inline-flex items-center gap-1.5 text-xs font-medium text-indigo-300">
                    <HelpCircle className="w-3.5 h-3.5" /> Question {qIdx + 1}
                  </span>
                  <span className="text-[11px] px-2 py-0.5 rounded bg-slate-900 border border-slate-800 text-slate-400">
                    {q.difficulty}
                  </span>
                </div>

                <p className="text-sm font-medium text-white">{q.question}</p>

                <div className="space-y-2">
                  {q.options.map((opt, optIdx) => {
                    const isSelected = chosen === optIdx;
                    const isCorrect = q.correctIndex === optIdx;
                    let cls = 'border-slate-800 bg-slate-900/70 text-slate-300 hover:border-slate-700';

                    if (submittedQuiz) {
                      if (isCorrect) {
                        cls = 'border-emerald-500/60 bg-emerald-500/15 text-emerald-200';
                      } else if (isSelected && !isCorrect) {
                        cls = 'border-rose-500/60 bg-rose-500/15 text-rose-200';
                      }
                    } else if (isSelected) {
                      cls = 'border-indigo-500 bg-indigo-500/20 text-white';
                    }

                    return (
                      <button
                        key={optIdx}
                        type="button"
                        disabled={submittedQuiz}
                        onClick={() =>
                          setSelectedAnswers((prev) => ({ ...prev, [q.id]: optIdx }))
                        }
                        className={`w-full text-left rounded-xl border px-3.5 py-2.5 text-xs sm:text-sm flex items-center justify-between gap-2 transition cursor-pointer ${cls}`}
                      >
                        <span>{opt}</span>
                        {submittedQuiz && isCorrect && (
                          <CheckCircle2 className="w-4 h-4 text-emerald-400 shrink-0" />
                        )}
                        {submittedQuiz && isSelected && !isCorrect && (
                          <XCircle className="w-4 h-4 text-rose-400 shrink-0" />
                        )}
                      </button>
                    );
                  })}
                </div>

                {submittedQuiz && (
                  <div className="text-xs text-slate-300 bg-slate-900 border border-slate-800 rounded-lg p-2.5">
                    <span className="font-semibold text-emerald-400">Explanation: </span>
                    {q.explanation}
                  </div>
                )}
              </div>
            );
          })}

          <div className="flex items-center justify-between pt-2">
            {submittedQuiz ? (
              <div className="text-sm font-semibold text-emerald-300">
                Score:{' '}
                {
                  artifact.mcqsData.filter((q) => selectedAnswers[q.id] === q.correctIndex)
                    .length
                }{' '}
                / {artifact.mcqsData.length} correct
              </div>
            ) : (
              <span className="text-xs text-slate-400">
                Select an answer for each question, then grade your quiz.
              </span>
            )}

            <div className="flex items-center gap-2">
              {submittedQuiz && (
                <button
                  type="button"
                  onClick={() => {
                    setSelectedAnswers({});
                    setSubmittedQuiz(false);
                  }}
                  className="inline-flex items-center gap-1.5 rounded-xl border border-slate-700 px-3.5 py-2 text-xs text-slate-200 hover:bg-slate-800 cursor-pointer"
                >
                  <RotateCcw className="w-3.5 h-3.5" /> Retry
                </button>
              )}
              {!submittedQuiz && (
                <button
                  type="button"
                  onClick={() => setSubmittedQuiz(true)}
                  className="rounded-xl bg-indigo-600 hover:bg-indigo-500 px-4 py-2 text-xs font-semibold text-white cursor-pointer"
                >
                  Submit & Grade Quiz
                </button>
              )}
            </div>
          </div>
        </div>
      )}

      {/* 4. PPT-TO-VIDEO VIEW */}
      {artifact.videoData && currentVideoSceneInfo && (
        <div className="space-y-4">
          <div className="rounded-2xl overflow-hidden border border-slate-800 bg-slate-950">
            {/* Video Canvas */}
            <div
              className={`bg-gradient-to-br ${currentVideoSceneInfo.scene.accentColor} p-6 sm:p-8 min-h-[260px] flex flex-col justify-between relative transition-all duration-500`}
            >
              <div className="flex items-center justify-between text-xs text-white/85">
                <span className="inline-flex items-center gap-1.5 bg-black/30 px-2.5 py-1 rounded-full">
                  <Film className="w-3.5 h-3.5" />
                  {artifact.videoData.resolution}
                </span>
                <span className="bg-black/30 px-2.5 py-1 rounded-full font-mono">
                  Scene {currentVideoSceneInfo.scene.slideNumber} /{' '}
                  {artifact.videoData.scenes.length}
                </span>
              </div>

              <div className="my-4 space-y-2">
                <h4 className="text-2xl font-bold text-white">
                  {currentVideoSceneInfo.scene.title}
                </h4>
                <ul className="space-y-1.5">
                  {currentVideoSceneInfo.scene.bullets.map((b, i) => (
                    <li key={i} className="text-sm text-white/95 flex items-start gap-2">
                      <span className="mt-1.5 w-1.5 h-1.5 rounded-full bg-white shrink-0" />
                      <span>{b}</span>
                    </li>
                  ))}
                </ul>
              </div>

              {/* Live Caption Bar */}
              <div className="bg-black/55 backdrop-blur-sm rounded-xl px-3.5 py-2 text-xs text-slate-100">
                {currentVideoSceneInfo.scene.narration}
              </div>
            </div>

            {/* Video Transport Controls */}
            <div className="p-3.5 bg-slate-950 border-t border-slate-800 space-y-2.5">
              <input
                type="range"
                min={0}
                max={artifact.videoData.totalDurationSec}
                step={0.25}
                value={videoElapsed}
                onChange={(e) => {
                  lastSpokenSceneRef.current = -1;
                  setVideoElapsed(Number(e.target.value));
                }}
                className="w-full accent-indigo-500 cursor-pointer"
              />
              <div className="flex items-center justify-between gap-3">
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    onClick={() => {
                      if (videoElapsed >= artifact.videoData!.totalDurationSec) {
                        setVideoElapsed(0);
                        lastSpokenSceneRef.current = -1;
                      }
                      setVideoPlaying((p) => !p);
                    }}
                    className="inline-flex items-center gap-1.5 rounded-xl bg-indigo-600 hover:bg-indigo-500 px-3.5 py-1.5 text-xs font-semibold text-white cursor-pointer"
                  >
                    {videoPlaying ? (
                      <>
                        <Pause className="w-3.5 h-3.5" /> Pause
                      </>
                    ) : (
                      <>
                        <Play className="w-3.5 h-3.5" /> Play Video
                      </>
                    )}
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      setVideoPlaying(false);
                      setVideoElapsed(0);
                      lastSpokenSceneRef.current = -1;
                    }}
                    className="rounded-xl border border-slate-800 p-1.5 text-slate-300 hover:bg-slate-800 cursor-pointer"
                    title="Restart"
                  >
                    <RotateCcw className="w-3.5 h-3.5" />
                  </button>
                  <button
                    type="button"
                    onClick={() => setVoiceEnabled((v) => !v)}
                    className="inline-flex items-center gap-1 rounded-xl border border-slate-800 px-2.5 py-1.5 text-xs text-slate-300 hover:bg-slate-800 cursor-pointer"
                  >
                    {voiceEnabled ? (
                      <>
                        <Volume2 className="w-3.5 h-3.5 text-emerald-400" /> Voiceover On
                      </>
                    ) : (
                      <>
                        <VolumeX className="w-3.5 h-3.5 text-slate-500" /> Muted
                      </>
                    )}
                  </button>
                </div>

                <span className="text-xs font-mono text-slate-400">
                  {Math.floor(videoElapsed)}s / {artifact.videoData.totalDurationSec}s
                </span>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* 5. PODCAST OVERVIEW VIEW */}
      {artifact.podcastData && (
        <div className="space-y-4">
          <div className="bg-gradient-to-r from-indigo-950/90 to-slate-900 border border-indigo-500/30 rounded-2xl p-4 flex flex-wrap items-center justify-between gap-4">
            <div className="flex items-center gap-3">
              <div className="w-11 h-11 rounded-xl bg-indigo-600/30 border border-indigo-500/40 flex items-center justify-center text-indigo-300">
                <Mic className="w-5 h-5" />
              </div>
              <div>
                <div className="text-sm font-semibold text-white">
                  Two-Host AI Audio Overview
                </div>
                <div className="text-xs text-slate-400">
                  Alex (Host) & Maya (AI Analyst) • {artifact.podcastData.turns.length} dialogue turns
                </div>
              </div>
            </div>

            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={() => setPodcastPlaying((p) => !p)}
                className="inline-flex items-center gap-1.5 rounded-xl bg-indigo-600 hover:bg-indigo-500 px-4 py-2 text-xs font-semibold text-white cursor-pointer"
              >
                {podcastPlaying ? (
                  <>
                    <Pause className="w-4 h-4" /> Pause Podcast
                  </>
                ) : (
                  <>
                    <Play className="w-4 h-4" /> Play Audio Overview
                  </>
                )}
              </button>
              <button
                type="button"
                onClick={() => {
                  setPodcastPlaying(false);
                  setActiveTurnIdx(0);
                }}
                className="rounded-xl border border-slate-700 p-2 text-slate-300 hover:bg-slate-800 cursor-pointer"
                title="Reset Podcast"
              >
                <RotateCcw className="w-3.5 h-3.5" />
              </button>
            </div>
          </div>

          <div className="space-y-2.5 max-h-[340px] overflow-y-auto pr-1">
            {artifact.podcastData.turns.map((turn, idx) => {
              const isActive = idx === activeTurnIdx && podcastPlaying;
              return (
                <button
                  key={idx}
                  type="button"
                  onClick={() => setActiveTurnIdx(idx)}
                  className={`w-full text-left rounded-xl border p-3.5 transition cursor-pointer ${
                    isActive
                      ? 'border-indigo-500 bg-indigo-500/15'
                      : idx === activeTurnIdx
                      ? 'border-slate-700 bg-slate-950/90'
                      : 'border-slate-800/80 bg-slate-950/50 hover:border-slate-700'
                  }`}
                >
                  <div className="flex items-center justify-between text-xs mb-1">
                    <span
                      className={`font-semibold ${
                        turn.speaker === 'Alex' ? 'text-cyan-300' : 'text-violet-300'
                      }`}
                    >
                      {turn.speaker} ({turn.role})
                    </span>
                    <span className="font-mono text-slate-500">0:{String(turn.timestampSec).padStart(2, '0')}</span>
                  </div>
                  <p className="text-sm text-slate-200 leading-relaxed">{turn.text}</p>
                </button>
              );
            })}
          </div>
        </div>
      )}
    </div>
  );
};
