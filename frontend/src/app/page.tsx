'use client';

import React from 'react';
import JobForm from '@/components/JobForm';
import JobProgress from '@/components/JobProgress';
import ResultsGallery from '@/components/ResultsGallery';
import { submitClippingJob, fetchJobStatus } from '@/lib/api';
import { JobParams, JobStatusResponse } from '@/lib/constants';
import { Scissors, Sparkles } from 'lucide-react';

export default function Home() {
  const [jobId, setJobId] = React.useState<string | null>(null);
  const [jobData, setJobData] = React.useState<JobStatusResponse | null>(null);
  const [isSubmitting, setIsSubmitting] = React.useState(false);
  const [errorMsg, setErrorMsg] = React.useState<string | null>(null);

  // Poll job status every 3 seconds when job is active
  React.useEffect(() => {
    if (!jobId) return;

    const interval = setInterval(async () => {
      try {
        const data = await fetchJobStatus(jobId);
        setJobData(data);
        if (data.status === 'done' || data.status === 'error') {
          clearInterval(interval);
        }
      } catch (err) {
        console.error('Error fetching job status:', err);
      }
    }, 3000);

    return () => clearInterval(interval);
  }, [jobId]);

  const handleSubmit = async (params: JobParams) => {
    setIsSubmitting(true);
    setErrorMsg(null);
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
                Clipping Agent <span className="text-xs bg-purple-500/20 text-purple-300 border border-purple-500/40 px-2 py-0.5 rounded-full font-mono">v1.0</span>
              </h1>
              <p className="text-xs text-zinc-400">AI Viral Short Producer & Auto-Reframer</p>
            </div>
          </div>
          <div className="flex items-center gap-2 text-xs font-semibold text-zinc-400 bg-zinc-900 border border-zinc-800 px-3 py-1.5 rounded-full">
            <Sparkles className="w-4 h-4 text-amber-400" />
            Groq Llama-3.3 + MediaPipe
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
                Turn Long Videos Into Viral Vertical Short Clips
              </h2>
              <p className="text-base text-zinc-400 leading-relaxed">
                Automatically identify high-hook moments, reframe subject face with MediaPipe tracking, apply custom subtitles & color filter presets.
              </p>
            </div>

            <JobForm onSubmit={handleSubmit} isLoading={isSubmitting} />
          </div>
        )}

        {jobId && jobData && jobData.status !== 'done' && (
          <JobProgress jobData={jobData} />
        )}

        {jobId && jobData && jobData.status === 'done' && (
          <ResultsGallery jobData={jobData} onReset={handleReset} />
        )}
      </div>
    </main>
  );
}
