'use client';

import React, { useState } from 'react';
import JobForm from '@/components/JobForm';
import JobProgress from '@/components/JobProgress';
import ClipStudio from '@/components/ClipStudio';
import { StudioNavbar, StudioTab } from '@/components/StudioNavbar';
import { ShortsCreatorForm } from '@/components/ShortsCreator/ShortsCreatorForm';
import { StoryReviewModal } from '@/components/ShortsCreator/StoryReviewModal';
import { ShortsPreview } from '@/components/ShortsCreator/ShortsPreview';
import { PublisherHub } from '@/components/Publisher/PublisherHub';
import { FeedbackTracker } from '@/components/Analytics/FeedbackTracker';

import { submitClippingJob, fetchJobStatus, cancelJob } from '@/lib/api';
import { JobParams, JobStatusResponse } from '@/lib/constants';
import { GeneratedScriptResponse, RenderedShortResult } from '@/lib/shortsApi';
import { Scissors, Sparkles, SlidersHorizontal, Activity } from 'lucide-react';

export default function Home() {
  // Studio navigation tab
  const [activeTab, setActiveTab] = useState<StudioTab>('shorts_creator');

  // Clipping Studio states (preserved 100%)
  const [jobId, setJobId] = useState<string | null>(null);
  const [jobData, setJobData] = useState<JobStatusResponse | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [viewMode, setViewMode] = useState<'progress' | 'studio'>('progress');
  const [pollTrigger, setPollTrigger] = useState(0);

  // Shorts Creator states
  const [generatedScriptData, setGeneratedScriptData] = useState<GeneratedScriptResponse | null>(null);
  const [isReviewModalOpen, setIsReviewModalOpen] = useState(false);
  const [renderedResults, setRenderedResults] = useState<RenderedShortResult[]>([]);

  // Poll job status for Clipping Studio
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
          return true;
        } else if (data.status === 'error' || data.status === 'cancelled') {
          return true;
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
      if (shouldStop) clearInterval(interval);
    }, 2500);

    return () => {
      isMounted = false;
      clearInterval(interval);
    };
  }, [jobId, pollTrigger]);

  const handleClippingSubmit = async (params: JobParams) => {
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

  const handleClippingReset = () => {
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
        console.warn('Cancel request failed:', err);
      }
    }
    handleClippingReset();
  };

  // Shorts Creator handlers
  const handleScriptGenerated = (data: GeneratedScriptResponse) => {
    setGeneratedScriptData(data);
    setIsReviewModalOpen(true);
  };

  const handleRenderComplete = (results: RenderedShortResult[]) => {
    setRenderedResults(results);
    setIsReviewModalOpen(false);
  };

  return (
    <main className="min-h-screen bg-zinc-950 text-zinc-100 selection:bg-rose-500 selection:text-white pb-24">
      {/* Studio Header & Mode Navigation */}
      <StudioNavbar activeTab={activeTab} onTabChange={setActiveTab} />

      {/* Main Content Area */}
      <div className="max-w-7xl mx-auto px-4 sm:px-6 pt-8">
        {/* TAB 1: AI VIDEO CLIPPING STUDIO */}
        {activeTab === 'clipping' && (
          <div className="space-y-8">
            {errorMsg && (
              <div className="max-w-3xl mx-auto mb-8 bg-red-950/50 border border-red-800 text-red-200 p-4 rounded-2xl text-sm text-center">
                {errorMsg}
              </div>
            )}

            {!jobId && (
              <div className="space-y-8">
                <div className="text-center max-w-3xl mx-auto space-y-3">
                  <h2 className="text-3xl sm:text-4xl font-black text-transparent bg-clip-text bg-gradient-to-r from-white via-zinc-200 to-zinc-400 tracking-tight">
                    Long Video → Up to 80 Viral Vertical Clips
                  </h2>
                  <p className="text-sm text-zinc-400">
                    Extracts high-hook interview & podcast moments with smart face tracking and karaoke subtitles.
                  </p>
                </div>

                <JobForm onSubmit={handleClippingSubmit} isLoading={isSubmitting} />
              </div>
            )}

            {jobId && jobData && viewMode === 'progress' && (
              <JobProgress
                jobData={jobData}
                onOpenStudio={() => setViewMode('studio')}
                onResumeJob={() => setPollTrigger((prev) => prev + 1)}
                onCancelAndReset={handleCancelAndReset}
              />
            )}

            {jobId && jobData && (viewMode === 'studio' || jobData.status === 'done') && (
              <ClipStudio
                jobData={jobData}
                onReset={handleClippingReset}
                onJobRefresh={setJobData}
                onViewProgress={jobData.status !== 'done' ? () => setViewMode('progress') : undefined}
              />
            )}
          </div>
        )}

        {/* TAB 2: VIRAL SHORTS & REELS STUDIO */}
        {activeTab === 'shorts_creator' && (
          <div className="space-y-8">
            {renderedResults.length > 0 ? (
              <ShortsPreview
                results={renderedResults}
                onReset={() => {
                  setRenderedResults([]);
                  setGeneratedScriptData(null);
                }}
                onGoToPublisher={() => setActiveTab('publisher')}
              />
            ) : (
              <ShortsCreatorForm onScriptGenerated={handleScriptGenerated} />
            )}

            {/* Modal for Reviewing Storyline & Customizing Editing */}
            {isReviewModalOpen && generatedScriptData && (
              <StoryReviewModal
                scriptData={generatedScriptData}
                onClose={() => setIsReviewModalOpen(false)}
                onRenderComplete={handleRenderComplete}
              />
            )}
          </div>
        )}

        {/* TAB 3: BULK PUBLISHER & SCHEDULER */}
        {activeTab === 'publisher' && <PublisherHub />}

        {/* TAB 4: SELF-IMPROVING ANALYTICS */}
        {activeTab === 'analytics' && <FeedbackTracker />}
      </div>
    </main>
  );
}
