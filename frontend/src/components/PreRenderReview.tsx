'use client';

import React, { useState } from 'react';
import { Check, CheckCircle2, Crown, Download, Loader2, Play, Scissors, Sparkles, Trophy, Zap } from 'lucide-react';
import { API_BASE_URL, JobStatusResponse, ReviewCandidate } from '@/lib/constants';
import { renderReviewedClips, renderSingleCandidate } from '@/lib/studioApi';
import VideoTimelineEditorModal, { TimelineEditorTarget } from './VideoTimelineEditorModal';

interface PreRenderReviewProps {
  jobData: JobStatusResponse;
  onRenderStarted: () => void;
  onCancel: () => void;
}

export default function PreRenderReview({
  jobData,
  onRenderStarted,
  onCancel,
}: PreRenderReviewProps) {
  const [candidates, setCandidates] = useState<ReviewCandidate[]>(
    jobData.review_candidates || []
  );
  const [editorTarget, setEditorTarget] = useState<TimelineEditorTarget | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [renderingSingleIdx, setRenderingSingleIdx] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);

  const enabledCount = candidates.filter(c => c.enabled).length;

  const toggleCandidate = (idx: number) => {
    setCandidates(prev =>
      prev.map((c, i) => (i === idx ? { ...c, enabled: !c.enabled } : c))
    );
  };

  const handleRenderSingle = async (idx: number) => {
    const cand = candidates[idx];
    if (!cand) return;
    setRenderingSingleIdx(idx);
    setError(null);
    try {
      const rendered = await renderSingleCandidate(jobData.job_id, cand.clip_index, cand);
      setCandidates(prev =>
        prev.map((item, i) =>
          i === idx
            ? {
                ...item,
                duration: rendered.duration,
                rendered_clip_url: rendered.download_url,
                rendered_updated_at: rendered.updated_at || Date.now(),
              }
            : item
        )
      );
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Failed to render single clip');
    } finally {
      setRenderingSingleIdx(null);
    }
  };

  const handleStartRender = async () => {
    if (enabledCount === 0) {
      setError('Select at least one clip to render.');
      return;
    }
    setSubmitting(true);
    setError(null);
    try {
      await renderReviewedClips(jobData.job_id, candidates);
      onRenderStarted();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Failed to start render');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="max-w-5xl mx-auto space-y-6">
      <VideoTimelineEditorModal
        isOpen={Boolean(editorTarget)}
        onClose={() => setEditorTarget(null)}
        target={editorTarget}
      />

      {/* Header */}
      <div className="bg-zinc-900 border border-zinc-800 rounded-3xl p-6 flex flex-col md:flex-row items-center justify-between gap-4 shadow-2xl">
        <div className="space-y-1 text-center md:text-left">
          <div className="flex items-center justify-center md:justify-start gap-2">
            <span className="text-xs font-bold bg-amber-500/15 text-amber-300 border border-amber-500/30 px-3 py-1 rounded-full flex items-center gap-1.5">
              <Sparkles className="w-3.5 h-3.5" /> Pre-Render Timeline Review
            </span>
            <span className="text-xs text-zinc-500 font-mono">Job #{jobData.job_id}</span>
          </div>
          <h2 className="text-2xl font-black text-white">
            Customize Clips Before Rendering ({enabledCount}/{candidates.length} selected)
          </h2>
          <p className="text-xs text-zinc-400">
            Edit any clip on the timeline and render just that single clip immediately, or batch render all selected clips.
          </p>
        </div>

        <div className="flex items-center gap-3 shrink-0">
          <button
            type="button"
            onClick={onCancel}
            disabled={submitting || renderingSingleIdx !== null}
            className="px-4 py-2.5 rounded-xl bg-zinc-800 hover:bg-zinc-700 text-xs font-semibold text-zinc-300 transition-colors"
          >
            Cancel Job
          </button>
          <button
            type="button"
            onClick={handleStartRender}
            disabled={submitting || renderingSingleIdx !== null || enabledCount === 0}
            className="px-6 py-3 rounded-xl bg-gradient-to-r from-purple-600 to-pink-600 hover:from-purple-500 hover:to-pink-500 text-white text-sm font-bold shadow-lg shadow-purple-500/20 flex items-center gap-2 disabled:opacity-50"
          >
            {submitting ? (
              <>
                <Loader2 className="w-4 h-4 animate-spin" /> Starting Render...
              </>
            ) : (
              <>
                <Play className="w-4 h-4" /> Render {enabledCount} Selected Clip{enabledCount !== 1 ? 's' : ''}
              </>
            )}
          </button>
        </div>
      </div>

      {error && (
        <div className="bg-red-950/50 border border-red-800 text-red-200 px-4 py-3 rounded-2xl text-xs">
          {error}
        </div>
      )}

      {/* Candidate List */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        {candidates.map((cand, idx) => {
          const isSingleRendering = renderingSingleIdx === idx;
          const isRendered = Boolean(cand.rendered_clip_url);
          const clipUrl = cand.rendered_clip_url
            ? `${API_BASE_URL}${cand.rendered_clip_url}?v=${cand.rendered_updated_at || 1}`
            : null;

          return (
            <div
              key={cand.clip_index || idx}
              className={`rounded-2xl border p-5 transition-all space-y-3 ${
                cand.enabled
                  ? 'bg-zinc-900 border-zinc-700 shadow-xl'
                  : 'bg-zinc-950/60 border-zinc-800/60 opacity-55'
              }`}
            >
              <div className="flex items-start justify-between gap-3">
                <div className="flex items-center gap-2 flex-wrap">
                  <button
                    type="button"
                    onClick={() => toggleCandidate(idx)}
                    className={`w-6 h-6 rounded-lg border-2 flex items-center justify-center transition-colors ${
                      cand.enabled
                        ? 'bg-purple-600 border-purple-400 text-white'
                        : 'border-zinc-600 text-transparent hover:border-zinc-400'
                    }`}
                    title={cand.enabled ? 'Skip this clip' : 'Include this clip'}
                  >
                    <Check className="w-3.5 h-3.5" />
                  </button>
                  <span className="text-xs font-bold text-zinc-400">Clip #{cand.clip_index}</span>
                  {cand.is_master_reel && (
                    <span className="text-[10px] font-bold bg-amber-500/20 text-amber-300 border border-amber-500/40 px-2 py-0.5 rounded-full flex items-center gap-1">
                      <Crown className="w-3 h-3" /> Master Reel
                    </span>
                  )}
                  <span className="text-[11px] font-bold text-emerald-400 flex items-center gap-1">
                    <Trophy className="w-3 h-3" /> {cand.score}/10
                  </span>
                  {isRendered && (
                    <span className="text-[10px] font-bold bg-emerald-500/15 text-emerald-300 border border-emerald-500/30 px-2 py-0.5 rounded-full flex items-center gap-1">
                      <CheckCircle2 className="w-3 h-3" /> Rendered
                    </span>
                  )}
                </div>

                <span className="text-xs font-mono text-purple-300 bg-purple-950/50 border border-purple-800/40 px-2.5 py-1 rounded-lg">
                  {cand.duration}s ({cand.keep_segments?.length || 1} seg)
                </span>
              </div>

              <div>
                <h3 className="text-sm font-bold text-white leading-snug">{cand.title}</h3>
                <p className="text-[11px] text-zinc-400 mt-1 line-clamp-2">{cand.reason}</p>
              </div>

              {clipUrl && (
                <div className="flex items-center justify-between gap-2 bg-emerald-950/30 border border-emerald-800/40 rounded-xl px-3 py-2 text-xs">
                  <span className="text-emerald-300 font-semibold">Ready to preview &amp; download</span>
                  <div className="flex items-center gap-2">
                    <a
                      href={clipUrl}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="text-emerald-200 hover:text-white underline font-semibold flex items-center gap-1"
                    >
                      <Play className="w-3 h-3" /> Watch
                    </a>
                    <a
                      href={clipUrl}
                      download={`clip_${cand.clip_index}.mp4`}
                      className="text-emerald-200 hover:text-white underline font-semibold flex items-center gap-1"
                    >
                      <Download className="w-3 h-3" /> MP4
                    </a>
                  </div>
                </div>
              )}

              <div className="pt-2 border-t border-zinc-800/80 flex flex-wrap items-center justify-between gap-2">
                <span className="text-[11px] font-mono text-zinc-500">
                  {cand.start.toFixed(1)}s → {cand.end.toFixed(1)}s
                </span>
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    onClick={() =>
                      setEditorTarget({
                        kind: 'candidate',
                        jobId: jobData.job_id,
                        clipIndex: cand.clip_index,
                        candidate: cand,
                        onSaveCandidate: updated => {
                          setCandidates(prev =>
                            prev.map((item, i) => (i === idx ? updated : item))
                          );
                        },
                      })
                    }
                    className="flex items-center gap-1.5 text-xs font-bold bg-zinc-800 hover:bg-zinc-700 text-zinc-200 px-3 py-2 rounded-xl transition-colors"
                  >
                    <Scissors className="w-3.5 h-3.5 text-amber-300" /> Edit in Timeline
                  </button>

                  <button
                    type="button"
                    onClick={() => handleRenderSingle(idx)}
                    disabled={isSingleRendering || renderingSingleIdx !== null || submitting}
                    className="flex items-center gap-1.5 text-xs font-bold bg-purple-600 hover:bg-purple-500 text-white px-3 py-2 rounded-xl transition-colors disabled:opacity-50"
                    title="Immediately render ONLY this clip"
                  >
                    {isSingleRendering ? (
                      <>
                        <Loader2 className="w-3.5 h-3.5 animate-spin" /> Rendering...
                      </>
                    ) : (
                      <>
                        <Zap className="w-3.5 h-3.5" /> {isRendered ? 'Re-render Clip' : 'Render Clip'}
                      </>
                    )}
                  </button>
                </div>
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
