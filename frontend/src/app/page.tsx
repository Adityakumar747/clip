'use client';

import React from 'react';
import JobForm from '@/components/JobForm';
import JobProgress from '@/components/JobProgress';
import ClipStudio from '@/components/ClipStudio';
import { submitClippingJob, fetchJobStatus, cancelJob } from '@/lib/api';
import { JobParams, JobStatusResponse } from '@/lib/constants';
import { Scissors, Sparkles, SlidersHorizontal, Activity } from 'lucide-react';

export default function Home() {
  const [jobId, setJobId] = React.useState<string | null>(null);
  const [jobData, setJobData] = React.useState<JobStatusResponse | null>(null);
  const [isSubmitting, setIsSubmitting] = React.useState(false);
  const [errorMsg, setErrorMsg] = React.useState<string | null>(null);
  const [viewMode, setViewMode] = React.useState<'progress' | 'studio'>('progress');

  const [pollTrigger, setPollTrigger] = React.useState(0);

  // Poll job status every 2.5 seconds when job is active
  React.useEffect(() => {
    if (!jobId) return;

    let isMounted = true;
    const fetchStatus = async () => {
      try {
        const data = await fetchJobStatus(jobId);
        if (!isMounted) return;
        setJobData(data);
        if (data.status === 'done') {
          setViewMode('studio');
          return true; // stop
        } else if (data.status === 'error') {
          return true; // stop
        } else if (data.status === 'cancelled') {
          return true; // stop polling when cancelled
        }
        return false;
      } catch (err) {
        console.error('Error fetching job status:', err);
        return false;
      }
    };

    fetchStatus();
    const interval = setInterval(async () => {
      const shouldStop = await fetchStatus();
      if (shouldStop) {
        clearInterval(interval);
      }
    }, 2500);

    return () => {
      isMounted = false;
      clearInterval(interval);
    };
  }, [jobId, pollTrigger]);

  const handleSubmit = async (params: JobParams) => {
    setIsSubmitting(true);
    setErrorMsg(null);
    setViewMode('progress');
    try {
      const id = await submitClippingJob(params);
      setJobId(id);
      setJobData({
        job_id: id,
        status: 'pending',
        progress: 'Job submitted to server...',
        requested_count: params.clip_count,
        actual_count: 0,
        clips: [],
      });
    } catch (err: any) {
      setErrorMsg(err.message || 'Failed to submit job');
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleReset = () => {
    setJobId(null);
    setJobData(null);
    setErrorMsg(null);
    setViewMode('progress');
  };

  const handleCancelAndReset = async () => {
    if (jobId) {
      try {
        await cancelJob(jobId);
      } catch (err) {
        // Best-effort cancel — still reset the UI
        console.warn('Cancel request failed (will still reset UI):', err);
      }
    }
    handleReset();
  };

  return (
    <main className="min-h-screen bg-zinc-950 text-zinc-100 selection:bg-purple-500 selection:text-white pb-20">
      {/* Header Navigation */}
      <header className="border-b border-zinc-800/80 bg-zinc-950/80 backdrop-blur-md sticky top-0 z-50">
        <div className="max-w-7xl mx-auto px-6 py-4 flex items-center justify-between">
          <div className="flex items-center gap-3 cursor-pointer" onClick={handleReset}>
            <div className="w-10 h-10 rounded-xl bg-gradient-to-tr from-purple-600 to-pink-500 flex items-center justify-center shadow-lg shadow-purple-500/20">
              <Scissors className="w-5 h-5 text-white" />
            </div>
            <div>
              <h1 className="text-xl font-black tracking-tight text-white flex items-center gap-2">
                ReelCut AI <span className="text-xs bg-purple-500/20 text-purple-300 border border-purple-500/40 px-2 py-0.5 rounded-full font-mono">v2.0</span>
              </h1>
              <p className="text-xs text-zinc-400">Long Video → 1 to 80 Viral Reels with Live Streaming & Instant Preview</p>
            </div>
          </div>

          <div className="flex items-center gap-3">
            {jobId && jobData && jobData.clips.length > 0 && jobData.status !== 'done' && (
              <div className="flex items-center bg-zinc-900 border border-zinc-800 rounded-xl p-1 text-xs">
                <button
                  onClick={() => setViewMode('progress')}
                  className={`px-3 py-1.5 rounded-lg font-semibold flex items-center gap-1.5 transition ${
                    viewMode === 'progress' ? 'bg-purple-600 text-white' : 'text-zinc-400 hover:text-white'
                  }`}
                >
                  <Activity className="w-3.5 h-3.5" /> Progress
                </button>
                <button
                  onClick={() => setViewMode('studio')}
                  className={`px-3 py-1.5 rounded-lg font-semibold flex items-center gap-1.5 transition ${
                    viewMode === 'studio' ? 'bg-purple-600 text-white' : 'text-zinc-400 hover:text-white'
                  }`}
                >
                  <SlidersHorizontal className="w-3.5 h-3.5" /> Studio ({jobData.clips.length})
                </button>
              </div>
            )}

            <div className="flex items-center gap-2 text-xs font-semibold text-zinc-400 bg-zinc-900 border border-zinc-800 px-3 py-1.5 rounded-full">
              <Sparkles className="w-4 h-4 text-amber-400" />
              Groq & Gemini AI
            </div>
          </div>
        </div>
      </header>

      {/* Main Container */}
      <div className="max-w-7xl mx-auto px-6 pt-10">
        {errorMsg && (
          <div className="max-w-3xl mx-auto mb-8 bg-red-950/50 border border-red-800 text-red-200 p-4 rounded-2xl text-sm text-center">
            {errorMsg}
          </div>
        )}

        {!jobId && (
          <div className="space-y-12">
            <div className="text-center max-w-3xl mx-auto space-y-4">
              <h2 className="text-4xl sm:text-5xl font-black text-transparent bg-clip-text bg-gradient-to-r from-white via-zinc-200 to-zinc-400 tracking-tight">
                Turn Long Videos Into Up To 80 Viral Shorts
              </h2>
              <p className="text-base text-zinc-400 leading-relaxed">
                AI extracts high-hook moments across your video, reframes to vertical 9:16, burns subtitles, and streams ready-to-post Reels in real time.
              </p>
            </div>

            <JobForm onSubmit={handleSubmit} isLoading={isSubmitting} />
          </div>
        )}

        {jobId && jobData && viewMode === 'progress' && (
          <JobProgress
            jobData={jobData}
            onOpenStudio={() => setViewMode('studio')}
            onResumeJob={() => setPollTrigger(prev => prev + 1)}
            onCancelAndReset={handleCancelAndReset}
          />
        )}

        {jobId && jobData && (viewMode === 'studio' || jobData.status === 'done') && (
          <ClipStudio
            jobData={jobData}
            onReset={handleReset}
            onJobRefresh={setJobData}
            onViewProgress={jobData.status !== 'done' ? () => setViewMode('progress') : undefined}
          />
        )}
      </div>
    </main>
  );
}
