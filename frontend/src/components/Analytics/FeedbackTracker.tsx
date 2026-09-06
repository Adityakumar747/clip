'use client';

import React, { useState } from 'react';
import { TrendingUp, Sparkles, Star, Award, CheckCircle2, Flame, BrainCircuit } from 'lucide-react';
import { API_BASE_URL } from '@/lib/constants';

const TOP_HOOK_PATTERNS = [
  {
    formula: 'Curiosity Gap / Delay Climax',
    niche: 'story',
    score: 9.8,
    examples: ['Wait until you see what happens next...', 'Nobody expected her to stay this still...'],
    whyItWins: 'Prevents swipe-away within the first 1.5 seconds by setting up an unresolved micro-mystery.'
  },
  {
    formula: 'Contrarian / Stop Doing This',
    niche: 'motivation',
    score: 9.4,
    examples: ['Stop doing this before it ruins your progress ❌', 'Why 99% of people get this wrong...'],
    whyItWins: 'Triggers fear of missing out (FOMO) and forces the brain to seek validation.'
  },
  {
    formula: 'High Stakes / Insider Secret',
    niche: 'money',
    score: 9.2,
    examples: ['The single wealth rule nobody talks about 🤫', 'If you have less than $1,000, do this...'],
    whyItWins: 'High perceived value per second; viewers save and share the reel for later.'
  },
  {
    formula: 'Adrenaline Clutch / Impossible Reaction',
    niche: 'gaming',
    score: 9.1,
    examples: ['0.1% of players can pull this off 💀', 'Watch his hands in 3, 2, 1...'],
    whyItWins: 'Fast visual pacing synchronized with hype narration and crisp whoosh transitions.'
  }
];

export function FeedbackTracker() {
  const [hookText, setHookText] = useState('');
  const [niche, setNiche] = useState('story');
  const [score, setScore] = useState(9);
  const [notes, setNotes] = useState('');
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [successMsg, setSuccessMsg] = useState<string | null>(null);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!hookText.trim()) return;

    setIsSubmitting(true);
    try {
      await fetch(`${API_BASE_URL}/api/analytics/feedback`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          hook_text: hookText.trim(),
          niche,
          language: 'en',
          score,
          notes,
        }),
      });
      setSuccessMsg('Hook logged! Prompt weights updated to favor this pattern.');
      setHookText('');
      setNotes('');
    } catch (err: any) {
      alert('Failed to log feedback');
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <div className="w-full max-w-5xl mx-auto space-y-8">
      {/* Header Banner */}
      <div className="bg-zinc-900/90 border border-zinc-800 rounded-3xl p-6 md:p-8 flex items-center justify-between backdrop-blur-xl shadow-2xl">
        <div className="flex items-center gap-4">
          <div className="w-12 h-12 rounded-2xl bg-gradient-to-tr from-violet-500 to-indigo-500 flex items-center justify-center shadow-lg shadow-violet-500/20">
            <BrainCircuit className="w-6 h-6 text-white" />
          </div>
          <div>
            <h2 className="text-xl font-bold text-white tracking-tight">Self-Improving Viral Engine</h2>
            <p className="text-xs text-zinc-400">
              The AI tracks which hooks and retention structures win so every next batch of reels performs better.
            </p>
          </div>
        </div>

        <div className="hidden sm:flex items-center gap-2 px-3 py-1.5 rounded-xl bg-violet-500/10 border border-violet-500/20 text-violet-300 text-xs font-bold">
          <Award className="w-4 h-4" />
          <span>Active Learning v2.1</span>
        </div>
      </div>

      {/* Grid: Formulas & Feedback Form */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-8">
        {/* Left (7 cols): Proven Formulas */}
        <div className="lg:col-span-7 space-y-4">
          <h3 className="text-xs font-bold text-zinc-300 uppercase tracking-wider flex items-center gap-2">
            <Flame className="w-4 h-4 text-amber-400" />
            <span>Highest-Retention Hook Blueprints</span>
          </h3>

          <div className="space-y-3">
            {TOP_HOOK_PATTERNS.map((p, idx) => (
              <div
                key={idx}
                className="bg-zinc-900/80 border border-zinc-800/80 rounded-2xl p-4 space-y-2 hover:border-zinc-700 transition-colors"
              >
                <div className="flex items-center justify-between">
                  <span className="text-xs font-bold text-white">{p.formula}</span>
                  <span className="text-xs font-bold font-mono px-2 py-0.5 rounded-md bg-amber-500/10 text-amber-400 border border-amber-500/20">
                    ★ {p.score} Score
                  </span>
                </div>
                <p className="text-[11px] text-zinc-400 leading-relaxed">{p.whyItWins}</p>
                <div className="pt-2 border-t border-zinc-800/60 flex flex-wrap gap-1.5">
                  {p.examples.map((ex, i) => (
                    <span
                      key={i}
                      className="text-[10px] px-2 py-0.5 rounded bg-zinc-950 text-zinc-300 border border-zinc-800"
                    >
                      "{ex}"
                    </span>
                  ))}
                </div>
              </div>
            ))}
          </div>
        </div>

        {/* Right (5 cols): Submit Feedback */}
        <div className="lg:col-span-5">
          <div className="bg-zinc-900/80 border border-zinc-800 rounded-3xl p-5 space-y-4 shadow-xl">
            <div className="flex items-center gap-2 text-xs font-bold text-white border-b border-zinc-800 pb-2">
              <Sparkles className="w-4 h-4 text-amber-400" />
              <span>Log Winning Reel Hook</span>
            </div>

            <form onSubmit={handleSubmit} className="space-y-4">
              <div>
                <label className="block text-[10px] text-zinc-400 uppercase mb-1">
                  Opening Hook Text That Performed Well
                </label>
                <input
                  type="text"
                  value={hookText}
                  onChange={(e) => setHookText(e.target.value)}
                  placeholder="e.g. LOOK CLOSER or NEVER DO THIS"
                  className="w-full bg-zinc-950 border border-zinc-800 rounded-xl px-3 py-2 text-xs text-white focus:outline-none focus:border-amber-500"
                />
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block text-[10px] text-zinc-400 uppercase mb-1">Niche</label>
                  <select
                    value={niche}
                    onChange={(e) => setNiche(e.target.value)}
                    className="w-full bg-zinc-950 border border-zinc-800 rounded-xl px-2.5 py-1.5 text-xs text-white"
                  >
                    <option value="story">Story</option>
                    <option value="gaming">Gaming</option>
                    <option value="motivation">Motivation</option>
                    <option value="money">Money</option>
                    <option value="cartoon">Cartoon</option>
                  </select>
                </div>

                <div>
                  <label className="block text-[10px] text-zinc-400 uppercase mb-1">
                    Rating (1-10)
                  </label>
                  <input
                    type="number"
                    min={1}
                    max={10}
                    value={score}
                    onChange={(e) => setScore(Number(e.target.value))}
                    className="w-full bg-zinc-950 border border-zinc-800 rounded-xl px-3 py-1.5 text-xs text-white"
                  />
                </div>
              </div>

              <div>
                <label className="block text-[10px] text-zinc-400 uppercase mb-1">Notes / Retention Observations</label>
                <textarea
                  rows={3}
                  value={notes}
                  onChange={(e) => setNotes(e.target.value)}
                  placeholder="e.g. High retention drop was at 12s, opening whoosh sound increased watch time..."
                  className="w-full bg-zinc-950 border border-zinc-800 rounded-xl p-2.5 text-xs text-zinc-200 focus:outline-none focus:border-amber-500 resize-none"
                />
              </div>

              {successMsg && (
                <div className="p-3 bg-emerald-500/10 border border-emerald-500/30 rounded-xl text-xs text-emerald-400 flex items-center gap-1.5">
                  <CheckCircle2 className="w-3.5 h-3.5" />
                  <span>{successMsg}</span>
                </div>
              )}

              <button
                type="submit"
                disabled={isSubmitting || !hookText.trim()}
                className="w-full py-2.5 rounded-xl bg-gradient-to-r from-violet-500 to-indigo-600 text-white font-bold text-xs shadow-md shadow-indigo-500/20 hover:opacity-95 transition-all disabled:opacity-50"
              >
                Log to AI Learning Loop
              </button>
            </form>
          </div>
        </div>
      </div>
    </div>
  );
}
