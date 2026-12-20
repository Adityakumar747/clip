'use client';
import './editor.css';

import React from 'react';
import { JobStatusResponse, API_BASE_URL } from '@/lib/constants';
import { resumeJob } from '@/lib/api';
import {
  Loader2, AlertTriangle, CheckCircle2, Download, ShieldCheck, Sparkles,
  Film, ArrowRight, RotateCw, Layers, Square, PlusCircle, XCircle
} from 'lucide-react';

interface Props {
  jobData: JobStatusResponse;
  onOpenStudio?: () => void;
  onResumeJob?: () => void;
  onCancelAndReset?: () => void;
}

const ACTIVE_STATUSES = new Set(['pending', 'downloading', 'transcribing', 'selecting_clips', 'rendering', 're_rendering']);

export default function JobProgress({ jobData, onOpenStudio, onResumeJob, onCancelAndReset }: Props) {
  const [isResuming, setIsResuming] = React.useState(false);
  const [resumeError, setResumeError] = React.useState<string | null>(null);
  const [isCancelling, setIsCancelling] = React.useState(false);

  const isActive = ACTIVE_STATUSES.has(jobData.status);
  const isCancelled = jobData.status === 'cancelled';

  const steps = [
    { id: 'downloading', label: 'Downloading' },
    { id: 'transcribing', label: 'Transcribing' },
    { id: 'selecting_clips', label: 'Planning edits' },
    { id: 'rendering', label: 'Rendering clips' },
    { id: 'done', label: 'Complete' },
  ];

  const getStepIndex = (status: string) => {
    return steps.findIndex((s) => s.id === status);
  };

  const currentIndex = getStepIndex(jobData.status === 're_rendering' ? 'rendering' : jobData.status);
  const readyClips = jobData.clips || [];

  const handleResume = async () => {
    setIsResuming(true);
    setResumeError(null);
    try {
      await resumeJob(jobData.job_id);
      if (onResumeJob) onResumeJob();
    } catch (err: unknown) {
      setResumeError(err instanceof Error ? err.message : 'Failed to resume job');
    } finally {
      setIsResuming(false);
    }
  };

  const handleStop = async () => {
    if (!onCancelAndReset) return;
    setIsCancelling(true);
    await onCancelAndReset();
    // UI resets via parent - no need to set isCancelling false
  };

  return (
    <div className="cs-themed max-w-4xl mx-auto space-y-8">
      <div className="bg-zinc-900 border border-zinc-800 rounded-3xl p-6 sm:p-8 shadow-2xl space-y-8">

        {/* Header with Stop button */}
        <div className="flex items-start justify-between gap-4">
          <div className="text-left space-y-1">
            <h2 className="text-2xl font-black tracking-tight text-zinc-100">
              {isCancelled ? 'Process Stopped' : 'Processing your video'}
            </h2>
            <p className="text-sm text-zinc-400">
              Job ID: <span className="font-mono text-purple-400">{jobData.job_id}</span>
            </p>
          </div>

          {/* Stop / New video button — visible during active processing */}
          {isActive && onCancelAndReset && (
            <button
              type="button"
              onClick={handleStop}
              disabled={isCancelling}
              title="Stop this process and start with a new video"
              className="shrink-0 flex items-center gap-2 bg-zinc-800 hover:bg-red-900/60 border border-zinc-700 hover:border-red-700/60 text-zinc-300 hover:text-red-300 text-xs font-bold px-4 py-2.5 rounded-xl transition-all duration-200 disabled:opacity-50 disabled:cursor-not-allowed group"
            >
              {isCancelling ? (
                <>
                  <Loader2 className="w-4 h-4 animate-spin" />
                  Stopping…
                </>
              ) : (
                <>
                  <Square className="w-3.5 h-3.5 fill-current group-hover:text-red-400 transition-colors" />
                  Stop Process
                </>
              )}
            </button>
          )}
        </div>

        {/* Cancelled state — full-width CTA to start new */}
        {isCancelled && (
          <div className="bg-zinc-800/60 border border-zinc-700 rounded-2xl p-6 flex flex-col sm:flex-row items-center justify-between gap-4">
            <div className="flex items-center gap-3">
              <div className="w-10 h-10 rounded-full bg-zinc-700 flex items-center justify-center shrink-0">
                <XCircle className="w-5 h-5 text-zinc-400" />
              </div>
              <div>
                <p className="text-sm font-bold text-zinc-200">Process was stopped</p>
                <p className="text-xs text-zinc-400 mt-0.5">
                  The pipeline was safely terminated. All progress for this job is preserved on disk.
                </p>
              </div>
            </div>
            {onCancelAndReset && (
              <button
                type="button"
                onClick={onCancelAndReset}
                className="shrink-0 bg-gradient-to-r from-purple-600 to-pink-600 hover:from-purple-500 hover:to-pink-500 text-white font-bold text-xs px-5 py-3 rounded-xl shadow-lg shadow-purple-600/30 flex items-center gap-2 transition"
              >
                <PlusCircle className="w-4 h-4" />
                Start New Video
              </button>
            )}
          </div>
        )}

        {/* Pipeline Progress Step Indicator — hidden when cancelled */}
        {!isCancelled && (
          <div className="grid grid-cols-5 gap-2">
            {steps.map((step, idx) => {
              const isDone = currentIndex > idx || jobData.status === 'done';
              const isCurrent = currentIndex === idx;
              return (
                <div key={step.id} className="flex flex-col items-center space-y-2">
                  <div
                    className={`w-10 h-10 rounded-full flex items-center justify-center font-bold text-xs transition-all ${
                      isDone
                        ? 'bg-purple-600 text-white'
                        : isCurrent
                        ? 'bg-purple-500/20 text-purple-300 border-2 border-purple-500 animate-pulse'
                        : 'bg-zinc-800 text-zinc-500'
                    }`}
                  >
                    {isDone ? <CheckCircle2 className="w-5 h-5" /> : idx + 1}
                  </div>
                  <span
                    className={`text-[11px] font-medium text-center ${
                      isCurrent ? 'text-purple-300 font-bold' : isDone ? 'text-zinc-300' : 'text-zinc-600'
                    }`}
                  >
                    {step.label}
                  </span>
                </div>
              );
            })}
          </div>
        )}

        {/* Part/Chunk Progress Info (If Multi-Part AI Processing) */}
        {jobData.chunk_info && jobData.status === 'selecting_clips' && (
          <div className="bg-purple-950/40 border border-purple-800/60 rounded-2xl p-4 flex items-center justify-between gap-4">
            <div className="flex items-center gap-3">
              <Layers className="w-5 h-5 text-purple-400 shrink-0" />
              <div>
                <div className="text-xs font-bold text-purple-200">
                  Processing Video in Parts ({jobData.chunk_info.current} of {jobData.chunk_info.total})
                </div>
                <div className="text-[11px] text-purple-300/80">
                  {jobData.chunk_info.message || 'Extracting standalone moments from this part...'}
                </div>
              </div>
            </div>
            <div className="text-xs font-mono font-bold text-purple-300 bg-purple-900/60 px-3 py-1 rounded-full shrink-0">
              Part {jobData.chunk_info.current}/{jobData.chunk_info.total}
            </div>
          </div>
        )}

        {/* Live Status Output Box — hidden when cancelled */}
        {!isCancelled && (
          <div className="bg-zinc-950 border border-zinc-800/80 rounded-2xl p-5 flex items-center gap-4">
            {jobData.status !== 'done' && jobData.status !== 'error' ? (
              <Loader2 className="w-6 h-6 text-purple-500 animate-spin shrink-0" />
            ) : jobData.status === 'done' ? (
              <CheckCircle2 className="w-6 h-6 text-emerald-500 shrink-0" />
            ) : (
              <AlertTriangle className="w-6 h-6 text-red-500 shrink-0" />
            )}
            <div className="flex-1 min-w-0">
              <div className="text-sm font-semibold text-zinc-200">{jobData.progress}</div>
              <div className="text-xs text-zinc-500 mt-0.5">
                {readyClips.length > 0
                  ? `${readyClips.length} clip${readyClips.length > 1 ? 's' : ''} ready now. You can preview or download below while remaining clips render!`
                  : 'Your progress is saved. Reopen this video from Projects.'}
              </div>
            </div>
            {/* Inline stop button in status bar for extra discoverability */}
            {isActive && onCancelAndReset && (
              <button
                type="button"
                onClick={handleStop}
                disabled={isCancelling}
                title="Stop process"
                className="shrink-0 text-zinc-500 hover:text-red-400 transition-colors disabled:opacity-40 p-1 rounded-lg hover:bg-red-950/30"
              >
                {isCancelling ? <Loader2 className="w-4 h-4 animate-spin" /> : <XCircle className="w-5 h-5" />}
              </button>
            )}
          </div>
        )}

        {/* Quality Enforcement Transparency Notice */}
        {jobData.notice && (
          <div className="bg-amber-950/40 border border-amber-800/50 rounded-2xl p-5 flex items-start gap-4">
            <ShieldCheck className="w-6 h-6 text-amber-400 shrink-0 mt-0.5" />
            <div className="space-y-1 text-sm text-amber-200">
              <h4 className="font-bold text-amber-300">Quality Filtering Applied</h4>
              <p className="text-xs leading-relaxed text-amber-200/90">{jobData.notice}</p>
            </div>
          </div>
        )}

        {/* Error / Interrupted state with 1-Click Checkpoint Resume */}
        {(jobData.status === 'error' || jobData.can_resume) && !isCancelled && (
          <div className="bg-red-950/40 border border-red-800/60 rounded-2xl p-5 space-y-4">
            <div className="flex items-start justify-between gap-4">
              <div className="space-y-1 text-red-200 text-sm">
                <p className="font-bold text-red-300 flex items-center gap-2">
                  <AlertTriangle className="w-4 h-4 text-red-400" /> Pipeline Paused / API Interrupted
                </p>
                <div className="text-xs text-red-300/90 font-mono whitespace-pre-line bg-black/40 p-3 rounded-xl border border-red-900/50 mt-1">
                  {jobData.error || jobData.progress}
                </div>
                
                {/* Age Gate & Cookie Guidance */}
                {((jobData.error || jobData.progress || '').toLowerCase().includes('confirm your age') ||
                  (jobData.error || jobData.progress || '').toLowerCase().includes('age-restriction') ||
                  (jobData.error || jobData.progress || '').toLowerCase().includes('cookies')) && (
                  <div className="bg-amber-950/40 border border-amber-800/50 rounded-xl p-3.5 mt-3 text-xs text-amber-200 space-y-2">
                    <p className="font-bold text-amber-300 flex items-center gap-1.5">
                      💡 How to fix Age-Restricted YouTube videos:
                    </p>
                    <ol className="list-decimal list-inside space-y-1 text-amber-200/90 text-[11px] leading-relaxed">
                      <li>Use the Chrome/Firefox extension <strong>&quot;Get cookies.txt LOCALLY&quot;</strong> or <strong>&quot;Cookie-Editor&quot;</strong> while logged into YouTube.</li>
                      <li>Export as <strong>cookies.txt</strong> and place it in the <code className="bg-zinc-800 px-1 py-0.5 rounded text-amber-300">backend/</code> folder.</li>
                      <li>Click the <strong>Resume from Checkpoint</strong> button on the right to continue immediately!</li>
                    </ol>
                    <p className="text-[10px] text-zinc-400 pt-1">
                      Or try any public non-age-restricted YouTube video URL.
                    </p>
                  </div>
                )}

                <p className="text-xs text-zinc-400 pt-1">
                  ✨ Checkpoint active! Your downloaded audio, transcript, and previously rendered clips are safe on disk. Resuming will continue right from where it stopped.
                </p>
              </div>
              <div className="flex flex-col gap-2 shrink-0">
                <button
                  type="button"
                  onClick={handleResume}
                  disabled={isResuming}
                  className="bg-gradient-to-r from-purple-600 to-indigo-600 hover:from-purple-500 hover:to-indigo-500 text-white font-bold text-xs px-4 py-2.5 rounded-xl shadow-lg shadow-purple-600/30 flex items-center gap-2 transition disabled:opacity-50"
                >
                  {isResuming ? (
                    <Loader2 className="w-4 h-4 animate-spin" />
                  ) : (
                    <RotateCw className="w-4 h-4" />
                  )}
                  Resume from Checkpoint
                </button>
                {onCancelAndReset && (
                  <button
                    type="button"
                    onClick={handleStop}
                    disabled={isCancelling}
                    className="bg-zinc-800 hover:bg-zinc-700 border border-zinc-700 text-zinc-300 font-bold text-xs px-4 py-2.5 rounded-xl flex items-center gap-2 transition disabled:opacity-50"
                  >
                    <PlusCircle className="w-4 h-4" />
                    Start New Video
                  </button>
                )}
              </div>
            </div>
            {resumeError && (
              <p className="text-xs text-red-400 font-medium">{resumeError}</p>
            )}
          </div>
        )}
      </div>

      {/* Progressive Live Clips Ready Section */}
      {readyClips.length > 0 && (
        <div className="bg-zinc-900 border border-purple-900/60 rounded-3xl p-6 sm:p-8 shadow-2xl space-y-6 animate-in fade-in duration-300">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 border-b border-zinc-800 pb-4">
            <div>
              <div className="flex items-center gap-2">
                <span className="flex h-3 w-3 relative">
                  <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-purple-400 opacity-75"></span>
                  <span className="relative inline-flex rounded-full h-3 w-3 bg-purple-500"></span>
                </span>
                <h3 className="text-lg font-black text-white">
                  Live Ready Clips ({readyClips.length})
                </h3>
              </div>
              <p className="text-xs text-zinc-400 mt-1">
                Download or preview ready clips immediately while subsequent clips continue rendering.
              </p>
            </div>
            {onOpenStudio && (
              <button
                type="button"
                onClick={onOpenStudio}
                className="bg-gradient-to-r from-purple-600 to-pink-600 hover:from-purple-500 hover:to-pink-500 text-white text-xs font-bold px-4 py-2.5 rounded-xl shadow-lg hover:shadow-purple-500/25 transition duration-200 flex items-center gap-2 shrink-0 self-start sm:self-auto"
              >
                <Sparkles className="w-4 h-4" /> Open in Clip Studio <ArrowRight className="w-4 h-4" />
              </button>
            )}
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
            {readyClips.map((clip, idx) => (
              <div
                key={clip.clip_id || idx}
                className="bg-zinc-950 border border-zinc-800 hover:border-purple-600/50 rounded-2xl p-4 flex flex-col justify-between space-y-3 transition group"
              >
                <div className="space-y-1.5">
                  <div className="flex items-center justify-between text-xs">
                    <span className="font-bold text-purple-400 flex items-center gap-1">
                      <Film className="w-3.5 h-3.5" /> Clip #{clip.clip_index || idx + 1}
                    </span>
                    <span className="text-[10px] bg-emerald-950/60 text-emerald-300 border border-emerald-800/60 px-2 py-0.5 rounded-full font-bold">
                      {clip.score == null ? "Auto Edit" : clip.score + "/10 viral"}
                    </span>
                  </div>
                  <h4 className="text-sm font-bold text-zinc-100 line-clamp-2 leading-snug">
                    {clip.title}
                  </h4>
                  <p className="text-xs text-zinc-400 line-clamp-1">
                    ⏱ {clip.duration}s • &quot;{clip.hook_text}&quot;
                  </p>
                </div>

                <div className="flex items-center gap-2 pt-2 border-t border-zinc-850">
                  <a
                    href={`${API_BASE_URL}${clip.download_url}`}
                    download
                    target="_blank"
                    rel="noreferrer"
                    className="flex-1 bg-zinc-800 hover:bg-purple-600 text-zinc-200 hover:text-white text-xs font-bold py-2 px-3 rounded-xl transition flex items-center justify-center gap-1.5"
                  >
                    <Download className="w-3.5 h-3.5" /> Download MP4
                  </a>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
